from __future__ import annotations

import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import UploadFile

from app.config import Settings, get_settings
from app.database import get_setting
from app.services import smb_storage
from app.template_engine import sanitize_filename

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".m4v", ".webm", ".avi"}
AUDIO_EXTENSIONS = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
YOUTUBE_THUMBNAIL_MAX_BYTES = 2 * 1024 * 1024
STREAM_CHUNK_SIZE = 1024 * 1024  # 1 MB


def get_allowed_storage_roots(settings: Settings | None = None) -> list[Path]:
    """Return deduplicated resolved root paths allowed for storage browsing/selection."""
    cfg = settings or get_settings()
    candidates = [
        cfg.storage_root_dir.resolve(),
        cfg.incoming_dir.resolve(),
        cfg.archive_dir.resolve(),
    ]
    roots: list[Path] = []
    for cand in candidates:
        if cand not in roots:
            roots.append(cand)
    return roots


def validate_storage_dir(path_str: str, settings: Settings | None = None) -> Path:
    """Resolve a user-supplied storage path and verify it resides inside allowed roots."""
    raw = (path_str or "").strip()
    if not raw:
        raise ValueError("Storage directory path cannot be empty")
    candidate = Path(raw).resolve()
    roots = get_allowed_storage_roots(settings)
    if not any(candidate.is_relative_to(root) for root in roots):
        allowed_desc = ", ".join(str(r) for r in roots)
        raise ValueError(
            f"Storage path '{candidate}' must be inside an allowed mount ({allowed_desc})"
        )
    return candidate


def get_incoming_storage_type(settings: Settings | None = None) -> Literal["local", "smb"]:
    cfg = settings or get_settings()
    raw = get_setting("incoming_storage_type", cfg).strip().lower()
    return "smb" if raw == "smb" else "local"


def get_archive_storage_type(settings: Settings | None = None) -> Literal["local", "smb"]:
    cfg = settings or get_settings()
    raw = get_setting("archive_storage_type", cfg).strip().lower()
    return "smb" if raw == "smb" else "local"


def get_effective_incoming_dir(settings: Settings | None = None) -> Path:
    cfg = settings or get_settings()
    override = get_setting("incoming_dir", cfg).strip()
    if override:
        try:
            return validate_storage_dir(override, cfg)
        except ValueError:
            pass
    return cfg.incoming_dir.resolve()


def _resolve_optional_archive_dir(
    setting_key: str,
    fallback_dir: Path | None,
    settings: Settings | None = None,
) -> Path | None:
    cfg = settings or get_settings()
    override = get_setting(setting_key, cfg).strip()
    if override:
        try:
            return validate_storage_dir(override, cfg)
        except ValueError:
            pass
    return fallback_dir


def get_effective_archive_dir(settings: Settings | None = None) -> Path:
    cfg = settings or get_settings()
    resolved = _resolve_optional_archive_dir("archive_dir", cfg.archive_dir.resolve(), cfg)
    return resolved if resolved is not None else cfg.archive_dir.resolve()


def get_effective_archive_video_dir(settings: Settings | None = None) -> Path:
    cfg = settings or get_settings()
    fallback = get_effective_archive_dir(cfg)
    resolved = _resolve_optional_archive_dir("archive_video_dir", fallback, cfg)
    return resolved if resolved is not None else fallback


def get_effective_archive_audio_dir(settings: Settings | None = None) -> Path:
    cfg = settings or get_settings()
    fallback = get_effective_archive_dir(cfg)
    resolved = _resolve_optional_archive_dir("archive_audio_dir", fallback, cfg)
    return resolved if resolved is not None else fallback


def get_effective_archive_thumbnail_dir(settings: Settings | None = None) -> Path | None:
    cfg = settings or get_settings()
    return _resolve_optional_archive_dir("archive_thumbnail_dir", None, cfg)


def list_storage_roots(settings: Settings | None = None) -> list[dict[str, object]]:
    """List mounted storage roots and immediate pool folders inside STORAGE_ROOT_DIR."""
    cfg = settings or get_settings()
    storage_root = cfg.storage_root_dir.resolve()
    entries: list[dict[str, object]] = []
    seen: set[Path] = set()

    def add_entry(path: Path, label: str) -> None:
        resolved = path.resolve()
        if resolved in seen:
            return
        seen.add(resolved)
        exists = resolved.is_dir()
        entries.append(
            {
                "name": label,
                "path": str(resolved),
                "exists": exists,
                "writable": exists and os.access(resolved, os.W_OK),
            }
        )

    if storage_root.is_dir():
        for child in sorted(storage_root.iterdir(), key=lambda p: p.name.lower()):
            if child.is_dir() and not child.name.startswith((".", "@")):
                add_entry(child, f"Pool: {child.name}")
        add_entry(storage_root, f"Storage Root ({storage_root.name})")

    add_entry(cfg.incoming_dir.resolve(), "Default Incoming")
    add_entry(cfg.archive_dir.resolve(), "Default Archive")
    return entries


def browse_storage_dir(path_str: str, settings: Settings | None = None) -> dict[str, object]:
    """Browse subdirectories within an allowed storage root."""
    cfg = settings or get_settings()
    target = validate_storage_dir(path_str, cfg)
    if not target.is_dir():
        raise FileNotFoundError(f"Directory not found: {target}")

    roots = get_allowed_storage_roots(cfg)
    parent = target.parent
    parent_path: str | None = None
    if parent != target and any(parent.is_relative_to(root) for root in roots):
        parent_path = str(parent)

    dirs: list[dict[str, object]] = []
    for child in sorted(target.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or child.name.startswith((".", "@")):
            continue
        dirs.append(
            {
                "name": child.name,
                "path": str(child.resolve()),
                "writable": os.access(child, os.W_OK),
            }
        )

    return {
        "current_path": str(target),
        "parent_path": parent_path,
        "writable": os.access(target, os.W_OK),
        "directories": dirs,
    }


def create_storage_subdir(
    parent_path: str, folder_name: str, settings: Settings | None = None
) -> Path:
    """Create a new subfolder inside an allowed storage directory."""
    cfg = settings or get_settings()
    parent = validate_storage_dir(parent_path, cfg)
    if not parent.is_dir():
        raise FileNotFoundError(f"Parent directory does not exist: {parent}")

    raw_name = (folder_name or "").strip()
    if not raw_name or "/" in raw_name or "\\" in raw_name or raw_name in (".", ".."):
        raise ValueError("Invalid folder name")
    if raw_name.startswith("."):
        raise ValueError("Folder name cannot start with '.'")

    clean_name = sanitize_filename(raw_name, fallback="")
    if not clean_name:
        raise ValueError("Invalid folder name")

    target = (parent / clean_name).resolve()
    if not target.is_relative_to(parent) or target == parent:
        raise ValueError("Invalid subfolder path")

    target.mkdir(parents=False, exist_ok=True)
    return target


def list_incoming_files(
    kind: Literal["video", "audio", "all"] = "all",
    settings: Settings | None = None,
) -> list[dict[str, object]]:
    """List video and/or audio files inside the effective incoming directory recursively."""
    cfg = settings or get_settings()
    if get_incoming_storage_type(cfg) == "smb":
        smb_cfg = smb_storage.get_smb_config("incoming", cfg)
        return smb_storage.list_incoming_files(smb_cfg, kind=kind)
    root = get_effective_incoming_dir(cfg)
    if not root.exists():
        return []

    items: list[dict[str, object]] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        # Skip hidden files or files inside hidden directories (e.g. @eaDir, .DS_Store)
        rel_parts = path.relative_to(root).parts
        if any(part.startswith(".") or part.startswith("@") for part in rel_parts):
            continue

        ext = path.suffix.lower()
        file_kind: str | None = None
        if ext in VIDEO_EXTENSIONS:
            file_kind = "video"
        elif ext in AUDIO_EXTENSIONS:
            file_kind = "audio"

        if file_kind is None:
            continue
        if kind != "all" and file_kind != kind:
            continue

        stat = path.stat()
        items.append(
            {
                "relative_path": path.relative_to(root).as_posix(),
                "name": path.name,
                "kind": file_kind,
                "size_bytes": stat.st_size,
                "modified_at": datetime.fromtimestamp(
                    stat.st_mtime, tz=timezone.utc
                ).isoformat(),
            }
        )

    items.sort(key=lambda item: str(item["modified_at"]), reverse=True)
    return items


def resolve_incoming_path(rel_path: str, settings: Settings | None = None) -> Path:
    """Safely resolve a relative path inside the effective incoming dir, rejecting traversal."""
    cfg = settings or get_settings()
    root = get_effective_incoming_dir(cfg)
    candidate = (root / rel_path).resolve()
    if not candidate.is_relative_to(root) or candidate == root:
        raise ValueError("Invalid incoming file path")
    if not candidate.is_file():
        raise FileNotFoundError(f"Incoming file not found: {rel_path}")
    return candidate


def resolve_staging_path(staging_path: str, settings: Settings | None = None) -> Path:
    """Safely resolve an uploaded file inside TMP_UPLOAD_DIR/staging."""
    cfg = settings or get_settings()
    staging_root = cfg.staging_dir.resolve()
    candidate = Path(staging_path).resolve()
    if not candidate.is_relative_to(staging_root) or candidate == staging_root:
        raise ValueError("Invalid staged upload path")
    if not candidate.is_file():
        raise FileNotFoundError(f"Uploaded file not found: {staging_path}")
    return candidate


async def save_streaming_upload(
    upload_file: UploadFile,
    category: Literal["video", "audio", "thumbnail"],
    settings: Settings | None = None,
) -> dict[str, object]:
    """Stream an uploaded file to disk in 1 MB chunks without loading into RAM."""
    cfg = settings or get_settings()
    cfg.ensure_directories()

    original_name = Path(upload_file.filename or "upload.bin").name
    ext = Path(original_name).suffix.lower()

    allowed = {
        "video": VIDEO_EXTENSIONS,
        "audio": AUDIO_EXTENSIONS,
        "thumbnail": IMAGE_EXTENSIONS,
    }[category]
    if ext not in allowed:
        raise ValueError(
            f"Unsupported {category} extension '{ext or 'none'}'. Allowed: {', '.join(sorted(allowed))}"
        )

    safe_stem = sanitize_filename(Path(original_name).stem, fallback=category)
    dest = (cfg.staging_dir / f"{uuid.uuid4().hex}_{safe_stem}{ext}").resolve()

    size_bytes = 0
    try:
        with dest.open("wb") as out_f:
            while True:
                chunk = await upload_file.read(STREAM_CHUNK_SIZE)
                if not chunk:
                    break
                out_f.write(chunk)
                size_bytes += len(chunk)
    except Exception:
        dest.unlink(missing_ok=True)
        raise

    if size_bytes == 0:
        dest.unlink(missing_ok=True)
        raise ValueError("Uploaded file is empty")

    warning: str | None = None
    if category == "thumbnail" and size_bytes > YOUTUBE_THUMBNAIL_MAX_BYTES:
        mb = size_bytes / (1024 * 1024)
        warning = (
            f"Thumbnail is {mb:.2f} MB. YouTube Data API rejects thumbnails over 2 MB; "
            "it may fail on YouTube unless compressed."
        )

    return {
        "staging_path": str(dest),
        "original_name": original_name,
        "category": category,
        "size_bytes": size_bytes,
        "warning": warning,
    }


def _move_into_year_folder(
    src_path: Path,
    archive_root: Path,
    year: str,
    base_name: str,
) -> Path:
    year_dir = archive_root / year
    year_dir.mkdir(parents=True, exist_ok=True)
    ext = src_path.suffix
    dest = year_dir / f"{base_name}{ext}"
    suffix_num = 2
    while dest.exists():
        dest = year_dir / f"{base_name} ({suffix_num}){ext}"
        suffix_num += 1
    shutil.move(str(src_path), str(dest))
    return dest


def archive_sermon_media(
    sermon_date: str,
    title: str,
    video_path: Path,
    audio_path: Path,
    settings: Settings | None = None,
    thumbnail_path: Path | None = None,
) -> tuple[Path, Path, Path, Path | None]:
    """Move & rename video, audio, and optional thumbnail into <root>/YYYY/YYYY-MM-DD - Title.<ext>."""
    cfg = settings or get_settings()
    cfg.ensure_directories()

    if not video_path.is_file():
        raise FileNotFoundError(f"Video file missing before archive: {video_path}")
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file missing before archive: {audio_path}")

    year = sermon_date.split("-", 1)[0]
    safe_title = sanitize_filename(title)
    base_name = f"{sermon_date} - {safe_title}"

    video_dest = _move_into_year_folder(
        video_path, get_effective_archive_video_dir(cfg), year, base_name
    )
    audio_dest = _move_into_year_folder(
        audio_path, get_effective_archive_audio_dir(cfg), year, base_name
    )

    thumb_dest: Path | None = None
    thumb_root = get_effective_archive_thumbnail_dir(cfg)
    if thumb_root is not None and thumbnail_path is not None and thumbnail_path.is_file():
        thumb_dest = _move_into_year_folder(thumbnail_path, thumb_root, year, base_name)

    return video_dest.parent, video_dest, audio_dest, thumb_dest


def cleanup_staging_file(path_str: str | None, settings: Settings | None = None) -> None:
    """Delete a temporary staged file if it resides inside TMP_UPLOAD_DIR/staging."""
    if not path_str:
        return
    cfg = settings or get_settings()
    staging_root = cfg.staging_dir.resolve()
    candidate = Path(path_str).resolve()
    if candidate.is_relative_to(staging_root) and candidate != staging_root:
        candidate.unlink(missing_ok=True)
