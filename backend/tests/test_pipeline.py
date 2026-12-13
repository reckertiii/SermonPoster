from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

from googleapiclient.errors import HttpError

from app.database import init_db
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

    # Verify archive structure (<root>/YYYY/YYYY-MM-DD - Title.<ext>) and NO thumbnail archived
    year_folder = archive_dir / "2026"
    assert year_folder.is_dir()
    archived_files = {p.name for p in year_folder.iterdir()}
    assert archived_files == {
        "2026-08-30 - A Fruitful Life.mp4",
        "2026-08-30 - A Fruitful Life.mp3",
    }
    assert job["archive_thumbnail_path"] == ""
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


def test_speaker_title_sent_to_youtube_only_not_nucleus(app_env, monkeypatch):
    client = app_env["client"]
    incoming: Path = app_env["incoming_dir"]
    (incoming / "sermon.mp4").write_bytes(b"vid")
    (incoming / "sermon.mp3").write_bytes(b"aud")

    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )
    spk = client.post(
        "/api/speakers", json={"name": "John Smith", "title": "Pastor"}
    )
    assert spk.status_code == 201
    assert spk.json()["title"] == "Pastor"
    assert spk.json()["display_name"] == "Pastor John Smith"

    seen = {}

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
        seen["yt_description"] = description
        return {
            "video_id": "v_title",
            "url": "https://www.youtube.com/watch?v=v_title",
            "studio_url": "https://studio.youtube.com/video/v_title/edit",
        }

    async def fake_nuc_publish(
        job, audio_path, thumbnail_path, log_cb, screenshot_dir, settings
    ):
        seen["nuc_speaker_name"] = job["speaker_name"]
        seen["nuc_speaker_title"] = job["speaker_title"]
        return {"sermon_url": "https://app.nucleus.church/sermons/title", "screenshots": []}

    monkeypatch.setattr(youtube_service, "upload_video", fake_yt_upload)
    monkeypatch.setattr(nucleus_service, "publish_sermon", fake_nuc_publish)

    res = client.post(
        "/api/jobs",
        json={
            "title": "Walking in Faith",
            "sermon_date": "2026-12-13",
            "speaker_name": "John Smith",
            "speaker_title": "Pastor",
            "video_source": "incoming",
            "video_ref": "sermon.mp4",
            "audio_source": "incoming",
            "audio_ref": "sermon.mp3",
        },
    )
    assert res.status_code == 201
    job = _wait_for_terminal(client, res.json()["id"])
    assert job["status"] == "completed"
    assert "Speaker: Pastor John Smith\n" in seen["yt_description"]
    assert seen["nuc_speaker_name"] == "John Smith"
    assert seen["nuc_speaker_title"] == "Pastor"


def test_db_migration_adds_speaker_title_columns(tmp_path, monkeypatch):
    from app.config import get_settings

    config_dir = tmp_path / "cfg"
    config_dir.mkdir(parents=True, exist_ok=True)
    db_path = config_dir / "sermon_poster.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT, role TEXT, created_at TEXT, updated_at TEXT);
        CREATE TABLE speakers (id INTEGER PRIMARY KEY, name TEXT UNIQUE, active INTEGER DEFAULT 1, created_at TEXT);
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT, is_encrypted INTEGER DEFAULT 0, updated_at TEXT);
        CREATE TABLE jobs (
            id TEXT PRIMARY KEY, status TEXT, current_stage TEXT, progress_percent INTEGER DEFAULT 0,
            title TEXT, sermon_date TEXT, speaker_name TEXT, is_guest_speaker INTEGER DEFAULT 0,
            scripture TEXT DEFAULT '', description TEXT DEFAULT '', playlist_id TEXT DEFAULT '',
            playlist_name TEXT DEFAULT '', create_new_playlist INTEGER DEFAULT 0, visibility TEXT DEFAULT 'private',
            video_source TEXT, video_path TEXT, audio_source TEXT, audio_path TEXT, thumbnail_path TEXT,
            rendered_title TEXT, rendered_description TEXT,
            youtube_status TEXT DEFAULT 'pending', youtube_video_id TEXT DEFAULT '', youtube_url TEXT DEFAULT '', youtube_error TEXT DEFAULT '',
            nucleus_status TEXT DEFAULT 'pending', nucleus_sermon_url TEXT DEFAULT '', nucleus_error TEXT DEFAULT '',
            archive_status TEXT DEFAULT 'pending', archive_dir TEXT DEFAULT '', archive_video_path TEXT DEFAULT '', archive_audio_path TEXT DEFAULT '', archive_error TEXT DEFAULT '',
            logs_json TEXT DEFAULT '[]', screenshots_json TEXT DEFAULT '[]',
            created_by TEXT, created_at TEXT, updated_at TEXT
        );
        """
    )
    conn.close()

    monkeypatch.setenv("CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("INCOMING_DIR", str(tmp_path / "inc"))
    monkeypatch.setenv("ARCHIVE_DIR", str(tmp_path / "arch"))
    monkeypatch.setenv("STORAGE_ROOT_DIR", str(tmp_path / "stor"))
    monkeypatch.setenv("TMP_UPLOAD_DIR", str(tmp_path / "tmp"))
    get_settings.cache_clear()
    settings = get_settings()
    init_db(settings)

    conn = sqlite3.connect(str(db_path))
    spk_cols = {r[1] for r in conn.execute("PRAGMA table_info(speakers)").fetchall()}
    job_cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()}
    conn.close()
    get_settings.cache_clear()

    assert "title" in spk_cols
    for expected_col in (
        "speaker_title",
        "speakers_json",
        "sermon_time",
        "nucleus_privacy",
        "nucleus_playlist_position",
        "nucleus_include_in_podcast",
        "scriptures_json",
        "topics_json",
        "archive_thumbnail_path",
    ):
        assert expected_col in job_cols


def test_title_and_description_limits_enforced(app_env):
    client = app_env["client"]
    incoming: Path = app_env["incoming_dir"]
    (incoming / "v.mp4").write_bytes(b"v")
    (incoming / "a.mp3").write_bytes(b"a")

    client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )

    long_title_res = client.post(
        "/api/jobs",
        json={
            "title": "X" * 80,
            "sermon_date": "2026-12-13",
            "speaker_name": "Kristy Harrison",
            "playlist_name": "Series",
            "video_source": "incoming",
            "video_ref": "v.mp4",
            "audio_source": "incoming",
            "audio_ref": "a.mp3",
        },
    )
    assert long_title_res.status_code == 400
    assert "100 characters" in long_title_res.json()["detail"]

    long_desc_res = client.post(
        "/api/jobs",
        json={
            "title": "Normal Title",
            "sermon_date": "2026-12-13",
            "speaker_name": "Kristy Harrison",
            "description": "D" * 5001,
            "video_source": "incoming",
            "video_ref": "v.mp4",
            "audio_source": "incoming",
            "audio_ref": "a.mp3",
        },
    )
    assert long_desc_res.status_code == 400
    assert "5000 characters" in long_desc_res.json()["detail"]


def test_youtube_thumbnail_failure_non_fatal_and_chunk_retry(app_env, monkeypatch):
    settings = app_env["settings"]
    video = app_env["incoming_dir"] / "vid.mp4"
    thumb = app_env["incoming_dir"] / "thumb.jpg"
    video.write_bytes(b"video-bytes")
    thumb.write_bytes(b"thumb-bytes")

    playlist_added = []
    uploaded_callbacks = []

    class FakeInsertReq:
        def __init__(self):
            self.calls = 0

        def next_chunk(self):
            self.calls += 1
            if self.calls == 1:
                raise HttpError(SimpleNamespace(status=503, reason="Unavailable"), b"retry")
            return None, {"id": "yt_ok_123"}

    class FakeExec:
        def __init__(self, fn):
            self.fn = fn

        def execute(self):
            return self.fn()

    class FakeYouTubeClient:
        def videos(self):
            return SimpleNamespace(insert=lambda **kw: FakeInsertReq())

        def playlistItems(self):
            return SimpleNamespace(
                insert=lambda **kw: FakeExec(lambda: playlist_added.append(kw["body"]) or {})
            )

        def thumbnails(self):
            def fail_thumb(**kw):
                def _raise():
                    raise HttpError(SimpleNamespace(status=403, reason="Forbidden"), b"unverified")

                return FakeExec(_raise)

            return SimpleNamespace(set=fail_thumb)

    monkeypatch.setattr(youtube_service, "build_youtube_client", lambda s=None: FakeYouTubeClient())
    monkeypatch.setattr(youtube_service.time, "sleep", lambda _sec: None)

    logs = []
    res = youtube_service.upload_video(
        video_path=video,
        title="Test",
        description="Desc",
        visibility="private",
        playlist_id="pl_1",
        thumbnail_path=thumb,
        progress_cb=lambda pct, msg: logs.append((pct, msg)),
        settings=settings,
        on_video_uploaded=lambda vid, url: uploaded_callbacks.append((vid, url)),
    )

    assert res["video_id"] == "yt_ok_123"
    assert res["url"] == "https://www.youtube.com/watch?v=yt_ok_123"
    assert "Thumbnail upload failed" in res["thumbnail_warning"]
    assert uploaded_callbacks == [("yt_ok_123", "https://www.youtube.com/watch?v=yt_ok_123")]
    assert len(playlist_added) == 1


def test_multi_speaker_structured_scripture_and_nucleus_options(app_env, monkeypatch):
    client = app_env["client"]
    incoming: Path = app_env["incoming_dir"]
    (incoming / "multi_v.mp4").write_bytes(b"video-bytes")
    (incoming / "multi_a.mp3").write_bytes(b"audio-bytes")

    client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )

    captured_yt: dict = {}
    captured_nuc_job: dict = {}

    def fake_yt_upload(
        video_path,
        title,
        description,
        visibility,
        playlist_id,
        thumbnail_path,
        progress_cb,
        settings,
        **kwargs,
    ):
        captured_yt["title"] = title
        captured_yt["description"] = description
        progress_cb(100, "Done")
        return {
            "video_id": "yt_multi_1",
            "url": "https://www.youtube.com/watch?v=yt_multi_1",
            "studio_url": "https://studio.youtube.com/video/yt_multi_1/edit",
        }

    async def fake_nuc_publish(
        job, audio_path, thumbnail_path, log_cb, screenshot_dir, settings
    ):
        captured_nuc_job.update(job)
        log_cb("Nucleus ok")
        return {"sermon_url": "https://app.nucleus.church/sermons/multi", "screenshots": []}

    monkeypatch.setattr(youtube_service, "upload_video", fake_yt_upload)
    monkeypatch.setattr(nucleus_service, "publish_sermon", fake_nuc_publish)

    res = client.post(
        "/api/jobs",
        json={
            "title": "United In Spirit",
            "sermon_date": "2026-12-13",
            "sermon_time": "10:30",
            "speaker_name": "",
            "speakers": [
                {"name": "Kristy Harrison", "title": "Pastor", "is_guest": False},
                {"name": "Katie Stevens", "title": "", "is_guest": True},
            ],
            "scriptures": [
                {"version": "ESV", "book": "Galatians", "chapter": "6", "verse": "7-10"},
                {"version": "NIV", "book": "Romans", "chapter": "8", "verse": "1-4"},
            ],
            "topics": ["Patience", "Holy Spirit", "patience"],
            "description": "Walking together.",
            "playlist_id": "pl_series",
            "playlist_name": "Fruit",
            "visibility": "private",
            "nucleus_privacy": "hidden",
            "nucleus_playlist_position": "Add to Top",
            "nucleus_include_in_podcast": False,
            "video_source": "incoming",
            "video_ref": "multi_v.mp4",
            "audio_source": "incoming",
            "audio_ref": "multi_a.mp3",
        },
    )
    assert res.status_code == 201, res.text
    job_id = res.json()["id"]
    job = _wait_for_terminal(client, job_id)
    assert job["status"] == "completed"

    assert "Speaker: Pastor Kristy Harrison & Katie Stevens" in captured_yt["description"]
    assert "Key Scripture: Galatians 6:7-10; Romans 8:1-4" in captured_yt["description"]

    assert nucleus_service._resolve_speaker_list(captured_nuc_job) == [
        "Kristy Harrison",
        "Katie Stevens",
    ]
    assert captured_nuc_job["sermon_time"] == "10:30"
    assert captured_nuc_job["nucleus_privacy"] == "hidden"
    assert captured_nuc_job["nucleus_playlist_position"] == "Add to Top"
    assert captured_nuc_job["nucleus_include_in_podcast"] is False
    assert len(captured_nuc_job["scriptures"]) == 2
    assert captured_nuc_job["topics"] == ["Patience", "Holy Spirit"]

    assert job["sermon_time"] == "10:30"
    assert job["nucleus_privacy"] == "hidden"
    assert job["nucleus_playlist_position"] == "Add to Top"
    assert job["nucleus_include_in_podcast"] is False
    assert job["topics"] == ["Patience", "Holy Spirit"]
    assert len(job["speakers"]) == 2
    assert len(job["scriptures"]) == 2
