import { useEffect, useState, type FormEvent } from 'react'
import {
  ArrowUp,
  CheckCircle2,
  Copy,
  Edit2,
  Eye,
  Folder,
  FolderPlus,
  HardDrive,
  KeyRound,
  Network,
  Plus,
  Save,
  Search,
  Trash2,
  UserPlus,
  Users,
  X,
  Youtube,
} from 'lucide-react'
import { api } from '../api'
import { BIBLE_VERSIONS } from '../constants/bible'
import type {
  AdminSettings,
  AiVisionProvider,
  InspectedElement,
  NucleusPrivacy,
  PlaylistPosition,
  SmbConnectionPayload,
  Speaker,
  StorageBrowseResponse,
  StorageRootItem,
  User,
  UserDetail,
  UserRole,
  YouTubeStatus,
} from '../types'

type TabKey = 'speakers' | 'storage' | 'youtube' | 'nucleus' | 'accounts'

interface AdminSettingsPageProps {
  currentUser: User
}

export function AdminSettingsPage({ currentUser }: AdminSettingsPageProps) {
  const [tab, setTab] = useState<TabKey>('speakers')
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Speakers state
  const [speakers, setSpeakers] = useState<Speaker[]>([])
  const [newSpeakerTitle, setNewSpeakerTitle] = useState('')
  const [newSpeakerName, setNewSpeakerName] = useState('')
  const [editingSpeakerId, setEditingSpeakerId] = useState<number | null>(null)
  const [editSpeakerTitle, setEditSpeakerTitle] = useState('')
  const [editSpeakerName, setEditSpeakerName] = useState('')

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
  const [nucleusDefaultPrivacy, setNucleusDefaultPrivacy] = useState<NucleusPrivacy>('public')
  const [nucleusDefaultServiceTime, setNucleusDefaultServiceTime] = useState('09:00')
  const [nucleusDefaultBibleVersion, setNucleusDefaultBibleVersion] = useState('NIV')
  const [nucleusDefaultPlaylistPosition, setNucleusDefaultPlaylistPosition] =
    useState<PlaylistPosition>('Add to Bottom')
  const [nucleusIncludeInPodcastDefault, setNucleusIncludeInPodcastDefault] = useState(true)
  const [aiVisionEnabled, setAiVisionEnabled] = useState(false)
  const [aiVisionProvider, setAiVisionProvider] = useState<AiVisionProvider>('ollama')
  const [aiVisionBaseUrl, setAiVisionBaseUrl] = useState('')
  const [aiVisionModel, setAiVisionModel] = useState('qwen2.5vl:7b')
  const [aiVisionApiKey, setAiVisionApiKey] = useState('')
  const [testingAiVision, setTestingAiVision] = useState(false)
  const [aiVisionDiag, setAiVisionDiag] = useState<{
    ok: boolean
    model_installed: boolean
    available_models: string[]
    message: string
  } | null>(null)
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

  // Users & Passwords state
  const [users, setUsers] = useState<UserDetail[]>([])
  const [newUsername, setNewUsername] = useState('')
  const [newUserPassword, setNewUserPassword] = useState('')
  const [newUserRole, setNewUserRole] = useState<UserRole>('volunteer')
  const [resetPasswordUserId, setResetPasswordUserId] = useState<number | null>(null)
  const [resetPasswordValue, setResetPasswordValue] = useState('')

  // Local Storage state
  const [storageRoots, setStorageRoots] = useState<StorageRootItem[]>([])
  const [incomingType, setIncomingType] = useState<'local' | 'smb'>('local')
  const [archiveType, setArchiveType] = useState<'local' | 'smb'>('local')
  const [incomingDirInput, setIncomingDirInput] = useState('')
  const [archiveDirInput, setArchiveDirInput] = useState('')
  const [archiveVideoDirInput, setArchiveVideoDirInput] = useState('')
  const [archiveAudioDirInput, setArchiveAudioDirInput] = useState('')
  const [archiveThumbDirInput, setArchiveThumbDirInput] = useState('')
  const [browseData, setBrowseData] = useState<StorageBrowseResponse | null>(null)
  const [newFolderName, setNewFolderName] = useState('')
  const [browsing, setBrowsing] = useState(false)

  // SMB Storage state
  const [incomingSmbHost, setIncomingSmbHost] = useState('')
  const [incomingSmbPort, setIncomingSmbPort] = useState('445')
  const [incomingSmbShare, setIncomingSmbShare] = useState('')
  const [incomingSmbPath, setIncomingSmbPath] = useState('')
  const [incomingSmbUsername, setIncomingSmbUsername] = useState('')
  const [incomingSmbPassword, setIncomingSmbPassword] = useState('')
  const [incomingSmbDomain, setIncomingSmbDomain] = useState('')

  const [archiveSmbHost, setArchiveSmbHost] = useState('')
  const [archiveSmbPort, setArchiveSmbPort] = useState('445')
  const [archiveSmbShare, setArchiveSmbShare] = useState('')
  const [archiveSmbPath, setArchiveSmbPath] = useState('')
  const [archiveVideoSmbPath, setArchiveVideoSmbPath] = useState('')
  const [archiveAudioSmbPath, setArchiveAudioSmbPath] = useState('')
  const [archiveThumbSmbPath, setArchiveThumbSmbPath] = useState('')
  const [archiveSmbUsername, setArchiveSmbUsername] = useState('')
  const [archiveSmbPassword, setArchiveSmbPassword] = useState('')
  const [archiveSmbDomain, setArchiveSmbDomain] = useState('')

  const [testingSmbTarget, setTestingSmbTarget] = useState<'incoming' | 'archive' | null>(null)
  const [smbBrowseSlot, setSmbBrowseSlot] = useState<
    'incoming' | 'video' | 'audio' | 'thumbnail' | null
  >(null)
  const [smbBrowseData, setSmbBrowseData] = useState<StorageBrowseResponse | null>(null)
  const [smbBrowsing, setSmbBrowsing] = useState(false)
  const [newSmbFolderName, setNewSmbFolderName] = useState('')

  function applySettingsToState(cfg: AdminSettings) {
    setAdminSettings(cfg)
    setChurchName(cfg.church_name)
    setFooterTemplate(cfg.footer_template)
    setDefaultVis(cfg.youtube_default_visibility)
    setYtClientId(cfg.youtube_client_id)
    setNucleusUrl(cfg.nucleus_url)
    setNucleusEmail(cfg.nucleus_email)
    setNucleusDefaultPrivacy(cfg.nucleus_default_privacy)
    setNucleusDefaultServiceTime(cfg.nucleus_default_service_time)
    setNucleusDefaultBibleVersion(cfg.nucleus_default_bible_version)
    setNucleusDefaultPlaylistPosition(cfg.nucleus_default_playlist_position)
    setNucleusIncludeInPodcastDefault(cfg.nucleus_include_in_podcast_default)
    setAiVisionEnabled(Boolean(cfg.ai_vision_enabled))
    setAiVisionProvider(cfg.ai_vision_provider === 'openai_compat' ? 'openai_compat' : 'ollama')
    setAiVisionBaseUrl(cfg.ai_vision_base_url || '')
    setAiVisionModel(cfg.ai_vision_model || 'qwen2.5vl:7b')

    setIncomingType(cfg.incoming_storage_type === 'smb' ? 'smb' : 'local')
    setArchiveType(cfg.archive_storage_type === 'smb' ? 'smb' : 'local')
    setIncomingSmbHost(cfg.incoming_smb_host)
    setIncomingSmbPort(cfg.incoming_smb_port || '445')
    setIncomingSmbShare(cfg.incoming_smb_share)
    setIncomingSmbPath(cfg.incoming_smb_path)
    setIncomingSmbUsername(cfg.incoming_smb_username)
    setIncomingSmbDomain(cfg.incoming_smb_domain)

    setArchiveSmbHost(cfg.archive_smb_host)
    setArchiveSmbPort(cfg.archive_smb_port || '445')
    setArchiveSmbShare(cfg.archive_smb_share)
    setArchiveSmbPath(cfg.archive_smb_path)
    setArchiveVideoSmbPath(cfg.archive_video_smb_path)
    setArchiveAudioSmbPath(cfg.archive_audio_smb_path)
    setArchiveThumbSmbPath(cfg.archive_thumbnail_smb_path)
    setArchiveSmbUsername(cfg.archive_smb_username)
    setArchiveSmbDomain(cfg.archive_smb_domain)
    if (cfg.archive_storage_type === 'local') {
      setArchiveDirInput(cfg.archive_dir)
      setArchiveVideoDirInput(cfg.archive_video_dir)
      setArchiveAudioDirInput(cfg.archive_audio_dir)
      setArchiveThumbDirInput(cfg.archive_thumbnail_dir)
    }
  }

  async function loadAll() {
    const [spk, cfg, yt, sel, rootsRes, usersRes] = await Promise.all([
      api.getSpeakers(true),
      api.getAdminSettings(),
      api.getYouTubeStatus(),
      api.getNucleusSelectors(),
      api.getStorageRoots(),
      api.getUsers(),
    ])
    setSpeakers(spk)
    applySettingsToState(cfg)
    setYtStatus(yt)
    setSelectorsText(JSON.stringify(sel, null, 2))
    setStorageRoots(rootsRes.roots)
    setUsers(usersRes)
    setIncomingDirInput(
      rootsRes.incoming_dir || (cfg.incoming_storage_type === 'local' ? rootsRes.effective_incoming_dir : ''),
    )
    setArchiveDirInput(
      rootsRes.archive_dir || (cfg.archive_storage_type === 'local' ? rootsRes.effective_archive_dir : ''),
    )
    setArchiveVideoDirInput(rootsRes.archive_video_dir ?? cfg.archive_video_dir ?? '')
    setArchiveAudioDirInput(rootsRes.archive_audio_dir ?? cfg.archive_audio_dir ?? '')
    setArchiveThumbDirInput(rootsRes.archive_thumbnail_dir ?? cfg.archive_thumbnail_dir ?? '')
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
    if (!newSpeakerName.trim()) return
    try {
      const created = await api.createSpeaker(newSpeakerName.trim(), newSpeakerTitle.trim())
      setSpeakers((prev) => [...prev, created].sort((a, b) => a.name.localeCompare(b.name)))
      setNewSpeakerTitle('')
      setNewSpeakerName('')
      notify(`Added speaker '${created.display_name || created.name}'.`)
    } catch (err) {
      fail(err)
    }
  }

  function startEditSpeaker(spk: Speaker) {
    setEditingSpeakerId(spk.id)
    setEditSpeakerTitle(spk.title || '')
    setEditSpeakerName(spk.name)
  }

  async function handleSaveSpeakerEdit(spk: Speaker) {
    if (!editSpeakerName.trim()) return
    try {
      const updated = await api.updateSpeaker(
        spk.id,
        editSpeakerName.trim(),
        editSpeakerTitle.trim(),
        spk.active,
      )
      setSpeakers((prev) =>
        prev.map((s) => (s.id === updated.id ? updated : s)).sort((a, b) => a.name.localeCompare(b.name)),
      )
      setEditingSpeakerId(null)
      notify(`Updated '${updated.display_name || updated.name}'.`)
    } catch (err) {
      fail(err)
    }
  }

  async function handleToggleSpeaker(spk: Speaker) {
    try {
      const updated = await api.updateSpeaker(spk.id, spk.name, spk.title, !spk.active)
      setSpeakers((prev) => prev.map((s) => (s.id === updated.id ? updated : s)))
      notify(`Updated '${updated.display_name || updated.name}'.`)
    } catch (err) {
      fail(err)
    }
  }

  async function handleDeleteSpeaker(spk: Speaker) {
    try {
      await api.deleteSpeaker(spk.id)
      setSpeakers((prev) => prev.filter((s) => s.id !== spk.id))
      notify(`Removed '${spk.display_name || spk.name}'.`)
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
      applySettingsToState(updated)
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
      notify(
        'Opened Google sign-in tab. If redirected to localhost, copy the entire address bar URL and paste it below, then click Verify Code.',
      )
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
      applySettingsToState(await api.getAdminSettings())
      notify('YouTube channel connected!')
    } catch (err) {
      fail(err)
    }
  }

  async function handleDisconnectYouTube() {
    try {
      await api.disconnectYouTube()
      setYtStatus(await api.getYouTubeStatus())
      applySettingsToState(await api.getAdminSettings())
      notify('Disconnected YouTube channel.')
    } catch (err) {
      fail(err)
    }
  }

  async function handleSaveNucleus(e: FormEvent) {
    e.preventDefault()
    try {
      const payload: Record<string, string | boolean> = {
        nucleus_url: nucleusUrl,
        nucleus_email: nucleusEmail,
        nucleus_default_privacy: nucleusDefaultPrivacy,
        nucleus_default_service_time: nucleusDefaultServiceTime,
        nucleus_default_bible_version: nucleusDefaultBibleVersion,
        nucleus_default_playlist_position: nucleusDefaultPlaylistPosition,
        nucleus_include_in_podcast_default: nucleusIncludeInPodcastDefault,
        ai_vision_enabled: aiVisionEnabled,
        ai_vision_provider: aiVisionProvider,
        ai_vision_base_url: aiVisionBaseUrl,
        ai_vision_model: aiVisionModel,
      }
      if (nucleusPassword) payload.nucleus_password = nucleusPassword
      if (aiVisionApiKey) payload.ai_vision_api_key = aiVisionApiKey
      const updated = await api.updateAdminSettings(payload)
      applySettingsToState(updated)
      setNucleusPassword('')
      setAiVisionApiKey('')

      const parsed = JSON.parse(selectorsText) as Record<string, unknown>
      if (nucleusUrl.trim()) {
        parsed.login_url = nucleusUrl.trim()
      }
      const savedSel = await api.updateNucleusSelectors(parsed)
      setSelectorsText(JSON.stringify(savedSel, null, 2))
      notify('Nucleus settings and selectors saved.')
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

  async function handleTestAiVision() {
    setTestingAiVision(true)
    setError(null)
    setAiVisionDiag(null)
    try {
      const res = await api.testAiVision({
        provider: aiVisionProvider,
        base_url: aiVisionBaseUrl.trim(),
        model: aiVisionModel.trim() || 'qwen2.5vl:7b',
        api_key: aiVisionApiKey.trim() || undefined,
      })
      setAiVisionDiag(res)
    } catch (err) {
      fail(err)
    } finally {
      setTestingAiVision(false)
    }
  }

  async function handleCreateUser(e: FormEvent) {
    e.preventDefault()
    if (!newUsername.trim() || !newUserPassword) return
    try {
      const created = await api.createUser(newUsername.trim(), newUserPassword, newUserRole)
      setUsers((prev) =>
        [...prev, created].sort((a, b) =>
          a.role === b.role ? a.username.localeCompare(b.username) : a.role.localeCompare(b.role),
        ),
      )
      setNewUsername('')
      setNewUserPassword('')
      setNewUserRole('volunteer')
      notify(`Created user '${created.username}' (${created.role}).`)
    } catch (err) {
      fail(err)
    }
  }

  async function handleChangeUserRole(u: UserDetail, nextRole: UserRole) {
    if (nextRole === u.role) return
    try {
      const updated = await api.updateUser(u.id, { role: nextRole })
      setUsers((prev) => prev.map((item) => (item.id === updated.id ? updated : item)))
      notify(`Updated role for '${updated.username}' to ${updated.role}.`)
    } catch (err) {
      fail(err)
    }
  }

  async function handleResetUserPassword(u: UserDetail) {
    if (!resetPasswordValue) return
    try {
      await api.updateUser(u.id, { password: resetPasswordValue })
      setResetPasswordUserId(null)
      setResetPasswordValue('')
      notify(`Updated password for '${u.username}'.`)
    } catch (err) {
      fail(err)
    }
  }

  async function handleDeleteUser(u: UserDetail) {
    try {
      await api.deleteUser(u.id)
      setUsers((prev) => prev.filter((item) => item.id !== u.id))
      notify(`Deleted user '${u.username}'.`)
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

  function buildSmbPayload(
    target: 'incoming' | 'archive',
    overridePath?: string,
  ): SmbConnectionPayload {
    if (target === 'incoming') {
      return {
        target,
        host: incomingSmbHost.trim(),
        port: Number(incomingSmbPort) || 445,
        share: incomingSmbShare.trim(),
        path: overridePath !== undefined ? overridePath : incomingSmbPath.trim(),
        username: incomingSmbUsername.trim(),
        password: incomingSmbPassword || undefined,
        domain: incomingSmbDomain.trim(),
      }
    }
    return {
      target,
      host: archiveSmbHost.trim(),
      port: Number(archiveSmbPort) || 445,
      share: archiveSmbShare.trim(),
      path: overridePath !== undefined ? overridePath : archiveSmbPath.trim(),
      username: archiveSmbUsername.trim(),
      password: archiveSmbPassword || undefined,
      domain: archiveSmbDomain.trim(),
    }
  }

  async function handleTestSmb(target: 'incoming' | 'archive') {
    setTestingSmbTarget(target)
    setError(null)
    try {
      const res = await api.testSmbStorage(buildSmbPayload(target))
      notify(res.message)
    } catch (err) {
      fail(err)
    } finally {
      setTestingSmbTarget(null)
    }
  }

  async function openSmbPath(
    slot: 'incoming' | 'video' | 'audio' | 'thumbnail',
    subpath: string,
  ) {
    setSmbBrowsing(true)
    setError(null)
    try {
      const target = slot === 'incoming' ? 'incoming' : 'archive'
      const res = await api.browseSmbStorage(buildSmbPayload(target, subpath))
      setSmbBrowseSlot(slot)
      setSmbBrowseData(res)
    } catch (err) {
      fail(err)
    } finally {
      setSmbBrowsing(false)
    }
  }

  async function handleCreateSmbSubfolder() {
    if (!smbBrowseSlot || !smbBrowseData || !newSmbFolderName.trim()) return
    try {
      const target = smbBrowseSlot === 'incoming' ? 'incoming' : 'archive'
      const payload = buildSmbPayload(target, smbBrowseData.current_path)
      await api.createSmbFolder({
        ...payload,
        parent_path: smbBrowseData.current_path,
        folder_name: newSmbFolderName.trim(),
      })
      setNewSmbFolderName('')
      await openSmbPath(smbBrowseSlot, smbBrowseData.current_path)
      notify('Created SMB folder.')
    } catch (err) {
      fail(err)
    }
  }

  function applySmbSelection(
    slot: 'incoming' | 'video' | 'audio' | 'thumbnail',
    subpath: string,
  ) {
    if (slot === 'incoming') {
      setIncomingType('smb')
      setIncomingSmbPath(subpath)
    } else if (slot === 'video') {
      setArchiveType('smb')
      setArchiveVideoSmbPath(subpath)
    } else if (slot === 'audio') {
      setArchiveType('smb')
      setArchiveAudioSmbPath(subpath)
    } else {
      setArchiveType('smb')
      setArchiveThumbSmbPath(subpath)
    }
    notify(`Selected ${slot} SMB subfolder: ${subpath || '(share root)'}. Click Save Storage Settings to apply.`)
  }

  function copyArchiveSmbToIncoming() {
    setIncomingSmbHost(archiveSmbHost)
    setIncomingSmbPort(archiveSmbPort)
    setIncomingSmbShare(archiveSmbShare)
    setIncomingSmbUsername(archiveSmbUsername)
    setIncomingSmbDomain(archiveSmbDomain)
    if (archiveSmbPassword) {
      setIncomingSmbPassword(archiveSmbPassword)
    }
    notify('Copied SMB server and credentials from Archive.')
  }

  async function handleSaveStoragePaths(e: FormEvent) {
    e.preventDefault()
    try {
      const payload: Record<string, string> = {
        incoming_storage_type: incomingType,
        archive_storage_type: archiveType,
        incoming_smb_host: incomingSmbHost.trim(),
        incoming_smb_port: incomingSmbPort.trim() || '445',
        incoming_smb_share: incomingSmbShare.trim(),
        incoming_smb_path: incomingSmbPath.trim(),
        incoming_smb_username: incomingSmbUsername.trim(),
        incoming_smb_domain: incomingSmbDomain.trim(),
        archive_smb_host: archiveSmbHost.trim(),
        archive_smb_port: archiveSmbPort.trim() || '445',
        archive_smb_share: archiveSmbShare.trim(),
        archive_smb_path: archiveSmbPath.trim(),
        archive_video_smb_path: archiveVideoSmbPath.trim(),
        archive_audio_smb_path: archiveAudioSmbPath.trim(),
        archive_thumbnail_smb_path: archiveThumbSmbPath.trim(),
        archive_smb_username: archiveSmbUsername.trim(),
        archive_smb_domain: archiveSmbDomain.trim(),
      }
      if (incomingType === 'local') {
        payload.incoming_dir = incomingDirInput.trim()
      }
      if (archiveType === 'local') {
        payload.archive_dir = archiveDirInput.trim()
        payload.archive_video_dir = archiveVideoDirInput.trim()
        payload.archive_audio_dir = archiveAudioDirInput.trim()
        payload.archive_thumbnail_dir = archiveThumbDirInput.trim()
      }
      if (incomingSmbPassword) {
        payload.incoming_smb_password = incomingSmbPassword
      }
      if (archiveSmbPassword) {
        payload.archive_smb_password = archiveSmbPassword
      }

      const updated = await api.updateAdminSettings(payload)
      applySettingsToState(updated)
      setIncomingSmbPassword('')
      setArchiveSmbPassword('')
      const rootsRes = await api.getStorageRoots()
      setStorageRoots(rootsRes.roots)
      setIncomingDirInput(
        rootsRes.incoming_dir ||
          (updated.incoming_storage_type === 'local' ? rootsRes.effective_incoming_dir : ''),
      )
      setArchiveDirInput(
        rootsRes.archive_dir ||
          (updated.archive_storage_type === 'local' ? rootsRes.effective_archive_dir : ''),
      )
      setArchiveVideoDirInput(rootsRes.archive_video_dir ?? updated.archive_video_dir ?? '')
      setArchiveAudioDirInput(rootsRes.archive_audio_dir ?? updated.archive_audio_dir ?? '')
      setArchiveThumbDirInput(rootsRes.archive_thumbnail_dir ?? updated.archive_thumbnail_dir ?? '')
      notify('Storage settings saved.')
    } catch (err) {
      fail(err)
    }
  }

  async function handleResetStorageDefaults() {
    try {
      const updated = await api.updateAdminSettings({
        incoming_storage_type: 'local',
        archive_storage_type: 'local',
        incoming_dir: '',
        archive_dir: '',
        archive_video_dir: '',
        archive_audio_dir: '',
        archive_thumbnail_dir: '',
      })
      applySettingsToState(updated)
      setIncomingDirInput(updated.effective_incoming_dir)
      setArchiveDirInput(updated.effective_archive_dir)
      setArchiveVideoDirInput('')
      setArchiveAudioDirInput('')
      setArchiveThumbDirInput('')
      notify('Reset Archive & Incoming folders to local container defaults.')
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
          Manage speakers &amp; titles, local/SMB storage folders, YouTube OAuth, Nucleus selectors,
          and users.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-stone-200 pb-2">
        {(
          [
            ['speakers', 'Speakers'],
            ['storage', 'Storage (Local & SMB)'],
            ['youtube', 'YouTube & Template'],
            ['nucleus', 'Nucleus & Selectors'],
            ['accounts', 'Users & Passwords'],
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
          <div className="rounded-lg border border-stone-200 bg-stone-50 px-3.5 py-2.5 text-xs text-stone-600">
            <strong>Title vs. Name:</strong> YouTube displays <em>Title + Name</em> (e.g.,{' '}
            <code>Pastor Kristy Harrison</code>), while Nucleus receives the plain <em>Name</em>{' '}
            only (<code>Kristy Harrison</code>). Leave Title blank for speakers without one.
          </div>

          <form onSubmit={handleAddSpeaker} className="grid grid-cols-1 gap-2 sm:grid-cols-12">
            <input
              type="text"
              value={newSpeakerTitle}
              onChange={(e) => setNewSpeakerTitle(e.target.value)}
              placeholder="Title (optional, e.g. Pastor)"
              className="rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none sm:col-span-3"
            />
            <input
              type="text"
              value={newSpeakerName}
              onChange={(e) => setNewSpeakerName(e.target.value)}
              placeholder="Plain speaker name (e.g. John Smith)"
              className="rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none sm:col-span-6"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-700 sm:col-span-3"
            >
              <Plus className="h-4 w-4" /> Add Speaker
            </button>
          </form>

          <div className="divide-y divide-stone-200 rounded-lg border border-stone-200">
            {speakers.map((spk) => (
              <div key={spk.id} className="px-4 py-2.5 text-sm">
                {editingSpeakerId === spk.id ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      value={editSpeakerTitle}
                      onChange={(e) => setEditSpeakerTitle(e.target.value)}
                      placeholder="Title (optional)"
                      className="w-36 rounded-lg border border-stone-300 px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                    />
                    <input
                      type="text"
                      value={editSpeakerName}
                      onChange={(e) => setEditSpeakerName(e.target.value)}
                      placeholder="Speaker name"
                      className="min-w-44 flex-1 rounded-lg border border-stone-300 px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => void handleSaveSpeakerEdit(spk)}
                      className="inline-flex items-center gap-1 rounded-md bg-amber-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-amber-700"
                    >
                      <Save className="h-3.5 w-3.5" /> Save
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingSpeakerId(null)}
                      className="inline-flex items-center gap-1 rounded-md border border-stone-300 px-2.5 py-1 text-xs font-medium text-stone-700 hover:bg-stone-50"
                    >
                      <X className="h-3.5 w-3.5" /> Cancel
                    </button>
                  </div>
                ) : (
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span
                        className={
                          spk.active ? 'font-medium text-stone-900' : 'text-stone-400 line-through'
                        }
                      >
                        {spk.display_name || spk.name}
                      </span>
                      {spk.title && (
                        <span className="ml-2 text-xs text-stone-500">
                          (Nucleus: <code>{spk.name}</code>)
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => startEditSpeaker(spk)}
                        className="inline-flex items-center gap-1 rounded-md border border-stone-300 px-2.5 py-1 text-xs font-medium text-stone-700 hover:bg-stone-50"
                      >
                        <Edit2 className="h-3.5 w-3.5" /> Edit
                      </button>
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
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'storage' && (
        <div className="space-y-5">
          <form
            onSubmit={handleSaveStoragePaths}
            className="space-y-6 rounded-xl border border-stone-200 bg-white p-5 shadow-xs"
          >
            <div className="flex items-start gap-3">
              <HardDrive className="mt-0.5 h-5 w-5 text-amber-600" />
              <div>
                <h2 className="text-sm font-bold text-stone-900">
                  Server Archive Storage (Video, Audio &amp; Thumbnail)
                </h2>
                <p className="text-xs text-stone-500">
                  Files uploaded from your computer are saved as{' '}
                  <code>&lt;Folder&gt;/YYYY/YYYY-MM-DD - Sermon Title.&lt;ext&gt;</code> in
                  separate Video, Audio, and optional Thumbnail folders.
                </p>
              </div>
            </div>

            {/* Primary Archive Storage Card */}
            <div className="space-y-4 rounded-xl border border-stone-200 bg-stone-50/70 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wide text-stone-700">
                  Archive Destination Type
                </h3>
                <div className="inline-flex rounded-lg bg-stone-200/70 p-0.5 text-xs font-medium">
                  <button
                    type="button"
                    onClick={() => setArchiveType('local')}
                    className={`rounded-md px-2.5 py-1 transition ${
                      archiveType === 'local'
                        ? 'bg-white text-stone-900 shadow-xs'
                        : 'text-stone-600 hover:text-stone-900'
                    }`}
                  >
                    Local / Mounted Pool
                  </button>
                  <button
                    type="button"
                    onClick={() => setArchiveType('smb')}
                    className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 transition ${
                      archiveType === 'smb'
                        ? 'bg-white text-stone-900 shadow-xs'
                        : 'text-stone-600 hover:text-stone-900'
                    }`}
                  >
                    <Network className="h-3 w-3" /> SMB Share
                  </button>
                </div>
              </div>

              {archiveType === 'local' ? (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-stone-700">
                      Video Archive Folder
                    </label>
                    <input
                      type="text"
                      value={archiveVideoDirInput}
                      onChange={(e) => setArchiveVideoDirInput(e.target.value)}
                      placeholder={
                        adminSettings?.effective_archive_dir || '/storage/main/sermons/video'
                      }
                      className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 font-mono text-xs focus:border-amber-500 focus:outline-none"
                    />
                    {adminSettings && (
                      <p className="mt-1 truncate text-[11px] text-stone-500">
                        Active: <code>{adminSettings.effective_archive_video_dir}</code>
                      </p>
                    )}
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-stone-700">
                      Audio Archive Folder
                    </label>
                    <input
                      type="text"
                      value={archiveAudioDirInput}
                      onChange={(e) => setArchiveAudioDirInput(e.target.value)}
                      placeholder={
                        adminSettings?.effective_archive_dir || '/storage/main/sermons/audio'
                      }
                      className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 font-mono text-xs focus:border-amber-500 focus:outline-none"
                    />
                    {adminSettings && (
                      <p className="mt-1 truncate text-[11px] text-stone-500">
                        Active: <code>{adminSettings.effective_archive_audio_dir}</code>
                      </p>
                    )}
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-stone-700">
                      Thumbnail Archive Folder (Optional)
                    </label>
                    <input
                      type="text"
                      value={archiveThumbDirInput}
                      onChange={(e) => setArchiveThumbDirInput(e.target.value)}
                      placeholder="Leave blank to keep thumbnails temporary"
                      className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 font-mono text-xs focus:border-amber-500 focus:outline-none"
                    />
                    <p className="mt-1 truncate text-[11px] text-stone-500">
                      {adminSettings?.effective_archive_thumbnail_dir ? (
                        <>
                          Active: <code>{adminSettings.effective_archive_thumbnail_dir}</code>
                        </>
                      ) : (
                        'Not archived (cleaned up after posting)'
                      )}
                    </p>
                  </div>
                </div>
              ) : (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-6">
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        SMB Server / IP *
                      </label>
                      <input
                        type="text"
                        value={archiveSmbHost}
                        onChange={(e) => setArchiveSmbHost(e.target.value)}
                        placeholder="192.168.32.104"
                        className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        Port
                      </label>
                      <input
                        type="text"
                        value={archiveSmbPort}
                        onChange={(e) => setArchiveSmbPort(e.target.value)}
                        placeholder="445"
                        className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                      />
                    </div>
                    <div className="sm:col-span-3">
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        Share Name *
                      </label>
                      <input
                        type="text"
                        value={archiveSmbShare}
                        onChange={(e) => setArchiveSmbShare(e.target.value)}
                        placeholder="e.g. Grace Cortland"
                        className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        Username
                      </label>
                      <input
                        type="text"
                        value={archiveSmbUsername}
                        onChange={(e) => setArchiveSmbUsername(e.target.value)}
                        placeholder="sermonuser"
                        className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        Password{' '}
                        {adminSettings?.has_archive_smb_password && (
                          <span className="text-emerald-700">(saved)</span>
                        )}
                      </label>
                      <input
                        type="password"
                        value={archiveSmbPassword}
                        onChange={(e) => setArchiveSmbPassword(e.target.value)}
                        placeholder={
                          adminSettings?.has_archive_smb_password ? 'Keep saved' : ''
                        }
                        className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        Domain
                      </label>
                      <input
                        type="text"
                        value={archiveSmbDomain}
                        onChange={(e) => setArchiveSmbDomain(e.target.value)}
                        placeholder="Optional"
                        className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={testingSmbTarget === 'archive'}
                      onClick={() => void handleTestSmb('archive')}
                      className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100 disabled:opacity-50"
                    >
                      {testingSmbTarget === 'archive' ? 'Testing...' : 'Test SMB Connection'}
                    </button>
                    <button
                      type="button"
                      disabled={smbBrowsing}
                      onClick={() =>
                        void openSmbPath('video', archiveVideoSmbPath || archiveSmbPath)
                      }
                      className="inline-flex items-center gap-1 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100 disabled:opacity-50"
                    >
                      <Folder className="h-3.5 w-3.5 text-emerald-600" /> Browse SMB Share
                    </button>
                  </div>

                  <div className="grid grid-cols-1 gap-3 border-t border-stone-200 pt-3 md:grid-cols-3">
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        Video Archive Subfolder
                      </label>
                      <div className="flex gap-1.5">
                        <input
                          type="text"
                          value={archiveVideoSmbPath}
                          onChange={(e) => setArchiveVideoSmbPath(e.target.value)}
                          placeholder="Worship (Music, Audio)/Online Sermon Video Downloads"
                          className="min-w-0 flex-1 rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 font-mono text-xs focus:border-amber-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          disabled={smbBrowsing}
                          onClick={() =>
                            void openSmbPath('video', archiveVideoSmbPath || archiveSmbPath)
                          }
                          className="shrink-0 rounded-lg border border-stone-300 bg-white px-2 py-1 text-[11px] font-semibold text-stone-700 hover:bg-stone-100"
                        >
                          Browse
                        </button>
                      </div>
                      {adminSettings && (
                        <p className="mt-1 truncate text-[11px] text-stone-500">
                          Active: <code>{adminSettings.effective_archive_video_dir}</code>
                        </p>
                      )}
                    </div>

                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        Audio Archive Subfolder
                      </label>
                      <div className="flex gap-1.5">
                        <input
                          type="text"
                          value={archiveAudioSmbPath}
                          onChange={(e) => setArchiveAudioSmbPath(e.target.value)}
                          placeholder="Worship (Music, Audio)/Online Sermon Audio Downloads"
                          className="min-w-0 flex-1 rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 font-mono text-xs focus:border-amber-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          disabled={smbBrowsing}
                          onClick={() =>
                            void openSmbPath('audio', archiveAudioSmbPath || archiveSmbPath)
                          }
                          className="shrink-0 rounded-lg border border-stone-300 bg-white px-2 py-1 text-[11px] font-semibold text-stone-700 hover:bg-stone-100"
                        >
                          Browse
                        </button>
                      </div>
                      {adminSettings && (
                        <p className="mt-1 truncate text-[11px] text-stone-500">
                          Active: <code>{adminSettings.effective_archive_audio_dir}</code>
                        </p>
                      )}
                    </div>

                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        Thumbnail Archive Subfolder (Optional)
                      </label>
                      <div className="flex gap-1.5">
                        <input
                          type="text"
                          value={archiveThumbSmbPath}
                          onChange={(e) => setArchiveThumbSmbPath(e.target.value)}
                          placeholder="Optional — leave blank if temporary"
                          className="min-w-0 flex-1 rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 font-mono text-xs focus:border-amber-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          disabled={smbBrowsing}
                          onClick={() =>
                            void openSmbPath('thumbnail', archiveThumbSmbPath || archiveSmbPath)
                          }
                          className="shrink-0 rounded-lg border border-stone-300 bg-white px-2 py-1 text-[11px] font-semibold text-stone-700 hover:bg-stone-100"
                        >
                          Browse
                        </button>
                      </div>
                      <p className="mt-1 truncate text-[11px] text-stone-500">
                        {adminSettings?.effective_archive_thumbnail_dir ? (
                          <>
                            Active: <code>{adminSettings.effective_archive_thumbnail_dir}</code>
                          </>
                        ) : (
                          'Not archived (cleaned up after posting)'
                        )}
                      </p>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Secondary Collapsible Server Incoming Folder */}
            <details className="rounded-xl border border-stone-200 bg-stone-50/50 p-4">
              <summary className="cursor-pointer text-xs font-bold text-stone-700">
                Optional: Server Incoming Folder (only needed if picking files already on the server)
              </summary>
              <div className="mt-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-stone-600">
                    Incoming Source Type
                  </span>
                  <div className="inline-flex rounded-lg bg-stone-200/70 p-0.5 text-xs font-medium">
                    <button
                      type="button"
                      onClick={() => setIncomingType('local')}
                      className={`rounded-md px-2.5 py-1 transition ${
                        incomingType === 'local'
                          ? 'bg-white text-stone-900 shadow-xs'
                          : 'text-stone-600 hover:text-stone-900'
                      }`}
                    >
                      Local / Mounted Pool
                    </button>
                    <button
                      type="button"
                      onClick={() => setIncomingType('smb')}
                      className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 transition ${
                        incomingType === 'smb'
                          ? 'bg-white text-stone-900 shadow-xs'
                          : 'text-stone-600 hover:text-stone-900'
                      }`}
                    >
                      <Network className="h-3 w-3" /> SMB Share
                    </button>
                  </div>
                </div>

                {incomingType === 'local' ? (
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-stone-700">
                      Local / Mounted Incoming Path
                    </label>
                    <input
                      type="text"
                      value={incomingDirInput}
                      onChange={(e) => setIncomingDirInput(e.target.value)}
                      placeholder="/storage/main/apps/sermon-poster/incoming"
                      className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 font-mono text-xs focus:border-amber-500 focus:outline-none"
                    />
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {archiveType === 'smb' && (
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <button
                          type="button"
                          onClick={copyArchiveSmbToIncoming}
                          className="inline-flex items-center gap-1 rounded-md border border-stone-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-stone-700 hover:bg-stone-100"
                        >
                          <Copy className="h-3 w-3" /> Copy SMB Server &amp; Credentials from
                          Archive
                        </button>
                        {adminSettings?.has_archive_smb_password &&
                          !adminSettings?.has_incoming_smb_password &&
                          !incomingSmbPassword && (
                            <span className="text-[11px] text-amber-700">
                              Re-enter password below to save for Incoming.
                            </span>
                          )}
                      </div>
                    )}
                    <div className="grid grid-cols-3 gap-2">
                      <div className="col-span-2">
                        <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                          SMB Server / IP *
                        </label>
                        <input
                          type="text"
                          value={incomingSmbHost}
                          onChange={(e) => setIncomingSmbHost(e.target.value)}
                          placeholder="192.168.1.50 or truenas.local"
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                          Port
                        </label>
                        <input
                          type="text"
                          value={incomingSmbPort}
                          onChange={(e) => setIncomingSmbPort(e.target.value)}
                          placeholder="445"
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        />
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                          Share Name *
                        </label>
                        <input
                          type="text"
                          value={incomingSmbShare}
                          onChange={(e) => setIncomingSmbShare(e.target.value)}
                          placeholder="media"
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                          Subfolder Path
                        </label>
                        <input
                          type="text"
                          value={incomingSmbPath}
                          onChange={(e) => setIncomingSmbPath(e.target.value)}
                          placeholder="sermons/incoming"
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 font-mono text-xs focus:border-amber-500 focus:outline-none"
                        />
                      </div>
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      <div>
                        <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                          Username
                        </label>
                        <input
                          type="text"
                          value={incomingSmbUsername}
                          onChange={(e) => setIncomingSmbUsername(e.target.value)}
                          placeholder="sermonuser"
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                          Password{' '}
                          {adminSettings?.has_incoming_smb_password && (
                            <span className="text-emerald-700">(saved)</span>
                          )}
                        </label>
                        <input
                          type="password"
                          value={incomingSmbPassword}
                          onChange={(e) => setIncomingSmbPassword(e.target.value)}
                          placeholder={
                            adminSettings?.has_incoming_smb_password ? 'Keep saved' : ''
                          }
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                          Domain
                        </label>
                        <input
                          type="text"
                          value={incomingSmbDomain}
                          onChange={(e) => setIncomingSmbDomain(e.target.value)}
                          placeholder="Optional"
                          className="w-full rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        />
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2 pt-1">
                      <button
                        type="button"
                        disabled={testingSmbTarget === 'incoming'}
                        onClick={() => void handleTestSmb('incoming')}
                        className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100 disabled:opacity-50"
                      >
                        {testingSmbTarget === 'incoming' ? 'Testing...' : 'Test SMB Connection'}
                      </button>
                      <button
                        type="button"
                        disabled={smbBrowsing}
                        onClick={() => void openSmbPath('incoming', incomingSmbPath)}
                        className="inline-flex items-center gap-1 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100 disabled:opacity-50"
                      >
                        <Folder className="h-3.5 w-3.5 text-amber-600" /> Browse SMB Folders
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </details>

            <div className="flex flex-wrap gap-2">
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-700"
              >
                <Save className="h-4 w-4" /> Save Storage Settings
              </button>
              <button
                type="button"
                onClick={() => void handleResetStorageDefaults()}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50"
              >
                Reset Local Defaults
              </button>
            </div>
          </form>

          {smbBrowseSlot && smbBrowseData && (
            <div className="space-y-3 rounded-xl border border-amber-200 bg-white p-5 shadow-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wide text-stone-700">
                  SMB Folder Browser (
                  {smbBrowseSlot === 'incoming' ? 'Incoming Share' : 'Archive Share'})
                </h3>
                <button
                  type="button"
                  onClick={() => setSmbBrowseSlot(null)}
                  className="inline-flex items-center gap-1 rounded-md border border-stone-300 px-2 py-1 text-xs text-stone-600 hover:bg-stone-100"
                >
                  <X className="h-3.5 w-3.5" /> Close Browser
                </button>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-stone-200 bg-stone-50 px-3 py-2">
                <div className="flex min-w-0 items-center gap-2">
                  {smbBrowseData.parent_path !== null && (
                    <button
                      type="button"
                      disabled={smbBrowsing}
                      onClick={() =>
                        void openSmbPath(smbBrowseSlot, smbBrowseData.parent_path ?? '')
                      }
                      className="inline-flex items-center gap-1 rounded-md border border-stone-300 bg-white px-2 py-1 text-xs font-medium text-stone-700 hover:bg-stone-100"
                    >
                      <ArrowUp className="h-3.5 w-3.5" /> Up
                    </button>
                  )}
                  <code className="truncate text-xs font-semibold text-stone-800">
                    {smbBrowseData.display_path || smbBrowseData.current_path || '/'}
                  </code>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {smbBrowseSlot === 'incoming' ? (
                    <button
                      type="button"
                      onClick={() => applySmbSelection('incoming', smbBrowseData.current_path)}
                      className="rounded-md border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                    >
                      Set Incoming
                    </button>
                  ) : (
                    <>
                      <button
                        type="button"
                        onClick={() => applySmbSelection('video', smbBrowseData.current_path)}
                        className="rounded-md border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                      >
                        Set Video
                      </button>
                      <button
                        type="button"
                        onClick={() => applySmbSelection('audio', smbBrowseData.current_path)}
                        className="rounded-md border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                      >
                        Set Audio
                      </button>
                      <button
                        type="button"
                        onClick={() => applySmbSelection('thumbnail', smbBrowseData.current_path)}
                        className="rounded-md border border-stone-300 bg-white px-2.5 py-1 text-xs font-semibold text-stone-800 hover:bg-stone-100"
                      >
                        Set Thumbnail
                      </button>
                    </>
                  )}
                </div>
              </div>

              <div className="flex gap-2">
                <input
                  type="text"
                  value={newSmbFolderName}
                  onChange={(e) => setNewSmbFolderName(e.target.value)}
                  placeholder="New folder name inside current SMB directory..."
                  className="flex-1 rounded-lg border border-stone-300 px-3 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                />
                <button
                  type="button"
                  disabled={!newSmbFolderName.trim() || smbBrowsing}
                  onClick={() => void handleCreateSmbSubfolder()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-stone-800 disabled:opacity-50"
                >
                  <FolderPlus className="h-3.5 w-3.5" /> Create SMB Folder
                </button>
              </div>

              <div className="max-h-60 divide-y divide-stone-200 overflow-y-auto rounded-lg border border-stone-200">
                {smbBrowseData.directories.length === 0 ? (
                  <p className="p-4 text-xs text-stone-500">No subfolders in this directory.</p>
                ) : (
                  smbBrowseData.directories.map((dir) => (
                    <div
                      key={dir.path}
                      className="flex items-center justify-between gap-2 px-3 py-2 text-xs hover:bg-stone-50"
                    >
                      <button
                        type="button"
                        onClick={() => void openSmbPath(smbBrowseSlot, dir.path)}
                        className="flex min-w-0 flex-1 items-center gap-2 text-left font-medium text-stone-800 hover:text-amber-700"
                      >
                        <Folder className="h-4 w-4 shrink-0 text-amber-600" />
                        <span className="truncate">{dir.name}</span>
                      </button>
                      <div className="flex shrink-0 gap-1.5">
                        {smbBrowseSlot === 'incoming' ? (
                          <button
                            type="button"
                            onClick={() => applySmbSelection('incoming', dir.path)}
                            className="rounded border border-stone-300 px-2 py-0.5 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
                          >
                            Set Incoming
                          </button>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => applySmbSelection('video', dir.path)}
                              className="rounded border border-stone-300 px-2 py-0.5 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
                            >
                              Set Video
                            </button>
                            <button
                              type="button"
                              onClick={() => applySmbSelection('audio', dir.path)}
                              className="rounded border border-stone-300 px-2 py-0.5 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
                            >
                              Set Audio
                            </button>
                            <button
                              type="button"
                              onClick={() => applySmbSelection('thumbnail', dir.path)}
                              className="rounded border border-stone-300 px-2 py-0.5 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
                            >
                              Set Thumbnail
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          <div className="space-y-3 rounded-xl border border-stone-200 bg-white p-5 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wide text-stone-600">
                Local Mounted Pools &amp; Folder Browser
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
                      onClick={() => {
                        setArchiveType('local')
                        setArchiveVideoDirInput(browseData.current_path)
                      }}
                      className="rounded-md border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                    >
                      Set Video
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setArchiveType('local')
                        setArchiveAudioDirInput(browseData.current_path)
                      }}
                      className="rounded-md border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                    >
                      Set Audio
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setArchiveType('local')
                        setArchiveThumbDirInput(browseData.current_path)
                      }}
                      className="rounded-md border border-stone-300 bg-white px-2.5 py-1 text-xs font-semibold text-stone-800 hover:bg-stone-100"
                    >
                      Set Thumbnail
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setIncomingType('local')
                        setIncomingDirInput(browseData.current_path)
                      }}
                      className="rounded-md border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                    >
                      Set Incoming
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
                        <div className="flex shrink-0 flex-wrap gap-1.5">
                          <button
                            type="button"
                            onClick={() => {
                              setArchiveType('local')
                              setArchiveVideoDirInput(dir.path)
                            }}
                            className="rounded border border-stone-300 px-2 py-0.5 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
                          >
                            Set Video
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setArchiveType('local')
                              setArchiveAudioDirInput(dir.path)
                            }}
                            className="rounded border border-stone-300 px-2 py-0.5 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
                          >
                            Set Audio
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setArchiveType('local')
                              setArchiveThumbDirInput(dir.path)
                            }}
                            className="rounded border border-stone-300 px-2 py-0.5 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
                          >
                            Set Thumbnail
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
              placeholder="Paste the full http://localhost/?... redirect URL (or just the code= value) here"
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

            <div className="space-y-3 rounded-lg border border-stone-200 bg-stone-50 p-4">
              <div>
                <h3 className="text-xs font-bold uppercase tracking-wide text-stone-700">
                  Nucleus Sermon Defaults
                </h3>
                <p className="text-xs text-stone-500">
                  Pre-filled on the Upload Sermon form for Nucleus creation wizard and media settings.
                </p>
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-stone-700">
                    Default Sermon Privacy
                  </label>
                  <select
                    value={nucleusDefaultPrivacy}
                    onChange={(e) => setNucleusDefaultPrivacy(e.target.value as NucleusPrivacy)}
                    className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="public">Public</option>
                    <option value="hidden">Hidden</option>
                    <option value="private">Private</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-stone-700">
                    Default Service Time
                  </label>
                  <input
                    type="time"
                    value={nucleusDefaultServiceTime}
                    onChange={(e) => setNucleusDefaultServiceTime(e.target.value)}
                    className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-stone-700">
                    Default Bible Version
                  </label>
                  <select
                    value={nucleusDefaultBibleVersion}
                    onChange={(e) => setNucleusDefaultBibleVersion(e.target.value)}
                    className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
                  >
                    {BIBLE_VERSIONS.map((v) => (
                      <option key={v.code} value={v.code}>
                        {v.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-stone-700">
                    Default Playlist Position
                  </label>
                  <select
                    value={nucleusDefaultPlaylistPosition}
                    onChange={(e) =>
                      setNucleusDefaultPlaylistPosition(e.target.value as PlaylistPosition)
                    }
                    className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="Add to Bottom">Add to Bottom</option>
                    <option value="Add to Top">Add to Top</option>
                  </select>
                </div>
              </div>
              <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-semibold text-stone-800">
                <input
                  type="checkbox"
                  checked={nucleusIncludeInPodcastDefault}
                  onChange={(e) => setNucleusIncludeInPodcastDefault(e.target.checked)}
                  className="h-4 w-4 rounded border-stone-300 text-amber-600 focus:ring-amber-500"
                />
                Enable &ldquo;Include in Podcast&rdquo; by default on Nucleus sermons
              </label>
            </div>

            <div className="space-y-3 rounded-lg border border-stone-200 bg-stone-50 p-4">
              <div>
                <h3 className="text-xs font-bold uppercase tracking-wide text-stone-700">
                  Screen Reading &amp; Local Vision AI Fallback (Optional)
                </h3>
                <p className="mt-1 rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs text-emerald-900">
                  <strong>Built-in DOM Screen Reader is always active:</strong> detects live
                  Nucleus screens dynamically and logs <code>[Screen Read]</code> + screenshots
                  whenever navigation doesn&rsquo;t go as planned.
                </p>
              </div>

              <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-semibold text-stone-800">
                <input
                  type="checkbox"
                  checked={aiVisionEnabled}
                  onChange={(e) => setAiVisionEnabled(e.target.checked)}
                  className="h-4 w-4 rounded border-stone-300 text-amber-600 focus:ring-amber-500"
                />
                Enable Self-Hosted Local Vision AI Fallback (Ollama / OpenAI-compatible) — only
                invoked if DOM navigation gets stuck on an unexpected or changed screen
              </label>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-stone-700">
                    AI Server Provider
                  </label>
                  <select
                    value={aiVisionProvider}
                    onChange={(e) => setAiVisionProvider(e.target.value as AiVisionProvider)}
                    className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="ollama">Ollama (Local Server)</option>
                    <option value="openai_compat">OpenAI-Compatible (vLLM / llama.cpp)</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-stone-700">
                    Server URL
                  </label>
                  <input
                    type="url"
                    value={aiVisionBaseUrl}
                    onChange={(e) => setAiVisionBaseUrl(e.target.value)}
                    placeholder="http://192.168.32.104:11434"
                    className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-stone-700">
                    Vision Model
                  </label>
                  <input
                    type="text"
                    value={aiVisionModel}
                    onChange={(e) => setAiVisionModel(e.target.value)}
                    placeholder="qwen2.5vl:7b"
                    className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-stone-700">
                    API Key (Optional){' '}
                    {adminSettings?.has_ai_vision_api_key && (
                      <span className="text-emerald-700">(saved)</span>
                    )}
                  </label>
                  <input
                    type="password"
                    value={aiVisionApiKey}
                    onChange={(e) => setAiVisionApiKey(e.target.value)}
                    placeholder={
                      adminSettings?.has_ai_vision_api_key
                        ? 'Leave blank to keep existing'
                        : 'Leave blank for Ollama'
                    }
                    className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  disabled={testingAiVision || !aiVisionBaseUrl.trim()}
                  onClick={() => void handleTestAiVision()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-stone-800 hover:bg-stone-100 disabled:opacity-50"
                >
                  {testingAiVision ? 'Testing Local AI...' : 'Test Local AI Connection'}
                </button>
                {aiVisionDiag && (
                  <span
                    className={`text-xs font-medium ${
                      aiVisionDiag.model_installed ? 'text-emerald-800' : 'text-amber-800'
                    }`}
                  >
                    {aiVisionDiag.message}
                    {aiVisionDiag.available_models.length > 0 &&
                      ` (Models: ${aiVisionDiag.available_models.join(', ')})`}
                  </span>
                )}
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
        <div className="space-y-5">
          <form
            onSubmit={handleCreateUser}
            className="space-y-4 rounded-xl border border-stone-200 bg-white p-5 shadow-xs"
          >
            <div className="flex items-center gap-2">
              <UserPlus className="h-4 w-4 text-amber-600" />
              <h2 className="text-sm font-bold text-stone-900">Add User Account</h2>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
              <div className="sm:col-span-4">
                <label className="mb-1 block text-xs font-semibold text-stone-700">Username</label>
                <input
                  type="text"
                  required
                  minLength={2}
                  pattern="^[a-zA-Z0-9._-]+$"
                  title="Letters, numbers, dots, underscores, or hyphens"
                  value={newUsername}
                  onChange={(e) => setNewUsername(e.target.value)}
                  placeholder="e.g. john.doe"
                  className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
                />
              </div>
              <div className="sm:col-span-3">
                <label className="mb-1 block text-xs font-semibold text-stone-700">Role</label>
                <select
                  value={newUserRole}
                  onChange={(e) => setNewUserRole(e.target.value as UserRole)}
                  className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
                >
                  <option value="volunteer">volunteer</option>
                  <option value="admin">admin</option>
                </select>
              </div>
              <div className="sm:col-span-3">
                <label className="mb-1 block text-xs font-semibold text-stone-700">
                  Password (min 6)
                </label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={newUserPassword}
                  onChange={(e) => setNewUserPassword(e.target.value)}
                  className="w-full rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
                />
              </div>
              <div className="flex items-end sm:col-span-2">
                <button
                  type="submit"
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-700"
                >
                  <Plus className="h-4 w-4" /> Add User
                </button>
              </div>
            </div>
          </form>

          <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-xs space-y-3">
            <div className="flex items-center gap-2">
              <Users className="h-4 w-4 text-stone-700" />
              <h2 className="text-sm font-bold text-stone-900">Existing Users</h2>
            </div>

            <div className="divide-y divide-stone-200 rounded-lg border border-stone-200">
              {users.map((u) => {
                const isSelf = u.id === currentUser.id
                return (
                  <div key={u.id} className="space-y-2 px-4 py-3 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-stone-900">{u.username}</span>
                        {isSelf && (
                          <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
                            you
                          </span>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          value={u.role}
                          disabled={isSelf}
                          title={isSelf ? 'You cannot change your own role' : 'Change role'}
                          onChange={(e) => void handleChangeUserRole(u, e.target.value as UserRole)}
                          className="rounded-md border border-stone-300 bg-white px-2.5 py-1 text-xs font-medium text-stone-700 disabled:bg-stone-100 disabled:text-stone-400"
                        >
                          <option value="volunteer">volunteer</option>
                          <option value="admin">admin</option>
                        </select>

                        <button
                          type="button"
                          onClick={() => {
                            if (resetPasswordUserId === u.id) {
                              setResetPasswordUserId(null)
                              setResetPasswordValue('')
                            } else {
                              setResetPasswordUserId(u.id)
                              setResetPasswordValue('')
                            }
                          }}
                          className="inline-flex items-center gap-1 rounded-md border border-stone-300 px-2.5 py-1 text-xs font-medium text-stone-700 hover:bg-stone-50"
                        >
                          <KeyRound className="h-3.5 w-3.5" /> Reset Password
                        </button>

                        <button
                          type="button"
                          disabled={isSelf}
                          title={isSelf ? 'You cannot delete your own account' : 'Delete user'}
                          onClick={() => void handleDeleteUser(u)}
                          className="rounded-md p-1.5 text-red-600 hover:bg-red-50 disabled:cursor-not-allowed disabled:text-stone-300 disabled:hover:bg-transparent"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>

                    {resetPasswordUserId === u.id && (
                      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-stone-200 bg-stone-50 p-2.5">
                        <input
                          type="password"
                          minLength={6}
                          value={resetPasswordValue}
                          onChange={(e) => setResetPasswordValue(e.target.value)}
                          placeholder="New password (min 6 characters)"
                          className="min-w-48 flex-1 rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs focus:border-amber-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          disabled={resetPasswordValue.length < 6}
                          onClick={() => void handleResetUserPassword(u)}
                          className="inline-flex items-center gap-1 rounded-md bg-stone-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-stone-800 disabled:opacity-50"
                        >
                          <Save className="h-3.5 w-3.5" /> Save Password
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setResetPasswordUserId(null)
                            setResetPasswordValue('')
                          }}
                          className="rounded-md border border-stone-300 bg-white px-2.5 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-100"
                        >
                          Cancel
                        </button>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
