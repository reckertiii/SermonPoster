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


class UserDetailResponse(BaseModel):
    id: int
    username: str
    role: Literal["admin", "volunteer"]
    created_at: str
    updated_at: str


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str = Field(min_length=6, max_length=256)
    role: Literal["admin", "volunteer"] = "volunteer"


class UserUpdateRequest(BaseModel):
    role: Literal["admin", "volunteer"] | None = None
    password: str | None = Field(default=None, min_length=6, max_length=256)


class PasswordChangeRequest(BaseModel):
    target_username: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=6, max_length=256)


class SpeakerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    title: str = Field(default="", max_length=60)


class SpeakerUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    title: str = Field(default="", max_length=60)
    active: bool = True


class SpeakerResponse(BaseModel):
    id: int
    name: str
    title: str = ""
    display_name: str = ""
    active: bool
    created_at: str


class SpeakerInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    title: str = Field(default="", max_length=60)
    is_guest: bool = False


class ScriptureRef(BaseModel):
    version: str = Field(default="NIV", max_length=20)
    book: str = Field(min_length=1, max_length=60)
    chapter: str = Field(min_length=1, max_length=16)
    verse: str = Field(default="", max_length=32)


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
    nucleus_default_privacy: Literal["public", "hidden", "private"] = "public"
    nucleus_default_service_time: str = "09:00"
    nucleus_default_bible_version: str = "NIV"
    nucleus_default_playlist_position: Literal["Add to Bottom", "Add to Top"] = "Add to Bottom"
    nucleus_include_in_podcast_default: bool = True


class AdminSettingsResponse(BaseModel):
    church_name: str
    footer_template: str
    youtube_default_visibility: Literal["private", "unlisted", "public"]
    nucleus_url: str
    nucleus_email: str
    has_nucleus_password: bool
    nucleus_default_privacy: Literal["public", "hidden", "private"] = "public"
    nucleus_default_service_time: str = "09:00"
    nucleus_default_bible_version: str = "NIV"
    nucleus_default_playlist_position: Literal["Add to Bottom", "Add to Top"] = "Add to Bottom"
    nucleus_include_in_podcast_default: bool = True
    ai_vision_enabled: bool = False
    ai_vision_provider: Literal["ollama", "openai_compat"] = "ollama"
    ai_vision_base_url: str = ""
    ai_vision_model: str = "qwen2.5vl:7b"
    has_ai_vision_api_key: bool = False
    youtube_client_id: str
    has_youtube_client_secret: bool
    has_youtube_token: bool
    incoming_dir: str
    archive_dir: str
    archive_video_dir: str = ""
    archive_audio_dir: str = ""
    archive_thumbnail_dir: str = ""
    effective_incoming_dir: str
    effective_archive_dir: str
    effective_archive_video_dir: str = ""
    effective_archive_audio_dir: str = ""
    effective_archive_thumbnail_dir: str = ""
    storage_root_dir: str
    incoming_storage_type: str = "local"
    incoming_smb_host: str = ""
    incoming_smb_port: str = "445"
    incoming_smb_share: str = ""
    incoming_smb_path: str = ""
    incoming_smb_username: str = ""
    has_incoming_smb_password: bool = False
    incoming_smb_domain: str = ""
    archive_storage_type: str = "local"
    archive_smb_host: str = ""
    archive_smb_port: str = "445"
    archive_smb_share: str = ""
    archive_smb_path: str = ""
    archive_video_smb_path: str = ""
    archive_audio_smb_path: str = ""
    archive_thumbnail_smb_path: str = ""
    archive_smb_username: str = ""
    has_archive_smb_password: bool = False
    archive_smb_domain: str = ""


class AdminSettingsUpdate(BaseModel):
    church_name: str | None = None
    footer_template: str | None = None
    youtube_default_visibility: Literal["private", "unlisted", "public"] | None = None
    nucleus_url: str | None = None
    nucleus_email: str | None = None
    nucleus_password: str | None = None
    nucleus_default_privacy: Literal["public", "hidden", "private"] | None = None
    nucleus_default_service_time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    nucleus_default_bible_version: str | None = None
    nucleus_default_playlist_position: Literal["Add to Bottom", "Add to Top"] | None = None
    nucleus_include_in_podcast_default: bool | None = None
    ai_vision_enabled: bool | None = None
    ai_vision_provider: Literal["ollama", "openai_compat"] | None = None
    ai_vision_base_url: str | None = None
    ai_vision_model: str | None = None
    ai_vision_api_key: str | None = None
    youtube_client_id: str | None = None
    youtube_client_secret: str | None = None
    incoming_dir: str | None = None
    archive_dir: str | None = None
    archive_video_dir: str | None = None
    archive_audio_dir: str | None = None
    archive_thumbnail_dir: str | None = None
    incoming_storage_type: Literal["local", "smb"] | None = None
    incoming_smb_host: str | None = None
    incoming_smb_port: str | None = None
    incoming_smb_share: str | None = None
    incoming_smb_path: str | None = None
    incoming_smb_username: str | None = None
    incoming_smb_password: str | None = None
    incoming_smb_domain: str | None = None
    archive_storage_type: Literal["local", "smb"] | None = None
    archive_smb_host: str | None = None
    archive_smb_port: str | None = None
    archive_smb_share: str | None = None
    archive_smb_path: str | None = None
    archive_video_smb_path: str | None = None
    archive_audio_smb_path: str | None = None
    archive_thumbnail_smb_path: str | None = None
    archive_smb_username: str | None = None
    archive_smb_password: str | None = None
    archive_smb_domain: str | None = None


class SmbConnectionRequest(BaseModel):
    target: Literal["incoming", "archive"]
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=445, ge=1, le=65535)
    share: str = Field(min_length=1, max_length=255)
    path: str = ""
    username: str = ""
    password: str | None = None
    domain: str = ""


class SmbMkdirRequest(SmbConnectionRequest):
    parent_path: str = ""
    folder_name: str = Field(min_length=1, max_length=120)


class StorageMkdirRequest(BaseModel):
    parent_path: str = Field(min_length=1)
    folder_name: str = Field(min_length=1, max_length=120)


class AiVisionTestRequest(BaseModel):
    provider: Literal["ollama", "openai_compat"] = "ollama"
    base_url: str = Field(min_length=1, max_length=500)
    model: str = Field(min_length=1, max_length=150)
    api_key: str | None = None


class YouTubePlaylistCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    privacy_status: Literal["private", "unlisted", "public"] = "public"


class YouTubeExchangeCodeRequest(BaseModel):
    code: str = Field(min_length=1)
    redirect_uri: str | None = None


class JobCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    sermon_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    sermon_time: str = Field(default="09:00", pattern=r"^\d{2}:\d{2}$")
    speaker_name: str = Field(default="", max_length=120)
    speaker_title: str = Field(default="", max_length=60)
    speakers: list[SpeakerInput] = Field(default_factory=list)
    is_guest_speaker: bool = False
    scripture: str = ""
    scriptures: list[ScriptureRef] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    description: str = ""
    playlist_id: str = ""
    playlist_name: str = ""
    create_new_playlist: bool = False
    visibility: Literal["private", "unlisted", "public"] = "private"
    nucleus_privacy: Literal["public", "hidden", "private"] = "public"
    nucleus_playlist_position: Literal["Add to Bottom", "Add to Top"] = "Add to Bottom"
    nucleus_include_in_podcast: bool = True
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
    sermon_time: str = "09:00"
    speaker_name: str
    speaker_title: str = ""
    speakers: list[SpeakerInput] = Field(default_factory=list)
    is_guest_speaker: bool
    scripture: str
    scriptures: list[ScriptureRef] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    description: str
    playlist_id: str
    playlist_name: str
    create_new_playlist: bool
    visibility: str
    nucleus_privacy: str = "public"
    nucleus_playlist_position: str = "Add to Bottom"
    nucleus_include_in_podcast: bool = True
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
    archive_thumbnail_path: str = ""
    archive_error: str
    logs: list[JobLogEntry]
    screenshots: list[str]
    created_by: str
    created_at: str
    updated_at: str
