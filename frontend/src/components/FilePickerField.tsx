import { useRef, useState } from 'react'
import { CheckCircle2, FolderOpen, HardDrive, RefreshCw, UploadCloud } from 'lucide-react'
import { formatBytes, uploadFileWithProgress } from '../api'
import type { IncomingFile } from '../types'

export interface SelectedMedia {
  source: 'incoming' | 'upload'
  ref: string
  displayName: string
  sizeBytes?: number
}

interface FilePickerFieldProps {
  label: string
  kind: 'video' | 'audio'
  accept: string
  incomingFiles: IncomingFile[]
  loadingIncoming: boolean
  onRefreshIncoming: () => void
  value: SelectedMedia | null
  onChange: (next: SelectedMedia | null) => void
}

export function FilePickerField({
  label,
  kind,
  accept,
  incomingFiles,
  loadingIncoming,
  onRefreshIncoming,
  value,
  onChange,
}: FilePickerFieldProps) {
  const [mode, setMode] = useState<'incoming' | 'upload'>('upload')
  const [search, setSearch] = useState('')
  const [uploading, setUploading] = useState(false)
  const [uploadPct, setUploadPct] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [dragOver, setDragOver] = useState(false)
  const inputRef = useRef<HTMLInputElement | null>(null)

  const filtered = incomingFiles.filter((f) =>
    f.relative_path.toLowerCase().includes(search.trim().toLowerCase()),
  )

  async function handleFile(file: File) {
    setError(null)
    setUploading(true)
    setUploadPct(0)
    try {
      const uploaded = await uploadFileWithProgress(kind, file, setUploadPct)
      onChange({
        source: 'upload',
        ref: uploaded.staging_path,
        displayName: uploaded.original_name,
        sizeBytes: uploaded.size_bytes,
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="rounded-xl border border-stone-200 bg-white p-4 shadow-xs">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="text-sm font-semibold text-stone-900">{label}</span>
          <span className="ml-1.5 text-xs font-medium text-amber-700">*Required</span>
        </div>
        <div className="inline-flex rounded-lg bg-stone-100 p-0.5 text-xs font-medium">
          <button
            type="button"
            onClick={() => setMode('upload')}
            className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 transition ${
              mode === 'upload'
                ? 'bg-white text-stone-900 shadow-xs'
                : 'text-stone-600 hover:text-stone-900'
            }`}
          >
            <UploadCloud className="h-3.5 w-3.5" />
            Upload from Computer
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('incoming')
              if (incomingFiles.length === 0) onRefreshIncoming()
            }}
            className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 transition ${
              mode === 'incoming'
                ? 'bg-white text-stone-900 shadow-xs'
                : 'text-stone-600 hover:text-stone-900'
            }`}
          >
            <HardDrive className="h-3.5 w-3.5" />
            Server Incoming Folder
          </button>
        </div>
      </div>

      {value && (
        <div className="mb-3 flex items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
          <div className="flex min-w-0 items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            <span className="truncate font-medium">{value.displayName}</span>
            {value.sizeBytes !== undefined && (
              <span className="shrink-0 text-emerald-700">({formatBytes(value.sizeBytes)})</span>
            )}
          </div>
          <button
            type="button"
            onClick={() => onChange(null)}
            className="shrink-0 font-medium text-emerald-800 underline hover:text-emerald-950"
          >
            Change
          </button>
        </div>
      )}

      {mode === 'incoming' ? (
        <div className="space-y-2">
          <div className="flex gap-2">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={`Search incoming ${kind} files...`}
              className="w-full rounded-lg border border-stone-300 px-3 py-1.5 text-sm focus:border-amber-500 focus:outline-none"
            />
            <button
              type="button"
              onClick={onRefreshIncoming}
              disabled={loadingIncoming}
              title="Refresh incoming folder"
              className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-stone-300 px-2.5 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-50 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingIncoming ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
          <div className="max-h-40 overflow-y-auto rounded-lg border border-stone-200 bg-stone-50 divide-y divide-stone-200">
            {filtered.length === 0 ? (
              <div className="flex items-center gap-2 px-3 py-4 text-xs text-stone-500">
                <FolderOpen className="h-4 w-4 shrink-0" />
                <span>
                  {incomingFiles.length === 0
                    ? `No ${kind} files found in incoming folder. Add files to the configured folder or switch to Upload File.`
                    : 'No matching files.'}
                </span>
              </div>
            ) : (
              filtered.map((item) => {
                const selected = value?.source === 'incoming' && value.ref === item.relative_path
                return (
                  <button
                    key={item.relative_path}
                    type="button"
                    onClick={() =>
                      onChange({
                        source: 'incoming',
                        ref: item.relative_path,
                        displayName: item.relative_path,
                        sizeBytes: item.size_bytes,
                      })
                    }
                    className={`flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-xs transition ${
                      selected ? 'bg-amber-50 font-semibold text-amber-950' : 'hover:bg-white'
                    }`}
                  >
                    <span className="truncate">{item.relative_path}</span>
                    <span className="shrink-0 text-stone-500">{formatBytes(item.size_bytes)}</span>
                  </button>
                )
              })
            )}
          </div>
        </div>
      ) : (
        <div>
          <input
            ref={inputRef}
            type="file"
            accept={accept}
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) void handleFile(file)
            }}
          />
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragOver(true)
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragOver(false)
              const file = e.dataTransfer.files?.[0]
              if (file) void handleFile(file)
            }}
            onClick={() => !uploading && inputRef.current?.click()}
            className={`cursor-pointer rounded-lg border-2 border-dashed p-5 text-center transition ${
              dragOver
                ? 'border-amber-500 bg-amber-50'
                : 'border-stone-300 bg-stone-50 hover:border-stone-400'
            }`}
          >
            <UploadCloud className="mx-auto mb-1.5 h-6 w-6 text-stone-500" />
            <p className="text-xs font-medium text-stone-700">
              {uploading
                ? `Uploading to Server (${uploadPct}%)...`
                : `Drag & drop ${kind} file from your computer here, or click to browse`}
            </p>
            {uploading && (
              <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-stone-200">
                <div
                  className="h-full bg-amber-600 transition-all"
                  style={{ width: `${uploadPct}%` }}
                />
              </div>
            )}
          </div>
        </div>
      )}

      {error && <p className="mt-2 text-xs font-medium text-red-600">{error}</p>}
    </div>
  )
}
