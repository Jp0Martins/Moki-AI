import AxeBuilder from '@axe-core/playwright'
import type { Page } from '@playwright/test'
import { button, checkLayout, createProject, dialog, expect, field, test } from './fixtures'
import { mockWeb } from './web-mocks'

test.describe('Biblioteca do projeto · simulação sem tráfego público', () => {
  async function review(page: Page, state: string) {
    await checkLayout(page)
    if (process.env.MOKI_A11Y_EXTENDED !== '1') return
    const report = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
    expect.soft(report.violations.map(v => ({
      id: v.id, nodes: v.nodes.slice(0, 3).map(n => ({ target: n.target, reason: n.failureSummary })),
    })), state).toEqual([])
  }
  const question = 'O que é o IPCA e o que mostram as publicações recentes?'
  const research = async (page: Page) => {
    await field(page, 'Pergunta ou endereço HTTPS').fill(question)
    await button(page, 'Planejar pesquisa web').click()
    await expect(button(page, 'Autorizar e pesquisar')).toBeEnabled()
    await button(page, 'Autorizar e pesquisar').click()
    await expect(page.getByRole('heading', { name: 'Resposta do Moki' })).toBeVisible()
  }
  const summary = (page: Page) => page.locator('.library-summary [role="status"]')

  test('Sem pesquisas, a Biblioteca explica o que vai aparecer', async ({ page, app }) => {
    await mockWeb(page)
    await app.open()
    await createProject(page)
    await button(page, 'Biblioteca').click()
    await expect(page.getByRole('heading', { name: 'Ainda não há recortes' })).toBeVisible()
    await expect(page.getByText('organizadas por data')).toBeVisible()
    await review(page, 'biblioteca-vazia')
  })

  test('Cronologia por coleta e publicação, busca, filtros combinados e limpeza', async ({ page, app }) => {
    await mockWeb(page)
    await app.open()
    await research(page)
    await button(page, 'Biblioteca').click()
    await expect(page.getByRole('heading', { name: 'Biblioteca de fontes' })).toBeVisible()
    const counts = page.getByRole('term').locator('..')
    await expect(counts.filter({ hasText: 'Recortes' }).getByRole('definition')).toHaveText('3')
    await expect(counts.filter({ hasText: 'Pesquisas' }).getByRole('definition')).toHaveText('1')
    await expect(summary(page)).toContainText('Cronologia por coleta')
    await expect(page.getByRole('heading', { name: /dezembro de 2026/ })).toBeVisible()
    await expect(page.locator('.library-row')).toHaveCount(3)
    await review(page, 'biblioteca-cronologia')

    // A ordenação por publicação agrupa pelo dia do editor e empurra itens sem data para o fim.
    await field(page, 'Ordenar biblioteca').selectOption('published-desc')
    await expect(summary(page)).toContainText('Cronologia por publicação')
    await expect(summary(page)).toContainText('Sem data completa no fim')
    await expect(page.getByRole('heading', { name: /novembro de 2026/ })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Sem data completa' })).toBeVisible()
    const groups = page.locator('.library-period h2')
    await expect(groups.last()).toHaveText(/Sem data completa/)

    // Busca textual e contagem da seleção.
    await field(page, 'Buscar na biblioteca').fill('cesta')
    await expect(page.locator('.library-row')).toHaveCount(1)
    await expect(summary(page)).toContainText('1 de 3 recortes')
    await field(page, 'Buscar na biblioteca').fill('nada-disso-existe')
    await expect(page.getByText('Nenhum recorte corresponde aos filtros.')).toBeVisible()
    await field(page, 'Buscar na biblioteca').fill('')

    // Filtros combinados por fonte e indicador.
    await button(page, 'Filtros').click()
    await expect(page.locator('#library-filters')).toBeVisible()
    await field(page, 'Fonte pública').selectOption({ label: 'Repositório do Ipea' })
    await expect(page.locator('.library-row')).toHaveCount(1)
    await expect(page.locator('.library-row')).toContainText('Possível repetição de [1]')
    await expect(page.locator('.library-row')).toContainText('1 alerta')
    await field(page, 'Indicador').selectOption({ label: 'Com alertas' })
    await expect(summary(page)).toContainText('1 de 3 recortes')
    await field(page, 'Indicador').selectOption({ label: 'Citados na resposta' })
    await expect(page.getByText('Nenhum recorte corresponde aos filtros.')).toBeVisible()
    await review(page, 'biblioteca-filtros')
    await page.getByRole('button', { name: 'Limpar filtros' }).click()
    await expect(page.locator('.library-row')).toHaveCount(3)
    await expect(summary(page)).toContainText('Cronologia por publicação')
  })

  test('Recorte abre a fonte, a pesquisa de origem e volta à Biblioteca com o estado preservado', async ({ page, app }) => {
    await mockWeb(page)
    await app.open()
    await research(page)
    // Da operação, o atalho leva à Biblioteca do projeto.
    await expect(button(page, 'Biblioteca do projeto')).toBeVisible()
    await button(page, 'Biblioteca do projeto').click()
    await expect(page.getByRole('heading', { name: 'Biblioteca de fontes' })).toBeVisible()

    // O recorte abre a mesma ficha de fonte usada na pesquisa.
    await field(page, 'Buscar na biblioteca').fill('cesta')
    await page.getByRole('button', { name: /^Abrir recorte \[2\]/ }).click()
    await expect(dialog(page).getByRole('heading', { name: 'Fonte [2]' })).toBeVisible()
    await page.keyboard.press('Escape')

    // A linha aponta para a pesquisa que coletou o recorte.
    await page.getByRole('button', { name: /^Abrir pesquisa .* recorte \[2\]/ }).click()
    await expect(page.getByRole('heading', { name: question })).toBeVisible()
    await expect(button(page, 'Voltar à biblioteca')).toBeVisible()
    await button(page, 'Voltar à biblioteca').click()
    await expect(page.getByRole('heading', { name: 'Biblioteca de fontes' })).toBeVisible()
    await expect(field(page, 'Buscar na biblioteca')).toHaveValue('cesta')
    await expect(page.getByRole('button', { name: /^Abrir pesquisa .* recorte \[2\]/ })).toBeFocused()

    // Fora do caminho da Biblioteca, o rótulo não sugere retorno.
    await button(page, 'Operações').click()
    await page.locator('.operations-list .row-main').filter({ hasText: question }).click()
    await expect(button(page, 'Biblioteca do projeto')).toBeVisible()
  })

  test('Versões de releitura aparecem na cronologia e têm filtro próprio', async ({ page, app }) => {
    await mockWeb(page, { history: 'changed' })
    await app.open()
    await research(page)
    await button(page, 'Biblioteca').click()
    const counts = page.getByRole('term').locator('..')
    await expect(counts.filter({ hasText: 'Recortes' }).getByRole('definition')).toHaveText('4')
    await expect(counts.filter({ hasText: 'Pesquisas' }).getByRole('definition')).toHaveText('2')
    await expect(page.locator('.library-version')).toHaveText(/Conteúdo alterado/)
    await button(page, 'Filtros').click()
    await field(page, 'Indicador').selectOption({ label: 'Conteúdo alterado' })
    await expect(page.locator('.library-row')).toHaveCount(1)
    await expect(page.locator('.library-row .web-source-id')).toHaveText('[1]')
    await field(page, 'Indicador').selectOption({ label: 'Com versão anterior' })
    await expect(page.locator('.library-row')).toHaveCount(1)
  })

  test('No celular, a Biblioteca mantém leitura e controles sem estourar a tela', async ({ page, app }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await mockWeb(page)
    await app.open()
    await research(page)
    await button(page, 'Biblioteca').click()
    await expect(page.getByRole('heading', { name: 'Biblioteca de fontes' })).toBeVisible()
    await button(page, 'Filtros').click()
    await expect(page.locator('#library-filters')).toBeVisible()
    await review(page, 'biblioteca-celular')
    await page.getByRole('button', { name: /^Abrir recorte \[1\]/ }).click()
    await expect(dialog(page).getByRole('heading', { name: 'Fonte [1]' })).toBeVisible()
    await page.keyboard.press('Escape')
    await review(page, 'biblioteca-celular-filtros')
  })

  test('A paleta de comandos encontra a Biblioteca pelos sinônimos', async ({ page, app }) => {
    await mockWeb(page)
    await app.open()
    await research(page)
    await page.keyboard.press('Control+k')
    await dialog(page).getByRole('combobox').or(dialog(page).locator('input')).first().fill('recortes')
    await dialog(page).getByRole('option', { name: /Biblioteca/ }).or(dialog(page).getByText('Biblioteca', { exact: true })).first().click()
    await expect(page.getByRole('heading', { name: 'Biblioteca de fontes' })).toBeVisible()
  })
})
