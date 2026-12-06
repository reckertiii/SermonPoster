from __future__ import annotations

import asyncio
import time
from pathlib import Path

from app.services import nucleus as nucleus_service
from app.services import youtube as youtube_service


def _wait_for_terminal(client, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = client.get(f"/api/jobs/{job_id}")
        assert res.status_code == 200
        job = res.json()
        if job["status"] in ("completed", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def test_job_requires_both_video_and_audio(app_env):
    client = app_env["client"]
    client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )

    res = client.post(
        "/api/jobs",
        json={
            "title": "Missing Audio",
            "sermon_date": "2026-08-30",
            "speaker_name": "Kristy Harrison",
            "video_source": "incoming",
            "video_ref": "missing.mp4",
            "audio_source": "incoming",
            "audio_ref": "",
        },
    )
    assert res.status_code in (400, 422)


def test_happy_path_pipeline_with_thumbnail_and_archive(app_env, monkeypatch):
    client = app_env["client"]
    incoming: Path = app_env["incoming_dir"]
    archive_dir: Path = app_env["archive_dir"]
    (incoming / "sunday_video.mp4").write_bytes(b"video-content")

    client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )

    up_audio = client.post(
        "/api/files/upload",
        data={"category": "audio"},
        files={"file": ("sunday_audio.mp3", b"audio-content", "audio/mpeg")},
    ).json()
    up_thumb = client.post(
        "/api/files/upload",
        data={"category": "thumbnail"},
        files={"file": ("cover.jpg", b"jpeg-bytes", "image/jpeg")},
    ).json()

    seen_yt_thumb: list[Path | None] = []
    seen_nuc_thumb: list[Path | None] = []

    def fake_yt_upload(
        video_path,
        title,
        description,
        visibility,
        playlist_id,
        thumbnail_path,
        progress_cb,
        settings,
    ):
        seen_yt_thumb.append(thumbnail_path)
        assert thumbnail_path is not None and thumbnail_path.is_file()
        progress_cb(100, "Done")
        return {
            "video_id": "vid123",
            "url": "https://www.youtube.com/watch?v=vid123",
            "studio_url": "https://studio.youtube.com/video/vid123/edit",
        }

    async def fake_nuc_publish(
        job, audio_path, thumbnail_path, log_cb, screenshot_dir, settings
    ):
        seen_nuc_thumb.append(thumbnail_path)
        assert thumbnail_path is not None and thumbnail_path.is_file()
        assert audio_path.is_file()
        log_cb("Published cleanly")
        return {"sermon_url": "https://app.nucleus.church/sermons/1", "screenshots": []}

    monkeypatch.setattr(youtube_service, "upload_video", fake_yt_upload)
    monkeypatch.setattr(nucleus_service, "publish_sermon", fake_nuc_publish)

    res = client.post(
        "/api/jobs",
        json={
            "title": "A Fruitful Life",
            "sermon_date": "2026-08-30",
            "speaker_name": "Kristy Harrison",
            "is_guest_speaker": False,
            "scripture": "Galatians 6:7-10",
            "description": "Living by the Spirit is always worth it!",
            "playlist_id": "pl_james",
            "playlist_name": "James",
            "visibility": "private",
            "video_source": "incoming",
            "video_ref": "sunday_video.mp4",
            "audio_source": "upload",
            "audio_ref": up_audio["staging_path"],
            "thumbnail_ref": up_thumb["staging_path"],
        },
    )
    assert res.status_code == 201
    job_id = res.json()["id"]

    job = _wait_for_terminal(client, job_id)
    assert job["status"] == "completed"
    assert job["youtube_status"] == "completed"
    assert job["nucleus_status"] == "completed"
    assert job["archive_status"] == "completed"
    assert len(seen_yt_thumb) == 1
    assert len(seen_nuc_thumb) == 1

    # Verify archive structure and NO thumbnail archived
    sermon_folder = archive_dir / "2026" / "2026-08-30 - A Fruitful Life"
    assert sermon_folder.is_dir()
    archived_files = {p.name for p in sermon_folder.iterdir()}
    assert archived_files == {
        "2026-08-30 - A Fruitful Life - Video.mp4",
        "2026-08-30 - A Fruitful Life - Audio.mp3",
    }
    # Incoming video moved out and temp thumbnail cleaned up
    assert not (incoming / "sunday_video.mp4").exists()
    assert not Path(up_thumb["staging_path"]).exists()


def test_nucleus_failure_preserves_youtube_and_retries_nucleus_only(app_env, monkeypatch):
    client = app_env["client"]
    incoming: Path = app_env["incoming_dir"]
    (incoming / "sermon.mp4").write_bytes(b"video-data")
    (incoming / "sermon.mp3").write_bytes(b"audio-data")

    client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )
    up_thumb = client.post(
        "/api/files/upload",
        data={"category": "thumbnail"},
        files={"file": ("thumb.png", b"png-bytes", "image/png")},
    ).json()

    yt_calls = {"count": 0}

    def fake_yt_upload(*args, **kwargs):
        yt_calls["count"] += 1
        return {
            "video_id": "vid999",
            "url": "https://www.youtube.com/watch?v=vid999",
            "studio_url": "https://studio.youtube.com/video/vid999/edit",
        }

    nuc_calls = {"count": 0}

    async def flaky_nuc_publish(
        job, audio_path, thumbnail_path, log_cb, screenshot_dir, settings
    ):
        nuc_calls["count"] += 1
        screenshot_dir.mkdir(parents=True, exist_ok=True)
        if nuc_calls["count"] == 1:
            (screenshot_dir / "nucleus_error.png").write_bytes(b"fake-png")
            raise RuntimeError("Selector timeout on Create Sermon")
        assert thumbnail_path is not None and thumbnail_path.is_file()
        return {"sermon_url": "https://app.nucleus.church/sermons/99", "screenshots": []}

    monkeypatch.setattr(youtube_service, "upload_video", fake_yt_upload)
    monkeypatch.setattr(nucleus_service, "publish_sermon", flaky_nuc_publish)

    created = client.post(
        "/api/jobs",
        json={
            "title": "Hope Anchored",
            "sermon_date": "2026-09-06",
            "speaker_name": "Guest Pastor",
            "is_guest_speaker": True,
            "video_source": "incoming",
            "video_ref": "sermon.mp4",
            "audio_source": "incoming",
            "audio_ref": "sermon.mp3",
            "thumbnail_ref": up_thumb["staging_path"],
        },
    )
    assert created.status_code == 201
    job_id = created.json()["id"]

    failed_job = _wait_for_terminal(client, job_id)
    assert failed_job["status"] == "failed"
    assert failed_job["youtube_status"] == "completed"
    assert failed_job["youtube_url"] == "https://www.youtube.com/watch?v=vid999"
    assert failed_job["nucleus_status"] == "failed"
    assert "nucleus_error.png" in failed_job["screenshots"]
    # Thumbnail MUST still exist so Nucleus retry has it
    assert Path(up_thumb["staging_path"]).is_file()

    # Screenshot endpoint serves the captured image
    shot_res = client.get(f"/api/jobs/{job_id}/screenshots/nucleus_error.png")
    assert shot_res.status_code == 200
    assert shot_res.content == b"fake-png"

    # Retry Nucleus Only -> must NOT re-run YouTube upload
    retry_res = client.post(f"/api/jobs/{job_id}/retry", json={"start_stage": "nucleus"})
    assert retry_res.status_code == 200
    retried_job = _wait_for_terminal(client, job_id)
    assert retried_job["status"] == "completed"
    assert yt_calls["count"] == 1
    assert nuc_calls["count"] == 2
    assert not Path(up_thumb["staging_path"]).exists()
