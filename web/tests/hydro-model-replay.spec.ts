import { mkdir, readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { expect, test } from '@playwright/test'

const origin = process.env.YONT_IO_E2E_URL || 'http://127.0.0.1:8000'
const engineer = process.env.YONT_IO_ENGINEER_PASSWORD
const localWrite = process.env.YONT_IO_E2E_WRITE === '1' && ['localhost', '127.0.0.1'].includes(new URL(origin).hostname)
const scope = 'site_id=hes-a&equipment_id=generator-1'
const artifacts = '/api/v1/hydro-cases'
const events = '/api/v1/events/hydro-models/C06'
const uiPath = '/artifacts?site=hes-a&equipment=generator-1'

test('a hydro case goes from a real Artifacts training run to a version-pinned Events replay', async ({ page }) => {
  test.skip(!engineer || !localWrite, 'Requires an isolated, writable loopback pilot with an engineer account.')
  test.setTimeout(90000)
  const login = await page.request.post('/api/v1/session/login', { data: { username: 'engineer', password: engineer } })
  expect(login.ok()).toBeTruthy()
  await page.addInitScript(() => localStorage.setItem('yont-io.language', 'en'))
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(uiPath)
  const gallery = page.getByRole('region', { name: 'Hydro anomaly detection' })
  await expect(gallery.getByRole('article')).toHaveCount(17)

  for (let index = 1; index <= 17; index++) {
    const id = 'C' + String(index).padStart(2, '0')
    const card = gallery.locator('[data-hydro-case="' + id + '"]')
    await card.getByRole('button').first().click()
    await expect(card.getByRole('tab')).toHaveText(['History', 'Train', 'Performance', 'Predict', 'Add Value', 'Report'])
    await card.getByRole('tab', { name: 'Performance' }).click()
    await expect(card.getByRole('heading', { name: 'Held-out test metrics' })).toBeVisible()
  }

  const card = gallery.locator('[data-hydro-case="C06"]')
  await card.getByRole('button').first().click()
  await card.getByRole('tab', { name: 'Train' }).click()
  const benchmarkWait = page.waitForResponse(r => r.url().includes('/hydro-cases/C06/train') && r.request().method() === 'POST')
  await card.getByRole('button', { name: 'Train model', exact: true }).click()
  const benchmark = await (await benchmarkWait).json()
  expect(benchmark.dataset.kind).toBe('public-bench')
  expect(benchmark.split.test).toBe(446)

  const detail = await (await page.request.get(artifacts + '/C06?' + scope)).json()
  const features: string[] = detail.site_features.map((item: {key: string}) => item.key)
  expect(features).toEqual(['pump_cycle_rate_residual', 'pressure_decay_rate_residual', 'actuator_duty_ratio'])
  expect(features).not.toEqual(benchmark.features.map((item: {key: string}) => item.key))
  const rows = [['episode', 'start', 'end', 'label', ...features].join(',')]
  for (let group = 0; group < 30; group++) {
    for (let observation = 0; observation < 10; observation++) {
      const label = observation % 2
      const start = 10 * (group * 10 + observation)
      const variation = group / 100
      rows.push([group, start, start + 10, label, 0.3 + 4 * label + variation,
        0.15 + 2 * label + variation, 0.2 + 0.35 * label + variation / 10].join(','))
    }
  }
  await card.getByLabel('Labeled CSV').setInputFiles({
    name: 'anonymous-windows.csv', mimeType: 'text/csv', buffer: Buffer.from(rows.join('\n')),
  })
  const uploadedWait = page.waitForResponse(r => r.url().includes('/hydro-cases/C06/train') && r.request().method() === 'POST')
  await card.getByRole('button', { name: 'Train model', exact: true }).click()
  const importedResponse = await uploadedWait
  expect(importedResponse.status(), await importedResponse.text()).toBe(200)
  const uploaded = await importedResponse.json()
  expect(uploaded.dataset.kind).toBe('uploaded-replay')
  expect(uploaded.eligible).toBe(true)
  expect(uploaded.version).not.toBe(benchmark.version)
  expect(uploaded.features.map((item: {key: string}) => item.key)).toEqual(features)

  await card.getByRole('tab', { name: 'Predict' }).click()
  await card.getByRole('button', { name: 'Load anomaly example' }).click()
  const scoreWait = page.waitForResponse(r => r.url().includes('/hydro-cases/C06/predict'))
  await card.getByRole('button', { name: 'Run prediction' }).click()
  const preview = await (await scoreWait).json()
  expect(preview.version).toBe(uploaded.version)
  expect(preview.result.anomaly).toBe(true)
  await card.getByRole('tab', { name: 'Report' }).click()
  const download = page.waitForEvent('download')
  await card.getByRole('button', { name: 'Download report' }).click()
  const report = await readFile((await (await download).path())!, 'utf8')
  expect(report).toContain(uploaded.version)
  expect(report).toContain('C06')
  expect(report).not.toContain('anonymous-windows.csv')

  await card.getByRole('tab', { name: 'History' }).click()
  await card.getByRole('link', { name: 'Open shadow monitoring in Events' }).click()
  const panel = page.getByRole('region', { name: 'Model shadow monitoring' })
  await expect(panel).toBeVisible()
  await panel.getByLabel('Eligible trained version').selectOption(uploaded.version)
  await panel.getByRole('button', { name: 'Promote to shadow' }).click()
  await expect(panel.getByText('Shadow active', { exact: true })).toBeVisible()
  await panel.getByRole('button', { name: 'Load anomaly example' }).click()
  const observedWait = page.waitForResponse(r => r.url().includes(events + '/observations') && r.request().method() === 'POST')
  await panel.getByRole('button', { name: 'Record test observation' }).click()
  const observed = await (await observedWait).json()
  expect(observed.version).toBe(uploaded.version)
  expect(observed.source).toBe('synthetic')
  expect(observed.result).toEqual(preview.result)
  await panel.getByRole('button', { name: 'Withdraw from shadow' }).click()
  await expect(panel.getByText('Shadow inactive', { exact: true })).toBeVisible()
  const observations = await (await page.request.get(events + '/observations?' + scope)).json()
  expect(observations.items.some((item: {observation_id: string}) => item.observation_id === observed.observation_id)).toBe(true)
  await page.goto(uiPath + '&hydroCase=C06')
  await page.getByRole('switch', { name: 'Turkish interface' }).click()
  const turkish = page.locator('[data-hydro-case="C06"]')
  await expect(turkish.getByRole('tab')).toHaveText(['Geçmiş', 'Eğit', 'Performans', 'Tahmin', 'Değer Kat', 'Rapor'])
  await turkish.getByRole('tab', { name: 'Performans' }).click()
  await expect(turkish.getByRole('heading', { name: 'Ayrılmış test ölçütleri' })).toBeVisible()
  const capture = process.env.YONT_IO_E2E_CAPTURE
  if (capture) {
    await mkdir(capture, { recursive: true })
    await turkish.screenshot({ path: join(capture, 'C06-performans.png') })
    await turkish.getByRole('tab', { name: 'Rapor' }).click()
    const referenceReport = page.waitForEvent('download')
    await turkish.getByRole('button', { name: 'Raporu indir' }).click()
    await (await referenceReport).saveAs(join(capture, 'C06-ornek-rapor.md'))
  }
  expect(errors).toEqual([])
})
