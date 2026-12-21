import { readFile } from 'node:fs/promises'
import { expect, test, type Page } from '@playwright/test'

const ids = Array.from({ length: 17 }, (_, i) => 'C' + String(i + 1).padStart(2, '0'))
const cases = ids.map(id => {
  const en = { title: id === 'C01' ? 'Bearing temperature rise' : 'Hydro case ' + id, summary: 'Watch bearing temperature under load.', signals: 'Temperature', gap: 'Field measurements needed.', value: 'Prioritize a bearing inspection.' }
  const tr = { title: 'Hidro vaka ' + id, summary: 'Yük altındaki yatak sıcaklığını izleyin.', signals: 'Sıcaklık', gap: 'Saha ölçümleri gerekir.', value: 'Yatak kontrolünü önceliklendirin.' }
  return {
    id, readiness: 'historian', title: { en: en.title, tr: tr.title }, summary: { en: en.summary, tr: tr.summary },
    signals: { en: en.signals, tr: tr.signals }, gap: { en: en.gap, tr: tr.gap }, value: { en: en.value, tr: tr.value },
  }
})
const siteFeatures = [
  { key: 'pump_cycle_rate_residual', unit: '1/h' },
  { key: 'pressure_decay_rate_residual', unit: 'bar/min' },
  { key: 'actuator_duty_ratio', unit: 'ratio', min: 0, max: 1 },
]
const trainingHeader = 'episode,start,end,label,pump_cycle_rate_residual,pressure_decay_rate_residual,actuator_duty_ratio\n'
const datasetCsv = trainingHeader + Array.from({ length: 12 }, (_, i) =>
  [i, i * 60, (i + 1) * 60, i % 2, 1.5 + i % 2, 0.2, 0.3].join(',')).join('\n') + '\n'
const equipment = [{ id: 'generator-1', name: 'Generator 1', kind: 'generator' }, { id: 'generator-2', name: 'Generator 2', kind: 'generator' }]
const reference = {
  version: 'reference-1', kind: 'reference', algorithm: 'Isolation Forest', dataset: { name: 'Synthetic hydro benchmark', kind: 'synthetic', source: 'Fixture generator', label: 'Fault scenario', limitations: 'No field validation', evidence_sha256: 'fixture' },
  split: { train: 120, calibration: 40, test: 60, grouping: 'Sessions',
    group_counts: { train: 6, calibration: 2, test: 3 }, positive_counts: { train: 20, calibration: 6, test: 10 } },
  metrics: { precision: 8 / 9, recall: 0.8, f1: 16 / 19, false_positive_rate: 0.02,
    positive_support: 10, negative_support: 50, confusion: { tp: 8, fp: 1, tn: 49, fn: 2 } },
  acceptance: { minimum_precision: 0.7, minimum_recall: 0.65, minimum_class_support: 10, status: 'eligible', scope: 'offline-replay-and-shadow-review' },
  features: [{ key: 'temperature', unit: '°C' }], examples: { normal: { temperature: 26 }, anomaly: { temperature: 72 } }, eligible: true,
}
const trained = { ...reference, version: 'trained-1', model_version: 'reference-1', kind: 'trained', created_at: '2026-12-04T09:00:00Z' }
const result = { score: 0.91, threshold: 0.8, anomaly: true }
const siteNames = { 'hes-a': 'Hydro A', 'hes-b': 'Hydro B' }
const modules = ['artifacts', 'events'].map(id => ({ id, name: id, route: '/' + id }))
const user = { subject: 'hydro-browser', display_name: 'Hydro browser', roles: ['admin'], sites: Object.keys(siteNames), enterprise: 'yont.io test', equipment_ids: null, synthetic: true }

async function backend(page: Page, shared = true) {
  const runsByScope = new Map([['hes-b/generator-2', [trained]]])
  let shadow: { version: string | null; generation: number; changed_at: string } | null = null
  let history: { operation: string; prior_version: string | null; version: string | null; generation: number; changed_at: string }[] = []
  let observations: Record<string, unknown>[] = []
  await page.addInitScript(() => localStorage.setItem('yont-io.language', 'en'))
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url())
    const [, prefix, rawSite, path] = url.pathname.match(/^(?:(\/sites)\/([^/]+))?\/api\/v1(\/.*)$/) ?? []
    const method = route.request().method()
    const site = rawSite || 'hes-a'
    const response = (json: Record<string, unknown>) => route.fulfill({ json })
    if (path === '/session/providers') return response({ mode: 'pilot' })
    if (path === '/session') return response(prefix || !shared ? { ...user, sites: [site], site_id: site } : { ...user, site_catalog: siteNames })
    if (path === '/session/portal') return response({ database: 'yont-io', revision: 1, layout: {} })
    if (path === '/session/presence') return response({ count: 1 })
    if (path === '/modules') return response({ modules })
    if (path === '/assets') return response({ assets: equipment.map(item => ({ ...item, site_id: site })) })
    if (path === '/artifacts') return response({ artifacts: [] })
    if (path === '/artifact-cards') return response({ cards: [] })
    if (path === '/hydro-cases') return response({ site_id: site, can_manage: true, events_enabled: true, equipment, cases })
    if (path === '/hydro-cases/C01') return response({ case: cases[0], reference, versions: runsByScope.get(site + '/' + url.searchParams.get('equipment_id')) ?? [], shadow, history, events_enabled: true })
    if (path === '/hydro-cases/C16') return response({ case: cases[15], reference, versions: [], shadow: null, history: [], events_enabled: true, site_features: [] })
    if (path === '/hydro-cases/C06') return response({ case: cases[5], reference, versions: [], shadow: null, history: [], events_enabled: true, site_features: siteFeatures })
    if (path === '/hydro-cases/C06/train') {
      const { dataset } = route.request().postDataJSON()
      if (dataset.csv === trainingHeader) {
        expect(dataset.source_kind).toBe('bench')
        return route.fulfill({ status: 422, json: { detail: 'Replay CSV requires at least 10 independent episodes' } })
      }
      expect(route.request().postDataJSON()).toEqual({ equipment_id: 'generator-1', dataset: { csv: datasetCsv, source_kind: 'site-history' } })
      return response({ ...trained, version: 'site-window-model', features: siteFeatures, dataset: { ...reference.dataset, kind: 'uploaded-replay', declared_source: 'site-history' } })
    }
    if (path === '/hydro-cases/C01/train') {
      expect(route.request().postDataJSON()).toMatchObject({ equipment_id: 'generator-1' })
      runsByScope.set(site + '/generator-1', [trained])
      return response(trained)
    }
    if (path === '/hydro-cases/C01/predict') {
      const body = route.request().postDataJSON()
      expect(body).toEqual({ equipment_id: 'generator-1', version: 'reference-1', features: { temperature: 72 } })
      return response({ case_id: 'C01', equipment_id: body.equipment_id, version: body.version, kind: 'reference', result })
    }
    if (path === '/events/hydro-models/C01' && method === 'PUT') {
      const body = route.request().postDataJSON()
      expect(site).toBe('hes-b')
      expect(body.equipment_id).toBe('generator-2')
      expect(body.expected_generation).toBe(shadow?.generation ?? 0)
      expect(body.version).toBe(shadow?.version ? null : 'trained-1')
      const prior_version = shadow?.version ?? null
      shadow = { version: body.version, changed_at: '2026-12-04T09:00:00Z', generation: (shadow?.generation ?? 0) + 1 }
      history = [{ ...shadow, prior_version, operation: body.version ? 'promote' : 'deactivate' }, ...history]
      return response({ shadow, history })
    }
    if (path === '/events/hydro-models/C01/observations') {
      if (method === 'GET') return response({ items: observations })
      const body = route.request().postDataJSON()
      expect(site).toBe('hes-b')
      expect(body).toMatchObject({ equipment_id: 'generator-2', expected_generation: 1, source: 'synthetic', features: { temperature: 72 } })
      const observation = { ...body, case_id: 'C01', site_id: site, version: shadow?.version, generation: shadow?.generation, result, input_sha256: 'fixture-input', evaluated_at: '2026-12-04T09:00:00Z' }
      observations = [observation]
      return response(observation)
    }
    if (path?.startsWith('/events/console/')) return response({ items: [], arrivals: [], counts: {}, checkpoints: {} })
    return response({})
  })
}

test('the C01 report speaks the selected facility and model evaluation', async ({ page }) => {
  await backend(page)
  const received: { path: string; text: string }[] = []
  await page.route('**/reports/speech', route => {
    received.push({ path: new URL(route.request().url()).pathname, text: route.request().postDataJSON().text })
    return route.fulfill({ status: 503 })
  })
  await page.goto('/artifacts?site=hes-b&equipment=generator-2&hydroCase=C01&lang=en')
  const card = page.getByRole('article', { name: /Bearing temperature rise|Hidro vaka C01/ })
  await card.getByRole('tab', { name: 'Report', exact: true }).click()
  await page.locator('button[data-preference="language"]').click()
  await card.getByRole('combobox').selectOption('trained-1')
  await card.getByText('Rapor metni', { exact: true }).click()
  const transcript = card.getByRole('region', { name: 'C01 vaka raporu' }).locator('details p')
  await expect(transcript).toContainText('Hydro B')
  await expect(transcript).toContainText('Generator 2')
  await expect(transcript).toContainText('trained-1')
  await expect(transcript).toContainText('60')
  await card.getByRole('button', { name: 'C01 raporunu dinle' }).click()
  await expect(card.getByRole('alert')).toContainText('Ses oynatılamadı')
  expect(received).toEqual([{ path:'/sites/hes-b/api/v1/reports/speech', text:await transcript.innerText() }])
  await card.getByRole('combobox').selectOption('reference-1')
  await expect(transcript).toContainText('reference-1')
  await expect(card.getByRole('alert')).toHaveCount(0)
})

test('Artifacts deduplicates authorized case templates and scores the selected model', async ({ page }) => {
  await backend(page)
  await page.goto('/artifacts')
  await expect(page).toHaveTitle(/yont.io/)
  const gallery = page.getByRole('region', { name: 'Hydro anomaly detection' })
  await expect(gallery).toBeVisible({ timeout: 4500 })
  await expect(gallery.getByRole('article')).toHaveCount(17)
  const card = gallery.getByRole('article', { name: 'Bearing temperature rise' })
  const thumbnail = card.locator('button img')
  await expect(thumbnail).toHaveAttribute('src', '/case-images/C01.webp')
  await thumbnail.click()
  const figure = card.getByRole('figure')
  await expect(figure.locator('img')).toHaveAttribute('src', '/case-images/C01.webp')
  await expect(figure.locator('figcaption')).toContainText(/bearing/i)
  await expect(card.getByRole('tab')).toHaveText(['History', 'Train', 'Performance', 'Predict', 'Add Value', 'Report'])
  await card.getByRole('tab', { name: 'Performance' }).click()
  await expect(card.getByRole('tabpanel')).toContainText('60')
  await card.getByRole('tab', { name: 'Predict' }).click()
  await card.getByRole('button', { name: 'Load anomaly example' }).click()
  await expect(card.getByRole('spinbutton')).toHaveValue('72')
  await card.getByRole('button', { name: 'Run prediction' }).click()
  await expect(card.getByRole('status')).toContainText(/Anomaly.*0.91/s)
  await card.getByRole('tab', { name: 'Train' }).click()
  await card.getByRole('button', { name: 'Train model', exact: true }).click()
  await expect(card.getByRole('status')).toContainText('trained-1')
  await card.getByRole('tab', { name: 'Add Value' }).click()
  await expect(card.getByRole('tabpanel')).toContainText('Prioritize a bearing inspection.')
  await card.getByRole('tab', { name: 'Report' }).click()
  const download = page.waitForEvent('download')
  await card.getByRole('button', { name: 'Download report' }).click()
  expect(await readFile((await (await download).path())!, 'utf8')).toContain('Synthetic hydro benchmark')
  await gallery.getByLabel('Model facility').selectOption('hes-b')
  await expect(gallery.getByRole('article')).toHaveCount(17)
  await expect(gallery.getByRole('tab')).toHaveCount(0)
  await page.setViewportSize({ width: 390, height: 844 })
  await gallery.getByRole('button', { name: 'Bearing temperature rise' }).click()
  await expect(gallery.getByRole('tab', { name: 'History' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

test('Events records scoped shadow replay and withdraws without losing its evidence', async ({ page }) => {
  await backend(page)
  await page.goto('/events?site=hes-b&equipment=generator-2&case=C01&tab=hydro-models')
  const shadow = page.getByRole('region', { name: 'Model shadow monitoring' })
  await expect(shadow).toBeVisible({ timeout: 4500 })
  await expect(shadow.getByLabel('Model equipment')).toHaveValue('generator-2')
  await shadow.getByRole('button', { name: 'Promote to shadow' }).click()
  await expect(shadow.getByText('Shadow active', { exact: true })).toBeVisible()
  await shadow.getByRole('button', { name: 'Load anomaly example' }).click()
  await shadow.getByRole('button', { name: 'Record test observation' }).click()
  await expect(shadow.getByRole('table', { name: 'Shadow observations' })).toContainText(/Anomaly.*0.91/s)
  await shadow.getByRole('button', { name: 'Withdraw from shadow' }).click()
  await expect(shadow.getByText('Shadow inactive', { exact: true })).toBeVisible()
  await expect(shadow.getByRole('table', { name: 'Shadow observations' })).toContainText('trained-1')
  await shadow.getByRole('link', { name: 'Open model card' }).click()
  const card = page.getByRole('article', { name: 'Bearing temperature rise' })
  await expect(card.getByRole('tab', { name: 'History' })).toHaveAttribute('aria-selected', 'true')
  await expect(card.getByRole('tabpanel')).toContainText('Generator 2')
})


test('Train submits an anonymous labeled CSV with the original site feature schema', async ({ page }) => {
  await backend(page)
  await page.goto('/artifacts?site=hes-a')
  const card = page.getByRole('article', { name: 'Hydro case C06' })
  await card.getByRole('button', { name: 'Hydro case C06' }).click()
  await card.getByRole('tab', { name: 'Train' }).click()
  const download = page.waitForEvent('download')
  await card.getByRole('button', { name: 'Download CSV header' }).click({ timeout: 4500 })
  expect(await readFile((await (await download).path())!, 'utf8')).toBe(datasetCsv.split('\n')[0] + '\n')
  await card.getByLabel('Dataset source').selectOption('bench')
  await card.getByLabel('Labeled CSV').setInputFiles({ name: 'anonymized.csv', mimeType: 'text/csv', buffer: Buffer.from([0xff, 0xfe]) })
  await expect(card.getByRole('alert')).toContainText('UTF-8')
  await card.getByLabel('Labeled CSV').setInputFiles({ name: 'anonymized.csv', mimeType: 'text/csv', buffer: Buffer.from(trainingHeader) })
  await card.getByRole('button', { name: 'Train model', exact: true }).click()
  await expect(card.getByRole('alert')).toContainText('at least 10 independent episodes')
  await card.getByLabel('Labeled CSV').setInputFiles({ name: 'anonymized.csv', mimeType: 'text/csv', buffer: Buffer.from(datasetCsv) })
  await card.getByLabel('Dataset source').selectOption('site-history')
  await card.getByRole('button', { name: 'Train model', exact: true }).click()
  await expect(card.getByRole('status')).toContainText('site-window-model')
  await card.getByRole('tab', { name: 'Predict' }).click()
  await expect(card.getByLabel(/pump cycle rate residual/)).toBeVisible()
  await card.getByRole('tab', { name: 'Train' }).click()
  await page.getByLabel('Model equipment').selectOption('generator-2')
  await card.getByRole('button', { name: 'Hydro case C06' }).click()
  await card.getByRole('tab', { name: 'Train' }).click()
  await expect(card.getByLabel('Labeled CSV')).toHaveValue('')
  await expect(card.getByLabel('Dataset source')).toHaveValue('synthetic')
})

test('authorized continuous synthetic monitoring appears on the model card and in Events', async ({ page }) => {
  await backend(page)
  const chart = '/hydro-observe/d/yont-io-hydro-ml/hydro-model-monitoring'
  let value = 54.2
  const rawEnd = new Date().toISOString()
  let windowEnd = new Date(Date.parse(rawEnd) - 90_000).toISOString()
  let enoughData = true
  let hasWindow = true
  let canVerify = true
  let requestsToRebuild = 0
  const continuousModel = {
    version: 'hydro-stream-C01-test',
    algorithm: 'regime-kmeans-robust-distance',
    features: [{ key: 'pad_temperature_spread', unit: '°C' }],
    dataset: { kind: 'synthetic-hydro-stream', name: 'Synthetic stream windows', source: 'synthetic/fleet-demo', version: 'fixture', limitations: '' },
    splits: { train: 92, calibration: 23, test: 48, group_counts: { train: 9, calibration: 4, test: 5 } },
    metrics: { ...reference.metrics, silhouette: 0.71 },
    regimes: [{ id: 'R2', count: 32, center: { active_power: 20 }, threshold: 2.4 }],
    window: { samples: 8, cadence_seconds: 15 },
    eligible: true,
  }
  const sample = () => ({
    case_id: 'C01', version: continuousModel.version, window_start: new Date(Date.parse(windowEnd) - 105_000).toISOString(),
    window_end: windowEnd, evaluated_at: rawEnd,
    result: { status: enoughData ? 'ok' : 'insufficient_data', score: enoughData ? 4.2 : null,
      anomaly: enoughData, regime: enoughData ? 'R2' : null, threshold: enoughData ? 2.4 : null, reasons: [] },
  })
  await page.route('**/api/v1/hydro-monitor?**', async route => {
    const { pathname, searchParams } = new URL(route.request().url())
    const site = searchParams.get('site_id')
    expect(pathname).toContain('/sites/' + site + '/')
    await route.fulfill({ json: { site_id: site, enabled: site === 'hes-a', equipment: site === 'hes-a' ? equipment.slice(0, 1) : [],
      grafana_enabled: true, grafana_url: chart + '?var-site=hes-a', can_verify: canVerify } })
  })
  await page.route('**/api/v1/hydro-monitor/cases/*/verify?**', async route => {
    const request = route.request()
    const url = new URL(request.url())
    const rule = url.pathname.endsWith('/C16/verify')
    expect(request.method()).toBe('POST')
    expect(request.postData()).toBeNull()
    expect(url.searchParams.get('site_id')).toBe('hes-a')
    expect(url.searchParams.get('equipment_id')).toBe('generator-1')
    if (!rule && requestsToRebuild++ === 0) {
      return route.fulfill({ status: 429, json: { detail: 'Another hydro model verification is in progress.' } })
    }
    await route.fulfill({ json: {
      version: rule ? 'hydro-stream-C16-test' : continuousModel.version,
      matched: !rule, verified_at: rawEnd, metrics: continuousModel.metrics,
      splits: rule ? { ...continuousModel.splits, train: 0, calibration: 0 } : continuousModel.splits,
    } })
  })
  await page.route('**/api/v1/hydro-monitor/cases/C01?**', async route => {
    const url = new URL(route.request().url())
    expect(url.searchParams.get('site_id')).toBe('hes-a')
    expect(url.searchParams.get('equipment_id')).toBe('generator-1')
    await route.fulfill({ json: {
      site_id: 'hes-a', equipment_id: 'generator-1', case_id: 'C01', cadence_seconds: 15, window_seconds: 105,
      model: continuousModel, latest: hasWindow ? sample() : null, source: 'synthetic/fleet-demo',
      signals: [
        { tag: 'active_power', signal: 'active_power', sensor_id: 'WT-401', unit: 'MW',
          source: 'fleet-demo', tr: 'Aktif güç', en: 'Active power', value: 39.7, observed_at: rawEnd },
        { tag: 'hm_pad_a_temperature', signal: 'hm_pad_a_temperature', sensor_id: 'HM-TT-101',
          unit: '°C', source: 'pg-report', tr: 'Yatak pad A sıcaklığı', en: 'Bearing pad A temperature', value, observed_at: windowEnd },
      ],
      indicators: { observations: 1, scored: enoughData ? 1 : 0, anomalies: enoughData ? 1 : 0, insufficient: enoughData ? 0 : 1,
        not_applicable: 0, anomaly_rate: 1, mean_score: 4.2, max_score: 4.2 },
    } })
  })
  await page.route('**/api/v1/hydro-monitor/cases/C16?**', async route => {
    await route.fulfill({ json: {
      site_id: 'hes-a', equipment_id: 'generator-1', case_id: 'C16', cadence_seconds: 5, window_seconds: 35,
      model: {
        ...continuousModel, version: 'hydro-stream-C16-test', algorithm: 'first-out-rules', features: [],
        regimes: [], splits: { train: 0, calibration: 0, test: 48, group_counts: { train: 0, calibration: 0, test: 5 } },
      },
      latest: { ...sample(), case_id: 'C16', version: 'hydro-stream-C16-test',
        result: { status: 'not_applicable', score: null, anomaly: false, regime: null, threshold: null, reasons: ['trip_evidence_unavailable'] } },
      source: 'synthetic/fleet-demo', signals: [], indicators: { observations: 1, scored: 0, anomalies: 0 },
    } })
  })
  await page.route('**/api/v1/events/hydro-monitor?**', async route => {
    const url = new URL(route.request().url())
    expect(url.searchParams.get('case_id')).toBe('C01')
    expect(url.searchParams.get('equipment_id')).toBe('generator-1')
    await route.fulfill({ json: { site_id: 'hes-a', equipment_id: 'generator-1', source: 'synthetic/fleet-demo', items: enoughData ? [sample()] : [] } })
  })

  await page.clock.install()
  await page.goto('/artifacts?site=hes-a&equipment=generator-1&hydroCase=C01')
  const card = page.getByRole('article', { name: 'Bearing temperature rise' })
  const monitor = card.getByRole('region', { name: 'Continuous synthetic monitoring' })
  await expect(card.getByRole('tab', { name: 'History' })).toHaveAttribute('aria-selected', 'true')
  await expect(monitor).toBeVisible({ timeout: 4500 })
  await expect(monitor).toContainText('54.2 °C')
  await expect(monitor).toContainText('HM-TT-101')
  await expect(monitor.getByText('PostgreSQL')).toHaveAttribute('title', 'pg-report')
  const raw = monitor.getByRole('group', { name: 'Raw channel freshness' })
  const modelWindow = monitor.getByRole('group', { name: 'Model window freshness' })
  await expect(raw).toContainText('Current', { timeout: 4500 })
  await expect(raw.locator('time')).toHaveAttribute('datetime', rawEnd)
  await expect(modelWindow).toContainText('Stale')
  await expect(modelWindow.locator('time')).toHaveAttribute('datetime', windowEnd)
  await expect(monitor.getByRole('link', { name: 'Open Grafana' })).toHaveAttribute('href', chart + '?var-site=hes-a')
  value = 56.8
  await page.clock.runFor(10_050)
  await expect(monitor).toContainText('56.8 °C')
  await card.getByRole('tab', { name: 'Train' }).click()
  await expect(monitor).toContainText('K-means regimes')
  await monitor.getByText('Learned operating regimes').click()
  await expect(monitor).toContainText('R2')
  const verifyButton = monitor.getByRole('button', { name: 'Retrain and test' })
  await verifyButton.click({ timeout: 4500 })
  await expect(monitor.getByRole('alert')).toContainText('Another hydro model verification is in progress.')
  await verifyButton.click()
  const verification = monitor.getByRole('status')
  await expect(verification).toContainText('Reproduced version matches the monitored version')
  await expect(verification).toContainText(continuousModel.version)
  await card.getByRole('tab', { name: 'Performance' }).click()
  await expect(monitor).toContainText('48')
  await expect(monitor).toContainText('0.71')
  await expect(card.getByLabel('Model version')).toHaveValue('reference-1')
  await card.getByRole('tab', { name: 'Predict' }).click()
  await expect(monitor).toContainText('4.2')
  await expect(monitor).toContainText('R2')
  await expect(modelWindow.locator('time')).toHaveAttribute('datetime', windowEnd)
  await expect(monitor.getByText('Evaluated at', { exact: true }).locator('..').locator('time')).toHaveAttribute('datetime', rawEnd)
  await expect(card.getByRole('button', { name: 'Run prediction' })).toBeVisible()

  await card.getByRole('tab', { name: 'Report' }).click()
  const reportPanel = card.getByRole('tabpanel')
  await expect(reportPanel.getByRole('heading', { name: 'Continuous model evidence' })).toBeVisible()
  await expect(reportPanel).toContainText(continuousModel.version)
  await expect(reportPanel).toContainText('R2')
  const downloaded = page.waitForEvent('download')
  await reportPanel.getByRole('button', { name: 'Download report' }).click()
  const report = await readFile((await (await downloaded).path())!, 'utf8')
  for (const line of ['Synthetic hydro benchmark', 'Continuous model evidence', 'synthetic/fleet-demo', continuousModel.version,
    'Training · 92 windows', 'Calibration · 23 windows', 'Held-out test · 48 windows', 'Latest score · 4.2',
    'Operating regime · R2', 'Latest model window end · ', 'Held-out F1 score · 84.21%',
    'False positive rate on held-out tests · 2%', 'Technical acceptance on synthetic tests · Meets the test criteria']) {
    expect(report).toContain(line)
  }

  await page.goto('/events?site=hes-a&equipment=generator-1&case=C01&tab=hydro-models')
  const eventMonitor = page.getByRole('region', { name: 'Continuous synthetic monitoring' })
  await expect(eventMonitor.getByRole('table', { name: 'Synthetic anomaly events' })).toContainText(/4.2.*R2/s)
  enoughData = false
  windowEnd = '2020-01-01T12:00:00Z'
  await eventMonitor.getByRole('button', { name: 'Refresh monitoring' }).click()
  await expect(eventMonitor.getByRole('group', { name: 'Raw channel freshness' })).toContainText('Current')
  const eventWindow = eventMonitor.getByRole('group', { name: 'Model window freshness' })
  await expect(eventWindow).toContainText('Stale')
  await expect(eventWindow.locator('time')).toHaveAttribute('datetime', windowEnd)
  await expect(eventMonitor).toContainText('Insufficient data')
  await expect(eventMonitor.getByRole('table')).toHaveCount(0)
  hasWindow = false
  await eventMonitor.getByRole('button', { name: 'Refresh monitoring' }).click()
  await expect(eventWindow).toContainText('No evaluated model window')
  await expect(eventWindow.locator('time')).toHaveCount(0)
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)

  await page.goto('/artifacts?site=hes-b&equipment=generator-2&hydroCase=C01')
  await expect(card.getByRole('tab', { name: 'History' })).toBeVisible()
  await expect(monitor).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Open Grafana' })).toHaveCount(0)

  await page.goto('/artifacts?site=hes-a&equipment=generator-2&hydroCase=C01')
  await expect(card.getByRole('tab', { name: 'History' })).toBeVisible()
  await expect(monitor).toHaveCount(0)

  await page.goto('/artifacts?site=hes-a&equipment=generator-1&hydroCase=C16')
  const ruleCard = page.getByRole('article', { name: 'Hydro case C16' })
  await ruleCard.getByRole('tab', { name: 'Train' }).click()
  await expect(ruleCard.getByRole('region', { name: 'Continuous synthetic monitoring' })).toContainText('First-out rules')
  await expect(ruleCard.getByText('Learned operating regimes')).toHaveCount(0)
  await page.getByTitle('Türkçe', { exact: true }).click()
  const turkish = page.getByRole('region', { name: 'Sürekli sentetik izleme' })
  await expect(turkish).toContainText('İlk açma kuralları')
  await turkish.getByRole('button', { name: 'Kuralı yeniden test et' }).click()
  await expect(turkish.getByRole('status')).toContainText('Yeniden üretilen sürüm izlenen sürümden farklı')
  await page.getByRole('article', { name: 'Hidro vaka C16' }).getByRole('tab', { name: 'Tahmin' }).click()
  await expect(turkish).toContainText('Güncel pencerede açma yok')

  canVerify = false
  await page.goto('/artifacts?site=hes-a&equipment=generator-1&hydroCase=C01')
  await card.getByRole('tab', { name: 'Train' }).click()
  await expect(monitor.getByText('Learned operating regimes')).toBeVisible()
  await expect(monitor.getByRole('button', { name: 'Retrain and test' })).toHaveCount(0)
})

test('C16 distinguishes recorded order, critical evidence, and the last trip during a no-trip window', async ({ page }) => {
  await backend(page)
  const ready = {
    status: 'ok', anomaly: true, score: 1, regime: null, threshold: null, trip_observed: true,
    assessment: 'first_out_candidate', candidate_source: 'A', candidate_offsets_ms: { A: -115, B: -40 },
    critical_mask: 7, critical_groups_missing: [], clock_uncertainty_ms: 12, candidate_margin_ms: 75,
    pretrip_lower_bound_ms: 103, archive_coverage_ratio: 0.96, reasons: ['candidate_precedes_trip'],
    event_sequence: [
      { event: 'first_out_candidate', source: 'A', relative_to_trip_ms: -115, lower_ms: -127, upper_ms: -103 },
      { event: 'competing_candidate', source: 'B', relative_to_trip_ms: -40, lower_ms: -52, upper_ms: -28 },
      { event: 'trip', source: 'trip_feedback', relative_to_trip_ms: 0, lower_ms: 0, upper_ms: 0 },
    ],
  }
  const incomplete = {
    ...ready, status: 'insufficient_data', anomaly: false, score: null, assessment: 'unresolved', candidate_source: null,
    candidate_offsets_ms: { A: -90, B: -105 }, critical_mask: 1,
    critical_groups_missing: ['unit_permissives', 'trip_feedback'], candidate_margin_ms: 15,
    pretrip_lower_bound_ms: 93, reasons: ['critical_soe_groups_missing', 'competing_pre_trip_candidate'],
    event_sequence: [
      { event: 'candidate', source: 'B', relative_to_trip_ms: -105, lower_ms: -117, upper_ms: -93 },
      { event: 'candidate', source: 'A', relative_to_trip_ms: -90, lower_ms: -102, upper_ms: -78 },
      { event: 'trip', source: 'trip_feedback', relative_to_trip_ms: 0, lower_ms: 0, upper_ms: 0 },
    ],
  }
  const noTrip = {
    status: 'not_applicable', anomaly: false, score: null, regime: null, threshold: null, trip_observed: false,
    reasons: ['trip_evidence_unavailable'],
  }
  const legacy = {
    status: 'ok', anomaly: true, score: 1, regime: null, threshold: null, assessment: 'first_out_candidate',
    clock_uncertainty_ms: 9, candidate_margin_ms: 68, reasons: ['candidate_precedes_trip'],
    event_sequence: [{ event: 'first_out_candidate', relative_to_trip_ms: -106 }, { event: 'trip', relative_to_trip_ms: 0 }],
  }
  const demoVersion = 'hydro-stream-C16-v2'
  const tripTime = '2026-12-04T09:00:00Z'
  const wrap = (result: object, window_end = tripTime, version = demoVersion) => ({
    site_id: 'hes-a', equipment_id: 'generator-1', case_id: 'C16', version, window_start: window_end,
    window_end, evaluated_at: window_end, result,
  })
  let current = wrap(ready)
  let last = current
  await page.route('**/api/v1/hydro-monitor?**', route => route.fulfill({
    json: { site_id: 'hes-a', enabled: true, equipment: equipment.slice(0, 1), grafana_enabled: false },
  }))
  await page.route('**/api/v1/hydro-monitor/cases/C16?**', route => route.fulfill({
    json: {
      site_id: 'hes-a', equipment_id: 'generator-1', case_id: 'C16', model: null, latest: current,
      latest_trip: last, items: [current], indicators: { observations: 1, scored: 0, anomalies: 0, insufficient: 1 },
      signals: [], source: 'synthetic/fleet-demo', cadence_seconds: 15, window_seconds: 105,
    },
  }))
  await page.route('**/api/v1/events/hydro-monitor?**', route => route.fulfill({ json: { items: [] } }))
  await page.route('**/api/v1/hydro-cases/C16/predict?**', route => route.fulfill({
    json: { case_id: 'C16', equipment_id: 'generator-1', version: 'reference-1', kind: 'reference', result: legacy },
  }))

  await page.goto('/artifacts?site=hes-a&equipment=generator-1&hydroCase=C16')
  const card = page.locator('[data-hydro-case="C16"]')
  await card.getByRole('tab', { name: 'Predict' }).click()
  const trip = card.getByRole('region', { name: 'Latest trip evidence' })
  await expect(trip).toBeVisible({ timeout: 4500 })
  await expect(trip).toContainText('First-out candidate A')
  await expect(trip.getByRole('row', { name: /Candidate A/ })).toContainText('-115')
  await expect(trip.getByRole('row', { name: /Candidate B/ })).toContainText('-40')
  await expect(trip).toContainText('Clock uncertainty')
  await expect(trip).toContainText('12 ms')

  current = wrap(noTrip, '2026-12-04T09:00:15Z')
  last = wrap(incomplete)
  await card.getByRole('button', { name: 'Refresh monitoring' }).click()
  await expect(card.getByText('No trip in the current window', { exact: true })).toBeVisible()
  await expect(trip).toContainText('Opening sequence unresolved')
  await expect(trip.getByText('Earliest recorded timestamp', { exact: true }).locator('..')).toContainText('Candidate B')
  await expect(trip.getByRole('row', { name: /permissive records/ })).toContainText('Missing')
  await expect(trip.getByRole('row', { name: /Trip feedback/ })).toContainText('Missing')
  await expect(trip.getByRole('row', { name: /Candidate B/ })).toContainText('-105')
  await expect(trip.locator('time')).toHaveAttribute('datetime', tripTime)

  await card.getByRole('button', { name: 'Load normal example' }).click()
  await card.getByRole('button', { name: 'Run prediction' }).click()
  const manual = card.getByRole('region', { name: 'Manual prediction evidence' })
  await expect(manual).toContainText('Legacy result')
  await expect(manual).toContainText('-106')

  await card.getByRole('tab', { name: 'Report' }).click()
  const downloaded = page.waitForEvent('download')
  await card.getByRole('button', { name: 'Download report' }).click()
  const report = await readFile((await (await downloaded).path())!, 'utf8')
  expect(report).toContain('## Latest trip evidence')
  expect(report).toContain('Candidate B · -105 ms')
  expect(report).toContain('Unit/permissive records · Missing')
  expect(report).toContain('## Manual prediction evidence')

  await page.goto('/events?site=hes-a&equipment=generator-1&case=C16&tab=hydro-models')
  await expect(page.getByRole('region', { name: 'Latest trip evidence' })).toContainText('Opening sequence unresolved')
  await expect(page.getByText('No trip in the current window', { exact: true })).toBeVisible()
  await page.getByTitle('Türkçe', { exact: true }).click()
  const turkish = page.getByRole('region', { name: 'Son açma kanıtı' })
  await expect(turkish).toContainText('Ünite/izin kayıtları')
  await expect(turkish).toContainText('Eksik')
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})
