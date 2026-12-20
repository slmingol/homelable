/** The device inventory: it lists devices, and each importer has a source filter. */
import { test, expect } from './fixtures'

test('the inventory opens with a filter for each importer', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Device Inventory', { exact: true }).first().click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('heading', { name: /Device Inventory/ })).toBeVisible()
  for (const source of ['All', 'IP scan', 'Proxmox', 'UniFi', 'OPNsense', 'pfSense', 'XCP-ng', 'SNMP']) {
    await expect(dialog.getByRole('button', { name: source, exact: true }), `${source} filter`).toBeVisible()
  }
})

test('a device sheet opens, with the SNMP section', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Device Inventory', { exact: true }).first().click()
  const dialog = page.getByRole('dialog')
  // A device card shows its MAC next to the "MAC" label.
  await dialog.getByText('MAC', { exact: true }).first().click()
  await expect(page.getByText(/SNMP not enabled|No data yet|Poll now/).first()).toBeVisible()
})
