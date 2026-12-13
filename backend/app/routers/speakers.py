from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.config import get_settings
from app.database import get_db, utc_now_iso
from app.models import SpeakerCreate, SpeakerResponse, SpeakerUpdate
from app.security import AuthenticatedUser, get_current_user, require_admin
from app.template_engine import format_speaker_display

router = APIRouter(prefix="/api/speakers", tags=["speakers"])


def _row_to_speaker_response(row: sqlite3.Row) -> SpeakerResponse:
    title = row["title"] or ""
    return SpeakerResponse(
        id=row["id"],
        name=row["name"],
        title=title,
        display_name=format_speaker_display(row["name"], title),
        active=bool(row["active"]),
        created_at=row["created_at"],
    )


@router.get("", response_model=list[SpeakerResponse])
def list_speakers(
    include_inactive: bool = Query(default=False),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> list[SpeakerResponse]:
    cfg = get_settings()
    with get_db(cfg) as conn:
        if include_inactive:
            rows = conn.execute(
                "SELECT id, name, title, active, created_at FROM speakers ORDER BY name COLLATE NOCASE ASC"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, name, title, active, created_at FROM speakers WHERE active = 1 ORDER BY name COLLATE NOCASE ASC"
            ).fetchall()
    return [_row_to_speaker_response(r) for r in rows]


@router.post("", response_model=SpeakerResponse, status_code=201)
def create_speaker(
    payload: SpeakerCreate,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> SpeakerResponse:
    cfg = get_settings()
    name = payload.name.strip()
    title = payload.title.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Speaker name cannot be empty")
    now = utc_now_iso()
    try:
        with get_db(cfg) as conn:
            cur = conn.execute(
                "INSERT INTO speakers (name, title, active, created_at) VALUES (?, ?, 1, ?)",
                (name, title, now),
            )
            speaker_id = cur.lastrowid
            row = conn.execute(
                "SELECT id, name, title, active, created_at FROM speakers WHERE id = ?",
                (speaker_id,),
            ).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Speaker already exists") from exc

    return _row_to_speaker_response(row)


@router.put("/{speaker_id}", response_model=SpeakerResponse)
def update_speaker(
    speaker_id: int,
    payload: SpeakerUpdate,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> SpeakerResponse:
    cfg = get_settings()
    name = payload.name.strip()
    title = payload.title.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Speaker name cannot be empty")
    try:
        with get_db(cfg) as conn:
            cur = conn.execute(
                "UPDATE speakers SET name = ?, title = ?, active = ? WHERE id = ?",
                (name, title, 1 if payload.active else 0, speaker_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Speaker not found")
            row = conn.execute(
                "SELECT id, name, title, active, created_at FROM speakers WHERE id = ?",
                (speaker_id,),
            ).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Speaker name already exists") from exc

    return _row_to_speaker_response(row)


@router.delete("/{speaker_id}")
def delete_speaker(
    speaker_id: int,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, bool]:
    cfg = get_settings()
    with get_db(cfg) as conn:
        cur = conn.execute("DELETE FROM speakers WHERE id = ?", (speaker_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Speaker not found")
    return {"deleted": True}
