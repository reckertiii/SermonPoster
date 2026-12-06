from __future__ import annotations

import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import UploadFile

from app.config import Settings, get_settings
from app.template_engine import sanitize_filename

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".m4v", ".webm", ".avi"}
AUDIO_EXTENSIONS = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
YOUTUBE_THUMBNAIL_MAX_BYTES = 2 * 1024 * 1024
STREAM_CHUNK_SIZE = 1024 * 1024  # 1 MB


def list_incoming_files(
    kind: Literal["video", "audio", "all"] = "all",
    settings: Settings | None = None,
) -> list[dict[str, object]]:
    """List video and/or audio files inside INCOMING_DIR recursively."""
    cfg = settings or get_settings()
    root = cfg.incoming_dir.resolve()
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
    """Safely resolve a relative path inside INCOMING_DIR, rejecting traversal."""
    cfg = settings or get_settings()
    root = cfg.incoming_dir.resolve()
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


def archive_sermon_media(
    sermon_date: str,
    title: str,
    video_path: Path,
    audio_path: Path,
    settings: Settings | None = None,
) -> tuple[Path, Path, Path]:
    """Move & rename video and audio into /archive/YYYY/YYYY-MM-DD - Title/."""
    cfg = settings or get_settings()
    cfg.ensure_directories()

    if not video_path.is_file():
        raise FileNotFoundError(f"Video file missing before archive: {video_path}")
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file missing before archive: {audio_path}")

    year = sermon_date.split("-", 1)[0]
    safe_title = sanitize_filename(title)
    base_folder_name = f"{sermon_date} - {safe_title}"
    year_dir = cfg.archive_dir.resolve() / year
    year_dir.mkdir(parents=True, exist_ok=True)

    target_dir = year_dir / base_folder_name
    suffix_num = 2
    while target_dir.exists():
        target_dir = year_dir / f"{base_folder_name} ({suffix_num})"
        suffix_num += 1
    target_dir.mkdir(parents=True, exist_ok=False)

    video_dest = target_dir / f"{base_folder_name} - Video{video_path.suffix}"
    audio_dest = target_dir / f"{base_folder_name} - Audio{audio_path.suffix}"

    shutil.move(str(video_path), str(video_dest))
    shutil.move(str(audio_path), str(audio_dest))

    return target_dir, video_dest, audio_dest


def cleanup_staging_file(path_str: str | None, settings: Settings | None = None) -> None:
    """Delete a temporary staged file if it resides inside TMP_UPLOAD_DIR/staging."""
    if not path_str:
        return
    cfg = settings or get_settings()
    staging_root = cfg.staging_dir.resolve()
    candidate = Path(path_str).resolve()
    if candidate.is_relative_to(staging_root) and candidate != staging_root:
        candidate.unlink(missing_ok=True)
