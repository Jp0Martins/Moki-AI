import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Group, Panel, Separator } from 'react-resizable-panels'
import {
  Activity, Archive, ArrowLeft, ChevronDown, ChevronRight, ChevronUp, CirclePause, CirclePlay,
  FileChartColumn, Files, FolderKanban, FolderOpen, Gauge, GitFork, House, Keyboard, LayoutDashboard, LibraryBig,
  Menu, MessagesSquare, Moon, NotebookTabs, PanelLeftClose, PanelLeftOpen, PanelRightClose,
  Plus, Puzzle, Radar, Radio, RefreshCw, Search, Settings2, SquareStack, Sun, Waypoints, X, type LucideIcon,
} from 'lucide-react'
import { refresh } from '../api'
import type { LibraryMemory } from '../views/Library'
import { useApp, useMedia, usePreference, useProject } from '../context'
import { active, date, labels, tabs, usd, type Page, type Tab } from '../model'
import { Button, Dialog, Empty, IconButton, Key, Loading, Logo, Mark } from './ui'
import { Home } from '../views/Home'
import { Preferences, Tools, Usage } from '../views/Platform'
import { ContextView, Overview } from '../views/Overview'
import { Operations } from '../views/Operations'
import { Evidence } from '../views/Evidence'
import { FilesView } from '../views/Files'
import { Reports } from '../views/Reports'
import { Chat, ChatProvider } from './Chat'

const Library = lazy(() => import('../views/Library'))
const Graph = lazy(() => import('../views/Graph'))
const IntelPage = lazy(() => import('../views/Intel').then(m => ({ default: m.IntelPage })))
const ProjectIntel = lazy(() => import('../views/Intel').then(m => ({ default: m.ProjectIntel })))
export const pageIcons: Record<Page | Tab, LucideIcon> = {
  home: House, intel: Radar, tools: Puzzle, usage: Gauge, preferences: Settings2,
  overview: LayoutDashboard, operations: Waypoints, library: LibraryBig, evidence: SquareStack, graph: GitFork,
  files: Files, reports: FileChartColumn, context: NotebookTabs,
}

function Sidebar({ close, mobile }: { close: () => void; mobile: boolean }) {
  const { state, go, route, show, online } = useApp()
  const [archive, setArchive] = useState(false)
  const visible = state.projects.filter(p => Boolean(p.archived) === archive)
  const nav = (page: Page) => {
    const Icon = pageIcons[page]
    return <button key={page} className="nav-item" aria-current={page === route.page && !route.pid ? 'page' : undefined}
      onClick={() => { go({ page }); if (mobile) close() }}><Icon/>{labels[page]}</button>
  }
  const { limit, spent, reserved } = state.budget
  return <aside className="sidebar" aria-label="Navegação principal">
    <div className="side-logo">
      <button title="Voltar ao início" aria-label="Moki, início" onClick={() => { go({ page: 'home' }); if (mobile) close() }}><Logo/></button>
      <IconButton title={mobile ? 'Fechar menu' : 'Recolher barra lateral (⌘ B)'} icon={mobile ? X : PanelLeftClose} onClick={close}/>
    </div>
    <nav className="nav-stack" aria-label="Espaço de trabalho">
      {nav('home')}{nav('intel')}{nav('tools')}{nav('usage')}
    </nav>
    <div className="projects-nav">
      <div className="nav-heading">
        <span>{archive ? 'Arquivados' : 'Projetos'}</span>
        <div>
          <IconButton small icon={archive ? FolderOpen : Archive} aria-pressed={archive} title={archive ? 'Ver projetos ativos' : 'Ver projetos arquivados'} onClick={() => setArchive(x => !x)}/>
          <IconButton small icon={Plus} title="Novo projeto" disabled={!online} onClick={() => { if (mobile) close(); show({ type: 'project' }) }}/>
        </div>
      </div>
      <div className="project-list scroll">
        {visible.map(p => <button key={p.id} className="nav-item" aria-current={route.pid === p.id ? 'page' : undefined}
          onClick={() => { go({ pid: p.id, page: 'overview' }); if (mobile) close() }} title={p.name}>
          <Mark project={p}/><span className="truncate">{p.name}</span>
        </button>)}
        {!visible.length && (archive
          ? <p className="quiet-empty">Sem projetos arquivados.</p>
          : <button className="new-project" disabled={!online} onClick={() => { if (mobile) close(); show({ type: 'project' }) }}><Plus/>Novo projeto</button>)}
      </div>
    </div>
    <footer>
      <button className="budget-mini" onClick={() => { go({ page: 'usage' }); if (mobile) close() }}>
        <span>Orçamento de IA <ChevronRight/></span>
        <strong>{usd(spent + reserved)} <small>/ {usd(limit)}</small></strong>
        <progress value={Math.max(0, spent + reserved)} max={limit || 1}/>
      </button>
      <div className="nav-stack">
        {nav('preferences')}
        <button className="nav-item" onClick={() => { if (mobile) close(); show({ type: 'help' }) }}>
          <Keyboard/>Atalhos<Key>?</Key>
        </button>
      </div>
    </footer>
  </aside>
}

function Topbar({ toggle, mobile, collapsed }: { toggle: () => void; mobile: boolean; collapsed: boolean }) {
  const { state, route, go, show, workspace, chat, hasChat, dark, setTheme, online } = useApp()
  return <header className="topbar">
    <div className="crumbs">
      {(mobile || collapsed) && <IconButton icon={mobile ? Menu : PanelLeftOpen} onClick={toggle} title={mobile ? 'Abrir menu' : 'Abrir barra lateral (⌘ B)'}/>}
      {!mobile && <button className="root-link" onClick={() => go({ page: 'home' })}><Radio/>Mission Control</button>}
      {!mobile && (workspace || route.page !== 'home') && <ChevronRight/>}
      {workspace
        ? <button title={workspace.project.name} className="project-crumb" onClick={() => go({ pid: workspace.project.id, page: 'overview' })}>
          <Mark project={workspace.project}/><span className="truncate">{workspace.project.name}</span>
        </button>
        : mobile && route.page === 'home' ? <Logo/> : route.page !== 'home' && <span className="truncate">{labels[route.page]}</span>}
    </div>
    <button className="quick-search" aria-label="Buscar ou executar… ⌘ K" title="Buscar ou executar comando (⌘ K)" onClick={() => show({ type: 'command' })}>
      <Search/><span>Buscar ou executar…</span><Key>⌘ K</Key>
    </button>
    <div className="top-actions">
      <IconButton title={dark ? 'Usar tema claro' : 'Usar tema escuro'} icon={dark ? Sun : Moon} onClick={() => setTheme(dark ? 'light' : 'dark')} className="theme-toggle"/>
      <IconButton title={state.emergency ? 'Liberar execução' : 'Pausa de emergência'} icon={state.emergency ? CirclePlay : CirclePause}
        disabled={!online} className={state.emergency ? 'urgent' : ''} onClick={() => show({ type: 'emergency' })}/>
      {workspace && <button className="chat-toggle" aria-pressed={hasChat} title="Alternar conversa (⌘ J)" onClick={() => chat(!hasChat)}
        aria-label={hasChat ? 'Fechar conversa com o Moki' : 'Conversar com o Moki'}>
        {hasChat ? <PanelRightClose/> : <MessagesSquare/>}<span>Moki</span>
      </button>}
    </div>
  </header>
}

function WorkspaceTabs() {
  const { route, tab, workspace } = useProject()
  const nav = useRef<HTMLElement>(null)
  useEffect(() => {
    nav.current?.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [route.page])
  return <nav aria-label="Seções do projeto" className="tabs" ref={nav}>
    {tabs.map(t => {
      const Icon = pageIcons[t]
      return <button key={t} onClick={() => tab(t)} aria-current={route.page === t ? 'page' : undefined}>
        <Icon/>{labels[t]}{(t === 'operations' && workspace.operations.some(active) || t === 'intel' && workspace.operations.some(op => op.kind === 'intel' && active(op))) && <i className="live-dot"/>}
      </button>
    })}
  </nav>
}

function ProjectPage({ library }: { library: LibraryMemory }) {
  const { route } = useProject()
  switch (route.page) {
    case 'intel': return <Suspense fallback={<Loading/>}><ProjectIntel/></Suspense>
    case 'operations': return <Operations fromLibrary={!!route.item && library.current.operation === route.item}/>
    case 'library': return <Suspense fallback={<Loading/>}><Library memory={library}/></Suspense>
    case 'evidence': return <Evidence/>
    case 'files': return <FilesView/>
    case 'reports': return <Reports/>
    case 'graph': return <Suspense fallback={<Loading/>}><Graph/></Suspense>
    case 'context': return <ContextView/>
    default: return <Overview/>
  }
}

function GlobalPage() {
  const { route } = useApp()
  switch (route.page) {
    case 'intel': return <Suspense fallback={<Loading/>}><IntelPage/></Suspense>
    case 'tools': return <Tools/>
    case 'usage': return <Usage/>
    case 'preferences': return <Preferences/>
    default: return <Home/>
  }
}

export function ActivityList({ limit }: { limit?: number }) {
  const { workspace } = useProject()
  const items = workspace.activity.slice(0, limit)
  return items.length ? <ol className="activity-list">
    {items.map(row => <li key={row.id}><time dateTime={row.created_at} title={date(row.created_at, true)}>{date(row.created_at)}</time>
      <span className="event-name">{row.event.replace(/[_.]/g, ' ')}</span>
      <span>{row.detail}</span></li>)}
  </ol> : <p className="muted">As ações do projeto serão registradas aqui.</p>
}

function StatusBar({ expanded, setExpanded }: { expanded: boolean; setExpanded: (x: boolean) => void }) {
  const { workspace, state, online, go, show } = useApp()
  const running = workspace?.operations.filter(active).length ?? 0
  return <footer className="status-bar">
    {workspace && <button aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
      <Activity/>Atividade{running > 0 && <span className="running-num">{running}</span>}{expanded ? <ChevronDown/> : <ChevronUp/>}
    </button>}
    <span className={'connection' + (!online ? ' offline' : state.emergency ? ' paused' : '')}>
      <i/>{!online ? 'Sem conexão' : state.emergency ? 'Execução suspensa' : 'Conexão local'}
    </span>
    {running > 0 && workspace && <button className="status-operations" onClick={() => go({ pid: workspace.project.id, page: 'operations' })}>
      {running === 1 ? '1 operação ativa' : running + ' operações ativas'}
    </button>}
    <span className="fill"/>
    <button className="status-budget" onClick={() => go({ page: 'usage' })}>{usd(state.budget.spent + state.budget.reserved)} / {usd(state.budget.limit)}</button>
    <button className="motto" onClick={() => show({ type: 'help' })}>Stay curious<span>.</span></button>
  </footer>
}

function Canvas({ error, expanded }: { error: string; expanded: boolean }) {
  const { state, route, workspace, go, show, online } = useApp()
  // O ChatProvider pai tem a chave do projeto. Nenhum termo vai para a URL ou o armazenamento local.
  const library = useRef<LibraryMemory['current']>({})
  useEffect(() => {
    if (route.page !== 'operations' || route.item !== library.current.operation) library.current.operation = undefined
  }, [route])
  return <div className="canvas">
    {state.emergency && <div className="banner warning"><CirclePause/>Execução suspensa em todos os projetos.
      <Button small onClick={() => show({ type: 'emergency' })} disabled={!online}>Liberar execução</Button>
    </div>}
    {!online && <div className="banner warning">Dados possivelmente desatualizados.
      <Button small icon={RefreshCw} onClick={() => void refresh()}>Reconectar</Button>
    </div>}
    {workspace?.project.archived && <div className="banner"><Archive/>Projeto arquivado. Acesso somente para leitura.
      <Button small onClick={() => show({ type: 'archive', project: workspace.project })} disabled={!online}>Restaurar</Button>
    </div>}
    {workspace && <WorkspaceTabs/>}
    <main className="canvas-scroll scroll" id="principal" tabIndex={-1} key={[route.pid, route.page].join('/')}>
      <div className="page">
        {route.pid
          ? workspace ? <ProjectPage library={library}/> : error ? <Empty title="Não consegui abrir o projeto" mood="alert"
            action={<Button icon={ArrowLeft} onClick={() => go({ page: 'home' })}>Voltar ao início</Button>}>{error}</Empty>
            : <Loading>Abrindo o projeto…</Loading>
          : <GlobalPage/>}
      </div>
    </main>
    {workspace && expanded && <section className="activity-drawer" aria-label="Histórico de atividade">
      <header>Histórico do projeto<IconButton icon={FolderKanban} onClick={() => show({ type: 'history' })} title="Abrir histórico completo"/></header>
      <div className="scroll"><ActivityList/></div>
    </section>}
  </div>
}

export function Shell({ error, small }: { error: string; small: boolean }) {
  const { route, hasChat, chat, show } = useApp()
  const mobile = useMedia('(max-width: 840px)')
  const [collapsed, setCollapsed] = usePreference('sidebar', ['yes', 'no'] as const, 'no')
  const [drawer, setDrawer] = useState(false)
  const [activity, setActivity] = useState(false)
  useEffect(() => { setDrawer(false); setActivity(false) }, [route.pid])
  useEffect(() => {
    const toggle = () => mobile ? setDrawer(true) : setCollapsed(x => x === 'yes' ? 'no' : 'yes')
    window.addEventListener('moki:sidebar', toggle)
    return () => window.removeEventListener('moki:sidebar', toggle)
  }, [mobile, setCollapsed])
  const toggle = () => window.dispatchEvent(new Event('moki:sidebar'))
  const desktopBar = collapsed === 'no' && !mobile
  return <div className="app-shell">
    <a className="skip" href="#principal" onClick={e => { e.preventDefault(); document.getElementById('principal')?.focus() }}>Ir ao conteúdo</a>
    <Group id="frame" orientation="horizontal" resizeTargetMinimumSize={{ coarse: 24, fine: 8 }}>
      {desktopBar && <Panel id="menu" minSize={192} defaultSize={230} maxSize={314} groupResizeBehavior="preserve-pixel-size">
        <Sidebar close={toggle} mobile={false}/>
      </Panel>}
      {desktopBar && <Separator className="splitter" aria-label="Redimensionar menu"/>}
      <Panel id="work" minSize={mobile ? 0 : 480}>
        <div className="desk">
          <Topbar toggle={toggle} mobile={mobile} collapsed={!desktopBar}/>
          <ChatProvider key={route.pid}>
            <Group id="workspace" orientation="horizontal" resizeTargetMinimumSize={{ coarse: 24, fine: 8 }}>
              <Panel id="board" minSize={small ? 0 : 440}>
                <Canvas error={error} expanded={activity && !mobile}/>
              </Panel>
              {hasChat && !small && <Separator className="splitter" aria-label="Redimensionar conversa"/>}
              {hasChat && !small && <Panel id="chat" defaultSize={354} minSize={305} maxSize="47%" groupResizeBehavior="preserve-pixel-size">
                <Chat/>
              </Panel>}
            </Group>
            {hasChat && small && <Dialog title="Conversa do projeto" hideHeading className="drawer chat-drawer" focus=".chat-close" onClose={() => chat(false)}>
              <Chat/>
            </Dialog>}
          </ChatProvider>
          <StatusBar expanded={activity && !mobile} setExpanded={x => mobile ? show({ type: 'history' }) : setActivity(x)}/>
        </div>
      </Panel>
    </Group>
    {drawer && mobile && <Dialog title="Menu principal" hideHeading className="drawer menu-drawer" onClose={() => setDrawer(false)}>
      <Sidebar close={() => setDrawer(false)} mobile/>
    </Dialog>}
  </div>
}
