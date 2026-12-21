/** Measure a cold local-only route and 90 seconds of delivered Three.js frames. */
import { mkdir, writeFile } from 'node:fs/promises'
import { arch, cpus, platform, totalmem } from 'node:os'
import { dirname } from 'node:path'
import { chromium } from '@playwright/test'

const baseURL = process.env.YONT_IO_E2E_URL || 'http://127.0.0.1:8000'
const password = process.env.YONT_IO_PILOT_PASSWORD
const resultPath = process.env.YONT_IO_TOUR_JSON
const screenshotPath = process.env.YONT_IO_TOUR_PNG
const software = process.env.YONT_IO_TOUR_SOFTWARE === '1'
if (!password || !resultPath) throw new Error('Set YONT_IO_PILOT_PASSWORD and YONT_IO_TOUR_JSON.')
const browser = await chromium.launch({
  executablePath: process.env.YONT_IO_CHROME_PATH || undefined,
  args: software ? ['--enable-webgl','--use-angle=swiftshader','--enable-unsafe-swiftshader'] : ['--enable-webgl'],
})
const browserName = browser.version()
const viewport = { width: 1920, height: 1080 }
const context = await browser.newContext({ viewport, serviceWorkers: 'block' })
const page = await context.newPage()
const loopback = new Set(['127.0.0.1','localhost','[::1]'])
const blocked = new Set()
const pageErrors = []
const consoleErrors = []
const consoleWarnings = []
const expectedAuthentication = []
const observedSites = new Set()
const localRoute = url => {
  const parsed = new URL(url)
  if (['data:','about:'].includes(parsed.protocol)) return true
  if (parsed.protocol === 'blob:') return parsed.origin === 'null' || loopback.has(new URL(parsed.origin).hostname)
  return loopback.has(parsed.hostname)
}
const clean = url => {
  const parsed = new URL(url)
  return parsed.origin + parsed.pathname
}
await context.route('**/*', async route => {
  const url = route.request().url()
  if (localRoute(url)) await route.continue()
  else { blocked.add(clean(url)); await route.abort('blockedbyclient') }
})
await context.routeWebSocket('**/*', socket => {
  if (localRoute(socket.url())) socket.connectToServer()
  else { blocked.add(clean(socket.url())); socket.close() }
})
page.on('request', req => {
  if (['http:','https:'].includes(new URL(req.url()).protocol)) observedSites.add(new URL(req.url()).origin)
})
page.on('pageerror', error => pageErrors.push(error.message))
page.on('console', message => {
  const details = { text: message.text(), url: message.location().url ? clean(message.location().url) : null }
  if (message.type() === 'warning') consoleWarnings.push(details)
  if (message.type() !== 'error') return
  if (details.url?.endsWith('/api/v1/session') && details.text.includes('401')) expectedAuthentication.push(details)
  else consoleErrors.push(details)
})
const network = { offline: false, latency: 0, downloadThroughput: 12_500_000, uploadThroughput: 12_500_000, connectionType: 'ethernet' }
const devtools = await context.newCDPSession(page)
await devtools.send('Network.enable')
await devtools.send('Network.setCacheDisabled', { cacheDisabled: true })
await devtools.send('Network.emulateNetworkConditions', network)
const percentile = (values, level) => {
  if (!values.length) return null
  const sorted = [...values].sort((a,b) => a-b)
  return sorted[Math.ceil(sorted.length * level) - 1]
}
const visited = []
const navigate = async name => {
  await page.getByRole('button',{name:'Menü',exact:true}).click()
  await page.getByRole('dialog').getByRole('link',{name,exact:true}).click()
}

try {
  await page.goto(baseURL)
  if (await page.locator('html').getAttribute('lang') === 'en') await page.getByRole('switch', { name: 'Turkish interface' }).click()
  await page.getByLabel('Kullanıcı adı').fill('operator')
  await page.getByLabel('Parola', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Giriş yap', exact: true }).click()
  await page.getByRole('button', { name: 'Menü',exact:true }).click()
  await page.getByRole('link', { name: 'Operasyon özeti', exact: true }).click()
  await page.getByRole('heading', { name: 'Operasyon özeti' }).waitFor()

  await navigate('Map')
  await page.locator('[data-map-ready="true"]').waitFor()
  const mapPower = process.env.YONT_IO_E2E_LIVE_VALUES === '1' ? /^\d[\d.,]* \/ 60 MW$/ : '48 / 60 MW'
  await page.getByText(mapPower,{exact:true}).waitFor()
  visited.push('Map')
  await page.getByRole('link',{name:'Tesisi Atlas’ta aç'}).click()
  await page.getByRole('heading',{name:'Atlas',level:1,exact:true}).waitFor()
  await page.locator('[data-map-ready="true"]').waitFor()
  visited.push('Atlas')

  const started = performance.now()
  await page.getByRole('link',{name:'Open Plant'}).click()
  const scene = page.locator('[data-scene-ready="true"]')
  await scene.waitFor({ timeout: 30000 })
  const coldSceneMs = performance.now() - started
  visited.push('Plants')
  const hardware = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    const gl = canvas.getContext('webgl2', { powerPreference: 'low-power' })
    const extension = gl?.getExtension('WEBGL_debug_renderer_info')
    return extension ? { renderer: gl.getParameter(extension.UNMASKED_RENDERER_WEBGL), vendor: gl.getParameter(extension.UNMASKED_VENDOR_WEBGL) } : null
  })
  const tourStartedAt = new Date().toISOString()
  const frameMeasurement = page.evaluate(() => new Promise(resolve => {
    let previous
    let begin
    const times = []
    const canvas = document.querySelector('[data-scene-ready="true"]')
    canvas.dataset.measurement = 'on'
    const tick = event => {
      const timestamp = event.detail
      if (previous !== undefined) times.push(timestamp - previous)
      previous = timestamp
      begin ??= timestamp
      if (timestamp - begin >= 90000) {
        canvas.removeEventListener('yont-io:scene-frame',tick)
        delete canvas.dataset.measurement
        resolve(times)
      }
    }
    canvas.addEventListener('yont-io:scene-frame',tick)
  }))
  const walk = async (key, milliseconds) => {
    await scene.focus()
    await page.keyboard.down(key)
    try { await page.waitForTimeout(milliseconds) }
    finally { await page.keyboard.up(key) }
  }
  for (const [stop,key,duration] of [
    ['Avlu','w',1400],['Makine salonu','ArrowLeft',800],['Jeneratör önü','ArrowRight',600],['Genel görünüm','ArrowRight',400],
    ['Avlu','w',1900],['Makine salonu','d',520],['Jeneratör önü','ArrowLeft',850],['Genel görünüm','ArrowLeft',350],
  ]) {
    await page.getByRole('button',{name:stop,exact:true}).click()
    await walk(key,duration)
    await page.waitForTimeout(8000)
  }
  await page.getByRole('button',{name:'Jeneratör 1',exact:true}).focus()
  await page.keyboard.press('Enter')
  await page.getByRole('heading',{name:'Jeneratör 1',exact:true}).waitFor()
  const frames = await frameMeasurement
  if (screenshotPath) {
    await mkdir(dirname(screenshotPath), { recursive: true })
    await page.screenshot({ path: screenshotPath })
  }
  await page.getByRole('link',{name:'Trend',exact:true}).last().click()
  const records = page.getByRole('table')
  await records.getByText('PostgreSQL',{exact:true}).first().waitFor()
  await records.getByText('OPC UA',{exact:true}).first().waitFor()
  visited.push('Trend')
  await navigate('Events')
  await page.getByText('Kanıt revizyonu',{exact:true}).waitFor()
  visited.push('Events')

  const result = {
    base_url: baseURL, viewport: [viewport.width,viewport.height], duration_seconds: 90, tour_started_at: tourStartedAt,
    chrome_version: browserName, host: { platform: platform(), arch: arch(), processor: cpus()[0]?.model, memory_gib: totalmem() / 2**30 },
    video: hardware, software_requested: software,
    network_cdp: { ...network, download_mbit_per_second: 100, upload_mbit_per_second: 100, cache_disabled: true, service_workers: 'blocked' },
    routes_verified: visited, browser_http_origins: [...observedSites], blocked_non_loopback_attempts: [...blocked],
    method: 'Cold authenticated Atlas-to-Plants click through GLTF scene readiness; 90 seconds of frame intervals from Three.js render callbacks, saved views and keyboard inputs.',
    cold_ms: Math.round(coldSceneMs), frame_count: frames.length, frame_ms_p50: percentile(frames,.5),
    frame_ms_p95: percentile(frames,.95), frame_ms_max: Math.max(...frames),
    page_errors: pageErrors, console_errors: consoleErrors, console_warnings: consoleWarnings,
    expected_unauthenticated_session_checks: expectedAuthentication,
  }
  await mkdir(dirname(resultPath), { recursive: true })
  await writeFile(resultPath, JSON.stringify(result,null,2) + '\n')
  process.stdout.write(JSON.stringify(result) + '\n')
  if (coldSceneMs > 8000 || (result.frame_ms_p95 ?? Infinity) > 33.3 || pageErrors.length || consoleErrors.length || blocked.size) process.exitCode = 1
} finally {
  await browser.close()
}
