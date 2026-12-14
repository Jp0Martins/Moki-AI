/**
 * Ensaio OSINT real da V3. Opt-in com --publico.
 *
 * Alvo: Fortinet (organização, fabricante de segurança de redes). Somente fontes públicas e impessoais:
 * catálogos de vulnerabilidades, registros, arquivos e notícias. Nenhum sistema do alvo é consultado
 * além do feed RSS público de avisos. DNS, certificados e cabeçalhos ficam fora (exigem controle do domínio).
 *
 * Fluxo: prévia visível → autorização → rodada 1 → coleta imediata da rodada 2 → queda do servidor no meio
 * da rodada → reinício sobre a mesma base descartável → conclusão da rodada → capturas e exportação.
 */
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { mkdirSync, writeFileSync } from 'node:fs'
import assert from 'node:assert/strict'

process.chdir(fileURLToPath(new URL('../', import.meta.url)))
if (!process.argv.includes('--publico')) throw Error('Use --publico para executar o ensaio real com fontes públicas.')
const load = createRequire(new URL('../web/package.json', import.meta.url))
const { chromium } = load('@playwright/test')
const { AxeBuilder } = load('@axe-core/playwright')

const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)
const folder = '.local/ensaio-osint/' + stamp
const target = process.argv.includes('--capturas') ? 'docs/testing/v3' : folder + '/capturas'
mkdirSync(target, { recursive: true })
const MISSION = {
  target: 'Fortinet',
  objective: 'Perfil corporativo, exposição a vulnerabilidades exploradas, cobertura recente e sinais de imitação da marca.',
  domains: 'fortinet.com',
  feeds: 'https://filestore.fortinet.com/fortiguard/rss/ir.xml',
  products: 'FortiOS\nFortiManager\nFortiWeb',
  requirements: 'Quais vulnerabilidades da Fortinet constam do catálogo KEV com uso conhecido em ransomware?\nO fabricante publicou avisos de segurança recentes no feed oficial?',
  hypotheses: 'As vulnerabilidades exploradas da Fortinet concentram-se no FortiOS\nAs vulnerabilidades exploradas da Fortinet distribuem-se por vários produtos',
}
const env = {
  MOKI_PUBLIC_TRIAL: '1', MOKI_ENSAIO_DIR: folder, PATH: '/usr/bin:/bin', LANG: 'en_US.UTF-8',
  HOME: process.env.HOME, TMPDIR: process.cwd() + '/.local/tmp',
}
const log = []
const note = text => { const line = new Date().toISOString().slice(11, 19) + ' ' + text; log.push(line); console.log(line) }

function server() {
  const child = spawn('.venv/bin/python', ['-B', 'scripts/browser-test.py'], { stdio: ['pipe', 'pipe', 'inherit'], env })
  const exit = new Promise(resolve => child.once('exit', resolve))
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
  return { child, exit, ticket: async () => (await lines.next()).value }
}

const chrome = await chromium.launch({ channel: 'chrome' })
const desktop = { width: 1536, height: 990 }
const mobile = { width: 390, height: 844 }
const context = await chrome.newContext({ viewport: desktop, reducedMotion: 'reduce', locale: 'pt-BR' })
const page = await context.newPage()
await page.addInitScript(() => localStorage.setItem('moki.splash', 'off'))
const button = name => page.getByRole('button', { name, exact: true }).first()
const dialog = page.getByRole('dialog').last()
let failures = 0
let base = ''
const shot = async name => {
  await page.evaluate(() => document.fonts.ready)
  await page.waitForTimeout(500)
  if (await button('Dispensar').isVisible()) await button('Dispensar').click()
  const wide = await page.evaluate(() => Array.from(document.querySelectorAll('body,main,aside,article,.page,.dialog-body,.status-bar'))
    .filter(el => el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 2).map(n => n.className || n.tagName))
  if (wide.length) { failures++; note('Conteúdo além da tela em ' + name + ': ' + wide.join(',')) }
  const scan = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  for (const issue of scan.violations) { failures++; note('Acessibilidade ' + name + ' ' + issue.id + ' ' + issue.nodes[0].target) }
  await page.screenshot({ path: target + '/' + name + '.png', animations: 'disabled' })
  note('Captura ' + name)
}
const api = path => page.evaluate(async p => {
  const r = await fetch(location.pathname + 'api' + p, { credentials: 'same-origin' })
  if (!r.ok) throw Error('API ' + r.status)
  return r.json()
}, path)

async function open(srv) {
  const ticket = await srv.ticket()
  if (!ticket?.startsWith('http://127.0.0.1:')) throw Error('O servidor de ensaio não abriu.')
  const [url, hash] = ticket.split('#')
  base = url
  await page.goto(url + '#' + hash)
  await page.waitForURL(u => !u.hash.includes('token'))
}

async function waitRound(pid, mid, number, limit) {
  const started = Date.now()
  let last = ''
  while (Date.now() - started < limit) {
    const m = await api(`/projects/${pid}/intel/${mid}`)
    const round = m.log.find(r => r.number === number)
    const state = round ? `${round.status} ${round.steps.filter(s => ['completed', 'failed'].includes(s.status)).length}/${round.steps.length}` : 'aguardando'
    if (state !== last) { note(`Rodada ${number}: ${state}`); last = state }
    if (round && ['completed', 'failed'].includes(round.status)) return m
    await page.waitForTimeout(3000)
  }
  throw Error(`Rodada ${number} não terminou em ${limit / 1000}s.`)
}

let srv = server()
const summary = { target: MISSION.target, started_at: new Date().toISOString(), rounds: [], restart: null }
try {
  page.setDefaultTimeout(20_000)
  page.on('pageerror', e => { failures++; note('Erro na página: ' + e.message.slice(0, 120)) })
  await open(srv)
  await page.evaluate(() => localStorage.setItem('moki.ui.chat', 'closed'))
  await page.reload()
  await button('Nova missão').waitFor()
  await shot('01-inicio')
  await button('Nova missão').click()
  await dialog.getByLabel('Alvo').fill(MISSION.target)
  await dialog.getByLabel('Objetivo').fill(MISSION.objective)
  await dialog.getByRole('textbox', { name: /Domínios oficiais/ }).fill(MISSION.domains)
  await dialog.getByRole('textbox', { name: /Feeds oficiais/ }).fill(MISSION.feeds)
  await dialog.getByRole('textbox', { name: /Produtos/ }).fill(MISSION.products)
  await dialog.getByLabel(/Requisitos de inteligência/).fill(MISSION.requirements)
  await dialog.getByLabel(/Hipóteses concorrentes/).fill(MISSION.hypotheses)
  await dialog.getByLabel('Ritmo').selectOption('24')
  await dialog.getByLabel('Rodadas').fill('2')
  await dialog.getByLabel('Encerrar quando todos os requisitos forem respondidos').uncheck()
  await shot('02-assistente')
  await button('Ver prévia').click()
  await dialog.getByText('Coletas por rodada').waitFor()
  await shot('03-previa-autorizacao')
  await button('Autorizar e iniciar').click()
  await page.waitForURL(u => /#\/project\/[^/]+\/intel\/[^/]+/.test(u.hash))
  const [, pid, , mid] = new URL(page.url()).hash.replace('#/', '').split('/')
  summary.mission_id = mid
  note('Missão autorizada ' + mid.slice(0, 8))
  await page.waitForTimeout(4000)
  await shot('04-rodada-em-coleta')
  let m = await waitRound(pid, mid, 1, 15 * 60_000)
  summary.rounds.push({ number: 1, status: m.log[0].status, requests: m.log[0].requests, items: m.items.length, notes: m.log[0].notes,
    steps: m.log[0].steps.map(s => ({ name: s.name, status: s.status, summary: s.summary })) })
  await page.waitForTimeout(2500)
  for (const [index, view] of ['Síntese', 'Perfil e cronologia', 'Exposição', 'Contrainteligência', 'Entidades', 'Hipóteses', 'Fontes', 'Rodadas', 'Produto'].entries()) {
    await button(view).click()
    await page.waitForTimeout(view === 'Entidades' ? 1500 : 400)
    await shot(`${String(index + 5).padStart(2, '0')}-${view.toLowerCase().normalize('NFD').replace(/[^a-z ]/g, '').replaceAll(' ', '-')}`)
  }
  await page.setViewportSize(mobile)
  await button('Síntese').click()
  await shot('14-celular-sintese')
  await button('Exposição').click()
  await shot('15-celular-exposicao')
  await page.setViewportSize(desktop)

  // Rodada 2 imediata e queda do servidor no meio da coleta.
  await button('Síntese').click()
  await button('Coletar agora').click()
  const deadline = Date.now() + 6 * 60_000
  let progress = 0
  while (Date.now() < deadline) {
    m = await api(`/projects/${pid}/intel/${mid}`)
    const r2 = m.log.find(r => r.number === 2)
    progress = r2 ? r2.steps.filter(s => ['completed', 'failed'].includes(s.status)).length : 0
    if (progress >= 4) break
    await page.waitForTimeout(1500)
  }
  assert.ok(progress >= 4, 'A rodada 2 não avançou antes da queda simulada.')
  note(`Encerrando o servidor no meio da rodada 2 (${progress} etapas concluídas)`)
  summary.restart = { steps_before: progress, at: new Date().toISOString() }
  srv.child.stdin.end()
  await srv.exit
  note('Servidor encerrado. Reiniciando sobre a mesma base descartável.')
  srv = server()
  await open(srv)
  await page.evaluate(([p, i]) => { location.hash = `#/project/${p}/intel/${i}` }, [pid, mid])
  m = await waitRound(pid, mid, 2, 15 * 60_000)
  summary.restart.resumed_at = new Date().toISOString()
  const r2 = m.log.find(r => r.number === 2)
  summary.rounds.push({ number: 2, status: r2.status, requests: r2.requests, items: m.items.length, notes: r2.notes,
    steps: r2.steps.map(s => ({ name: s.name, status: s.status, summary: s.summary })) })
  await page.waitForTimeout(2500)
  await button('Rodadas').click()
  await shot('16-rodadas-apos-reinicio')
  await button('Síntese').click()
  await shot('17-sintese-rodada-2')
  await button('Inteligência').first().click()
  await shot('18-pagina-inteligencia')

  m = await api(`/projects/${pid}/intel/${mid}`)
  const a = m.assessment
  Object.assign(summary, {
    finished_at: new Date().toISOString(), status: m.status, stop_reason: m.stop_reason, requests: m.requests,
    max_requests: m.max_requests, items: m.items.length, versions: m.history.length, alerts: m.alerts.length,
    providers: a.coverage.providers, grades: a.grades,
    requirements: a.requirements.map(r => ({ id: r.id, status: r.status, likelihood: r.likelihood, confidence: r.confidence })),
    indicators: a.indicators.map(i => ({ type: i.type, severity: i.severity, text: i.text })),
    exposure: { kev: a.exposure.kev, ransomware: a.exposure.ransomware, kev_recent: a.exposure.kev_recent, critical: a.exposure.critical, epss_high: a.exposure.epss_high },
    entities: a.entities.length, edges: a.edges.length, profile: a.profile.map(f => ({ key: f.key, value: f.value, contradiction: f.contradiction })),
    ach: a.ach && { favored: a.ach.favored, scores: a.ach.scores }, bluf: a.bluf, failures,
  })
  if (process.argv.includes('--capturas')) {
    writeFileSync('docs/testing/v3/produto-fortinet.md', m.report.content)
  }
  writeFileSync(target + '/ensaio-osint.json', JSON.stringify({ ...summary, log }, null, 2))
  note(`Concluído: ${m.items.length} itens, ${m.requests}/${m.max_requests} consultas, ${failures} falhas de interface.`)
} catch (error) {
  failures++
  note('Falha: ' + error.message)
  writeFileSync(target + '/ensaio-osint.json', JSON.stringify({ ...summary, error: error.message, log }, null, 2))
  await page.screenshot({ path: target + '/erro.png' }).catch(() => {})
} finally {
  await chrome.close()
  srv.child.stdin.end()
  await srv.exit
}
process.exit(failures ? 1 : 0)
