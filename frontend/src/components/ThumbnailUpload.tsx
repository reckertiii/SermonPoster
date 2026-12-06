import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Image as ImageIcon, Trash2, UploadCloud } from 'lucide-react'
import { formatBytes, uploadFileWithProgress } from '../api'

export interface SelectedThumbnail {
  stagingPath: string
  originalName: string
  sizeBytes: number
  previewUrl: string
  warning?: string | null
}

interface ThumbnailUploadProps {
  value: SelectedThumbnail | null
  onChange: (next: SelectedThumbnail | null) => void
}

export function ThumbnailUpload({ value, onChange }: ThumbnailUploadProps) {
  const [uploading, setUploading] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement | null>(null)

  useEffect(() => {
    return () => {
      if (value?.previewUrl) {
        URL.revokeObjectURL(value.previewUrl)
      }
    }
  }, [value?.previewUrl])

  async function handleFile(file: File) {
    setError(null)
    setUploading(true)
    setProgress(0)
    const previewUrl = URL.createObjectURL(file)
    try {
      const uploaded = await uploadFileWithProgress('thumbnail', file, setProgress)
      if (value?.previewUrl) URL.revokeObjectURL(value.previewUrl)
      onChange({
        stagingPath: uploaded.staging_path,
        originalName: uploaded.original_name,
        sizeBytes: uploaded.size_bytes,
        previewUrl,
        warning: uploaded.warning,
      })
    } catch (err) {
      URL.revokeObjectURL(previewUrl)
      setError(err instanceof Error ? err.message : 'Thumbnail upload failed')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="rounded-xl border border-stone-200 bg-white p-4 shadow-xs">
      <div className="mb-2 flex items-center justify-between">
        <div>
          <span className="text-sm font-semibold text-stone-900">Thumbnail Image</span>
          <span className="ml-1.5 text-xs text-stone-500">
            Optional · Applied to YouTube &amp; Nucleus (not archived)
          </span>
        </div>
        {value && (
          <button
            type="button"
            onClick={() => onChange(null)}
            className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:text-red-800"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Remove
          </button>
        )}
      </div>

      <input
        ref={inputRef}
        type="file"
        accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) void handleFile(f)
        }}
      />

      {value ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <img
            src={value.previewUrl}
            alt="Thumbnail preview"
            className="h-24 w-44 rounded-lg border border-stone-200 object-cover"
          />
          <div className="min-w-0 flex-1 space-y-1 text-xs">
            <p className="truncate font-semibold text-stone-800">{value.originalName}</p>
            <p className="text-stone-500">{formatBytes(value.sizeBytes)}</p>
            {value.warning && (
              <div className="flex items-start gap-1.5 rounded-md border border-amber-200 bg-amber-50 p-2 text-amber-900">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                <span>{value.warning}</span>
              </div>
            )}
          </div>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => !uploading && inputRef.current?.click()}
          className="flex w-full items-center justify-center gap-2 rounded-lg border-2 border-dashed border-stone-300 bg-stone-50 px-4 py-4 text-xs font-medium text-stone-700 hover:border-stone-400"
        >
          {uploading ? (
            <>
              <UploadCloud className="h-4 w-4 animate-pulse text-amber-600" />
              <span>Uploading thumbnail ({progress}%)...</span>
            </>
          ) : (
            <>
              <ImageIcon className="h-4 w-4 text-stone-500" />
              <span>Upload PNG / JPG / WEBP thumbnail from computer (under 2 MB recommended)</span>
            </>
          )}
        </button>
      )}

      {error && <p className="mt-2 text-xs font-medium text-red-600">{error}</p>}
    </div>
  )
}
