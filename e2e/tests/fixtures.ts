/**
 * Every test gets the page rules for free. A test fails when its page:
 *   - logs a console error or an uncaught exception,
 *   - makes a request that fails or answers 4xx/5xx.
 * That is what lets the suite police screens nobody wrote a test for.
 *
 * `allow(/pattern/)` names an expected exception, for one test. Rules that stop
 * firing are caught by rules.spec.ts.
 */
import { test as base, expect, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'

interface Police {
  allow: (pattern: RegExp) => void
}

export const test = base.extend<{ police: Police; allow: (pattern: RegExp) => void }>({
  // Sign the page in: restore the sessionStorage the setup project saved.
  page: async ({ page }, use) => {
    const session = readFileSync('.auth/session.json', 'utf8')
    await page.addInitScript((raw) => {
      for (const [key, value] of Object.entries(JSON.parse(raw) as Record<string, string>)) {
        sessionStorage.setItem(key, value)
      }
    }, session)
    await use(page)
  },

  police: [
    async ({ page }, use) => {
      const consoleErrors: string[] = []
      const network: string[] = []
      const patterns: RegExp[] = []
      // Only the stack under test is policed. A third party (the GitHub release check the
      // version badge makes, rate-limited to 403) is not ours to fail on.
      const ours = (url: string) => {
        try {
          return new URL(url).origin === new URL(page.url() === 'about:blank' ? baseOrigin : page.url()).origin
        } catch {
          return true
        }
      }
      const baseOrigin = new URL(process.env.E2E_BASE_URL ?? 'http://localhost:3000').origin
      page.on('console', (msg) => {
        if (msg.type() !== 'error') return
        const where = msg.location().url
        if (where && !ours(where)) return
        consoleErrors.push(msg.text())
      })
      page.on('pageerror', (err) => consoleErrors.push(`uncaught: ${err.message}`))
      page.on('requestfailed', (req) => {
        if (!ours(req.url())) return
        // A request the page itself cancelled (navigation, a closed dialog) is not a failure.
        if (req.failure()?.errorText !== 'net::ERR_ABORTED') {
          network.push(`${req.method()} ${req.url()} — ${req.failure()?.errorText}`)
        }
      })
      page.on('response', (res) => {
        if (ours(res.url()) && res.status() >= 400) network.push(`${res.request().method()} ${res.url()} — ${res.status()}`)
      })

      await use({ allow: (pattern) => patterns.push(pattern) })

      // Let a late response land, then judge.
      await page.waitForTimeout(250)
      const keep = (line: string) => !patterns.some((p) => p.test(line))
      expect.soft(consoleErrors.filter(keep), 'console errors').toEqual([])
      expect.soft(network.filter(keep), 'failed or 4xx/5xx requests').toEqual([])
    },
    { auto: true },
  ],

  allow: async ({ police }, use) => {
    await use(police.allow)
  },
})

export { expect }
export type { Page }

/** Open the "Import from…" picker. */
export async function openImportPicker(page: Page): Promise<void> {
  await page.getByText('Import from…').first().click()
  await expect(page.getByRole('heading', { name: 'Import from…' })).toBeVisible()
}

/** The product names on the picker's tiles, in order. */
export async function pickerProducts(page: Page): Promise<string[]> {
  const labels = await page.getByRole('button', { name: /^Import from / }).evaluateAll(
    (els) => els.map((el) => el.getAttribute('aria-label') ?? ''),
  )
  return labels.map((l) => l.replace(/^Import from /, ''))
}
