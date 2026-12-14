import { useLayoutEffect, useMemo, useRef, useState, type RefObject } from 'react'
import {
  ArrowRight, BookMarked, CalendarDays, ChevronRight, Copy, Earth, FileSearch, History,
  LibraryBig, ListFilter, SearchX, TriangleAlert,
} from 'lucide-react'
import { Button, Empty, Filter, Heading, SearchField } from '../components/ui'
import { useProject } from '../context'
import { date, normalize, status, type Workspace } from '../model'
import { providerName, publicationDate, verdicts, webVersions, type PublicProvider } from '../web'
import '../styles/library.css'

const orders = {
  'collected-desc': 'Coleta · mais recentes',
  'collected-asc': 'Coleta · mais antigas',
  'published-desc': 'Publicação · mais recentes',
  'published-asc': 'Publicação · mais antigas',
}
const signs = {
  all: 'Todos os recortes',
  saved: 'Salvos no projeto',
  cited: 'Citados na resposta',
  flagged: 'Com alertas',
  duplicate: 'Possíveis repetições',
  versions: 'Com versão anterior',
  changed: 'Conteúdo alterado',
}
const pageSize = 18
type Filters = {
  search: string; provider: string; verdict: string; year: string
  order: keyof typeof orders; sign: keyof typeof signs
}
const initial: Filters = { search: '', provider: 'all', verdict: 'all', year: 'all', order: 'collected-desc', sign: 'all' }
export type LibraryMemory = RefObject<{
  filters?: Filters; expanded?: boolean; limit?: number; offset?: number; focus?: string; operation?: string
}>

const months = new Intl.DateTimeFormat('pt-BR', { month: 'long', year: 'numeric', timeZone: 'UTC' })
const shortMonth = new Intl.DateTimeFormat('pt-BR', { month: 'short', timeZone: 'UTC' })
const pad = (value: number) => String(value).padStart(2, '0')

/** Uma publicação é um dia de calendário. A coleta é um instante no fuso do navegador. */
function publication(raw: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(raw)) return ''
  const time = Date.parse(raw)
  return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === raw ? raw : ''
}

function indexSources(workspace: Workspace, providers?: PublicProvider[]) {
  return workspace.operations.flatMap(op => {
    if (!op.web || op.kind !== 'web') return []
    const versions = new Map(webVersions(workspace, op.id, op.web).map(item => [item.number, item.status]))
    return op.web.results.map(source => {
      const when = new Date(source.created_at)
      const collected = Number.isFinite(when.getTime())
        ? [when.getFullYear(), pad(when.getMonth() + 1), pad(when.getDate())].join('-') : ''
      const published = publication(source.published)
      const provider = providerName(source.provider, providers)
      const text = normalize([
        op.goal, op.web?.terms, provider, source.title, source.excerpt, source.note, source.kind, source.host,
        source.url, source.published, publicationDate(source), collected, verdicts[source.verdict], ...source.flags,
      ].join(' '))
      return {
        id: op.id + '/' + source.id, op, source, provider, text, published, collected,
        time: when.getTime() || 0, version: versions.get(source.number),
      }
    })
  })
}
type Entry = ReturnType<typeof indexSources>[number]

function filterSources(entries: Entry[], filters: Filters) {
  const { search, provider, verdict, year, sign, order } = filters
  const terms = normalize(search).split(/\s+/).filter(Boolean)
  const filtered = entries.filter(({ source, published, version, text }) => {
    if (provider !== 'all' && provider !== source.provider || verdict !== 'all' && verdict !== source.verdict) return false
    if (year !== 'all' && year !== (published ? 'year-' + published.slice(0,4) : 'unknown')) return false
    if (!terms.every(word => text.includes(word))) return false
    switch (sign) {
      case 'flagged': return !!source.flags.length
      case 'duplicate': return source.duplicate_of != null
      case 'saved': return !!source.document_id
      case 'cited': return source.cited
      case 'versions': return !!version
      case 'changed': return version === 'changed'
      default: return true
    }
  })
  const byPublication = order.startsWith('published')
  const direction = order.endsWith('desc') ? -1 : 1
  return filtered.sort((a, b) => {
    const first = byPublication ? a.published : a.collected
    const second = byPublication ? b.published : b.collected
    if (!first !== !second) return first ? -1 : 1
    const difference = byPublication ? first.localeCompare(second) : a.time - b.time
    return difference * direction || b.time - a.time || a.source.number - b.source.number
  })
}

function snippet(text: string, term: string) {
  const query = normalize(term).split(/\s+/).filter(Boolean)
  const content = text.replace(/\s+/g, ' ').trim()
  const folded = normalize(content)
  const index = query.map(word => folded.indexOf(word)).find(i => i >= 0) ?? 0
  const start = Math.max(0, index - 45)
  return (start ? '… ' : '') + content.slice(start, start + 220) + (start + 220 < content.length ? '…' : '')
}

function LibraryRow({ entry, published, search, open }: {
  entry: Entry; published: boolean; search: string; open: () => void
}) {
  const { show } = useProject()
  const { source, op, provider, version } = entry
  const day = published ? entry.published : entry.collected
  const publishedLabel = 'Publicação · ' + publicationDate(source)
  const collectedLabel = 'Coleta · ' + date(source.created_at, true)
  const title = source.title || 'Sem título'
  return <li className="library-row">
    <span className="library-stamp" title={published ? publishedLabel : collectedLabel} aria-hidden="true">
      {day ? <><b>{day.slice(8)}</b>{shortMonth.format(Date.parse(day)).replace('.', '')}</> : <b>—</b>}
    </span>
    <article>
      <button type="button" className="library-open"
        onClick={() => show({ type: 'web-source', operation: op.id, id: source.id })}>
        <span className="sr-only">Abrir recorte</span>
        <span className="web-byline">
          <span className="web-source-id">[{source.number}]</span><strong>{provider}</strong>
          {source.host && <span>{source.host}</span>}
          <ChevronRight/>
        </span>
        <strong className="library-title">{title}</strong>
        {source.excerpt && <span className="library-excerpt clamp">{snippet(source.excerpt, search)}</span>}
        <span className="library-dates">
          <span className={published ? 'sr-only' : undefined}>{publishedLabel}</span>
          <span className={published ? undefined : 'sr-only'}>{collectedLabel}</span>
        </span>
        <span className="web-tags">
          {source.kind && <span>{source.kind}</span>}
          {source.verdict !== 'pending' && <span className={'opinion-' + source.verdict}>{verdicts[source.verdict]}</span>}
          {source.document_id && <span><BookMarked/>Salvo</span>}
          {version && <span className="library-version"><History/>{version === 'changed' ? 'Conteúdo alterado' : 'Mesmo conteúdo'}</span>}
          {source.duplicate_of != null && <span><Copy/>Possível repetição de [{source.duplicate_of}]</span>}
          {source.flags.length > 0 && <span className="is-flagged"><TriangleAlert/>{source.flags.length === 1 ? '1 alerta' : source.flags.length + ' alertas'}</span>}
          {op.status !== 'completed' && <span>{status[op.status]}</span>}
        </span>
      </button>
      <button type="button" className="library-investigation" aria-label={'Abrir pesquisa ' + op.goal + ' · recorte [' + source.number + ']'}
        title={op.goal} onClick={open} data-entry={entry.id}>
        <FileSearch/><span className="truncate">{op.goal}</span><ArrowRight/>
      </button>
    </article>
  </li>
}

export default function Library({ memory }: { memory: LibraryMemory }) {
  const { workspace, state, stopped, show, tab } = useProject()
  const [filters, setFilters] = useState(memory.current.filters || initial)
  const [expanded, setExpanded] = useState(!!memory.current.expanded)
  const [limit, setLimit] = useState(memory.current.limit || pageSize)
  const root = useRef<HTMLDivElement>(null)
  const collection = useMemo(() => indexSources(workspace, state.web?.providers), [workspace, state.web?.providers])
  const entries = useMemo(() => filterSources(collection, filters), [collection, filters])
  const published = filters.order.startsWith('published')
  const total = entries.length
  const selected = [filters.provider, filters.verdict, filters.year, filters.sign].filter(v => v !== 'all').length
  const filtered = !!(selected || filters.search.trim())
  const update = (next: Partial<Filters>) => { setLimit(pageSize); setFilters(prev => ({ ...prev, ...next })) }
  const clear = () => update({ ...initial, order: filters.order })
  const providers = Object.fromEntries(collection.map(row => [row.source.provider, row.provider]))
  const years = [...new Set(collection.filter(row => row.published).map(row => row.published.slice(0,4)))].sort().reverse()
  const dateOptions = Object.fromEntries(years.map(year => ['year-' + year, year]))
  const groups = new Map<string, Entry[]>()
  for (const entry of entries.slice(0,limit)) {
    const key = (published ? entry.published : entry.collected).slice(0,7)
    const group = groups.get(key)
    if (group) group.push(entry)
    else groups.set(key, [entry])
  }
  useLayoutEffect(() => {
    Object.assign(memory.current, { filters, expanded, limit })
  }, [memory, filters, expanded, limit])
  useLayoutEffect(() => {
    const main = root.current?.closest('main')
    if (!main) return
    main.scrollTop = memory.current.offset || 0
    if (memory.current.operation && memory.current.focus) {
      const target = Array.from(main.querySelectorAll<HTMLButtonElement>('.library-investigation'))
        .find(button => button.dataset.entry === memory.current.focus)
      target?.focus({ preventScroll: true })
    }
    return () => { memory.current.offset = main.scrollTop }
  }, [memory])
  const open = (entry: Entry) => {
    memory.current.operation = entry.op.id
    memory.current.focus = entry.id
    tab('operations', entry.op.id)
  }
  const plan = state.web && <Button icon={Earth} disabled={stopped} onClick={() => show({ type: 'web' })}>Pesquisa web</Button>
  return <div className="library" ref={root}>
    <Heading pose="search" mood="curious" title="Biblioteca de fontes" description="Consulte os recortes deste projeto sem acessar a internet.">
      {collection.length > 0 && plan}
    </Heading>
    {!collection.length ? <Empty title="Ainda não há recortes" pose="search" mood="curious" action={plan}>
      As fontes de cada pesquisa web vão aparecer aqui, organizadas por data.
    </Empty> : <>
      <dl className="library-counts" aria-label="Resumo da seleção">
        <div><dt>Recortes</dt><dd>{total}</dd></div>
        <div><dt>Pesquisas</dt><dd>{new Set(entries.map(e => e.op.id)).size}</dd></div>
        <div><dt>Domínios</dt><dd>{new Set(entries.map(e => e.source.host).filter(Boolean)).size}</dd></div>
        <div><dt>Data completa</dt><dd>{entries.filter(e => e.published).length}</dd></div>
      </dl>
      <div className="library-criteria">
        <div className="library-tools">
          <SearchField label="Buscar na biblioteca" placeholder="Texto, título, domínio ou pergunta…" value={filters.search}
            onChange={search => update({ search })}/>
          <Button icon={ListFilter} aria-expanded={expanded} aria-controls="library-filters" onClick={() => setExpanded(open => !open)}>
            Filtros{selected > 0 && <span aria-hidden="true">{selected}</span>}
          </Button>
          <Filter title="Ordenar biblioteca" value={filters.order} options={orders} onChange={order => update({ order })}/>
        </div>
        <div className="library-filters" id="library-filters" hidden={!expanded}>
          <label>Fonte pública<Filter title="Fonte pública" options={{ all: 'Todas as fontes', ...providers }}
            value={filters.provider} onChange={provider => update({ provider })}/></label>
          <label>Parecer<Filter title="Parecer" options={{ all: 'Todos os pareceres', ...verdicts }}
            value={filters.verdict} onChange={verdict => update({ verdict })}/></label>
          <label>Ano de publicação<Filter title="Ano de publicação" value={filters.year}
            options={{ all: 'Todos os anos', ...dateOptions, unknown: 'Sem data completa' }} onChange={year => update({ year })}/></label>
          <label>Indicador<Filter title="Indicador" options={signs}
            value={filters.sign} onChange={sign => update({ sign })}/></label>
          <p className="hint">Uma possível repetição refere-se à própria pesquisa. As versões comparam o conteúdo da mesma página em coletas diferentes. Confira os recortes antes de interpretar mudanças.</p>
        </div>
        <div className="section-title library-summary">
          <p role="status">{filtered ? total + ' de ' + collection.length + ' recortes' : 'Cronologia por ' + (published ? 'publicação' : 'coleta')}
            {published && entries.some(item => !item.published) && ' · Sem data completa no fim'}</p>
          {filtered && <button className="text-link" type="button" onClick={clear}>Limpar filtros</button>}
        </div>
      </div>
      {Array.from(groups, ([month, rows]) => <section key={month} className="library-period">
        <h2><CalendarDays/>{month ? months.format(Date.parse(month + '-01')) : 'Sem data completa'}</h2>
        <ol>{rows.map(row => <LibraryRow entry={row} key={row.id} published={published} search={filters.search} open={() => open(row)}/>)}</ol>
      </section>)}
      {!total && <p className="web-no-hits"><SearchX/>Nenhum recorte corresponde aos filtros.</p>}
      {total > limit && <Button className="library-more" icon={LibraryBig} onClick={() => setLimit(old => old + pageSize)}>
        Mostrar mais recortes ({limit} de {total})
      </Button>}
    </>}
  </div>
}
