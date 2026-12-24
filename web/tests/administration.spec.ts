import { expect, test } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  const password = process.env.YONT_IO_ENGINEER_PASSWORD
  test.skip(!password, 'The pilot administrator account is required.')
  const response = await page.request.post('/api/v1/session/login', {data: {username: 'engineer', password}})
  expect(response.ok()).toBeTruthy()
  await page.addInitScript(() => localStorage.setItem('yont-io.language', 'en'))
})

test('administrator can find an online user and follow a module through the catalog', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto('/admin/analytics')
  await expect(page.getByRole('columnheader', {name: 'Current module'})).toBeVisible()
  await page.getByRole('searchbox').fill('engineer')
  await expect(page.locator('.adm-table tbody')).toContainText('engineer')
  await page.getByRole('button', {name:'Monthly', exact:true}).click()
  await expect(page.getByRole('button', {name:'Monthly', exact:true})).toHaveAttribute('aria-pressed','true')
  await page.goto('/admin/topology?view=facility-apps')
  await page.getByRole('button', {name:'Expand all details'}).click()
  await expect(page.locator('.diagram-card details[open]')).toHaveCount(4)
  await expect(page.locator('.inventory').first()).toContainText('sw_asset')
  await page.getByRole('button', {name:'Collapse details'}).click()
  await page.getByLabel('Find a component').fill('sw_mail_delivery')
  await page.locator('.topology-search').getByRole('button', {name:/Delivery queue and history/i}).first().click()
  await expect(page.getByRole('region', {name:'Component details'})).toContainText('sw_mail_delivery')
  await expect(page).toHaveURL(/node=mail-outbox/)
  await page.reload()
  await expect(page.locator('[data-node-key="mail-outbox"]')).toHaveAttribute('aria-pressed','true')
  const profiles = page.getByLabel('Installation profile')
  const original = await profiles.inputValue()
  const other = original === 'multi-site' ? 'standalone' : 'multi-site'
  await profiles.selectOption(other)
  await expect(page.locator('.topology-intro')).toContainText('reference diagram')
  await expect(page.locator('[data-topology-site]')).toHaveCount(0)
  await profiles.selectOption(original)
  await expect(page.locator('[data-topology-site]').first()).toBeVisible()
  expect(errors).toEqual([])
})

test('the cost ledger shows the period total billed for API usage', async ({ page }) => {
  await page.route('**/api/v1/admin/costs?*', async route => {
    const response = await route.fetch()
    const report = await response.json()
    report.summary.billed = '12.34'
    await route.fulfill({ response, json: report })
  })
  await page.goto('/admin/costs')
  const spend = page.locator('.cost-ledger dl > div').filter({ hasText: 'API spend' })
  await expect(spend.locator('dd')).toHaveText('$12.34')
})

test('topology details and live facility readings remain reachable on a phone', async ({ page }) => {
  await page.setViewportSize({width:390,height:844})
  await page.goto('/admin/topology?view=module-data')
  await page.locator('[data-node-key="trend-ui"]').click()
  const inspector = page.getByRole('region', {name:'Component details'})
  await expect(inspector).toContainText('sw_trend_item')
  await expect(inspector.getByRole('heading')).toBeInViewport()
  await expect(page.locator('[data-topology-site]').first()).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
})
