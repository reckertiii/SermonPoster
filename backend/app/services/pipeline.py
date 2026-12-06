from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.database import (
    append_job_log,
    append_job_screenshot,
    get_job,
    update_job_fields,
)
from app.services import nucleus, storage, youtube

_subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
_running_tasks: dict[str, asyncio.Task[None]] = {}


def subscribe(job_id: str) -> asyncio.Queue[dict[str, Any]]:
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
    _subscribers.setdefault(job_id, set()).add(queue)
    return queue


def unsubscribe(job_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
    subs = _subscribers.get(job_id)
    if subs:
        subs.discard(queue)
        if not subs:
            _subscribers.pop(job_id, None)


def _broadcast(job: dict[str, Any] | None) -> None:
    if not job:
        return
    subs = list(_subscribers.get(job["id"], ()))
    for queue in subs:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            queue.put_nowait(job)
        except asyncio.QueueFull:
            pass


def _log_and_broadcast(
    job_id: str,
    stage: str,
    message: str,
    level: str = "info",
    settings: Settings | None = None,
) -> None:
    job = append_job_log(job_id, stage, message, level=level, settings=settings)
    _broadcast(job)


def _update_and_broadcast(
    job_id: str, fields: dict[str, Any], settings: Settings | None = None
) -> dict[str, Any] | None:
    job = update_job_fields(job_id, fields, settings=settings)
    _broadcast(job)
    return job


def _sync_screenshots(
    job_id: str, screenshot_dir: Path, settings: Settings | None = None
) -> None:
    if not screenshot_dir.exists():
        return
    for png in sorted(screenshot_dir.glob("*.png")):
        job = append_job_screenshot(job_id, png.name, settings=settings)
        _broadcast(job)


def start_job_background(
    job_id: str,
    start_stage: str = "youtube",
    settings: Settings | None = None,
) -> asyncio.Task[None]:
    """Launch the pipeline asynchronously for a job if not already running."""
    existing = _running_tasks.get(job_id)
    if existing and not existing.done():
        raise RuntimeError("Job is already running")

    task = asyncio.create_task(run_pipeline(job_id, start_stage=start_stage, settings=settings))
    _running_tasks[job_id] = task
    task.add_done_callback(lambda _t: _running_tasks.pop(job_id, None))
    return task


async def run_pipeline(
    job_id: str,
    start_stage: str = "youtube",
    settings: Settings | None = None,
) -> None:
    cfg = settings or get_settings()
    loop = asyncio.get_running_loop()
    job = get_job(job_id, cfg)
    if not job:
        return

    stages_order = ["youtube", "nucleus", "archive"]
    if start_stage not in stages_order:
        start_stage = "youtube"
    start_idx = stages_order.index(start_stage)

    _update_and_broadcast(
        job_id,
        {
            "status": "running",
            "current_stage": start_stage,
        },
        cfg,
    )

    # ---------------- Stage 1: YouTube ----------------
    if start_idx <= 0:
        _update_and_broadcast(
            job_id,
            {
                "current_stage": "youtube",
                "youtube_status": "running",
                "youtube_error": "",
                "progress_percent": 2,
            },
            cfg,
        )
        _log_and_broadcast(job_id, "youtube", "Starting YouTube stage...", settings=cfg)
        try:
            playlist_id = (job.get("playlist_id") or "").strip()
            if job.get("create_new_playlist") and job.get("playlist_name") and not playlist_id:
                _log_and_broadcast(
                    job_id,
                    "youtube",
                    f"Creating new YouTube playlist '{job['playlist_name']}'...",
                    settings=cfg,
                )
                created_pl = await asyncio.to_thread(
                    youtube.create_playlist,
                    job["playlist_name"],
                    "public",
                    cfg,
                )
                playlist_id = created_pl["id"]
                job = _update_and_broadcast(job_id, {"playlist_id": playlist_id}, cfg) or job

            def yt_progress(pct: int, msg: str) -> None:
                overall = max(2, min(65, int(pct * 0.65)))
                loop.call_soon_threadsafe(
                    _update_and_broadcast,
                    job_id,
                    {"progress_percent": overall},
                    cfg,
                )
                loop.call_soon_threadsafe(
                    _log_and_broadcast,
                    job_id,
                    "youtube",
                    msg,
                    "info",
                    cfg,
                )

            thumb_path = Path(job["thumbnail_path"]) if job.get("thumbnail_path") else None
            yt_result = await asyncio.to_thread(
                youtube.upload_video,
                Path(job["video_path"]),
                job["rendered_title"],
                job["rendered_description"],
                job["visibility"],
                playlist_id or None,
                thumb_path,
                yt_progress,
                cfg,
            )
            job = (
                _update_and_broadcast(
                    job_id,
                    {
                        "youtube_status": "completed",
                        "youtube_video_id": yt_result["video_id"],
                        "youtube_url": yt_result["url"],
                        "youtube_error": "",
                        "progress_percent": 65,
                    },
                    cfg,
                )
                or job
            )
            _log_and_broadcast(
                job_id,
                "youtube",
                f"YouTube upload succeeded: {yt_result['url']}",
                settings=cfg,
            )
        except Exception as exc:
            err = str(exc)
            _update_and_broadcast(
                job_id,
                {
                    "status": "failed",
                    "youtube_status": "failed",
                    "youtube_error": err,
                },
                cfg,
            )
            _log_and_broadcast(
                job_id, "youtube", f"YouTube upload failed: {err}", level="error", settings=cfg
            )
            return

    # ---------------- Stage 2: Nucleus ----------------
    if start_idx <= 1:
        job = get_job(job_id, cfg) or job
        if not job.get("youtube_url"):
            err = "Cannot run Nucleus stage without a YouTube URL."
            _update_and_broadcast(
                job_id,
                {
                    "status": "failed",
                    "current_stage": "nucleus",
                    "nucleus_status": "failed",
                    "nucleus_error": err,
                },
                cfg,
            )
            _log_and_broadcast(job_id, "nucleus", err, level="error", settings=cfg)
            return

        _update_and_broadcast(
            job_id,
            {
                "current_stage": "nucleus",
                "nucleus_status": "running",
                "nucleus_error": "",
                "progress_percent": 68,
            },
            cfg,
        )
        _log_and_broadcast(job_id, "nucleus", "Starting Nucleus automation stage...", settings=cfg)
        screenshot_dir = cfg.debug_dir / job_id

        def nucleus_log(msg: str) -> None:
            _log_and_broadcast(job_id, "nucleus", msg, settings=cfg)

        try:
            thumb_path = Path(job["thumbnail_path"]) if job.get("thumbnail_path") else None
            nuc_result = await nucleus.publish_sermon(
                job=job,
                audio_path=Path(job["audio_path"]),
                thumbnail_path=thumb_path,
                log_cb=nucleus_log,
                screenshot_dir=screenshot_dir,
                settings=cfg,
            )
            _sync_screenshots(job_id, screenshot_dir, cfg)
            job = (
                _update_and_broadcast(
                    job_id,
                    {
                        "nucleus_status": "completed",
                        "nucleus_sermon_url": nuc_result.get("sermon_url", ""),
                        "nucleus_error": "",
                        "progress_percent": 90,
                    },
                    cfg,
                )
                or job
            )
        except Exception as exc:
            _sync_screenshots(job_id, screenshot_dir, cfg)
            err = str(exc)
            _update_and_broadcast(
                job_id,
                {
                    "status": "failed",
                    "nucleus_status": "failed",
                    "nucleus_error": err,
                },
                cfg,
            )
            _log_and_broadcast(
                job_id,
                "nucleus",
                f"Nucleus publish failed: {err}",
                level="error",
                settings=cfg,
            )
            return

    # ---------------- Stage 3: TrueNAS Archive ----------------
    if start_idx <= 2:
        job = get_job(job_id, cfg) or job
        _update_and_broadcast(
            job_id,
            {
                "current_stage": "archive",
                "archive_status": "running",
                "archive_error": "",
                "progress_percent": 92,
            },
            cfg,
        )
        _log_and_broadcast(
            job_id, "archive", "Archiving video and audio files to TrueNAS...", settings=cfg
        )
        try:
            archive_dir, archive_video, archive_audio = await asyncio.to_thread(
                storage.archive_sermon_media,
                job["sermon_date"],
                job["title"],
                Path(job["video_path"]),
                Path(job["audio_path"]),
                cfg,
            )
            # Clean up temporary thumbnail staging file only after full pipeline succeeds
            storage.cleanup_staging_file(job.get("thumbnail_path"), cfg)

            _update_and_broadcast(
                job_id,
                {
                    "status": "completed",
                    "current_stage": "done",
                    "progress_percent": 100,
                    "archive_status": "completed",
                    "archive_dir": str(archive_dir),
                    "archive_video_path": str(archive_video),
                    "archive_audio_path": str(archive_audio),
                    "archive_error": "",
                    "thumbnail_path": None,
                },
                cfg,
            )
            _log_and_broadcast(
                job_id,
                "archive",
                f"Archived media to {archive_dir}",
                settings=cfg,
            )
        except Exception as exc:
            err = str(exc)
            _update_and_broadcast(
                job_id,
                {
                    "status": "failed",
                    "archive_status": "failed",
                    "archive_error": err,
                },
                cfg,
            )
            _log_and_broadcast(
                job_id,
                "archive",
                f"Archive failed: {err}",
                level="error",
                settings=cfg,
            )
            return
