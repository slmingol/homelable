import { defineConfig } from '@playwright/test'

// The stack under test: E2E_BASE_URL (the frontend, which proxies /api).
const baseURL = process.env.E2E_BASE_URL ?? 'http://localhost:3000'

export default defineConfig({
  testDir: './tests',
  // One stack, one database: the tests share it, so they run in order.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 45_000,
  expect: { timeout: 8_000 },
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'report' }]],
  outputDir: 'results',
  use: {
    baseURL,
    // Self-signed certs on the stack are fine.
    ignoreHTTPSErrors: true,
    viewport: { width: 1600, height: 1000 },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'setup', testMatch: /.*\.setup\.ts/ },
    {
      name: 'ui',
      testMatch: /.*\.spec\.ts/,
      dependencies: ['setup'],
      use: { storageState: '.auth/state.json' },
    },
  ],
})
