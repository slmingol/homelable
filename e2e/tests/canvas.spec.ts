/** The canvas toolbar. */
import { test, expect } from './fixtures'

test('the toolbar offers Auto Layout and a Radial view that toggles', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('button', { name: /Auto Layout/ })).toBeVisible()
  const radial = page.getByRole('button', { name: /Radial/ })
  await expect(radial).toHaveAttribute('aria-pressed', 'false')
  await radial.click()
  await expect(radial).toHaveAttribute('aria-pressed', 'true')
  await radial.click()
  await expect(radial).toHaveAttribute('aria-pressed', 'false')
})
