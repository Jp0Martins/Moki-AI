import { useState } from 'react'
import { BookMarked, Check, CircleAlert, ExternalLink, FileText, LibraryBig, Plus, Save } from 'lucide-react'
import { post, refresh, request } from '../api'
import { AskAboutSources } from '../components/WebReferences'
import { useAction, useProject } from '../context'
import { date } from '../model'
import { providerName, publicationDate, publicLink, verdicts, webPath, type WebResult } from '../web'
import { Button, Dialog, Digest, ErrorText } from '../components/ui'

export default function SourcePanel({ operation, id }: { operation: string; id: string }) {
  const { workspace, show } = useProject()
  const op = workspace.operations.find(item => item.kind === 'web' && item.id === operation)
  const source = op?.web?.results.find(item => item.id === id)
  if (!op?.web || !source) return <Dialog title="Fonte indisponível" onClose={() => show(null)}>
    <p>Este recorte não está disponível no projeto selecionado.</p>
  </Dialog>
  return <Source operation={operation} question={op.goal} conversation={op.web.conversation_id} source={source}
    original={op.web.results.find(item => item.number === source.duplicate_of)}/>
}

type Opinion = Pick<WebResult, 'verdict' | 'note'>

function Source({ operation, source, original, question, conversation }: {
  operation: string; source: WebResult; original?: WebResult; question: string; conversation: string
}) {
  const { state, path, show, locked, stopped } = useProject()
  const { run, error, busy, setError } = useAction()
  const [editing, setEditing] = useState<Opinion>()
  const [previous, setPrevious] = useState<Opinion>()
  const [status, setStatus] = useState('')
  const [task, setTask] = useState<'opinion' | 'save'>()
  const [discard, setDiscard] = useState(false)
  const url = publicLink(source.url)
  const resource = webPath(path, operation, source.id)
  const { verdict, note } = editing ?? source
  const changed = verdict !== source.verdict || note !== source.note
  const conflict = changed && previous && (previous.verdict !== source.verdict || previous.note !== source.note)
  const modify = (next: Partial<Opinion>) => {
    setStatus('')
    setError('')
    setDiscard(false)
    if (!editing) setPrevious({ verdict, note })
    setEditing({ verdict, note, ...next })
  }
  const reset = () => { setEditing(undefined); setPrevious(undefined); setError(''); setDiscard(false) }
  const save = (which: 'opinion' | 'save') => run(async () => {
    if (locked || which === 'save' && stopped || which === 'opinion' && (!changed || conflict)) return
    setStatus('')
    setTask(which)
    try {
      if (which === 'save') {
        await post(resource + '/save')
      } else {
        await request(resource, { method: 'PATCH', body: { verdict, note: note.trim() } })
      }
      await refresh()
      if (which === 'opinion') reset()
      setStatus(which === 'opinion' ? 'Parecer registrado.' : 'Arquivo e evidência salvos neste projeto.')
    } finally { setTask(undefined) }
  })
  const close = () => {
    if (changed) { setDiscard(true); return }
    show(null)
  }
  const canFollow = url && state.web?.reader && ['article', 'ibge', 'gdelt'].includes(source.provider)
    && url.length <= 500 && !/[?#]/.test(url) && new URL(url).pathname !== '/' && !url.slice(8).includes('://')
  const follow = () => {
    if (!url || !canFollow || stopped || changed) return
    show({ type: 'web', seed: { question, conversation_id: conversation, urls: [url], providers: [] } })
  }
  return <Dialog title={'Fonte [' + source.number + ']'} onClose={close} busy={busy} className="web-source wide" focus=".dialog-heading button">
    <div className="stack">
      {discard && <div className="notice web-discard" role="alert">
        <p>Há alterações sem salvar. Deseja fechar mesmo assim?</p>
        <div className="actions">
          <Button small onClick={() => setDiscard(false)}>Continuar editando</Button>
          <Button small kind="danger" onClick={() => show(null)}>Descartar e fechar</Button>
        </div>
      </div>}
      <header>
        <div className="web-byline">
          <strong>{providerName(source.provider, state.web?.providers)}</strong>
          {source.kind && <span>{source.kind}</span>}
          {source.cited && <span>Citada na resposta</span>}
        </div>
        <h3>{source.title || 'Sem título'}</h3>
        {url ? <a className="web-outbound" href={url} target="_blank" rel="noopener noreferrer nofollow" referrerPolicy="no-referrer">
          <span>{url}</span><ExternalLink/></a> : <p className="hint">Sem link HTTPS público disponível.</p>}
        <div className="web-byline"><span>Publicação · {publicationDate(source)}</span><span>Coleta · {date(source.created_at, true)}</span></div>
      </header>
      <div>
        <div className="section-title">
          <h3>Recorte coletado</h3>
          {canFollow && <button type="button" className="text-link" disabled={changed || stopped || busy}
            onClick={follow} title="Preparar uma nova prévia para o artigo da fonte">
            <FileText/>{source.provider === 'article' ? 'Reler esta página' : 'Ler esta página'}
          </button>}
        </div>
        <blockquote className="web-excerpt preserve" tabIndex={0}>{source.excerpt || 'A fonte não disponibilizou um trecho textual.'}</blockquote>
        <details className="web-digest">
          <summary>SHA-256 do recorte</summary><Digest value={source.sha256}/>
          <p className="hint">O código identifica o texto arquivado. A página original pode mudar depois da coleta.</p>
        </details>
        {source.content_sha256 && <details className="web-digest">
          <summary>SHA-256 do conteúdo da página</summary><Digest value={source.content_sha256}/>
          <p className="hint">Identifica o conteúdo público normalizado na coleta, antes de selecionar o recorte. Uma nova pergunta pode selecionar outro trecho da mesma página.</p>
        </details>}
      </div>
      {(!!source.flags.length || source.duplicate_of != null) && <div className="web-notes">
        <h3><CircleAlert/>Pontos de atenção</h3>
        <ul>
          {source.flags.map((flag, i) => <li key={i}>{flag}</li>)}
          {source.duplicate_of != null && <li>Possível repetição da fonte {original
            ? <button className="text-link" disabled={changed || busy} onClick={() => show({ type: 'web-source', operation, id: original.id })}>[{original.number}]</button>
            : '[' + source.duplicate_of + ']'}.</li>}
        </ul>
      </div>}
      <div className="web-source-save">
        <div className="actions">
          <AskAboutSources operation={operation} numbers={[source.number]} disabled={changed || busy}/>
          {source.document_id && source.evidence_id ? <>
            <Button small icon={FileText} disabled={changed || busy} onClick={() => show({ type: 'file', id: source.document_id! })}>Abrir arquivo</Button>
            <Button small icon={LibraryBig} disabled={changed || busy} onClick={() => show({ type: 'evidence', id: source.evidence_id! })}>Abrir evidência</Button>
          </> : <Button small icon={BookMarked} disabled={stopped || busy} busy={task === 'save'} onClick={() => void save('save')}>Salvar arquivo e evidência</Button>}
        </div>
        <p className="hint">Ao salvar, o projeto guarda o recorte em texto e o vincula a uma evidência. Não há nova consulta ao site.</p>
      </div>
      <div className="web-opinion">
        <h3>Seu parecer</h3>
        <p>{question}</p>
        <label>Relação com a pergunta
          <select aria-label="Relação com a pergunta" disabled={locked || busy} value={verdict} onChange={e => modify({ verdict: e.target.value as WebResult['verdict'] })}>
            {Object.entries(verdicts).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label>Anotação <small>{note.length}/600</small>
          <textarea disabled={locked || busy} rows={3} maxLength={600} value={note} onChange={e => modify({ note: e.target.value })}
            placeholder="Que evidências sustentam sua leitura? O que ainda precisa ser verificado?"/>
        </label>
        <p className="hint">Sua avaliação fica no projeto e na exportação JSON. O relatório original preserva o resultado da consulta.</p>
        {conflict && <ErrorText>O parecer mudou em outra janela. Copie a sua anotação e recarregue o registro antes de editar novamente.</ErrorText>}
        {changed && <div className="actions">
          <Button small icon={Save} kind="primary" disabled={locked || busy || !!conflict} busy={task === 'opinion'}
            onClick={() => void save('opinion')}>Salvar parecer</Button>
          <Button small kind="quiet" disabled={busy} onClick={reset}>{conflict ? 'Recarregar parecer' : 'Desfazer'}</Button>
        </div>}
      </div>
      <ErrorText>{error}</ErrorText>
      {status && <p className="web-saved" role="status"><Check/>{status}</p>}
      <div className="dialog-actions">
        <Button kind="quiet" disabled={busy} onClick={close}>Fechar fonte</Button>
        <Button icon={Plus} disabled={busy || stopped || changed}
          onClick={() => show({ type: 'web', seed: { conversation_id: conversation, question: source.title.slice(0,500) } })}>
          Pesquisar este tema
        </Button>
      </div>
    </div>
  </Dialog>
}
