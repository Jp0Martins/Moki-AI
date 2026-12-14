import { test as base, expect, type Page } from '@playwright/test'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { createInterface } from 'node:readline'

type App = {
  open: (options?: { splash?: boolean }) => Promise<void>
  url: string
  errors: string[]
}

/** Banco efêmero, trabalhador real. A suíte não usa a base local do proprietário. */
export const test = base.extend<{ app: App }>({
  app: async ({ page }, use) => {
    // A abertura de 5 s tem teste próprio (splash.spec.ts); nos demais fica desligada.
    await page.addInitScript(() => localStorage.setItem('moki.splash', 'off'))
    const server = spawn('../.venv/bin/python', ['-B', '../scripts/browser-test.py'], {
      stdio: ['pipe', 'pipe', 'inherit'],
      env: { ...process.env, MOKI_PUBLIC_TRIAL: '0', MOKI_BLOCK_PUBLIC: '1' },
    })
    const output = createInterface({ input: server.stdout })[Symbol.asyncIterator]()
    const exit = once(server, 'exit')
    const errors: string[] = []
    try {
      const ticket = (await output.next()).value as string | undefined
      if (!ticket) throw new Error('Não foi possível iniciar o servidor de teste.')
      const [url, hash] = ticket.split('#')
      if (!url.startsWith('http://127.0.0.1:') || !hash?.startsWith('token=')) throw new Error('URL local inválida.')
      page.on('pageerror', err => errors.push(err.message.replace(/#token=\S+/gi, '[redigido]')))
      await page.route('**/*', route => {
        const target = route.request().url()
        if (!target.startsWith(url) || /\/messages$|\/sources\/nasa$|\/web\//.test(target.slice(url.length))) {
          errors.push('Requisição inesperada bloqueada.')
          return route.abort()
        }
        return route.continue()
      })
      await use({
        url,
        errors,
        open: async ({ splash = false } = {}) => {
          if (splash) await page.addInitScript(() => localStorage.removeItem('moki.splash'))
          // O ingresso nunca entra no endereço de navegação registrado pelo teste.
          await page.addInitScript(fragment => {
            if (!sessionStorage.getItem('boot')) {
              sessionStorage.setItem('boot', '1')
              history.replaceState(null, '', '#' + fragment)
            }
          }, hash)
          await page.goto(url)
          if (splash) return
          await expect(button(page, 'Nova missão')).toBeVisible()
          await expect(page).toHaveURL(url)
        },
      })
      expect(errors).toEqual([])
    } finally {
      await page.close()
      server.stdin.end()
      await exit
    }
  },
})
export { expect }
export const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
export const dialog = (page: Page) => page.getByRole('dialog').last()
export const field = (page: Page, label: string) => page.getByLabel(label, { exact: true })

export async function createProject(page: Page, name = 'Dossiê Norte') {
  await button(page, 'Criar projeto').click()
  await dialog(page).getByLabel('Nome do projeto').fill(name)
  await dialog(page).getByLabel('Objetivo').fill('Verificar o histórico das datas.')
  await dialog(page).getByRole('button', { name: 'Criar projeto' }).click()
  await expect(page.getByRole('heading', { name, exact: true })).toBeVisible()
}

/** Base fictícia da suíte (Horizonte). Só existe com MOKI_TEST_SEED=1; a interface do app não a oferece. */
export async function seed(page: Page) {
  const id = await page.evaluate(async () => {
    const response = await fetch(location.pathname + 'api/demo', {
      method: 'POST', credentials: 'same-origin', headers: { 'X-Moki': '1', 'Content-Type': 'application/json' }, body: '{}',
    })
    if (!response.ok) throw new Error('Base de teste indisponível: ' + response.status)
    return (await response.json()).id as string
  })
  await page.evaluate(pid => { location.hash = '#/project/' + pid + '/overview' }, id)
  return id
}

export async function demo(page: Page) {
  await seed(page)
  await expect(button(page, 'Nova operação')).toBeVisible()
}

export async function checkLayout(page: Page) {
  await page.evaluate(() => document.fonts.ready)
  const overflow = await page.evaluate(() =>
    Array.from(document.querySelectorAll('body, main, aside, article, .page, .dialog-body, .topbar, .status-bar'))
      .filter(el => el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 2)
      .map(el => el.className || el.tagName))
  expect(overflow).toEqual([])
}

