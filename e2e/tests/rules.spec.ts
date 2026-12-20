/** The page rules must fire. These tests pass only when they do. */
import { test, expect } from './fixtures'

test('the rules catch a request that answers 404', async ({ page }) => {
  test.fail()
  await page.goto('/')
  await expect(page.getByText('Import from…')).toBeVisible()
  await page.evaluate(() => fetch('/api/v1/this-route-does-not-exist'))
})

test('the rules catch a console error', async ({ page }) => {
  test.fail()
  await page.goto('/')
  await page.evaluate(() => console.error('boom'))
})

test('allow() accepts a named exception', async ({ page, allow }) => {
  // The browser also logs the 404 to the console, without the URL.
  allow(/this-route-does-not-exist|status of 404/)
  await page.goto('/')
  await expect(page.getByText('Import from…')).toBeVisible()
  await page.evaluate(() => fetch('/api/v1/this-route-does-not-exist'))
})
