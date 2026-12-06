from __future__ import annotations

from pathlib import Path


def test_incoming_listing_and_path_traversal_blocked(app_env):
    client = app_env["client"]
    incoming: Path = app_env["incoming_dir"]
    (incoming / "Sunday").mkdir(parents=True, exist_ok=True)
    (incoming / "Sunday" / "sermon.mp4").write_bytes(b"video-bytes")
    (incoming / "Sunday" / "sermon.mp3").write_bytes(b"audio-bytes")
    (incoming / ".hidden.mp4").write_bytes(b"ignore-me")

    client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )

    res = client.get("/api/files/incoming?kind=video")
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 1
    assert items[0]["relative_path"] == "Sunday/sermon.mp4"

    # Traversal attempt rejected on job creation
    bad_job = client.post(
        "/api/jobs",
        json={
            "title": "Traversal Test",
            "sermon_date": "2026-08-30",
            "speaker_name": "Kristy Harrison",
            "video_source": "incoming",
            "video_ref": "../config/sermon_poster.db",
            "audio_source": "incoming",
            "audio_ref": "Sunday/sermon.mp3",
        },
    )
    assert bad_job.status_code == 400


def test_streaming_upload_and_thumbnail_warning(app_env):
    client = app_env["client"]
    client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )

    res_vid = client.post(
        "/api/files/upload",
        data={"category": "video"},
        files={"file": ("sunday.mp4", b"fake-mp4-data", "video/mp4")},
    )
    assert res_vid.status_code == 200
    assert Path(res_vid.json()["staging_path"]).is_file()

    # Over 2 MB thumbnail triggers warning
    big_thumb = b"\x89PNG\r\n\x1a\n" + b"0" * (2 * 1024 * 1024 + 50)
    res_thumb = client.post(
        "/api/files/upload",
        data={"category": "thumbnail"},
        files={"file": ("thumb.png", big_thumb, "image/png")},
    )
    assert res_thumb.status_code == 200
    assert res_thumb.json()["warning"] is not None
