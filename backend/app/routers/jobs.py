from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse

from app.config import get_settings
from app.database import get_db, get_job, get_setting, list_jobs, utc_now_iso
from app.models import JobCreateRequest, JobResponse, JobRetryRequest
from app.security import AuthenticatedUser, get_current_user
from app.services import pipeline, smb_storage, storage
from app.template_engine import (
    DEFAULT_CHURCH_NAME,
    DEFAULT_FOOTER_TEMPLATE,
    YOUTUBE_DESCRIPTION_LIMIT,
    YOUTUBE_TITLE_LIMIT,
    render_youtube_description,
    render_youtube_title,
)

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.post("", response_model=JobResponse, status_code=201)
async def create_job(
    payload: JobCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> JobResponse:
    cfg = get_settings()
    incoming_type = storage.get_incoming_storage_type(cfg)
    try:
        if payload.video_source == "incoming":
            if incoming_type == "smb":
                smb_cfg = smb_storage.get_smb_config("incoming", cfg)
                info = await asyncio.to_thread(
                    smb_storage.stat_incoming_file, smb_cfg, payload.video_ref
                )
                video_path_str = f"{smb_storage.SMB_INCOMING_PREFIX}{info['relative_path']}"
            else:
                video_path_str = str(storage.resolve_incoming_path(payload.video_ref, cfg))
        else:
            video_path_str = str(storage.resolve_staging_path(payload.video_ref, cfg))

        if payload.audio_source == "incoming":
            if incoming_type == "smb":
                smb_cfg = smb_storage.get_smb_config("incoming", cfg)
                info = await asyncio.to_thread(
                    smb_storage.stat_incoming_file, smb_cfg, payload.audio_ref
                )
                audio_path_str = f"{smb_storage.SMB_INCOMING_PREFIX}{info['relative_path']}"
            else:
                audio_path_str = str(storage.resolve_incoming_path(payload.audio_ref, cfg))
        else:
            audio_path_str = str(storage.resolve_staging_path(payload.audio_ref, cfg))

        thumb_path: Path | None = None
        if payload.thumbnail_ref:
            thumb_path = storage.resolve_staging_path(payload.thumbnail_ref, cfg)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if video_path_str == audio_path_str:
        raise HTTPException(
            status_code=400,
            detail="Video and Audio cannot point to the exact same file.",
        )

    church_name = get_setting("church_name", cfg) or DEFAULT_CHURCH_NAME
    footer_template = get_setting("footer_template", cfg) or DEFAULT_FOOTER_TEMPLATE

    title_info = render_youtube_title(
        title=payload.title,
        series_name=payload.playlist_name,
        church_name=church_name,
    )
    if title_info["exceeds_limit"]:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Rendered YouTube title exceeds {YOUTUBE_TITLE_LIMIT} characters "
                f"({title_info['length']}). Shorten the title or series name."
            ),
        )

    rendered_title = str(title_info["text"])
    rendered_description = render_youtube_description(
        speaker=payload.speaker_name,
        date_iso=payload.sermon_date,
        description=payload.description,
        scripture=payload.scripture,
        footer=footer_template,
        speaker_title=payload.speaker_title,
    )
    if len(rendered_description) > YOUTUBE_DESCRIPTION_LIMIT:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Rendered YouTube description exceeds {YOUTUBE_DESCRIPTION_LIMIT} characters "
                f"({len(rendered_description)})."
            ),
        )

    job_id = uuid.uuid4().hex[:12]
    now = utc_now_iso()
    initial_logs = [
        {
            "timestamp": now,
            "level": "info",
            "stage": "queue",
            "message": f"Sermon job queued by {user.username}.",
        }
    ]

    with get_db(cfg) as conn:
        conn.execute(
            """
            INSERT INTO jobs (
                id, status, current_stage, progress_percent,
                title, sermon_date, speaker_name, speaker_title, is_guest_speaker, scripture, description,
                playlist_id, playlist_name, create_new_playlist, visibility,
                video_source, video_path, audio_source, audio_path, thumbnail_path,
                rendered_title, rendered_description,
                youtube_status, nucleus_status, archive_status,
                logs_json, screenshots_json, created_by, created_at, updated_at
            ) VALUES (
                ?, 'pending', 'youtube', 0,
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?,
                'pending', 'pending', 'pending',
                ?, '[]', ?, ?, ?
            )
            """,
            (
                job_id,
                payload.title.strip(),
                payload.sermon_date,
                payload.speaker_name.strip(),
                payload.speaker_title.strip(),
                1 if payload.is_guest_speaker else 0,
                payload.scripture.strip(),
                payload.description.strip(),
                payload.playlist_id.strip(),
                payload.playlist_name.strip(),
                1 if payload.create_new_playlist else 0,
                payload.visibility,
                payload.video_source,
                video_path_str,
                payload.audio_source,
                audio_path_str,
                str(thumb_path) if thumb_path else None,
                rendered_title,
                rendered_description,
                json.dumps(initial_logs),
                user.username,
                now,
                now,
            ),
        )

    pipeline.start_job_background(job_id, start_stage="youtube", settings=cfg)
    created = get_job(job_id, cfg)
    assert created is not None
    return JobResponse(**created)


@router.get("", response_model=list[JobResponse])
def get_jobs_list(_user: AuthenticatedUser = Depends(get_current_user)) -> list[JobResponse]:
    cfg = get_settings()
    return [JobResponse(**j) for j in list_jobs(settings=cfg)]


@router.get("/{job_id}", response_model=JobResponse)
def get_job_detail(
    job_id: str,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> JobResponse:
    cfg = get_settings()
    job = get_job(job_id, cfg)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobResponse(**job)


@router.get("/{job_id}/events")
async def stream_job_events(
    job_id: str,
    request: Request,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> StreamingResponse:
    cfg = get_settings()
    initial = get_job(job_id, cfg)
    if not initial:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_stream() -> AsyncIterator[str]:
        queue = pipeline.subscribe(job_id)
        try:
            yield f"data: {json.dumps(initial)}\n\n"
            if initial["status"] in ("completed", "failed"):
                return
            while True:
                if await request.is_disconnected():
                    break
                try:
                    snapshot = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(snapshot)}\n\n"
                    if snapshot.get("status") in ("completed", "failed"):
                        break
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            pipeline.unsubscribe(job_id, queue)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{job_id}/retry", response_model=JobResponse)
async def retry_job(
    job_id: str,
    payload: JobRetryRequest | None = None,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> JobResponse:
    cfg = get_settings()
    job = get_job(job_id, cfg)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job["status"] == "running":
        raise HTTPException(status_code=409, detail="Job is currently running")
    if job["status"] == "completed":
        raise HTTPException(status_code=400, detail="Job already completed")

    requested_stage = payload.start_stage if payload else None
    if not requested_stage:
        if job["youtube_status"] != "completed":
            requested_stage = "youtube"
        elif job["nucleus_status"] != "completed":
            requested_stage = "nucleus"
        else:
            requested_stage = "archive"

    if requested_stage in ("nucleus", "archive") and not job.get("youtube_url"):
        raise HTTPException(
            status_code=400,
            detail="Cannot skip YouTube stage because no YouTube URL is recorded yet.",
        )

    try:
        pipeline.start_job_background(job_id, start_stage=requested_stage, settings=cfg)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    updated = get_job(job_id, cfg)
    assert updated is not None
    return JobResponse(**updated)


@router.get("/{job_id}/screenshots/{filename}")
def get_job_screenshot(
    job_id: str,
    filename: str,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> FileResponse:
    cfg = get_settings()
    job_debug = (cfg.debug_dir / Path(job_id).name).resolve()
    candidate = (job_debug / Path(filename).name).resolve()
    if not candidate.is_relative_to(job_debug) or not candidate.is_file():
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(str(candidate), media_type="image/png")
