/**
 * One journey per importer, built from the picker itself: a new importer that
 * registers a tile is opened, checked and closed here without a new test.
 */
import { test, expect, openImportPicker, pickerProducts } from './fixtures'

test('the picker offers every importer, once', async ({ page }) => {
  await page.goto('/')
  await openImportPicker(page)
  const products = await pickerProducts(page)
  expect(products.length).toBeGreaterThanOrEqual(10)
  expect(new Set(products).size).toBe(products.length)
  for (const name of ['pfSense', 'OPNsense', 'XCP-ng', 'Proxmox VE', 'UniFi', 'SNMP / LLDP']) {
    expect(products, `the picker lacks ${name}`).toContain(name)
  }
})

test('every importer opens its dialog and closes again', async ({ page }) => {
  await page.goto('/')
  await openImportPicker(page)
  const products = await pickerProducts(page)
  await page.keyboard.press('Escape')

  for (const product of products) {
    await test.step(product, async () => {
      // Picking a tile closes the picker, so each importer starts from a fresh one.
      await expect(page.locator('[role="dialog"][data-open]')).toHaveCount(0)
      await openImportPicker(page)
      await page.getByRole('button', { name: `Import from ${product}` }).click()
      // Each dialog is titled "<product> Import" (Zigbee2MQTT, Z-Wave JS… keep their own wording).
      // The picker is still fading out while the dialog fades in: pick the open one.
      const dialog = page.locator('[role="dialog"][data-open]')
      await expect(dialog).toBeVisible()
      await expect(dialog.getByRole('heading').first()).toContainText(/import/i)
      await expect(dialog.getByRole('button', { name: /test connection|connect|fetch|import/i }).first()).toBeVisible()
      await page.keyboard.press('Escape')
      await expect(page.locator('[role="dialog"][data-open]')).toHaveCount(0)
    })
  }
})

test('the pfSense dialog tests a connection through the server env', async ({ page }) => {
  test.skip(!process.env.E2E_PFSENSE_URL, 'set E2E_PFSENSE_URL to the PFSENSE_URL of the stack')
  await page.goto('/')
  await openImportPicker(page)
  await page.getByRole('button', { name: 'Import from pfSense' }).click()
  await page.getByPlaceholder('https://192.168.1.1').fill(process.env.E2E_PFSENSE_URL!)
  await page.getByRole('button', { name: /test connection/i }).click()
  await expect(page.getByText(/Connected to pfSense/)).toBeVisible({ timeout: 30_000 })
})
