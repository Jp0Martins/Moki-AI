import { button, checkLayout, dialog, expect, field, test } from './fixtures'

test('Pesquisa web local · aprovação e execução reais até o bloqueio de rede da base efêmera', async ({ page, app }) => {
  // A fixture inicia a base descartável com MOKI_BLOCK_PUBLIC=1. Só liberar as rotas do servidor local.
  for (const action of ['plan', 'start']) {
    await page.route(app.url + 'api/web/' + action, route => {
      const body = route.request().postDataJSON()
      if (action === 'start' && (body.synthesize || !body.approved || body.urls.length)) return route.abort()
      return route.continue()
    })
  }
  await page.route(app.url + 'api/projects/*/web/*/export', route =>
    route.request().method() === 'GET' ? route.continue() : route.abort())
  await app.open()
  const question = 'O que é o IPCA e o que mostram as publicações recentes?'
  await field(page, 'Pergunta ou endereço HTTPS').fill(question)
  await button(page, 'Planejar pesquisa web').click()
  await expect(dialog(page).locator('.web-consent code')).toHaveText('IPCA')
  await expect(dialog(page).locator('.web-consent')).toContainText('SIDRA')
  await expect(dialog(page).locator('.web-consent')).not.toContainText(question)
  const local = dialog(page).getByRole('checkbox', { name: /Síntese com IA local/ })
  if (await local.count() && await local.isChecked()) {
    await local.uncheck()
    await button(page, 'Atualizar prévia').click()
  }
  await expect(button(page, 'Autorizar e pesquisar')).toBeEnabled()
  await checkLayout(page)
  await button(page, 'Autorizar e pesquisar').click()
  await expect(page.locator('main h1')).toHaveText(question)
  await expect(page.locator('.web-notes')).toContainText('Pesquisa sem rede nesta base de teste.', { timeout: 25_000 })
  await expect(button(page, 'Abrir relatório')).toBeVisible({ timeout: 25_000 })
  await expect(page.locator('.web-result')).toHaveCount(0)
  const url = page.url()
  await page.reload()
  await expect(page).toHaveURL(url)
  await expect(page.locator('main h1')).toHaveText(question)
  await expect(page.locator('.web-answer')).toBeVisible()
  const download = page.waitForEvent('download')
  await button(page, 'Exportar JSON').click()
  const file = await download
  const chunks: Buffer[] = []
  for await (const chunk of await file.createReadStream()) chunks.push(chunk)
  expect(JSON.parse(Buffer.concat(chunks).toString('utf8'))).toMatchObject({ version: 2, question, web: { results: [] } })
  await file.delete()
  await button(page, 'Abrir relatório').click()
  await expect(page.locator('.report-paper')).toContainText('Pesquisa sem rede nesta base de teste.')
  await checkLayout(page)
})
