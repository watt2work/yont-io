import { mkdir } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

const tag = (id: string, name: string, equipment_id: string, unit: string) => ({
  id, name, equipment_id, equipment_name: equipment_id, source: 'pg-report', unit,
  descriptor: '', instrument_tag: '', active: true,
})
const tags = [tag('00000000-0000-0000-0000-000000000001', 'active_power', 'generator-1', 'MW'),
  tag('00000000-0000-0000-0000-000000000002', 'bearing_temperature', 'generator-1', '°C'),
  tag('00000000-0000-0000-0000-000000000003', 'active_power', 'generator-2', 'MW')]

test('a report opened from a facility link waits for that facility before querying or speaking', async ({ page }) => {
  const catalog = { 'demo-ges': 'Konya GES', 'demo-hes': 'Yeşilırmak HES' }
  const user = { subject: 'operator', roles: ['operator'], sites: Object.keys(catalog), equipment_ids: null, synthetic: true }
  const requests: string[] = []
  let releaseDirectory!: () => void
  const directory = new Promise<void>(resolve => { releaseDirectory = resolve })
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname
    const site = path.split('/')[1] === 'sites' ? path.split('/')[2] : ''
    const resource = path.split('/api/v1')[1]
    const send = (json: unknown) => route.fulfill({ json })
    if (resource === '/session/providers') return send({ mode: 'pilot' })
    if (resource === '/session/portal') return send({ database: 'yont-io', layout: {}, revision: 1 })
    if (resource === '/session') return send(site ? { ...user, site_id: site } : { ...user, site_catalog: catalog })
    if (resource === '/modules') {
      if (site === 'demo-ges') await directory
      return send({ modules: [{ id: 'reports', name: 'Reports', route: '/reports' }] })
    }
    if (resource === '/assets') return send({ assets: [{ id: site, kind: 'site', site_id: site, name: site }] })
    if (resource === '/dataport/tags') { requests.push(path); return send({ database: site, tags: [tags[0]] }) }
    if (resource === '/dataport/query') {
      requests.push(path)
      return send({ series: [{ id: tags[0].id, rows: [{ time: new Date().toISOString(), value: 12, quality: 'good', unit: 'MW' }] }] })
    }
    if (resource === '/reports/speech') {
      requests.push(path)
      return route.fulfill({ contentType: 'audio/wav', body: Buffer.from('UklGRiQAAABXQVZFZm10IBAAAAABAAEAgLsAAAB3AQACABAAZGF0YQAAAAA=', 'base64') })
    }
    return send({})
  })
  await page.goto('/reports?site=demo-hes&lang=tr')
  try {
    await expect(page.getByRole('heading', { name: 'Ölçüm raporu' })).toBeVisible({ timeout: 20000 })
  } finally { releaseDirectory() }
  await expect(page.getByRole('region', { name: 'Rapor dilimleyicileri' }).getByRole('combobox', { name: 'Tesis' })).toHaveValue('demo-hes')
  await page.getByRole('button', { name: 'En yüksek değer', exact: true }).click()
  await expect(page.locator('.report-answer')).toContainText('Yeşilırmak HES')
  await expect.poll(() => requests).toEqual(['dataport/tags', 'dataport/query', 'reports/speech'].map(path => '/sites/demo-hes/api/v1/' + path))
})

test('report slicers update charts, detail rows, and grounded answers', async ({ page }) => {
  test.setTimeout(90_000)
  const errors: string[] = []
  const speechRequests: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.addInitScript(() => {
    class FakeRecognition {
      lang = ''
      onresult: ((event: unknown) => void) | null = null
      onerror: (() => void) | null = null
      onend: (() => void) | null = null
      start() { this.onresult?.({ results: [[{ transcript: 'What is the minimum?' }]] }); this.onend?.() }
      stop() { this.onend?.() }
    }
    Object.defineProperty(window, 'SpeechRecognition', { value: FakeRecognition })
  })
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname
    const send = (json: unknown) => route.fulfill({ json })
    if (path.endsWith('/session/providers')) return send({ mode: 'pilot' })
    if (path.endsWith('/session/portal')) return send({ database: 'yont-io', layout: {}, revision: 1 })
    if (path.endsWith('/session')) return send({ subject: 'operator', display_name: 'Operator', roles: ['operator'],
      sites: ['demo-hes'], site_id: 'demo-hes', enterprise: 'yont.io', equipment_ids: null, synthetic: true })
    if (path.endsWith('/modules')) return send({ modules: [{ id: 'reports', name: 'Reports', route: '/reports' }] })
    if (path.endsWith('/assets')) return send({ assets: [{ id: 'demo-hes', kind: 'site', name: 'Demo HES', site_id: 'demo-hes' }] })
    if (path.endsWith('/dataport/tags')) return send({ database: 'demo', tags, more: false })
    if (path.endsWith('/reports/speech')) {
      speechRequests.push(route.request().postDataJSON().text)
      return route.fulfill({ contentType: 'audio/wav', body: Buffer.from('UklGRiQAAABXQVZFZm10IBAAAAABAAEAgLsAAAB3AQACABAAZGF0YQAAAAA=', 'base64') })
    }
    if (path.endsWith('/dataport/query')) {
      const body = route.request().postDataJSON()
      expect(body.tags.length).toBeGreaterThan(0)
      const start = Date.parse(body.start)
      const span = Date.parse(body.end) - start
      return send({ series: body.tags.map((id: string) => ({ id, rows: [0, 1, 2, 3, 4, 5].map((index) => ({
        time: new Date(start + span * (index + 0.2) / 6).toISOString(), value: index + 10, unit: tags.find(item => item.id === id)?.unit,
        quality: index === 3 ? 'bad' : 'good',
      })) })) })
    }
    return send({})
  })
  await page.goto('/reports?site=demo-hes')
  await expect(page.getByRole('heading', { name: 'Measurement report' })).toBeVisible({ timeout: 30_000 })
  await expect(page.locator('.report-chart canvas')).toBeVisible()
  await expect(page.locator('.report-detail tbody tr')).toHaveCount(6)
  await page.locator('.report-filter-grid label').nth(1).locator('select').selectOption('generator-2')
  await expect(page.locator('.report-empty')).toBeVisible()
  await page.locator('.report-tags input').check()
  await expect(page.locator('.report-chart canvas')).toBeVisible()
  await page.getByRole('textbox', { name: 'Ask the report' }).fill('What is the maximum?')
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await expect(page.locator('.report-answer')).toContainText('maximum value is 15 MW')
  await page.getByRole('button', { name: 'Ask by voice' }).click()
  await expect(page.locator('.report-answer')).toContainText('minimum value is 10 MW')
  const refreshed = page.waitForResponse(response => response.url().endsWith('/dataport/query') && response.request().method() === 'POST')
  await page.locator('.report-filter-grid label').nth(2).locator('select').selectOption('168')
  await refreshed
  await expect(page.locator('.report-chart canvas')).toBeVisible()
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await expect(page.locator('.report-answer')).toContainText('minimum value is 10 MW')
  expect(errors).toEqual([])
  await page.getByRole('switch', { name: 'Turkish interface' }).click()
  await page.getByRole('textbox', { name: 'Rapora soru sor' }).fill('En yüksek değer kaç?')
  await page.getByRole('button', { name: 'Sor', exact: true }).click()
  await expect.poll(() => speechRequests.length).toBe(1)
  expect(speechRequests[0]).toContain('en yüksek')
  const capture = process.env.YONT_IO_E2E_CAPTURE
  if (capture) {
    await mkdir(capture, { recursive: true })
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.screenshot({ path: capture + '/reports-desktop.png', fullPage: true, animations: 'disabled' })
    await page.setViewportSize({ width: 390, height: 844 })
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.screenshot({ path: capture + '/reports-mobile.png', fullPage: true, animations: 'disabled' })
  }
})
