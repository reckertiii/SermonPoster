from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserResponse(BaseModel):
    id: int
    username: str
    role: Literal["admin", "volunteer"]


class PasswordChangeRequest(BaseModel):
    target_username: Literal["admin", "volunteer"]
    new_password: str = Field(min_length=6, max_length=256)


class SpeakerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class SpeakerUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    active: bool = True


class SpeakerResponse(BaseModel):
    id: int
    name: str
    active: bool
    created_at: str


class IncomingFileItem(BaseModel):
    relative_path: str
    name: str
    kind: Literal["video", "audio"]
    size_bytes: int
    modified_at: str


class UploadedFileResponse(BaseModel):
    staging_path: str
    original_name: str
    category: Literal["video", "audio", "thumbnail"]
    size_bytes: int
    warning: str | None = None


class PublicSettingsResponse(BaseModel):
    church_name: str
    footer_template: str
    youtube_default_visibility: Literal["private", "unlisted", "public"]
    default_sermon_date: str


class AdminSettingsResponse(BaseModel):
    church_name: str
    footer_template: str
    youtube_default_visibility: Literal["private", "unlisted", "public"]
    nucleus_url: str
    nucleus_email: str
    has_nucleus_password: bool
    youtube_client_id: str
    has_youtube_client_secret: bool
    has_youtube_token: bool
    incoming_dir: str
    archive_dir: str
    effective_incoming_dir: str
    effective_archive_dir: str
    storage_root_dir: str


class AdminSettingsUpdate(BaseModel):
    church_name: str | None = None
    footer_template: str | None = None
    youtube_default_visibility: Literal["private", "unlisted", "public"] | None = None
    nucleus_url: str | None = None
    nucleus_email: str | None = None
    nucleus_password: str | None = None
    youtube_client_id: str | None = None
    youtube_client_secret: str | None = None
    incoming_dir: str | None = None
    archive_dir: str | None = None


class StorageMkdirRequest(BaseModel):
    parent_path: str = Field(min_length=1)
    folder_name: str = Field(min_length=1, max_length=120)


class YouTubePlaylistCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    privacy_status: Literal["private", "unlisted", "public"] = "public"


class YouTubeExchangeCodeRequest(BaseModel):
    code: str = Field(min_length=1)
    redirect_uri: str | None = None


class JobCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    sermon_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    speaker_name: str = Field(min_length=1, max_length=120)
    is_guest_speaker: bool = False
    scripture: str = ""
    description: str = ""
    playlist_id: str = ""
    playlist_name: str = ""
    create_new_playlist: bool = False
    visibility: Literal["private", "unlisted", "public"] = "private"
    video_source: Literal["incoming", "upload"]
    video_ref: str = Field(min_length=1)
    audio_source: Literal["incoming", "upload"]
    audio_ref: str = Field(min_length=1)
    thumbnail_ref: str | None = None


class JobRetryRequest(BaseModel):
    start_stage: Literal["youtube", "nucleus", "archive"] | None = None


class JobLogEntry(BaseModel):
    timestamp: str
    level: str
    stage: str
    message: str


class JobResponse(BaseModel):
    id: str
    status: str
    current_stage: str
    progress_percent: int
    title: str
    sermon_date: str
    speaker_name: str
    is_guest_speaker: bool
    scripture: str
    description: str
    playlist_id: str
    playlist_name: str
    create_new_playlist: bool
    visibility: str
    video_source: str
    video_path: str
    audio_source: str
    audio_path: str
    thumbnail_path: str | None
    rendered_title: str
    rendered_description: str
    youtube_status: str
    youtube_video_id: str
    youtube_url: str
    youtube_error: str
    nucleus_status: str
    nucleus_sermon_url: str
    nucleus_error: str
    archive_status: str
    archive_dir: str
    archive_video_path: str
    archive_audio_path: str
    archive_error: str
    logs: list[JobLogEntry]
    screenshots: list[str]
    created_by: str
    created_at: str
    updated_at: str
