import { useEffect, useState } from 'react'
import { ExternalLink, RefreshCw, RotateCcw } from 'lucide-react'
import { api } from '../api'
import { JobProgressModal } from '../components/JobProgressModal'
import { formatSpeakerDisplay, formatSpeakersDisplay } from '../constants/bible'
import type { SermonJob } from '../types'

function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    completed: 'bg-emerald-100 text-emerald-800',
    running: 'bg-amber-100 text-amber-800',
    failed: 'bg-red-100 text-red-800',
    pending: 'bg-stone-100 text-stone-600',
  }
  return (
    <span
      className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold capitalize ${
        styles[status] ?? styles.pending
      }`}
    >
      {status}
    </span>
  )
}

export function HistoryPage() {
  const [jobs, setJobs] = useState<SermonJob[]>([])
  const [loading, setLoading] = useState(true)
  const [selectedJob, setSelectedJob] = useState<SermonJob | null>(null)

  async function loadJobs() {
    setLoading(true)
    try {
      setJobs(await api.getJobs())
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadJobs()
  }, [])

  async function handleQuickRetry(job: SermonJob) {
    const startStage =
      job.youtube_status !== 'completed'
        ? 'youtube'
        : job.nucleus_status !== 'completed'
          ? 'nucleus'
          : 'archive'
    const updated = await api.retryJob(job.id, startStage)
    setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)))
    setSelectedJob(updated)
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-bold text-stone-900">Sermon Upload History</h1>
          <p className="text-xs text-stone-500">
            Track YouTube, Nucleus, and TrueNAS archive status or retry interrupted stages.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadJobs()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      <div className="overflow-hidden rounded-xl border border-stone-200 bg-white shadow-xs">
        {jobs.length === 0 ? (
          <div className="p-10 text-center text-sm text-stone-500">
            {loading ? 'Loading history...' : 'No sermons uploaded yet.'}
          </div>
        ) : (
          <div className="divide-y divide-stone-200">
            {jobs.map((job) => (
              <div
                key={job.id}
                className="flex flex-col gap-3 p-4 hover:bg-stone-50/70 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setSelectedJob(job)}
                      className="text-left text-sm font-bold text-stone-900 hover:text-amber-700 hover:underline"
                    >
                      {job.title}
                    </button>
                    <StatusBadge status={job.status} />
                  </div>
                  <p className="text-xs text-stone-500">
                    {job.sermon_date}
                    {job.sermon_time ? ` ${job.sermon_time}` : ''} ·{' '}
                    {job.speakers && job.speakers.length > 0
                      ? formatSpeakersDisplay(job.speakers)
                      : formatSpeakerDisplay(job.speaker_name, job.speaker_title)}
                    {job.playlist_name ? ` · Series: ${job.playlist_name}` : ''}
                  </p>
                  <div className="flex flex-wrap items-center gap-3 text-[11px] text-stone-600">
                    <span>
                      YouTube: <StatusBadge status={job.youtube_status} />
                    </span>
                    <span>
                      Nucleus: <StatusBadge status={job.nucleus_status} />
                    </span>
                    <span>
                      Archive: <StatusBadge status={job.archive_status} />
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {job.youtube_url && (
                    <a
                      href={job.youtube_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-50"
                    >
                      YouTube <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  {job.youtube_video_id && job.visibility === 'private' && (
                    <a
                      href={`https://studio.youtube.com/video/${job.youtube_video_id}/edit`}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-50"
                    >
                      Studio <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  {job.status === 'failed' && (
                    <button
                      type="button"
                      onClick={() => void handleQuickRetry(job)}
                      className="inline-flex items-center gap-1 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      {job.youtube_status === 'completed' && job.nucleus_status !== 'completed'
                        ? 'Retry Nucleus Only'
                        : 'Retry'}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setSelectedJob(job)}
                    className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                  >
                    Logs &amp; Details
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {selectedJob && (
        <JobProgressModal
          initialJob={selectedJob}
          onClose={() => setSelectedJob(null)}
          onJobUpdated={(updated) =>
            setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)))
          }
        />
      )}
    </div>
  )
}
