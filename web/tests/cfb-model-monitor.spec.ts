import { readFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'

const site = 'demo-termik'
const equipment = 'cfb-sim-1'
const catalog = JSON.parse(readFileSync(new URL('../../server/yont_io/case_library/solid-fuel.json', import.meta.url), 'utf8'))
const split = {
  train: 90, calibration: 30, test: 36,
  group_counts: { train: 9, calibration: 3, test: 4 },
  positive_counts: { train: 0, calibration: 0, test: 9 },
  grouping: 'episode', time_ranges: {},
}
const metrics = {
  confusion: { tp: 8, tn: 24, fp: 1, fn: 1 }, precision: 8 / 9, recall: 8 / 9, recall_all: 8 / 9,
  f1: 8 / 9, false_positive_rate: .04, silhouette: .62, positive_support: 9, negative_support: 25,
  coverage: 34 / 36, status_counts: { ok: 34, insufficient_data: 2, not_applicable: 0 },
}
const version = 'tc01-fixture-v1'
const artifactPath = '/artifacts?site=' + site + '&equipment=' + equipment + '&anomalyCase=TC-01'
const dashboard = '/cfb-observe/d/yont-io-cfb-ml/cfb-model-monitoring'
const model = {
  version, kind: 'anomaly_model', algorithm: 'regime-kmeans-robust-distance',
  dataset: { kind: 'synthetic-cfb-physics', name: 'Synthetic CFB', source: 'synthetic/cfb', version: 'v1', limitations: 'Synthetic scope', evidence_sha256: 'model-digest', split_sha256: 'split-digest' },
  splits: split, split, metrics, channels: ['cfb_condenser_pressure'], features: [],
  clusters: [{ id: 'R1', count: 30, calibration_count: 10, center: { active_power: 50 }, threshold: 2.5 }],
  window: { samples: 8, cadence_seconds: 15 }, scope: 'synthetic-shadow',
}

async function mock(page: Page, options: { stale?: boolean; denied?: boolean; verify?: boolean; empty?: boolean; caseId?: string; tagRoles?: boolean } = {}) {
  const end = new Date(Date.now() - (options.stale ? 10 * 60_000 : 2_000)).toISOString()
  const now = new Date().toISOString()
  const caseId = options.caseId ?? 'TC-01'
  const archived = caseId === 'TC-06'
  const clipped = caseId === 'TC-04'
  const currentModel = archived ? {
    ...model, kind: 'archive_check', algorithm: 'deterministic-archive-check', clusters: [],
    split: { ...split, train: 0, calibration: 0 },
  } : model
  const latest = {
    case_id: caseId, version, window_start: end, window_end: end, evaluated_at: now, state: archived ? 'insufficient' : 'alarm', input_sha256: 'evidence-digest',
    result: archived
      ? { status: 'not_applicable', score: null, anomaly: false, regime: null, threshold: null, reasons: ['no_pump_trip_record'] }
      : { status: 'ok', score: 4.68, anomaly: true, regime: clipped ? null : 'R1', threshold: clipped ? null : 2.5,
        reasons: [clipped ? 'feed_flowmeter_range_reached' : 'above_regime_threshold'],
        ...(clipped && { assessment: 'flowmeter_clipping', efficiency_status: 'insufficient_data' }),
      },
  }
  const calls: string[] = []
  const user = { subject: 'cfb-browser', display_name: 'Reader', roles: ['operator'], sites: [site], enterprise: 'Synthetic fleet', equipment_ids: null }
  const signal = { source: 'synthetic/cfb', observed_at: now, quality: 'good' }
  const signals = [
    { ...signal, tag: 'CFB.P.COND', signal: 'cfb_condenser_pressure', sensor_id: 'PT', unit: 'kPa',
      en: 'Condenser pressure', tr: 'Kondenser basıncı', value: 7.4, ...(options.tagRoles && { role: 'scoring' }) },
    ...(options.tagRoles ? [
      { ...signal, tag: 'CFB.S.RAW', signal: 'cfb_support_speed', sensor_id: 'ST', unit: 'rpm',
        en: 'Supporting shaft speed', tr: 'Destek mil hızı', value: 1450, role: 'context' },
      { ...signal, tag: 'CFB.L.OLD', signal: 'cfb_legacy', sensor_id: 'LT', unit: 'mm',
        en: 'Legacy level measurement', tr: 'Eski seviye ölçümü', value: 17 },
      { ...signal, tag: 'CFB.EVENT', signal: 'cfb_event', sensor_id: 'EV', unit: 's',
        en: 'Archive event timestamp', tr: 'Arşiv olay zamanı', value: null, role: 'context', absence: 'no_event', quality: 'bad' },
      { ...signal, tag: 'CFB.MISSING', signal: 'cfb_missing', sensor_id: 'MT', unit: 'kPa',
        en: 'Unavailable measurement', tr: 'Eksik ölçüm', value: null, role: 'context', absence: 'no_observation',
        quality: 'bad' },
      { ...signal, tag: 'CFB.STATE', signal: 'cfb_state', sensor_id: 'STATE', unit: 'code',
        en: 'Operating state', tr: 'İşletim durumu', value: 0, role: 'context', codes: { '0': { en: 'Standby', tr: 'Beklemede' } } },
    ] : []),
  ]
  const modules = [
    { id: 'artifacts', name: 'Artifacts', route: '/artifacts' }, { id: 'events', name: 'Events', route: '/events' },
  ]
  await page.addInitScript(() => localStorage.setItem('yont-io.language', 'en'))
  await page.route('**/api/v1/**', route => {
    const { pathname, searchParams } = new URL(route.request().url())
    const [, scopedSite, path] = pathname.match(/^(?:\/sites\/([^/]+))?\/api\/v1(\/.*)$/) ?? []
    const unit = searchParams.get('equipment_id')
    const json = (value: unknown) => route.fulfill({ json: value })
    if (path === '/session/providers') return json({ mode: 'pilot' })
    if (path === '/session') return json(scopedSite ? { ...user, site_id: site } : { ...user, site_catalog: { [site]: 'Demo thermal' } })
    if (path === '/session/portal') return json({ database: 'yont-io', layout: {} })
    if (path === '/modules') return json({ modules })
    if (path === '/assets') return json({ assets: [
      { id: site, name: 'Demo thermal', kind: 'site', technology: 'gas' },
      { id: 'generator-1', name: 'Combined cycle', kind: 'generator', technology: 'gas' },
      { id: equipment, name: 'Synthetic CFB unit', kind: 'generator', technology: 'coal' },
    ] })
    if (path === '/artifacts/case-library') return json({ site_id: site, collections: unit === 'generator-1' ? [] :
      [{ technology: 'cfb', reference_only: unit !== equipment, cases: catalog }] })
    if (path === '/cfb-monitor') return json({
      site_id: site, enabled: !options.denied, equipment: options.denied ? [] : [{ id: equipment, label: 'Synthetic CFB unit' }],
      source: 'synthetic/cfb', can_verify: Boolean(options.verify), grafana_enabled: !options.denied, cadence_seconds: 15,
    })
    if (path?.startsWith('/cfb-monitor/cases/') || path === '/events/cfb-monitor') {
      calls.push(path + '?' + searchParams)
      if (scopedSite !== site || unit !== equipment || options.denied) return route.fulfill({ status: 403, json: { detail: 'No access' } })
      if (path.endsWith('/verify')) return json({ version, matched: true, verified_at: now, metrics, splits: currentModel.split })
      if (path === '/events/cfb-monitor') return json({ site_id: site, equipment_id: equipment, source: 'synthetic/cfb',
        models: [{ case_id: caseId, version, kind: currentModel.kind }],
        latest: [latest], items: [latest], counts: { normal: 0, alarm: 1, insufficient: 0 } })
      return json({ site_id: site, equipment_id: equipment, case_id: caseId, source: 'synthetic/cfb',
        model: currentModel, latest: options.empty ? null : latest, items: [], cadence_seconds: 15, window_seconds: 105, signals,
        ...(options.tagRoles && { signal_groups: [{ en: 'Cooling and operating context', tr: 'Soğutma ve işletme bağlamı', tags: ['CFB.P.COND', 'CFB.S.RAW'] }] }),
      })
    }
    if (path === '/hydro-cases') return json({ equipment: [], cases: [] })
    if (path === '/artifact-cards') return json({ cards: [] })
    return json({ items: [], artifacts: [] })
  })
  return calls
}

test('CFB artifact shows scoped live tags, evaluation and a reproducible bilingual report', async ({ page }) => {
  const calls = await mock(page, { verify: true, stale: true })
  await page.goto(artifactPath)
  const card = page.locator('[data-anomaly-case="TC-01"]')
  await expect(card.getByText('Condenser pressure', { exact: true })).toBeVisible()
  await expect(card.getByText('CFB.P.COND', { exact: true })).toBeVisible()
  await expect(card.getByText('7.4 kPa', { exact: true })).toBeVisible()
  await card.getByRole('tab', { name: 'Train', exact: true }).click()
  await expect(card.getByText('90', { exact: true })).toBeVisible()
  await card.getByRole('button', { name: 'Retrain and test' }).click()
  await expect.poll(() => calls.some(path => path.startsWith('/cfb-monitor/cases/TC-01/verify?'))).toBe(true)
  await expect(card.getByText('Rebuild matched the active version.', { exact: true })).toBeVisible()
  await card.getByRole('tab', { name: 'Performance', exact: true }).click()
  await expect(card.getByText('Silhouette', { exact: true })).toBeVisible()
  await expect(card.getByRole('link', { name: 'Open Grafana dashboard' })).toHaveAttribute('href', dashboard)
  await card.getByRole('tab', { name: 'Predict', exact: true }).click()
  await expect(card.getByText('Stale model window', { exact: true })).toBeVisible()
  await expect(card.getByText('4.68', { exact: true })).toBeVisible()
  await card.getByRole('tab', { name: 'Report', exact: true }).click()
  for (const [language, title] of [['English', 'Synthetic model evidence'], ['Turkish', 'Sentetik model kanıtı']]) {
    const pending = page.waitForEvent('download')
    await card.getByRole('button', { name: 'Download report (' + language + ')' }).click()
    const download = await pending
    const report = readFileSync((await download.path())!, 'utf8')
    expect(report).toContain(title)
    expect(report).toContain(version)
    expect(report).toContain('evidence-digest')
  }
})

test('CFB site reference shows a read-only scoped preview and Events links back to the selected case', async ({ page }) => {
  await mock(page, { empty: true })
  await page.goto('/artifacts?site=' + site + '&anomalyCase=TC-01')
  const card = page.locator('[data-anomaly-case="TC-01"]')
  await expect(card.getByRole('link', { name: 'Open synthetic equipment' })).toHaveAttribute('href', artifactPath)
  await card.getByRole('tab', { name: 'Train', exact: true }).click()
  await expect(card.getByRole('button', { name: 'Retrain and test' })).toHaveCount(0)
  await card.getByRole('tab', { name: 'Predict', exact: true }).click()
  await expect(card.getByText('Waiting for the first model window.', { exact: true })).toBeVisible()
  await card.getByRole('link', { name: 'Open CFB model events' }).click()
  await expect(page).toHaveURL(/tab=cfb-models.*cfbCase=TC-01/)
  const events = page.getByRole('region', { name: 'CFB model monitoring', exact: true })
  await expect(events.getByRole('heading', { name: 'Latest model results' })).toBeVisible()
  await expect(events.getByRole('link', { name: 'TC-01' }).first()).toHaveAttribute('href', artifactPath)
  await expect(events.locator('.cfb-active').getByText('Synthetic advisory', { exact: true })).toBeVisible()
})

test('CFB monitor leaves reference content available without authorized synthetic equipment', async ({ page }) => {
  const calls = await mock(page, { denied: true })
  await page.goto('/artifacts?site=' + site + '&anomalyCase=TC-01')
  const card = page.locator('[data-anomaly-case="TC-01"]')
  await expect(card.getByRole('tab', { name: 'History' })).toBeVisible()
  await expect(card.getByRole('link', { name: 'Open synthetic equipment' })).toHaveCount(0)
  await expect(card.getByText('Condenser pressure', { exact: true })).toHaveCount(0)
  expect(calls).toHaveLength(0)
})

test('CFB distinguishes scoring and supporting tags in History and both reports', async ({ page }) => {
  await mock(page, { tagRoles: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(artifactPath)
  const card = page.locator('[data-anomaly-case="TC-01"]')
  const measurement = (tag: string) => card.locator('.cfb-signals > li').filter({ hasText: tag })
  await expect(measurement('CFB.P.COND').getByText('Scoring input', { exact: true })).toBeVisible()
  await expect(measurement('CFB.S.RAW').getByText('Supporting measurement', { exact: true })).toBeVisible()
  await expect(measurement('CFB.S.RAW').getByText('1,450 rpm', { exact: true })).toBeVisible()
  await expect(measurement('CFB.L.OLD').getByText('17 mm', { exact: true })).toBeVisible()
  await expect(measurement('CFB.L.OLD').getByText(/Scoring input|Supporting measurement/)).toHaveCount(0)
  const groups = card.locator('details').filter({ hasText: 'Signal groups from the case' })
  await expect(groups).not.toHaveAttribute('open', '')
  await groups.locator('summary').click()
  await expect(groups.getByText('Cooling and operating context', { exact: true })).toBeVisible()
  await expect(groups.getByText('CFB.S.RAW', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.locator('[data-preference="language"]').click()
  await expect(measurement('CFB.P.COND').getByText('Skor girdisi', { exact: true })).toBeVisible()
  await expect(measurement('CFB.S.RAW').getByText('Destekleyici ölçüm', { exact: true })).toBeVisible()
  await card.getByRole('tab', { name: 'Rapor', exact: true }).click()
  for (const [label, scoring, supporting, groupHeading, groupTitle] of [
    ['İngilizce', 'Scoring input', 'Supporting measurement', 'Signal groups from the case', 'Cooling and operating context'],
    ['Türkçe', 'Skor girdisi', 'Destekleyici ölçüm', 'Vakada belirtilen sinyal grupları', 'Soğutma ve işletme bağlamı'],
  ]) {
    const pending = page.waitForEvent('download')
    await card.getByRole('button', { name: 'Raporu indir (' + label + ')' }).click()
    const download = await pending
    const lines = readFileSync((await download.path())!, 'utf8').split('\n')
    expect(lines.find(line => line.includes('CFB.P.COND'))).toContain(scoring)
    expect(lines.find(line => line.includes('CFB.S.RAW'))).toContain(supporting)
    const legacy = lines.find(line => line.includes('CFB.L.OLD'))
    expect(legacy).toContain('17 mm')
    expect(legacy).not.toMatch(/Scoring input|Supporting measurement|Skor girdisi|Destekleyici ölçüm/)
    expect(lines).toContain('### ' + groupHeading)
    expect(lines.find(line => line.includes(groupTitle))).toMatch(new RegExp('CFB.S.RAW.*' + supporting))
  }
})

test('CFB archive rule uses no fitted regimes and keeps inapplicable windows distinct', async ({ page }) => {
  await mock(page, { caseId: 'TC-06', verify: true })
  await page.goto(artifactPath.replace('TC-01', 'TC-06'))
  const card = page.locator('[data-anomaly-case="TC-06"]')
  await card.getByRole('tab', { name: 'Train', exact: true }).click()
  await expect(card.getByText('Deterministic archive check', { exact: true })).toBeVisible()
  await expect(card.getByRole('button', { name: 'Retrain and test', exact: true })).toHaveCount(0)
  await card.getByRole('button', { name: 'Recheck rule', exact: true }).click()
  await expect(card.getByText('Rebuild matched the active version.', { exact: true })).toBeVisible()
  await card.getByRole('tab', { name: 'Predict', exact: true }).click()
  await expect(card.getByText('Not applicable to this window', { exact: true })).toBeVisible()
  await expect(card.getByText('Within criteria', { exact: true })).toHaveCount(0)
})

test('CFB history distinguishes no events, missing observations and coded state zero', async ({ page }) => {
  await mock(page, { tagRoles: true })
  await page.goto(artifactPath)
  const card = page.locator('[data-anomaly-case="TC-01"]')
  const row = (tag: string) => card.locator('.cfb-signals > li').filter({ hasText: tag })
  await expect(row('CFB.EVENT').getByText('No event recorded', { exact: true })).toBeVisible()
  await expect(row('CFB.EVENT').getByText('Bad', { exact: true })).toBeVisible()
  await expect(row('CFB.EVENT').getByText('0 s', { exact: true })).toHaveCount(0)
  await expect(row('CFB.MISSING').getByText('No source sample', { exact: true })).toBeVisible()
  await expect(row('CFB.STATE').getByText('Standby (0 code)', { exact: true })).toBeVisible()
  await page.locator('[data-preference="language"]').click()
  await expect(row('CFB.EVENT').getByText('Olay kaydı yok', { exact: true })).toBeVisible()
  await expect(row('CFB.MISSING').getByText('Kaynak örneği yok', { exact: true })).toBeVisible()
  await expect(row('CFB.STATE').getByText('Beklemede (0 code)', { exact: true })).toBeVisible()
  await card.getByRole('tab', { name: 'Rapor', exact: true }).click()
  const downloadEvent = page.waitForEvent('download')
  await card.getByRole('button', { name: 'Raporu indir (Türkçe)' }).click()
  const download = await downloadEvent
  const report = readFileSync((await download.path())!, 'utf8').split('\n')
  expect(report.find(line => line.includes('CFB.EVENT'))).toContain('Olay kaydı yok')
  expect(report.find(line => line.includes('CFB.MISSING'))).toContain('Kaynak örneği yok')
  expect(report.find(line => line.includes('CFB.STATE'))).toContain('Beklemede (0 code)')
})

test('TC-04 distinguishes a clipped flowmeter from a pump efficiency assessment', async ({ page }) => {
  const calls = await mock(page, { caseId: 'TC-04' })
  await page.goto(artifactPath.replace('TC-01', 'TC-04'))
  const card = page.locator('[data-anomaly-case="TC-04"]')
  await card.getByRole('tab', { name: 'Predict', exact: true }).click()
  await expect(card.getByText('Flowmeter clipping', { exact: true })).toBeVisible()
  await expect(card.getByText('Insufficient data to assess pump efficiency', { exact: true })).toBeVisible()
  await card.getByRole('link', { name: 'Open CFB model events' }).click()
  const events = page.getByRole('region', { name: 'CFB model monitoring', exact: true })
  await expect(events.getByText('Flowmeter clipping', { exact: true }).first()).toBeVisible()
  await events.getByRole('combobox', { name: 'Recent window assessment' }).selectOption('alarm')
  await expect.poll(() => calls.some(call => call.includes('case_id=TC-04') && call.includes('state=alarm'))).toBe(true)
})
