import AxeBuilder from '@axe-core/playwright'
import { test, expect, button, demo, checkLayout } from './fixtures'
import type { Page } from '@playwright/test'

async function scan(page: Page, step: string) {
  const audit = await new AxeBuilder({ page }).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze()
  expect.soft(audit.violations.map(v => ({
    id: v.id,
    nodes: v.nodes.slice(0, 3).map(n => ({ target: n.target, reason: n.failureSummary })),
  })), step).toEqual([])
}

async function viewport(page: Page, width: number, height: number) {
  await page.setViewportSize({ width, height })
  // O evento de matchMedia pode chegar um quadro depois da mudança de largura.
  await expect(page.locator('.sidebar')).toHaveCount(width <= 840 ? 0 : 1)
}

test('Axe · início, formulário, área de trabalho e tema claro', async ({ page, app }) => {
  await app.open()
  await scan(page, 'Início')
  await button(page, 'Criar projeto').click()
  await scan(page, 'Formulário')
  await page.keyboard.press('Escape')
  await demo(page)
  await scan(page, 'Projeto')
  await button(page, 'Usar tema claro').click()
  await scan(page, 'Tema claro')
  if (process.env.MOKI_A11Y_EXTENDED === '1') {
    test.setTimeout(100_000)
    await button(page, 'Usar tema escuro').click()
    await expect(button(page, 'Abrir relatório da última operação')).toBeVisible({ timeout: 20_000 })
    await button(page, 'Nova operação').click()
    await scan(page, 'Criar operação')
    await page.keyboard.press('Escape')
    await button(page, 'Abrir relatório da última operação').click()
    await expect(page.locator('.report-paper .prose')).toBeVisible()
    await scan(page, 'Relatório')
    for (const width of [1440, 390]) {
      await viewport(page, width, 824)
      for (const name of ['Evidências', 'Grafo', 'Arquivos', 'Relatórios', 'Contexto', 'Operações', 'Visão geral']) {
        await page.getByRole('navigation', { name: 'Seções do projeto' }).getByRole('button', { name, exact: true }).click()
        await expect(page.locator('main h1')).toBeVisible()
        await scan(page, name + ' · ' + width)
        await checkLayout(page)
      }
    }
    await button(page, 'Conversar com o Moki').click()
    await scan(page, 'Chat')
    await page.keyboard.press('Escape')
    await button(page, 'Abrir menu').click()
    await scan(page, 'Menu')
    await page.keyboard.press('Escape')
    await viewport(page, 1376, 900)
    for (const name of ['Ferramentas', 'Recursos', 'Configurações']) {
      await button(page, name).click()
      await scan(page, name)
    }
  }
})

test('Desktop e celular · seções cabem na janela e a conversa usa gaveta', async ({ page, app }) => {
  await app.open()
  for (const width of [320, 390, 768, 1120, 1440]) {
    await viewport(page, width, 815)
    await checkLayout(page)
  }
  await demo(page)
  await expect(button(page, 'Abrir relatório da última operação')).toBeVisible({ timeout: 20000 })
  for (const width of [320, 390, 768, 1120, 1121, 1280]) {
    await viewport(page, width, 800)
    for (const name of ['Evidências','Grafo','Arquivos','Relatórios','Contexto','Operações','Visão geral']) {
      await page.getByRole('navigation', { name: 'Seções do projeto' }).getByRole('button', { name, exact: true }).click()
      await expect(page.locator('main h1')).toBeVisible()
      await checkLayout(page)
    }
    if (width <= 1120) {
      await button(page, 'Conversar com o Moki').click()
      await expect(page.getByRole('dialog')).toBeVisible()
      await checkLayout(page)
      await button(page, 'Recolher conversa').click()
    }
  }
})
