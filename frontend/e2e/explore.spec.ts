import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'

// Runs against scripts/e2e_backend.py: the real API and PyVO code path with a SYNTHETIC TAP service.
test.skip(process.env.E2E_LIVE === '1', 'deterministic suite runs without E2E_LIVE')

test('guided example: query, inspect, validate, download bundle', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('welcome')).toBeVisible()
  await page.getByRole('button', { name: 'Pleiades (M45)' }).click()
  await page.getByRole('button', { name: 'Run query' }).click()
  await expect(page.getByRole('tab', { name: 'Results (60)' })).toBeVisible()

  await page.locator('[role=row][data-index="0"]').click()
  await expect(page.getByTestId('selected-id')).toContainText('Gaia DR3 65225812899613312')
  await expect(page.getByTestId('status-badge')).toHaveAttribute('data-status', 'complete')
  await expect(page.getByRole('region', { name: 'Query validation' })).toContainText('QUERY_STATUS')

  await page.getByRole('tab', { name: 'Export' }).click()
  const downloadPromise = page.waitForEvent('download')
  await page.getByTestId('bundle-link').click()
  await expect(page.getByTestId('toast')).toContainText('download started')
  const download = await downloadPromise
  expect(download.suggestedFilename()).toMatch(/_bundle\.zip$/)
  const path = test.info().outputPath('bundle.zip')
  await download.saveAs(path)
  const bytes = readFileSync(path)
  expect(bytes.subarray(0, 2).toString()).toBe('PK') // a real zip archive
})

test('user-limited result is flagged when the row limit is reached', async ({ page }) => {
  await page.goto('/')
  await page.getByText('Query options').click()
  await page.getByLabel('Row limit').fill('20')
  await page.getByRole('button', { name: 'Run query' }).click()
  await expect(page.getByTestId('banner-status')).toHaveAttribute('data-status', 'user_limited')
  await expect(page.getByRole('tab', { name: 'Results (20)' })).toBeVisible()
})

test('keyboard-only query submission and tab navigation', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Object name or coordinates').focus()
  await page.keyboard.press('Enter')
  const results = page.getByRole('tab', { name: /Results/ })
  await expect(results).toBeVisible()
  await results.focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByRole('tab', { name: 'Plots' })).toHaveAttribute('aria-selected', 'true')
})

test('invalid input is rejected before a request is sent', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Search radius (arcmin)').fill('45')
  await page.getByRole('button', { name: 'Run query' }).click()
  await expect(page.getByRole('alert')).toContainText('30 arcmin')
  await expect(page.getByTestId('welcome')).toBeVisible()
})
