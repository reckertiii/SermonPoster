from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    config_dir: Path = Path("./data/config")
    incoming_dir: Path = Path("./data/incoming")
    archive_dir: Path = Path("./data/archive")
    storage_root_dir: Path = Path("./data/storage")
    tmp_upload_dir: Path = Path("./data/tmp_uploads")
    static_dir: Path | None = None

    app_secret_key: str = ""
    default_admin_password: str = "gcf-admin-change-me"
    default_volunteer_password: str = "gcf-volunteer-change-me"
    public_base_url: str = ""
    port: int = 8080
    session_ttl_hours: int = 24 * 7

    @property
    def db_path(self) -> Path:
        return self.config_dir / "sermon_poster.db"

    @property
    def secret_key_path(self) -> Path:
        return self.config_dir / "secret.key"

    @property
    def nucleus_selectors_path(self) -> Path:
        return self.config_dir / "nucleus_selectors.json"

    @property
    def debug_dir(self) -> Path:
        return self.config_dir / "debug"

    @property
    def staging_dir(self) -> Path:
        return self.tmp_upload_dir / "staging"

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        for directory in (
            self.config_dir,
            self.incoming_dir,
            self.archive_dir,
            self.storage_root_dir,
            self.tmp_upload_dir,
            self.staging_dir,
            self.debug_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
