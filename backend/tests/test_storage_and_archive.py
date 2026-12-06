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


def test_configurable_storage_roots_mkdir_browse_and_switch(app_env, monkeypatch):
    from app.services import nucleus as nucleus_service
    from app.services import youtube as youtube_service

    client = app_env["client"]
    storage_root: Path = app_env["storage_rootdir"] if "storage_rootdir" in app_env else app_env["storage_root_dir"]
    main_pool = storage_root / "main"
    main_pool.mkdir(parents=True, exist_ok=True)

    # Volunteer is forbidden from storage admin endpoints
    client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )
    assert client.get("/api/settings/storage/roots").status_code == 403
    assert client.get(f"/api/settings/storage/browse?path={main_pool}").status_code == 403
    assert (
        client.post(
            "/api/settings/storage/mkdir",
            json={"parent_path": str(main_pool), "folder_name": "apps"},
        ).status_code
        == 403
    )

    # Admin can inspect roots, create folders, browse, and switch incoming/archive
    client.post("/api/auth/logout")
    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )

    roots_res = client.get("/api/settings/storage/roots")
    assert roots_res.status_code == 200
    assert any(r["path"] == str(main_pool.resolve()) for r in roots_res.json()["roots"])

    mk_apps = client.post(
        "/api/settings/storage/mkdir",
        json={"parent_path": str(main_pool), "folder_name": "apps"},
    )
    assert mk_apps.status_code == 201
    apps_dir = Path(mk_apps.json()["created_path"])

    mk_inc = client.post(
        "/api/settings/storage/mkdir",
        json={"parent_path": str(apps_dir), "folder_name": "custom_incoming"},
    )
    assert mk_inc.status_code == 201
    custom_inc = Path(mk_inc.json()["created_path"])

    mk_arch = client.post(
        "/api/settings/storage/mkdir",
        json={"parent_path": str(apps_dir), "folder_name": "custom_archive"},
    )
    assert mk_arch.status_code == 201
    custom_arch = Path(mk_arch.json()["created_path"])

    browse_res = client.get(f"/api/settings/storage/browse?path={apps_dir}")
    assert browse_res.status_code == 200
    dir_names = {d["name"] for d in browse_res.json()["directories"]}
    assert {"custom_incoming", "custom_archive"} <= dir_names

    # Reject paths outside allowed storage roots
    outside_path = app_env["config_dir"]
    assert client.get(f"/api/settings/storage/browse?path={outside_path}").status_code == 400
    assert (
        client.put("/api/settings", json={"incoming_dir": str(outside_path)}).status_code
        == 400
    )

    # Switch incoming & archive to custom folders under /storage/main/apps
    put_res = client.put(
        "/api/settings",
        json={
            "incoming_dir": str(custom_inc),
            "archive_dir": str(custom_arch),
        },
    )
    assert put_res.status_code == 200
    assert put_res.json()["effective_incoming_dir"] == str(custom_inc.resolve())
    assert put_res.json()["effective_archive_dir"] == str(custom_arch.resolve())

    # Incoming file listing now reads from custom_inc
    (custom_inc / "pool_video.mp4").write_bytes(b"pool-vid")
    (custom_inc / "pool_audio.mp3").write_bytes(b"pool-aud")
    listed = client.get("/api/files/incoming?kind=all").json()
    assert {item["relative_path"] for item in listed} == {"pool_video.mp4", "pool_audio.mp3"}

    # Pipeline archives into custom_arch instead of default archive_dir
    def fake_yt_upload(*args, **kwargs):
        return {
            "video_id": "pool123",
            "url": "https://www.youtube.com/watch?v=pool123",
            "studio_url": "https://studio.youtube.com/video/pool123/edit",
        }

    async def fake_nuc_publish(*args, **kwargs):
        return {"sermon_url": "https://app.nucleus.church/sermons/pool", "screenshots": []}

    monkeypatch.setattr(youtube_service, "upload_video", fake_yt_upload)
    monkeypatch.setattr(nucleus_service, "publish_sermon", fake_nuc_publish)

    job_res = client.post(
        "/api/jobs",
        json={
            "title": "Pool Storage Sermon",
            "sermon_date": "2026-10-04",
            "speaker_name": "Kristy Harrison",
            "video_source": "incoming",
            "video_ref": "pool_video.mp4",
            "audio_source": "incoming",
            "audio_ref": "pool_audio.mp3",
        },
    )
    assert job_res.status_code == 201
    job_id = job_res.json()["id"]

    import time

    deadline = time.time() + 5.0
    job = None
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(0.05)

    assert job is not None and job["status"] == "completed"
    expected_folder = custom_arch / "2026" / "2026-10-04 - Pool Storage Sermon"
    assert expected_folder.is_dir()
    assert (expected_folder / "2026-10-04 - Pool Storage Sermon - Video.mp4").is_file()
    assert (expected_folder / "2026-10-04 - Pool Storage Sermon - Audio.mp3").is_file()
