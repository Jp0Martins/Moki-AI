import { lazy, Suspense, useState, type ReactNode } from 'react'
import {
  ArrowRight, BookMarked, Check, ChevronDown, CircleAlert, Copy, Download, Earth, FileCheck2,
  FileQuestion, LibraryBig, MessagesSquare, Plus, RotateCcw, SearchX, TriangleAlert,
} from 'lucide-react'
import { request } from '../api'
import { useAction, useProject } from '../context'
import { active, date, downloadText, matches, type Operation } from '../model'
import { providerName, publicationDate, selectWebConversation, verdicts, webPath, type WebCase, type WebResult } from '../web'
import { Button, CopyText, Empty, ErrorText, Filter, Loading, Moki, SearchField, SectionTitle } from '../components/ui'
import WebComparison from './WebComparison'
import { Contours } from '../components/Field'
import { renderReferences, useWebReferences } from '../components/WebReferences'

const MarkdownText = lazy(() => import('../components/Markdown'))
const groups = {
  all: 'Todos os recortes',
  cited: 'Citados na resposta',
  distinct: 'Sem repetições',
  duplicate: 'Possíveis repetições',
  flagged: 'Com alertas',
  saved: 'Salvos no projeto',
}

function ResultCard({ source, operation }: { source: WebResult; operation: string }) {
  const { state, show } = useProject()
  const open = () => show({ type: 'web-source', operation, id: source.id })
  return <article className="web-result">
    <button type="button" className="web-result-button" onClick={open}>
      <span className="sr-only">Examinar fonte {source.number}, </span>
      <span className="web-source-id">[{source.number}]</span>
      <span className="web-result-body">
        <span className="web-byline">
          <strong>{providerName(source.provider, state.web?.providers)}</strong>
          {source.host && <span>{source.host}</span>}
          <span>{publicationDate(source)}</span>
        </span>
        <strong className="web-result-title">{source.title || 'Sem título'}</strong>
        <span className="web-snippet">{source.excerpt || source.kind}</span>
        <span className="web-tags">
          {source.kind && <span>{source.kind}</span>}
          {source.cited && <span className="is-cited"><Check/>Citado</span>}
          {!!source.flags.length && <span className="is-flagged"><TriangleAlert/>{source.flags.length === 1 ? '1 alerta' : source.flags.length + ' alertas'}</span>}
          {source.duplicate_of != null && <span><Copy/>Possível repetição de [{source.duplicate_of}]</span>}
          {source.document_id && <span><BookMarked/>Salvo</span>}
          {source.verdict !== 'pending' && <span className={'opinion-' + source.verdict}>{verdicts[source.verdict]}</span>}
          {source.note && <span>Com anotação</span>}
        </span>
      </span>
      <ArrowRight/>
    </button>
  </article>
}

function Results({ data, operation, working }: { data: WebCase; operation: string; working: boolean }) {
  const { state } = useProject()
  const [search, setSearch] = useState('')
  const [group, chooseGroup] = useState<keyof typeof groups>('all')
  const [verdict, chooseVerdict] = useState<'all' | WebResult['verdict']>('all')
  const [provider, chooseProvider] = useState('all')
  const { coverage, results } = data
  const providers = Object.fromEntries(results.map(r => [r.provider, providerName(r.provider, state.web?.providers)]))
  const filtered = results.filter(r => {
    if (provider !== 'all' && r.provider !== provider || verdict !== 'all' && verdict !== r.verdict) return false
    if (!matches(search, r.title, r.host, r.excerpt, r.note, r.kind, r.url, providers[r.provider], r.published, publicationDate(r), ...r.flags)) return false
    switch (group) {
      case 'distinct': return r.duplicate_of == null
      case 'duplicate': return r.duplicate_of != null
      case 'flagged': return r.flags.length > 0
      case 'cited': return r.cited
      case 'saved': return !!r.document_id
      default: return true
    }
  })
  const clear = () => { setSearch(''); chooseGroup('all'); chooseVerdict('all'); chooseProvider('all') }
  const changed = search || group !== 'all' || provider !== 'all' || verdict !== 'all'
  if (!results.length) return working || data.answer ? null : <Empty title="Nenhuma fonte disponível" mood="confused" inline>
    Consulte as etapas e as limitações. Tente termos mais curtos ou outra fonte pública.
  </Empty>
  const reviewed = results.filter(s => s.verdict !== 'pending')
  return <section className="web-results" aria-label="Fontes encontradas">
    <SectionTitle title="Fontes" icon={LibraryBig} count={results.length}/>
    <dl className="web-coverage">
      <div><dt>Sem repetição</dt><dd>{coverage.distinct}</dd></div>
      <div><dt>Domínios</dt><dd>{coverage.domains}</dd></div>
      <div><dt>Data completa</dt><dd>{coverage.dated}</dd></div>
      <div><dt>Com alertas</dt><dd>{coverage.flagged}</dd></div>
    </dl>
    <p className="hint">Domínios diferentes podem reproduzir a mesma publicação. Abra um recorte para conferir a procedência, avaliar o conteúdo ou salvar uma evidência.</p>
    <WebComparison data={data} operation={operation}/>
    {!!reviewed.length && <div className="web-opinions">
      <strong>Seus pareceres</strong>
      {(['supports', 'disputes', 'unclear'] as const).map(key => {
        const count = reviewed.filter(r => r.verdict === key).length
        return count > 0 && <button key={key} className={'opinion-' + key} aria-pressed={verdict === key}
          onClick={() => chooseVerdict(verdict === key ? 'all' : key)}>{verdicts[key]} · {count}</button>
      })}
    </div>}
    <div className="filters web-filters">
      <SearchField value={search} onChange={setSearch} label="Filtrar recortes" placeholder="Título, domínio, texto ou parecer…"/>
      <Filter title="Filtrar por recorte" options={groups} value={group} onChange={chooseGroup}/>
      <Filter title="Filtrar por fonte pública" options={{ all: 'Todas as fontes', ...providers }} value={provider} onChange={chooseProvider}/>
      <Filter title="Filtrar por parecer" options={{ all: 'Todos os pareceres', ...verdicts }} value={verdict} onChange={chooseVerdict}/>
    </div>
    {changed && <div className="section-title"><small role="status">{filtered.length} de {results.length} recortes</small>
      <button className="text-link" onClick={clear}>Limpar filtros</button></div>}
    {filtered.length ? <div className="rows web-result-list">
      {filtered.map(result => <ResultCard key={result.id} source={result} operation={operation}/>)}
    </div> : <p className="web-no-hits"><SearchX/>Nenhum recorte corresponde aos filtros.</p>}
  </section>
}

function Working({ op }: { op: Operation }) {
  const waiting = op.status === 'queued'
  const paused = op.status === 'paused'
  const done = op.steps.filter(step => step.status === 'completed').length
  const current = op.steps.find(step => step.status === 'running') ?? op.steps.find(step => step.status === 'pending')
  return <div className="web-working box">
    <Contours/><Moki pose="search" mood={paused ? 'rest' : waiting ? 'idle' : 'working'}/>
    <div>
      <span className="eyebrow">{done}/{op.steps.length} etapas</span>
      <h2 role="status">{paused ? 'Pesquisa pausada' : waiting ? 'Aguardando na fila' : current?.name || 'Organizando as fontes'}</h2>
      <progress value={done} max={Math.max(op.steps.length, 1)} aria-label="Progresso da pesquisa"/>
      <p>{paused ? 'O Moki preservou as etapas concluídas.' : 'Você pode sair desta tela. A pesquisa continua enquanto o Moki estiver ativo.'}</p>
    </div>
  </div>
}

export default function WebConsole({ op, plan, controls }: { op: Operation; plan: ReactNode; controls: ReactNode }) {
  const { workspace, path, tab, project, show, stopped, state, chat } = useProject()
  const reference = useWebReferences(op)
  const { busy, error, run } = useAction()
  const exportResults = () => run(async () => {
    const data = await request<{ version: number; project_id: string; operation_id: string; web: WebCase }>(webPath(path, op.id) + '/export')
    if (data?.version !== 2 || data.project_id !== project.id || data.operation_id !== op.id || !Array.isArray(data.web?.results)) {
      throw new Error('O arquivo recebido não corresponde à pesquisa deste projeto.')
    }
    downloadText(JSON.stringify(data, null, 2), 'moki-web-' + op.id.slice(0, 8) + '.json', 'application/json')
  })
  const { web } = op
  if (!web) return <Empty title="Dados da pesquisa indisponíveis" inline mood="alert">Reabra a operação para consultar os registros locais.</Empty>
  const working = active(op) || op.status === 'paused'
  const report = workspace.reports.find(r => r.operation_id === op.id)
  const conversation = () => {
    selectWebConversation({ project_id: project.id, conversation_id: web.conversation_id })
    chat(true)
  }
  const refine = () => show({ type: 'web', seed: {
    question: op.goal, terms: web.terms, providers: web.providers, urls: web.urls,
    synthesize: web.synthesize, conversation_id: web.conversation_id,
  } })
  return <>
    {working && <Working op={op}/>}
    <div className="actions web-actions">
      {controls}
      {!working && <Button icon={RotateCcw} kind="primary" disabled={stopped} onClick={refine}>Refinar pesquisa</Button>}
      {report && <Button icon={FileCheck2} onClick={() => tab('reports', report.id)}>Abrir relatório</Button>}
      {web.conversation_id && <Button icon={MessagesSquare} onClick={conversation}>Ver conversa</Button>}
      <Button icon={Download} busy={busy} onClick={() => void exportResults()}
        title="Recortes e pareceres atuais em JSON">Exportar JSON</Button>
    </div>
    <ErrorText>{error}</ErrorText>
    {!!web.answer && <article className="box web-answer">
      <header>
        <Moki mood={web.results.length ? 'happy' : 'confused'}/><div><h2>Resposta do Moki</h2>
          <small>{web.generated ? 'Síntese com IA local' : web.results.length ? 'Leitura dos recortes' : 'Sem recortes disponíveis'} · {date(op.updated_at)}</small></div>
        <CopyText value={web.answer} label="Copiar resposta"/>
      </header>
      <Suspense fallback={<Loading/>}><MarkdownText reference={reference}>{web.answer}</MarkdownText></Suspense>
      {web.results.some(item => item.cited) && <p className="hint">Selecione um número na resposta para conferir o recorte da fonte.</p>}
    </article>}
    {!!web.notes.length && <section className="web-notes" aria-label="Limitações da pesquisa">
      <h2><CircleAlert/>O que merece atenção</h2>
      <ul>{web.notes.map((note, i) => <li key={i}>{renderReferences(note, reference)}</li>)}</ul>
    </section>}
    <details key={working ? 'working' : 'closed'} open={working && !web.results.length} className="web-process">
      <summary><Earth/>Plano e atividade<ChevronDown/></summary>
      <dl className="meta">
        {web.providers.length > 0 && <>
          <dt>Termos</dt><dd>{web.terms}</dd>
          <dt>Fontes</dt><dd>{web.providers.map(id => providerName(id, state.web?.providers)).join(', ')}</dd>
        </>}
        {web.urls.length > 0 && <><dt>Artigos</dt><dd>{web.urls.map(url => <div key={url}>{url}</div>)}</dd></>}
        <dt>Critério</dt><dd>{op.criteria}</dd>
        <dt>Início</dt><dd>{date(op.created_at, true)}</dd>
        <dt>Atualização</dt><dd>{date(op.updated_at, true)}</dd>
        <dt>IA local</dt><dd>{web.generated ? 'Síntese gerada' : web.synthesize ? 'Síntese solicitada' : 'Sem geração de texto'}</dd>
      </dl>
      {plan}
    </details>
    <Results data={web} operation={op.id} working={working}/>
    {!working && <div className="web-follow">
      <FileQuestion/><div><strong>Ficou alguma dúvida?</strong>
        <p>Continue na mesma conversa com outra pergunta e um novo plano.</p></div>
      <Button icon={Plus} disabled={stopped} onClick={() => show({ type: 'web', seed: { conversation_id: web.conversation_id } })}>Nova pesquisa</Button>
      <button className="text-link" disabled={stopped} onClick={refine}>Reutilizar plano<ArrowRight/></button>
    </div>}
  </>
}
