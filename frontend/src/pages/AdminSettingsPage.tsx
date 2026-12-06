import { useEffect, useState, type FormEvent } from 'react'
import {
  ArrowUp,
  CheckCircle2,
  Eye,
  Folder,
  FolderPlus,
  HardDrive,
  KeyRound,
  Plus,
  Save,
  Search,
  Trash2,
  Youtube,
} from 'lucide-react'
import { api } from '../api'
import type {
  AdminSettings,
  InspectedElement,
  Speaker,
  StorageBrowseResponse,
  StorageRootItem,
  YouTubeStatus,
} from '../types'

type TabKey = 'speakers' | 'storage' | 'youtube' | 'nucleus' | 'accounts'

export function AdminSettingsPage() {
  const [tab, setTab] = useState<TabKey>('speakers')
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Speakers state
  const [speakers, setSpeakers] = useState<Speaker[]>([])
  const [newSpeaker, setNewSpeaker] = useState('')

  // Settings state
  const [adminSettings, setAdminSettings] = useState<AdminSettings | null>(null)
  const [ytStatus, setYtStatus] = useState<YouTubeStatus | null>(null)
  const [churchName, setChurchName] = useState('')
  const [footerTemplate, setFooterTemplate] = useState('')
  const [defaultVis, setDefaultVis] = useState<'private' | 'unlisted' | 'public'>('private')
  const [ytClientId, setYtClientId] = useState('')
  const [ytClientSecret, setYtClientSecret] = useState('')
  const [manualCode, setManualCode] = useState('')
  const [usedRedirectUri, setUsedRedirectUri] = useState('')

  // Nucleus state
  const [nucleusUrl, setNucleusUrl] = useState('')
  const [nucleusEmail, setNucleusEmail] = useState('')
  const [nucleusPassword, setNucleusPassword] = useState('')
  const [selectorsText, setSelectorsText] = useState('')
  const [testingNucleus, setTestingNucleus] = useState(false)
  const [inspectingNucleus, setInspectingNucleus] = useState(false)
  const [nucleusDiag, setNucleusDiag] = useState<{
    ok: boolean
    current_url: string
    screenshot: string
    message: string
    elements?: InspectedElement[]
  } | null>(null)

  // Accounts state
  const [targetUser, setTargetUser] = useState<'volunteer' | 'admin'>('volunteer')
  const [newPassword, setNewPassword] = useState('')

  // Storage state
  const [storageRoots, setStorageRoots] = useState<StorageRootItem[]>([])
  const [incomingDirInput, setIncomingDirInput] = useState('')
  const [archiveDirInput, setArchiveDirInput] = useState('')
  const [browseData, setBrowseData] = useState<StorageBrowseResponse | null>(null)
  const [newFolderName, setNewFolderName] = useState('')
  const [browsing, setBrowsing] = useState(false)

  async function loadAll() {
    const [spk, cfg, yt, sel, rootsRes] = await Promise.all([
      api.getSpeakers(true),
      api.getAdminSettings(),
      api.getYouTubeStatus(),
      api.getNucleusSelectors(),
      api.getStorageRoots(),
    ])
    setSpeakers(spk)
    setAdminSettings(cfg)
    setChurchName(cfg.church_name)
    setFooterTemplate(cfg.footer_template)
    setDefaultVis(cfg.youtube_default_visibility)
    setYtClientId(cfg.youtube_client_id)
    setNucleusUrl(cfg.nucleus_url)
    setNucleusEmail(cfg.nucleus_email)
    setYtStatus(yt)
    setSelectorsText(JSON.stringify(sel, null, 2))
    setStorageRoots(rootsRes.roots)
    setIncomingDirInput(rootsRes.incoming_dir || rootsRes.effective_incoming_dir)
    setArchiveDirInput(rootsRes.archive_dir || rootsRes.effective_archive_dir)
    const firstValidRoot = rootsRes.roots.find((r) => r.exists)
    if (firstValidRoot) {
      try {
        setBrowseData(await api.browseStorage(firstValidRoot.path))
      } catch {
        setBrowseData(null)
      }
    }
  }

  useEffect(() => {
    void loadAll()
  }, [])

  function notify(msg: string) {
    setError(null)
    setMessage(msg)
  }

  function fail(err: unknown) {
    setMessage(null)
    setError(err instanceof Error ? err.message : 'Operation failed')
  }

  async function handleAddSpeaker(e: FormEvent) {
    e.preventDefault()
    if (!newSpeaker.trim()) return
    try {
      const created = await api.createSpeaker(newSpeaker.trim())
      setSpeakers((prev) => [...prev, created].sort((a, b) => a.name.localeCompare(b.name)))
      setNewSpeaker('')
      notify(`Added speaker '${created.name}'.`)
    } catch (err) {
      fail(err)
    }
  }

  async function handleToggleSpeaker(spk: Speaker) {
    try {
      const updated = await api.updateSpeaker(spk.id, spk.name, !spk.active)
      setSpeakers((prev) => prev.map((s) => (s.id === updated.id ? updated : s)))
      notify(`Updated '${updated.name}'.`)
    } catch (err) {
      fail(err)
    }
  }

  async function handleDeleteSpeaker(spk: Speaker) {
    try {
      await api.deleteSpeaker(spk.id)
      setSpeakers((prev) => prev.filter((s) => s.id !== spk.id))
      notify(`Removed '${spk.name}'.`)
    } catch (err) {
      fail(err)
    }
  }

  async function handleSaveYouTubeAndTemplate(e: FormEvent) {
    e.preventDefault()
    try {
      const payload: Record<string, string> = {
        church_name: churchName,
        footer_template: footerTemplate,
        youtube_default_visibility: defaultVis,
        youtube_client_id: ytClientId,
      }
      if (ytClientSecret.trim()) payload.youtube_client_secret = ytClientSecret.trim()
      const updated = await api.updateAdminSettings(payload)
      setAdminSettings(updated)
      setYtClientSecret('')
      setYtStatus(await api.getYouTubeStatus())
      notify('YouTube & template settings saved.')
    } catch (err) {
      fail(err)
    }
  }

  async function handleConnectYouTube(customRedirect?: string) {
    try {
      const res = await api.getYouTubeAuthUrl(customRedirect)
      setUsedRedirectUri(res.redirect_uri)
      window.open(res.auth_url, '_blank', 'noopener')
      notify('Opened Google sign-in tab. Complete consent or paste the code below if using localhost.')
    } catch (err) {
      fail(err)
    }
  }

  async function handleExchangeCode() {
    if (!manualCode.trim()) return
    try {
      await api.exchangeYouTubeCode(manualCode.trim(), usedRedirectUri || undefined)
      setManualCode('')
      setYtStatus(await api.getYouTubeStatus())
      setAdminSettings(await api.getAdminSettings())
      notify('YouTube channel connected!')
    } catch (err) {
      fail(err)
    }
  }

  async function handleDisconnectYouTube() {
    try {
      await api.disconnectYouTube()
      setYtStatus(await api.getYouTubeStatus())
      setAdminSettings(await api.getAdminSettings())
      notify('Disconnected YouTube channel.')
    } catch (err) {
      fail(err)
    }
  }

  async function handleSaveNucleus(e: FormEvent) {
    e.preventDefault()
    try {
      const payload: Record<string, string> = {
        nucleus_url: nucleusUrl,
        nucleus_email: nucleusEmail,
      }
      if (nucleusPassword) payload.nucleus_password = nucleusPassword
      const updated = await api.updateAdminSettings(payload)
      setAdminSettings(updated)
      setNucleusPassword('')

      const parsed = JSON.parse(selectorsText) as Record<string, unknown>
      if (nucleusUrl.trim()) {
        parsed.login_url = nucleusUrl.trim()
      }
      const savedSel = await api.updateNucleusSelectors(parsed)
      setSelectorsText(JSON.stringify(savedSel, null, 2))
      notify('Nucleus credentials and selectors saved.')
    } catch (err) {
      fail(err)
    }
  }

  async function handleTestNucleus() {
    setTestingNucleus(true)
    setError(null)
    try {
      const res = await api.testNucleusLogin()
      setNucleusDiag(res)
    } catch (err) {
      fail(err)
    } finally {
      setTestingNucleus(false)
    }
  }

  async function handleInspectNucleus() {
    setInspectingNucleus(true)
    setError(null)
    try {
      const res = await api.inspectNucleusForm()
      setNucleusDiag(res)
    } catch (err) {
      fail(err)
    } finally {
      setInspectingNucleus(false)
    }
  }

  async function handleChangePassword(e: FormEvent) {
    e.preventDefault()
    try {
      await api.changePassword(targetUser, newPassword)
      setNewPassword('')
      notify(`Updated password for '${targetUser}'.`)
    } catch (err) {
      fail(err)
    }
  }

  async function openStoragePath(path: string) {
    setBrowsing(true)
    setError(null)
    try {
      setBrowseData(await api.browseStorage(path))
    } catch (err) {
      fail(err)
    } finally {
      setBrowsing(false)
    }
  }

  async function handleSaveStoragePaths(e: FormEvent) {
    e.preventDefault()
    try {
      const updated = await api.updateAdminSettings({
        incoming_dir: incomingDirInput.trim(),
        archive_dir: archiveDirInput.trim(),
      })
      setAdminSettings(updated)
      const rootsRes = await api.getStorageRoots()
      setStorageRoots(rootsRes.roots)
      setIncomingDirInput(rootsRes.incoming_dir || rootsRes.effective_incoming_dir)
      setArchiveDirInput(rootsRes.archive_dir || rootsRes.effective_archive_dir)
      notify('Storage Incoming & Archive folders saved.')
    } catch (err) {
      fail(err)
    }
  }

  async function handleResetStorageDefaults() {
    try {
      const updated = await api.updateAdminSettings({
        incoming_dir: '',
        archive_dir: '',
      })
      setAdminSettings(updated)
      setIncomingDirInput(updated.effective_incoming_dir)
      setArchiveDirInput(updated.effective_archive_dir)
      notify('Reset Incoming & Archive folders to container defaults.')
    } catch (err) {
      fail(err)
    }
  }

  async function handleCreateSubfolder() {
    if (!browseData || !newFolderName.trim()) return
    try {
      await api.createStorageFolder(browseData.current_path, newFolderName.trim())
      setNewFolderName('')
      await openStoragePath(browseData.current_path)
      notify('Created folder.')
    } catch (err) {
      fail(err)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-bold text-stone-900">Admin Settings</h1>
        <p className="text-xs text-stone-500">
          Manage speakers, YouTube OAuth &amp; formatting template, Nucleus selectors, and passwords.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-stone-200 pb-2">
        {(
          [
            ['speakers', 'Speakers'],
            ['storage', 'Storage Pools & Folders'],
            ['youtube', 'YouTube & Template'],
            ['nucleus', 'Nucleus & Selectors'],
            ['accounts', 'Passwords'],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              tab === key
                ? 'bg-stone-900 text-white'
                : 'bg-white text-stone-700 hover:bg-stone-100'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {message && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-900">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
          <span>{message}</span>
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-900">
          {error}
        </div>
      )}

      {tab === 'speakers' && (
        <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-xs space-y-4">
          <form onSubmit={handleAddSpeaker} className="flex gap-2">
            <input
              type="text"
              value={newSpeaker}
              onChange={(e) => setNewSpeaker(e.target.value)}
              placeholder="Add speaker name (e.g. Pastor John Smith)"
              className="flex-1 rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-700"
            >
              <Plus className="h-4 w-4" /> Add Speaker
            </button>
          </form>

          <div className="divide-y divide-stone-200 rounded-lg border border-stone-200">
            {speakers.map((spk) => (
              <div key={spk.id} className="flex items-center justify-between px-4 py-2.5 text-sm">
                <span className={spk.active ? 'font-medium text-stone-900' : 'text-stone-400 line-through'}>
                  {spk.name}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleToggleSpeaker(spk)}
                    className="rounded-md border border-stone-300 px-2.5 py-1 text-xs font-medium text-stone-700 hover:bg-stone-50"
                  >
                    {spk.active ? 'Disable' : 'Enable'}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteSpeaker(spk)}
                    className="rounded-md p-1.5 text-red-600 hover:bg-red-50"
                    title="Delete speaker"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'storage' && (
        <div className="space-y-5">
          <form
            onSubmit={handleSaveStoragePaths}
            className="space-y-4 rounded-xl border border-stone-200 bg-white p-5 shadow-xs"
          >
            <div className="flex items-start gap-3">
              <HardDrive className="mt-0.5 h-5 w-5 text-amber-600" />
              <div>
                <h2 className="text-sm font-bold text-stone-900">
                  TrueNAS Storage Pools &amp; Folders
                </h2>
                <p className="text-xs text-stone-500">
                  Select which mounted pool folders to use for Incoming recordings and permanent
                  Archive storage. Mount pools in TrueNAS YAML under{' '}
                  <code className="rounded bg-stone-100 px-1 py-0.5">/storage/&lt;pool&gt;</code>{' '}
                  (e.g. <code className="rounded bg-stone-100 px-1 py-0.5">/mnt/main:/storage/main</code>).
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-stone-700">
                  Incoming Folder Path
                </label>
                <input
                  type="text"
                  value={incomingDirInput}
                  onChange={(e) => setIncomingDirInput(e.target.value)}
                  placeholder="/storage/main/apps/sermon-poster/incoming"
                  className="w-full rounded-lg border border-stone-300 px-3 py-2 font-mono text-xs focus:border-amber-500 focus:outline-none"
                />
                {adminSettings && (
                  <p className="mt-1 text-[11px] text-stone-500">
                    Active: <code>{adminSettings.effective_incoming_dir}</code>
                  </p>
                )}
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-stone-700">
                  Archive Folder Path
                </label>
                <input
                  type="text"
                  value={archiveDirInput}
                  onChange={(e) => setArchiveDirInput(e.target.value)}
                  placeholder="/storage/main/apps/sermon-poster/archive"
                  className="w-full rounded-lg border border-stone-300 px-3 py-2 font-mono text-xs focus:border-amber-500 focus:outline-none"
                />
                {adminSettings && (
                  <p className="mt-1 text-[11px] text-stone-500">
                    Active: <code>{adminSettings.effective_archive_dir}</code>
                  </p>
                )}
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-700"
              >
                <Save className="h-4 w-4" /> Save Storage Paths
              </button>
              <button
                type="button"
                onClick={() => void handleResetStorageDefaults()}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50"
              >
                Reset to Defaults
              </button>
            </div>
          </form>

          <div className="space-y-3 rounded-xl border border-stone-200 bg-white p-5 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wide text-stone-600">
                Mounted Pools &amp; Folder Browser
              </h3>
              <div className="flex flex-wrap gap-1.5">
                {storageRoots.map((root) => (
                  <button
                    key={root.path}
                    type="button"
                    disabled={!root.exists}
                    onClick={() => void openStoragePath(root.path)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                      browseData?.current_path === root.path
                        ? 'border-stone-900 bg-stone-900 text-white'
                        : root.exists
                          ? 'border-stone-300 bg-stone-50 text-stone-700 hover:bg-stone-100'
                          : 'border-stone-200 bg-stone-50 text-stone-400 cursor-not-allowed'
                    }`}
                  >
                    {root.name}
                  </button>
                ))}
              </div>
            </div>

            {browseData ? (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-stone-200 bg-stone-50 px-3 py-2">
                  <div className="flex min-w-0 items-center gap-2">
                    {browseData.parent_path && (
                      <button
                        type="button"
                        disabled={browsing}
                        onClick={() => void openStoragePath(browseData.parent_path!)}
                        className="inline-flex items-center gap-1 rounded-md border border-stone-300 bg-white px-2 py-1 text-xs font-medium text-stone-700 hover:bg-stone-100"
                      >
                        <ArrowUp className="h-3.5 w-3.5" /> Up
                      </button>
                    )}
                    <code className="truncate text-xs font-semibold text-stone-800">
                      {browseData.current_path}
                    </code>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      onClick={() => setIncomingDirInput(browseData.current_path)}
                      className="rounded-md border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                    >
                      Use as Incoming
                    </button>
                    <button
                      type="button"
                      onClick={() => setArchiveDirInput(browseData.current_path)}
                      className="rounded-md border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                    >
                      Use as Archive
                    </button>
                  </div>
                </div>

                <div className="flex gap-2">
                  <input
                    type="text"
                    value={newFolderName}
                    onChange={(e) => setNewFolderName(e.target.value)}
                    placeholder="New folder name inside current directory..."
                    className="flex-1 rounded-lg border border-stone-300 px-3 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    disabled={!newFolderName.trim() || !browseData.writable}
                    onClick={() => void handleCreateSubfolder()}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-stone-800 disabled:opacity-50"
                  >
                    <FolderPlus className="h-3.5 w-3.5" /> Create Folder
                  </button>
                </div>

                <div className="max-h-60 divide-y divide-stone-200 overflow-y-auto rounded-lg border border-stone-200">
                  {browseData.directories.length === 0 ? (
                    <p className="p-4 text-xs text-stone-500">No subfolders in this directory.</p>
                  ) : (
                    browseData.directories.map((dir) => (
                      <div
                        key={dir.path}
                        className="flex items-center justify-between gap-2 px-3 py-2 text-xs hover:bg-stone-50"
                      >
                        <button
                          type="button"
                          onClick={() => void openStoragePath(dir.path)}
                          className="flex min-w-0 flex-1 items-center gap-2 text-left font-medium text-stone-800 hover:text-amber-700"
                        >
                          <Folder className="h-4 w-4 shrink-0 text-amber-600" />
                          <span className="truncate">{dir.name}</span>
                        </button>
                        <div className="flex shrink-0 gap-1.5">
                          <button
                            type="button"
                            onClick={() => setIncomingDirInput(dir.path)}
                            className="rounded border border-stone-300 px-2 py-0.5 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
                          >
                            Set Incoming
                          </button>
                          <button
                            type="button"
                            onClick={() => setArchiveDirInput(dir.path)}
                            className="rounded border border-stone-300 px-2 py-0.5 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
                          >
                            Set Archive
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            ) : (
              <p className="text-xs text-stone-500">
                Select a mounted storage root above to browse or create folders.
              </p>
            )}
          </div>
        </div>
      )}

      {tab === 'youtube' && (
        <form
          onSubmit={handleSaveYouTubeAndTemplate}
          className="space-y-5 rounded-xl border border-stone-200 bg-white p-5 shadow-xs"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-stone-200 bg-stone-50 p-4">
            <div className="flex items-center gap-3">
              <Youtube className="h-6 w-6 text-red-600" />
              <div>
                <p className="text-sm font-bold text-stone-900">
                  {ytStatus?.connected
                    ? `Connected: ${ytStatus.channel_title ?? 'YouTube Channel'}`
                    : 'YouTube Not Connected'}
                </p>
                <p className="text-xs text-stone-500">
                  {ytStatus?.error || 'Save Client ID & Secret below, then click Connect YouTube.'}
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void handleConnectYouTube()}
                className="rounded-lg bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700"
              >
                {ytStatus?.connected ? 'Reconnect YouTube' : 'Connect YouTube'}
              </button>
              <button
                type="button"
                onClick={() => void handleConnectYouTube('http://localhost')}
                className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
              >
                Connect via localhost Code
              </button>
              {ytStatus?.connected && (
                <button
                  type="button"
                  onClick={() => void handleDisconnectYouTube()}
                  className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                >
                  Disconnect
                </button>
              )}
            </div>
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={manualCode}
              onChange={(e) => setManualCode(e.target.value)}
              placeholder="Optional: paste Google OAuth authorization code here (from ?code=...)"
              className="flex-1 rounded-lg border border-stone-300 px-3 py-2 text-xs focus:border-amber-500 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => void handleExchangeCode()}
              disabled={!manualCode.trim()}
              className="rounded-lg bg-stone-900 px-3 py-2 text-xs font-semibold text-white disabled:opacity-50"
            >
              Verify Code
            </button>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Google OAuth Client ID
              </label>
              <input
                type="text"
                value={ytClientId}
                onChange={(e) => setYtClientId(e.target.value)}
                className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Google OAuth Client Secret{' '}
                {adminSettings?.has_youtube_client_secret && (
                  <span className="text-emerald-700">(saved)</span>
                )}
              </label>
              <input
                type="password"
                value={ytClientSecret}
                onChange={(e) => setYtClientSecret(e.target.value)}
                placeholder={
                  adminSettings?.has_youtube_client_secret ? 'Leave blank to keep existing' : ''
                }
                className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Church Name (Title Suffix)
              </label>
              <input
                type="text"
                value={churchName}
                onChange={(e) => setChurchName(e.target.value)}
                className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Default Video Visibility
              </label>
              <select
                value={defaultVis}
                onChange={(e) =>
                  setDefaultVis(e.target.value as 'private' | 'unlisted' | 'public')
                }
                className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
              >
                <option value="private">Private</option>
                <option value="unlisted">Unlisted</option>
                <option value="public">Public</option>
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                YouTube Description Boilerplate Footer
              </label>
              <textarea
                rows={8}
                value={footerTemplate}
                onChange={(e) => setFooterTemplate(e.target.value)}
                className="w-full rounded-lg border border-stone-300 p-3 font-mono text-xs"
              />
            </div>
          </div>

          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-700"
          >
            <Save className="h-4 w-4" /> Save YouTube &amp; Template Settings
          </button>
        </form>
      )}

      {tab === 'nucleus' && (
        <div className="space-y-5 rounded-xl border border-stone-200 bg-white p-5 shadow-xs">
          <form onSubmit={handleSaveNucleus} className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-stone-700">
                  Nucleus Login URL
                </label>
                <input
                  type="url"
                  value={nucleusUrl}
                  onChange={(e) => setNucleusUrl(e.target.value)}
                  placeholder="https://app.nucleus.church/accounts/sign-in"
                  className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-stone-700">
                  Nucleus Login Email
                </label>
                <input
                  type="email"
                  value={nucleusEmail}
                  onChange={(e) => setNucleusEmail(e.target.value)}
                  className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-stone-700">
                  Nucleus Password{' '}
                  {adminSettings?.has_nucleus_password && (
                    <span className="text-emerald-700">(saved)</span>
                  )}
                </label>
                <input
                  type="password"
                  value={nucleusPassword}
                  onChange={(e) => setNucleusPassword(e.target.value)}
                  placeholder={
                    adminSettings?.has_nucleus_password ? 'Leave blank to keep existing' : ''
                  }
                  className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">
                Nucleus Playwright Selectors (`nucleus_selectors.json`)
              </label>
              <textarea
                rows={12}
                value={selectorsText}
                onChange={(e) => setSelectorsText(e.target.value)}
                className="w-full rounded-lg border border-stone-300 bg-stone-950 p-3 font-mono text-xs text-stone-100"
              />
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-700"
              >
                <Save className="h-4 w-4" /> Save Nucleus Config
              </button>
              <button
                type="button"
                disabled={testingNucleus}
                onClick={() => void handleTestNucleus()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-4 py-2 text-xs font-semibold text-stone-800 hover:bg-stone-50 disabled:opacity-50"
              >
                <Eye className="h-4 w-4" />
                {testingNucleus ? 'Testing Login...' : 'Test Nucleus Login'}
              </button>
              <button
                type="button"
                disabled={inspectingNucleus}
                onClick={() => void handleInspectNucleus()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-4 py-2 text-xs font-semibold text-stone-800 hover:bg-stone-50 disabled:opacity-50"
              >
                <Search className="h-4 w-4" />
                {inspectingNucleus ? 'Inspecting Form...' : 'Inspect Create Sermon Form'}
              </button>
            </div>
          </form>

          {nucleusDiag && (
            <div className="space-y-3 rounded-lg border border-stone-200 bg-stone-50 p-4">
              <p className="text-xs font-bold text-stone-900">
                {nucleusDiag.ok ? 'Success: ' : 'Issue: '}
                {nucleusDiag.message} ({nucleusDiag.current_url})
              </p>
              {nucleusDiag.screenshot && (
                <img
                  src={`/api/settings/debug-screenshots/${encodeURIComponent(nucleusDiag.screenshot)}?t=${Date.now()}`}
                  alt="Nucleus diagnostic"
                  className="max-h-72 rounded-lg border border-stone-300 object-contain"
                />
              )}
              {nucleusDiag.elements && nucleusDiag.elements.length > 0 && (
                <div className="max-h-64 overflow-auto rounded-lg border border-stone-200 bg-white">
                  <table className="w-full text-left text-[11px]">
                    <thead className="bg-stone-100 text-stone-700">
                      <tr>
                        <th className="p-2">Tag</th>
                        <th className="p-2">Type/Role</th>
                        <th className="p-2">Name / ID</th>
                        <th className="p-2">Placeholder / Aria</th>
                        <th className="p-2">Text</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-stone-100">
                      {nucleusDiag.elements.map((el, i) => (
                        <tr key={i}>
                          <td className="p-2 font-mono">{el.tag}</td>
                          <td className="p-2">{el.type || el.role || '-'}</td>
                          <td className="p-2 font-mono">
                            {[el.name && `name=${el.name}`, el.id && `id=${el.id}`]
                              .filter(Boolean)
                              .join(' ') || '-'}
                          </td>
                          <td className="p-2">
                            {[el.placeholder, el.aria_label, el.accept].filter(Boolean).join(' · ') || '-'}
                          </td>
                          <td className="p-2">{el.text || '-'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'accounts' && (
        <form
          onSubmit={handleChangePassword}
          className="max-w-md space-y-4 rounded-xl border border-stone-200 bg-white p-5 shadow-xs"
        >
          <div>
            <label className="mb-1 block text-xs font-semibold text-stone-700">Account</label>
            <select
              value={targetUser}
              onChange={(e) => setTargetUser(e.target.value as 'volunteer' | 'admin')}
              className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
            >
              <option value="volunteer">volunteer</option>
              <option value="admin">admin</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-stone-700">
              New Password (min 6 characters)
            </label>
            <input
              type="password"
              required
              minLength={6}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-lg bg-stone-900 px-4 py-2 text-xs font-semibold text-white hover:bg-stone-800"
          >
            <KeyRound className="h-4 w-4" /> Update Password
          </button>
        </form>
      )}
    </div>
  )
}
