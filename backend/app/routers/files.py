from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from app.config import get_settings
from app.models import IncomingFileItem, UploadedFileResponse
from app.security import AuthenticatedUser, get_current_user
from app.services import storage

router = APIRouter(prefix="/api/files", tags=["files"])


@router.get("/incoming", response_model=list[IncomingFileItem])
def list_incoming(
    kind: Literal["video", "audio", "all"] = Query(default="all"),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> list[IncomingFileItem]:
    cfg = get_settings()
    try:
        items = storage.list_incoming_files(kind=kind, settings=cfg)
    except (RuntimeError, ValueError, OSError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return [IncomingFileItem(**item) for item in items]


@router.post("/upload", response_model=UploadedFileResponse)
async def upload_file(
    category: Literal["video", "audio", "thumbnail"] = Form(...),
    file: UploadFile = File(...),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> UploadedFileResponse:
    cfg = get_settings()
    try:
        result = await storage.save_streaming_upload(
            upload_file=file, category=category, settings=cfg
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return UploadedFileResponse(**result)
