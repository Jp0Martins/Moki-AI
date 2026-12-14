import { Component, StrictMode, useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClientProvider, useQuery } from '@tanstack/react-query'
import { MotionConfig, AnimatePresence, LazyMotion } from 'motion/react'
import * as m from 'motion/react-m'
import { CircleAlert, RotateCcw, X } from 'lucide-react'
import '@fontsource-variable/geist'
import '@fontsource-variable/geist-mono'
import './styles/base.css'
import './styles/shell.css'
import './styles/pages.css'
import './styles/chat.css'
import './styles/web.css'
import './styles/intel.css'
import './styles/splash.css'
import { authEvent, base, client, endpoint, exchangeToken, message, projectPath, refresh, request } from './api'
import { AppContext, useMedia, usePreference, type Modal, type Theme } from './context'
import { active, hashOf, parseHash, status, type Route, type State, type Workspace } from './model'
import { Button, IconButton, Loading, Logo, Moki } from './components/ui'
import { Shell } from './components/Shell'
import { Dialogs } from './components/Dialogs'
import { Splash, splashEnabled } from './components/Splash'

const login = exchangeToken().then(() => true, () => false)
const motionFeatures = () => import('./motion').then(module => module.default)

function Access({ error, locked }: { error?: string; locked?: boolean }) {
  const container = location.port === '8766'
  return <main className="access">
    <div>
      <Logo/>
      {!error && !locked ? <Loading>Abrindo seu espaço…</Loading> :
        <>
          <Moki pose="search" mood="confused"/>
          <h1>{locked ? 'Abra o Moki pelo ' + (container ? 'Docker' : 'Mac') : 'Vamos reconectar?'}</h1>
          <p>{locked ? 'O acesso local precisa de uma sessão válida. No Terminal, execute o comando para abrir uma nova janela autenticada.' : error}</p>
          <pre>cd ~/Desktop/Moki{'\n'}{container ? './scripts/compose.sh abrir' : './scripts/iniciar.sh'}</pre>
          <Button icon={RotateCcw} onClick={() => window.location.reload()}>Tentar novamente</Button>
        </>}
    </div>
  </main>
}

class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    return this.state.failed
      ? <Access error="O painel encontrou um erro. Recarregue para buscar o estado salvo pelo Moki."/>
      : this.props.children
  }
}

function Session() {
  const [session, setSession] = useState<'opening' | 'ok' | 'locked'>('opening')
  useEffect(() => {
    let live = true
    const end = () => {
      live = false
      history.replaceState(null, '', base)
      client.clear()
      setSession('locked')
    }
    window.addEventListener(authEvent, end)
    void login.then(accepted => {
      if (!live) return
      if (accepted) setSession('ok')
      else end()
    })
    return () => {
      live = false
      window.removeEventListener(authEvent, end)
    }
  }, [])
  if (session !== 'ok') return <Access locked={session === 'locked'} />
  return <Controller/>
}

type Toast = { id: number; text: string; isError?: boolean }

function Controller() {
  const [route, setRoute] = useState<Route>(parseHash)
  const [modal, show] = useState<Modal | null>(null)
  const [toast, setToast] = useState<Toast | null>(null)
  const [theme, setTheme] = usePreference<Theme>('theme', ['light', 'dark', 'system'], 'dark')
  const reduceMotion = useMedia('(prefers-reduced-motion: reduce)')
  const prefersDark = useMedia('(prefers-color-scheme: dark)')
  const dark = theme === 'dark' || (theme === 'system' && prefersDark)
  const small = useMedia('(max-width: 1120px)')
  const [largeChat, setLargeChat] = usePreference('chat', ['open', 'closed'] as const, 'open')
  const [overlayChat, setOverlayChat] = useState(false)
  const [events, setEvents] = useState(false)
  const query = useQuery({
    queryKey: ['moki', 'state'],
    queryFn: ({ signal }) => request<State>('/state', { signal }),
    refetchInterval: events ? 20_000 : 4_000,
  })
  const workspaceQuery = useQuery({
    queryKey: ['moki', 'workspace', route.pid],
    enabled: Boolean(route.pid && query.data),
    queryFn: ({ signal }) => request<Workspace>(projectPath(route.pid!), { signal }),
    refetchInterval: q => q.state.data?.operations.some(active) ? 2000 : events ? 20_000 : 5000,
  })
  const workspace = route.pid && workspaceQuery.data?.project.id === route.pid ? workspaceQuery.data : undefined
  const mounted = Boolean(query.data)
  const online = !query.isError && !workspaceQuery.isError
  const hasChat = !!workspace && (small ? overlayChat : largeChat === 'open')
  const chat = useCallback((open: boolean) => {
    if (small) setOverlayChat(open)
    else setLargeChat(open ? 'open' : 'closed')
  }, [small, setLargeChat])
  const go = useCallback((next: Route) => {
    const hash = hashOf(next)
    show(null)
    setOverlayChat(false)
    if (location.hash !== hash) history.pushState(null, '', hash)
    setRoute(next)
  }, [])
  const notify = useCallback((text: string, isError?: boolean) => setToast({ text, isError, id: Date.now() }), [])

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#151715' : '#f3f3ee')
  }, [dark])

  useEffect(() => {
    if (!mounted || !window.EventSource) return
    const stream = new EventSource(endpoint + '/events')
    let timer = 0
    stream.onopen = () => setEvents(true)
    stream.onerror = () => setEvents(false)
    stream.onmessage = e => {
      if (e.data !== 'refresh' || timer) return
      timer = window.setTimeout(() => { timer = 0; void refresh() }, 160)
    }
    return () => { stream.close(); clearTimeout(timer) }
  }, [mounted])

  useEffect(() => {
    const nav = () => { show(null); setOverlayChat(false); setRoute(parseHash()) }
    const verifyPage = (e: PageTransitionEvent) => { if (e.persisted) location.reload() }
    window.addEventListener('hashchange', nav)
    window.addEventListener('pageshow', verifyPage)
    return () => {
      window.removeEventListener('hashchange', nav)
      window.removeEventListener('pageshow', verifyPage)
    }
  }, [])

  useEffect(() => {
    if (!toast) return
    const handle = window.setTimeout(() => setToast(null), toast.isError ? 6500 : 3700)
    return () => clearTimeout(handle)
  }, [toast])

  useEffect(() => {
    const shortcut = (e: KeyboardEvent) => {
      if (e.isComposing || e.altKey || document.querySelector('dialog[open]')) return
      const key = e.key.toLowerCase()
      const mod = e.metaKey || e.ctrlKey
      if (mod && key === 'k') { e.preventDefault(); show({ type: 'command' }) }
      if (mod && key === 'j' && workspace) { e.preventDefault(); chat(!hasChat) }
      if (mod && key === 'b') { e.preventDefault(); window.dispatchEvent(new Event('moki:sidebar')) }
      if ((e.target as Element)?.closest('input,textarea,select,[contenteditable]') || mod) return
      if (key === '?') { e.preventDefault(); show({ type: 'help' }) }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [workspace, chat, hasChat])

  const previous = useRef(new Map<string, string>())
  useEffect(() => {
    const ops = workspace?.operations || []
    for (const op of ops) {
      if (previous.current.has(op.id) && previous.current.get(op.id) !== op.status && ['failed', 'completed'].includes(op.status)) {
        const title = op.status === 'failed' ? 'Falha na operação' : 'Operação ' + status[op.status].toLowerCase()
        notify(title + ' · ' + op.id.slice(0, 8), op.status === 'failed')
      }
    }
    previous.current = new Map(ops.map(op => [op.id, op.status]))
  }, [workspace?.operations, notify])

  if (!query.data) return <Access error={query.error ? message(query.error) : undefined}/>
  return <AppContext.Provider value={{
    state: query.data, workspace, route, go, show, notify, chat, hasChat, theme, setTheme, dark, online,
  }}>
    <Shell error={workspaceQuery.error ? message(workspaceQuery.error) : ''} small={small}/>
    {modal && <Dialogs key={modal.type} modal={modal}/>}
    <LazyMotion features={motionFeatures} strict><AnimatePresence>
      {toast && <m.div key={toast.id} role={toast.isError ? 'alert' : 'status'} className={`toast ${toast.isError ? 'error' : ''}`}
        transition={{ duration: reduceMotion ? 0 : .15 }} initial={reduceMotion ? false : { y: 10, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 8, opacity: 0 }}>
        {toast.isError ? <CircleAlert/> : <Moki pose="happy" mood="happy"/>}<span>{toast.text}</span>
        <IconButton small title="Dispensar" icon={X} onClick={() => setToast(null)}/>
      </m.div>}
    </AnimatePresence></LazyMotion>
  </AppContext.Provider>
}

/** A abertura cobre o carregamento do painel, que segue por baixo. */
function Boot() {
  const [splash, setSplash] = useState(splashEnabled)
  const done = useCallback(() => setSplash(false), [])
  return <>
    <div inert={splash || undefined} style={{ display: 'contents' }}><Session/></div>
    {splash && <Splash onDone={done}/>}
  </>
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ErrorBoundary>
      <QueryClientProvider client={client}>
        <MotionConfig reducedMotion="user"><Boot/></MotionConfig>
      </QueryClientProvider>
    </ErrorBoundary>
  </StrictMode>,
)

