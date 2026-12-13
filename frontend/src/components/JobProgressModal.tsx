import { useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  Loader2,
  RotateCcw,
  X,
} from 'lucide-react'
import { api } from '../api'
import type { SermonJob } from '../types'

interface JobProgressModalProps {
  initialJob: SermonJob
  onClose: () => void
  onJobUpdated?: (job: SermonJob) => void
}

function StagePill({ label, status }: { label: string; status: string }) {
  const styles: Record<string, string> = {
    completed: 'border-emerald-200 bg-emerald-50 text-emerald-800',
    running: 'border-amber-200 bg-amber-50 text-amber-800',
    failed: 'border-red-200 bg-red-50 text-red-800',
    pending: 'border-stone-200 bg-stone-50 text-stone-500',
  }
  return (
    <div
      className={`flex items-center justify-between rounded-lg border px-3 py-2 text-xs font-medium ${
        styles[status] ?? styles.pending
      }`}
    >
      <span>{label}</span>
      <span className="capitalize">{status}</span>
    </div>
  )
}

export function JobProgressModal({ initialJob, onClose, onJobUpdated }: JobProgressModalProps) {
  const [job, setJob] = useState<SermonJob>(initialJob)
  const [retrying, setRetrying] = useState(false)
  const [retryError, setRetryError] = useState<string | null>(null)

  useEffect(() => {
    setJob(initialJob)
  }, [initialJob])

  useEffect(() => {
    const es = new EventSource(`/api/jobs/${job.id}/events`, { withCredentials: true })
    es.onmessage = (ev) => {
      try {
        const updated = JSON.parse(ev.data) as SermonJob
        setJob(updated)
        onJobUpdated?.(updated)
        if (updated.status === 'completed' || updated.status === 'failed') {
          es.close()
        }
      } catch {
        // ignore malformed SSE chunk
      }
    }
    es.onerror = () => {
      es.close()
    }
    return () => es.close()
  }, [job.id, job.updated_at])

  async function handleRetry(stage?: 'youtube' | 'nucleus' | 'archive') {
    setRetrying(true)
    setRetryError(null)
    try {
      const updated = await api.retryJob(job.id, stage)
      setJob(updated)
      onJobUpdated?.(updated)
    } catch (err) {
      setRetryError(err instanceof Error ? err.message : 'Retry failed')
    } finally {
      setRetrying(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-stone-200 px-5 py-4">
          <div className="flex items-center gap-2.5">
            {job.status === 'completed' ? (
              <CheckCircle2 className="h-5 w-5 text-emerald-600" />
            ) : job.status === 'failed' ? (
              <AlertCircle className="h-5 w-5 text-red-600" />
            ) : (
              <Loader2 className="h-5 w-5 animate-spin text-amber-600" />
            )}
            <div>
              <h3 className="text-sm font-bold text-stone-900">{job.title}</h3>
              <p className="text-xs text-stone-500">
                Job #{job.id} · Stage: {job.current_stage}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-stone-500 hover:bg-stone-100 hover:text-stone-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-4 overflow-y-auto p-5">
          <div>
            <div className="mb-1 flex justify-between text-xs font-medium text-stone-600">
              <span>Overall Progress</span>
              <span>{job.progress_percent}%</span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-stone-200">
              <div
                className={`h-full transition-all ${
                  job.status === 'failed'
                    ? 'bg-red-500'
                    : job.status === 'completed'
                      ? 'bg-emerald-600'
                      : 'bg-amber-600'
                }`}
                style={{ width: `${job.progress_percent}%` }}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <StagePill label="1. YouTube" status={job.youtube_status} />
            <StagePill label="2. Nucleus" status={job.nucleus_status} />
            <StagePill label="3. Archive" status={job.archive_status} />
          </div>

          {job.youtube_url && (
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-stone-200 bg-stone-50 px-3 py-2 text-xs">
              <a
                href={job.youtube_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-semibold text-red-700 hover:underline"
              >
                Watch on YouTube <ExternalLink className="h-3.5 w-3.5" />
              </a>
              {job.youtube_video_id && (
                <a
                  href={`https://studio.youtube.com/video/${job.youtube_video_id}/edit`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 font-medium text-stone-700 hover:underline"
                >
                  Open in YouTube Studio <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
            </div>
          )}

          {(job.archive_video_path || job.archive_audio_path || job.archive_thumbnail_path) && (
            <div className="space-y-1 rounded-lg border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-[11px] text-emerald-950">
              <p className="font-semibold text-emerald-900">Archived Files</p>
              {job.archive_video_path && (
                <p className="break-all">
                  <span className="font-medium">Video:</span> {job.archive_video_path}
                </p>
              )}
              {job.archive_audio_path && (
                <p className="break-all">
                  <span className="font-medium">Audio:</span> {job.archive_audio_path}
                </p>
              )}
              {job.archive_thumbnail_path && (
                <p className="break-all">
                  <span className="font-medium">Thumbnail:</span> {job.archive_thumbnail_path}
                </p>
              )}
            </div>
          )}

          {(job.youtube_error || job.nucleus_error || job.archive_error) && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-900">
              <p className="font-semibold">Error Details:</p>
              <p className="mt-1 break-words">
                {job.youtube_error || job.nucleus_error || job.archive_error}
              </p>
            </div>
          )}

          {job.screenshots.length > 0 && (
            <div>
              <p className="mb-2 text-xs font-semibold text-stone-700">Nucleus Debug Screenshots</p>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {job.screenshots.map((shot) => (
                  <a
                    key={shot}
                    href={`/api/jobs/${job.id}/screenshots/${encodeURIComponent(shot)}`}
                    target="_blank"
                    rel="noreferrer"
                    className="block overflow-hidden rounded-lg border border-stone-200"
                  >
                    <img
                      src={`/api/jobs/${job.id}/screenshots/${encodeURIComponent(shot)}`}
                      alt={shot}
                      className="h-36 w-full object-cover object-top"
                    />
                    <p className="bg-stone-50 px-2 py-1 text-[11px] text-stone-600">{shot}</p>
                  </a>
                ))}
              </div>
            </div>
          )}

          <div>
            <p className="mb-1.5 text-xs font-semibold text-stone-700">Activity Log</p>
            <div className="max-h-48 overflow-y-auto rounded-lg border border-stone-200 bg-stone-950 p-3 font-mono text-[11px] text-stone-200 space-y-1">
              {job.logs.map((entry, idx) => (
                <div
                  key={`${entry.timestamp}-${idx}`}
                  className={
                    entry.level === 'error'
                      ? 'text-red-400'
                      : entry.level === 'warning'
                        ? 'text-amber-300'
                        : 'text-stone-200'
                  }
                >
                  <span className="text-stone-500">[{entry.stage}]</span> {entry.message}
                </div>
              ))}
            </div>
          </div>

          {retryError && <p className="text-xs font-medium text-red-600">{retryError}</p>}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-stone-200 bg-stone-50 px-5 py-3">
          <div className="flex flex-wrap gap-2">
            {job.status === 'failed' && job.youtube_status === 'completed' && (
              <button
                type="button"
                disabled={retrying}
                onClick={() =>
                  void handleRetry(
                    job.nucleus_status !== 'completed' ? 'nucleus' : 'archive',
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700 disabled:opacity-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                {job.nucleus_status !== 'completed'
                  ? 'Retry Nucleus Only'
                  : 'Retry Archive Only'}
              </button>
            )}
            {job.status === 'failed' && job.youtube_status !== 'completed' && (
              <button
                type="button"
                disabled={retrying}
                onClick={() => void handleRetry('youtube')}
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700 disabled:opacity-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Retry From YouTube
              </button>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-stone-300 bg-white px-4 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  )
}
