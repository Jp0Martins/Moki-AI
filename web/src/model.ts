import type { WebCase, WebSettings } from './web'
import type { MissionSummary } from './intel'

export type Row = { id: string; created_at: string }
export type Project = Row & {
  name: string
  goal: string
  instructions: string
  archived: boolean
  updated_at: string
}
export type Tool = {
  id: string
  name: string
  category: 'A' | 'B' | 'C' | 'D'
  purpose: string
  license: string
  url: string
  status: 'available' | 'disabled'
  limitations: string
  enabled?: boolean
}
export type Usage = {
  model: string
  operation_id: string | null
  cost: number
  reserved?: number
  calls: number
  input_tokens: number
  output_tokens: number
}
export type Budget = {
  blocked_reason?: string
  price_until?: string
  recent?: {
    model: string
    created_at: string
    operation_id: string | null
    input_tokens: number
    output_tokens: number
    cached_tokens: number
    cost: number
    held: number
    elapsed_ms: number | null
    state: 'reserved' | 'unknown' | 'measured' | 'failed'
  }[]
  limit: number
  spent: number
  reserved: number
  calls: number
  input_tokens: number
  output_tokens: number
  usage: Usage[]
  per_call_reserve?: number
  prices?: { input: number; cached: number; output: number }
}
export type Model = 'local' | 'openai'
export type State = {
  container?: boolean
  web?: WebSettings
  projects: Project[]
  queue?: (Pick<Operation, 'kind' | 'id' | 'status'> & { project_id: string; completed: number; total: number })[]
  controls?: Workspace['activity']
  emergency: boolean
  models: Record<Model, boolean>
  extensions: string[]
  models_info?: Record<Model, string>
  tools: Tool[]
  resources?: { database_bytes: number; documents_bytes: number; documents: number; active: number; paused: number; processing_ms: number }
  budget: Budget
}
export type Doc = Row & {
  name: string
  size: number
  sha256: string
  source: string
  preview: string
}
export type Finding = Row & {
  title: string
  detail: string
  classification: 'fact' | 'claim' | 'inference' | 'hypothesis'
  source: string
  confidence: 'low' | 'medium' | 'high'
  severity: 'info' | 'low' | 'medium' | 'high'
  document_id: string | null
  operation_id: string | null
  tool: string
  related_document_ids?: string[]
  sha256: string
}
export type Relation = Row & {
  subject: string
  predicate: string
  object: string
  document_id: string | null
  operation_id: string | null
}
export type TextRange = { position: number; length: number }
export type MessageReference = TextRange & { document_id: string; name: string }
export type Message = Row & {
  role: 'user' | 'assistant'
  content: string
  model: string
  references?: MessageReference[]
  operation_id?: string | null
}
export type Conversation = Row & { title: string; messages: Message[] }
export type Operation = Row & {
  goal: string
  kind: 'research' | 'security' | 'web' | 'intel'
  web?: WebCase
  criteria: string
  status: 'queued' | 'running' | 'paused' | 'completed' | 'cancelled' | 'failed'
  steps: { name: string; action?: string; elapsed_ms?: number; attempt?: number; summary?: string; status: 'pending' | 'running' | 'completed' | 'failed' }[]
  document_ids: string[]
  error: string
  updated_at: string
  summary: string
}
export type Report = Row & { title: string; content: string; operation_id: string | null }
export type Workspace = {
  project: Project
  documents: Doc[]
  evidence: Finding[]
  relations: Relation[]
  conversations: Conversation[]
  operations: Operation[]
  reports: Report[]
  memory: (Row & { content: string })[]
  activity: (Row & { event: string; detail: string })[]
  missions?: MissionSummary[]
}

export const labels = {
  home: 'Início',
  intel: 'Inteligência',
  tools: 'Ferramentas',
  usage: 'Recursos',
  preferences: 'Configurações',
  overview: 'Visão geral',
  operations: 'Operações',
  library: 'Biblioteca',
  evidence: 'Evidências',
  graph: 'Grafo',
  files: 'Arquivos',
  reports: 'Relatórios',
  context: 'Contexto',
}
export const tabs = ['overview', 'intel', 'operations', 'library', 'evidence', 'graph', 'files', 'reports', 'context'] as const
export const pages = ['home', 'intel', 'tools', 'usage', 'preferences'] as const
export type Page = typeof pages[number]
export type Tab = typeof tabs[number]
export type Route = { page: Page; pid?: never } | { page: Tab; pid: string; item?: string }

export const classification = { fact: 'Fato', claim: 'Alegação', inference: 'Inferência', hypothesis: 'Hipótese' }
export const level = { info: 'Informativa', low: 'Baixa', medium: 'Média', high: 'Alta' }
export const status = {
  queued: 'Na fila',
  running: 'Em andamento',
  paused: 'Pausada',
  completed: 'Concluída',
  cancelled: 'Cancelada',
  failed: 'Falhou',
}
export const steps = { pending: 'Pendente', running: 'Em andamento', completed: 'Concluída', failed: 'Falhou' }
export const kinds = { research: 'Pesquisa', security: 'Auditoria defensiva', web: 'Pesquisa web', intel: 'Missão de inteligência' }
export const categories = { A: 'Local', B: 'Pública', C: 'Autenticada', D: 'Comercial' }
export const active = (op: Operation) => op.status === 'queued' || op.status === 'running'
export const isLab = (name: string) => name.toLowerCase() === 'headers.json' || name.toLowerCase() === 'package.json'

export function parseHash(): Route {
  const [scope, pid, tab, item] = location.hash.replace(/^#\/?/, '').split('/')
  const valid = (s?: string) => s && /^[0-9a-z-]{1,64}$/i.test(s)
  if (scope === 'project' && valid(pid)) {
    return { pid, page: tabs.find(t => t === tab) || 'overview', item: valid(item) ? item : undefined }
  }
  return { page: pages.find(p => p === scope) || 'home' }
}

export function hashOf(route: Route) {
  return '#/' + (route.pid ? ['project', route.pid, route.page, route.item].filter(Boolean).join('/') : route.page)
}

export function date(value: string, full = false) {
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? 'Sem data' : d.toLocaleString('pt-BR', {
    day: '2-digit', month: 'short', year: full ? 'numeric' : undefined,
    hour: '2-digit', minute: '2-digit', second: full ? '2-digit' : undefined,
  })
}

export function size(bytes: number) {
  if (bytes < 1024) return bytes + ' B'
  const mb = bytes >= 1024 * 1024
  return (bytes / (mb ? 1024 * 1024 : 1024)).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + (mb ? ' MiB' : ' KiB')
}

export function usd(amount: number, detailed = false) {
  if (amount > 0 && amount < 0.00000001) return '< US$ 0,00000001'
  return 'US$ ' + amount.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: detailed || (amount > 0 && amount < 0.01) ? 8 : 2 })
}

export function normalize(text: string) {
  return text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase().trim()
}
export function matches(term: string, ...labels: (string | null | undefined)[]) {
  const q = normalize(term)
  return !q || labels.some(s => s && normalize(s).includes(q))
}

export function safeLink(url: string) {
  try {
    const parsed = new URL(url)
    if (parsed.protocol === 'https:' && !parsed.username && !parsed.password) return parsed.href
  } catch { /* Origens livres e identificadores também são válidos como texto. */ }
  return undefined
}

export function downloadText(text: string, filename: string, type = 'text/markdown') {
  const url = URL.createObjectURL(new Blob([text], { type: type + ';charset=utf-8' }))
  const a = document.createElement('a')
  a.download = filename
  a.href = url
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
