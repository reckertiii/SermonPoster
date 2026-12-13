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
    format_scriptures_youtube,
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

    speakers_list: list[dict[str, object]] = []
    if payload.speakers:
        for spk in payload.speakers:
            clean_name = spk.name.strip()
            if clean_name:
                speakers_list.append(
                    {
                        "name": clean_name,
                        "title": spk.title.strip(),
                        "is_guest": bool(spk.is_guest),
                    }
                )
    elif payload.speaker_name.strip():
        speakers_list.append(
            {
                "name": payload.speaker_name.strip(),
                "title": payload.speaker_title.strip(),
                "is_guest": bool(payload.is_guest_speaker),
            }
        )
    if not speakers_list:
        raise HTTPException(status_code=400, detail="At least one speaker is required.")

    primary_speaker_name = (
        str(speakers_list[0]["name"])
        if len(speakers_list) == 1
        else ", ".join(str(s["name"]) for s in speakers_list)
    )
    primary_speaker_title = str(speakers_list[0]["title"]) if len(speakers_list) == 1 else ""
    any_guest = any(bool(s["is_guest"]) for s in speakers_list)

    scriptures_list: list[dict[str, str]] = []
    for ref in payload.scriptures:
        book = ref.book.strip()
        chapter = ref.chapter.strip()
        if not book or not chapter:
            continue
        scriptures_list.append(
            {
                "version": (ref.version or "NIV").strip() or "NIV",
                "book": book,
                "chapter": chapter,
                "verse": ref.verse.strip(),
            }
        )
    scripture_summary = (
        format_scriptures_youtube(scriptures_list)
        if scriptures_list
        else payload.scripture.strip()
    )

    topics_list: list[str] = []
    seen_topics: set[str] = set()
    for t in payload.topics:
        clean_t = t.strip()
        if clean_t and clean_t.lower() not in seen_topics:
            seen_topics.add(clean_t.lower())
            topics_list.append(clean_t)

    hh_str, mm_str = payload.sermon_time.split(":", 1)
    if not (0 <= int(hh_str) <= 23 and 0 <= int(mm_str) <= 59):
        raise HTTPException(status_code=400, detail="Invalid sermon_time (must be HH:MM).")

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
        speaker=primary_speaker_name,
        date_iso=payload.sermon_date,
        description=payload.description,
        scripture=scripture_summary,
        footer=footer_template,
        speaker_title=primary_speaker_title,
        speakers=speakers_list,
        scriptures=scriptures_list,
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
                title, sermon_date, sermon_time, speaker_name, speaker_title, speakers_json,
                is_guest_speaker, scripture, scriptures_json, topics_json, description,
                playlist_id, playlist_name, create_new_playlist, visibility,
                nucleus_privacy, nucleus_playlist_position, nucleus_include_in_podcast,
                video_source, video_path, audio_source, audio_path, thumbnail_path,
                rendered_title, rendered_description,
                youtube_status, nucleus_status, archive_status,
                logs_json, screenshots_json, created_by, created_at, updated_at
            ) VALUES (
                ?, 'pending', 'youtube', 0,
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?,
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
                payload.sermon_time,
                primary_speaker_name,
                primary_speaker_title,
                json.dumps(speakers_list),
                1 if any_guest else 0,
                scripture_summary,
                json.dumps(scriptures_list),
                json.dumps(topics_list),
                payload.description.strip(),
                payload.playlist_id.strip(),
                payload.playlist_name.strip(),
                1 if payload.create_new_playlist else 0,
                payload.visibility,
                payload.nucleus_privacy,
                payload.nucleus_playlist_position,
                1 if payload.nucleus_include_in_podcast else 0,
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
