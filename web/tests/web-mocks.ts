/** Cenário inventado. Nenhum provedor, modelo ou URL externo participa desta suíte. */
import type { Page } from '@playwright/test'
import type { Message, Operation, Project, State, Workspace } from '../src/model'
import type { WebPlan, WebRequest, WebResult, WebSettings } from '../src/web'

const date = '2026-12-01T12:00:00Z'
const settings: WebSettings = {
  reader: true,
  providers: [
    ['ibge', 'Agência IBGE Notícias', 'Indicadores e pesquisas', 'Português'],
    ['camara', 'Câmara dos Deputados', 'Propostas legislativas', 'Português'],
    ['bcb', 'Banco Central', 'Publicações econômicas', 'Português'],
    ['crossref', 'Crossref', 'Publicações acadêmicas', 'Multilíngue'],
    ['europepmc', 'Europe PMC', 'Literatura científica', 'Inglês'],
    ['ipea', 'Repositório do Ipea', 'Resumos de estudos', 'Português'],
    ['arquivo', 'Arquivo.pt', 'Arquivo da web', 'Português'],
    ['gdelt', 'GDELT', 'Notícias públicas', 'Multilíngue'],
  ].map(([id, name, purpose, language]) => ({ id, name, purpose, language, enabled: id !== 'gdelt' })),
}
const record: Project = {
  id: 'projeto-teste', created_at: date, updated_at: date, name: 'Pesquisa de exemplo', goal: 'Estudo de teste', instructions: '', archived: false,
}
export const syntheticURL = 'https://publicacao.example.org/nota-tecnica/selecao'
const result: WebResult = {
  id: 'f1', number: 1, provider: 'ibge', title: 'Como se constrói um índice de preços?',
  url: syntheticURL, host: 'publicacao.example.org', kind: 'Notícia', published: '2026-11-30', created_at: date,
  excerpt: 'Recorte fictício. Os gastos de cada grupo recebem pesos diferentes no cálculo. Um índice nacional pode divergir da percepção de uma única família.',
  sha256: '9'.repeat(64), flags: [], duplicate_of: null, cited: true, document_id: null, evidence_id: null,
  verdict: 'pending', note: '',
}
const answer = 'No exemplo simulado, o **índice de preços** usa pesos diferentes para representar cada grupo de despesas [1].\n\nA nota técnica descreve uma cesta de referência e indica o período de coleta [2]. A segunda notícia repete a primeira e não oferece uma confirmação independente.'
const collection: WebResult[] = [
  result,
  { ...result, id: 'f2', number: 2, provider: 'bcb', title: 'Nota técnica sobre a cesta de despesas',
    url: 'https://acervo.example.org/documento', host: 'acervo.example.org', kind: 'Metadados', sha256: '7'.repeat(64),
    excerpt: 'A cesta de referência representa as despesas das famílias durante o período da pesquisa.' },
  { ...result, id: 'f3', number: 3, cited: false, flags: ['Indícios de instruções no recorte simulado.'], duplicate_of: 1,
    provider: 'ipea', published: '', title: 'Índice de preços e despesas das famílias',
    url: 'javascript:void(0)', excerpt: 'Trecho do resumo no Repositório do Ipea (2025). <img src="https://example.invalid/teste"> Texto simulado. Qualquer marcação deve permanecer inerte.' },
]

export async function mockWeb(page: Page, options: {
  running?: boolean; conflict?: boolean; container?: boolean; local?: boolean; history?: 'same' | 'changed'
  openai?: boolean; rejectFirstQuestion?: boolean
} = {}) {
  const plans: WebRequest[] = []
  const previews: WebPlan[] = []
  const starts: (WebPlan & { approved: true })[] = []
  const asks: unknown[] = []
  const external: string[] = []
  const discussion: Message[] = []
  const notes: unknown[] = []
  const saves: string[] = []
  let project = { ...record }
  let op: Operation | undefined
  let prior: Operation | undefined
  let reference = ''
  let failed = false
  await page.route('**/api/state', async route => {
    const response = await route.fetch()
    const state: State = await response.json()
    state.web = settings
    state.models = { local: options.local !== false, openai: !!options.openai }
    state.container = !!options.container
    if (op && !state.projects.some(item => item.id === project.id)) state.projects.push(project)
    await route.fulfill({ response, json: state })
  })
  await page.route('**/api/projects/*/preview', route => {
    external.push('Prévia externa não esperada.')
    return route.abort()
  })
  await page.route('**/api/projects/projeto-teste/conversations/conversa/messages', async route => {
    const request = route.request().postDataJSON()
    asks.push(request)
    if (request.model !== 'local' || !op || request.web_operation_id !== op.id || !Array.isArray(request.web_numbers)) return route.abort()
    if (options.rejectFirstQuestion && asks.length === 1) {
      return route.fulfill({ status: 503, json: { detail: 'Falha local simulada.' } })
    }
    const association = { operation_id: op.id, model: 'local', created_at: date }
    const citations = request.web_numbers.map((n: number) => '[' + n + ']').join(' ')
    discussion.push(
      { ...association, role: 'user', id: 'q' + asks.length, content: request.content },
      { ...association, role: 'assistant', id: 'a' + asks.length, content: 'Resposta local simulada ' + citations },
    )
    await route.fulfill({ json: discussion.at(-1) })
  })
  await page.route('**/api/web/plan', async route => {
    const body: WebRequest = route.request().postDataJSON()
    plans.push(body)
    const providers = body.providers || ['ibge','bcb']
    const mock: WebPlan = {
      question: body.question, project_id: body.project_id ?? null, conversation_id: body.conversation_id ?? null,
      urls: body.urls || [], providers, terms: providers.length ? body.terms || 'IPCA' : '', synthesize: !!body.synthesize,
      fingerprint: ['1800000000', 'f'.repeat(32), plans.length.toString(16).padStart(64, 'a')].join('.'), warnings: ['Exemplo simulado para teste de interface.'],
    }
    previews.push(mock)
    await route.fulfill({ json: mock })
  })
  await page.route('**/api/web/start', async route => {
    const payload = route.request().postDataJSON()
    starts.push(payload)
    if (options.conflict && !failed) {
      failed = true
      return route.fulfill({ status: 409, json: { detail: 'Plano alterado.' } })
    }
    const plan = previews.at(-1)!
    if (!plan.project_id) project = { ...record }
    reference = plan.conversation_id ?? 'conversa'
    const web = {
      terms: plan.terms, providers: plan.providers, urls: plan.urls, synthesize: plan.synthesize, conversation_id: reference,
      answer: options.running ? '' : answer, generated: !options.running && plan.synthesize,
      results: structuredClone(collection), notes: ['As fontes cobrem períodos diferentes. Confira o mês de referência antes de comparar valores.'],
      coverage: { domains: 2, distinct: 2, dated: 2, flagged: 1 },
    }
    op = {
      id: 'pesquisa-teste', created_at: date, updated_at: date, kind: 'web', goal: plan.question,
      criteria: 'Registrar fontes e explicar limitações.', status: options.running ? 'running' : 'completed',
      steps: [{ name: 'Planejar a pesquisa', status: 'completed' },
        { name: 'Comparar os recortes', status: options.running ? 'running' : 'completed' }],
      document_ids: [], error: '', summary: '', web,
    }
    if (options.history && op.web) {
      const oldDate = '2026-10-02T12:00:00Z'
      const current = op.web.results[0]
      Object.assign(current, {
        provider: 'article', kind: 'Artigo', content_sha256: 'b'.repeat(64),
        excerpt: 'No exemplo simulado, a variação em Belo Horizonte foi de 5,20%. O IBGE acompanhou a série.',
      })
      op.web.results[1].excerpt = 'No exemplo simulado, a variação em São Paulo foi de 3,75%. O IBGE acompanhou a série.'
      prior = {
        ...op, id: 'anterior', goal: 'Como o exemplo tratou a série histórica?', created_at: oldDate, updated_at: oldDate,
        web: { ...structuredClone(op.web), results: [{
          ...current, number: 4, id: 'anterior-f4', created_at: oldDate, published: '2026-09-29', sha256: '4'.repeat(64),
          content_sha256: (options.history === 'same' ? 'b' : 'a').repeat(64),
          excerpt: 'Outra passagem da publicação sintética cita Belo Horizonte e a série de 2024.',
        }] },
      }
      op.web.history = [
        { operation_id: prior.id, created_at: oldDate, number: 1, previous_number: 4, status: options.history },
        // Associação inválida de propósito. A interface deve descartar outro fornecedor ou endereço.
        { operation_id: prior.id, created_at: oldDate, number: 2, previous_number: 4, status: 'changed' },
      ]
    }
    await route.fulfill({ json: { project_id: project.id, operation_id: op.id, conversation_id: reference } })
  })
  await page.route('**/api/projects/*', async route => {
    if (route.request().method() !== 'GET') return route.fallback()
    if (!op || !route.request().url().endsWith('/' + project.id)) {
      const response = await route.fetch()
      const workspace: Workspace = await response.json()
      project = workspace.project
      return route.fulfill({ response, json: workspace })
    }
    const done = op.status === 'completed'
    const data: Workspace = {
      project, documents: [], evidence: [], relations: [], memory: [], activity: [], operations: prior ? [op, prior] : [op],
      reports: done ? [{ id: 'relatorio', created_at: date, operation_id: op.id, title: 'Relatório sintético', content: answer }] : [],
      conversations: [{ id: reference, created_at: date, title: 'Conversa da pesquisa', messages: done ? [
        { role: 'user', model: 'web', content: op.goal, id: 'pergunta', operation_id: op.id, created_at: date },
        { role: 'assistant', model: 'local', content: answer, id: 'resposta', operation_id: op.id, created_at: date },
        ...discussion,
      ] : [] }],
    }
    await route.fulfill({ json: data })
  })
  await page.route('**/api/projects/*/operations/pesquisa-teste/*', async route => {
    const action = route.request().url().split('/').pop()
    op!.status = action === 'pause' ? 'paused' : action === 'resume' ? 'running' : 'cancelled'
    await route.fulfill({ json: op })
  })
  await page.route('**/api/projects/*/web/*/sources/**', async route => {
    const url = route.request().url()
    const current = [op, prior].find(item => item && url.includes('/web/' + item.id + '/sources/'))
    const source = current?.web?.results.find(item => url.includes('/sources/' + item.id))
    if (!source) return route.abort()
    if (url.endsWith('/save')) {
      saves.push(source.id)
      source.document_id = 'documento'
      source.evidence_id = 'evidencia'
    } else if (route.request().method() === 'PATCH') {
      const body = route.request().postDataJSON()
      notes.push(body)
      Object.assign(source, body)
    }
    await route.fulfill({ json: source })
  })
  await page.route('**/api/projects/*/web/pesquisa-teste/export', route => route.fulfill({
    contentType: 'application/json', headers: { 'Content-Disposition': 'attachment; filename="pesquisa.json"' },
    json: {
      version: 2, exported_at: date, project_id: project.id, operation_id: op!.id, question: op!.goal,
      status: op!.status, steps: op!.steps, web: op!.web,
    },
  }))
  return { plans, previews, starts, notes, saves, asks, external }
}
