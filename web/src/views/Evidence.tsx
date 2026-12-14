import { useState } from 'react'
import { ArrowRight, CalendarClock, ChevronRight, FileText, List, Plus, Waypoints } from 'lucide-react'
import { renderReferences, useWebReferences } from '../components/WebReferences'
import { providerName } from '../web'
import { post, refresh } from '../api'
import { useAction, useProject } from '../context'
import { classification, date, level, matches, type Finding } from '../model'
import { Button, Dialog, DialogActions, Digest, Empty, Filter, Heading, SearchField, Source } from '../components/ui'

const tools: Record<string, string> = {
  web: 'Pesquisa web', compare: 'Conferência de fontes', research: 'Pesquisa documental', manual: 'Registro manual', headers: 'Cabeçalhos HTTP', dependencies: 'Dependências',
}
const hints = {
  fact: 'Observação verificável com a fonte indicada.',
  claim: 'Afirmação da fonte que ainda requer confirmação.',
  inference: 'Conclusão derivada dos indícios disponíveis.',
  hypothesis: 'Explicação provisória que precisa ser testada.',
}

export function EvidenceRows({ items }: { items: Finding[] }) {
  const { show } = useProject()
  return <div className="rows evidence-rows">
    {items.map(f => <button key={f.id} className="row-main" onClick={() => show({ type: 'evidence', id: f.id })}>
      <span className={'chip ' + f.classification}>{classification[f.classification]}</span>
      <span className="row-label"><strong className="truncate">{f.title}</strong><small className="truncate">{f.source}</small></span>
      <span className={'severity ' + f.severity}>{f.severity === 'info' ? date(f.created_at) : 'Severidade ' + level[f.severity].toLowerCase()}</span>
      <ChevronRight/>
    </button>)}
  </div>
}

function Timeline({ items }: { items: Finding[] }) {
  const { show } = useProject()
  return <ol className="timeline">
    {items.map(f => <li key={f.id}>
      <time dateTime={f.created_at}>{date(f.created_at, true)}</time>
      <button onClick={() => show({ type: 'evidence', id: f.id })}>
        <span className={'chip ' + f.classification}>{classification[f.classification]}</span>
        <strong>{f.title}</strong><p className="clamp">{f.detail}</p><small>{f.source}</small>
      </button>
    </li>)}
  </ol>
}

export function Evidence() {
  const { workspace, show, tab, locked, stopped } = useProject()
  const [term, setTerm] = useState('')
  const [timeline, setTimeline] = useState(false)
  const [filter, setFilter] = useState<'all' | Finding['classification']>('all')
  const [severity, setSeverity] = useState<'all' | Finding['severity']>('all')
  const filtered = workspace.evidence.filter(f =>
    (filter === 'all' || f.classification === filter) && (severity === 'all' || severity === f.severity)
    && matches(term, f.title, f.detail, f.source, f.sha256, tools[f.tool], f.operation_id))
  const clear = () => { setTerm(''); setFilter('all'); setSeverity('all') }
  return <div className="stack">
    <Heading pose="search" title="Evidências" description="Separe observações, alegações e interpretações.">
      <Button icon={Plus} kind="primary" disabled={locked} onClick={() => show({ type: 'finding' })}>Nova evidência</Button>
    </Heading>
    {workspace.evidence.length > 0 ? <>
      <div className="filters">
        <SearchField label="Buscar evidências" value={term} onChange={setTerm}/>
        <Filter options={{ all: 'Todas as classes', ...classification }} title="Classificação" value={filter} onChange={setFilter}/>
        <Filter options={{ all: 'Toda severidade', ...level }} title="Severidade" value={severity} onChange={setSeverity}/>
      </div>
      <div className="section-title">
        <span className="meta-inline">{filtered.length} registros{timeline ? ' · por data de coleta' : ''}</span>
        <div className="segmented">
          <button aria-pressed={!timeline} onClick={() => setTimeline(false)}><List/>Lista</button>
          <button aria-pressed={timeline} onClick={() => setTimeline(true)}><CalendarClock/>Linha do tempo</button>
        </div>
      </div>
      {filtered.length ? timeline ? <Timeline items={filtered}/> : <EvidenceRows items={filtered}/> :
        <Empty title="Nenhuma evidência corresponde à busca" action={<Button onClick={clear}>Limpar filtros</Button>}/>}
      {filtered.length > 0 && <div className="actions">
        <Button small disabled={locked} icon={FileText} onClick={() => show({ type: 'report' })}>Gerar relatório do projeto</Button>
        <Button small kind="quiet" icon={ArrowRight} onClick={() => tab('graph')}>Explorar relações</Button>
      </div>}
    </> : <Empty title="O que as fontes revelam?" mood="curious"
      action={<Button icon={Waypoints} disabled={stopped} onClick={() => show({ type: 'operation' })}>Iniciar operação</Button>}>
      Registre uma observação manualmente ou analise arquivos em uma operação.
    </Empty>}
  </div>
}

export function FindingDialog({ id }: { id: string }) {
  const { workspace, show, tab, locked, state } = useProject()
  const f = workspace.evidence.find(e => e.id === id)
  const doc = workspace.documents.find(d => d.id === f?.document_id)
  const op = workspace.operations.find(o => o.id === f?.operation_id && o.kind === 'web')
  const ref = useWebReferences(!doc ? op : undefined)
  const source = op?.web?.results.find(r => r.evidence_id === id)
  return <Dialog title={f?.title || 'Evidência indisponível'} className="wide" onClose={() => show(null)}>
    {f && <div className="stack">
      <div className="actions"><span className={'chip ' + f.classification}>{classification[f.classification]}</span>
        <span className="hint">{hints[f.classification]}</span></div>
      <p className="preserve">{renderReferences(f.detail, ref)}</p>
      <dl className="meta box">
        <dt>Fonte</dt><dd><Source value={f.source}/></dd>
        <dt>Método</dt><dd>{source ? providerName(source.provider, state.web?.providers) : tools[f.tool] ?? f.tool}</dd>
        <dt>Coleta</dt><dd>{date(f.created_at, true)}</dd>
        <dt>Confiança</dt><dd>{level[f.confidence]}</dd>
        <dt>Severidade</dt><dd className={'severity ' + f.severity}>{level[f.severity]}</dd>
        <dt>SHA-256</dt><dd><Digest value={f.sha256}/></dd>
      </dl>
      <div className="actions">
        {op && source && <Button small icon={FileText} onClick={() => show({ type: 'web-source', operation: op.id, id: source.id })}>Ver recorte [{source.number}]</Button>}
        {doc && <Button small icon={FileText} onClick={() => show({ type: 'file', id: doc.id })}><span className="truncate">{doc.name}</span></Button>}
        {f.related_document_ids?.map(id => workspace.documents.find(d => d.id === id)).map(file => file &&
          <Button key={file.id} small icon={FileText} onClick={() => show({ type: 'file', id: file.id })}><span className="truncate">{file.name}</span></Button>)}
        {f.operation_id && <Button small icon={Waypoints} onClick={() => tab('operations', f.operation_id!)}>Ver operação</Button>}
        <Button small icon={Plus} disabled={locked} onClick={() => show({ type: 'finding', kind: 'hypothesis', doc: doc?.id })}>Registrar hipótese</Button>
      </div>
    </div>}
  </Dialog>
}

export function FindingForm({ doc = '', kind = 'claim' }: { doc?: string; kind?: Finding['classification'] }) {
  const { workspace, path, show, notify, tab, locked } = useProject()
  const { run, busy, error } = useAction()
  const [className, setClass] = useState(kind)
  const [documentId, setDocumentId] = useState(doc)
  const close = () => show(null)
  async function submit(data: FormData) {
    await run(async () => {
      await post(path + '/evidence', {
        title: data.get('title'), detail: data.get('detail'), classification: className,
        source: data.get('source'), confidence: data.get('confidence'), severity: data.get('severity'),
        document_id: documentId || null,
      })
      await refresh()
      tab('evidence')
      notify('Evidência registrada.')
    })
  }
  return <Dialog title="Nova evidência" subtitle="O registro preserva a origem e a data de coleta. Revise os campos antes de salvar." onClose={close} busy={busy} className="wide">
    <form className="form" onSubmit={e => { e.preventDefault(); void submit(new FormData(e.currentTarget)) }}>
      <label>Título<input name="title" required maxLength={160} placeholder="Resuma a observação em uma frase."/></label>
      <div className="cols">
        <label>Classificação
          <Filter title="Classificação" value={className} options={classification} onChange={setClass}/>
        </label>
        <label>Confiança<select name="confidence" defaultValue="medium">
          <option value="low">Baixa</option><option value="medium">Média</option><option value="high">Alta</option>
        </select></label>
        <label>Severidade<select name="severity" defaultValue="info">
          {Object.entries(level).map(([key, value]) => <option value={key} key={key}>{value}</option>)}
        </select></label>
      </div>
      <small className="hint">{hints[className]}</small>
      <label>Descrição<textarea name="detail" required maxLength={3000} rows={4} placeholder="Descreva os indícios e eventuais incertezas."/></label>
      <label>Fonte<input name="source" required maxLength={500} placeholder="Autor, página, trecho ou referência verificável"/></label>
      {workspace.documents.length > 0 && <label>Arquivo vinculado <small>Opcional</small>
        <select value={documentId} onChange={e => setDocumentId(e.target.value)}>
          <option value="">Sem arquivo</option>
          {workspace.documents.map(d => <option value={d.id} key={d.id}>{d.name} · {d.sha256.slice(0, 8)}</option>)}
        </select>
      </label>}
      <DialogActions onClose={close} submit="Salvar evidência" error={error} busy={busy} disabled={locked}/>
    </form>
  </Dialog>
}

