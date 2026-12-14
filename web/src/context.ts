import { createContext, useContext, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import type { Finding, Operation, Project, Route, State, Tab, TextRange, Workspace } from './model'
import type { WebSeed } from './web'
import { message, projectPath } from './api'

export type Modal =
  | { type: 'project'; project?: Project; template?: number }
  | { type: 'archive'; project: Project }
  | { type: 'command' | 'help' | 'logout' | 'emergency' | 'memory' | 'upload' | 'relation' | 'report' | 'history' | 'hygiene' }
  | { type: 'mission'; project?: string }
  | { type: 'web'; seed?: WebSeed }
  | { type: 'web-source'; operation: string; id: string }
  | { type: 'operation'; kind?: Exclude<Operation['kind'], 'web'>; doc?: string; goal?: string; basedOn?: Operation }
  | { type: 'finding'; doc?: string; kind?: Finding['classification'] }
  | { type: 'file'; id: string; range?: TextRange }
  | { type: 'evidence' | 'remove-memory' | 'cancel'; id: string }

export type Theme = 'dark' | 'light' | 'system'
export type AppContextValues = {
  state: State
  workspace?: Workspace
  route: Route
  go: (route: Route) => void
  show: (modal: Modal | null) => void
  notify: (text: string, isError?: boolean) => void
  chat: (open: boolean) => void
  hasChat: boolean
  theme: Theme
  setTheme: (theme: Theme) => void
  dark: boolean
  online: boolean
}
export const AppContext = createContext<AppContextValues | null>(null)
export function useApp() {
  const app = useContext(AppContext)
  if (!app) throw new Error('O contexto do Moki foi interrompido.')
  return app
}
export function useProject() {
  const { workspace, route, go, state, ...rest } = useApp()
  if (!workspace || !route.pid || route.pid !== workspace.project.id) throw new Error('Projeto não disponível.')
  const { project } = workspace
  const tab = (page: Tab, item?: string) => go({ pid: project.id, page, item })
  return {
    workspace, project, state, route, tab, go, path: projectPath(project.id),
    locked: project.archived || !rest.online,
    stopped: project.archived || !rest.online || state.emergency,
    ...rest,
  }
}

export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const running = useRef(false)
  async function run(action: () => Promise<void>) {
    if (running.current) return
    running.current = true
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
      running.current = false
    }
  }
  return { run, busy, error, setError }
}

export function useMedia(query: string) {
  return useSyncExternalStore(
    callback => {
      const mq = window.matchMedia(query)
      mq.addEventListener('change', callback)
      return () => mq.removeEventListener('change', callback)
    },
    () => window.matchMedia(query).matches,
  )
}

export function usePreference<T extends string>(name: string, options: readonly T[], fallback: T) {
  const key = 'moki.ui.' + name
  const [value, set] = useState<T>(() => {
    try {
      const stored = localStorage.getItem(key)
      return options.find(x => x === stored) ?? fallback
    } catch { return fallback }
  })
  useEffect(() => {
    try { localStorage.setItem(key, value) } catch { /* Preferência válida na sessão. */ }
  }, [key, value])
  return [value, set] as const
}

