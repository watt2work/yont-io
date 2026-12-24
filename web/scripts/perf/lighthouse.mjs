// Lighthouse summary for the public pages, mobile and desktop, median of N runs.
//   node web/scripts/perf/lighthouse.mjs [baseUrl] [runs] > result.json
// Lighthouse is fetched by npx on demand and is not a project dependency.
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const base = (process.argv[2] || 'http://127.0.0.1:8001').replace(/\/$/, '')
const runs = Number(process.argv[3] || 3)
const paths = (process.env.YONT_IO_PERF_PATHS || '/,/santralpilot/basin,/twins/battery').split(',')
const chrome = process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const work = mkdtempSync(join(tmpdir(), 'yont-io-lh-'))
const median = values => [...values].sort((a, b) => a - b)[Math.floor(values.length / 2)]

function audit(url, preset, index) {
  const out = join(work, `${preset}-${index}.json`)
  const args = ['-y', 'lighthouse@12', url, '--quiet', '--output=json', `--output-path=${out}`,
    '--only-categories=performance', '--chrome-flags=--headless=new --no-first-run']
  if (preset === 'desktop') args.push('--preset=desktop')
  execFileSync('npx', args, { stdio: ['ignore', 'ignore', 'inherit'], env: { ...process.env, CHROME_PATH: chrome } })
  const report = JSON.parse(readFileSync(out, 'utf8'))
  const metric = id => report.audits[id]?.numericValue ?? null
  const scripts = (report.audits['network-requests']?.details?.items ?? []).filter(item => item.resourceType === 'Script')
  return {
    score: Math.round((report.categories.performance.score ?? 0) * 100),
    fcp: metric('first-contentful-paint'), lcp: metric('largest-contentful-paint'), tbt: metric('total-blocking-time'),
    cls: metric('cumulative-layout-shift'), si: metric('speed-index'),
    jsTransferKB: Math.round(scripts.reduce((sum, item) => sum + (item.transferSize || 0), 0) / 1024),
    totalTransferKB: Math.round(metric('total-byte-weight') / 1024),
  }
}

const results = []
for (const path of paths) for (const preset of ['mobile', 'desktop']) {
  const samples = Array.from({ length: runs }, (_, index) => audit(base + path, preset, index))
  const row = { path, preset }
  for (const key of Object.keys(samples[0])) row[key] = median(samples.map(sample => sample[key]))
  results.push(row)
  console.error(JSON.stringify(row))
}
rmSync(work, { recursive: true, force: true })
console.log(JSON.stringify({ base, runs, measuredAt: new Date().toISOString(), results }, null, 2))
