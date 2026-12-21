/** Measure source time to visible dashboard points in a real browser on an isolated pilot. */
import { access, mkdir, writeFile } from 'node:fs/promises'
import { dirname } from 'node:path'
import { chromium } from '@playwright/test'

const baseURL = process.env.YONT_IO_E2E_URL || 'http://127.0.0.1:8000'
const password = process.env.YONT_IO_PILOT_PASSWORD
const target = process.env.YONT_IO_PROBE_JSON
const durationSeconds = Number(process.env.YONT_IO_PROBE_SECONDS || 90)
const begins = process.env.YONT_IO_PROBE_MIN_SOURCE_TIME
const epoch = process.env.YONT_IO_PROBE_EPOCH
const surface = process.env.YONT_IO_PROBE_SURFACE || 'chart'
const source = process.env.YONT_IO_PROBE_SOURCE || 'pg-report'
const stopFile = process.env.YONT_IO_PROBE_STOP_FILE
const readyFile = process.env.YONT_IO_PROBE_READY_FILE
if (!password || !target || !Number.isFinite(durationSeconds) || durationSeconds < 1) {
  throw new Error('Set YONT_IO_PILOT_PASSWORD, YONT_IO_PROBE_JSON and a positive YONT_IO_PROBE_SECONDS.')
}
if (begins && !Number.isFinite(Date.parse(begins))) throw new Error('YONT_IO_PROBE_MIN_SOURCE_TIME must be ISO UTC.')
if (!['chart', 'kpi'].includes(surface)) throw new Error('YONT_IO_PROBE_SURFACE must be chart or kpi.')
const browser = await chromium.launch({ executablePath: process.env.YONT_IO_CHROME_PATH || undefined })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
const faults = []
const requests = []
const timingEnabled = process.env.YONT_IO_PROBE_TIMING === '1'
function collectTiming(request, status, serverTiming, contentEncoding, bodySize) {
  if (!request.url().endsWith('/api/v1/series/query') || request.postDataJSON()?.signal !== 'active_power') return
  const timing = request.timing()
  requests.push({
    started_at: new Date(timing.startTime).toISOString(),
    request_start_ms: timing.requestStart,
    response_start_ms: timing.responseStart,
    response_end_ms: timing.responseEnd,
    connect_start_ms: timing.connectStart,
    connect_end_ms: timing.connectEnd,
    status,
    server_timing: serverTiming,
    content_encoding: contentEncoding,
    response_body_wire_bytes: bodySize,
  })
}
if (timingEnabled) {
  page.on('requestfinished', async request => {
    if (!request.url().endsWith('/api/v1/series/query')) return
    const response = await request.response()
    const size = await request.sizes().catch(() => undefined)
    collectTiming(request, response?.status() ?? null, await response?.headerValue('server-timing'),
      await response?.headerValue('content-encoding'), size?.responseBodySize)
  })
  page.on('requestfailed', request => collectTiming(request, request.failure()?.errorText ?? 'failed', null))
}
page.on('pageerror', error => faults.push(error.message))
try {
  await page.goto(baseURL)
  if (await page.locator('html').getAttribute('lang') === 'en') await page.getByRole('switch', { name: 'Turkish interface' }).click()
  await page.getByLabel('Kullanıcı adı').fill('operator')
  await page.getByLabel('Parola', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Giriş yap', exact: true }).click()
  await page.getByRole('button', { name: 'Menü',exact:true }).click()
  await page.getByRole('link', { name: 'Operasyon özeti', exact: true }).click()
  await page.getByRole('heading', { name: 'Operasyon özeti', exact: true }).waitFor()
  const clockBefore = Date.now()
  const browserClock = await page.evaluate(() => Date.now())
  const clockAfter = Date.now()
  const clockDeltaMs = browserClock - (clockBefore + clockAfter) / 2
  const startedAt = new Date().toISOString()
  const collecting = page.evaluate(({ durationSeconds, begins, epoch, surface, source }) => new Promise(resolve => {
    const from = begins ? Date.parse(begins) : Date.now()
    const stamps = new Set()
    const rows = []
    let scheduled = false
    let finished = false
    const check = () => {
      if (scheduled || finished) return
      scheduled = true
      requestAnimationFrame(() => requestAnimationFrame(() => {
        scheduled = false
        if (finished) return
        const visible = [...document.querySelectorAll(surface === 'chart'
          ? 'svg circle.series-sample[data-source-time]' : '[data-testid="power-source-time"]')]
        const painted = Date.now()
        for (const element of visible) {
          const stamp = surface === 'chart' ? element.getAttribute('data-source-time') : element.getAttribute('datetime')
          if (!stamp || stamps.has(stamp) || (epoch && element.dataset.epoch !== epoch)) continue
          if (surface === 'chart' && element.dataset.source !== source) continue
          const timestamp = Date.parse(stamp)
          if (!Number.isFinite(timestamp) || timestamp < from) continue
          const rect = element.getBoundingClientRect()
          if (rect.width === 0 || rect.height === 0 || rect.right <= 0 || rect.bottom <= 0
            || rect.left >= innerWidth || rect.top >= innerHeight || getComputedStyle(element).visibility !== 'visible') continue
          stamps.add(stamp)
          rows.push({ source_time: stamp, epoch: element.dataset.epoch ?? null,
            first_paint_at: new Date(painted).toISOString(), latency_ms: painted - timestamp })
        }
      }))
    }
    const observer = new MutationObserver(check)
    observer.observe(document.body, {
      subtree: true, childList: true, attributes: true,
      attributeFilter: ['datetime', 'data-source-time', 'data-epoch'],
    })
    check()
    const finish = () => {
      finished = true
      clearTimeout(timer)
      observer.disconnect()
      delete window.__finishYontProbe
      resolve(rows)
    }
    const timer = setTimeout(finish, durationSeconds * 1000)
    window.__finishYontProbe = finish
  }), { durationSeconds, begins, epoch, surface, source })
  if (readyFile) {
    await page.waitForFunction(() => typeof window.__finishYontProbe === 'function')
    await mkdir(dirname(readyFile), { recursive: true })
    await writeFile(readyFile, JSON.stringify({ base_url: baseURL, armed_at: new Date().toISOString(), epoch, surface, source }) + '\n')
  }
  const endCheck = stopFile ? setInterval(async () => {
    if (!await access(stopFile).then(() => true, () => false)) return
    clearInterval(endCheck)
    await new Promise(resolve => setTimeout(resolve, 3500))
    await page.evaluate(() => window.__finishYontProbe?.()).catch(() => {})
  }, 1000) : undefined
  const samples = await collecting.finally(() => clearInterval(endCheck))
  let chartFocusRetained
  if (surface === 'chart' && process.env.YONT_IO_PROBE_CHECK_FOCUS === '1') {
    const chart = page.getByRole('group', { name: /^Aktif güç trendi — UTC/ })
    await chart.focus()
    await page.keyboard.press('ArrowRight')
    const reading = page.locator('.chart-focus')
    const selected = await reading.textContent()
    await page.waitForTimeout(1100)
    chartFocusRetained = !!selected && selected === await reading.textContent()
  }
  const values = samples.map(row => row.latency_ms).sort((a,b) => a-b)
  const p95Ms = values.length ? values[Math.ceil(values.length * .95)-1] : null
  const result = {
    base_url: baseURL, started_at: startedAt, finished_at: new Date().toISOString(), clock_browser_minus_probe_ms: clockDeltaMs,
    clock_sample_round_trip_ms: clockAfter - clockBefore, observation_seconds: (Date.now() - Date.parse(startedAt)) / 1000, requested_epoch: epoch ?? null,
    probe_surface: surface, probe_source: surface === 'chart' ? source : null,
    chart_focus_retained_across_refresh: chartFocusRetained,
    method: surface === 'chart'
      ? 'Unique production SVG active-power markers visible in the viewport after DOM update and two animation frames; no API interception.'
      : 'Distinct active-power KPI timestamps visible after DOM update and two animation frames; no API interception.',
    active_power_request_timing: timingEnabled ? requests : undefined,
    count: samples.length, p95_ms: p95Ms, max_ms: values.at(-1) ?? null, page_errors: faults, samples,
  }
  await mkdir(dirname(target), { recursive: true })
  await writeFile(target, JSON.stringify(result,null,2) + '\n')
  process.stdout.write(JSON.stringify({ count: result.count, p95_ms: p95Ms, clock_delta_ms: clockDeltaMs, page_errors: faults }) + '\n')
  if (!values.length || faults.length || chartFocusRetained === false || (p95Ms !== null && p95Ms > 3000)) process.exitCode = 1
} finally {
  await browser.close()
}
