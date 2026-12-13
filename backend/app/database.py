from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.config import Settings, get_settings
from app.security import SecretBox, hash_password
from app.template_engine import DEFAULT_CHURCH_NAME, DEFAULT_FOOTER_TEMPLATE

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'volunteer')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS speakers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    is_encrypted INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    current_stage TEXT NOT NULL,
    progress_percent INTEGER NOT NULL DEFAULT 0,
    title TEXT NOT NULL,
    sermon_date TEXT NOT NULL,
    sermon_time TEXT NOT NULL DEFAULT '09:00',
    speaker_name TEXT NOT NULL,
    speaker_title TEXT NOT NULL DEFAULT '',
    speakers_json TEXT NOT NULL DEFAULT '[]',
    is_guest_speaker INTEGER NOT NULL DEFAULT 0,
    scripture TEXT NOT NULL DEFAULT '',
    scriptures_json TEXT NOT NULL DEFAULT '[]',
    topics_json TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    playlist_id TEXT NOT NULL DEFAULT '',
    playlist_name TEXT NOT NULL DEFAULT '',
    create_new_playlist INTEGER NOT NULL DEFAULT 0,
    visibility TEXT NOT NULL DEFAULT 'private',
    nucleus_privacy TEXT NOT NULL DEFAULT 'public',
    nucleus_playlist_position TEXT NOT NULL DEFAULT 'Add to Bottom',
    nucleus_include_in_podcast INTEGER NOT NULL DEFAULT 1,
    video_source TEXT NOT NULL,
    video_path TEXT NOT NULL,
    audio_source TEXT NOT NULL,
    audio_path TEXT NOT NULL,
    thumbnail_path TEXT,
    rendered_title TEXT NOT NULL,
    rendered_description TEXT NOT NULL,
    youtube_status TEXT NOT NULL DEFAULT 'pending',
    youtube_video_id TEXT NOT NULL DEFAULT '',
    youtube_url TEXT NOT NULL DEFAULT '',
    youtube_error TEXT NOT NULL DEFAULT '',
    nucleus_status TEXT NOT NULL DEFAULT 'pending',
    nucleus_sermon_url TEXT NOT NULL DEFAULT '',
    nucleus_error TEXT NOT NULL DEFAULT '',
    archive_status TEXT NOT NULL DEFAULT 'pending',
    archive_dir TEXT NOT NULL DEFAULT '',
    archive_video_path TEXT NOT NULL DEFAULT '',
    archive_audio_path TEXT NOT NULL DEFAULT '',
    archive_thumbnail_path TEXT NOT NULL DEFAULT '',
    archive_error TEXT NOT NULL DEFAULT '',
    logs_json TEXT NOT NULL DEFAULT '[]',
    screenshots_json TEXT NOT NULL DEFAULT '[]',
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

DEFAULT_SETTINGS_VALUES: dict[str, tuple[str, bool]] = {
    "church_name": (DEFAULT_CHURCH_NAME, False),
    "footer_template": (DEFAULT_FOOTER_TEMPLATE, False),
    "youtube_default_visibility": ("private", False),
    "nucleus_url": ("https://app.nucleus.church/accounts/sign-in", False),
    "nucleus_email": ("", False),
    "nucleus_password": ("", True),
    "nucleus_default_privacy": ("public", False),
    "nucleus_default_service_time": ("09:00", False),
    "nucleus_default_bible_version": ("NIV", False),
    "nucleus_default_playlist_position": ("Add to Bottom", False),
    "nucleus_include_in_podcast_default": ("true", False),
    "youtube_client_id": ("", False),
    "youtube_client_secret": ("", True),
    "youtube_token_json": ("", True),
    "youtube_pending_oauth_json": ("", True),
    "incoming_dir": ("", False),
    "archive_dir": ("", False),
    "incoming_storage_type": ("local", False),
    "incoming_smb_host": ("", False),
    "incoming_smb_port": ("445", False),
    "incoming_smb_share": ("", False),
    "incoming_smb_path": ("", False),
    "incoming_smb_username": ("", False),
    "incoming_smb_password": ("", True),
    "incoming_smb_domain": ("", False),
    "archive_storage_type": ("local", False),
    "archive_smb_host": ("", False),
    "archive_smb_port": ("445", False),
    "archive_smb_share": ("", False),
    "archive_smb_path": ("", False),
    "archive_smb_username": ("", False),
    "archive_smb_password": ("", True),
    "archive_smb_domain": ("", False),
    "archive_video_dir": ("", False),
    "archive_audio_dir": ("", False),
    "archive_thumbnail_dir": ("", False),
    "archive_video_smb_path": ("", False),
    "archive_audio_smb_path": ("", False),
    "archive_thumbnail_smb_path": ("", False),
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_db(settings: Settings | None = None) -> Iterator[sqlite3.Connection]:
    cfg = settings or get_settings()
    cfg.ensure_directories()
    conn = sqlite3.connect(str(cfg.db_path), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(settings: Settings | None = None) -> None:
    """Create tables, seed initial accounts/speakers/settings, and recover crashed jobs."""
    cfg = settings or get_settings()
    now = utc_now_iso()
    with get_db(cfg) as conn:
        conn.executescript(SCHEMA_SQL)

        speaker_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(speakers)").fetchall()
        }
        if "title" not in speaker_cols:
            conn.execute("ALTER TABLE speakers ADD COLUMN title TEXT NOT NULL DEFAULT ''")

        job_cols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()}
        job_migrations = [
            ("speaker_title", "TEXT NOT NULL DEFAULT ''"),
            ("speakers_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("sermon_time", "TEXT NOT NULL DEFAULT '09:00'"),
            ("nucleus_privacy", "TEXT NOT NULL DEFAULT 'public'"),
            ("nucleus_playlist_position", "TEXT NOT NULL DEFAULT 'Add to Bottom'"),
            ("nucleus_include_in_podcast", "INTEGER NOT NULL DEFAULT 1"),
            ("scriptures_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("topics_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("archive_thumbnail_path", "TEXT NOT NULL DEFAULT ''"),
        ]
        for col_name, col_def in job_migrations:
            if col_name not in job_cols:
                conn.execute(f"ALTER TABLE jobs ADD COLUMN {col_name} {col_def}")

        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count == 0:
            conn.execute(
                "INSERT INTO users (username, password_hash, role, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                ("admin", hash_password(cfg.default_admin_password), "admin", now, now),
            )
            conn.execute(
                "INSERT INTO users (username, password_hash, role, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                ("volunteer", hash_password(cfg.default_volunteer_password), "volunteer", now, now),
            )

        speaker_count = conn.execute("SELECT COUNT(*) FROM speakers").fetchone()[0]
        if speaker_count == 0:
            conn.execute(
                "INSERT INTO speakers (name, active, created_at) VALUES (?, 1, ?)",
                ("Kristy Harrison", now),
            )

        for key, (val, is_enc) in DEFAULT_SETTINGS_VALUES.items():
            existing = conn.execute("SELECT key FROM settings WHERE key = ?", (key,)).fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO settings (key, value, is_encrypted, updated_at) VALUES (?, ?, ?, ?)",
                    (key, val, 1 if is_enc else 0, now),
                )

        conn.execute(
            "UPDATE settings SET value = ?, updated_at = ? WHERE key = 'nucleus_url' AND value = ?",
            (
                "https://app.nucleus.church/accounts/sign-in",
                now,
                "https://app.nucleus.church/login",
            ),
        )

        # Recover any job left in running state due to container restart
        running_rows = conn.execute(
            "SELECT id, current_stage, logs_json FROM jobs WHERE status = 'running'"
        ).fetchall()
        for row in running_rows:
            logs = _safe_load_json_list(row["logs_json"])
            logs.append(
                {
                    "timestamp": now,
                    "level": "error",
                    "stage": row["current_stage"],
                    "message": "Job interrupted by server restart. Use Retry to continue.",
                }
            )
            stage_col = {
                "youtube": "youtube_status",
                "nucleus": "nucleus_status",
                "archive": "archive_status",
            }.get(row["current_stage"])
            if stage_col:
                conn.execute(
                    f"UPDATE jobs SET status = 'failed', {stage_col} = 'failed', logs_json = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(logs), now, row["id"]),
                )
            else:
                conn.execute(
                    "UPDATE jobs SET status = 'failed', logs_json = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(logs), now, row["id"]),
                )


def _safe_load_json_list(raw: str | None) -> list[Any]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def get_setting(key: str, settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    with get_db(cfg) as conn:
        row = conn.execute(
            "SELECT value, is_encrypted FROM settings WHERE key = ?", (key,)
        ).fetchone()
    if row is None:
        return ""
    if row["is_encrypted"]:
        return SecretBox(cfg).decrypt(row["value"])
    return row["value"]


def set_setting(
    key: str, value: str, is_encrypted: bool = False, settings: Settings | None = None
) -> None:
    cfg = settings or get_settings()
    now = utc_now_iso()
    stored = SecretBox(cfg).encrypt(value) if (is_encrypted and value) else value
    with get_db(cfg) as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value, is_encrypted, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                is_encrypted = excluded.is_encrypted,
                updated_at = excluded.updated_at
            """,
            (key, stored, 1 if is_encrypted else 0, now),
        )


def get_all_settings_masked(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    with get_db(cfg) as conn:
        rows = conn.execute("SELECT key, value, is_encrypted FROM settings").fetchall()
    raw_map = {r["key"]: r for r in rows}

    def plain(k: str, default: str = "") -> str:
        row = raw_map.get(k)
        return row["value"] if row else default

    def has_secret(k: str) -> bool:
        row = raw_map.get(k)
        if not row or not row["value"]:
            return False
        if row["is_encrypted"]:
            return bool(SecretBox(cfg).decrypt(row["value"]))
        return bool(row["value"])

    incoming_override = plain("incoming_dir", "").strip()
    archive_override = plain("archive_dir", "").strip()
    archive_video_override = plain("archive_video_dir", "").strip()
    archive_audio_override = plain("archive_audio_dir", "").strip()
    archive_thumb_override = plain("archive_thumbnail_dir", "").strip()
    incoming_type = plain("incoming_storage_type", "local").strip() or "local"
    archive_type = plain("archive_storage_type", "local").strip() or "local"

    def format_smb_uri(prefix: str, subpath_override: str | None = None) -> str:
        host = plain(f"{prefix}_smb_host", "").strip()
        share = plain(f"{prefix}_smb_share", "").strip().strip("/\\")
        raw_sub = plain(f"{prefix}_smb_path", "") if subpath_override is None else subpath_override
        sub = raw_sub.replace("\\", "/").strip("/")
        if not host or not share:
            return "smb://(not configured)"
        return f"smb://{host}/{share}/{sub}" if sub else f"smb://{host}/{share}"

    def resolve_local_archive(override: str, fallback_override: str) -> str:
        chosen = override or fallback_override
        return str(Path(chosen).resolve()) if chosen else str(cfg.archive_dir.resolve())

    archive_smb_base = plain("archive_smb_path", "").replace("\\", "/").strip("/")
    archive_video_smb = plain("archive_video_smb_path", "").replace("\\", "/").strip("/")
    archive_audio_smb = plain("archive_audio_smb_path", "").replace("\\", "/").strip("/")
    archive_thumb_smb = plain("archive_thumbnail_smb_path", "").replace("\\", "/").strip("/")

    effective_incoming = (
        format_smb_uri("incoming")
        if incoming_type == "smb"
        else (
            str(Path(incoming_override).resolve())
            if incoming_override
            else str(cfg.incoming_dir.resolve())
        )
    )
    effective_archive = (
        format_smb_uri("archive")
        if archive_type == "smb"
        else resolve_local_archive(archive_override, "")
    )
    effective_archive_video = (
        format_smb_uri("archive", archive_video_smb or archive_smb_base)
        if archive_type == "smb"
        else resolve_local_archive(archive_video_override, archive_override)
    )
    effective_archive_audio = (
        format_smb_uri("archive", archive_audio_smb or archive_smb_base)
        if archive_type == "smb"
        else resolve_local_archive(archive_audio_override, archive_override)
    )
    effective_archive_thumbnail = (
        (format_smb_uri("archive", archive_thumb_smb) if archive_thumb_smb else "")
        if archive_type == "smb"
        else (str(Path(archive_thumb_override).resolve()) if archive_thumb_override else "")
    )

    nuc_priv = plain("nucleus_default_privacy", "public").strip().lower()
    if nuc_priv not in ("public", "hidden", "private"):
        nuc_priv = "public"
    nuc_pos = plain("nucleus_default_playlist_position", "Add to Bottom").strip()
    if nuc_pos not in ("Add to Bottom", "Add to Top"):
        nuc_pos = "Add to Bottom"
    ai_provider = plain("ai_vision_provider", "ollama").strip().lower()
    if ai_provider not in ("ollama", "openai_compat"):
        ai_provider = "ollama"

    return {
        "church_name": plain("church_name", DEFAULT_CHURCH_NAME),
        "footer_template": plain("footer_template", DEFAULT_FOOTER_TEMPLATE),
        "youtube_default_visibility": plain("youtube_default_visibility", "private"),
        "nucleus_url": plain("nucleus_url", "https://app.nucleus.church/accounts/sign-in"),
        "nucleus_email": plain("nucleus_email", ""),
        "has_nucleus_password": has_secret("nucleus_password"),
        "nucleus_default_privacy": nuc_priv,
        "nucleus_default_service_time": plain("nucleus_default_service_time", "09:00") or "09:00",
        "nucleus_default_bible_version": plain("nucleus_default_bible_version", "NIV") or "NIV",
        "nucleus_default_playlist_position": nuc_pos,
        "nucleus_include_in_podcast_default": (
            plain("nucleus_include_in_podcast_default", "true").strip().lower() != "false"
        ),
        "ai_vision_enabled": (
            plain("ai_vision_enabled", "false").strip().lower() == "true"
        ),
        "ai_vision_provider": ai_provider,
        "ai_vision_base_url": plain("ai_vision_base_url", ""),
        "ai_vision_model": plain("ai_vision_model", "qwen2.5vl:7b") or "qwen2.5vl:7b",
        "has_ai_vision_api_key": has_secret("ai_vision_api_key"),
        "youtube_client_id": plain("youtube_client_id", ""),
        "has_youtube_client_secret": has_secret("youtube_client_secret"),
        "has_youtube_token": has_secret("youtube_token_json"),
        "incoming_dir": incoming_override,
        "archive_dir": archive_override,
        "archive_video_dir": archive_video_override,
        "archive_audio_dir": archive_audio_override,
        "archive_thumbnail_dir": archive_thumb_override,
        "effective_incoming_dir": effective_incoming,
        "effective_archive_dir": effective_archive,
        "effective_archive_video_dir": effective_archive_video,
        "effective_archive_audio_dir": effective_archive_audio,
        "effective_archive_thumbnail_dir": effective_archive_thumbnail,
        "storage_root_dir": str(cfg.storage_root_dir.resolve()),
        "incoming_storage_type": incoming_type,
        "incoming_smb_host": plain("incoming_smb_host", ""),
        "incoming_smb_port": plain("incoming_smb_port", "445") or "445",
        "incoming_smb_share": plain("incoming_smb_share", ""),
        "incoming_smb_path": plain("incoming_smb_path", ""),
        "incoming_smb_username": plain("incoming_smb_username", ""),
        "has_incoming_smb_password": has_secret("incoming_smb_password"),
        "incoming_smb_domain": plain("incoming_smb_domain", ""),
        "archive_storage_type": archive_type,
        "archive_smb_host": plain("archive_smb_host", ""),
        "archive_smb_port": plain("archive_smb_port", "445") or "445",
        "archive_smb_share": plain("archive_smb_share", ""),
        "archive_smb_path": plain("archive_smb_path", ""),
        "archive_video_smb_path": archive_video_smb,
        "archive_audio_smb_path": archive_audio_smb,
        "archive_thumbnail_smb_path": archive_thumb_smb,
        "archive_smb_username": plain("archive_smb_username", ""),
        "has_archive_smb_password": has_secret("archive_smb_password"),
        "archive_smb_domain": plain("archive_smb_domain", ""),
    }


def row_to_job_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["is_guest_speaker"] = bool(data["is_guest_speaker"])
    data["create_new_playlist"] = bool(data["create_new_playlist"])
    data["nucleus_include_in_podcast"] = bool(data.get("nucleus_include_in_podcast", 1))
    data["sermon_time"] = data.get("sermon_time") or "09:00"
    data["nucleus_privacy"] = data.get("nucleus_privacy") or "public"
    data["nucleus_playlist_position"] = (
        data.get("nucleus_playlist_position") or "Add to Bottom"
    )
    data["archive_thumbnail_path"] = data.get("archive_thumbnail_path") or ""
    speakers = _safe_load_json_list(data.pop("speakers_json", "[]"))
    if not speakers and data.get("speaker_name"):
        speakers = [
            {
                "name": data["speaker_name"],
                "title": data.get("speaker_title", ""),
                "is_guest": bool(data["is_guest_speaker"]),
            }
        ]
    data["speakers"] = speakers
    data["scriptures"] = _safe_load_json_list(data.pop("scriptures_json", "[]"))
    data["topics"] = _safe_load_json_list(data.pop("topics_json", "[]"))
    data["logs"] = _safe_load_json_list(data.pop("logs_json", "[]"))
    data["screenshots"] = _safe_load_json_list(data.pop("screenshots_json", "[]"))
    return data


def get_job(job_id: str, settings: Settings | None = None) -> dict[str, Any] | None:
    cfg = settings or get_settings()
    with get_db(cfg) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return row_to_job_dict(row) if row else None


def list_jobs(limit: int = 100, settings: Settings | None = None) -> list[dict[str, Any]]:
    cfg = settings or get_settings()
    with get_db(cfg) as conn:
        rows = conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [row_to_job_dict(r) for r in rows]


def update_job_fields(
    job_id: str, fields: dict[str, Any], settings: Settings | None = None
) -> dict[str, Any] | None:
    if not fields:
        return get_job(job_id, settings)
    cfg = settings or get_settings()
    payload = dict(fields)
    payload["updated_at"] = utc_now_iso()
    assignments = ", ".join(f"{col} = ?" for col in payload.keys())
    values = list(payload.values()) + [job_id]
    with get_db(cfg) as conn:
        conn.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", values)
    return get_job(job_id, cfg)


def append_job_log(
    job_id: str,
    stage: str,
    message: str,
    level: str = "info",
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    cfg = settings or get_settings()
    now = utc_now_iso()
    with get_db(cfg) as conn:
        row = conn.execute("SELECT logs_json FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            return None
        logs = _safe_load_json_list(row["logs_json"])
        logs.append(
            {
                "timestamp": now,
                "level": level,
                "stage": stage,
                "message": message,
            }
        )
        conn.execute(
            "UPDATE jobs SET logs_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(logs), now, job_id),
        )
    return get_job(job_id, cfg)


def append_job_screenshot(
    job_id: str, filename: str, settings: Settings | None = None
) -> dict[str, Any] | None:
    cfg = settings or get_settings()
    now = utc_now_iso()
    with get_db(cfg) as conn:
        row = conn.execute(
            "SELECT screenshots_json FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        if not row:
            return None
        shots = _safe_load_json_list(row["screenshots_json"])
        if filename not in shots:
            shots.append(filename)
        conn.execute(
            "UPDATE jobs SET screenshots_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(shots), now, job_id),
        )
    return get_job(job_id, cfg)
