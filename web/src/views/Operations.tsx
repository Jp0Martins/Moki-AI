import { lazy, Suspense, useState } from 'react'
import {
  ArrowLeft, ArrowRight, Check, CheckCircle2, ChevronRight, Circle, CircleAlert,
  CircleDot, Earth, FileCheck2, FileText, LibraryBig, Microscope, Pause, Play, Plus, Search, ShieldCheck,
  Square, Upload, XCircle,
} from 'lucide-react'
import { UploadForm } from './Files'
import { post, refresh } from '../api'
import { useAction, useProject } from '../context'
import { active, date, downloadText, isLab, kinds, matches, status, steps, type Operation } from '../model'
import { Button, Dialog, DialogActions, Empty, ErrorText, Filter, Heading, Loading, SearchField, SectionTitle } from '../components/ui'

const WebConsole = lazy(() => import('./WebConsole'))

const icons = {
  completed: CheckCircle2, failed: CircleAlert, running: CircleDot, queued: Circle,
  paused: Pause, cancelled: XCircle,
}
const template = {
  transport: 'https',
  headers: {
    'Content-Security-Policy': "default-src 'self'",
    'Strict-Transport-Security': 'max-age=0',
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'no-referrer',
  },
}

export function Status({ value }: { value: Operation['status'] }) {
  const Icon = icons[value]
  return <span className={'chip ' + value}><Icon/>{status[value]}</span>
}

function Progress({ op }: { op: Operation }) {
  const done = op.steps.filter(s => s.status === 'completed').length
  return <span className="step-progress">
    <progress value={done} max={op.steps.length || 1} aria-label="Etapas concluídas"/>
    <span>{done}/{op.steps.length} etapas</span>
  </span>
}

export function OperationRows({ items }: { items: Operation[] }) {
  const { tab } = useProject()
  return <div className="rows operations-list">
    {items.map(op => {
      const Icon = op.kind === 'security' ? ShieldCheck : op.kind === 'web' ? Earth : Search
      return <button className="row-main" key={op.id} onClick={() => tab('operations', op.id)}>
        <span className={'tile-icon ' + op.kind}><Icon/></span>
        <span className="row-label"><strong className="truncate">{op.goal}</strong>
          {active(op) || op.status === 'paused' ? <Progress op={op}/> :
            <small>{kinds[op.kind]} · {date(op.updated_at)}</small>}
        </span>
        <Status value={op.status}/><ChevronRight/>
      </button>
    })}
  </div>
}

function OperationDetail({ op, fromLibrary }: { op: Operation; fromLibrary: boolean }) {
  const { workspace, path, tab, show, notify, locked, stopped, state } = useProject()
  const { run, error, busy } = useAction()
  const action = (which: 'resume' | 'pause') => run(async () => {
    await post(path + '/operations/' + op.id + '/' + which)
    await refresh()
    notify(which === 'pause' ? 'Operação pausada.' : 'Operação retomada.')
  })
  const report = workspace.reports.find(r => r.operation_id === op.id)
  const findings = workspace.evidence.filter(e => e.operation_id === op.id)
  const sources = op.document_ids.map(id => workspace.documents.find(doc => doc.id === id))
  const usage = state.budget.usage.filter(u => u.operation_id === op.id)
  const cost = usage.reduce((sum, u) => sum + u.cost, 0)
  const tokens = usage.reduce((sum,u) => sum + u.input_tokens + u.output_tokens, 0)
  const elapsed = op.steps.reduce((sum, step) => sum + (step.elapsed_ms || 0), 0)
  const plan = <section className="box stack">
      <SectionTitle title="Plano de execução"><Progress op={op}/></SectionTitle>
      <ol className="step-list">
        {op.steps.map((step, i) => {
          const Icon = step.status === 'completed' ? Check : step.status === 'failed' ? XCircle : step.status === 'running' ? CircleDot : Circle
          return <li key={i} className={step.status}>
            <Icon/><span>{step.name}
              {step.elapsed_ms != null && <span className="step-clock">{step.elapsed_ms < 1000 ? step.elapsed_ms + ' ms' : (step.elapsed_ms/1000).toLocaleString('pt-BR',{maximumFractionDigits:1}) + ' s'}{(step.attempt ?? 0) > 1 && ' · tentativa ' + step.attempt}</span>}
            </span><small>{steps[step.status]}</small>
          </li>
        })}
      </ol>
      {op.summary && <p className="summary" role="status">{op.summary}</p>}
    </section>
  const controls = <>
    {active(op) && <Button kind="primary" icon={Pause} disabled={locked} busy={busy} onClick={() => void action('pause')}>Pausar</Button>}
    {op.status === 'paused' && <Button kind="primary" icon={Play} disabled={stopped} busy={busy} onClick={() => void action('resume')}>Retomar</Button>}
    {(active(op) || op.status === 'paused') && <Button icon={Square} disabled={locked || busy} onClick={() => show({ type: 'cancel', id: op.id })}>Cancelar operação</Button>}
  </>
  const header = <>
    {op.kind === 'web' ? <div className="section-title web-routes">
      <button className="back" onClick={() => tab('operations')}><ArrowLeft/>Todas as operações</button>
      <button type="button" className="text-link" onClick={() => tab('library')}>
        <LibraryBig/>{fromLibrary ? 'Voltar à biblioteca' : 'Biblioteca do projeto'}
      </button>
    </div> : <button className="back" onClick={() => tab('operations')}><ArrowLeft/>Todas as operações</button>}
    <div className="section-title"><span className="eyebrow">{kinds[op.kind]}{op.kind !== 'web' && ' · ' + op.id.slice(0, 8)}</span><Status value={op.status}/></div>
    <h1>{op.goal}</h1>
  </>
  if (op.kind === 'web') return <section className="stack operation-detail web-detail" key={op.id}>
    {header}
    <ErrorText>{error || op.error}</ErrorText>
    <Suspense fallback={<Loading/>}>
      <WebConsole op={op} plan={plan} controls={controls}/>
    </Suspense>
  </section>
  const kind = op.kind
  return <section className="stack operation-detail" key={op.id}>
    {header}
    <div className="actions">
      {controls}
      {(!active(op) || op.status === 'paused') && <Button icon={FileText} disabled={stopped} onClick={() => show({ type: 'operation', kind, basedOn: op })}>Reutilizar plano</Button>}
      {report && <Button kind="primary" icon={FileCheck2} onClick={() => tab('reports', report.id)}>Abrir relatório</Button>}
      {!active(op) && op.status !== 'paused' && <Button icon={Plus} disabled={stopped} onClick={() => show({ type: 'operation', kind })}>Nova operação</Button>}
    </div>
    <ErrorText>{error || op.error}</ErrorText>
    {plan}
    <dl className="meta box">
      <dt>Critério de sucesso</dt><dd>{op.criteria}</dd>
      <dt>Início</dt><dd>{date(op.created_at, true)}</dd>
      <dt>Atualização</dt><dd>{date(op.updated_at, true)}</dd>
      <dt>Execução</dt><dd>Ferramentas locais · {cost > 0 ? 'revisar consumo' : 'sem custo de API'}</dd>
      {elapsed > 0 && <><dt>Processamento</dt><dd>{(elapsed/1000).toLocaleString('pt-BR',{maximumFractionDigits:3})} s nas etapas salvas, sem as esperas da fila</dd></>}
      {usage.length > 0 && <><dt>IA local</dt><dd>{usage.reduce((sum,u)=>sum + u.calls,0)} chamada(s) · {tokens.toLocaleString('pt-BR')} tokens</dd></>}
      <dt>Escopo</dt><dd>{op.kind === 'security' ? 'Somente arquivos autorizados do laboratório' : 'Arquivos selecionados neste projeto'}</dd>
    </dl>
    <section>
      <SectionTitle title="Fontes" count={sources.length}/>
      <div className="rows">{sources.map((doc, i) => doc &&
        <button className="row-main" key={doc.id} onClick={() => show({ type: 'file', id: doc.id })}>
          <FileText/><strong className="fill truncate">{doc.name}</strong><small>Etapa {i+2}</small><ChevronRight/>
        </button>)}</div>
    </section>
    {findings.length > 0 && <section>
      <SectionTitle title="Evidências" count={findings.length}/>
      <div className="rows">{findings.map(f =>
        <button key={f.id} className="row-main" onClick={() => show({ type: 'evidence', id: f.id })}>
          <strong className="fill truncate">{f.title}</strong><ChevronRight/>
        </button>)}</div>
    </section>}
  </section>
}

export function Operations({ fromLibrary = false }: { fromLibrary?: boolean }) {
  const { workspace, route, show, tab, stopped, state } = useProject()
  const [term, setTerm] = useState('')
  const [filter, setFilter] = useState<'all' | Operation['status']>('all')
  const items = workspace.operations.filter(op => matches(term, op.goal, op.criteria, kinds[op.kind]) && (filter === 'all' || filter === op.status))
  const op = workspace.operations.find(o => o.id === route.item)
  if (op) return <OperationDetail op={op} fromLibrary={fromLibrary}/>
  if (route.item) return <Empty title="Operação indisponível" action={<Button onClick={() => tab('operations')}>Ver operações</Button>}/>
  return <div className="stack">
    <Heading mood="working" title="Operações" description="Acompanhe as etapas mesmo depois de sair da conversa.">
      {state.web && <Button icon={Earth} disabled={stopped} onClick={() => show({ type: 'web' })}>Pesquisa web</Button>}
      <Button kind="primary" icon={Plus} disabled={stopped} onClick={() => show({ type: 'operation' })}>Nova operação</Button>
    </Heading>
    {workspace.operations.length > 0 && <div className="filters">
      <SearchField label="Buscar operações" value={term} onChange={setTerm}/>
      <Filter title="Filtrar por estado" options={{ all: 'Todos os estados', ...status }} value={filter} onChange={setFilter}/>
    </div>}
    {items.length ? <OperationRows items={items}/> : workspace.operations.length ?
      <Empty title="Nenhuma operação encontrada" action={<Button onClick={() => { setTerm(''); setFilter('all') }}>Limpar filtros</Button>}/> :
      <Empty title="Sua primeira operação começa aqui" pose="body" mood="curious">
        Faça uma pesquisa web ou selecione arquivos para análise documental ou auditoria defensiva.
      </Empty>}
  </div>
}

export function OperationForm({ kind: preselected = 'research', doc, goal: question, basedOn }: { kind?: Exclude<Operation['kind'], 'web'>; doc?: string; goal?: string; basedOn?: Operation }) {
  const { project, workspace, tab, show, notify, path, stopped, locked, state } = useProject()
  const { run, busy, error, setError } = useAction()
  const [kind, setKind] = useState<Exclude<Operation['kind'], 'web'>>(preselected)
  const [goal, setGoal] = useState((question || basedOn?.goal || project.goal).slice(0, 500).replace(/[\ud800-\udbff]$/, ''))
  const [criteria, setCriteria] = useState(basedOn?.criteria || 'Gerar um relatório com as evidências e suas respectivas fontes.')
  const [synthesize, setSynthesize] = useState(basedOn?.steps.some(s => s.action === 'synthesis') ?? false)
  const [review, setReview] = useState(basedOn?.steps.some(s => s.action === 'review') ?? false)
  const [uploading, setUploading] = useState(false)
  const [authorized, setAuthorized] = useState(false)
  const [selected, setSelected] = useState<string[]>(doc ? [doc] : basedOn?.document_ids ?? [])
  const security = kind === 'security'
  const docs = workspace.documents.filter(d => !security || isLab(d.name))
  const disabledTool = state.tools.find(t => t.enabled === false && (security
    ? (t.id === 'headers' || t.id === 'dependencies') && docs.some(d => selected.includes(d.id) && d.name.toLowerCase() === (t.id === 'headers' ? 'headers.json' : 'package.json'))
    : t.id === 'research'))
  const close = () => show(null)
  const submit = () => run(async () => {
    if (!selected.length || selected.length > 8) throw new Error('Escolha de 1 a 8 arquivos.')
    if (security && !authorized) throw new Error('Confirme a autorização para os arquivos selecionados.')
    if (!goal.trim() || !criteria.trim()) throw new Error('Informe o objetivo e o critério de sucesso.')
    const op = await post<Operation>(path + '/operations', {
      kind, review: !security && review && synthesize && state.models.local, synthesize: !security && synthesize && state.models.local, goal: goal.trim(), criteria: criteria.trim(), document_ids: selected, authorized: security && authorized,
    })
    await refresh()
    tab('operations', op.id)
    notify('Operação registrada. Você pode continuar usando o Moki.')
  })
  if (uploading) return <UploadForm onCancel={() => setUploading(false)} onImported={file => {
    setUploading(false)
    setAuthorized(false)
    if (security && !isLab(file.name)) setError('O arquivo foi importado, mas não é compatível com auditoria.')
    else if (selected.length < 8) setSelected(ids => [...ids, file.id])
  }}/>
  return <Dialog title="Nova operação" subtitle={basedOn ? "Revise o novo plano antes de iniciar. A operação anterior permanece no estado atual." : "O Moki processa os arquivos localmente e gera um relatório. Você avalia o critério de sucesso."}
    onClose={close} busy={busy} className="wide">
    <form className="form" onSubmit={e => { e.preventDefault(); void submit() }}>
      <div className="choices">
        {(['research', 'security'] as const).map(mode => {
          const Icon = mode === 'security' ? ShieldCheck : Microscope
          return <button key={mode} type="button" aria-pressed={kind === mode} onClick={() => {
            setKind(mode)
            setSelected(prev => prev.filter(id => mode !== 'security' || workspace.documents.some(d => d.id === id && isLab(d.name))))
            setAuthorized(false)
            setError('')
          }}><Icon/>{kinds[mode]}</button>
        })}
      </div>
      {security && <div className="hint">Use <code>headers.json</code> ou <code>package.json</code> de laboratório sem credenciais. A análise é offline.
        {' '}<button type="button" className="text-link" onClick={() => downloadText(JSON.stringify(template, null, 2), 'headers.json', 'application/json')}>Baixar exemplo de cabeçalhos</button>
      </div>}
      <div className="source-picker">
        <div className="picker-heading"><strong>Fontes · {selected.length}/8</strong>
          <Button small icon={Upload} disabled={locked} onClick={() => setUploading(true)}>Importar arquivo</Button>
        </div>
        {docs.length > 0 ? <div className="check-list scroll">
          {docs.map(d => {
            const checked = selected.includes(d.id)
            return <label className="check" key={d.id}>
              <input type="checkbox" checked={checked} disabled={!checked && selected.length === 8} onChange={() => {
                setAuthorized(false)
                setSelected(prev => checked ? prev.filter(id => id !== d.id) : [...prev, d.id])
              }}/><span>{d.name}</span><code>{d.sha256.slice(0, 8)}</code>
            </label>
          })}
        </div> : <p className="muted">Importe um arquivo compatível para poder iniciar.</p>}
      </div>
      <label>Objetivo<textarea rows={2} required maxLength={500} value={goal} onChange={e => setGoal(e.target.value)}/></label>
      {question && question.length > 500 && <span className="hint">A pergunta foi abreviada para o limite de 500 caracteres. Revise o objetivo antes de iniciar.</span>}
      <label>Critério de sucesso<textarea rows={2} required maxLength={500} value={criteria} onChange={e => setCriteria(e.target.value)}/></label>
      {!security && selected.length > 1 && state.tools.some(t => t.id === 'compare' && t.enabled) &&
        <p className="hint">Vou comparar datas e valores nas fontes selecionadas. Os possíveis conflitos serão registrados como inferências.</p>}
      {!security && state.models.local && <label className="check"><input type="checkbox" checked={synthesize} onChange={e => setSynthesize(e.target.checked)}/>
        <span>Síntese com IA local<small>Análise dos achados e do critério de sucesso em até 150 s. Sem envio externo.</small></span></label>}
      {!security && state.models.local && synthesize && <label className="check"><input type="checkbox" checked={review} onChange={e => setReview(e.target.checked)}/>
        <span>Revisão crítica<small>Uma segunda leitura com o mesmo modelo local aponta lacunas e explicações alternativas. Até 150 s adicionais.</small></span></label>}
      {security && <label className="check"><input type="checkbox" required checked={authorized} onChange={e => setAuthorized(e.target.checked)}/>
        Tenho autorização para avaliar estes arquivos de laboratório nesta operação.</label>}
      {disabledTool && <div className="notice warning">{disabledTool.name} está desativada. Consulte Ferramentas antes de prosseguir.</div>}
      <DialogActions error={error} busy={busy} onClose={close} disabled={stopped || !!disabledTool || !selected.length || security && !authorized} submit="Iniciar operação" icon={ArrowRight}/>
    </form>
  </Dialog>
}

export function CancelOperation({ id }: { id: string }) {
  const { workspace, path, show, notify, locked } = useProject()
  const { error, busy, run } = useAction()
  const op = workspace.operations.find(o => o.id === id)
  const close = () => show(null)
  return <Dialog title="Cancelar operação?" onClose={close} busy={busy}>
    <form className="form" onSubmit={e => {
      e.preventDefault()
      void run(async () => {
        await post(path + '/operations/' + id + '/cancel')
        await refresh()
        close()
        notify('Operação cancelada.')
      })
    }}>
      <p><strong>{op?.goal}</strong></p>
      <p>O cancelamento é definitivo. Resultados já registrados continuam disponíveis. Para interromper temporariamente, use Pausar.</p>
      <DialogActions danger busy={busy} error={error} disabled={locked} submit="Cancelar operação" cancel="Voltar" onClose={close}/>
    </form>
  </Dialog>
}
