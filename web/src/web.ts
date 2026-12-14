import { normalize, safeLink, type Workspace } from './model'

export type PublicProvider = {
  id: string
  name: string
  purpose: string
  language: string
  enabled: boolean
}
export type WebSettings = { providers: PublicProvider[]; reader: boolean }
export type WebRequest = {
  question: string
  project_id?: string | null
  conversation_id?: string | null
  terms?: string
  providers?: string[]
  urls?: string[]
  synthesize?: boolean
}
export type WebPlan = Required<WebRequest> & { fingerprint: string; warnings: string[] }
export type WebStart = { project_id: string; conversation_id: string; operation_id: string }
export type WebSeed = Partial<Omit<WebRequest, 'project_id'>> & { fromChat?: boolean }
export type WebResult = {
  id: string
  number: number
  provider: string
  title: string
  url: string
  host: string
  kind: string
  published: string
  created_at: string
  excerpt: string
  sha256: string
  content_sha256?: string
  flags: string[]
  duplicate_of: number | null
  cited: boolean
  document_id: string | null
  evidence_id: string | null
  verdict: 'pending' | 'supports' | 'disputes' | 'unclear'
  note: string
}
export type WebHistory = {
  number: number
  previous_number: number
  operation_id: string
  created_at: string
  status: 'changed' | 'same'
}
export type WebCase = {
  history?: WebHistory[]
  terms: string
  providers: string[]
  urls: string[]
  synthesize: boolean
  conversation_id: string
  answer: string
  generated: boolean
  results: WebResult[]
  notes: string[]
  coverage: { domains: number; distinct: number; dated: number; flagged: number }
}

export type WebEntry = { source: WebResult; operation: string }

/** A biblioteca e a comparação só admitem releituras da mesma página dentro do projeto. */
export function webVersions(workspace: Workspace, operation: string, data: WebCase) {
  const sources = data.results
  return (data.history ?? []).flatMap(item => {
    const current = sources.find(r => r.number === item.number)
    const previous = workspace.operations.find(op => op.kind === 'web' && op.id === item.operation_id)
      ?.web?.results.find(r => r.number === item.previous_number)
    if (current?.provider !== 'article' || previous?.provider !== 'article'
      || !publicLink(current.url) || current.url !== previous.url || item.operation_id === operation) return []
    const pair: [WebEntry, WebEntry] = [{ source: previous, operation: item.operation_id }, { source: current, operation }]
    return [{ ...item, pair, key: [item.number, item.operation_id, item.previous_number].join(':') }]
  })
}

export const verdicts = {
  pending: 'Sem parecer',
  supports: 'Dá suporte',
  disputes: 'Contesta',
  unclear: 'Inconclusiva',
}
export const providerName = (id: string, providers?: PublicProvider[]) => id === 'article'
  ? 'Leitura de artigo'
  : providers?.find(p => p.id === id)?.name || id

/** A data da coleta e o período da estatística não datam a publicação. */
export function publicationDate({ published, provider }: WebResult) {
  if (!published) return provider === 'ipea' ? 'Sem dia exato' : 'Data não informada'
  const exact = /^(\d{4})-(\d{2})-(\d{2})$/.exec(published)
  return exact ? [exact[3], exact[2], exact[1]].join('/') : published + ' · sem dia exato'
}

export function webPath(pidPath: string, operation: string, source?: string) {
  const url = pidPath + '/web/' + encodeURIComponent(operation)
  return source ? url + '/sources/' + encodeURIComponent(source) : url
}

/** Os dados da conversa nunca entram no fragmento, na URL ou no armazenamento do navegador. */
export const webChatEvent = 'moki:conversa-da-pesquisa'
export type WebFocus = { web_operation_id: string; web_numbers: number[] }
export type OpenWebChat = Pick<WebStart, 'project_id' | 'conversation_id'> & { draftKey?: string; focus?: WebFocus }
export function selectWebConversation(selection: OpenWebChat) {
  return window.dispatchEvent(new CustomEvent<OpenWebChat>(webChatEvent, { detail: selection, cancelable: true }))
}

/** O servidor valida de novo antes de qualquer inferência. */
export function focusedConversation(workspace: Workspace | undefined, focus: WebFocus) {
  if (!workspace || !Array.isArray(focus.web_numbers)) return
  const { web_operation_id, web_numbers } = focus
  if (web_numbers.length < 1 || web_numbers.length > 2 || new Set(web_numbers).size !== web_numbers.length) return
  const op = workspace.operations.find(o => o.id === web_operation_id && o.kind === 'web' && o.status === 'completed')
  const web = op?.web
  if (!web || !workspace.conversations.some(c => c.id === web.conversation_id)) return
  for (const number of web_numbers) {
    if (!Number.isInteger(number) || number < 1 || number > 22) return
    const source = web.results.find(r => r.number === number)
    if (!source || source.flags.some(flag => flag.startsWith('Indícios de instruções'))) return
  }
  return web.conversation_id
}

/** Sugestão visual local. Não altera o modo de envio e não aciona o servidor. */
export function asksForWeb(text: string) {
  const q = normalize(text)
  return /https?:\/\/|www\.|\b(?:web|internet|online|noticias|pesquise|pesquisa|pesquisar|busque|buscar|procure|procurar|google|site|sites|search)\b/.test(q)
}

export function splitInput(value: string) {
  const urls: string[] = []
  const question = value.replace(/https?:\/\/[^\s<>"'‘’“”]+/giu, raw => {
    const url = raw.replace(/[.,;!]+$/, '').replace(/\)$/, match => raw.includes('(') ? match : '')
    urls.push(url)
    return ' '
  }).replace(/\s+/g, ' ').trim()
  return { question, urls: [...new Set(urls)] }
}

/** Verificação de usabilidade. O servidor valida o endereço e o destino antes de consultar. */
export function publicLink(value: string) {
  if (!/^https:\/\//i.test(value) || /[\s\\]/u.test(value)) return
  const href = safeLink(value)
  if (!href) return
  const url = new URL(href)
  const host = url.hostname.toLowerCase().replace(/\.$/, '')
  if (!host.includes('.') || /(^|\.)local(host)?$|^\[|^[0-9.]+$/.test(host) || url.port) return
  return href
}
