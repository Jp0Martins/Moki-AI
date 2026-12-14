import { Suspense, useState } from 'react'
import { Archive, ArchiveRestore, ArrowRight, ArrowUpRight, BookOpenText, ChevronRight, Earth, Orbit, Pencil, Plus, Radar, ShieldCheck, Sparkles, type LucideIcon } from 'lucide-react'
import { post, projectPath, refresh, request } from '../api'
import { useAction, useApp, useMedia } from '../context'
import { date, kinds, matches, status, type Project } from '../model'
import { Contours, Field } from '../components/Field'
import { Button, Dialog, DialogActions, Empty, IconButton, Mark, SearchField, SectionTitle } from '../components/ui'

const templates = [
  {
    icon: Orbit,
    title: 'Pesquisa aberta',
    description: 'Cruze fontes, formule hipóteses e conecte entidades.',
    goal: 'Comparar os documentos, identificar as relações entre entidades e destacar o que ainda falta confirmar.',
    instructions: 'Diferencie fatos, alegações e hipóteses. Priorize fontes independentes e cite a origem de cada conclusão.',
  },
  {
    icon: BookOpenText,
    title: 'Análise documental',
    description: 'Organize arquivos, evidências e datas em um relatório.',
    goal: 'Criar uma síntese verificável das fontes, das datas e dos pontos de divergência.',
    instructions: 'Ao resumir, identifique o documento e a referência exata. Sinalize lacunas e possíveis contradições.',
  },
  {
    icon: ShieldCheck,
    title: 'Auditoria defensiva',
    description: 'Revise configurações de um laboratório autorizado.',
    goal: 'Verificar os controles dos arquivos de laboratório e reunir recomendações de proteção.',
    instructions: 'Limite a análise aos arquivos locais autorizados. Explique os controles avaliados e a prioridade da mitigação.',
  },
] satisfies { icon: LucideIcon; title: string; description: string; goal: string; instructions: string }[]

function Hero({ first }: { first: boolean }) {
  const { go, show, state, online } = useApp()
  const active = state.queue?.filter(op => op.kind === 'intel').length ?? 0
  return <section className={'welcome' + (first ? ' first' : '')}>
    <Suspense fallback={null}><Field pose="body" mood={first ? 'idle' : 'curious'} compact={!first}/></Suspense>
    <div className="welcome-text">
      <div className="eyebrow"><Sparkles/>Stay curious<span>.</span></div>
      <h1>{first ? <>O que vamos<br/>investigar<span>?</span></> : <>Seus projetos<span>.</span></>}</h1>
      {first && <p>Planeje uma missão de inteligência em fontes abertas ou crie um projeto para reunir seus próprios documentos.</p>}
      <div className="actions">
        <Button kind="primary" icon={Radar} disabled={!online || state.emergency}
          title={state.emergency ? 'Libere a execução antes de planejar uma missão' : 'Planejar uma missão OSINT com prévia e autorização'}
          onClick={() => show({ type: 'mission' })}>Nova missão</Button>
        <Button icon={Plus} disabled={!online} onClick={() => show({ type: 'project' })}>Criar projeto</Button>
        {!first && <Button kind="quiet" icon={ArrowRight} onClick={() => go({ page: 'intel' })}>Missões{active ? ` · ${active} em coleta` : ''}</Button>}
      </div>
    </div>
  </section>
}

function WebEntry() {
  const { state, online, show } = useApp()
  const [value, setValue] = useState('')
  const mobile = useMedia('(max-width: 860px)')
  if (!state.web) return null
  const blocked = !online || state.emergency
  return <form className="web-entry" role="search" aria-label="Consultar fontes públicas" onSubmit={e => {
    e.preventDefault()
    if (!blocked) show({ type: 'web', seed: { question: value } })
  }}>
    <div className="web-entry-title">
      <span><Earth/></span><div><strong>Pesquisa web</strong><small>Prévia local antes da consulta</small></div>
    </div>
    <div className="web-entry-field">
      <input autoComplete="off" aria-label="Pergunta ou endereço HTTPS" disabled={blocked} maxLength={3000}
        placeholder={mobile ? 'Pergunta ou link HTTPS…' : 'Faça uma pergunta ou cole o link de um artigo…'} value={value} onChange={e => setValue(e.target.value)}/>
      <Button type="submit" icon={ArrowRight} disabled={blocked} aria-label="Planejar pesquisa web">Planejar</Button>
    </div>
  </form>
}

function Templates() {
  const { show, online } = useApp()
  return <section>
    <SectionTitle title="Comece com um modelo"/>
    <div className="templates">
      {templates.map(({ icon: Icon, title, description }, i) =>
        <button key={title} className={'template template-' + i} disabled={!online} onClick={() => show({ type: 'project', template: i })}>
          <span className="template-top"><span className="template-icon"><Icon/></span><ArrowUpRight/></span>
          <span><strong>{title}</strong><span className="description">{description}</span></span>
          <Contours/>
        </button>)}
    </div>
  </section>
}

export function Home() {
  const { state, go, show, online } = useApp()
  const [archived, setArchived] = useState(false)
  const [term, setTerm] = useState('')
  const projects = state.projects.filter(p => Boolean(p.archived) === archived && matches(term, p.name, p.goal))
  const first = !state.projects.some(p => !p.archived)
  return <div className="home stack-xl">
    <Hero first={first}/>
    <WebEntry/>
    {!archived && !!state.queue?.length && <section aria-label="Operações em aberto">
      <SectionTitle title="Operações em aberto" count={state.queue.length}/>
      <div className="rows operations-list">
        {state.queue.map(op => {
          const project = state.projects.find(p => p.id === op.project_id)
          return project && <button key={op.id} className="row-main" onClick={() => go({ pid: project.id, page: 'operations', item: op.id })}>
            <Mark project={project}/>
            <span className="row-label">
              <strong className="truncate">{project.name}</strong>
              <small>{kinds[op.kind]} · {op.completed}/{op.total} etapas · {op.id.slice(0, 8)}</small>
            </span>
            <span className={'chip ' + op.status}>{status[op.status]}</span>
            <ChevronRight/>
          </button>
        })}
      </div>
    </section>}
    {(!first || archived) && <section>
      <div className="project-filters">
        <div className="segmented">
          {[false, true].map(flag => <button key={String(flag)} aria-pressed={flag === archived} onClick={() => setArchived(flag)}>
            {flag ? 'Arquivados' : 'Ativos'} <span>{state.projects.filter(p => Boolean(p.archived) === flag).length}</span>
          </button>)}
        </div>
        <SearchField label="Filtrar projetos" value={term} onChange={setTerm}/>
      </div>
      {projects.length ? <div className="rows">
        {projects.map(p => <div key={p.id} className="project-row">
          <button onClick={() => go({ pid: p.id, page: 'overview' })} className="row-main">
            <Mark project={p}/>
            <span className="row-label"><strong className="truncate">{p.name}</strong><small className="truncate">{p.goal}</small></span>
            <time title={date(p.updated_at, true)} dateTime={p.updated_at}>{date(p.updated_at)}</time>
          </button>
          <span className="actions">
            {!p.archived && <IconButton title={'Editar ' + p.name} disabled={!online} icon={Pencil} onClick={() => show({ type: 'project', project: p })}/>}
            <IconButton title={(p.archived ? 'Restaurar ' : 'Arquivar ') + p.name} disabled={!online} icon={p.archived ? ArchiveRestore : Archive} onClick={() => show({ type: 'archive', project: p })}/>
            <IconButton title={'Abrir ' + p.name} icon={ChevronRight} onClick={() => go({ pid: p.id, page: 'overview' })}/>
          </span>
        </div>)}
      </div> : <Empty inline title={term ? 'Nenhum projeto corresponde ao filtro.' : archived ? 'Nenhum projeto arquivado.' : 'Nenhum projeto ativo.'}
        action={term ? <Button small onClick={() => setTerm('')}>Limpar busca</Button>
          : !archived && <Button small icon={Archive} onClick={() => setArchived(true)}>Ver arquivados</Button>}/>}
    </section>}
    <Templates/>
    {first && state.projects.length > 0 && !archived && <div className="actions"><Button kind="quiet" small icon={Archive} onClick={() => setArchived(true)}>Ver arquivados ({state.projects.length})</Button></div>}
  </div>
}

export function ProjectForm({ project, template }: { project?: Project; template?: number }) {
  const { go, notify, show, online } = useApp()
  const { run, error, busy } = useAction()
  const seed = template == null ? undefined : templates[template]
  const [name, setName] = useState(project?.name || '')
  const [goal, setGoal] = useState(project?.goal || seed?.goal || '')
  const [instructions, setInstructions] = useState(project?.instructions || seed?.instructions || '')
  const close = () => show(null)
  const submit = () => run(async () => {
    const body = { name: name.trim(), goal: goal.trim(), instructions: instructions.trim() }
    if (!body.name || !body.goal) throw new Error('Inclua um nome e um objetivo para o projeto.')
    if (project) {
      await request(projectPath(project.id), { method: 'PATCH', body })
      await refresh()
      close()
      notify('Projeto atualizado.')
    } else {
      const created = await post<Project>('/projects', body)
      await refresh()
      go({ pid: created.id, page: 'overview' })
      notify('Projeto criado. Adicione fontes ou converse com o Moki.')
    }
  })
  return <Dialog title={project ? 'Editar projeto' : 'Novo projeto'} onClose={close} busy={busy}
    subtitle={seed ? 'Modelo de ' + seed.title.toLowerCase() + '. Ajuste livremente.' : 'Arquivos, memória e conversas ficam separados por projeto.'}>
    <form className="form" onSubmit={e => { e.preventDefault(); void submit() }}>
      <label>Nome do projeto<input required maxLength={80} value={name} onChange={e => setName(e.target.value)}
        placeholder="Ex. Florestas urbanas" autoComplete="off"/></label>
      <label>Objetivo<textarea required maxLength={1000} rows={3} value={goal} onChange={e => setGoal(e.target.value)}
        placeholder="O que você quer descobrir ou verificar?"/></label>
      <label>Instruções para o Moki <small>Opcional</small>
        <textarea maxLength={3000} rows={3} value={instructions} onChange={e => setInstructions(e.target.value)}
          placeholder="Critérios, restrições e como prefere receber os resultados."/></label>
      <DialogActions error={error} busy={busy} disabled={!online} onClose={close} submit={project ? 'Salvar alterações' : 'Criar projeto'} icon={project ? undefined : ArrowRight}/>
    </form>
  </Dialog>
}

export function ArchiveForm({ project }: { project: Project }) {
  const { notify, show, online } = useApp()
  const { run, error, busy } = useAction()
  const close = () => show(null)
  const submit = () => run(async () => {
    await request(projectPath(project.id), { method: 'PATCH', body: { archived: !project.archived } })
    await refresh()
    close()
    notify(project.archived ? 'Projeto restaurado.' : 'Projeto arquivado.')
  })
  return <Dialog title={project.archived ? 'Restaurar projeto?' : 'Arquivar projeto?'} onClose={close} busy={busy}>
    <form className="form" onSubmit={e => { e.preventDefault(); void submit() }}>
      <p><strong>{project.name}</strong> {project.archived ? 'voltará à lista de projetos ativos.' : 'permanecerá disponível para leitura. Você poderá restaurá-lo quando quiser.'}</p>
      <DialogActions error={error} busy={busy} disabled={!online} onClose={close} submit={project.archived ? 'Restaurar' : 'Arquivar'} icon={project.archived ? ArchiveRestore : Archive}/>
    </form>
  </Dialog>
}

