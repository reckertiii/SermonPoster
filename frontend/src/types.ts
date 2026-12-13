export type UserRole = 'admin' | 'volunteer'
export type NucleusPrivacy = 'public' | 'hidden' | 'private'
export type PlaylistPosition = 'Add to Bottom' | 'Add to Top'
export type AiVisionProvider = 'ollama' | 'openai_compat'

export interface SpeakerInput {
  name: string
  title: string
  is_guest: boolean
}

export interface ScriptureRef {
  version: string
  book: string
  chapter: string
  verse: string
}

export interface User {
  id: number
  username: string
  role: UserRole
}

export interface UserDetail extends User {
  created_at: string
  updated_at: string
}

export interface Speaker {
  id: number
  name: string
  title: string
  display_name: string
  active: boolean
  created_at: string
}

export interface IncomingFile {
  relative_path: string
  name: string
  kind: 'video' | 'audio'
  size_bytes: number
  modified_at: string
}

export interface UploadedFile {
  staging_path: string
  original_name: string
  category: 'video' | 'audio' | 'thumbnail'
  size_bytes: number
  warning?: string | null
}

export interface YouTubePlaylist {
  id: string
  title: string
  item_count: number
}

export interface YouTubeStatus {
  configured: boolean
  connected: boolean
  channel_title: string | null
  channel_id: string | null
  error: string | null
}

export interface PublicSettings {
  church_name: string
  footer_template: string
  youtube_default_visibility: 'private' | 'unlisted' | 'public'
  default_sermon_date: string
  nucleus_default_privacy: NucleusPrivacy
  nucleus_default_service_time: string
  nucleus_default_bible_version: string
  nucleus_default_playlist_position: PlaylistPosition
  nucleus_include_in_podcast_default: boolean
}

export interface AdminSettings {
  church_name: string
  footer_template: string
  youtube_default_visibility: 'private' | 'unlisted' | 'public'
  nucleus_url: string
  nucleus_email: string
  has_nucleus_password: boolean
  nucleus_default_privacy: NucleusPrivacy
  nucleus_default_service_time: string
  nucleus_default_bible_version: string
  nucleus_default_playlist_position: PlaylistPosition
  nucleus_include_in_podcast_default: boolean
  ai_vision_enabled: boolean
  ai_vision_provider: AiVisionProvider
  ai_vision_base_url: string
  ai_vision_model: string
  has_ai_vision_api_key: boolean
  youtube_client_id: string
  has_youtube_client_secret: boolean
  has_youtube_token: boolean
  incoming_dir: string
  archive_dir: string
  archive_video_dir: string
  archive_audio_dir: string
  archive_thumbnail_dir: string
  effective_incoming_dir: string
  effective_archive_dir: string
  effective_archive_video_dir: string
  effective_archive_audio_dir: string
  effective_archive_thumbnail_dir: string
  storage_root_dir: string
  incoming_storage_type: 'local' | 'smb'
  incoming_smb_host: string
  incoming_smb_port: string
  incoming_smb_share: string
  incoming_smb_path: string
  incoming_smb_username: string
  has_incoming_smb_password: boolean
  incoming_smb_domain: string
  archive_storage_type: 'local' | 'smb'
  archive_smb_host: string
  archive_smb_port: string
  archive_smb_share: string
  archive_smb_path: string
  archive_video_smb_path: string
  archive_audio_smb_path: string
  archive_thumbnail_smb_path: string
  archive_smb_username: string
  has_archive_smb_password: boolean
  archive_smb_domain: string
}

export interface SmbConnectionPayload {
  target: 'incoming' | 'archive'
  host: string
  port: number
  share: string
  path: string
  username: string
  password?: string
  domain: string
}

export interface StorageRootItem {
  name: string
  path: string
  exists: boolean
  writable: boolean
}

export interface StorageDirEntry {
  name: string
  path: string
  writable: boolean
}

export interface StorageRootsResponse {
  roots: StorageRootItem[]
  incoming_dir: string
  archive_dir: string
  archive_video_dir?: string
  archive_audio_dir?: string
  archive_thumbnail_dir?: string
  effective_incoming_dir: string
  effective_archive_dir: string
  effective_archive_video_dir?: string
  effective_archive_audio_dir?: string
  effective_archive_thumbnail_dir?: string
  storage_root_dir: string
  incoming_storage_type?: 'local' | 'smb'
  archive_storage_type?: 'local' | 'smb'
}

export interface StorageBrowseResponse {
  current_path: string
  display_path?: string
  parent_path: string | null
  writable: boolean
  directories: StorageDirEntry[]
}

export interface JobLogEntry {
  timestamp: string
  level: string
  stage: string
  message: string
}

export interface SermonJob {
  id: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  current_stage: string
  progress_percent: number
  title: string
  sermon_date: string
  sermon_time: string
  speaker_name: string
  speaker_title: string
  speakers: SpeakerInput[]
  is_guest_speaker: boolean
  scripture: string
  scriptures: ScriptureRef[]
  topics: string[]
  description: string
  playlist_id: string
  playlist_name: string
  create_new_playlist: boolean
  visibility: 'private' | 'unlisted' | 'public'
  nucleus_privacy: NucleusPrivacy
  nucleus_playlist_position: PlaylistPosition
  nucleus_include_in_podcast: boolean
  video_source: 'incoming' | 'upload'
  video_path: string
  audio_source: 'incoming' | 'upload'
  audio_path: string
  thumbnail_path: string | null
  rendered_title: string
  rendered_description: string
  youtube_status: string
  youtube_video_id: string
  youtube_url: string
  youtube_error: string
  nucleus_status: string
  nucleus_sermon_url: string
  nucleus_error: string
  archive_status: string
  archive_dir: string
  archive_video_path: string
  archive_audio_path: string
  archive_thumbnail_path: string
  archive_error: string
  logs: JobLogEntry[]
  screenshots: string[]
  created_by: string
  created_at: string
  updated_at: string
}

export interface InspectedElement {
  tag: string
  type: string
  name: string
  id: string
  placeholder: string
  aria_label: string
  role: string
  accept: string
  text: string
}
