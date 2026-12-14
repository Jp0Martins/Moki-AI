export type TargetType = 'organization' | 'event' | 'technology' | 'own_asset'
export type Severity = 'high' | 'medium' | 'low' | 'info'
export type Grade = 'A' | 'B' | 'C' | 'D' | 'E' | 'F'

export const targetTypes: Record<TargetType, { label: string; hint: string }> = {
  organization: { label: 'Organização', hint: 'Empresa, órgão ou entidade. Perfil, presença, exposição e sinais de imitação.' },
  event: { label: 'Evento ou tema', hint: 'Incidente, campanha ou assunto. Cobertura, linha do tempo e alegações concorrentes.' },
  technology: { label: 'Tecnologia ou produto', hint: 'Produto, plataforma ou fabricante. Vulnerabilidades exploradas e probabilidade de exploração.' },
  own_asset: { label: 'Ativo próprio', hint: 'Domínio cujo controle você comprova por DNS. Pegada pública e higiene de exposição.' },
}
export const missionStatus = {
  active: 'Ativa', paused: 'Pausada', completed: 'Concluída', cancelled: 'Cancelada', failed: 'Interrompida', blocked: 'Bloqueada',
}
export const severity: Record<Severity, string> = { high: 'Alta', medium: 'Média', low: 'Baixa', info: 'Informativa' }
export const requirementStatus = { answered: 'Respondido', partial: 'Parcial', gap: 'Lacuna' }
export const gradeText: Record<Grade, string> = {
  A: 'Completamente confiável', B: 'Usualmente confiável', C: 'Razoavelmente confiável',
  D: 'Usualmente não confiável', E: 'Não confiável', F: 'Confiabilidade não avaliável',
}
export const credibilityText: Record<number, string> = {
  1: 'Confirmada', 2: 'Provavelmente verdadeira', 3: 'Possivelmente verdadeira',
  4: 'Duvidosa', 5: 'Improvável', 6: 'Não avaliável',
}
export const cadences = [
  { value: 0, label: 'Rodada única' }, { value: 1, label: 'A cada hora' }, { value: 6, label: 'A cada 6 h' },
  { value: 12, label: 'A cada 12 h' }, { value: 24, label: 'Diária' }, { value: 72, label: 'A cada 3 dias' },
  { value: 168, label: 'Semanal' },
]

export type IntelSource = {
  id: string; name: string; purpose: string; license: string; url: string; limitations: string; language: string
  grade: Grade; types: TargetType[]; own: boolean; enabled: boolean
}
export type Asset = {
  id: string; domain: string; token: string; created_at: string; verified_at: string | null; checked_at: string | null
  record_name: string; record_value: string
}
export type MissionSummary = {
  id: string; project_id: string; title: string; target: string; target_type: TargetType; objective: string
  status: keyof typeof missionStatus; rounds: number; max_rounds: number; cadence: number; deadline: number
  next_round: number | null; stop_reason: string; created_at: string; updated_at: string
  requests: number; max_requests: number; answered: number; requirements: number; high: number; item_count: number; alerts: number
  round: { status: string; completed: number; total: number; current: string } | null
}
export type IntelIndex = {
  missions: MissionSummary[]; sources: IntelSource[]; defaults: Record<TargetType, string[]>; assets: Asset[]
}
export type MissionRequest = {
  target: string; target_type: TargetType; objective: string; project_id?: string | null
  aliases: string[]; domains: string[]; products: string[]; cves: string[]; feeds: string[]
  requirements: string[]; hypotheses: string[]; sources?: string[] | null
  cadence_hours: number; max_rounds: number; deadline_days: number; stop_when_answered: boolean; synthesize?: boolean | null
}
export type MissionPreview = {
  plan: { per_round: number; max_requests: number; max_rounds: number; cadence: number; sources: string[]; verified: string[]; terms: string }
  request: MissionRequest & { sources: string[]; synthesize: boolean }
  type_label: string
  steps: { provider: string; label: string; name: string }[]
  warnings: string[]
  fingerprint: string
}

type Numbers = number[]
export type Fact = {
  key: string; value: string; contradiction: boolean; grade: Grade; credibility: number; sources: Numbers
  values: { value: string; sources: Numbers; grade: Grade; credibility: number }[]
}
export type Indicator = { type: string; severity: Severity; text: string; sources: Numbers }
export type Requirement = {
  id: string; text: string; status: keyof typeof requirementStatus; answer: string; sources: Numbers
  likelihood: string; confidence: string; gap: string
}
export type Judgment = { text: string; likelihood: string; confidence: string; sources: Numbers }
export type Entity = { id: string; label: string; type: string; count: number; sources: Numbers }
export type Edge = { source: string; target: string; label: string; weight: number; sources: Numbers }
export type ExposureRow = {
  cve: string; kev: boolean; ransomware: boolean; cvss: number | null; severity: string; product: string
  added: string; published: string; due: string; epss?: number; percentile?: number; sources: Numbers
}
export type Claim = {
  text: string; sources: Numbers; independent: number; echoed: boolean; first: string; last: string; credibility: number; grade: Grade
}
export type Ach = {
  hypotheses: string[]; favored: number | null; diagnostic: number
  scores: { hypothesis: string; inconsistency: number; support: number }[]
  rows: { item: number; title: string; grade: Grade; diagnostic: boolean; cells: { rating: 'C' | 'I' | 'N'; origin: string }[] }[]
}
export type Assessment = {
  bluf: string; judgments: Judgment[]; requirements: Requirement[]; profile: Fact[]
  contradictions: { key: string; values: Fact['values'] }[]
  entities: Entity[]; edges: Edge[]
  timeline: { date: string; label: string; sources: Numbers; kind: string }[]
  coverage: { items: number; providers: Record<string, number>; hosts: number; series: [string, number, number][]; tone: number | null
    spikes: { date: string; value: number; sources: Numbers }[]; total: number }
  claims: Claim[]
  exposure: { rows: ExposureRow[]; kev: number; ransomware: number; kev_recent: number; critical: number; epss_high: number
    catalog: Record<string, string | number> | null; nvd: { term: string; total: number; recent: number; source: number }[] }
  indicators: Indicator[]
  ach: Ach | null
  gaps: { requirement: string; text: string }[]
  grades: Partial<Record<Grade, number>>
}
export type IntelItem = {
  id: string; number: number; round: number; last_round: number; provider: string; kind: string; title: string; url: string
  host: string; published: string; last_seen: string; seen: number; text: string; sha256: string; grade: Grade
  facts: [string, string][]; flags: string[]; previous: number | null; created_at: string
}
export type ArchiveKind = 'link' | 'text' | 'document' | 'image'
export type ArchiveEntry = {
  id: string; created_at: string; origin: 'ai' | 'user'; kind: ArchiveKind; title: string; url: string; note: string; item: number | null
}
export type MissionDetail = MissionSummary & {
  plan: { sources: string[]; domains: string[]; aliases: string[]; products: string[]; feeds: string[]; requirements: string[]
    hypotheses: string[]; per_round: number; synthesize: boolean; stop_when_answered: boolean; terms: string; qid: string
    tasks: { provider: string; label: string }[] }
  scope_sha256: string
  items: IntelItem[]
  history: { number: number; title: string; url: string; published: string; created_at: string; sha256: string; round: number }[]
  log: { number: number; operation_id: string; notes: string[]; created_at: string; status: string; summary: string; requests: number
    steps: { name: string; status: string; summary: string; provider: string | null }[] }[]
  alerts: { round: number; kind: string; severity: Severity; text: string; item: number | null; created_at: string }[]
  ratings: { item: number; hypothesis: number; rating: string }[]
  archive: ArchiveEntry[]
  report: { id: string; title: string; content: string; created_at: string } | null
  assessment: Assessment | null
  brief: string
  assessed_round: number | null
  assessed_at: string | null
  assessment_sha256: string | null
}

export function listOf(text: string, max: number) {
  return [...new Set(text.split(/\n|;/).map(x => x.trim()).filter(Boolean))].slice(0, max)
}

export function when(seconds: number | null) {
  if (!seconds) return ''
  const diff = seconds * 1000 - Date.now()
  const abs = Math.abs(diff)
  const unit = abs < 3_600_000 ? [60_000, 'min'] : abs < 86_400_000 ? [3_600_000, 'h'] : [86_400_000, 'd']
  const n = Math.max(1, Math.round(abs / (unit[0] as number)))
  return diff >= 0 ? `em ${n} ${unit[1]}` : `há ${n} ${unit[1]}`
}
