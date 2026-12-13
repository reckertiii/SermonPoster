from __future__ import annotations

import shutil
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.database import get_db
from app.services import nucleus as nucleus_service
from app.services import smb_storage
from app.services import youtube as youtube_service


class _FakeSmbDirEntry:
    def __init__(self, path: Path):
        self._path = path
        self.name = path.name

    def is_dir(self) -> bool:
        return self._path.is_dir()

    def is_file(self) -> bool:
        return self._path.is_file()

    def stat(self):
        return self._path.stat()


class _FakeScandirCtx:
    def __init__(self, path: Path):
        self._entries = [_FakeSmbDirEntry(p) for p in path.iterdir()]

    def __enter__(self):
        return iter(self._entries)

    def __exit__(self, exc_type, exc, tb):
        return False


def _install_fake_smb(monkeypatch, smb_root: Path):
    """Map \\\\host\\share\\... UNC paths into tmp_path/smb_root/<host>/<share>/..."""

    def unc_to_local(unc: str) -> Path:
        stripped = unc.lstrip("\\")
        parts = [p for p in stripped.split("\\") if p]
        assert len(parts) >= 2, f"Invalid UNC: {unc}"
        return smb_root.joinpath(*parts)

    def fake_stat(unc: str, **kwargs):
        p = unc_to_local(unc)
        if not p.exists():
            raise FileNotFoundError(unc)
        return p.stat()

    def fake_scandir(unc: str, **kwargs):
        p = unc_to_local(unc)
        if not p.is_dir():
            raise FileNotFoundError(unc)
        return _FakeScandirCtx(p)

    def fake_makedirs(unc: str, exist_ok: bool = False, **kwargs):
        unc_to_local(unc).mkdir(parents=True, exist_ok=exist_ok)

    def fake_open_file(unc: str, mode: str = "r", **kwargs):
        p = unc_to_local(unc)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p.open(mode)

    def fake_rename(src: str, dst: str, **kwargs):
        s = unc_to_local(src)
        d = unc_to_local(dst)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(s), str(d))

    def fake_remove(unc: str, **kwargs):
        p = unc_to_local(unc)
        if not p.exists():
            raise FileNotFoundError(unc)
        p.unlink()

    def fake_exists(unc: str, **kwargs) -> bool:
        return unc_to_local(unc).exists()

    def fake_isdir(unc: str, **kwargs) -> bool:
        return unc_to_local(unc).is_dir()

    monkeypatch.setattr(smb_storage.smbclient, "stat", fake_stat)
    monkeypatch.setattr(smb_storage.smbclient, "scandir", fake_scandir)
    monkeypatch.setattr(smb_storage.smbclient, "makedirs", fake_makedirs)
    monkeypatch.setattr(smb_storage.smbclient, "open_file", fake_open_file)
    monkeypatch.setattr(smb_storage.smbclient, "rename", fake_rename)
    monkeypatch.setattr(smb_storage.smbclient, "remove", fake_remove)
    monkeypatch.setattr(smb_storage.smbclient, "path", SimpleNamespace(exists=fake_exists, isdir=fake_isdir))


def _wait_terminal(client, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("completed", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError("Timed out waiting for job")


def test_smb_subpath_traversal_rejected():
    assert smb_storage.normalize_smb_subpath("\\sermons\\incoming/") == "sermons/incoming"
    with pytest.raises(ValueError):
        smb_storage.normalize_smb_subpath("../secrets")
    with pytest.raises(ValueError):
        smb_storage.normalize_smb_subpath("sermons/../other")
    with pytest.raises(ValueError):
        smb_storage.normalize_smb_subpath("bad\x00path")


def test_smb_settings_browse_mkdir_and_same_share_pipeline(app_env, tmp_path, monkeypatch):
    client = app_env["client"]
    settings = app_env["settings"]
    smb_root = tmp_path / "fake_smb"
    share_dir = smb_root / "nas.local" / "media"
    (share_dir / "incoming" / "Sunday").mkdir(parents=True, exist_ok=True)
    (share_dir / "incoming" / "Sunday" / "sermon.mp4").write_bytes(b"smb-video-bytes")
    (share_dir / "incoming" / "Sunday" / "sermon.mp3").write_bytes(b"smb-audio-bytes")
    (share_dir / "incoming" / ".hidden.mp4").write_bytes(b"ignored")
    (share_dir / "incoming" / "#recycle").mkdir(parents=True, exist_ok=True)
    (share_dir / "incoming" / "#recycle" / "deleted.mp4").write_bytes(b"ignored")
    (share_dir / "archive").mkdir(parents=True, exist_ok=True)

    _install_fake_smb(monkeypatch, smb_root)

    # Volunteer is blocked from SMB admin endpoints
    client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )
    assert (
        client.post(
            "/api/settings/storage/smb/test",
            json={"target": "incoming", "host": "nas.local", "share": "media", "path": "incoming"},
        ).status_code
        == 403
    )

    # Admin login
    client.post("/api/auth/logout")
    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )

    # Test & browse SMB share
    test_res = client.post(
        "/api/settings/storage/smb/test",
        json={
            "target": "incoming",
            "host": "nas.local",
            "port": 445,
            "share": "media",
            "path": "incoming",
            "username": "sermon",
            "password": "smb-secret-password",
            "domain": "WORKGROUP",
        },
    )
    assert test_res.status_code == 200
    assert test_res.json()["uri"] == "smb://nas.local/media/incoming"

    browse_res = client.post(
        "/api/settings/storage/smb/browse",
        json={
            "target": "incoming",
            "host": "nas.local",
            "port": 445,
            "share": "media",
            "path": "incoming",
            "username": "sermon",
            "password": "smb-secret-password",
        },
    )
    assert browse_res.status_code == 200
    assert browse_res.json()["display_path"] == "smb://nas.local/media/incoming"
    assert browse_res.json()["parent_path"] == ""
    assert [d["name"] for d in browse_res.json()["directories"]] == ["Sunday"]

    mk_res = client.post(
        "/api/settings/storage/smb/mkdir",
        json={
            "target": "archive",
            "host": "nas.local",
            "port": 445,
            "share": "media",
            "parent_path": "archive",
            "folder_name": "Sermons",
            "username": "sermon",
            "password": "smb-secret-password",
        },
    )
    assert mk_res.status_code == 201
    assert mk_res.json()["created_path"] == "archive/Sermons"
    assert (share_dir / "archive" / "Sermons").is_dir()

    # Persist SMB configuration for both Incoming and Archive
    put_res = client.put(
        "/api/settings",
        json={
            "incoming_storage_type": "smb",
            "incoming_smb_host": "nas.local",
            "incoming_smb_port": "445",
            "incoming_smb_share": "media",
            "incoming_smb_path": "incoming",
            "incoming_smb_username": "sermon",
            "incoming_smb_password": "smb-secret-password",
            "archive_storage_type": "smb",
            "archive_smb_host": "nas.local",
            "archive_smb_port": "445",
            "archive_smb_share": "media",
            "archive_smb_path": "archive/Sermons",
            "archive_smb_username": "sermon",
            "archive_smb_password": "smb-secret-password",
        },
    )
    assert put_res.status_code == 200
    body = put_res.json()
    assert body["incoming_storage_type"] == "smb"
    assert body["archive_storage_type"] == "smb"
    assert body["has_incoming_smb_password"] is True
    assert body["has_archive_smb_password"] is True
    assert body["effective_incoming_dir"] == "smb://nas.local/media/incoming"
    assert body["effective_archive_dir"] == "smb://nas.local/media/archive/Sermons"

    # Password is encrypted in SQLite
    with get_db(settings) as conn:
        raw_pw = conn.execute(
            "SELECT value, is_encrypted FROM settings WHERE key = 'incoming_smb_password'"
        ).fetchone()
        assert raw_pw["is_encrypted"] == 1
        assert raw_pw["value"] != "smb-secret-password"

    # Incoming file listing reads from SMB and ignores .hidden / #recycle
    listed = client.get("/api/files/incoming?kind=all")
    assert listed.status_code == 200
    assert {i["relative_path"] for i in listed.json()} == {
        "Sunday/sermon.mp4",
        "Sunday/sermon.mp3",
    }

    # Run full pipeline -> downloads from SMB for YouTube & Nucleus, then renames into SMB archive
    seen_yt_bytes = {}
    seen_nuc_bytes = {}

    def fake_yt_upload(
        video_path, title, description, visibility, playlist_id, thumbnail_path, progress_cb, settings
    ):
        seen_yt_bytes["video"] = video_path.read_bytes()
        return {
            "video_id": "smbvid1",
            "url": "https://www.youtube.com/watch?v=smbvid1",
            "studio_url": "https://studio.youtube.com/video/smbvid1/edit",
        }

    async def fake_nuc_publish(job, audio_path, thumbnail_path, log_cb, screenshot_dir, settings):
        seen_nuc_bytes["audio"] = audio_path.read_bytes()
        return {"sermon_url": "https://app.nucleus.church/sermons/smb", "screenshots": []}

    monkeypatch.setattr(youtube_service, "upload_video", fake_yt_upload)
    monkeypatch.setattr(nucleus_service, "publish_sermon", fake_nuc_publish)

    job_res = client.post(
        "/api/jobs",
        json={
            "title": "SMB Sunday",
            "sermon_date": "2026-12-13",
            "speaker_name": "Kristy Harrison",
            "speaker_title": "Pastor",
            "video_source": "incoming",
            "video_ref": "Sunday/sermon.mp4",
            "audio_source": "incoming",
            "audio_ref": "Sunday/sermon.mp3",
        },
    )
    assert job_res.status_code == 201
    job = _wait_terminal(client, job_res.json()["id"])
    assert job["status"] == "completed"
    assert seen_yt_bytes["video"] == b"smb-video-bytes"
    assert seen_nuc_bytes["audio"] == b"smb-audio-bytes"

    archived_folder = share_dir / "archive" / "Sermons" / "2026"
    assert archived_folder.is_dir()
    assert (archived_folder / "2026-12-13 - SMB Sunday.mp4").read_bytes() == b"smb-video-bytes"
    assert (archived_folder / "2026-12-13 - SMB Sunday.mp3").read_bytes() == b"smb-audio-bytes"
    assert not (share_dir / "incoming" / "Sunday" / "sermon.mp4").exists()
    assert not (share_dir / "incoming" / "Sunday" / "sermon.mp3").exists()
    assert job["archive_dir"] == "smb://nas.local/media/archive/Sermons/2026"
    # Temporary staged SMB downloads cleaned up
    assert list(settings.staging_dir.glob(f"{job['id']}_*")) == []


def test_smb_incoming_to_local_archive(app_env, tmp_path, monkeypatch):
    client = app_env["client"]
    archive_dir: Path = app_env["archive_dir"]
    smb_root = tmp_path / "fake_smb"
    share_dir = smb_root / "nas.local" / "inshare"
    (share_dir / "drop").mkdir(parents=True, exist_ok=True)
    (share_dir / "drop" / "vid.mp4").write_bytes(b"v-bytes")
    (share_dir / "drop" / "aud.mp3").write_bytes(b"a-bytes")

    _install_fake_smb(monkeypatch, smb_root)

    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )
    client.put(
        "/api/settings",
        json={
            "incoming_storage_type": "smb",
            "incoming_smb_host": "nas.local",
            "incoming_smb_share": "inshare",
            "incoming_smb_path": "drop",
            "archive_storage_type": "local",
        },
    )

    monkeypatch.setattr(
        youtube_service,
        "upload_video",
        lambda *a, **kw: {"video_id": "v2", "url": "https://www.youtube.com/watch?v=v2", "studio_url": ""},
    )

    async def fake_nuc(*a, **kw):
        return {"sermon_url": "https://app.nucleus.church/sermons/2", "screenshots": []}

    monkeypatch.setattr(nucleus_service, "publish_sermon", fake_nuc)

    res = client.post(
        "/api/jobs",
        json={
            "title": "Cross Storage Sermon",
            "sermon_date": "2026-12-13",
            "speaker_name": "Kristy Harrison",
            "video_source": "incoming",
            "video_ref": "vid.mp4",
            "audio_source": "incoming",
            "audio_ref": "aud.mp3",
        },
    )
    assert res.status_code == 201
    job = _wait_terminal(client, res.json()["id"])
    assert job["status"] == "completed"
    dest_dir = archive_dir / "2026"
    assert (dest_dir / "2026-12-13 - Cross Storage Sermon.mp4").read_bytes() == b"v-bytes"
    assert (dest_dir / "2026-12-13 - Cross Storage Sermon.mp3").read_bytes() == b"a-bytes"
    assert not (share_dir / "drop" / "vid.mp4").exists()
    assert not (share_dir / "drop" / "aud.mp3").exists()


def test_local_incoming_to_smb_archive(app_env, tmp_path, monkeypatch):
    client = app_env["client"]
    incoming: Path = app_env["incoming_dir"]
    (incoming / "local_vid.mp4").write_bytes(b"loc-v")
    (incoming / "local_aud.mp3").write_bytes(b"loc-a")

    smb_root = tmp_path / "fake_smb"
    arch_share = smb_root / "nas.local" / "archive_share"
    (arch_share / "sermons").mkdir(parents=True, exist_ok=True)
    _install_fake_smb(monkeypatch, smb_root)

    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )
    client.put(
        "/api/settings",
        json={
            "incoming_storage_type": "local",
            "archive_storage_type": "smb",
            "archive_smb_host": "nas.local",
            "archive_smb_share": "archive_share",
            "archive_smb_path": "sermons",
        },
    )

    monkeypatch.setattr(
        youtube_service,
        "upload_video",
        lambda *a, **kw: {"video_id": "v3", "url": "https://www.youtube.com/watch?v=v3", "studio_url": ""},
    )

    async def fake_nuc(*a, **kw):
        return {"sermon_url": "https://app.nucleus.church/sermons/3", "screenshots": []}

    monkeypatch.setattr(nucleus_service, "publish_sermon", fake_nuc)

    res = client.post(
        "/api/jobs",
        json={
            "title": "Local To SMB",
            "sermon_date": "2026-12-13",
            "speaker_name": "Kristy Harrison",
            "video_source": "incoming",
            "video_ref": "local_vid.mp4",
            "audio_source": "incoming",
            "audio_ref": "local_aud.mp3",
        },
    )
    assert res.status_code == 201
    job = _wait_terminal(client, res.json()["id"])
    assert job["status"] == "completed"
    dest = arch_share / "sermons" / "2026"
    assert (dest / "2026-12-13 - Local To SMB.mp4").read_bytes() == b"loc-v"
    assert (dest / "2026-12-13 - Local To SMB.mp3").read_bytes() == b"loc-a"
    assert not (incoming / "local_vid.mp4").exists()
    assert not (incoming / "local_aud.mp3").exists()


def test_smb_separate_video_audio_thumbnail_archives_from_uploads(app_env, tmp_path, monkeypatch):
    client = app_env["client"]
    settings = app_env["settings"]

    smb_root = tmp_path / "fake_smb"
    share_dir = smb_root / "192.168.32.104" / "Grace Cortland"
    vid_sub = "Worship (Music, Audio)/Online Sermon Video Downloads"
    aud_sub = "Worship (Music, Audio)/Online Sermon Audio Downloads"
    thm_sub = "Worship (Music, Audio)/Online Sermon Thumbnails"
    (share_dir / vid_sub).mkdir(parents=True, exist_ok=True)
    (share_dir / aud_sub).mkdir(parents=True, exist_ok=True)
    (share_dir / thm_sub).mkdir(parents=True, exist_ok=True)
    _install_fake_smb(monkeypatch, smb_root)

    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )
    put_res = client.put(
        "/api/settings",
        json={
            "archive_storage_type": "smb",
            "archive_smb_host": "192.168.32.104",
            "archive_smb_share": "Grace Cortland",
            "archive_video_smb_path": vid_sub,
            "archive_audio_smb_path": aud_sub,
            "archive_thumbnail_smb_path": thm_sub,
        },
    )
    assert put_res.status_code == 200
    body = put_res.json()
    assert body["effective_archive_video_dir"] == f"smb://192.168.32.104/Grace Cortland/{vid_sub}"
    assert body["effective_archive_audio_dir"] == f"smb://192.168.32.104/Grace Cortland/{aud_sub}"
    assert (
        body["effective_archive_thumbnail_dir"]
        == f"smb://192.168.32.104/Grace Cortland/{thm_sub}"
    )

    monkeypatch.setattr(
        youtube_service,
        "upload_video",
        lambda *a, **kw: {
            "video_id": "smb_sep_1",
            "url": "https://www.youtube.com/watch?v=smb_sep_1",
            "studio_url": "",
        },
    )

    async def fake_nuc(*a, **kw):
        return {"sermon_url": "https://app.nucleus.church/sermons/smb-sep", "screenshots": []}

    monkeypatch.setattr(nucleus_service, "publish_sermon", fake_nuc)

    up_v = client.post(
        "/api/files/upload",
        data={"category": "video"},
        files={"file": ("sunday.mp4", b"mp4-upload-bytes", "video/mp4")},
    ).json()
    up_a = client.post(
        "/api/files/upload",
        data={"category": "audio"},
        files={"file": ("sunday.m4a", b"m4a-upload-bytes", "audio/mp4")},
    ).json()
    up_t = client.post(
        "/api/files/upload",
        data={"category": "thumbnail"},
        files={"file": ("thumb.png", b"png-upload-bytes", "image/png")},
    ).json()

    job_res = client.post(
        "/api/jobs",
        json={
            "title": "Busy & Distracted",
            "sermon_date": "2026-12-13",
            "speaker_name": "Katie Stevens",
            "video_source": "upload",
            "video_ref": up_v["staging_path"],
            "audio_source": "upload",
            "audio_ref": up_a["staging_path"],
            "thumbnail_ref": up_t["staging_path"],
        },
    )
    assert job_res.status_code == 201
    job = _wait_terminal(client, job_res.json()["id"])
    assert job["status"] == "completed"

    assert (share_dir / vid_sub / "2026" / "2026-12-13 - Busy & Distracted.mp4").read_bytes() == (
        b"mp4-upload-bytes"
    )
    assert (share_dir / aud_sub / "2026" / "2026-12-13 - Busy & Distracted.m4a").read_bytes() == (
        b"m4a-upload-bytes"
    )
    assert (share_dir / thm_sub / "2026" / "2026-12-13 - Busy & Distracted.png").read_bytes() == (
        b"png-upload-bytes"
    )
    assert (
        job["archive_video_path"]
        == f"smb://192.168.32.104/Grace Cortland/{vid_sub}/2026/2026-12-13 - Busy & Distracted.mp4"
    )
    assert (
        job["archive_audio_path"]
        == f"smb://192.168.32.104/Grace Cortland/{aud_sub}/2026/2026-12-13 - Busy & Distracted.m4a"
    )
    assert (
        job["archive_thumbnail_path"]
        == f"smb://192.168.32.104/Grace Cortland/{thm_sub}/2026/2026-12-13 - Busy & Distracted.png"
    )
    assert list(settings.staging_dir.glob("*")) == []
