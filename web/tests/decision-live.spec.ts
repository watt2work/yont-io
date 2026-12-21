import { expect, test } from '@playwright/test'

test('a changed observation clears the validated report and cancels speech', async ({ page }) => {
  await page.route('**/santralpilot/well?lang=tr', async route => {
    const response = await route.fetch()
    await route.fulfill({ response, body: (await response.text()).replace('<head>', '<head><meta name="yont-io-rehearsal" content="local">') })
  })
  await page.route('**/rehearsal/resources/*', route => route.fulfill({status:503}))
  await page.route('**/rehearsal/review/well-now', route => route.fulfill({ json: {
    choice: 'VERIFY_OBSERVATION_TIME', tr:'Örnek karar metni', en:'Example decision note', ms:890,
  } }))
  await page.goto('/santralpilot/well?lang=tr')
  await page.locator('.case-phases button').last().click()
  await page.getByRole('button',{name:'inference-mac ile incele'}).click()
  await expect(page.locator('.live-note')).toContainText('Örnek karar metni')
  await expect(page.locator('.machine').first()).toContainText('Ölçüm alınamadı')
  await page.getByRole('button',{name:'09.10',exact:true}).click()
  await expect(page.locator('.live-note')).toHaveCount(0)
  await expect(page.getByRole('button',{name:'Kararı dinle'})).toHaveCount(0)
})
