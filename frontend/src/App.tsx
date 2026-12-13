import { useEffect, useState } from 'react'
import { Church, History, LogOut, Settings, Upload } from 'lucide-react'
import { api } from './api'
import { AdminSettingsPage } from './pages/AdminSettingsPage'
import { HistoryPage } from './pages/HistoryPage'
import { LoginPage } from './pages/LoginPage'
import { UploadSermonPage } from './pages/UploadSermonPage'
import type { User } from './types'

type PageRoute = 'upload' | 'history' | 'settings'

function routeFromPath(pathname: string): PageRoute {
  if (pathname.startsWith('/history')) return 'history'
  if (pathname.startsWith('/settings')) return 'settings'
  return 'upload'
}

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [checkingAuth, setCheckingAuth] = useState(true)
  const [route, setRoute] = useState<PageRoute>(() => routeFromPath(window.location.pathname))

  useEffect(() => {
    void (async () => {
      try {
        setUser(await api.me())
      } catch {
        setUser(null)
      } finally {
        setCheckingAuth(false)
      }
    })()

    const onPopState = () => setRoute(routeFromPath(window.location.pathname))
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  function navigate(next: PageRoute) {
    setRoute(next)
    const path = next === 'upload' ? '/' : `/${next}`
    if (window.location.pathname !== path) {
      window.history.pushState({}, '', path)
    }
  }

  async function handleLogout() {
    await api.logout()
    setUser(null)
    navigate('upload')
  }

  if (checkingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-stone-50 text-sm text-stone-500">
        Loading GCF Sermon Poster...
      </div>
    )
  }

  if (!user) {
    return <LoginPage onLoggedIn={(u) => setUser(u)} />
  }

  const effectiveRoute: PageRoute =
    route === 'settings' && user.role !== 'admin' ? 'upload' : route

  return (
    <div className="min-h-screen bg-stone-50">
      <header className="border-b border-stone-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-600 text-white">
              <Church className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-bold text-stone-900">GCF Sermon Poster</p>
              <p className="text-[11px] text-stone-500">YouTube · Nucleus · TrueNAS Archive</p>
            </div>
          </div>

          <nav className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => navigate('upload')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                effectiveRoute === 'upload'
                  ? 'bg-stone-900 text-white'
                  : 'text-stone-700 hover:bg-stone-100'
              }`}
            >
              <Upload className="h-3.5 w-3.5" />
              Upload Sermon
            </button>
            <button
              type="button"
              onClick={() => navigate('history')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                effectiveRoute === 'history'
                  ? 'bg-stone-900 text-white'
                  : 'text-stone-700 hover:bg-stone-100'
              }`}
            >
              <History className="h-3.5 w-3.5" />
              History
            </button>
            {user.role === 'admin' && (
              <button
                type="button"
                onClick={() => navigate('settings')}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  effectiveRoute === 'settings'
                    ? 'bg-stone-900 text-white'
                    : 'text-stone-700 hover:bg-stone-100'
                }`}
              >
                <Settings className="h-3.5 w-3.5" />
                Admin Settings
              </button>
            )}
          </nav>

          <div className="flex items-center gap-2.5">
            <span className="rounded-full bg-stone-100 px-2.5 py-1 text-xs font-medium text-stone-700">
              {user.username} ({user.role})
            </span>
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="inline-flex items-center gap-1 rounded-lg border border-stone-300 px-2.5 py-1 text-xs font-medium text-stone-700 hover:bg-stone-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6">
        {effectiveRoute === 'upload' && <UploadSermonPage />}
        {effectiveRoute === 'history' && <HistoryPage />}
        {effectiveRoute === 'settings' && user.role === 'admin' && (
          <AdminSettingsPage currentUser={user} />
        )}
      </main>
    </div>
  )
}
