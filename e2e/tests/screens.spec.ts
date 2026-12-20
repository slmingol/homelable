/**
 * Takes a picture of each key screen into results/screens/, for a person or an
 * agent to look at. It asserts nothing but "the screen opened": judging the
 * picture is the reviewer's job. The other specs police behaviour.
 */
import { test, expect, openImportPicker, pickerProducts } from './fixtures'
import type { Page } from '@playwright/test'

const shot = (page: Page, name: string) =>
  page.screenshot({ path: `results/screens/${name}.png`, fullPage: false })

test('screens', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('Import from…')).toBeVisible()
  await page.waitForTimeout(800)
  await shot(page, '01-canvas')

  await openImportPicker(page)
  await shot(page, '02-import-picker')
  const products = await pickerProducts(page)
  await page.keyboard.press('Escape')
  for (const [i, product] of products.entries()) {
    await expect(page.locator('[role="dialog"][data-open]')).toHaveCount(0)
    await openImportPicker(page)
    await page.getByRole('button', { name: `Import from ${product}` }).click()
    await expect(page.locator('[role="dialog"][data-open]')).toBeVisible()
    await page.waitForTimeout(300)
    await shot(page, `03-import-${String(i + 1).padStart(2, '0')}-${product.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`)
    await page.keyboard.press('Escape')
  }

  await expect(page.locator('[role="dialog"][data-open]')).toHaveCount(0)
  await page.getByText('Settings', { exact: true }).first().click()
  await expect(page.getByRole('dialog').getByRole('heading', { name: 'Settings' })).toBeVisible()
  await shot(page, '04-settings')
  await page.keyboard.press('Escape')

  await expect(page.locator('[role="dialog"][data-open]')).toHaveCount(0)
  await page.getByText('Device Inventory', { exact: true }).first().click()
  await expect(page.getByRole('dialog').getByRole('heading', { name: /Device Inventory/ })).toBeVisible()
  await shot(page, '05-inventory')
  await page.getByRole('dialog').getByText('MAC', { exact: true }).first().click()
  await page.waitForTimeout(400)
  await shot(page, '06-device-sheet')
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')

  await expect(page.locator('[role="dialog"][data-open]')).toHaveCount(0)
  await page.getByRole('button', { name: /Auto Place/ }).click()
  await expect(page.getByRole('dialog').getByText('Auto-place topology')).toBeVisible()
  await shot(page, '07-auto-place')
})
