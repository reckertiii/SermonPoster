import { AlertTriangle, Youtube } from 'lucide-react'

interface YouTubePreviewProps {
  title: string
  seriesName: string
  churchName: string
  speaker: string
  sermonDate: string
  description: string
  scripture: string
  footerTemplate: string
  visibility: 'private' | 'unlisted' | 'public'
}

export function formatYoutubeDate(isoDate: string): string {
  const parts = isoDate.split('-')
  if (parts.length !== 3) return isoDate
  const year = Number(parts[0])
  const month = Number(parts[1])
  const day = Number(parts[2])
  if (!year || !month || !day) return isoDate
  return `${month}/${day}/${year}`
}

export function YouTubePreview({
  title,
  seriesName,
  churchName,
  speaker,
  sermonDate,
  description,
  scripture,
  footerTemplate,
  visibility,
}: YouTubePreviewProps) {
  const titleParts = [title.trim() || 'Sermon Title', seriesName.trim(), churchName.trim()].filter(
    Boolean,
  )
  const renderedTitle = titleParts.join(' | ')
  const exceedsLimit = renderedTitle.length > 100

  const descBlocks: string[] = [
    `Speaker: ${speaker.trim() || 'Speaker Name'}\nDate: ${formatYoutubeDate(sermonDate)}`,
  ]
  if (description.trim()) descBlocks.push(description.trim())
  if (scripture.trim()) descBlocks.push(`Key Scripture: ${scripture.trim()}`)
  if (footerTemplate.trim()) descBlocks.push(footerTemplate.trim())
  const renderedDescription = descBlocks.join('\n\n')

  return (
    <div className="sticky top-6 space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-xs">
      <div className="flex items-center justify-between border-b border-stone-100 pb-3">
        <div className="flex items-center gap-2">
          <Youtube className="h-5 w-5 text-red-600" />
          <h2 className="text-sm font-semibold text-stone-900">Live YouTube Preview</h2>
        </div>
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            exceedsLimit
              ? 'bg-red-100 text-red-800'
              : renderedTitle.length > 85
                ? 'bg-amber-100 text-amber-800'
                : 'bg-stone-100 text-stone-700'
          }`}
        >
          {renderedTitle.length} / 100 chars
        </span>
      </div>

      <div>
        <p className="mb-1 text-xs font-medium uppercase tracking-wide text-stone-400">Title</p>
        <p className="rounded-lg bg-stone-50 p-3 text-sm font-semibold text-stone-900 break-words">
          {renderedTitle}
        </p>
        {exceedsLimit && (
          <div className="mt-2 flex items-start gap-1.5 rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-800">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              YouTube titles cannot exceed 100 characters. Shorten the sermon title or series name
              before uploading.
            </span>
          </div>
        )}
      </div>

      <div>
        <p className="mb-1 text-xs font-medium uppercase tracking-wide text-stone-400">
          Description
        </p>
        <pre className="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-lg border border-stone-200 bg-stone-50 p-3 font-sans text-xs leading-relaxed text-stone-700">
          {renderedDescription}
        </pre>
      </div>

      {visibility === 'public' && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
          <strong>Note:</strong> Unverified Google Cloud OAuth apps have API uploads forced to{' '}
          <em>Private</em> until Google approves the YouTube API Compliance Audit. If it lands as
          Private, use the 1-click <strong>YouTube Studio</strong> link after upload.
        </div>
      )}
    </div>
  )
}
