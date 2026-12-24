// Headless Chromium timings for the portal: cold loads of the public pages and, with a pilot
// password, cold loads and in-app navigations of the signed-in modules.
//   YONT_IO_PILOT_PASSWORD=... node web/scripts/perf/interactions.mjs [baseUrl] [runs] > result.json
// Each figure is the median of the runs. "settle" waits for two quiet network seconds.
import { chromium } from '@playwright/test'

const base = (process.argv[2] || 'http://127.0.0.1:8001').replace(/\/$/, '')
const runs = Number(process.argv[3] || 3)
const publicPaths = ['/', '/santralpilot/basin', '/twins/battery']
const modulePaths = (process.env.YONT_IO_PERF_MODULES || '/,/plants,/explorer,/trend,/events,/dataport,/reports,/vision,/artifacts,/feedback,/admin,/map').split(',')
const median = values => [...values].sort((a, b) => a - b)[Math.floor(values.length / 2)]

// Collects long tasks and LCP from the first paint of every document.
const observe = () => {
  window.__perf = { longTasks: 0, longTaskMs: 0, lcp: 0 }
  new PerformanceObserver(list => { for (const entry of list.getEntries()) { window.__perf.longTasks++; window.__perf.longTaskMs += entry.duration } }).observe({ type: 'longtask', buffered: true })
  new PerformanceObserver(list => { for (const entry of list.getEntries()) window.__perf.lcp = entry.startTime }).observe({ type: 'largest-contentful-paint', buffered: true })
}
const snapshot = page => page.evaluate(() => {
  const resources = performance.getEntriesByType('resource')
  const js = resources.filter(entry => entry.initiatorType === 'script' || entry.name.endsWith('.js'))
  return { ...window.__perf, requests: resources.length, jsKB: Math.round(js.reduce((sum, entry) => sum + entry.encodedBodySize, 0) / 1024),
    totalKB: Math.round(resources.reduce((sum, entry) => sum + entry.encodedBodySize, 0) / 1024) }
})
async function settle(page) {
  await page.waitForLoadState('networkidle', { timeout: 30_000 }).catch(() => undefined)
}

async function coldLoad(browser, path, storageState) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, storageState })
  await context.addInitScript(observe)
  const page = await context.newPage()
  const started = Date.now()
  await page.goto(base + path, { waitUntil: 'load' })
  const load = Date.now() - started
  await settle(page)
  const result = { load, settle: Date.now() - started, ...(await snapshot(page)) }
  await context.close()
  return result
}

async function navigations(browser, storageState) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, storageState })
  await context.addInitScript(observe)
  const page = await context.newPage()
  await page.goto(`${base}/`, { waitUntil: 'load' }); await settle(page)
  const rows = []
  for (const path of modulePaths) {
    const before = await snapshot(page)
    const started = Date.now()
    await page.evaluate(target => document.querySelector('#app').__vue_app__.config.globalProperties.$router.push(target), path)
    await settle(page)
    const after = await snapshot(page)
    rows.push({ path, settle: Date.now() - started, longTaskMs: Math.round(after.longTaskMs - before.longTaskMs), jsKB: after.jsKB - before.jsKB, requests: after.requests - before.requests })
  }
  await context.close()
  return rows
}

function summarise(samples) {
  const row = {}
  for (const key of Object.keys(samples[0])) row[key] = typeof samples[0][key] === 'number' ? Math.round(median(samples.map(sample => sample[key]))) : samples[0][key]
  return row
}

// The e2e default is SwiftShader (software WebGL, a worst case); YONT_IO_PERF_GPU=metal uses the Mac GPU.
const gpu = process.env.YONT_IO_PERF_GPU === 'metal' ? ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] : ['--enable-webgl', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']
const browser = await chromium.launch({ args: gpu })

const result = { base, runs, gpu: process.env.YONT_IO_PERF_GPU || 'swiftshader', measuredAt: new Date().toISOString(), publicCold: [], signedInCold: [], navigation: [] }
async function repeat(task) { const samples = []; for (let i = 0; i < runs; i++) samples.push(await task()); return samples }
for (const path of publicPaths) result.publicCold.push({ path, ...summarise(await repeat(() => coldLoad(browser, path))) })

const password = process.env.YONT_IO_PILOT_PASSWORD
if (password) {
  const context = await browser.newContext()
  const response = await context.request.post(`${base}/api/v1/session/login`, { data: { username: process.env.YONT_IO_PERF_USER || 'operator', password } })
  if (!response.ok()) throw new Error(`login failed: ${response.status()}`)
  const storageState = await context.storageState(); await context.close()
  for (const path of modulePaths) result.signedInCold.push({ path, ...summarise(await repeat(() => coldLoad(browser, path, storageState))) })
  const navRuns = await repeat(() => navigations(browser, storageState))
  result.navigation = modulePaths.map((_path, index) => summarise(navRuns.map(run => run[index])))
}
await browser.close()
console.log(JSON.stringify(result, null, 2))
