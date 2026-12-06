from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.config import get_settings
from app.database import get_db, utc_now_iso
from app.models import SpeakerCreate, SpeakerResponse, SpeakerUpdate
from app.security import AuthenticatedUser, get_current_user, require_admin

router = APIRouter(prefix="/api/speakers", tags=["speakers"])


@router.get("", response_model=list[SpeakerResponse])
def list_speakers(
    include_inactive: bool = Query(default=False),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> list[SpeakerResponse]:
    cfg = get_settings()
    with get_db(cfg) as conn:
        if include_inactive:
            rows = conn.execute(
                "SELECT id, name, active, created_at FROM speakers ORDER BY name COLLATE NOCASE ASC"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, name, active, created_at FROM speakers WHERE active = 1 ORDER BY name COLLATE NOCASE ASC"
            ).fetchall()
    return [
        SpeakerResponse(
            id=r["id"],
            name=r["name"],
            active=bool(r["active"]),
            created_at=r["created_at"],
        )
        for r in rows
    ]


@router.post("", response_model=SpeakerResponse, status_code=201)
def create_speaker(
    payload: SpeakerCreate,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> SpeakerResponse:
    cfg = get_settings()
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Speaker name cannot be empty")
    now = utc_now_iso()
    try:
        with get_db(cfg) as conn:
            cur = conn.execute(
                "INSERT INTO speakers (name, active, created_at) VALUES (?, 1, ?)",
                (name, now),
            )
            speaker_id = cur.lastrowid
            row = conn.execute(
                "SELECT id, name, active, created_at FROM speakers WHERE id = ?",
                (speaker_id,),
            ).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Speaker already exists") from exc

    return SpeakerResponse(
        id=row["id"],
        name=row["name"],
        active=bool(row["active"]),
        created_at=row["created_at"],
    )


@router.put("/{speaker_id}", response_model=SpeakerResponse)
def update_speaker(
    speaker_id: int,
    payload: SpeakerUpdate,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> SpeakerResponse:
    cfg = get_settings()
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Speaker name cannot be empty")
    try:
        with get_db(cfg) as conn:
            cur = conn.execute(
                "UPDATE speakers SET name = ?, active = ? WHERE id = ?",
                (name, 1 if payload.active else 0, speaker_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Speaker not found")
            row = conn.execute(
                "SELECT id, name, active, created_at FROM speakers WHERE id = ?",
                (speaker_id,),
            ).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Speaker name already exists") from exc

    return SpeakerResponse(
        id=row["id"],
        name=row["name"],
        active=bool(row["active"]),
        created_at=row["created_at"],
    )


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
