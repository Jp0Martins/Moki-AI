import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import {
  ArrowRight, ChevronRight, Command, Earth, FileText, Folder, MessagesSquare, Plus, Radar, Search, Sparkles, Upload, X, type LucideIcon,
} from 'lucide-react'
import { authEvent, post, refresh } from '../api'
import { useAction, useApp, type Modal } from '../context'
import { labels, matches, pages, tabs, type Tab } from '../model'
import { ArchiveForm, ProjectForm } from '../views/Home'
import { MemoryForm, RelationForm } from '../views/Overview'
import { CancelOperation, OperationForm } from '../views/Operations'
import { FindingDialog, FindingForm } from '../views/Evidence'
import { FileDialog, UploadForm } from '../views/Files'
import { ReportForm } from '../views/Reports'
import { ActivityList, pageIcons } from './Shell'
import { Dialog, DialogActions, IconButton, Key, Loading, Moki } from './ui'

const WebPlanner = lazy(() => import('../views/WebPlanner'))
const SourcePanel = lazy(() => import('../views/WebSource'))
const MissionForm = lazy(() => import('../views/Intel').then(m => ({ default: m.MissionForm })))
const HygieneDialog = lazy(() => import('../views/Hygiene').then(m => ({ default: m.HygieneDialog })))

type CommandItem = { title: string; group: string; icon: LucideIcon; action: () => void }

function Palette() {
  const { state, workspace, go, show, chat, online } = useApp()
  const [term, setTerm] = useState('')
  const [index, setIndex] = useState(0)
  const selected = useRef<HTMLButtonElement>(null)
  const items: CommandItem[] = []
  const add = (title: string, group: string, icon: LucideIcon, action: () => void, extra?: string) => {
    if (matches(term, title, group, extra)) items.push({ title, group, icon, action })
  }
  if (online) add('Novo projeto', 'Ação', Plus, () => show({ type: 'project' }))
  if (online && !state.emergency) add('Nova missão de inteligência', 'Ação', Radar, () => show({ type: 'mission', project: workspace?.project.archived ? undefined : workspace?.project.id }), 'osint contrainteligência monitoramento alvo')
  if (state.web && online && !state.emergency && !workspace?.project.archived) {
    add('Pesquisa web', 'Ação', Earth, () => show({ type: 'web' }), 'internet consultar ler artigo por link')
  }
  if (workspace) {
    const pid = workspace.project.id
    const tab = (page: Tab, item?: string) => go({ pid, page, item })
    add('Conversar com o Moki', 'Ação', MessagesSquare, () => { show(null); chat(true) })
    if (online && !workspace.project.archived) {
      if (!state.emergency) {
        add('Nova operação', 'Ação', Sparkles, () => show({ type: 'operation' }))
        add('Importar arquivo', 'Ação', Upload, () => show({ type: 'upload' }))
      }
      add('Nova evidência', 'Ação', Plus, () => show({ type: 'finding' }))
      add('Adicionar memória', 'Ação', Plus, () => show({ type: 'memory' }))
    }
    tabs.forEach(t => add(labels[t], 'Neste projeto', pageIcons[t], () => tab(t),
      t === 'library' ? 'fontes da web recortes cronologia publicações' : undefined))
    if (term.trim()) {
      workspace.documents.forEach(d => add(d.name, 'Arquivo', FileText, () => show({ type: 'file', id: d.id }), d.preview))
      workspace.evidence.forEach(f => add(f.title, 'Evidência', pageIcons.evidence, () => show({ type: 'evidence', id: f.id }), f.detail))
      workspace.operations.forEach(op => add(op.goal, 'Operação', pageIcons.operations, () => tab('operations', op.id)))
      workspace.reports.forEach(r => add(r.title, 'Relatório', pageIcons.reports, () => tab('reports', r.id)))
    }
  }
  pages.forEach(p => add(labels[p], 'Navegação', pageIcons[p], () => go({ page: p })))
  state.projects.forEach(p => add(p.name, p.archived ? 'Arquivado' : 'Projeto', Folder, () => go({ pid: p.id, page: 'overview' }), p.goal))
  add('Atalhos de teclado', 'Ajuda', Command, () => show({ type: 'help' }))
  const list = items.slice(0, 70)
  const current = list[index] ? index : 0
  useEffect(() => { selected.current?.scrollIntoView({ block: 'nearest' }) }, [current])
  return <Dialog title="Buscar ou executar" hideHeading onClose={() => show(null)} className="palette">
    <div className="palette-search"><Search/>
      <input aria-label="Buscar ou executar" autoComplete="off" value={term} placeholder="Buscar projetos, fontes e ações…"
        onChange={e => { setTerm(e.target.value); setIndex(0) }}
        onKeyDown={e => {
          if (!list.length) return
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault()
            setIndex((current + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length)
          }
          if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); list[current].action() }
        }}/>
      <IconButton title="Fechar busca" icon={X} onClick={() => show(null)}/>
    </div>
    <div className="palette-results scroll">
      {list.length ? list.map(({ icon: Icon, title, group, action }, i) =>
        <button key={i} onClick={action} data-current={current === i} ref={current === i ? selected : null}>
          <Icon/><span className="truncate">{title}</span><small>{group}</small><ChevronRight/>
        </button>) : <p>Nada encontrado neste espaço.</p>}
    </div>
    <footer><span>{items.length} resultados{items.length > 70 && ' · refine a busca'}</span><Key>↑</Key><Key>↓</Key><Key>Enter</Key></footer>
  </Dialog>
}

function Confirm({ type }: { type: 'logout' | 'emergency' }) {
  const { show, state, online, notify } = useApp()
  const { busy, error, run } = useAction()
  const [wasStopped] = useState(state.emergency)
  const close = () => show(null)
  const logout = type === 'logout'
  const title = logout ? 'Encerrar esta sessão?' : wasStopped ? 'Liberar execução?' : 'Pausa de emergência'
  const submit = () => run(async () => {
    if (logout) {
      await post('/logout')
      window.dispatchEvent(new Event(authEvent))
    } else {
      await post('/emergency', { enabled: !wasStopped })
      await refresh()
      close()
      notify(wasStopped ? 'Execução liberada. Retome cada operação manualmente.' : 'Execução suspensa por segurança.')
    }
  })
  return <Dialog title={title} busy={busy} onClose={close}>
    <form className="form" onSubmit={e => { e.preventDefault(); void submit() }}>
      <p>{logout ? 'As operações continuam no servidor local. Para voltar, execute o script iniciar.sh.'
        : wasStopped ? 'Você poderá iniciar novas operações e conversar com o Moki. Operações pausadas aguardam retomada manual.'
        : 'A pausa suspende as operações em todos os projetos e bloqueia novas execuções. Chamadas já enviadas podem gerar cobranças.'}</p>
      <DialogActions busy={busy} error={error} onClose={close} disabled={!online}
        danger={!logout && !wasStopped} submit={logout ? 'Sair' : wasStopped ? 'Liberar execução' : 'Pausar tudo'}/>
    </form>
  </Dialog>
}

export function Dialogs({ modal }: { modal: Modal }) {
  const { workspace, show } = useApp()
  const close = () => show(null)
  switch (modal.type) {
    case 'project': return <ProjectForm project={modal.project} template={modal.template}/>
    case 'archive': return <ArchiveForm project={modal.project}/>
    case 'command': return <Palette/>
    case 'web': return <Suspense fallback={<Dialog title="Pesquisa web" onClose={close}><Loading/></Dialog>}>
      <WebPlanner seed={modal.seed}/>
    </Suspense>
    case 'help':
      return <Dialog title="Atalhos de teclado" onClose={close}>
        <div className="shortcuts">
          {[
            ['Buscar ou executar', '⌘ K'], ['Mostrar ou recolher o menu', '⌘ B'], ['Alternar conversa do projeto', '⌘ J'],
            ['Enviar mensagem no computador', 'Enter'], ['Quebrar linha na mensagem', '⇧ Enter'],
            ['Fechar janela', 'Esc'], ['Ver atalhos', '?'],
          ].map(([label, key]) => <div key={key}><span>{label}</span><Key>{key}</Key></div>)}
        </div>
        <p className="hint">Em outros teclados, use Ctrl no lugar de ⌘.</p>
        <div className="signature"><Moki pose="happy" mood="party"/> moki. <ArrowRight/> Stay curious.</div>
      </Dialog>
    case 'logout': case 'emergency': return <Confirm type={modal.type}/>
    case 'mission': return <Suspense fallback={<Dialog title="Nova missão" onClose={close}><Loading/></Dialog>}><MissionForm projectId={modal.project}/></Suspense>
  }
  if (!workspace) return null
  switch (modal.type) {
    case 'history': return <Dialog title="Atividade do projeto" subtitle="Até 150 registros recentes" className="large" onClose={close}><ActivityList/></Dialog>
    case 'hygiene': return <Suspense fallback={<Dialog title="Higiene de metadados" onClose={close}><Loading/></Dialog>}><HygieneDialog/></Suspense>
    case 'web-source': return <Suspense fallback={<Dialog title="Fonte" onClose={close}><Loading/></Dialog>}>
      <SourcePanel key={modal.operation + '/' + modal.id} operation={modal.operation} id={modal.id}/>
    </Suspense>
    case 'operation': return <OperationForm kind={modal.kind} doc={modal.doc} goal={modal.goal} basedOn={modal.basedOn}/>
    case 'cancel': return <CancelOperation id={modal.id}/>
    case 'memory': return <MemoryForm/>
    case 'remove-memory': return <MemoryForm id={modal.id}/>
    case 'relation': return <RelationForm/>
    case 'report': return <ReportForm/>
    case 'upload': return <UploadForm/>
    case 'file': return <FileDialog id={modal.id} range={modal.range}/>
    case 'finding': return <FindingForm doc={modal.doc} kind={modal.kind}/>
    case 'evidence': return <FindingDialog id={modal.id}/>
  }
}
