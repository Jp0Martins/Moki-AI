import { useId, useMemo, useRef, useState, type ReactNode } from 'react'
import { BookOpen, Columns2, History, X } from 'lucide-react'
import { Button, IconButton } from '../components/ui'
import { AskAboutSources } from '../components/WebReferences'
import { useProject } from '../context'
import { date } from '../model'
import { providerName, publicationDate, webVersions, verdicts, type WebCase, type WebEntry } from '../web'

type Pair = [WebEntry, WebEntry]
type Token = { start: number; label: string; key: string; type: 'value' | 'name' }

/** Comparação literal dos recortes locais, sem identificar pessoas ou interpretar os números. */
function tokens(text: string): Token[] {
  const pattern = /(?:R\$|US\$|[$€£])?[-+−]?\d+(?:[.,:/–-]\d+)*(?:\s?%)?|\p{Lu}[\p{L}\p{M}-]+(?:\s+(?:(?:de|dos?|das?|e)\s+)?\p{Lu}[\p{L}\p{M}-]+){0,4}/gu
  const result: Token[] = []
  for (const hit of text.matchAll(pattern)) {
    const label = hit[0]
    const type = /\d/.test(label) ? 'value' : 'name'
    if (type === 'name' && !/\s/.test(label) && !/^\p{Lu}{2,}$/u.test(label)) continue
    const key = label.normalize('NFC').replace(/\s+/g, ' ').toLowerCase()
    result.push({ start: hit.index, label, key, type })
  }
  return result
}

function highlight(text: string, own: Token[], other: Token[]) {
  const shared = new Set(other.map(item => item.key))
  const values = new Set<string>(), names = new Set<string>()
  const content: ReactNode[] = []
  let start = 0
  for (const token of own) {
    if (shared.has(token.key)) continue
    if (token.type === 'name') names.add(token.key)
    else values.add(token.key)
    content.push(text.slice(start, token.start),
      <mark key={token.start} className={'diff-' + token.type}>{token.label}</mark>)
    start = token.start + token.label.length
  }
  content.push(text.slice(start))
  return { content, values: values.size, names: names.size }
}

function Reading({ pair, historical }: { pair: Pair; historical: boolean }) {
  const { state, show } = useProject()
  const [a, b] = pair.map(item => item.source.excerpt)
  const marked = useMemo(() => {
    const first = tokens(a), second = tokens(b)
    return [highlight(a, first, second), highlight(b, second, first)]
  }, [a, b])
  return <>
    <p className="web-compare-key">O destaque indica <mark className="diff-value">números</mark> e <mark className="diff-name">possíveis nomes ou siglas</mark> encontrados em apenas um recorte.
      {' '}Diferenças de grafia, período ou unidade podem explicar o destaque. Confira o contexto antes de tirar conclusões.</p>
    <div className="web-side-by-side">
      {pair.map(({ source, operation }, i) => {
        const heading = historical ? (i ? 'Atual' : 'Anterior') : (i ? 'B' : 'A')
        const { content, values, names } = marked[i]
        return <section className="web-read" key={i} aria-label={'Recorte ' + heading + ' [' + source.number + ']'}>
          <header>
            <div className="web-byline">
              <span className="web-source-id">{heading} · [{source.number}]</span>
              <strong>{providerName(source.provider, state.web?.providers)}</strong>
            </div>
            <h4>{source.title || 'Sem título'}</h4>
            <div className="web-byline">{source.host && <span>{source.host}</span>}<span>{source.kind}</span></div>
            <small>Publicação · {publicationDate(source)}</small>
            <small>Coleta · {date(source.created_at, true)}</small>
          </header>
          <div className="web-unique" aria-live="polite">
            {a === b ? 'Recortes idênticos' : values || names
              ? <>
                {values > 0 && <span className="value-count">{values} {values === 1 ? 'número' : 'números'}</span>}
                {names > 0 && <span className="name-count">{names} {names === 1 ? 'nome ou sigla' : 'nomes ou siglas'}</span>}
              </>
              : 'Sem destaques exclusivos'}
          </div>
          <blockquote className="preserve">{source.excerpt ? content : 'Sem trecho textual.'}</blockquote>
          {(source.flags.length > 0 || source.duplicate_of != null) && <ul>
            {source.flags.map((flag, n) => <li key={n}>{flag}</li>)}
            {source.duplicate_of != null && <li>Possível repetição de [{source.duplicate_of}] nessa pesquisa.</li>}
          </ul>}
          <footer>
            <span className={'opinion-' + source.verdict}>{verdicts[source.verdict]}</span>
            <Button small icon={BookOpen} onClick={() => show({ type: 'web-source', operation, id: source.id })}>
              Abrir recorte {historical ? heading.toLowerCase() : heading} [{source.number}]
            </Button>
          </footer>
        </section>
      })}
    </div>
  </>
}

export default function WebComparison({ data, operation }: { data: WebCase; operation: string }) {
  const { workspace } = useProject()
  const panel = useId()
  const trigger = useRef<HTMLButtonElement>(null)
  const [mode, setMode] = useState<string>()
  const [ids, setIds] = useState<string[]>([])
  const sources = data.results
  const history = webVersions(workspace, operation, data)
  if (sources.length < 2 && !history.length) return null
  const first = sources.find(r => r.id === ids[0]) ?? sources[0]
  const second = sources.find(r => r.id === ids[1] && r !== first) ?? sources.find(r => r !== first)
  const selected = history.find(version => version.key === mode)
  const pair: Pair | undefined = mode === 'manual' && first && second
    ? [{ source: first, operation }, { source: second, operation }] : selected?.pair
  const toggle = (next: string, button: HTMLButtonElement) => {
    trigger.current = button
    setMode(active => active === next ? undefined : next)
  }
  const close = () => {
    setMode(undefined)
    trigger.current?.focus()
  }
  return <div className="web-comparison">
    <div className="web-compare-bar">
      {sources.length > 1 && <Button small icon={Columns2} aria-expanded={mode === 'manual'} aria-controls={panel}
        onClick={e => toggle('manual', e.currentTarget)}>Comparar recortes</Button>}
      {history.map(item => <button type="button" className="text-link" key={item.key}
        aria-expanded={mode === item.key} aria-controls={panel} onClick={e => toggle(item.key, e.currentTarget)}>
        <History/>Versões de [{item.number}] · {item.status === 'same' ? 'Mesmo conteúdo' : 'Conteúdo alterado'}
      </button>)}
    </div>
    <div id={panel} hidden={!pair}>
      {pair && <section className="web-compare-panel" aria-label={selected ? 'Comparação de versões' : 'Comparação de recortes'}>
        <div className="section-title">
          <h3>{selected ? 'Versões da mesma página' : 'Leitura lado a lado'}</h3>
          <IconButton title="Fechar comparação" icon={X} onClick={close}/>
        </div>
        {selected ? <p className="web-history-note">
          <strong>{selected.status === 'same' ? 'Mesmo conteúdo normalizado' : 'O conteúdo normalizado mudou'}</strong>
          {' '}desde a coleta de {date(selected.created_at, true)} neste projeto. O histórico compara o SHA-256 do conteúdo público.
          {' '}A pergunta de cada pesquisa pode selecionar trechos diferentes da mesma página.
        </p> : <div className="web-side-by-side web-compare-pick">
          {pair.map(({ source }, i) => <label key={i}>Recorte {i ? 'B' : 'A'}
            <select value={source.id} onChange={e => setIds(pair.map((entry, n) => n === i ? e.target.value : entry.source.id))}>
              {sources.map(option => <option key={option.id} value={option.id} disabled={option.id === pair[1-i].source.id}>
                [{option.number}] {option.title || option.host}
              </option>)}
            </select>
          </label>)}
        </div>}
        <Reading pair={pair} historical={!!selected}/>
        {!selected && pair.every(entry => entry.operation === operation) &&
          <AskAboutSources operation={operation} numbers={pair.map(entry => entry.source.number)}/>}
      </section>}
    </div>
  </div>
}
