import { useState } from 'react'
import {
  Archive, ArchiveRestore, ArrowRight, Brain, ChevronRight, Earth, FileChartColumn, Files, GitFork,
  MessagesSquare, Pencil, Plus, SquareStack, Trash2, Upload, Waypoints, type LucideIcon,
} from 'lucide-react'
import { post, refresh, request } from '../api'
import { useAction, useProject } from '../context'
import { date, type Tab } from '../model'
import { Contours } from '../components/Field'
import { Button, Dialog, DialogActions, Empty, Heading, IconButton, Mark, SectionTitle } from '../components/ui'
import { OperationRows } from './Operations'
import { FileRows } from './Files'
import { EvidenceRows } from './Evidence'

function SeeAll({ page }: { page: Tab }) {
  const { tab } = useProject()
  return <button className="text-link" onClick={() => tab(page)}>Ver tudo<ChevronRight/></button>
}

export function Overview() {
  const { workspace, project, show, stopped, tab, chat, hasChat, locked, state } = useProject()
  const { operations, evidence, reports, documents, relations } = workspace
  const metrics: [Tab, LucideIcon, string, number][] = [
    ['files', Files, 'Arquivos', documents.length],
    ['evidence', SquareStack, 'Evidências', evidence.length],
    ['graph', GitFork, 'Relações', relations.length],
    ['reports', FileChartColumn, 'Relatórios', reports.length],
  ]
  const started = operations.length + documents.length + evidence.length + relations.length > 0
  const latest = operations[0]
  const doc = documents.find(d => d.name.toLowerCase() === 'headers.json')
  return <div className="stack-xl overview">
    <header className="overview-head">
      <Contours/>
      <div className="eyebrow"><Mark project={project}/>Projeto
        <IconButton small title="Editar projeto" disabled={locked} icon={Pencil} onClick={() => show({ type: 'project', project })}/>
      </div>
      <h1>{project.name}</h1>
      <p className="clamp">{project.goal}</p>
      <div className="actions">
        {documents.length > 0 ? <Button kind="primary" icon={Plus} disabled={stopped} onClick={() => show({ type: 'operation' })}>Nova operação</Button>
          : <Button kind="primary" icon={Upload} disabled={stopped} onClick={() => show({ type: 'upload' })}>Importar arquivo</Button>}
        {state.web && <Button icon={Earth} disabled={stopped} onClick={() => show({ type: 'web' })}>Pesquisa web</Button>}
        {!hasChat && <Button icon={MessagesSquare} onClick={() => chat(true)}>Conversar</Button>}
        <Button icon={Brain} onClick={() => tab('context')}>Contexto</Button>
      </div>
    </header>
    {started ? <>
      <nav className="metrics" aria-label="Conteúdo do projeto">
        {metrics.map(([page, Icon, label, count]) =>
          <button key={page} onClick={() => tab(page)}><Icon/><strong>{count}</strong><span>{label}</span></button>)}
      </nav>
      <section>
        <SectionTitle title="Operações recentes" count={operations.length}><SeeAll page="operations"/></SectionTitle>
        {operations.length ? <OperationRows items={operations.slice(0, 3)}/> :
          <Empty inline pose="body" title="Pronto para investigar?"
            action={<Button small disabled={stopped} onClick={() => show({ type: 'operation' })}>Criar operação</Button>}>
            Selecione as fontes e defina seu objetivo.
          </Empty>}
        {latest?.status === 'completed' && reports.some(r => r.operation_id === latest.id) &&
          <button className="latest-report" onClick={() => tab('reports', reports.find(r => r.operation_id === latest.id)?.id)}>
            <FileChartColumn/>Abrir relatório da última operação<ArrowRight/>
          </button>}
      </section>
      {!!evidence.length && <section>
        <SectionTitle title="Evidências recentes" count={evidence.length}><SeeAll page="evidence"/></SectionTitle>
        <EvidenceRows items={evidence.slice(0, 4)}/>
      </section>}
      <section>
        <SectionTitle title="Arquivos" count={documents.length}>
          <div className="actions">
            <Button small icon={Upload} disabled={stopped} onClick={() => show({ type: 'upload' })}>Importar</Button>
            <SeeAll page="files"/>
          </div>
        </SectionTitle>
        {documents.length > 0 && <FileRows items={documents.slice(0, 3)}/>}
        {doc && <div className="actions">
          <button className="text-link" disabled={stopped} onClick={() => show({ type: 'operation', kind: 'security', doc: doc.id })}>Auditar cabeçalhos de laboratório<ArrowRight/></button>
        </div>}
      </section>
    </> : <section>
      <SectionTitle title="Primeiros passos"/>
      <div className="rows">
        <button className="row-main" disabled={stopped} onClick={() => show({ type: 'upload' })}>
          <span className="tile-icon"><Upload/></span><span className="row-label"><strong>Adicionar uma fonte</strong><small>Importe um documento ou cole um texto.</small></span><ArrowRight/>
        </button>
        <button className="row-main" disabled={locked} onClick={() => show({ type: 'memory' })}>
          <span className="tile-icon"><Brain/></span><span className="row-label"><strong>Registrar uma memória</strong><small>Guarde contexto para as próximas conversas.</small></span><ArrowRight/>
        </button>
        <button className="row-main" disabled={stopped} onClick={() => show({ type: 'operation' })}>
          <span className="tile-icon"><Waypoints/></span><span className="row-label"><strong>Planejar uma operação</strong><small>Escolha pesquisa documental ou auditoria defensiva.</small></span><ArrowRight/>
        </button>
      </div>
    </section>}
  </div>
}

export function ContextView() {
  const { project, workspace, show, locked, online } = useProject()
  return <div className="stack-xl">
    <Heading mood="curious" title="Contexto do projeto" description="O Moki usa este material para orientar as conversas.">
      <Button icon={Pencil} disabled={locked} onClick={() => show({ type: 'project', project })}>Editar projeto</Button>
    </Heading>
    <section className="box stack">
      <div><h3>Objetivo</h3><p className="preserve">{project.goal}</p></div>
      <div><h3>Instruções para o Moki</h3><p className="preserve">{project.instructions || 'Nenhuma instrução adicional.'}</p></div>
      <div className="hint">Criado em {date(project.created_at, true)} · atualizado em {date(project.updated_at, true)}</div>
    </section>
    <section>
      <SectionTitle title="Memória" count={workspace.memory.length}>
        <Button small icon={Plus} kind="primary" disabled={locked} onClick={() => show({ type: 'memory' })}>Adicionar memória</Button>
      </SectionTitle>
      {workspace.memory.length ? <ul className="memory-list">
        {workspace.memory.map(note => <li className="box" key={note.id}>
          <div><p className="preserve">{note.content}</p><time dateTime={note.created_at}>{date(note.created_at, true)}</time></div>
          <IconButton title="Remover memória" icon={Trash2} disabled={locked} onClick={() => show({ type: 'remove-memory', id: note.id })}/>
        </li>)}
      </ul> : <Empty title="O que o Moki deve lembrar?" inline mood="curious">
        Salve preferências ou decisões úteis para este projeto.
      </Empty>}
      <p className="hint">O agente seleciona trechos recentes de memória e histórico, evidências, operações e partes relevantes dos arquivos. O contexto de cada resposta tem limite de tamanho.</p>
    </section>
    <div className="actions">
      <Button icon={project.archived ? ArchiveRestore : Archive} disabled={!online} onClick={() => show({ type: 'archive', project })}>
        {project.archived ? 'Restaurar projeto' : 'Arquivar projeto'}
      </Button>
      <Button kind="quiet" onClick={() => show({ type: 'history' })}>Histórico do projeto</Button>
    </div>
  </div>
}

export function MemoryForm({ id }: { id?: string }) {
  const { workspace, path, show, locked, notify } = useProject()
  const [content, setContent] = useState('')
  const { run, error, busy } = useAction()
  const close = () => show(null)
  const save = () => run(async () => {
    if (id) await request(path + '/memory/' + id, { method: 'DELETE' })
    else await post(path + '/memory', { content: content.trim() })
    await refresh()
    close()
    notify(id ? 'Memória removida.' : 'Memória adicionada ao projeto.')
  })
  return <Dialog title={id ? 'Remover memória?' : 'Adicionar memória'} onClose={close} busy={busy}>
    <form className="form" onSubmit={e => { e.preventDefault(); void save() }}>
      {id ? <>
        <p>Esta remoção é definitiva. O histórico de conversas permanece como foi registrado.</p>
        <blockquote className="preserve">{workspace.memory.find(m => m.id === id)?.content}</blockquote>
      </> : <label>O que o Moki deve lembrar?<textarea required rows={5} maxLength={1500} value={content} onChange={e => setContent(e.target.value)}
        placeholder="Registre uma decisão, preferência ou detalhe importante para o projeto."/></label>}
      <DialogActions onClose={close} submit={id ? 'Remover memória' : 'Salvar memória'} busy={busy} error={error}
        disabled={locked || !id && !content.trim()} danger={!!id}/>
    </form>
  </Dialog>
}

export function RelationForm() {
  const { workspace, path, show, locked, notify, tab } = useProject()
  const { run, error, busy } = useAction()
  const close = () => show(null)
  const names = [...new Set(workspace.relations.flatMap(r => [r.subject, r.object]))]
  const save = (data: FormData) => run(async () => {
    await post(path + '/relations', Object.fromEntries(data))
    await refresh()
    tab('graph')
    notify('Relação registrada.')
  })
  return <Dialog title="Nova relação" subtitle="A ligação fica registrada como observação manual." onClose={close} busy={busy}>
    <form className="form" onSubmit={e => { e.preventDefault(); void save(new FormData(e.currentTarget)) }}>
      <datalist id="entities">{names.map(n => <option value={n} key={n}/>)}</datalist>
      <label>Entidade de origem<input name="subject" required list="entities" maxLength={100} placeholder="Instituto Aurora"/></label>
      <label>Relação<input name="predicate" required maxLength={100} placeholder="coordena"/></label>
      <label>Entidade de destino<input name="object" required list="entities" maxLength={100} placeholder="Projeto Horizonte"/></label>
      <DialogActions onClose={close} submit="Salvar relação" icon={GitFork} busy={busy} error={error} disabled={locked}/>
    </form>
  </Dialog>
}

