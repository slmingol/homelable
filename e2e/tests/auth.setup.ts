import { test as setup, expect } from '@playwright/test'
import { mkdirSync, writeFileSync } from 'node:fs'

// Sign in once through the real form and keep the session for every other test.
setup('sign in', async ({ page }) => {
  const user = process.env.E2E_USER ?? 'admin'
  const pass = process.env.E2E_PASS
  if (!pass) throw new Error('Set E2E_PASS to the stack\'s admin password')

  await page.goto('/')
  await page.getByLabel('Username').fill(user)
  await page.getByLabel('Password').fill(pass)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Import from…')).toBeVisible()
  // The first-run tour card covers the lower right corner: turn it off for the whole suite.
  const tour = page.getByRole('button', { name: "Don't show again" })
  if (await tour.isVisible()) await tour.click()
  await page.context().storageState({ path: '.auth/state.json' })
  // The app keeps its token in sessionStorage, which storageState does not carry.
  // fixtures.ts puts it back before each test's first page load.
  const session = await page.evaluate(() => JSON.stringify(Object.fromEntries(Object.entries(sessionStorage))))
  mkdirSync('.auth', { recursive: true })
  writeFileSync('.auth/session.json', session)
})
