import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  reporter: 'list',
  workers: 2,
  timeout: 55_000,
  projects: [
    { name: 'Chrome', use: { browserName: 'chromium', channel: process.env.PLAYWRIGHT_CHANNEL || 'chrome' } },
    ...(process.env.MOKI_BROWSERS === '1' ? [
      { name: 'WebKit', use: { browserName: 'webkit' as const } },
      { name: 'Firefox', use: { browserName: 'firefox' as const } },
    ] : []),
  ],
  expect: { timeout: 8_000 },
  use: {
    locale: 'pt-BR',
    viewport: { width: 1440, height: 960 },
    reducedMotion: 'reduce',
    serviceWorkers: 'block',
    trace: 'off',
    screenshot: 'off',
    video: 'off',
  },
})
