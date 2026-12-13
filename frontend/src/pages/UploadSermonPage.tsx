import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Plus, RefreshCw, Send, Trash2 } from 'lucide-react'
import { api } from '../api'
import { FilePickerField, type SelectedMedia } from '../components/FilePickerField'
import { JobProgressModal } from '../components/JobProgressModal'
import { ThumbnailUpload, type SelectedThumbnail } from '../components/ThumbnailUpload'
import { YouTubePreview } from '../components/YouTubePreview'
import {
  BIBLE_BOOKS,
  BIBLE_VERSIONS,
  formatScripturesYouTube,
  formatSpeakersDisplay,
} from '../constants/bible'
import type {
  IncomingFile,
  NucleusPrivacy,
  PlaylistPosition,
  PublicSettings,
  ScriptureRef,
  SermonJob,
  Speaker,
  SpeakerInput,
  YouTubePlaylist,
} from '../types'

const GUEST_OPTION = '__GUEST__'

interface SpeakerRow {
  id: string
  choice: string
  guestTitle: string
  guestName: string
}

interface ScriptureRow extends ScriptureRef {
  id: string
}

export function UploadSermonPage() {
  const nextRowIdRef = useRef(1)
  const makeRowId = (prefix: string) => `${prefix}-${nextRowIdRef.current++}`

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
  const [sermonTime, setSermonTime] = useState('09:00')
  const [speakerRows, setSpeakerRows] = useState<SpeakerRow[]>([
    { id: 'spk-0', choice: GUEST_OPTION, guestTitle: '', guestName: '' },
  ])
  const [defaultBibleVersion, setDefaultBibleVersion] = useState('NIV')
  const [scriptureRows, setScriptureRows] = useState<ScriptureRow[]>([
    { id: 'scr-0', version: 'NIV', book: '', chapter: '', verse: '' },
  ])
  const [topicsInput, setTopicsInput] = useState('')
  const [description, setDescription] = useState('')
  const [selectedPlaylistId, setSelectedPlaylistId] = useState('')
  const [visibility, setVisibility] = useState<'private' | 'unlisted' | 'public'>('private')
  const [nucleusPrivacy, setNucleusPrivacy] = useState<NucleusPrivacy>('public')
  const [nucleusPlaylistPosition, setNucleusPlaylistPosition] =
    useState<PlaylistPosition>('Add to Bottom')
  const [nucleusIncludeInPodcast, setNucleusIncludeInPodcast] = useState(true)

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
      setSermonTime(pub.nucleus_default_service_time || '09:00')
      setVisibility(pub.youtube_default_visibility)
      setNucleusPrivacy(pub.nucleus_default_privacy || 'public')
      setNucleusPlaylistPosition(pub.nucleus_default_playlist_position || 'Add to Bottom')
      setNucleusIncludeInPodcast(pub.nucleus_include_in_podcast_default)
      const defVer = pub.nucleus_default_bible_version || 'NIV'
      setDefaultBibleVersion(defVer)
      setScriptureRows((prev) => prev.map((row) => ({ ...row, version: defVer })))
      setSpeakers(spk)
      setSpeakerRows([
        {
          id: 'spk-0',
          choice: spk.length > 0 ? String(spk[0].id) : GUEST_OPTION,
          guestTitle: '',
          guestName: '',
        },
      ])
      await refreshPlaylists()
    })()
  }, [])

  function resolveSpeakerRow(row: SpeakerRow): SpeakerInput | null {
    if (row.choice === GUEST_OPTION) {
      const name = row.guestName.trim()
      if (!name) return null
      return { name, title: row.guestTitle.trim(), is_guest: true }
    }
    const found = speakers.find((s) => String(s.id) === row.choice)
    if (!found) return null
    return { name: found.name, title: found.title ?? '', is_guest: false }
  }

  const resolvedSpeakers = speakerRows
    .map(resolveSpeakerRow)
    .filter((entry): entry is SpeakerInput => entry !== null)
  const effectiveSpeakerDisplay = formatSpeakersDisplay(resolvedSpeakers)
  const nucleusSpeakerNames = resolvedSpeakers.map((s) => s.name)
  const hasAnySpeakerTitle = resolvedSpeakers.some((s) => Boolean(s.title))
  const validScriptures: ScriptureRef[] = scriptureRows
    .filter((r) => r.book.trim() && r.chapter.trim())
    .map((r) => ({
      version: r.version.trim() || defaultBibleVersion,
      book: r.book.trim(),
      chapter: r.chapter.trim(),
      verse: r.verse.trim(),
    }))
  const formattedScripture = formatScripturesYouTube(validScriptures)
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
    if (resolvedSpeakers.length === 0) {
      setSubmitError('Please select or enter at least one Speaker name.')
      return
    }
    const incompleteScripture = scriptureRows.some(
      (r) =>
        (r.book.trim() && !r.chapter.trim()) ||
        (!r.book.trim() && (r.chapter.trim() || r.verse.trim())),
    )
    if (incompleteScripture) {
      setSubmitError(
        'Please select both a Book and Chapter for each Scripture row, or remove unused rows.',
      )
      return
    }

    const primarySpeaker = resolvedSpeakers[0]
    const topics = topicsInput
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean)

    setSubmitting(true)
    try {
      const created = await api.createJob({
        title: title.trim(),
        sermon_date: sermonDate,
        sermon_time: sermonTime || '09:00',
        speaker_name: primarySpeaker.name,
        speaker_title: primarySpeaker.title,
        speakers: resolvedSpeakers,
        is_guest_speaker: resolvedSpeakers.some((s) => s.is_guest),
        scripture: formattedScripture,
        scriptures: validScriptures,
        topics,
        description: description.trim(),
        playlist_id: selectedPlaylist?.id ?? '',
        playlist_name: seriesName,
        create_new_playlist: false,
        visibility,
        nucleus_privacy: nucleusPrivacy,
        nucleus_playlist_position: nucleusPlaylistPosition,
        nucleus_include_in_podcast: nucleusIncludeInPodcast,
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
          label="Sermon Audio (M4A / MP3)"
          kind="audio"
          accept=".m4a,.mp3,.wav,.aac,.ogg,.flac,audio/*"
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
                Service Time (Nucleus)
              </label>
              <input
                type="time"
                value={sermonTime}
                onChange={(e) => setSermonTime(e.target.value)}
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
                Nucleus Privacy
              </label>
              <select
                value={nucleusPrivacy}
                onChange={(e) => setNucleusPrivacy(e.target.value as NucleusPrivacy)}
                className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
              >
                <option value="public">Public</option>
                <option value="hidden">Hidden</option>
                <option value="private">Private</option>
              </select>
            </div>

            <div className="sm:col-span-2">
              <div className="mb-1.5 flex items-center justify-between">
                <label className="text-xs font-semibold text-stone-700">
                  Speakers <span className="text-amber-700">*</span>
                </label>
                <button
                  type="button"
                  onClick={() =>
                    setSpeakerRows((prev) => [
                      ...prev,
                      {
                        id: makeRowId('spk'),
                        choice: speakers.length > 0 ? String(speakers[0].id) : GUEST_OPTION,
                        guestTitle: '',
                        guestName: '',
                      },
                    ])
                  }
                  className="inline-flex items-center gap-1 text-xs font-medium text-amber-700 hover:text-amber-900"
                >
                  <Plus className="h-3.5 w-3.5" /> Add Speaker
                </button>
              </div>
              <div className="space-y-2">
                {speakerRows.map((row) => (
                  <div
                    key={row.id}
                    className="space-y-2 rounded-lg border border-stone-200 bg-stone-50 p-2.5"
                  >
                    <div className="flex items-center gap-2">
                      <select
                        value={row.choice}
                        onChange={(e) =>
                          setSpeakerRows((prev) =>
                            prev.map((r) =>
                              r.id === row.id ? { ...r, choice: e.target.value } : r,
                            ),
                          )
                        }
                        className="flex-1 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-sm focus:border-amber-500 focus:outline-none"
                      >
                        {speakers.map((s) => (
                          <option key={s.id} value={String(s.id)}>
                            {s.display_name || s.name}
                          </option>
                        ))}
                        <option value={GUEST_OPTION}>Guest Speaker (Enter Name)...</option>
                      </select>
                      {speakerRows.length > 1 && (
                        <button
                          type="button"
                          onClick={() =>
                            setSpeakerRows((prev) => prev.filter((r) => r.id !== row.id))
                          }
                          title="Remove speaker"
                          className="rounded-lg border border-stone-300 bg-white p-1.5 text-stone-500 hover:bg-red-50 hover:text-red-700"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                    {row.choice === GUEST_OPTION && (
                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                        <input
                          type="text"
                          value={row.guestTitle}
                          onChange={(e) =>
                            setSpeakerRows((prev) =>
                              prev.map((r) =>
                                r.id === row.id ? { ...r, guestTitle: e.target.value } : r,
                              ),
                            )
                          }
                          placeholder="Guest Title (e.g. Pastor)"
                          className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-sm focus:border-amber-500 focus:outline-none"
                        />
                        <input
                          type="text"
                          required
                          value={row.guestName}
                          onChange={(e) =>
                            setSpeakerRows((prev) =>
                              prev.map((r) =>
                                r.id === row.id ? { ...r, guestName: e.target.value } : r,
                              ),
                            )
                          }
                          placeholder="Guest Full Name (plain, for Nucleus) *"
                          className="sm:col-span-2 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-sm focus:border-amber-500 focus:outline-none"
                        />
                      </div>
                    )}
                  </div>
                ))}
              </div>
              {resolvedSpeakers.length > 0 && (hasAnySpeakerTitle || resolvedSpeakers.length > 1) && (
                <p className="mt-1 text-[11px] text-stone-500">
                  YouTube: &ldquo;{effectiveSpeakerDisplay}&rdquo; · Nucleus chips:{' '}
                  {nucleusSpeakerNames.map((n) => `"${n}"`).join(', ')}
                </p>
              )}
            </div>

            <div className="sm:col-span-2">
              <div className="mb-1.5 flex items-center justify-between">
                <label className="text-xs font-semibold text-stone-700">
                  Scripture References (YouTube &amp; Nucleus)
                </label>
                <button
                  type="button"
                  onClick={() =>
                    setScriptureRows((prev) => [
                      ...prev,
                      {
                        id: makeRowId('scr'),
                        version: defaultBibleVersion,
                        book: '',
                        chapter: '',
                        verse: '',
                      },
                    ])
                  }
                  className="inline-flex items-center gap-1 text-xs font-medium text-amber-700 hover:text-amber-900"
                >
                  <Plus className="h-3.5 w-3.5" /> Add Another
                </button>
              </div>
              {scriptureRows.length === 0 ? (
                <p className="rounded-lg border border-dashed border-stone-300 px-3 py-2 text-xs text-stone-500">
                  No scripture references added. Click &ldquo;Add Another&rdquo; to attach one.
                </p>
              ) : (
                <div className="space-y-2">
                  {scriptureRows.map((row) => (
                    <div
                      key={row.id}
                      className="grid grid-cols-1 gap-2 rounded-lg border border-stone-200 bg-stone-50 p-2.5 sm:grid-cols-[1.35fr_1.25fr_0.65fr_0.85fr_auto]"
                    >
                      <div>
                        <span className="mb-0.5 block text-[10px] font-semibold uppercase tracking-wide text-stone-500">
                          Version
                        </span>
                        <select
                          value={row.version}
                          onChange={(e) =>
                            setScriptureRows((prev) =>
                              prev.map((r) =>
                                r.id === row.id ? { ...r, version: e.target.value } : r,
                              ),
                            )
                          }
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        >
                          {BIBLE_VERSIONS.map((v) => (
                            <option key={v.code} value={v.code}>
                              {v.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <span className="mb-0.5 block text-[10px] font-semibold uppercase tracking-wide text-stone-500">
                          Book
                        </span>
                        <select
                          value={row.book}
                          onChange={(e) =>
                            setScriptureRows((prev) =>
                              prev.map((r) =>
                                r.id === row.id ? { ...r, book: e.target.value } : r,
                              ),
                            )
                          }
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        >
                          <option value="">Choose book...</option>
                          {BIBLE_BOOKS.map((book) => (
                            <option key={book} value={book}>
                              {book}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <span className="mb-0.5 block text-[10px] font-semibold uppercase tracking-wide text-stone-500">
                          Chapter
                        </span>
                        <input
                          type="text"
                          value={row.chapter}
                          onChange={(e) =>
                            setScriptureRows((prev) =>
                              prev.map((r) =>
                                r.id === row.id ? { ...r, chapter: e.target.value } : r,
                              ),
                            )
                          }
                          placeholder="6"
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        />
                      </div>
                      <div>
                        <span className="mb-0.5 block text-[10px] font-semibold uppercase tracking-wide text-stone-500">
                          Verse
                        </span>
                        <input
                          type="text"
                          value={row.verse}
                          onChange={(e) =>
                            setScriptureRows((prev) =>
                              prev.map((r) =>
                                r.id === row.id ? { ...r, verse: e.target.value } : r,
                              ),
                            )
                          }
                          placeholder="7-10"
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        />
                      </div>
                      <div className="flex items-end">
                        <button
                          type="button"
                          onClick={() =>
                            setScriptureRows((prev) => prev.filter((r) => r.id !== row.id))
                          }
                          title="Remove scripture"
                          className="rounded-lg border border-stone-300 bg-white p-1.5 text-stone-500 hover:bg-red-50 hover:text-red-700"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {formattedScripture && (
                <p className="mt-1 text-[11px] text-stone-500">
                  YouTube Key Scripture: &ldquo;{formattedScripture}&rdquo;
                </p>
              )}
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

              {selectedPlaylistId && (
                <div className="mt-2 flex items-center gap-3">
                  <label className="text-xs font-semibold text-stone-700">
                    Nucleus Playlist Position:
                  </label>
                  <select
                    value={nucleusPlaylistPosition}
                    onChange={(e) =>
                      setNucleusPlaylistPosition(e.target.value as PlaylistPosition)
                    }
                    className="rounded-lg border border-stone-300 bg-white px-2.5 py-1 text-xs focus:border-amber-500 focus:outline-none"
                  >
                    <option value="Add to Bottom">Add to Bottom</option>
                    <option value="Add to Top">Add to Top</option>
                  </select>
                </div>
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

            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Nucleus Topics (Optional)
              </label>
              <input
                type="text"
                value={topicsInput}
                onChange={(e) => setTopicsInput(e.target.value)}
                placeholder="Comma-separated, e.g. Patience, Holy Spirit"
                className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
              />
            </div>

            <div className="flex items-end pb-1.5">
              <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-semibold text-stone-800">
                <input
                  type="checkbox"
                  checked={nucleusIncludeInPodcast}
                  onChange={(e) => setNucleusIncludeInPodcast(e.target.checked)}
                  className="h-4 w-4 rounded border-stone-300 text-amber-600 focus:ring-amber-500"
                />
                Include in Podcast on Nucleus
              </label>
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
          scripture={formattedScripture}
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
