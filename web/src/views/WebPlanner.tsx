import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft, ArrowRight, Check, CircleAlert, Earth, FileText, Link2, LockKeyhole,
  Pencil, Plus, RotateCcw, Search, ShieldCheck, X,
} from 'lucide-react'
import { ApiError, post, refresh } from '../api'
import { useAction, useApp } from '../context'
import { Button, Dialog, ErrorText, IconButton, Moki } from '../components/ui'
import {
  providerName, publicLink, selectWebConversation, splitInput,
  type WebPlan, type WebRequest, type WebSeed, type WebStart,
} from '../web'

const prompts = [
  { label: 'IPCA', question: 'O que é o IPCA e o que mostram as publicações recentes?', terms: 'IPCA' },
  { label: 'População', question: 'Qual é a população de Portugal?', terms: 'população Portugal' },
  { label: 'Energia solar', question: 'Quais propostas tratam de energia solar no Brasil?', terms: 'energia solar' },
]
const defaultQuestion = 'O que o artigo informa, em quais fontes se apoia e o que ainda falta confirmar?'

function initialDraft(pid: string | undefined, local: boolean, seed?: WebSeed): WebRequest {
  const { question, urls } = splitInput(seed?.question || '')
  return {
    project_id: pid ?? null, conversation_id: seed?.conversation_id ?? null,
    question, urls: [...new Set([...(seed?.urls ?? []), ...urls])], terms: seed?.terms,
    providers: seed?.providers, synthesize: local && (seed?.synthesize ?? true),
  }
}

export default function WebPlanner({ seed }: { seed?: WebSeed }) {
  const { state, workspace, show, online, chat, go, notify } = useApp()
  const { run, error, busy, setError } = useAction()
  const [draft, setDraft] = useState(() => initialDraft(workspace?.project.id, state.models.local, seed))
  const [plan, setPlan] = useState<WebPlan>()
  const [reviewing, setReviewing] = useState(false)
  const [starting, setStarting] = useState(false)
  const [addSearch, setAddSearch] = useState(false)
  const [reading, setReading] = useState(!!draft.urls?.length)
  const body = useRef<HTMLDivElement>(null)
  const launched = useRef(false)
  const providers = state.web?.providers ?? []
  const selected = draft.providers ?? []
  const termRecipients = plan?.providers.filter(id => id !== 'sidra' && id !== 'worldbank') ?? []
  const project = state.projects.find(p => p.id === draft.project_id)
  const blocked = !online || state.emergency || !state.web || !!draft.project_id && (!project || project.archived)
  const urls = draft.urls ?? []
  const reader = state.web?.reader === true
  const stale = selected.some(id => !providers.some(p => p.id === id && p.enabled))
    || !!urls.length && !reader || !!draft.synthesize && !state.models.local
  const close = () => {
    show(null)
    if (seed?.fromChat && workspace) chat(true)
  }
  const edit = (patch: Partial<WebRequest>) => {
    if (busy) return
    setPlan(undefined)
    setDraft(current => ({ ...current, ...patch }))
    setError('')
  }
  const editQuestion = () => {
    edit({})
    setReviewing(false)
  }
  const changeMode = (article: boolean) => {
    if (reading === article) return
    setReading(article)
    setAddSearch(false)
    edit({ terms: undefined, providers: undefined })
  }
  const setLink = (index: number, value: string) => {
    const next = [...urls]
    next[index] = value
    setAddSearch(false)
    edit({ urls: next, providers: undefined, terms: undefined })
  }

  const prepare = () => run(async () => {
    setPlan(undefined)
    if (blocked) throw new Error('Confira a conexão, o projeto e a pausa de emergência.')
    const input = splitInput(draft.question.trim())
    const addresses = [...new Set([...(reading ? urls : []), ...input.urls].map(url => url.trim()).filter(Boolean))]
    if (addresses.length) {
      setReading(true)
      setDraft(d => ({ ...d, urls: addresses, question: input.question }))
    }
    if (addresses.length > 2) throw new Error('Escolha até dois links para cada pesquisa.')
    if (reading && !addresses.length) throw new Error('Cole o endereço HTTPS de um artigo público.')
    if (addresses.some(url => url.length > 500 || !publicLink(url))) throw new Error('Use links HTTPS públicos com até 500 caracteres e sem credenciais.')
    if (addresses.some(url => /[?#]/.test(url))) throw new Error('Use o endereço direto do artigo sem parâmetros de consulta (?) nem fragmento (#).')
    if (addresses.length && !reader) throw new Error('O leitor de artigos está desativado em Ferramentas.')
    const question = input.question || (addresses.length === 1 ? defaultQuestion : 'O que os artigos têm em comum e em quais pontos divergem?')
    if (!addresses.length && !input.question || question.length < 3 || question.length > 500) {
      throw new Error('Escreva uma pergunta de 3 a 500 caracteres.')
    }
    const search = !addresses.length || addSearch || !!draft.providers?.length
    if (search && draft.providers?.length === 0) throw new Error('Selecione uma fonte pública para buscar pelo tema.')
    if (search && draft.terms?.trim().length === 1) throw new Error('Use pelo menos dois caracteres ou esvazie o campo para receber uma sugestão.')
    if (search && !providers.some(p => p.enabled)) throw new Error('Ative ao menos uma fonte pública em Ferramentas.')
    const request: WebRequest = {
      ...draft, question, urls: addresses, synthesize: state.models.local && !!draft.synthesize,
      terms: search ? draft.terms?.trim() || undefined : undefined,
      providers: search ? draft.providers : [],
    }
    const next = await post<WebPlan>('/web/plan', request)
    if (!next || !next.fingerprint || next.project_id !== request.project_id
      || next.conversation_id !== request.conversation_id || !Array.isArray(next.warnings)
      || !Array.isArray(next.urls) || !Array.isArray(next.providers)
      || !next.providers.length && !next.urls.length || next.providers.length > 4
      || next.urls.length > 2 || next.urls.some(url => !publicLink(url))
      || next.providers.length && !next.terms?.trim()) {
      throw new Error('A prévia está incompleta. Confira o pedido e tente novamente.')
    }
    const { fingerprint: _fingerprint, warnings: _warnings, ...values } = next
    setDraft(values)
    setPlan(next)
    setReading(!!values.urls.length)
    setAddSearch(!!values.providers.length)
    setReviewing(true)
  })

  useEffect(() => {
    if (launched.current) return
    launched.current = true
    if (draft.question || draft.urls?.length) void prepare()
  }, [])
  useEffect(() => {
    const dialog = body.current?.closest('dialog')
    if (dialog) dialog.scrollTop = 0
  }, [reviewing, plan?.fingerprint])

  const start = () => run(async () => {
    if (!plan || blocked || stale) return
    setStarting(true)
    try {
      // Somente o plano devolvido pelo servidor pode ser autorizado, nunca os campos em edição.
      const { warnings: _warnings, ...approvedPlan } = plan
      const result = await post<WebStart>('/web/start', { ...approvedPlan, approved: true })
      await refresh()
      selectWebConversation({ ...result, draftKey: seed?.fromChat ? seed.conversation_id || 'new' : undefined })
      go({ pid: result.project_id, page: 'operations', item: result.operation_id })
      notify('Pesquisa iniciada. Acompanhe aqui ou volte pela conversa.')
    } catch (err) {
      setPlan(undefined)
      if (err instanceof ApiError && err.status === 409) {
        void refresh()
        throw new Error(err.message + ' Atualize a prévia antes de autorizar outra vez.')
      }
      throw err
    } finally {
      setStarting(false)
    }
  })

  return <Dialog title="Pesquisa web" onClose={close} busy={starting} className="web-planner" focus={reviewing ? '.dialog-heading button' : reading ? '.web-url input' : 'textarea'}>
    <form className="web-plan-form" onSubmit={e => {
      e.preventDefault()
      // Enter pode atualizar a prévia. Autorizar requer escolher a ação específica.
      if (!plan && !busy && !blocked) void prepare()
    }}>
      <div className="web-plan-scroll scroll" ref={body}>
        <div className="web-stages" aria-label="Etapas da pesquisa">
          <span aria-current={!reviewing ? 'step' : undefined}>{reviewing ? <Check/> : '1'} Pedido</span>
          <ArrowRight/><span aria-current={reviewing ? 'step' : undefined}>2 Prévia local</span>
          <ArrowRight/><span>3 Consulta</span>
        </div>
        {!reviewing ? <>
          <div className="web-intro">
            <div><h3>Por onde começamos?</h3><p>Busque em fontes públicas ou traga um artigo. Você escolhe o que enviar.</p></div>
            <Moki pose="search" mood={busy ? 'thinking' : 'curious'}/>
          </div>
          <div className="choices web-mode">
            <button type="button" disabled={busy} aria-pressed={!reading} onClick={() => changeMode(false)}><Search/>Buscar por tema</button>
            <button type="button" disabled={busy} aria-pressed={reading} onClick={() => changeMode(true)}><Link2/>Ler por link</button>
          </div>
          {reading && <div className="web-links">
            {(urls.length ? urls : ['']).map((url, i) => <div className="web-url" key={i}>
              <label>Endereço do artigo {i+1}
                <input type="url" inputMode="url" autoComplete="off" spellCheck={false} value={url} disabled={busy}
                  placeholder="https://…" onChange={e => setLink(i, e.target.value)}/>
              </label>
              {urls.length > 1 && <IconButton title={'Remover endereço ' + (i+1)} icon={X} disabled={busy}
                onClick={() => edit({ urls: urls.filter((_, n) => n !== i) })}/>}
            </div>)}
            {urls.length < 2 && <button type="button" className="text-link" disabled={busy}
              onClick={() => edit({ urls: [urls[0] || '', ''] })}><Plus/>Comparar com outro artigo</button>}
            <p className="hint">Use artigos públicos em HTTPS sem parâmetros (?) nem fragmentos (#). Evite links com dados pessoais ou acesso restrito.</p>
            {!reader && <ErrorText>Ative o leitor de artigos em Ferramentas para usar links.</ErrorText>}
          </div>}
          <label>Pergunta {reading && <small>Opcional</small>}
            <textarea aria-label="Pergunta da pesquisa" disabled={busy} rows={3} maxLength={3000} value={draft.question}
              placeholder={reading ? 'Ou deixe o Moki resumir os principais pontos.' : 'O que você quer entender ou verificar?'}
              onChange={e => {
                setAddSearch(false)
                edit({ question: e.target.value, terms: undefined, providers: undefined })
              }}
              onPaste={e => {
                const value = e.clipboardData.getData('text')
                if (value.length > 3000) {
                  e.preventDefault()
                  setError('Cole uma pergunta de até 500 caracteres ou até dois artigos.')
                  return
                }
                const pasted = splitInput(value)
                if (reading || !pasted.urls.length || draft.question.trim()) return
                e.preventDefault()
                setReading(true)
                setAddSearch(false)
                edit({ question: pasted.question, urls: pasted.urls, terms: undefined, providers: undefined })
              }}/>
          </label>
          {draft.question.length > 440 && <small>{draft.question.length}/500 caracteres</small>}
          {!reading && <div className="web-examples"><small>Experimente</small>
            {prompts.map(prompt => <button type="button" disabled={busy} key={prompt.label}
              onClick={() => edit({ question: prompt.question, terms: prompt.terms, providers: undefined })}>{prompt.label}</button>)}
          </div>}
          {!reading && !draft.urls?.length && <details className="web-provider-help">
            <summary>Escolher os termos antes da prévia</summary>
            <label>Termos opcionais
              <input maxLength={100} autoComplete="off" spellCheck={false} value={draft.terms || ''} disabled={busy}
                placeholder="Exemplo — educação básica" onChange={e => edit({ terms:e.target.value })}/>
            </label>
            <p className="hint">Use apenas o tema público que deseja consultar. Deixe em branco para receber uma sugestão.</p>
          </details>}
          {!workspace && <label>Salvar em
            <select value={draft.project_id || ''} disabled={busy} onChange={e => edit({ project_id: e.target.value || null, conversation_id: null })}>
              <option value="">Novo projeto ao iniciar</option>
              {state.projects.filter(p => !p.archived).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>}
          <p className="web-private"><LockKeyhole/>A prévia é local. Nenhum site será consultado nesta etapa.</p>
        </> : <>
          <div className="web-question">
            <div><small>{project?.name || 'Novo projeto ao iniciar'}</small><p>{draft.question}</p></div>
            <IconButton title="Editar pergunta e links" icon={Pencil} disabled={busy} onClick={editQuestion}/>
          </div>
          {urls.length > 0 && !addSearch
            ? <div className="web-reading"><FileText/><span>Leitura direta de {urls.length === 1 ? 'um artigo' : 'dois artigos'}</span>
                <button type="button" className="text-link" disabled={busy} onClick={() => { setAddSearch(true); edit({}) }}><Plus/>Incluir busca por tema</button></div>
            : <>
              {urls.length > 0 && <button className="text-link" type="button" disabled={busy}
                onClick={() => { setAddSearch(false); edit({ terms: '', providers: [] }) }}>Manter apenas a leitura dos links</button>}
              <label>Termos de busca
                <input disabled={busy} autoComplete="off" maxLength={100} value={draft.terms || ''} spellCheck={false}
                  placeholder="Deixe em branco para obter uma sugestão local"
                  onChange={e => edit({ terms: e.target.value })}/>
              </label>
              <fieldset className="web-providers" disabled={busy}>
                <legend>Fontes públicas <small>{selected.length}/4</small></legend>
                <div>
                  {providers.map(p => {
                    const checked = selected.includes(p.id)
                    return <label key={p.id} title={p.purpose}>
                      <input type="checkbox" aria-label={p.name} checked={checked}
                        disabled={!checked && (!p.enabled || selected.length >= 4)}
                        onChange={() => edit({ providers: checked ? selected.filter(id => id !== p.id) : [...selected, p.id] })}/>
                      <span><strong>{p.name}</strong><small>{p.enabled ? p.language : 'Desativada'}</small></span>
                    </label>
                  })}
                </div>
              </fieldset>
              <details className="web-provider-help">
                <summary>O que cada fonte cobre</summary>
                <dl>{providers.map(p => <div key={p.id}><dt>{p.name}</dt><dd>{p.purpose}</dd></div>)}</dl>
              </details>
            </>}
          {selected.includes('worldbank') ? <p className="hint">A população será comparada por cálculo local, com os valores da série oficial.</p>
            : state.models.local ? <label className="check web-synthesis">
            <input type="checkbox" checked={!!draft.synthesize} disabled={busy} onChange={e => edit({ synthesize: e.target.checked })}/>
            <span>Síntese com IA local<small>A análise dos recortes é local, sem uso de IA paga.</small></span>
          </label> : <p className="hint">Modelo local indisponível. Você ainda pode consultar e comparar as fontes.</p>}
          {plan ? <section className="web-consent" aria-label="O que será transmitido">
            <h3><ShieldCheck/>O que será transmitido</h3>
            {termRecipients.length > 0 && <div>
              <p>Termos enviados para <strong>{termRecipients.map(id => providerName(id, providers)).join(', ')}</strong></p>
              <code dir="auto">{plan.terms}</code>
            </div>}
            {plan.providers.includes('sidra') && !plan.warnings.some(w => w.includes('SIDRA')) && <p><strong>IBGE · SIDRA</strong> recebe apenas a consulta fixa do IPCA nacional dos três últimos meses disponíveis.</p>}
            {plan.urls.length > 0 && <div>
              <p>Endereços que serão consultados</p>
              {plan.urls.map(url => <code key={url}>{url}</code>)}
            </div>}
            <p>Os sites verão seu endereço IP. Arquivos, memórias e conversas ficam nesta instalação. Confira se os termos e endereços estão livres de dados sensíveis.</p>
            {plan.warnings.map((warning,i) => <p key={i} className="web-caution"><CircleAlert/>{warning}</p>)}
          </section> : <p className="web-private" role="status"><LockKeyhole/>O plano mudou. Revise a nova prévia antes de consultar a internet.</p>}
        </>}
      </div>
      <div className="web-plan-end">
        <ErrorText>{error || (blocked ? 'A consulta está indisponível. Confira o projeto, a conexão e a pausa de emergência.' :
          reviewing && stale ? 'A configuração mudou. Confira as fontes e atualize a prévia.' : '')}</ErrorText>
        <div className="actions">
          <Button kind="quiet" icon={reviewing ? ArrowLeft : undefined} disabled={busy} onClick={reviewing ? editQuestion : close}>
            {reviewing ? 'Voltar' : 'Cancelar'}
          </Button>
          {plan && !stale
            ? <Button kind="primary" icon={Earth} disabled={blocked} busy={busy} onClick={() => void start()}>Autorizar e pesquisar</Button>
            : <Button type="submit" kind="primary" icon={reviewing ? RotateCcw : ArrowRight}
                disabled={blocked || reading && !reader} busy={busy}>{reviewing ? 'Atualizar prévia' : 'Preparar prévia'}</Button>}
        </div>
      </div>
    </form>
  </Dialog>
}
