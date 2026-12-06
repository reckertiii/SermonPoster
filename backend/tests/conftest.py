from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app


@pytest.fixture()
def app_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    config_dir = tmp_path / "config"
    incoming_dir = tmp_path / "incoming"
    archive_dir = tmp_path / "archive"
    storage_root_dir = tmp_path / "storage"
    tmp_upload_dir = tmp_path / "tmp_uploads"

    monkeypatch.setenv("CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("INCOMING_DIR", str(incoming_dir))
    monkeypatch.setenv("ARCHIVE_DIR", str(archive_dir))
    monkeypatch.setenv("STORAGE_ROOT_DIR", str(storage_root_dir))
    monkeypatch.setenv("TMP_UPLOAD_DIR", str(tmp_upload_dir))
    monkeypatch.setenv("APP_SECRET_KEY", "test-secret-key-for-pytest")
    monkeypatch.setenv("DEFAULT_ADMIN_PASSWORD", "admin-test-pass")
    monkeypatch.setenv("DEFAULT_VOLUNTEER_PASSWORD", "volunteer-test-pass")

    get_settings.cache_clear()
    settings = get_settings()

    app = create_app()
    with TestClient(app) as client:
        yield {
            "client": client,
            "settings": settings,
            "config_dir": config_dir,
            "incoming_dir": incoming_dir,
            "archive_dir": archive_dir,
            "storage_root_dir": storage_root_dir,
            "tmp_upload_dir": tmp_upload_dir,
        }

    get_settings.cache_clear()
