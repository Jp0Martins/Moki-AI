import {
  createContext, lazy, Suspense, useContext, useEffect, useRef, useState, type ReactNode,
} from 'react'
import { ArrowRight, ArrowUp, Bot, ChevronDown, Cloud, Cpu, Earth, FileText, LibraryBig, MessagesSquare, PanelRightClose, Plus, Sparkles, Waypoints, X } from 'lucide-react'
import { ApiError, post, projectPath, refresh } from '../api'
import { useAction, useApp, useProject } from '../context'
import { active, date, status, type Conversation, type Message, type MessageReference, type Model } from '../model'
import { asksForWeb, focusedConversation, webChatEvent, type OpenWebChat, type WebFocus } from '../web'
import { useWebReferences } from './WebReferences'
import { OpenAIReview, type ReviewRequest } from './OpenAIReview'
import { CopyText, ErrorText, IconButton, Moki } from './ui'

const MarkdownText = lazy(() => import('./Markdown'))

function useConversation() {
  const { workspace, notify, state, hasChat, online } = useApp()
  const [selected, select] = useState('')
  const [webMode, pickWeb] = useState(false)
  const [model, pickModel] = useState<Model>('local')
  const [focus, setFocus] = useState<WebFocus>()
  // Os rascunhos de perguntas locais nunca alimentam a prévia externa ou o planejador web.
  const [questions, setQuestions] = useState<Record<string, string>>({})
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [pending, setPending] = useState('')
  const { run, error, busy, setError } = useAction()
  const conversation = selected ? workspace?.conversations.find(c => c.id === selected) : workspace?.conversations[0]
  const key = conversation?.id || 'new'
  const focusKey = focus ? JSON.stringify([key, focus.web_operation_id, ...focus.web_numbers]) : ''
  const focusReady = !!focus && !!conversation && state.models.local && !webMode && model === 'local'
    && focusedConversation(workspace, focus) === conversation.id
  const draft = (focus ? questions[focusKey] : drafts[key]) || ''
  const setDraft = (value: string) => {
    if (focus) setQuestions(d => ({ ...d, [focusKey]: value }))
    else setDrafts(d => ({ ...d, [key]: value }))
    setError('')
  }
  const clearFocus = () => { setFocus(undefined); setError('') }
  const setModel = (next: Model) => { clearFocus(); pickModel(next) }
  const setWebMode = (next: boolean) => { clearFocus(); pickWeb(next) }
  const choose = (id: string) => { select(id); setWebMode(false) }

  useEffect(() => {
    if (!hasChat) setFocus(undefined)
  }, [hasChat])

  useEffect(() => {
    const open = (event: Event) => {
      const detail = (event as CustomEvent<OpenWebChat>).detail
      if (!detail || !workspace || detail.project_id !== workspace.project.id) return
      if (detail.focus) {
        if (busy || !state.models.local || !online || workspace.project.archived || state.emergency
          || !detail.conversation_id || focusedConversation(workspace, detail.focus) !== detail.conversation_id) {
          event.preventDefault()
          notify(busy ? 'Aguarde a resposta atual para selecionar outros recortes.' : 'Os recortes estão indisponíveis para a conversa local.', true)
          return
        }
        choose(detail.conversation_id)
        pickModel('local')
        setFocus(detail.focus)
        return
      }
      const draftKey = detail.draftKey
      if (draftKey) setDrafts(d => ({ ...d, [draftKey]: '' }))
      choose(detail.conversation_id)
    }
    window.addEventListener(webChatEvent, open)
    return () => window.removeEventListener(webChatEvent, open)
  }, [workspace, busy, state.models.local, online, state.emergency, notify])

  const send = (fingerprint?: string) => run(async () => {
    const approved = model === 'openai' && !!fingerprint
    if (!workspace || !draft.trim() || model === 'openai' && !approved) return
    const content = draft.trim()
    const path = projectPath(workspace.project.id) + '/conversations'
    if (focus) {
      if (!focusReady || fingerprint || !conversation || !online || workspace.project.archived || state.emergency) return
      setPending(content)
      try {
        await post(path + '/' + encodeURIComponent(conversation.id) + '/messages', {
          content, model: 'local', approved: false,
          web_operation_id: focus.web_operation_id, web_numbers: focus.web_numbers,
        })
        setQuestions(d => { const copy = { ...d }; delete copy[focusKey]; return copy })
        setFocus(undefined)
        await refresh()
        if (!document.querySelector('.chat-shell')) notify('O Moki respondeu no projeto.')
      } finally {
        setPending('')
      }
      return
    }
    let cid = conversation?.id
    setPending(content)
    try {
      if (!cid) {
        const created = await post<Conversation>(path, { title: Array.from(content.replace(/\s+/g, ' ')).slice(0, 78).join('') })
        cid = created.id
        await refresh()
        select(cid)
      }
      try {
        await post(path + '/' + cid + '/messages', { content, model, approved, fingerprint })
      } catch (err) {
        if (approved && err instanceof ApiError && err.status === 409) {
          throw new Error(err.message + ' Confira os recursos e revise a nova prévia antes de autorizar outro envio.')
        }
        throw err
      }
      await refresh()
      setDrafts(d => ({ ...d, [key]: '', [cid!]: '' }))
      if (!document.querySelector('.chat-shell')) notify('O Moki respondeu no projeto.')
    } catch (err) {
      if (cid) setDrafts(d => ({ ...d, [key]: '', [cid!]: draft }))
      void refresh()
      throw err
    } finally {
      setPending('')
    }
  })
  return {
    conversation, model, setModel, webMode, setWebMode, pending, draft, setDraft,
    choose, key, busy, error, send, focus, focusKey, focusReady, clearFocus,
  }
}

const ChatContext = createContext<ReturnType<typeof useConversation> | null>(null)
export function ChatProvider({ children }: { children: ReactNode }) {
  return <ChatContext.Provider value={useConversation()}>{children}</ChatContext.Provider>
}

function ContextSources({ sources }: { sources: MessageReference[] }) {
  const { chat, show, workspace } = useProject()
  return <section className="context-sources" aria-label="Trechos de contexto">
    <strong>Trechos de contexto</strong>
    <p>Disponíveis ao modelo. Não são citações confirmadas. As posições começam em zero.</p>
    {sources.map(({ document_id, name, position, length }) => {
      const file = workspace.documents.find(d => d.id === document_id)
      return <button key={document_id + ':' + position} disabled={!file} onClick={() => {
        if (!file) return
        if (window.matchMedia('(max-width: 1120px)').matches) chat(false)
        show({ type: 'file', id: file.id, range: { position, length } })
      }}>
        <FileText/><span><strong>{file?.name || name}</strong>
          <small>{file ? 'Posição ' + position + ' · ' + length + (length === 1 ? ' caractere' : ' caracteres') : 'Arquivo indisponível'}</small>
        </span>
      </button>
    })}
  </section>
}

function MessageBlock({ message }: { message: Message }) {
  const { chat, show, stopped, tab, workspace } = useProject()
  const operation = workspace.operations.find(op => op.kind === 'web' && op.id === message.operation_id)
  const reference = useWebReferences(operation)
  const useAsGoal = () => {
    if (stopped) return
    if (window.matchMedia('(max-width: 1120px)').matches) chat(false)
    show({ type: 'operation', goal: message.content })
  }
  const bot = message.role === 'assistant'
  return <article className={'message ' + message.role}>
    <header>{bot && <Moki/>}<strong>{bot ? 'Moki' : 'Você'}</strong>
      <time dateTime={message.created_at} title={date(message.created_at, true)}>{date(message.created_at)}</time>
      {!bot && <IconButton small icon={Waypoints} title="Usar como objetivo" disabled={stopped} onClick={useAsGoal}/>}
      <CopyText value={message.content} label="Copiar mensagem"/></header>
    {bot ? <Suspense fallback={<p className="preserve">{message.content}</p>}><MarkdownText reference={reference}>{message.content}</MarkdownText></Suspense>
      : <p className="preserve">{message.content}</p>}
    {bot && !!message.references?.length && <ContextSources sources={message.references}/>}
    {bot && operation ? <button type="button" className="web-chat-open" onClick={() => tab('operations', operation.id)}>
      <Earth/>{operation.web?.results.length ? 'Ver pesquisa e fontes' : 'Ver pesquisa e limitações'}<ArrowRight/></button> : bot && <footer>{message.model}</footer>}
  </article>
}

export function Chat() {
  const { workspace, project, state, chat, stopped, go, online, show, tab } = useProject()
  const {
    conversation, key, draft, setDraft, model, setModel, webMode, setWebMode, send, pending, choose, busy,
    error, focus, focusKey, focusReady, clearFocus,
  } = useContext(ChatContext)!
  const [review, setReview] = useState<ReviewRequest>()
  const input = useRef<HTMLTextAreaElement>(null)
  const history = useRef<HTMLDivElement>(null)
  const openai = !focus && model === 'openai'
  const configured = state.models[model]
  const anyModel = state.models.local || state.models.openai
  const messages = conversation?.messages ?? []
  const web = !focus && !!state.web && (webMode || !anyModel)
  const suggested = !focus && state.web && !web && !stopped && !busy && asksForWeb(draft)
  const researches = workspace.operations.filter(op => op.kind === 'web' && op.web?.conversation_id === conversation?.id
    && (active(op) || op.status === 'paused' || op.status === 'failed' || op.status === 'cancelled'))
  const canSend = !stopped && !busy && (focus ? focusReady : web || configured) && !!draft.trim()
  const plan = () => {
    if (focus || stopped || busy || !state.web) return
    if (window.matchMedia('(max-width: 1120px)').matches) chat(false)
    show({ type: 'web', seed: { question: draft.trim(), conversation_id: conversation?.id || null, fromChat: true } })
  }
  const submit = () => {
    if (!canSend) return
    if (web) plan()
    else if (openai) setReview({ content: draft.trim(), conversation_id: conversation?.id ?? null })
    else void send()
  }
  useEffect(() => {
    const el = history.current
    if (!el) return
    el.scrollTop = el.scrollHeight
  }, [key, messages.length, pending, researches.length])
  useEffect(() => {
    const el = input.current
    if (el) {
      el.style.height = 'auto'
      if (draft && !pending) el.style.height = Math.min(156, el.scrollHeight) + 'px'
    }
  }, [draft, pending, web, focusKey])
  useEffect(() => {
    if (!focus) return
    setReview(undefined)
    const frame = requestAnimationFrame(() => input.current?.focus({ preventScroll: true }))
    return () => cancelAnimationFrame(frame)
  }, [focus])
  const suggestion = (q: string) => { setDraft(q); input.current?.focus() }
  const reason = project.archived ? 'Projeto arquivado' : !online ? 'Sem conexão' : state.emergency ? 'Execução suspensa' : !configured ? 'Escolha um modelo disponível' : ''
  return <aside className="chat-shell" aria-label="Conversa com o Moki">
    <header className="chat-head">
      <Moki mood={busy ? 'thinking' : error ? 'alert' : 'idle'}/>
      <div><strong>Moki</strong><small>{busy ? 'Pensando…' : 'Agente do projeto'}</small></div>
      <IconButton icon={Plus} title="Nova conversa" disabled={busy || stopped} onClick={() => { choose('new'); input.current?.focus() }}/>
      <IconButton icon={PanelRightClose} title="Recolher conversa" className="chat-close" onClick={() => chat(false)}/>
    </header>
    <div className="conversation-picker">
      <MessagesSquare/>
      <select aria-label="Selecionar conversa" disabled={busy} value={key} onChange={e => choose(e.target.value)}>
        <option value="new">Nova conversa</option>
        {workspace.conversations.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}
      </select>
      <ChevronDown/>
    </div>
    <div className="chat-history scroll" ref={history} role="log" aria-label="Histórico da conversa" aria-busy={busy}>
      {messages.map(message => <MessageBlock key={message.id} message={message}/>)}
      {pending && <>
        <article className="message user"><header><strong>Você</strong></header><p className="preserve">{pending}</p></article>
        <div className="pending"><Moki mood="thinking"/><span>Analisando o contexto…</span></div>
      </>}
      {researches.slice(0, 4).map(op => <button key={op.id} className="web-chat-task" onClick={() => tab('operations', op.id)}>
        <Moki mood={active(op) ? 'working' : op.status === 'failed' ? 'alert' : 'rest'}/>
        <span><strong>Pesquisa web · {status[op.status]}</strong><small className="clamp">{op.goal}</small></span><ArrowRight/>
      </button>)}
      {!pending && !messages.length && !researches.length && <div className="chat-intro">
        <Moki pose="search" mood="curious"/>
        <h3>O que vamos descobrir?</h3>
        <p>{web ? 'Traga uma pergunta ou um artigo público. Você revisa o plano antes da consulta.' : 'Posso cruzar informações deste projeto e ajudar a formular as próximas perguntas.'}</p>
        {(anyModel || web) && !stopped && <div className="chat-suggestions">
          {(web ? ['O que é o IPCA?', 'Quais propostas tratam de energia solar no Brasil?'] : [
            workspace.documents.length ? 'Quais fontes sustentam o objetivo?' : 'Que fontes devo reunir?',
            workspace.evidence.length ? 'Quais pontos ainda exigem confirmação?' : 'Como posso investigar este tema?',
          ]).map(text => <button key={text} onClick={() => suggestion(text)}><Sparkles/>{text}</button>)}
        </div>}
      </div>}
    </div>
    <div className="chat-bottom">
      <ErrorText>{error}</ErrorText>
      {!focus && !configured && !web && !stopped && !suggested && <div className="notice"><Bot/><span>
        {anyModel ? 'Selecione um modelo disponível.' : 'Configure um modelo para conversar.'}
        {' '}<button className="text-link" onClick={() => go({ page: 'preferences' })}>Ver configuração</button>
      </span></div>}
      {suggested && <button type="button" className="web-suggestion" onClick={plan}>
        <Earth/><span>{/https?:\/\//i.test(draft) ? 'Ler o artigo com a pesquisa web' : 'Planejar uma pesquisa na internet'}</span><ArrowRight/>
      </button>}
      <form className={'composer' + (web ? ' web-composer' : '')} onSubmit={e => { e.preventDefault(); submit() }}>
        {focus && <div className="web-subject" role="group" aria-label="Recortes para a IA local">
          <div>
            <span><LibraryBig/>{focus.web_numbers.length > 1 ? 'Recortes' : 'Recorte'}
              {focus.web_numbers.map(n => <b key={n}>[{n}]</b>)}
            </span>
            <IconButton small title="Remover seleção de recortes" icon={X} disabled={busy} onClick={() => {
              clearFocus()
              requestAnimationFrame(() => input.current?.focus({ preventScroll: true }))
            }}/>
          </div>
          <p id="web-question-hint">{!focusReady ? 'Seleção indisponível. Remova os recortes para voltar à conversa.'
            : focus.web_numbers.length > 1 ? 'Pergunte sobre estes recortes, sem nova consulta.' : 'Pergunte sobre este recorte, sem nova consulta.'}</p>
        </div>}
        <textarea key={focusKey || key} ref={input} rows={2} maxLength={3000} value={pending ? '' : draft} onChange={e => setDraft(e.target.value)}
          aria-describedby={focus ? 'web-question-hint' : undefined} autoComplete="off" spellCheck={focus ? false : undefined}
          aria-label="Mensagem para o Moki" disabled={stopped || busy || !anyModel && !state.web}
          placeholder={busy ? 'Processando…' : web && !stopped ? 'Pergunte ou cole um artigo HTTPS…' : reason || 'Pergunte ao Moki…'}
          onKeyDown={e => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && !window.matchMedia('(pointer: coarse)').matches) {
              e.preventDefault()
              if (!e.repeat) submit()
            }
          }}/>
        <div className="composer-bar">
          {web && !anyModel ? <span className="web-only"><Earth/>Pesquisa web</span> : web ? <button type="button" className="web-return" onClick={() => setWebMode(false)}><MessagesSquare/>Conversa</button> :
            <div className="model-picker" title={state.models_info?.[model]}>
            {openai ? <Cloud/> : <Cpu/>}
            <select aria-label="Modelo de IA" value={model} onChange={e => setModel(e.target.value as Model)} disabled={busy || stopped}>
              <option value="local" disabled={!state.models.local}>IA local{!state.models.local ? ' · indisponível' : ''}</option>
              <option value="openai" disabled={!state.models.openai}>OpenAI{!state.models.openai ? ' · indisponível' : ''}</option>
            </select>
            <ChevronDown/>
            </div>}
          {state.web && anyModel && <button type="button" className="web-toggle" aria-pressed={web} aria-label="Modo de pesquisa web"
            title={web ? 'Voltar à conversa' : 'Preparar uma pesquisa na web'} disabled={busy || stopped}
            onClick={() => { setWebMode(!web); input.current?.focus() }}><Earth/>Web</button>}
          <span className="fill"/>
          <IconButton type="submit" title={web ? 'Preparar prévia da pesquisa' : 'Enviar mensagem'} icon={web ? ArrowRight : ArrowUp} kind="primary" disabled={!canSend} busy={busy}/>
        </div>
      </form>
      {draft.length > (web ? 440 : 2600) && <small>{draft.length}/{web ? 500 : 3000} caracteres{web ? ' na pergunta' : ''}</small>}
      <small className="chat-hint">{focus ? 'IA local · Só para esta pergunta' : web ? 'Prévia local · Confirme antes de consultar' : <>{openai ? 'Envio externo sob confirmação' : 'Somente neste projeto'} · Confira as fontes.</>}</small>
    </div>
    {review && !focus && !web && <OpenAIReview review={review} onClose={() => setReview(undefined)}
      disabled={!canSend || !openai || review.content !== draft.trim() || review.conversation_id !== (conversation?.id ?? null)}
      onApprove={fingerprint => { setReview(undefined); void send(fingerprint) }}/>}
  </aside>
}
