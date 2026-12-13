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
    year_folder = custom_arch / "2026"
    assert year_folder.is_dir()
    assert (year_folder / "2026-10-04 - Pool Storage Sermon.mp4").is_file()
    assert (year_folder / "2026-10-04 - Pool Storage Sermon.mp3").is_file()


def test_separate_local_video_audio_thumbnail_archives(app_env, monkeypatch):
    import time
    from app.services import nucleus as nucleus_service
    from app.services import youtube as youtube_service

    client = app_env["client"]
    storage_root: Path = app_env["storage_root_dir"]
    vid_dir = (storage_root / "video_arch").resolve()
    aud_dir = (storage_root / "audio_arch").resolve()
    thm_dir = (storage_root / "thumb_arch").resolve()
    vid_dir.mkdir(parents=True, exist_ok=True)
    aud_dir.mkdir(parents=True, exist_ok=True)
    thm_dir.mkdir(parents=True, exist_ok=True)

    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )
    put_res = client.put(
        "/api/settings",
        json={
            "archive_storage_type": "local",
            "archive_video_dir": str(vid_dir),
            "archive_audio_dir": str(aud_dir),
            "archive_thumbnail_dir": str(thm_dir),
        },
    )
    assert put_res.status_code == 200
    assert put_res.json()["effective_archive_video_dir"] == str(vid_dir)
    assert put_res.json()["effective_archive_audio_dir"] == str(aud_dir)
    assert put_res.json()["effective_archive_thumbnail_dir"] == str(thm_dir)

    monkeypatch.setattr(
        youtube_service,
        "upload_video",
        lambda *a, **kw: {
            "video_id": "sep_v1",
            "url": "https://www.youtube.com/watch?v=sep_v1",
            "studio_url": "",
        },
    )

    async def fake_nuc(*a, **kw):
        return {"sermon_url": "https://app.nucleus.church/sermons/sep", "screenshots": []}

    monkeypatch.setattr(nucleus_service, "publish_sermon", fake_nuc)

    def _run_upload_job() -> dict:
        up_v = client.post(
            "/api/files/upload",
            data={"category": "video"},
            files={"file": ("service.mp4", b"vid-bytes", "video/mp4")},
        ).json()
        up_a = client.post(
            "/api/files/upload",
            data={"category": "audio"},
            files={"file": ("service.m4a", b"m4a-bytes", "audio/mp4")},
        ).json()
        up_t = client.post(
            "/api/files/upload",
            data={"category": "thumbnail"},
            files={"file": ("cover.jpg", b"thumb-bytes", "image/jpeg")},
        ).json()
        res = client.post(
            "/api/jobs",
            json={
                "title": "Fruit Of The Spirit",
                "sermon_date": "2026-12-13",
                "speaker_name": "Kristy Harrison",
                "video_source": "upload",
                "video_ref": up_v["staging_path"],
                "audio_source": "upload",
                "audio_ref": up_a["staging_path"],
                "thumbnail_ref": up_t["staging_path"],
            },
        )
        assert res.status_code == 201
        job_id = res.json()["id"]
        deadline = time.time() + 5.0
        while time.time() < deadline:
            cur = client.get(f"/api/jobs/{job_id}").json()
            if cur["status"] in ("completed", "failed"):
                return cur
            time.sleep(0.05)
        raise AssertionError("Timed out")

    job1 = _run_upload_job()
    assert job1["status"] == "completed"
    v1 = vid_dir / "2026" / "2026-12-13 - Fruit Of The Spirit.mp4"
    a1 = aud_dir / "2026" / "2026-12-13 - Fruit Of The Spirit.m4a"
    t1 = thm_dir / "2026" / "2026-12-13 - Fruit Of The Spirit.jpg"
    assert v1.read_bytes() == b"vid-bytes"
    assert a1.read_bytes() == b"m4a-bytes"
    assert t1.read_bytes() == b"thumb-bytes"
    assert job1["archive_video_path"] == str(v1)
    assert job1["archive_audio_path"] == str(a1)
    assert job1["archive_thumbnail_path"] == str(t1)

    # Second upload with same date & title appends (2) collision suffix per folder
    job2 = _run_upload_job()
    assert job2["status"] == "completed"
    assert (vid_dir / "2026" / "2026-12-13 - Fruit Of The Spirit (2).mp4").is_file()
    assert (aud_dir / "2026" / "2026-12-13 - Fruit Of The Spirit (2).m4a").is_file()
    assert (thm_dir / "2026" / "2026-12-13 - Fruit Of The Spirit (2).jpg").is_file()
