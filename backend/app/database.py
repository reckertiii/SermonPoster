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
    speaker_name TEXT NOT NULL,
    is_guest_speaker INTEGER NOT NULL DEFAULT 0,
    scripture TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    playlist_id TEXT NOT NULL DEFAULT '',
    playlist_name TEXT NOT NULL DEFAULT '',
    create_new_playlist INTEGER NOT NULL DEFAULT 0,
    visibility TEXT NOT NULL DEFAULT 'private',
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
    "youtube_client_id": ("", False),
    "youtube_client_secret": ("", True),
    "youtube_token_json": ("", True),
    "incoming_dir": ("", False),
    "archive_dir": ("", False),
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

    return {
        "church_name": plain("church_name", DEFAULT_CHURCH_NAME),
        "footer_template": plain("footer_template", DEFAULT_FOOTER_TEMPLATE),
        "youtube_default_visibility": plain("youtube_default_visibility", "private"),
        "nucleus_url": plain("nucleus_url", "https://app.nucleus.church/accounts/sign-in"),
        "nucleus_email": plain("nucleus_email", ""),
        "has_nucleus_password": has_secret("nucleus_password"),
        "youtube_client_id": plain("youtube_client_id", ""),
        "has_youtube_client_secret": has_secret("youtube_client_secret"),
        "has_youtube_token": has_secret("youtube_token_json"),
        "incoming_dir": incoming_override,
        "archive_dir": archive_override,
        "effective_incoming_dir": (
            str(Path(incoming_override).resolve())
            if incoming_override
            else str(cfg.incoming_dir.resolve())
        ),
        "effective_archive_dir": (
            str(Path(archive_override).resolve())
            if archive_override
            else str(cfg.archive_dir.resolve())
        ),
        "storage_root_dir": str(cfg.storage_root_dir.resolve()),
    }


def row_to_job_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["is_guest_speaker"] = bool(data["is_guest_speaker"])
    data["create_new_playlist"] = bool(data["create_new_playlist"])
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
