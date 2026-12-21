import { expect, test } from '@playwright/test'
import { historyRuns } from '../src/plants/solar/history'
import type { ChartSample } from '../src/api'
import { mkdir } from 'node:fs/promises'
import { scenarios, simulate, type Experiment, type Scenario } from '../src/plants/solar/model'

const ratings = { pvMW: 40, storageMW: 10, storageMWh: 20 }
const initial: Experiment = { scenario: 'clear', intensity: 0, minutes: 60, poa: 900, ambient: 25, soc: 50 }

test('solar interventions affect the correct channels and conserve battery and export energy', () => {
  for (const id of Object.keys(scenarios) as Scenario[]) {
    const run = simulate(ratings, { ...initial, scenario: id, intensity: scenarios[id].initial })
    const mid = run.frames[30], baseline = run.frames[0]
    expect(run.frames).toHaveLength(61)
    expect(run.energy).toBeCloseTo(run.frames.slice(1).reduce((total, f) => total + f.net / 60, 0), 9)
    for (const f of run.frames) {
      expect(f.net).toBeCloseTo(f.pv + f.battery, 9)
      expect(f.pv).toBeLessThanOrEqual(40)
      expect(Math.abs(f.battery)).toBeLessThanOrEqual(10)
      expect(f.soc).toBeGreaterThanOrEqual(0); expect(f.soc).toBeLessThanOrEqual(100)
    }
    if (id === 'clear') expect(run.energy).toBeCloseTo(run.referenceMWh, 9)
    if (id === 'cloud') { expect(mid.poa).toBeLessThan(baseline.poa); expect(mid.module).toBeLessThan(baseline.module) }
    if (id === 'heat') { expect(mid.module).toBeGreaterThan(baseline.module); expect(mid.pv).toBeLessThan(baseline.pv) }
    if (id === 'shade') {
      expect(mid.poa).toBe(baseline.poa)
      expect(mid.stringA).toBeCloseTo(baseline.stringA, 8)
      expect(mid.stringB / mid.stringA).toBeCloseTo(.30, 8)
      expect(mid.dc / baseline.dc).toBeCloseTo(.65, 8)
      expect(mid.oil).toBeLessThan(baseline.oil)
      expect(mid.mv).toBeCloseTo(mid.pv * 1000 / (Math.sqrt(3) * 34.5), 8)
    }
    if (id === 'cooling') {
      expect(run.frames[9].sink).toBeGreaterThan(baseline.sink)
      expect(run.frames[9].pv).toBeCloseTo(baseline.pv, 8)
      expect(mid.sink).toBeGreaterThan(65)
      expect(mid.pv).toBeLessThan(baseline.pv)
      expect(run.frames[52].sink).toBeGreaterThan(baseline.sink)
      expect(run.frames[60].sink).toBeLessThan(run.frames[52].sink)
      expect(run.frames[60].pv).toBeCloseTo(baseline.pv, 8)
    }
    if (id === 'charge' || id === 'discharge') expect(mid.rack).toBeGreaterThan(baseline.rack)
    if (id === 'soiling') { expect(mid.poa).toBe(baseline.poa); expect(mid.dc).toBeLessThan(baseline.dc) }
    if (id === 'inverter') expect(mid.pv).toBeCloseTo(baseline.pv / 2, 9)
    if (id === 'grid') { expect(mid.net).toBeCloseTo(16, 9); expect(mid.curtailed).toBeGreaterThan(0) }
    if (id === 'discharge') expect(mid.soc).toBeLessThan(initial.soc)
    if (id === 'charge') expect(mid.soc).toBeGreaterThan(initial.soc)
  }
  const empty = simulate(ratings, { ...initial, scenario: 'discharge', intensity: 100, soc: 0, poa: 0 })
  expect(empty.energy).toBe(0)
  expect([empty.frames[30].stringA, empty.frames[30].stringB, empty.frames[30].busV]).toEqual([0,0,0])
  const hot = { ...initial, ambient: 55, poa: 1200 }
  const noFault = simulate(ratings, { ...hot, scenario: 'cooling', intensity: 0 })
  expect(noFault.energy).toBeCloseTo(noFault.referenceMWh, 8)
  const discharge = simulate(ratings, { ...initial, scenario: 'discharge', intensity: 100, minutes: 240, soc: 5, poa: 0 })
  expect(discharge.energy).toBeCloseTo(1 * .95, 9)
  const full = simulate(ratings, { ...initial, scenario: 'grid', intensity: 0, soc: 100 })
  expect(full.frames[30].net).toBe(0); expect(full.frames[30].battery).toBe(0)
  const charge = simulate(ratings, { ...initial, scenario: 'charge', intensity: 100, minutes: 240, soc: 95 })
  expect(charge.referenceMWh - charge.energy).toBeCloseTo(1 / .95, 9)
  const noBattery = simulate({ ...ratings, storageMW: 0, storageMWh: 0 }, { ...initial, scenario: 'grid', intensity: 30 })
  expect(noBattery.frames[30].net).toBeCloseTo(12, 9)
})

test('sensor history respects quality, record revisions, epochs, gaps, source and window', () => {
  const point = (seconds: number, overrides: Partial<ChartSample> = {}): ChartSample => ({
    source: 'meter', epoch: 'one', record_id: String(seconds), revision: 1, quality: 'good',
    source_time: new Date(seconds * 1000).toISOString(), normalized_unit: 'A', normalized_value: seconds, ...overrides,
  })
  const samples = [point(1), point(2, { record_id: '1', revision: 2 }), point(3, { normalized_unit: 'V' }),
    point(4), point(5, { quality: 'uncertain' }), point(6, {record_id: '1', epoch: 'two'}), point(7, { withdrawn: true }),
    point(8), point(70), point(71, { source: 'other' }), point(72), point(190)]
  expect(historyRuns(samples, 'A', 0, 100000, 'meter').map(run => run.map(p => p.y)))
    .toEqual([[2], [4], [6], [8], [70,72]])
})

test('a restricted PV unit reads only its registered sensors and keeps stale data out of historical values', async ({ page }) => {
  const time = Date.UTC(2025, 7, 4, 10)
  const site = 'solar-west', pv = 'pv-array'
  const requested: string[] = []
  let wrongScope = false, unboundedObservation = false
  await page.addInitScript(() => {
    localStorage.setItem('yont-io.language', 'en'); localStorage.setItem('yont-io.theme', 'dark')
    if (!sessionStorage.getItem('test-native-webgl')) HTMLCanvasElement.prototype.getContext = new Proxy(HTMLCanvasElement.prototype.getContext, {
      apply(fn, canvas, args) { return args[0] === 'webgl2' ? null : Reflect.apply(fn, canvas, args) },
    })
  })
  await page.route('**/api/v1/**', async route => {
    const req = route.request(), path = new URL(req.url()).pathname.split('/api/v1')[1]
    const send = (json: unknown) => route.fulfill({ json })
    if (path === '/session/providers') return send({ mode: 'pilot' })
    if (path === '/session') return send({ subject: 'viewer', display_name: 'Viewer', roles: ['operator'],
      sites: [site], site_id: site, equipment_ids: [pv], enterprise: 'PV west' })
    if (path === '/modules') return send({ modules: ['plants','trend'].map(id => ({ id, name: id, route: '/' + id })) })
    if (path === '/assets') return send({ assets: [
      { site_id: site, id: site, kind: 'site', name: 'West solar', technology: 'solar' },
      { site_id: site, id: pv, kind: 'generator', name: 'PV array', capacity_mw: 18, signals: ['active_power','ambient_temperature'] },
    ] })
    if (path === '/series/query') {
      const q = req.postDataJSON()
      wrongScope ||= q.equipment_id !== pv || q.site_id !== site || Date.parse(q.end) !== time + 1
      if (q.limit === 8) unboundedObservation ||= Date.parse(q.start) !== time - 15 * 60000
      requested.push(q.signal)
      const power = q.signal === 'active_power'
      const meter = { source: 'test-meter', record_id: 'a', revision: 1, quality: power ? 'good' : 'uncertain',
        normalized_unit: power ? 'MW' : '°C', normalized_value: 12, source_time: new Date(time - (power ? 90000 : 1000)).toISOString() }
      return send({ samples: [
        { ...meter, record_id: 'future', source_time: new Date(time + 9000).toISOString() },
        { ...meter, record_id: 'withdrawn', withdrawn: true, source_time: new Date(time).toISOString() }, meter,
      ] })
    }
    return send({})
  })
  await page.goto('/plants?' + new URLSearchParams({ site, equipment: pv, at: new Date(time).toISOString() }))
  await expect(page.getByRole('article', { name: 'Solar plant digital twin' })).toBeVisible()
  await expect(page.locator('.field-image img')).toHaveAttribute('src', /\/field-pv(?:-[\w-]+)?\.webp$/)
  await expect(page.locator('[data-channel=pv] strong')).toHaveText('— MW')
  await expect(page.locator('[data-channel=net] strong')).toHaveText('— MW')
  await expect(page.locator('.channel-info')).toContainText('No current reading')
  await expect(page.locator('[data-pin=ambient]')).toBeVisible()
  await page.getByRole('button', { name: '3D model', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: '3D graphics are unavailable' })).toBeVisible()
  await page.locator('[data-channel=ambient]').click()
  await expect(page.locator('.channel-info')).toContainText('Uncertain')
  await expect(page.locator('[data-channel=soc],[data-pin=soc]')).toHaveCount(0)
  await page.getByRole('button', { name: 'Equipment inspection', exact: true }).click()
  await expect(page.locator('[data-zone=storage]')).toHaveCount(0)
  await page.getByRole('button', { name: '3D equipment', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: '3D equipment is unavailable' })).toBeVisible()
  await expect(page.locator('[data-pin=ambient]')).toBeVisible()
  await expect(page.locator('.sensor-trace')).toContainText('No valid readings in this window.')
  await page.locator('[data-zone=array]').click()
  await expect(page.locator('.twin-detail .empty')).toBeVisible()
  await expect(page.locator('[data-pin],[data-channel]')).toHaveCount(0)
  await page.getByRole('button', { name: 'Simulation', exact: true }).click()
  const scenario = page.getByRole('combobox', { name: 'Scenario', exact: true })
  await expect(scenario.locator('option')).toHaveCount(8)
  await page.getByText('Initial conditions', { exact: true }).click()
  await expect(page.getByRole('button', { name: 'Use meter readings' })).toBeDisabled()
  await page.evaluate(() => sessionStorage.setItem('test-native-webgl', '1'))
  await page.goto('/plants?' + new URLSearchParams({ site, equipment: pv, at: new Date(time).toISOString(), inspect: 'weather', display: 'section' }))
  const weather = page.locator('[data-assembly=weather]')
  await expect(weather).toHaveAttribute('data-state', 'ready', { timeout: 25000 })
  await expect(weather.locator('[data-layer-label]')).toHaveCount(4)
  await expect(page.locator('[data-channel=ambient]')).toHaveCount(1)
  await expect(weather.locator('[data-pin]')).toHaveCount(0)
  await page.locator('[data-zone=array]').click()
  await expect(page.locator('[data-assembly=array] [data-layer-label]')).toHaveCount(4)
  await expect(page.locator('[data-assembly] [data-pin], [data-channel], [data-zone=storage]')).toHaveCount(0)
  expect(wrongScope).toBe(false)
  expect(unboundedObservation).toBe(false)
  expect([...new Set(requested)].sort()).toEqual(['active_power','ambient_temperature'])
})

test('Atlas exterior opens Plants at the selected time, with sensor provenance, 3D and isolated what-if playback', async ({ page }) => {
  test.skip(process.env.YONT_IO_FLEET_DEMO_E2E !== '1' || !process.env.YONT_IO_ENGINEER_PASSWORD)
  test.setTimeout(110000)
  const login = await page.request.post('/api/v1/session/login', { data: {
    username: 'engineer', password: process.env.YONT_IO_ENGINEER_PASSWORD,
  } })
  expect(login.ok()).toBe(true)
  await page.addInitScript(() => { localStorage.setItem('yont-io.language', 'tr'); localStorage.setItem('yont-io.theme', 'light') })
  await page.setViewportSize({ width: 1536, height: 1024 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const errors: string[] = [], writes: string[] = [], atlasQueries = new Set<string>()
  page.on('pageerror', e => errors.push(e.message))
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()) })
  page.on('request', r => {
    const path = new URL(r.url()).pathname
    if (page.url().includes('/atlas') && path.endsWith('/series/query')) atlasQueries.add(r.postDataJSON().signal)
    if (r.method() !== 'GET' && /\/(ingest|actions|commands)\//.test(path)) writes.push(path)
  })
  const capture = async (name: string, selector?: string) => {
    const out = process.env.YONT_IO_E2E_CAPTURE
    if (!out) return
    await mkdir(out, { recursive: true })
    const options = { path: out + '/' + name + '.png', animations: 'disabled' as const }
    if (selector) await page.locator(selector).screenshot(options)
    else await page.screenshot(options)
  }
  const response = await page.request.post('/sites/demo-ges/api/v1/series/query', { data: {
    site_id: 'demo-ges', equipment_id: 'generator-1', signal: 'poa_irradiance', order: 'desc', limit: 1,
  } })
  expect(response.ok()).toBe(true)
  const sample = (await response.json()).samples[0]
  expect(sample.normalized_unit).toBe('W/m²')
  expect(Date.now() - Date.parse(sample.source_time)).toBeLessThan(60000)
  const at = new Date(sample.source_time).toISOString()
  await page.goto('/atlas?site=demo-ges&equipment=battery-1&at=' + encodeURIComponent(at))
  const exterior = page.locator('.atlas-solar-exterior')
  await expect(exterior).toBeVisible()
  await expect(page.locator('.atlas-place [data-model=illustrative]')).toHaveAttribute('data-state', 'ready', { timeout: 25000 })
  await expect(page.locator('[data-pin],.solar-lab')).toHaveCount(0)
  expect([...atlasQueries]).toEqual(['active_power'])
  const photo = await exterior.getAttribute('src')
  await capture('01-atlas')
  await page.getByRole('button', { name: 'GES dış görünümünü büyüt' }).click()
  const dialog = page.getByRole('dialog', { name: 'GES dış görünümü' })
  await expect(dialog.getByRole('img', { name: 'Temsili saha görünümü' })).toHaveAttribute('src', photo!)
  await expect(dialog.locator('[data-pin],.solar-lab')).toHaveCount(0)
  await capture('01b-atlas-dis-gorunum')
  await page.keyboard.press('Escape')
  await expect(dialog).not.toBeVisible()
  await page.getByRole('link', { name: 'Open Plant' }).click()
  await expect(page).toHaveURL(/plants\?.*equipment=battery-1.*at=/)
  await expect(page.locator('.field-image img')).toHaveAttribute('src', photo!)
  await expect(page.locator('[data-channel=soc]')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.twin-detail')).toContainText('20 MWh')
  await expect(page.locator('[data-channel=poa] strong')).not.toContainText('—')
  await expect(page.locator('[data-channel]')).toHaveCount(8)
  await page.locator('[data-pin=module]').click()
  await expect(page.locator('.channel-info')).toContainText('Demo simülatörü')
  await expect(page.locator('.channel-info a')).toHaveAttribute('href', /signal=module_temperature.*end=/)
  await page.getByRole('button', { name: 'Canlı izlemeye dön' }).click()
  await expect(page.locator('.source-line')).toContainText('UTC')
  await capture('02-plants', '.solar-twin')
  await page.locator('[data-channel=dc]').click()
  await page.getByRole('button', { name: '3B model', exact: true }).click()
  await expect(page.locator('[data-channel=dc]')).toHaveAttribute('aria-pressed','true')
  await expect(page.locator('.orbit canvas')).toBeVisible()
  await expect(page.locator('[data-pin=pv]')).toBeVisible()
  await capture('03-model', '.solar-scene')
  await page.getByLabel('Bakış noktası').selectOption('inverter')
  await expect(page.locator('[data-pin=pv]')).toBeVisible()
  await page.getByRole('button', { name: 'Etiketler', exact: true }).click()
  await expect(page.locator('[data-pin]')).toHaveCount(0)
  await page.getByRole('button', { name: 'Etiketler', exact: true }).click()
  await page.getByRole('button', { name: 'Saha görünümü', exact: true }).click()
  await page.getByRole('button', { name: 'Simülasyon', exact: true }).click()
  await expect(page.locator('.solar-lab')).toBeVisible()
  await page.getByRole('combobox', { name: 'Senaryo', exact: true }).selectOption('grid')
  await page.getByRole('button', { name: 'Simülasyonu çalıştır' }).click()
  await page.getByRole('button', { name: 'Oynatmayı duraklat' }).click()
  await page.getByRole('slider', { name: 'Simülasyon dakikası' }).fill('30')
  await expect(page.locator('[data-channel=net] strong')).toHaveText('16 MW')
  await expect(page.locator('.source-line')).toContainText('Senaryo modeli · 30 dk')
  await capture('04-simulasyon', '.solar-twin')
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.locator('[data-pin=soc]')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  await page.locator('.solar-twin').evaluate(el => el.scrollIntoView({ block: 'start' }))
  await capture('05-mobil')
  await page.locator('.solar-lab').evaluate(el => el.scrollIntoView({ block: 'start' }))
  await capture('06-mobil-simulasyon')
  await page.getByRole('button', { name: 'İzleme', exact: true }).click()
  await expect(page.locator('.solar-lab')).toHaveCount(0)
  await expect(page.locator('.data-mode')).toHaveText('Canlı demo')
  await page.setViewportSize({ width: 1536, height: 1024 })
  await page.getByRole('button', {name:'Ekipman incelemesi'}).click()
  await page.locator('[data-zone=inverter]').click()
  await expect(page.locator('[data-trace=sink] polyline').first()).toBeAttached()
  await capture('09-invertor-izleme-tr', '.twin-workspace')
  await page.getByRole('button', {name:'Simülasyon', exact:true}).click()
  await page.getByRole('combobox', {name:'Senaryo', exact:true}).selectOption('shade')
  await page.getByRole('button', {name:'Simülasyonu çalıştır'}).click()
  await page.getByRole('button', {name:'Oynatmayı duraklat'}).click()
  await page.getByRole('slider', {name:'Simülasyon dakikası'}).fill('30')
  await page.getByRole('button', {name:'Dizi akımlarını karşılaştır'}).click()
  await expect(page.locator('[data-diagnostic=strings] strong')).toHaveText('-70 %')
  await capture('10-dizi-simulasyonu-tr', '.twin-workspace')
  await expect(page.locator('vite-error-overlay')).toHaveCount(0)
  expect(errors).toEqual([]); expect(writes).toEqual([])
})

test('equipment detail links five camera views, scoped historian traces, and local shading and cooling runs', async ({ page }) => {
  test.skip(process.env.YONT_IO_FLEET_DEMO_E2E !== '1' || !process.env.YONT_IO_ENGINEER_PASSWORD)
  test.setTimeout(95000)
  const login = await page.request.post('/api/v1/session/login', { data: {
    username: 'engineer', password: process.env.YONT_IO_ENGINEER_PASSWORD,
  } })
  expect(login.ok()).toBe(true)
  await page.addInitScript(() => {
    localStorage.setItem('yont-io.language', 'en'); localStorage.setItem('yont-io.theme', 'dark')
  })
  await page.setViewportSize({ width: 1536, height: 1024 })
  const errors: string[] = [], measurementQueries: { signal: string; start?: string; source?: string; limit?: number }[] = []
  page.on('pageerror', e => errors.push(e.message))
  page.on('request', r => { if (r.url().endsWith('/series/query')) measurementQueries.push(r.postDataJSON()) })
  await page.goto('/plants?site=demo-ges&equipment=generator-1&inspect=stringB')
  await expect(page.locator('[data-channel=stringB]')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.equipment-caption')).toContainText('one representative string')
  await expect(page.locator('[data-pin]')).toHaveCount(4)
  await expect(page.locator('[data-trace=stringA] polyline').first()).toBeAttached()
  await expect(page.locator('[data-trace=stringB] polyline').first()).toBeAttached()
  expect(measurementQueries.filter(q => q.signal === 'string_b_current' && q.limit === 1200)).toHaveLength(1)
  await page.getByLabel('History window').selectOption('30')
  await expect.poll(() => measurementQueries.filter(q => q.start && q.signal === 'string_b_current' && q.source).length).toBeGreaterThan(1)
  expect(measurementQueries.some(q => q.signal === 'transformer_top_oil_temperature' || q.signal === 'rack_temperature')).toBe(false)
  const assets = new Set<string>()
  for (const [zone,id] of [['array','stringB'],['inverter','sink'],['weather','poa'],['storage','rack'],['grid','oil']]) {
    await page.locator('[data-zone='+zone+']').click()
    await expect(page.locator('[data-pin='+id+']')).toHaveAttribute('aria-pressed', 'true')
    await expect(page.locator('[data-channel='+id+'] strong')).not.toContainText('—')
    await expect(page.locator('.sensor-trace [role=img]')).toBeVisible()
    await expect(page.locator('[data-trace='+id+'] polyline').first()).toBeAttached()
    const img = page.locator('.inspection img')
    await expect(img).toHaveJSProperty('complete',true)
    expect(await img.evaluate(el => (el as HTMLImageElement).naturalWidth)).toBeGreaterThan(1000)
    assets.add((await img.getAttribute('src'))!)
    if (zone === 'storage') await expect(page).toHaveURL(/equipment=battery-1/)
  }
  expect(assets.size).toBe(5)
  await page.locator('[data-flow=net]').click()
  await expect(page.locator('.channel-info')).toContainText('Calculated value')
  await expect(page.locator('.sensor-trace')).toContainText('inputs to net export')
  expect(measurementQueries.some(q => q.signal === '')).toBe(false)
  await page.getByRole('button', { name: 'Simulation', exact: true }).click()
  await expect(page.locator('.solar-lab')).toBeVisible()
  const marker = measurementQueries.length
  const scenario = page.getByRole('combobox', { name: 'Scenario', exact: true })
  await expect(scenario.locator('option')).toHaveCount(10)
  const runAtMidpoint = async (id: string, action: string) => {
    await scenario.selectOption(id)
    await page.getByRole('button', { name: 'Run simulation' }).click()
    await page.getByRole('button', { name: 'Pause playback' }).click()
    await page.getByRole('slider', { name: 'Simulation minute' }).fill('30')
    await page.getByRole('button', { name: action }).click()
  }
  await runAtMidpoint('shade','Compare string currents')
  await expect(page.locator('[data-channel=stringB]')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('[data-trace=stringA] polyline').first()).toBeAttached()
  await expect(page.locator('.source-line')).toHaveText('Scenario model · 30 min')
  const amps = async (id: string) => parseFloat((await page.locator('[data-channel='+id+'] strong').textContent())!)
  expect((await amps('stringB')) / (await amps('stringA'))).toBeCloseTo(.3,1)
  await expect(page.locator('[data-diagnostic=strings] strong')).toHaveText('-70 %')
  const out = process.env.YONT_IO_E2E_CAPTURE
  if (out) {
    await mkdir(out, {recursive:true})
    await page.locator('.twin-workspace').screenshot({path: out+'/07-dizi-karsilastirma.png'})
  }
  await runAtMidpoint('cooling','Inspect inverter temperature')
  expect(await amps('sink')).toBeGreaterThan(65)
  expect(parseFloat((await page.locator('[data-diagnostic=thermal] strong').textContent())!)).toBeLessThan(40)
  await expect(page.locator('[data-trace=sink] polyline')).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  await expect(page.locator('[data-pin=sink]')).toBeInViewport()
  if (out) await page.locator('.twin-workspace').screenshot({path: out+'/08-invertor-mobil.png'})
  expect(measurementQueries.slice(marker)).toEqual([])
  expect(errors).toEqual([])
})

test('organizational sign-in returns to the linked solar instrument and its selected time', async ({ page }) => {
  test.skip(process.env.YONT_IO_FLEET_DEMO_E2E !== '1' || !process.env.YONT_IO_ENGINEER_PASSWORD)
  expect((await page.request.post('/api/v1/session/login', { data: {
    username: 'engineer', password: process.env.YONT_IO_ENGINEER_PASSWORD,
  } })).ok()).toBe(true)
  const user = await (await page.request.get('/api/v1/session')).json()
  let returned = false
  await page.route('**/api/v1/session/providers', r => r.fulfill({ json:{ mode:'oidc' } }))
  await page.route('**/api/v1/session', r => returned ? r.fulfill({ json:{ ...user, auth_mode:'oidc' } }) : r.fulfill({ status:401, json:{} }))
  await page.route('**/api/v1/session/oidc?*', r => { returned = true; return r.fulfill({ status:302, headers:{ location:'/' } }) })
  const at = new Date(Date.now()-60000).toISOString()
  await page.goto('/plants?' + new URLSearchParams({ site:'demo-ges', equipment:'battery-1', inspect:'rack', display:'3d', at }))
  await page.locator('a[href*="/session/oidc"]').click()
  await expect(page.locator('[data-pin=rack]')).toHaveAttribute('aria-pressed','true')
  await expect(page.locator('[data-channel=rack] strong')).not.toContainText('—')
  const query = new URL(page.url()).searchParams
  await expect(page.locator('[data-assembly=storage]')).toHaveAttribute('data-state','ready')
  expect([query.get('equipment'),query.get('inspect'),query.get('display'),query.get('at')]).toEqual(['battery-1','rack','3d',at])
})
