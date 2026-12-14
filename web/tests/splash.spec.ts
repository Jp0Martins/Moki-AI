import { test, expect, button } from './fixtures'

test.describe('abertura', () => {
  test('aparece a cada entrada, some sozinha e pode ser pulada', async ({ page, app }) => {
    await page.emulateMedia({ reducedMotion: 'no-preference' })
    const started = Date.now()
    await app.open({ splash: true })
    const splash = page.getByRole('status', { name: 'Abrindo o Moki' })
    await expect(splash).toBeVisible()
    await expect(page.locator('[inert]')).toHaveCount(1)
    await expect(splash).toBeHidden({ timeout: 8000 })
    const elapsed = Date.now() - started
    expect(elapsed).toBeGreaterThan(3500)
    expect(elapsed).toBeLessThan(7500)
    await expect(button(page, 'Nova missão')).toBeVisible()

    await page.reload()
    await expect(splash).toBeVisible()
    await splash.click()
    await expect(splash).toBeHidden({ timeout: 1500 })
    await button(page, 'Nova missão').click()
    await expect(page.getByRole('dialog')).toBeVisible()
  })

  test('com movimento reduzido fica estática e curta', async ({ page, app }) => {
    const started = Date.now()
    await app.open({ splash: true })
    const splash = page.getByRole('status', { name: 'Abrindo o Moki' })
    await expect(splash).toBeVisible()
    await expect(splash).toBeHidden({ timeout: 4000 })
    expect(Date.now() - started).toBeLessThan(4000)
    await expect(button(page, 'Nova missão')).toBeVisible()
  })
})
