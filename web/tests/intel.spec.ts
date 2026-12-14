import AxeBuilder from '@axe-core/playwright'
import { test, expect, button, checkLayout, dialog } from './fixtures'
import type { Page } from '@playwright/test'

/** Fontes sintéticas (MOKI_INTEL_REPLAY=sintetico): alvo fictício Aurora Redes, sem rede. */
const DOMAIN = 'aurora-redes-ficticia.com'

async function scan(page: Page, step: string) {
  const audit = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect.soft(audit.violations.map(v => ({ id: v.id, nodes: v.nodes.slice(0, 3).map(n => n.target) })), step).toEqual([])
}

async function plan(page: Page) {
  await button(page, 'Nova missão').click()
  const d = dialog(page)
  await d.getByLabel('Alvo').fill('Aurora Redes')
  await d.getByLabel('Objetivo').fill('Perfil, exposição a vulnerabilidades exploradas e sinais de imitação da marca.')
  await d.locator('summary', { hasText: 'Detalhes avançados' }).click()
  await d.getByRole('textbox', { name: /Domínios oficiais/ }).fill(DOMAIN)
  await d.getByRole('textbox', { name: /Feeds oficiais/ }).fill(`https://www.${DOMAIN}/avisos/feed.xml`)
  await d.getByLabel(/Requisitos de inteligência/).fill('Qual é a resposta do fabricante às falhas exploradas no AuroraOS?')
  await d.getByLabel(/Hipóteses concorrentes/).fill(
    'A falha do AuroraOS foi explorada em campanhas de ransomware\nA falha do AuroraOS não teve exploração confirmada')
  await d.getByLabel('Ritmo').selectOption('0')
  await d.getByLabel('Síntese com IA local').uncheck()
  await button(page, 'Ver prévia').click()
  await expect(d).toContainText('Coletas por rodada')
  await expect(d).toContainText('Wikidata')
  await expect(d).toContainText('CISA KEV')
}

test('Missão OSINT completa · prévia, autorização, rodada, produto e contrainteligência', async ({ page, app }) => {
  test.setTimeout(120_000)
  await app.open()
  await plan(page)
  await scan(page, 'prévia da missão')
  await button(page, 'Autorizar e iniciar').click()
  await expect(page.getByRole('heading', { name: /Aurora Redes/ })).toBeVisible()
  await expect(page.getByText('Conclusão principal · rodada 1')).toBeVisible({ timeout: 60_000 })
  await expect(page.locator('.mission-head .chip')).toHaveText('Concluída')
  await expect(page.locator('.requirements')).toContainText('Respondido')
  await scan(page, 'síntese da missão')
  await checkLayout(page)

  await button(page, 'Perfil e cronologia').click()
  await expect(page.locator('.intel-table')).toContainText('divergente')
  await expect(page.locator('.timeline')).toContainText('incluída no KEV')

  await button(page, 'Exposição').click()
  await expect(page.locator('.intel-table')).toContainText('CVE-2026-41001')
  await expect(page.locator('.intel-table')).toContainText('Conhecido')

  await button(page, 'Contrainteligência').click()
  await expect(page.locator('.alerts')).toContainText('possível imitação')
  await expect(page.locator('.alerts')).toContainText('aurora-redes-suporte.com')
  await expect(page.locator('.alerts')).toContainText('reprodução')
  await scan(page, 'contrainteligência')

  await button(page, 'Entidades').click()
  await expect(page.locator('.graph-canvas canvas').first()).toBeVisible()
  await expect(page.locator('.intel-table')).toContainText('AuroraOS')
  await expect(page.locator('.intel-table')).not.toContainText('Titular Que Não Deve Aparecer')

  await button(page, 'Hipóteses').click()
  await expect(page.locator('.ach-score.favored')).toContainText('ransomware')
  const cell = page.locator('.ach .cell').first()
  await cell.click()
  await expect(cell).toHaveClass(/manual/)
  await button(page, 'Reavaliar agora').click()
  await expect(page.getByText('Avaliação refeita com seus ajustes')).toBeVisible()

  await button(page, 'Fontes').click()
  await page.locator('.intel-item').first().click()
  await expect(dialog(page)).toContainText('SHA-256')
  await expect(dialog(page)).toContainText('Graduação')
  await dialog(page).getByRole('button', { name: 'Fechar' }).click()

  await button(page, 'Acervo').click()
  await expect(page.locator('.archive-row').first()).toBeVisible()
  expect(await page.locator('.archive-row').count()).toBeGreaterThan(0)
  await expect(page.locator('.archive-meta').first()).toContainText('guardado pelo Moki')
  await page.getByRole('radio', { name: 'Nota' }).check()
  await page.getByLabel('Título do item').fill('Pista do analista')
  await page.getByLabel('Texto da nota').fill('conferir domínio suspeito')
  await button(page, 'Guardar').click()
  await expect(page.locator('.archive-row', { hasText: 'Pista do analista' })).toBeVisible()
  await scan(page, 'acervo da missão')
  await page.locator('.archive-row', { hasText: 'Pista do analista' }).getByRole('button', { name: 'Remover do acervo' }).click()
  await expect(page.locator('.archive-row', { hasText: 'Pista do analista' })).toHaveCount(0)

  await button(page, 'Rodadas').click()
  await expect(page.locator('.round').first()).toContainText('Rodada 1')
  await expect(page.locator('.round-steps')).toContainText('Emitir o produto de inteligência')

  await button(page, 'Produto').click()
  await expect(page.locator('.report-paper')).toContainText('Conclusão principal (BLUF)')
  await expect(page.locator('.report-paper')).toContainText('Metodologia e limites')

  await page.setViewportSize({ width: 390, height: 844 })
  await button(page, 'Síntese').click()
  await checkLayout(page)
  await scan(page, 'missão em tela estreita')
  await page.setViewportSize({ width: 1440, height: 900 })
  await button(page, 'Inteligência').first().click()
  await expect(page.locator('.mission-card')).toContainText('Aurora Redes')
})

test('Ativo próprio exige comprovação por DNS antes da missão', async ({ page, app }) => {
  test.setTimeout(90_000)
  await app.open()
  await page.getByRole('navigation', { name: 'Espaço de trabalho' }).getByRole('button', { name: 'Inteligência' }).click()
  await page.getByLabel('Domínio próprio').fill('www.' + DOMAIN)
  await button(page, 'Adicionar domínio').click()
  await expect(page.locator('.asset-row')).toContainText('moki-verify=')
  await button(page, 'Conferir TXT').click()
  await expect(page.locator('.asset-row')).toContainText('Controle comprovado')
  await scan(page, 'página de inteligência')
  await button(page, 'Nova missão').click()
  const d = dialog(page)
  await d.getByText('Ativo próprio', { exact: true }).click()
  await d.getByLabel('Domínio próprio').fill(DOMAIN)
  await d.getByLabel('Objetivo').fill('Exposição pública do domínio próprio da empresa.')
  await d.getByLabel('Ritmo').selectOption('0')
  await d.getByLabel('Síntese com IA local').uncheck()
  await button(page, 'Ver prévia').click()
  await expect(d).toContainText('controle comprovado')
  await button(page, 'Autorizar e iniciar').click()
  await expect(page.getByText('Conclusão principal · rodada 1')).toBeVisible({ timeout: 60_000 })
  await button(page, 'Contrainteligência').click()
  await expect(page.locator('.alerts')).toContainText('DMARC')
  await expect(page.locator('.alerts')).toContainText('strict-transport-security')
})

test('Pausa de emergência bloqueia novas missões', async ({ page, app }) => {
  await app.open()
  await button(page, 'Pausa de emergência').click()
  await button(page, 'Pausar tudo').click()
  await expect(button(page, 'Nova missão')).toBeDisabled()
})
