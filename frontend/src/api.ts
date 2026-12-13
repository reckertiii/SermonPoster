import type {
  AdminSettings,
  AiVisionProvider,
  IncomingFile,
  InspectedElement,
  NucleusPrivacy,
  PlaylistPosition,
  PublicSettings,
  ScriptureRef,
  SermonJob,
  SmbConnectionPayload,
  Speaker,
  SpeakerInput,
  StorageBrowseResponse,
  StorageRootsResponse,
  UploadedFile,
  User,
  UserDetail,
  UserRole,
  YouTubePlaylist,
  YouTubeStatus,
} from './types'

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  })
  if (!res.ok) {
    let message = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (body?.detail) {
        message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
      }
    } catch {
      // ignore parse failure
    }
    throw new Error(message)
  }
  return res.json() as Promise<T>
}

export function uploadFileWithProgress(
  category: 'video' | 'audio' | 'thumbnail',
  file: File,
  onProgress: (percent: number) => void,
): Promise<UploadedFile> {
  return new Promise((resolve, reject) => {
    const formData = new FormData()
    formData.append('category', category)
    formData.append('file', file)

    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/files/upload')
    xhr.withCredentials = true

    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && ev.total > 0) {
        onProgress(Math.round((ev.loaded / ev.total) * 100))
      }
    }

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as UploadedFile)
        } catch {
          reject(new Error('Invalid upload response from server'))
        }
      } else {
        try {
          const err = JSON.parse(xhr.responseText)
          reject(new Error(err?.detail || `Upload failed (${xhr.status})`))
        } catch {
          reject(new Error(`Upload failed (${xhr.status})`))
        }
      }
    }

    xhr.onerror = () => reject(new Error('Network error while uploading file'))
    xhr.send(formData)
  })
}

export const api = {
  me: () => request<User>('/api/auth/me'),
  login: (username: string, password: string) =>
    request<User>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  logout: () => request<{ ok: boolean }>('/api/auth/logout', { method: 'POST' }),
  changePassword: (target_username: string, new_password: string) =>
    request<{ status: string; username: string }>('/api/auth/password', {
      method: 'POST',
      body: JSON.stringify({ target_username, new_password }),
    }),

  getUsers: () => request<UserDetail[]>('/api/users'),
  createUser: (username: string, password: string, role: UserRole) =>
    request<UserDetail>('/api/users', {
      method: 'POST',
      body: JSON.stringify({ username, password, role }),
    }),
  updateUser: (id: number, payload: { role?: UserRole; password?: string }) =>
    request<UserDetail>(`/api/users/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteUser: (id: number) =>
    request<{ deleted: boolean }>(`/api/users/${id}`, { method: 'DELETE' }),

  getIncomingFiles: (kind: 'video' | 'audio' | 'all') =>
    request<IncomingFile[]>(`/api/files/incoming?kind=${kind}`),

  getSpeakers: (includeInactive = false) =>
    request<Speaker[]>(`/api/speakers?include_inactive=${includeInactive}`),
  createSpeaker: (name: string, title = '') =>
    request<Speaker>('/api/speakers', {
      method: 'POST',
      body: JSON.stringify({ name, title }),
    }),
  updateSpeaker: (id: number, name: string, title: string, active: boolean) =>
    request<Speaker>(`/api/speakers/${id}`, {
      method: 'PUT',
      body: JSON.stringify({ name, title, active }),
    }),
  deleteSpeaker: (id: number) =>
    request<{ deleted: boolean }>(`/api/speakers/${id}`, { method: 'DELETE' }),

  getPublicSettings: () => request<PublicSettings>('/api/settings/public'),
  getAdminSettings: () => request<AdminSettings>('/api/settings'),
  updateAdminSettings: (payload: Record<string, string | boolean>) =>
    request<AdminSettings>('/api/settings', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  getStorageRoots: () => request<StorageRootsResponse>('/api/settings/storage/roots'),
  browseStorage: (path: string) =>
    request<StorageBrowseResponse>(
      `/api/settings/storage/browse?path=${encodeURIComponent(path)}`,
    ),
  createStorageFolder: (parent_path: string, folder_name: string) =>
    request<{ created_path: string }>('/api/settings/storage/mkdir', {
      method: 'POST',
      body: JSON.stringify({ parent_path, folder_name }),
    }),
  testSmbStorage: (payload: SmbConnectionPayload) =>
    request<{ ok: boolean; uri: string; message: string }>('/api/settings/storage/smb/test', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  browseSmbStorage: (payload: SmbConnectionPayload) =>
    request<StorageBrowseResponse>('/api/settings/storage/smb/browse', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  createSmbFolder: (
    payload: SmbConnectionPayload & { parent_path: string; folder_name: string },
  ) =>
    request<{ created_path: string; display_path: string }>('/api/settings/storage/smb/mkdir', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getYouTubeStatus: () => request<YouTubeStatus>('/api/youtube/status'),
  getYouTubeAuthUrl: (redirectUri?: string) => {
    const q = redirectUri ? `?redirect_uri=${encodeURIComponent(redirectUri)}` : ''
    return request<{ auth_url: string; redirect_uri: string }>(`/api/youtube/auth-url${q}`)
  },
  exchangeYouTubeCode: (code: string, redirect_uri?: string) =>
    request<{ connected: boolean }>('/api/youtube/exchange-code', {
      method: 'POST',
      body: JSON.stringify({ code, redirect_uri }),
    }),
  disconnectYouTube: () =>
    request<{ connected: boolean }>('/api/youtube/disconnect', { method: 'POST' }),
  getPlaylists: () =>
    request<{ connected: boolean; playlists: YouTubePlaylist[]; error: string | null }>(
      '/api/youtube/playlists',
    ),
  createPlaylist: (title: string, privacy_status: 'private' | 'unlisted' | 'public' = 'public') =>
    request<YouTubePlaylist>('/api/youtube/playlists', {
      method: 'POST',
      body: JSON.stringify({ title, privacy_status }),
    }),

  getNucleusSelectors: () => request<Record<string, unknown>>('/api/settings/nucleus-selectors'),
  updateNucleusSelectors: (payload: Record<string, unknown>) =>
    request<Record<string, unknown>>('/api/settings/nucleus-selectors', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  testNucleusLogin: () =>
    request<{ ok: boolean; current_url: string; screenshot: string; message: string }>(
      '/api/settings/nucleus/test',
      { method: 'POST' },
    ),
  inspectNucleusForm: () =>
    request<{
      ok: boolean
      current_url: string
      screenshot: string
      elements: InspectedElement[]
      message: string
    }>('/api/settings/nucleus/inspect', { method: 'POST' }),
  testAiVision: (payload: {
    provider: AiVisionProvider
    base_url: string
    model: string
    api_key?: string
  }) =>
    request<{
      ok: boolean
      provider: AiVisionProvider
      model: string
      model_installed: boolean
      available_models: string[]
      message: string
    }>('/api/settings/ai-vision/test', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  createJob: (payload: {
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
    video_ref: string
    audio_source: 'incoming' | 'upload'
    audio_ref: string
    thumbnail_ref: string | null
  }) =>
    request<SermonJob>('/api/jobs', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getJobs: () => request<SermonJob[]>('/api/jobs'),
  getJob: (id: string) => request<SermonJob>(`/api/jobs/${id}`),
  retryJob: (id: string, start_stage?: 'youtube' | 'nucleus' | 'archive') =>
    request<SermonJob>(`/api/jobs/${id}/retry`, {
      method: 'POST',
      body: JSON.stringify(start_stage ? { start_stage } : {}),
    }),
}

export function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)))
  const value = bytes / Math.pow(1024, i)
  return `${value.toFixed(i >= 2 ? 1 : 0)} ${units[i]}`
}
