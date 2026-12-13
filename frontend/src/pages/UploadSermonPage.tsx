import { useEffect, useState, type FormEvent } from 'react'
import { Plus, RefreshCw, Send } from 'lucide-react'
import { api } from '../api'
import { FilePickerField, type SelectedMedia } from '../components/FilePickerField'
import { JobProgressModal } from '../components/JobProgressModal'
import { ThumbnailUpload, type SelectedThumbnail } from '../components/ThumbnailUpload'
import { YouTubePreview } from '../components/YouTubePreview'
import type { IncomingFile, PublicSettings, SermonJob, Speaker, YouTubePlaylist } from '../types'

const GUEST_OPTION = '__GUEST__'

export function UploadSermonPage() {
  const [settings, setSettings] = useState<PublicSettings | null>(null)
  const [speakers, setSpeakers] = useState<Speaker[]>([])
  const [playlists, setPlaylists] = useState<YouTubePlaylist[]>([])
  const [playlistsError, setPlaylistsError] = useState<string | null>(null)
  const [incomingVideo, setIncomingVideo] = useState<IncomingFile[]>([])
  const [incomingAudio, setIncomingAudio] = useState<IncomingFile[]>([])
  const [incomingError, setIncomingError] = useState<string | null>(null)
  const [loadingIncoming, setLoadingIncoming] = useState(false)

  const [title, setTitle] = useState('')
  const [sermonDate, setSermonDate] = useState('')
  const [speakerChoice, setSpeakerChoice] = useState('')
  const [guestSpeakerTitle, setGuestSpeakerTitle] = useState('')
  const [guestSpeakerName, setGuestSpeakerName] = useState('')
  const [scripture, setScripture] = useState('')
  const [description, setDescription] = useState('')
  const [selectedPlaylistId, setSelectedPlaylistId] = useState('')
  const [visibility, setVisibility] = useState<'private' | 'unlisted' | 'public'>('private')

  const [showNewPlaylist, setShowNewPlaylist] = useState(false)
  const [newPlaylistTitle, setNewPlaylistTitle] = useState('')
  const [creatingPlaylist, setCreatingPlaylist] = useState(false)

  const [videoFile, setVideoFile] = useState<SelectedMedia | null>(null)
  const [audioFile, setAudioFile] = useState<SelectedMedia | null>(null)
  const [thumbnailFile, setThumbnailFile] = useState<SelectedThumbnail | null>(null)

  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [activeJob, setActiveJob] = useState<SermonJob | null>(null)

  async function refreshIncoming() {
    setLoadingIncoming(true)
    setIncomingError(null)
    try {
      const [vids, auds] = await Promise.all([
        api.getIncomingFiles('video'),
        api.getIncomingFiles('audio'),
      ])
      setIncomingVideo(vids)
      setIncomingAudio(auds)
    } catch (err) {
      setIncomingError(err instanceof Error ? err.message : 'Failed to load incoming files')
    } finally {
      setLoadingIncoming(false)
    }
  }

  async function refreshPlaylists() {
    const res = await api.getPlaylists()
    setPlaylists(res.playlists)
    setPlaylistsError(res.connected ? null : (res.error ?? 'YouTube not connected yet'))
  }

  useEffect(() => {
    void (async () => {
      const [pub, spk] = await Promise.all([api.getPublicSettings(), api.getSpeakers(false)])
      setSettings(pub)
      setSermonDate(pub.default_sermon_date)
      setVisibility(pub.youtube_default_visibility)
      setSpeakers(spk)
      if (spk.length > 0) {
        setSpeakerChoice(String(spk[0].id))
      } else {
        setSpeakerChoice(GUEST_OPTION)
      }
      await Promise.all([refreshIncoming(), refreshPlaylists()])
    })()
  }, [])

  const isGuest = speakerChoice === GUEST_OPTION
  const selectedSpeakerObj = isGuest
    ? null
    : (speakers.find((s) => String(s.id) === speakerChoice) ?? null)
  const effectiveSpeakerName = isGuest ? guestSpeakerName.trim() : (selectedSpeakerObj?.name ?? '')
  const effectiveSpeakerTitle = isGuest
    ? guestSpeakerTitle.trim()
    : (selectedSpeakerObj?.title ?? '')
  const effectiveSpeakerDisplay =
    effectiveSpeakerTitle && effectiveSpeakerName
      ? effectiveSpeakerName.toLowerCase().startsWith(`${effectiveSpeakerTitle.toLowerCase()} `)
        ? effectiveSpeakerName
        : `${effectiveSpeakerTitle} ${effectiveSpeakerName}`
      : effectiveSpeakerName
  const selectedPlaylist = playlists.find((p) => p.id === selectedPlaylistId)
  const seriesName = selectedPlaylist?.title ?? ''

  async function handleCreatePlaylist() {
    const clean = newPlaylistTitle.trim()
    if (!clean) return
    setCreatingPlaylist(true)
    setSubmitError(null)
    try {
      const created = await api.createPlaylist(clean, 'public')
      setPlaylists((prev) => [created, ...prev])
      setSelectedPlaylistId(created.id)
      setNewPlaylistTitle('')
      setShowNewPlaylist(false)
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Failed to create playlist')
    } finally {
      setCreatingPlaylist(false)
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSubmitError(null)
    if (!videoFile) {
      setSubmitError('Please select or upload a Video file.')
      return
    }
    if (!audioFile) {
      setSubmitError('Please select or upload an Audio file.')
      return
    }
    if (!effectiveSpeakerName) {
      setSubmitError('Please select or enter a Speaker name.')
      return
    }

    setSubmitting(true)
    try {
      const created = await api.createJob({
        title: title.trim(),
        sermon_date: sermonDate,
        speaker_name: effectiveSpeakerName,
        speaker_title: effectiveSpeakerTitle,
        is_guest_speaker: isGuest,
        scripture: scripture.trim(),
        description: description.trim(),
        playlist_id: selectedPlaylist?.id ?? '',
        playlist_name: seriesName,
        create_new_playlist: false,
        visibility,
        video_source: videoFile.source,
        video_ref: videoFile.ref,
        audio_source: audioFile.source,
        audio_ref: audioFile.ref,
        thumbnail_ref: thumbnailFile ? thumbnailFile.stagingPath : null,
      })
      setActiveJob(created)
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Could not start sermon upload')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <form onSubmit={handleSubmit} className="space-y-5 lg:col-span-7">
        {incomingError && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
            <strong>Incoming folder error:</strong> {incomingError}
          </div>
        )}
        <FilePickerField
          label="Sermon Video"
          kind="video"
          accept=".mp4,.mov,.mkv,.m4v,.webm,.avi,video/*"
          incomingFiles={incomingVideo}
          loadingIncoming={loadingIncoming}
          onRefreshIncoming={() => void refreshIncoming()}
          value={videoFile}
          onChange={setVideoFile}
        />

        <FilePickerField
          label="Sermon Audio"
          kind="audio"
          accept=".mp3,.m4a,.wav,.aac,.ogg,.flac,audio/*"
          incomingFiles={incomingAudio}
          loadingIncoming={loadingIncoming}
          onRefreshIncoming={() => void refreshIncoming()}
          value={audioFile}
          onChange={setAudioFile}
        />

        <ThumbnailUpload value={thumbnailFile} onChange={setThumbnailFile} />

        <div className="space-y-4 rounded-xl border border-stone-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-bold text-stone-900">Sermon Metadata</h2>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Sermon Title <span className="text-amber-700">*</span>
              </label>
              <input
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. A Fruitful Life"
                className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Sermon Date <span className="text-amber-700">*</span>
              </label>
              <input
                type="date"
                required
                value={sermonDate}
                onChange={(e) => setSermonDate(e.target.value)}
                className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                YouTube Visibility
              </label>
              <select
                value={visibility}
                onChange={(e) =>
                  setVisibility(e.target.value as 'private' | 'unlisted' | 'public')
                }
                className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
              >
                <option value="private">Private (Publish in Studio)</option>
                <option value="unlisted">Unlisted</option>
                <option value="public">Public (Requires Verified Audit)</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Speaker <span className="text-amber-700">*</span>
              </label>
              <select
                value={speakerChoice}
                onChange={(e) => setSpeakerChoice(e.target.value)}
                className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
              >
                {speakers.map((s) => (
                  <option key={s.id} value={String(s.id)}>
                    {s.display_name || s.name}
                  </option>
                ))}
                <option value={GUEST_OPTION}>Guest Speaker (Enter Name)...</option>
              </select>
              {effectiveSpeakerTitle && effectiveSpeakerName && (
                <p className="mt-1 text-[11px] text-stone-500">
                  YouTube: &ldquo;{effectiveSpeakerDisplay}&rdquo; · Nucleus: &ldquo;
                  {effectiveSpeakerName}&rdquo;
                </p>
              )}
            </div>

            {isGuest && (
              <>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-stone-700">
                    Guest Title (Optional)
                  </label>
                  <input
                    type="text"
                    value={guestSpeakerTitle}
                    onChange={(e) => setGuestSpeakerTitle(e.target.value)}
                    placeholder="e.g. Pastor, Dr., Rev."
                    className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-stone-700">
                    Guest Speaker Name <span className="text-amber-700">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={guestSpeakerName}
                    onChange={(e) => setGuestSpeakerName(e.target.value)}
                    placeholder="Enter full name (for Nucleus)"
                    className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
                  />
                </div>
              </>
            )}

            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Key Scripture
              </label>
              <input
                type="text"
                value={scripture}
                onChange={(e) => setScripture(e.target.value)}
                placeholder="e.g. Galatians 6:7-10"
                className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
              />
            </div>

            <div className="sm:col-span-2">
              <div className="mb-1 flex items-center justify-between">
                <label className="text-xs font-semibold text-stone-700">
                  YouTube Playlist / Nucleus Series
                </label>
                <div className="flex items-center gap-3 text-xs">
                  <button
                    type="button"
                    onClick={() => void refreshPlaylists()}
                    className="inline-flex items-center gap-1 text-stone-600 hover:text-stone-900"
                  >
                    <RefreshCw className="h-3 w-3" /> Sync
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowNewPlaylist((v) => !v)}
                    className="inline-flex items-center gap-1 font-medium text-amber-700 hover:text-amber-900"
                  >
                    <Plus className="h-3.5 w-3.5" /> New Playlist
                  </button>
                </div>
              </div>
              <select
                value={selectedPlaylistId}
                onChange={(e) => setSelectedPlaylistId(e.target.value)}
                className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
              >
                <option value="">Standalone Sermon (No Playlist / Series)</option>
                {playlists.map((pl) => (
                  <option key={pl.id} value={pl.id}>
                    {pl.title} ({pl.item_count})
                  </option>
                ))}
              </select>
              {playlistsError && (
                <p className="mt-1 text-[11px] text-amber-700">{playlistsError}</p>
              )}

              {showNewPlaylist && (
                <div className="mt-2 flex gap-2">
                  <input
                    type="text"
                    value={newPlaylistTitle}
                    onChange={(e) => setNewPlaylistTitle(e.target.value)}
                    placeholder="New series / playlist title"
                    className="flex-1 rounded-lg border border-stone-300 px-3 py-1.5 text-sm focus:border-amber-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    disabled={creatingPlaylist || !newPlaylistTitle.trim()}
                    onClick={() => void handleCreatePlaylist()}
                    className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700 disabled:opacity-50"
                  >
                    {creatingPlaylist ? 'Creating...' : 'Create'}
                  </button>
                </div>
              )}
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Sermon Description
              </label>
              <textarea
                rows={4}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Living by the Spirit is always worth it!"
                className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
              />
            </div>
          </div>

          {submitError && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-800">
              {submitError}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-amber-600 px-5 py-3 text-sm font-bold text-white shadow-xs transition hover:bg-amber-700 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            {submitting ? 'Starting Pipeline...' : 'Upload to YouTube, Publish to Nucleus & Archive'}
          </button>
        </div>
      </form>

      <div className="lg:col-span-5">
        <YouTubePreview
          title={title}
          seriesName={seriesName}
          churchName={settings?.church_name ?? 'Grace Christian Fellowship Cortland'}
          speaker={effectiveSpeakerDisplay}
          sermonDate={sermonDate}
          description={description}
          scripture={scripture}
          footerTemplate={settings?.footer_template ?? ''}
          visibility={visibility}
        />
      </div>

      {activeJob && (
        <JobProgressModal
          initialJob={activeJob}
          onClose={() => setActiveJob(null)}
        />
      )}
    </div>
  )
}
