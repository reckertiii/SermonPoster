from __future__ import annotations

import os
import stat as py_stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import smbclient
import smbclient.path

from app.config import Settings, get_settings
from app.database import get_setting
from app.template_engine import sanitize_filename

SMB_INCOMING_PREFIX = "smb-incoming://"
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".m4v", ".webm", ".avi"}
AUDIO_EXTENSIONS = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac"}
STREAM_CHUNK_SIZE = 1024 * 1024  # 1 MB
IGNORED_SMB_NAMES = {"#recycle", "$recycle.bin", "system volume information"}


@dataclass(frozen=True)
class SmbConfig:
    host: str
    port: int
    share: str
    subpath: str = ""
    username: str = ""
    password: str = ""
    domain: str = ""


def normalize_smb_subpath(path: str) -> str:
    """Normalize an SMB relative path and reject traversal segments or control chars."""
    raw = (path or "").strip().replace("\\", "/")
    if any(ord(ch) < 32 for ch in raw):
        raise ValueError("Invalid SMB path characters")
    parts: list[str] = []
    for segment in raw.split("/"):
        seg = segment.strip()
        if not seg:
            continue
        if seg in (".", ".."):
            raise ValueError("Invalid SMB path: traversal segments are not allowed")
        parts.append(seg)
    return "/".join(parts)


def format_smb_share_path(cfg: SmbConfig, share_rel_path: str = "") -> str:
    """Format an smb://host/share[/share_rel_path] URI from a share-relative path."""
    clean_host = cfg.host.strip()
    clean_share = cfg.share.strip("/\\")
    rel = normalize_smb_subpath(share_rel_path)
    if rel:
        return f"smb://{clean_host}/{clean_share}/{rel}"
    return f"smb://{clean_host}/{clean_share}"


def format_smb_uri(cfg: SmbConfig, extra_path: str = "") -> str:
    """Format a user-facing smb://host/share/subpath URI."""
    base = normalize_smb_subpath(cfg.subpath)
    extra = normalize_smb_subpath(extra_path)
    if base and extra:
        joined = f"{base}/{extra}"
    else:
        joined = extra or base
    return format_smb_share_path(cfg, joined)


def _parse_port(raw_port: str | int | None) -> int:
    try:
        port = int(str(raw_port or "445").strip())
    except ValueError:
        return 445
    return port if 1 <= port <= 65535 else 445


def get_archive_smb_subpaths(settings: Settings | None = None) -> tuple[str, str, str]:
    """Return (video_subpath, audio_subpath, thumbnail_subpath) for SMB archiving."""
    cfg = settings or get_settings()
    base = normalize_smb_subpath(get_setting("archive_smb_path", cfg))
    video_sub = normalize_smb_subpath(get_setting("archive_video_smb_path", cfg)) or base
    audio_sub = normalize_smb_subpath(get_setting("archive_audio_smb_path", cfg)) or base
    thumb_sub = normalize_smb_subpath(get_setting("archive_thumbnail_smb_path", cfg))
    return video_sub, audio_sub, thumb_sub


def get_smb_config(
    target: Literal["incoming", "archive"],
    settings: Settings | None = None,
) -> SmbConfig:
    """Load persisted SMB configuration for incoming or archive storage."""
    cfg = settings or get_settings()
    prefix = f"{target}_smb"
    host = get_setting(f"{prefix}_host", cfg).strip()
    port = _parse_port(get_setting(f"{prefix}_port", cfg))
    share = get_setting(f"{prefix}_share", cfg).strip().strip("/\\")
    subpath = normalize_smb_subpath(get_setting(f"{prefix}_path", cfg))
    username = get_setting(f"{prefix}_username", cfg).strip()
    password = get_setting(f"{prefix}_password", cfg)
    domain = get_setting(f"{prefix}_domain", cfg).strip()
    if not host or not share:
        raise ValueError(f"{target.capitalize()} SMB host and share must be configured.")
    return SmbConfig(
        host=host,
        port=port,
        share=share,
        subpath=subpath,
        username=username,
        password=password,
        domain=domain,
    )


def resolve_smb_config_from_request(
    req: Any,
    settings: Settings | None = None,
) -> SmbConfig:
    """Build an SmbConfig from an API request, falling back to saved encrypted password."""
    cfg = settings or get_settings()
    host = str(getattr(req, "host", "")).strip()
    share = str(getattr(req, "share", "")).strip().strip("/\\")
    if not host or not share:
        raise ValueError("SMB host and share are required.")
    if "/" in share or "\\" in share:
        raise ValueError("SMB share name should be just the share name, not a subfolder path.")
    password = getattr(req, "password", None)
    if password is None or password == "":
        password = get_setting(f"{req.target}_smb_password", cfg)
    return SmbConfig(
        host=host,
        port=_parse_port(getattr(req, "port", 445)),
        share=share,
        subpath=normalize_smb_subpath(str(getattr(req, "path", "") or "")),
        username=str(getattr(req, "username", "") or "").strip(),
        password=str(password or ""),
        domain=str(getattr(req, "domain", "") or "").strip(),
    )


def _smb_kwargs(cfg: SmbConfig) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "port": cfg.port,
        "connection_timeout": 15,
    }
    username = cfg.username.strip()
    domain = cfg.domain.strip()
    if username:
        if domain and "\\" not in username and "@" not in username:
            kwargs["username"] = f"{domain}\\{username}"
        else:
            kwargs["username"] = username
        kwargs["password"] = cfg.password
    return kwargs


def _unc_path(cfg: SmbConfig, *parts: str) -> str:
    clean_host = cfg.host.strip()
    clean_share = cfg.share.strip("/\\")
    segments: list[str] = []
    for raw in parts:
        norm = normalize_smb_subpath(raw)
        if norm:
            segments.extend(norm.split("/"))
    if segments:
        return f"\\\\{clean_host}\\{clean_share}\\" + "\\".join(segments)
    return f"\\\\{clean_host}\\{clean_share}"


def _is_ignored_entry(name: str) -> bool:
    if not name or name.startswith((".", "@")):
        return True
    return name.lower() in IGNORED_SMB_NAMES


def is_same_smb_share(a: SmbConfig, b: SmbConfig) -> bool:
    return (
        a.host.strip().lower() == b.host.strip().lower()
        and a.port == b.port
        and a.share.strip("/\\").lower() == b.share.strip("/\\").lower()
        and a.username.strip().lower() == b.username.strip().lower()
    )


def test_connection(cfg: SmbConfig) -> dict[str, Any]:
    """Verify connectivity and directory listing access for an SMB path."""
    unc = _unc_path(cfg, cfg.subpath)
    kwargs = _smb_kwargs(cfg)
    try:
        st = smbclient.stat(unc, **kwargs)
        if not py_stat.S_ISDIR(st.st_mode):
            raise RuntimeError(f"SMB path is not a directory: {format_smb_uri(cfg)}")
        with smbclient.scandir(unc, **kwargs) as entries:
            for _ in entries:
                break
    except Exception as exc:
        if isinstance(exc, RuntimeError):
            raise
        raise RuntimeError(f"Could not connect to {format_smb_uri(cfg)}: {exc}") from exc

    uri = format_smb_uri(cfg)
    return {"ok": True, "uri": uri, "message": f"Connected to {uri}"}


def browse_dir(cfg: SmbConfig, subpath: str = "") -> dict[str, Any]:
    """List subdirectories inside an SMB share at the given relative subpath."""
    clean = normalize_smb_subpath(subpath)
    target_unc = _unc_path(cfg, clean)
    kwargs = _smb_kwargs(cfg)
    try:
        if not smbclient.path.isdir(target_unc, **kwargs):
            raise FileNotFoundError(
                f"SMB directory not found: {format_smb_share_path(cfg, clean)}"
            )
        dirs: list[dict[str, object]] = []
        with smbclient.scandir(target_unc, **kwargs) as entries:
            for entry in entries:
                if _is_ignored_entry(entry.name) or not entry.is_dir():
                    continue
                child_rel = f"{clean}/{entry.name}" if clean else entry.name
                dirs.append(
                    {
                        "name": entry.name,
                        "path": child_rel,
                        "writable": True,
                    }
                )
    except FileNotFoundError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Failed to browse SMB folder: {exc}") from exc

    dirs.sort(key=lambda d: str(d["name"]).lower())
    parent_path: str | None = None
    if clean:
        parent_path = clean.rsplit("/", 1)[0] if "/" in clean else ""

    return {
        "current_path": clean,
        "display_path": format_smb_share_path(cfg, clean),
        "parent_path": parent_path,
        "writable": True,
        "directories": dirs,
    }


def create_subdir(cfg: SmbConfig, parent_subpath: str, folder_name: str) -> str:
    """Create a subfolder inside an SMB share."""
    raw_name = (folder_name or "").strip()
    if not raw_name or "/" in raw_name or "\\" in raw_name or raw_name in (".", ".."):
        raise ValueError("Invalid folder name")
    if raw_name.startswith("."):
        raise ValueError("Folder name cannot start with '.'")

    clean_name = sanitize_filename(raw_name, fallback="")
    if not clean_name:
        raise ValueError("Invalid folder name")

    clean_parent = normalize_smb_subpath(parent_subpath)
    parent_unc = _unc_path(cfg, clean_parent)
    kwargs = _smb_kwargs(cfg)
    try:
        if not smbclient.path.isdir(parent_unc, **kwargs):
            raise FileNotFoundError(f"Parent SMB directory not found: {clean_parent or '/'}")
        new_subpath = f"{clean_parent}/{clean_name}" if clean_parent else clean_name
        smbclient.makedirs(_unc_path(cfg, new_subpath), exist_ok=True, **kwargs)
        return new_subpath
    except (FileNotFoundError, ValueError):
        raise
    except Exception as exc:
        raise RuntimeError(f"Failed to create SMB folder: {exc}") from exc


def _entry_size_and_mtime(entry: Any) -> tuple[int, float]:
    info = getattr(entry, "smb_info", None)
    if info is not None and hasattr(info, "end_of_file") and hasattr(info, "last_write_time"):
        mtime_dt = info.last_write_time
        if isinstance(mtime_dt, datetime):
            if mtime_dt.tzinfo is None:
                mtime_dt = mtime_dt.replace(tzinfo=timezone.utc)
            return int(info.end_of_file), mtime_dt.timestamp()
    st = entry.stat()
    return int(st.st_size), float(st.st_mtime)


def list_incoming_files(
    cfg: SmbConfig,
    kind: Literal["video", "audio", "all"] = "all",
    max_depth: int = 5,
) -> list[dict[str, object]]:
    """List video and/or audio files recursively inside the configured SMB incoming path."""
    base_sub = normalize_smb_subpath(cfg.subpath)
    root_unc = _unc_path(cfg, base_sub)
    kwargs = _smb_kwargs(cfg)

    try:
        if not smbclient.path.isdir(root_unc, **kwargs):
            return []
    except Exception as exc:
        raise RuntimeError(f"Cannot access SMB incoming folder ({format_smb_uri(cfg)}): {exc}") from exc

    items: list[dict[str, object]] = []

    def walk(current_sub: str, rel_prefix: str, depth: int) -> None:
        unc = _unc_path(cfg, current_sub)
        with smbclient.scandir(unc, **kwargs) as entries:
            for entry in entries:
                if _is_ignored_entry(entry.name):
                    continue
                rel = f"{rel_prefix}/{entry.name}" if rel_prefix else entry.name
                if entry.is_dir():
                    if depth < max_depth:
                        next_sub = f"{current_sub}/{entry.name}" if current_sub else entry.name
                        walk(next_sub, rel, depth + 1)
                    continue
                if not entry.is_file():
                    continue
                ext = Path(entry.name).suffix.lower()
                file_kind: str | None = None
                if ext in VIDEO_EXTENSIONS:
                    file_kind = "video"
                elif ext in AUDIO_EXTENSIONS:
                    file_kind = "audio"
                if file_kind is None:
                    continue
                if kind != "all" and file_kind != kind:
                    continue

                size_bytes, mtime = _entry_size_and_mtime(entry)
                items.append(
                    {
                        "relative_path": rel,
                        "name": entry.name,
                        "kind": file_kind,
                        "size_bytes": size_bytes,
                        "modified_at": datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat(),
                    }
                )

    try:
        walk(base_sub, "", 0)
    except Exception as exc:
        raise RuntimeError(f"Error scanning SMB incoming folder: {exc}") from exc

    items.sort(key=lambda item: str(item["modified_at"]), reverse=True)
    return items


def stat_incoming_file(cfg: SmbConfig, rel_path: str) -> dict[str, object]:
    """Validate and stat an incoming file on the configured SMB share."""
    clean_rel = normalize_smb_subpath(rel_path)
    if not clean_rel:
        raise ValueError("Invalid incoming file path")
    unc = _unc_path(cfg, cfg.subpath, clean_rel)
    kwargs = _smb_kwargs(cfg)
    try:
        st = smbclient.stat(unc, **kwargs)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Incoming SMB file not found: {clean_rel}") from exc
    except OSError as exc:
        if getattr(exc, "errno", None) == 2:
            raise FileNotFoundError(f"Incoming SMB file not found: {clean_rel}") from exc
        raise RuntimeError(f"Failed to access SMB incoming file '{clean_rel}': {exc}") from exc

    if py_stat.S_ISDIR(st.st_mode):
        raise ValueError("Incoming path points to a directory, not a file")

    return {
        "relative_path": clean_rel,
        "name": Path(clean_rel).name,
        "size_bytes": int(st.st_size),
    }


def download_to_staging(cfg: SmbConfig, rel_path: str, dest_path: Path) -> Path:
    """Stream a file from the SMB incoming share to a local staging path."""
    clean_rel = normalize_smb_subpath(rel_path)
    unc = _unc_path(cfg, cfg.subpath, clean_rel)
    kwargs = _smb_kwargs(cfg)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with smbclient.open_file(unc, mode="rb", **kwargs) as src_f:
            with dest_path.open("wb") as out_f:
                while True:
                    chunk = src_f.read(STREAM_CHUNK_SIZE)
                    if not chunk:
                        break
                    out_f.write(chunk)
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download '{clean_rel}' from SMB: {exc}") from exc
    return dest_path


def remove_incoming_file(cfg: SmbConfig, rel_path: str) -> None:
    """Delete a file on the SMB incoming share if it exists."""
    clean_rel = normalize_smb_subpath(rel_path)
    if not clean_rel:
        return
    unc = _unc_path(cfg, cfg.subpath, clean_rel)
    kwargs = _smb_kwargs(cfg)
    try:
        smbclient.remove(unc, **kwargs)
    except FileNotFoundError:
        pass


def archive_to_smb(
    archive_cfg: SmbConfig,
    sermon_date: str,
    title: str,
    video_local_path: Path | None,
    audio_local_path: Path | None,
    incoming_smb_cfg: SmbConfig | None = None,
    video_smb_rel: str | None = None,
    audio_smb_rel: str | None = None,
    video_subpath: str | None = None,
    audio_subpath: str | None = None,
    thumbnail_local_path: Path | None = None,
    thumbnail_subpath: str = "",
) -> tuple[str, str, str, str]:
    """Move & rename video, audio, and optional thumbnail into SMB {subpath}/YYYY/YYYY-MM-DD - Title.<ext>."""
    arch_kwargs = _smb_kwargs(archive_cfg)
    same_share = bool(
        incoming_smb_cfg is not None and is_same_smb_share(incoming_smb_cfg, archive_cfg)
    )

    # Validate sources exist before writing destination files
    if video_smb_rel and same_share and incoming_smb_cfg is not None:
        stat_incoming_file(incoming_smb_cfg, video_smb_rel)
    elif not video_local_path or not video_local_path.is_file():
        raise FileNotFoundError(f"Video file missing before SMB archive: {video_local_path}")

    if audio_smb_rel and same_share and incoming_smb_cfg is not None:
        stat_incoming_file(incoming_smb_cfg, audio_smb_rel)
    elif not audio_local_path or not audio_local_path.is_file():
        raise FileNotFoundError(f"Audio file missing before SMB archive: {audio_local_path}")

    year = sermon_date.split("-", 1)[0]
    safe_title = sanitize_filename(title)
    base_name = f"{sermon_date} - {safe_title}"
    default_base = normalize_smb_subpath(archive_cfg.subpath)
    eff_video_base = (
        normalize_smb_subpath(video_subpath) if video_subpath is not None else default_base
    )
    eff_audio_base = (
        normalize_smb_subpath(audio_subpath) if audio_subpath is not None else default_base
    )
    eff_thumb_base = normalize_smb_subpath(thumbnail_subpath)

    def _transfer(base_sub: str, local_p: Path | None, smb_rel: str | None) -> tuple[str, str]:
        year_sub = f"{base_sub}/{year}" if base_sub else year
        smbclient.makedirs(_unc_path(archive_cfg, year_sub), exist_ok=True, **arch_kwargs)

        ext = Path(smb_rel).suffix if smb_rel else (local_p.suffix if local_p else "")
        candidate_name = f"{base_name}{ext}"
        dest_sub = f"{year_sub}/{candidate_name}"
        suffix_num = 2
        while smbclient.path.exists(_unc_path(archive_cfg, dest_sub), **arch_kwargs):
            candidate_name = f"{base_name} ({suffix_num}){ext}"
            dest_sub = f"{year_sub}/{candidate_name}"
            suffix_num += 1
        dest_unc = _unc_path(archive_cfg, dest_sub)

        if smb_rel and same_share and incoming_smb_cfg is not None:
            src_unc = _unc_path(incoming_smb_cfg, incoming_smb_cfg.subpath, smb_rel)
            smbclient.rename(src_unc, dest_unc, **arch_kwargs)
        else:
            assert local_p is not None
            with local_p.open("rb") as src_f:
                with smbclient.open_file(dest_unc, mode="wb", **arch_kwargs) as dst_f:
                    while True:
                        chunk = src_f.read(STREAM_CHUNK_SIZE)
                        if not chunk:
                            break
                        dst_f.write(chunk)
            if smb_rel and incoming_smb_cfg is not None:
                remove_incoming_file(incoming_smb_cfg, smb_rel)
            local_p.unlink(missing_ok=True)

        return (
            format_smb_share_path(archive_cfg, year_sub),
            format_smb_share_path(archive_cfg, dest_sub),
        )

    video_year_uri, video_uri = _transfer(eff_video_base, video_local_path, video_smb_rel)
    _, audio_uri = _transfer(eff_audio_base, audio_local_path, audio_smb_rel)

    thumb_uri = ""
    if eff_thumb_base and thumbnail_local_path is not None and thumbnail_local_path.is_file():
        _, thumb_uri = _transfer(eff_thumb_base, thumbnail_local_path, None)

    return video_year_uri, video_uri, audio_uri, thumb_uri
