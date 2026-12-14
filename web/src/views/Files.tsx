import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  ChevronRight, CloudUpload, Download, FileCode, FileSpreadsheet, FileText, Microscope, Plus, ShieldCheck, Text, Upload, X,
} from 'lucide-react'
import { endpoint, post, refresh, request } from '../api'
import { useAction, useProject } from '../context'
import { date, isLab, matches, size, type Doc, type TextRange } from '../model'
import { Button, Dialog, DialogActions, Digest, Empty, ErrorText, Heading, IconButton, Loading, SearchField, Source } from '../components/ui'

export function FileIcon({ name }: { name: string }) {
  const ext = name.split('.').at(-1)?.toLowerCase() || ''
  const Icon = ext === 'csv' ? FileSpreadsheet : ['json', 'xml', 'html', 'rss', 'atom'].includes(ext) ? FileCode : FileText
  return <span className={'tile-icon file-' + (ext === 'csv' ? 'sheet' : ext === 'pdf' ? 'pdf' : 'text')}><Icon/></span>
}

export function FileRows({ items }: { items: Doc[] }) {
  const { show } = useProject()
  return <div className="rows file-rows">
    {items.map(doc => <button key={doc.id} className="row-main" onClick={() => show({ type: 'file', id: doc.id })}>
      <FileIcon name={doc.name}/>
      <span className="row-label"><strong className="truncate">{doc.name}</strong>
        <small className="truncate">{size(doc.size)} · {doc.source || 'Importação local'}</small></span>
      <time dateTime={doc.created_at}>{date(doc.created_at)}</time>
      <ChevronRight/>
    </button>)}
  </div>
}

export function FilesView() {
  const { workspace, show, stopped } = useProject()
  const [term, setTerm] = useState('')
  const docs = workspace.documents
  const filtered = docs.filter(d => matches(term, d.name, d.source, d.sha256, d.preview))
  const used = docs.reduce((sum, d) => sum + d.size, 0)
  return <section className="stack">
    <Heading title="Arquivos" description="Consulte originais, fontes e texto extraído.">
      {docs.length > 0 && <Button icon={ShieldCheck} onClick={() => show({ type: 'hygiene' })}>Higiene de metadados</Button>}
      <Button kind="primary" icon={Upload} disabled={stopped} onClick={() => show({ type: 'upload' })}>Importar arquivo</Button>
    </Heading>
    <div className="filters">
      {docs.length > 0 && <SearchField label="Filtrar arquivos" placeholder="Nome, origem, hash ou prévia" value={term} onChange={setTerm}/>}
      <span className="meta-inline">{docs.length}/64 arquivos · {size(used)} de 64 MiB</span>
    </div>
    {filtered.length ? <FileRows items={filtered}/> : term
      ? <Empty title="Nenhum arquivo encontrado" action={<Button onClick={() => setTerm('')}>Limpar busca</Button>}/>
      : <Empty title="Traga sua primeira fonte" mood="curious">Escolha um arquivo ou cole um texto para começar. Cada original recebe uma identificação SHA-256.</Empty>}
  </section>
}

export function UploadForm({ onImported, onCancel }: { onImported?: (file: Pick<Doc,'id' | 'name'>) => void; onCancel?: () => void }) {
  const { state, path, show, notify, stopped } = useProject()
  const { run, error, busy, setError } = useAction()
  const [source, setSource] = useState('')
  const [paste, setPaste] = useState(false)
  const [name, setName] = useState('nota.txt')
  const [content, setContent] = useState('')
  const [file, setFile] = useState<File>()
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const extensions = state.extensions.map(ext => ext.startsWith('.') ? ext : '.' + ext)
  const choose = (files: FileList | null) => {
    if (!files || files.length < 1) return
    if (files.length !== 1) { setError('Importe um arquivo por vez.'); return }
    setFile(files[0])
    setError('')
  }
  const close = () => onCancel ? onCancel() : show(null)
  const submit = () => run(async () => {
    const doc = paste ? new File([content], name.trim(), { type: 'text/plain' }) : file
    if (!doc || !doc.size) throw new Error('Escolha um arquivo com conteúdo.')
    if (doc.size > 4 * 1024 * 1024) throw new Error('O arquivo ultrapassa o limite de 4 MiB.')
    if (!extensions.some(ext => doc.name.toLowerCase().endsWith(ext))) throw new Error('Extensão não aceita. Confira os formatos permitidos.')
    const form = new FormData()
    form.append('file', doc)
    form.append('source', source.trim())
    const result = await post<Pick<Doc,'id'>>(path + '/documents', form)
    await refresh()
    if (onImported) onImported({ id: result.id, name: doc.name })
    else close()
    notify('Arquivo adicionado ao projeto.')
  })
  return <Dialog title="Importar arquivo" subtitle="Somente materiais autorizados. Remova credenciais e dados sensíveis antes da importação." onClose={close} busy={busy}>
    <form className="form" onSubmit={e => { e.preventDefault(); void submit() }}>
      <div className="choices">
        <button type="button" aria-pressed={!paste} onClick={() => { setPaste(false); setError('') }}><Upload/>Escolher arquivo</button>
        <button type="button" aria-pressed={paste} onClick={() => { setPaste(true); setError('') }}><Text/>Colar texto</button>
      </div>
      {paste ? <>
        <label>Nome com extensão<input required maxLength={180} value={name} onChange={e => setName(e.target.value)} placeholder="fonte.txt"/></label>
        <label>Conteúdo<textarea required rows={7} maxLength={100000} value={content} onChange={e => setContent(e.target.value)} placeholder="Cole um trecho do material autorizado."/></label>
      </> : <>
        <input hidden type="file" accept={extensions.join(',')} ref={input} onChange={e => { choose(e.target.files); e.target.value = '' }}/>
        <div className={'drop-zone' + (over ? ' over' : '')}
          onDrop={e => { e.preventDefault(); choose(e.dataTransfer.files); setOver(false) }}
          onDragOver={e => { e.preventDefault(); setOver(true) }}
          onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(false) }}>
          {file ? <div className="file-selected"><FileIcon name={file.name}/><div><strong>{file.name}</strong><small>{size(file.size)}</small></div>
            <IconButton title="Remover da seleção" icon={X} onClick={() => setFile(undefined)}/></div> :
            <button type="button" onClick={() => input.current?.click()}><CloudUpload/><strong>Arraste ou selecione um arquivo</strong>
              <small>Até 4 MiB por arquivo</small></button>}
        </div>
      </>}
      <p className="hint">{extensions.join(' · ')}. Até 100 mil caracteres de texto.</p>
      <label>Origem <small>Opcional</small><input maxLength={500} value={source} onChange={e => setSource(e.target.value)}
        placeholder="Autor, publicação ou URL de referência" autoComplete="off"/></label>
      <DialogActions onClose={close} submit="Importar" icon={Upload} error={error} busy={busy} disabled={stopped || (paste ? !content.trim() : !file)}/>
    </form>
  </Dialog>
}

function Preview({ text, range }: { text: string; range?: TextRange }) {
  const [term, setTerm] = useState('')
  const area = useRef<HTMLPreElement>(null)
  const excerpt = useMemo(() => {
    if (!range) return
    // O servidor conta pontos de código Unicode. String.slice usaria unidades UTF-16.
    const chars = Array.from(text)
    const { position, length } = range
    if (!Number.isSafeInteger(position) || !Number.isSafeInteger(length)
      || position < 0 || length <= 0 || position + length > chars.length) return
    return [chars.slice(0, position), chars.slice(position, position + length), chars.slice(position + length)]
      .map(part => part.join(''))
  }, [text, range])
  const pieces = useMemo(() => {
    if (!term.trim()) return excerpt || [text]
    const escaped = term.trim().replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    return text.split(new RegExp('(' + escaped + ')', 'giu'))
  }, [term, text, excerpt])
  useEffect(() => {
    const box = area.current
    const mark = box?.querySelector('mark')
    if (box && mark && excerpt && !term.trim()) {
      box.scrollTop += mark.getBoundingClientRect().top - box.getBoundingClientRect().top - 28
    }
  }, [term, excerpt])
  return <section className="preview">
    {range && <p className="hint excerpt-hint">{excerpt
      ? <>Trecho de contexto · posição {range.position} a partir de zero · {range.length} caractere{range.length === 1 ? '' : 's'}.
        {term.trim() && <button className="text-link" onClick={() => setTerm('')}>Voltar ao trecho</button>}</>
      : 'Não foi possível localizar o trecho de contexto no texto extraído.'}</p>}
    <div className="filters">
      <SearchField label="Buscar no texto extraído" value={term} onChange={setTerm}/>
      {term && <small aria-live="polite">{Math.floor(pieces.length / 2)} ocorrência(s)</small>}
    </div>
    <pre ref={area} tabIndex={0}>{pieces.length > 1501 ? text : pieces.map((piece, i) => i % 2 ? <mark key={i}>{piece}</mark> : piece)}</pre>
    {pieces.length > 1501 && <small>Refine a busca para destacar até 750 ocorrências.</small>}
  </section>
}

export function FileDialog({ id, range }: { id: string; range?: TextRange }) {
  const { workspace, show, path, stopped, locked } = useProject()
  const file = workspace.documents.find(d => d.id === id)
  const url = path + '/documents/' + encodeURIComponent(id)
  const query = useQuery({ queryKey: ['moki', 'file', path, id], enabled: !!file, queryFn: ({ signal }) => request<Doc & { text: string }>(url, { signal }) })
  return <Dialog title={file?.name || 'Arquivo indisponível'} onClose={() => show(null)} className="large" focus="button">
    {file && <div className="stack">
      <dl className="meta">
        <dt>Importação</dt><dd>{date(file.created_at, true)} · {size(file.size)}</dd>
        <dt>Origem</dt><dd><Source value={file.source || 'Importação local'}/></dd>
        <dt>SHA-256</dt><dd><Digest value={file.sha256}/></dd>
      </dl>
      <div className="actions">
        <a className="btn small secondary" href={endpoint + url + '/download'} download><Download/>Baixar original</a>
        <Button small disabled={locked} icon={Plus} onClick={() => show({ type: 'finding', doc: id })}>Registrar evidência</Button>
        <Button small disabled={stopped} icon={Microscope} onClick={() => show({ type: 'operation', doc: id })}>Pesquisar</Button>
        {isLab(file.name) && <Button small disabled={stopped} icon={ShieldCheck} onClick={() => show({ type: 'operation', doc: id, kind: 'security' })}>Auditar</Button>}
      </div>
      {query.data ? <Preview text={query.data.text} range={range}/> : query.isError ? <ErrorText>{query.error.message}</ErrorText> : <Loading/>}
    </div>}
  </Dialog>
}

