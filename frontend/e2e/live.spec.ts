import { expect, test } from '@playwright/test'

// Opt-in: requires `uvicorn api.main:app --port 8000` and network access to the ESA Gaia Archive.
test.skip(process.env.E2E_LIVE !== '1', 'live end-to-end test is opt-in (E2E_LIVE=1)')

test('live bounded Gaia DR3 query around the Pleiades (coordinates)', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('radio', { name: 'RA / Dec' }).click()
  await page.getByLabel('Search radius (arcmin)').fill('3')
  await page.getByRole('button', { name: 'Run query' }).click()
  await expect(page.getByRole('tab', { name: /Results \(\d+\)/ })).toBeVisible({ timeout: 200_000 })
  await expect(page.getByTestId('status-badge')).toBeVisible()
  await page.locator('[role=row][data-index="0"]').click()
  await expect(page.getByTestId('selected-id')).toContainText('Gaia DR3')
  await page.getByRole('tab', { name: 'Export' }).click()
  const download = page.waitForEvent('download')
  await page.getByTestId('bundle-link').click()
  const d = await download
  expect(d.suggestedFilename()).toMatch(/_bundle\.zip$/)
  await d.saveAs(test.info().outputPath('bundle.zip'))
})
