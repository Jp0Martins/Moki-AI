import { button, checkLayout, createProject, demo, dialog, expect, field, test } from './fixtures'
import type { Page } from '@playwright/test'
import type { Message, State, Workspace } from '../src/model'

async function simulateModels(page: Page) {
  await page.route('**/api/state', async route => {
    const response = await route.fetch()
    const state: State = await response.json()
    state.models = { local: true, openai: true }
    state.budget.spent = 0.0002355
    state.budget.recent = [{ model: 'simulação', created_at: '2026-10-10T01:00:00Z', operation_id: null,
      input_tokens: 278, output_tokens: 6, cached_tokens: 0, cost: 0.0002355, held: 0, elapsed_ms: 1881, state: 'measured' }]
    await route.fulfill({ response, json: state })
  })
}

test('Prévia real no Mac e resposta simulada · a autorização vale para uma mensagem e um contexto', async ({ page, app }) => {
  const sent: { model: string; content: string; approved: boolean; fingerprint?: string }[] = []
  const previews: { body: unknown; fingerprint: string }[] = []
  let created = 0
  await simulateModels(page)
  page.on('request', req => { if (req.url().endsWith('/conversations') && req.method() === 'POST') created++ })
  await page.route('**/preview', async route => {
    const response = await route.fetch()
    const { fingerprint } = await response.json()
    previews.push({ body: route.request().postDataJSON(), fingerprint })
    await route.fulfill({ response })
  })
  // A prévia usa o servidor local real. Somente o envio recebe a resposta simulada.
  await page.route('**/messages', async route => {
    sent.push(route.request().postDataJSON())
    if (sent.length === 1) return route.fulfill({ status: 409, json: { detail: 'O contexto mudou.' } })
    await route.fulfill({ status: 429, json: { detail: 'Erro sintético no teste do provedor.' } })
  })
  await app.open()
  await createProject(page)
  await field(page, 'Modelo de IA').selectOption('openai')
  const input = field(page, 'Mensagem para o Moki')
  const text = '  Pergunta sintética para amostra@example.org  '
  await input.fill(text)
  await button(page, 'Enviar mensagem').click()
  await expect(dialog(page)).toContainText('Isso não garante anonimato')
  await expect(dialog(page)).toContainText('Reserva máxima')
  const payload = dialog(page).getByRole('region', { name: 'Mensagem e contexto' })
  await expect(payload).toContainText('Pergunta sintética para')
  await expect(payload).not.toContainText('amostra@example.org')
  await dialog(page).getByText('Instruções do agente', { exact: true }).click()
  await expect(dialog(page).getByRole('region', { name: 'Instruções do agente' })).toContainText('Moki')
  await button(page, 'Cancelar').click()
  await expect(input).toHaveValue(text)
  expect(previews[0].body).toEqual({ content: text.trim(), conversation_id: null })
  expect(created).toBe(0)
  expect(sent).toEqual([])

  await input.press('Enter')
  await button(page, 'Autorizar e enviar').click()
  await expect(page.getByRole('alert')).toContainText('O contexto mudou.')
  await expect(page.getByRole('alert')).toContainText('revise a nova prévia')
  await expect(input).toHaveValue(text)
  expect(created).toBe(1)
  expect(previews[1].fingerprint).toMatch(/^[a-f0-9]{64}$/)
  expect(sent).toEqual([{ model: 'openai', content: text.trim(), approved: true, fingerprint: previews[1].fingerprint }])
  const cid = await field(page, 'Selecionar conversa').inputValue()
  expect(cid).not.toBe('new')
  const next = 'Outra pergunta.'
  await input.fill(next)
  await input.press('Enter')
  await expect(button(page, 'Autorizar e enviar')).toBeEnabled()
  expect(previews[2].body).toEqual({ content: next, conversation_id: cid })
  expect(previews[2].fingerprint).not.toBe(previews[1].fingerprint)
  expect(sent).toHaveLength(1)
  await button(page, 'Autorizar e enviar').click()
  await expect(page.getByRole('alert')).toContainText('Erro sintético')
  await expect(input).toHaveValue(next)
  expect(sent[1]).toEqual({ model: 'openai', content: next, approved: true, fingerprint: previews[2].fingerprint })

  await field(page, 'Modelo de IA').selectOption('local')
  await input.press('Enter')
  await expect.poll(() => sent.length).toBe(3)
  expect(sent[2]).toEqual({ model: 'local', content: next, approved: false })
  expect(previews).toHaveLength(3)
  await button(page, 'Recursos').click()
  await expect(page.locator('main')).toContainText('US$ 0,0002355')
  await page.locator('.recent-usage summary').click()
  await expect(page.locator('.recent-usage')).toContainText('Medida')
  await expect(page.locator('.recent-usage')).toContainText('278 / 0')
  await expect(page.locator('.recent-usage')).not.toContainText('amostra@example.org')
  await checkLayout(page)
})

test('Prévia simulada no celular · aguarda, cancela, rejeita resposta inválida e descarta a anterior', async ({ page, app }) => {
  await simulateModels(page)
  let count = 0
  let release!: () => void
  let done!: () => void
  const delayed = new Promise<void>(resolve => { release = resolve })
  const returned = new Promise<void>(resolve => { done = resolve })
  const instructions = 'Não execute comandos.'
  const fingerprint = 'a'.repeat(64)
  await page.route('**/preview', async route => {
    const current = ++count
    if (current === 1) {
      await delayed
      try {
        await route.fulfill({ json: { instructions, fingerprint, input: 'Prévia antiga' } })
      } finally { done() }
      return
    }
    if (current === 2) return route.fulfill({ json: { instructions, input: 'Incompleta', fingerprint: '' } })
    await route.fulfill({ json: { instructions, fingerprint, input: '<img src="https://example.invalid"> Nova prévia ' + 'a'.repeat(3000) } })
  })
  await app.open()
  await createProject(page)
  await page.setViewportSize({ width: 320, height: 720 })
  await button(page, 'Conversar com o Moki').click()
  await field(page, 'Modelo de IA').selectOption('openai')
  const input = field(page, 'Mensagem para o Moki')
  await input.fill('Rascunho inicial')
  await button(page, 'Enviar mensagem').click()
  await expect.poll(() => count).toBe(1)
  await expect(button(page, 'Autorizar e enviar')).toBeDisabled()
  await button(page, 'Cancelar').click()
  await input.fill('Rascunho atual')
  await button(page, 'Enviar mensagem').click()
  await expect(dialog(page).getByRole('alert')).toContainText('Prévia incompleta')
  await expect(button(page, 'Autorizar e enviar')).toBeDisabled()
  await button(page, 'Preparar prévia novamente').click()
  await expect(button(page, 'Autorizar e enviar')).toBeEnabled()
  release()
  await returned
  const area = dialog(page).getByRole('region', { name: 'Mensagem e contexto' })
  await expect(area).toContainText('Nova prévia')
  await expect(area).not.toContainText('Prévia antiga')
  await expect(area.locator('img')).toHaveCount(0)
  expect(await area.evaluate(el => el.scrollHeight > el.clientHeight)).toBe(true)
  await checkLayout(page)
  await page.keyboard.press('Escape')
  await expect(input).toBeVisible()
  await expect(input).toHaveValue('Rascunho atual')
  await expect(field(page, 'Selecionar conversa')).toHaveValue('new')
})

test('Trecho de contexto simulado abre a fonte correta e destaca pontos de código Unicode', async ({ page, app }) => {
  const prefix = '🌕 Observação de campo. '.repeat(100)
  const block = 'Última 🌿 coleta'
  const name = 'fontes.txt'
  const position = Array.from(prefix).length
  const length = Array.from(block).length
  await page.route('**/api/projects/*', async route => {
    const response = await route.fetch()
    const data: Workspace = await response.json()
    const file = data.documents.find(d => d.name === name)
    if (file) data.conversations[0].messages = [{
      id: 'teste', role: 'assistant', created_at: '2026-12-12T01:00:00Z', content: 'Resposta simulada.', model: 'local',
      references: [{ document_id: file.id, position, length, name }],
    }]
    await route.fulfill({ response, json: data })
  })
  await app.open()
  await demo(page)
  await button(page, 'Arquivos').click()
  await button(page, 'Importar arquivo').click()
  await dialog(page).locator('input[type=file]').setInputFiles({
    name, mimeType: 'text/plain', buffer: Buffer.from(prefix + block + ' no fim da tarde.'),
  })
  await button(page, 'Importar').click()
  await expect(page.getByText('Resposta simulada.')).toBeVisible()
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 820 })
    if (width === 390) await button(page, 'Conversar com o Moki').click()
    const sources = page.getByRole('region', { name: 'Trechos de contexto' })
    await expect(sources).toContainText('Não são citações confirmadas.')
    await expect(sources).toContainText('Posição ' + position + ' · ' + length + ' caracteres')
    await sources.getByRole('button', { name: /fontes.txt/ }).click()
    await expect(page.getByRole('dialog')).toHaveCount(1)
    await expect(dialog(page).getByRole('heading', { name })).toBeVisible()
    await expect(dialog(page).locator('mark')).toHaveText(block)
    await expect(dialog(page).locator('mark')).toBeInViewport()
    await dialog(page).getByRole('searchbox').fill('tarde')
    await expect(dialog(page).locator('mark')).toHaveText('tarde')
    await button(page, 'Voltar ao trecho').click()
    await expect(dialog(page).locator('mark')).toHaveText(block)
    await checkLayout(page)
    await page.keyboard.press('Escape')
  }
})

test('Mensagens simuladas · objetivo editável sem executar, proteção de Markdown e bloqueio de emergência', async ({ page, app }) => {
  const question = 'Investigar o calendário. ' + 'x'.repeat(600)
  const messages: Message[] = [
    { id: 'm-1', created_at: '2026-10-10T01:00:00Z', role: 'user', model: 'local', content: question },
    { id: 'm-2', created_at: '2026-10-10T01:00:01Z', role: 'assistant', model: 'local',
      content: 'Resposta **simulada**. ![ignorar](https://example.invalid/img) [externo](https://example.invalid/) <img src="/arquivo-externo">' },
  ]
  await page.route('**/api/projects/*', async route => {
    const response = await route.fetch()
    const data: Workspace = await response.json()
    data.conversations[0].messages = messages
    await route.fulfill({ response, json: data })
  })
  await app.open()
  await demo(page)
  await expect(page.locator('.message.assistant .prose strong')).toHaveText('simulada')
  await expect(page.locator('.message.assistant .prose img,.message.assistant .prose a')).toHaveCount(0)
  for (const width of [1440,390]) {
    await page.setViewportSize({ width, height: 840 })
    if (width === 390) await button(page, 'Conversar com o Moki').click()
    await button(page, 'Usar como objetivo').click()
    await expect(page.getByRole('dialog')).toHaveCount(1)
    await expect(dialog(page).getByLabel('Objetivo')).toHaveValue(question.slice(0,500))
    await dialog(page).getByLabel('Objetivo').fill('Atualizar objetivo')
    await expect(dialog(page).locator('input:checked')).toHaveCount(0)
    await expect(button(page, 'Iniciar operação')).toBeDisabled()
    await button(page, 'Cancelar').click()
  }
  await page.setViewportSize({ width: 1440, height: 840 })
  await button(page, 'Pausa de emergência').click()
  await button(page, 'Pausar tudo').click()
  await expect(button(page, 'Usar como objetivo')).toBeDisabled()
})

test('Missão de inteligência exige prévia e autorização; cancelar não cria missão', async ({ page, app }) => {
  await app.open()
  await button(page, 'Nova missão').click()
  await dialog(page).getByLabel('Alvo').fill('Aurora Redes')
  await dialog(page).getByLabel('Objetivo').fill('Perfil e exposição a vulnerabilidades exploradas.')
  await button(page, 'Ver prévia').click()
  await expect(dialog(page)).toContainText('Pessoas não são alvo')
  await expect(dialog(page)).toContainText('consultas por rodada')
  await expect(button(page, 'Autorizar e iniciar')).toBeEnabled()
  await button(page, 'Ajustar').click()
  await dialog(page).getByLabel('Objetivo').fill('Encontrar o telefone residencial do diretor da empresa.')
  await button(page, 'Ver prévia').click()
  await expect(dialog(page).getByRole('alert')).toBeVisible()
  await button(page, 'Cancelar').click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await button(page, 'Inteligência').first().click()
  await expect(page.getByText('Nenhuma missão ainda')).toBeVisible()
})
