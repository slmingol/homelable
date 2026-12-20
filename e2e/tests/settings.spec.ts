/** Settings: every auto-sync section renders, and Save writes without an error. */
import { test, expect } from './fixtures'

test('settings opens with every importer section', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Settings', { exact: true }).first().click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('heading', { name: 'Settings' })).toBeVisible()
  for (const section of [
    'Proxmox', 'Unraid', 'XCP-ng', 'UniFi', 'OPNsense', 'pfSense', 'SNMP', 'Tailscale',
  ]) {
    // The headings are upper-cased by CSS; the text itself is "<name> auto-sync".
    await expect(
      dialog.getByText(new RegExp(`^${section} auto-sync$`, 'i')),
      `the ${section} auto-sync section is missing`,
    ).toBeVisible()
  }
})

test('saving settings succeeds', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Settings', { exact: true }).first().click()
  await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Settings saved')).toBeVisible()
})

test('a saved auto-sync switch is still on after reopening Settings', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Settings', { exact: true }).first().click()
  const dialog = page.getByRole('dialog')
  // Only an importer whose server env is set shows its switch. pfSense is the one the suite's stack sets.
  const toggle = dialog.getByLabel('Toggle pfSense auto-sync')
  test.skip(!(await toggle.isVisible()), 'the stack has no PFSENSE_URL and PFSENSE_API_KEY')
  const wasOn = await toggle.isChecked()
  await toggle.click()
  await dialog.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Settings saved')).toBeVisible()

  await page.reload()
  await page.getByText('Settings', { exact: true }).first().click()
  const again = page.getByRole('dialog').getByLabel('Toggle pfSense auto-sync')
  await expect(again).toBeChecked({ checked: !wasOn })

  // Put it back, so the next run starts the same.
  await again.click()
  await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Settings saved')).toBeVisible()
})
