/** The device inventory: it lists devices, and each importer has a source filter. */
import { test, expect } from './fixtures'

test('the inventory opens with a filter for each importer', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Device Inventory', { exact: true }).first().click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('heading', { name: /Device Inventory/ })).toBeVisible()
  for (const source of ['All', 'IP scan', 'Zigbee', 'Z-Wave', 'Proxmox', 'Unraid', 'UniFi', 'Omada', 'OPNsense', 'Tailscale', 'SNMP']) {
    await expect(dialog.getByRole('button', { name: source, exact: true }), `${source} filter`).toBeVisible()
  }
})

test('a device sheet opens', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Device Inventory', { exact: true }).first().click()
  const dialog = page.getByRole('dialog')
  // A device card shows its MAC next to the "MAC" label.
  await dialog.getByText('MAC', { exact: true }).first().click()
  await expect(page.getByText('Identity', { exact: true })).toBeVisible()
})
