/** The canvas toolbar: the buttons the placer and layout tools hang off. */
import { test, expect } from './fixtures'

test('the toolbar offers Auto Place, and its dialog opens and closes', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: /Auto Place/ }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByText('Auto-place topology')).toBeVisible()
  await expect(dialog.getByLabel('Canvas')).toBeVisible()
  await dialog.getByRole('button', { name: 'Cancel' }).click()
  await expect(dialog).toBeHidden()
})
