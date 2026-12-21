import { menuLink } from './shared-facilities'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { gunzipSync } from 'node:zlib'
import { expect, test, type Page } from '@playwright/test'
import { checkAdvance, eventIds, eventRows, eventWindow, openSharedModule, saveScreen, sitePanel } from './shared-facilities'

const config = process.env.YONT_IO_SITE_OUTAGE_PROOF
const proof = config ? JSON.parse(readFileSync(config, 'utf8')) : null
test.skip(
  !proof || !process.env.YONT_IO_PILOT_PASSWORD,
  'Requires the inference-mac facility outage evidence and an operator account.'
)
const sites = ['hes-a', 'hes-b'] as const
type Site = (typeof sites)[number]

// The first recorded drill predates the site field and isolated HES B.
const isolatedSite: Site = proof?.isolated_site ?? 'hes-b'
if (!sites.includes(isolatedSite)) throw new Error('Unknown isolated facility')
const liveSite: Site = isolatedSite === 'hes-a' ? 'hes-b' : 'hes-a'
const cutLetter = isolatedSite.slice(-1).toUpperCase()
const liveLetter = liveSite.slice(-1).toUpperCase()
const eventsFor = (site: Site) => '/sites/' + site + '/api/v1/events?site_id=' + site

async function filters(page: Page, signal: string, start: number, end: number) {
  await page.getByLabel('Sinyal', { exact: true }).selectOption(signal)
  await page.getByLabel('Başlangıç (UTC)').fill(new Date(start).toISOString().slice(0, 19))
  await page.getByLabel('Bitiş (UTC)').fill(new Date(end).toISOString().slice(0, 19))
  await page.getByRole('button', { name: 'Sorgula' }).click()
}

test(`offline ${cutLetter} stays at its last reading while ${liveLetter} advances on the shared screens`, async ({
  page,
}) => {
  test.skip(proof.phase !== 'offline', 'Run during the actual disconnection.')
  test.setTimeout(85000)
  const frozen = Date.parse(proof.frozen_power)
  const begin = Date.parse(proof.first_tick)
  const readings: Record<string, unknown> = {}
  await openSharedModule(page, 'Trend')
  for (const module of ['Trend', 'Dataport']) {
    if (module === 'Dataport') {
      await (await menuLink(page,module)).click()
      await page.getByRole('link', { name:'Canlı tesis ölçümleri' }).click()
    }
    const live = sitePanel(page, liveSite)
    const offline = sitePanel(page, isolatedSite)
    const clock = async (site: Site) =>
      Date.parse((await sitePanel(page, site).locator('time').getAttribute('datetime'))!)
    await expect(live.locator('time')).toBeVisible()
    await expect(offline.getByText('1 dakikadan eski')).toBeVisible()
    expect(await clock(isolatedSite)).toBe(frozen)
    const initial = await clock(liveSite)
    expect(Date.now() - initial).toBeLessThan(30000)
    await expect.poll(() => clock(liveSite), { timeout: 32000 }).toBeGreaterThan(initial)
    const advanced = await clock(liveSite)
    expect(await clock(isolatedSite)).toBe(frozen)
    readings[module] = {
      live_site: liveSite,
      isolated_site: isolatedSite,
      live_before: new Date(initial).toISOString(),
      live_after: new Date(advanced).toISOString(),
      isolated_unchanged: new Date(frozen).toISOString(),
    }
    await saveScreen(page, 'offline-' + module.toLowerCase(), readings[module])
    await filters(page, 'bearing_temperature', begin, advanced)
    await expect(live.locator('time')).toBeVisible()
    await expect(offline.getByText('Bu sorguda ölçüm bulunamadı.')).toBeVisible()
    expect(await clock(liveSite)).toBeGreaterThanOrEqual(begin)
  }
  await (await menuLink(page,'Events')).click()
  const response = await page.request.get(eventsFor(isolatedSite))
  expect(response.ok()).toBeTruthy()
  const { events } = await response.json()
  expect(events.length).toBeGreaterThan(0)
  await eventWindow(page, Math.min(...events.map((e: {opened_at:string}) => Date.parse(e.opened_at))) - 60000, begin + 60000)
  const displayed = await eventIds(page, isolatedSite)
  const foreign = new Set(await eventIds(page, liveSite))
  expect(displayed.length).toBe(events.length)
  const ids = new Set<string>()
  for (const item of events) {
    expect(item.site_id).toBe(isolatedSite)
    expect(Date.parse(item.opened_at)).toBeLessThan(begin)
    ids.add(item.alarm_id)
    expect(displayed).toContain(item.alarm_id)
    expect(foreign.has(item.alarm_id)).toBe(false)
  }
  expect(ids.size).toBe(events.length)
  await saveScreen(page, 'offline-events', {
    readings,
    isolated_site: isolatedSite,
    existing_alarms: ids.size,
  })
})

test(`${liveLetter === 'A' ? 'an A' : 'a live B'} alarm opens and returns on the shared Events screen while ${cutLetter} is offline`, async ({
  page,
}) => {
  test.skip(
    proof.phase !== 'offline' || process.env.YONT_IO_WATCH_NEXT_ALARM !== '1',
    'Observe the live facility’s next natural cycle during the disconnection.'
  )
  test.setTimeout(17 * 60 * 1000)
  await openSharedModule(page, 'Events')
  await eventWindow(page, Date.parse(proof.first_tick) - 3600000, Date.parse(proof.isolated_at) + 4*3600000)
  const live = eventRows(page, liveSite)
  const offline = eventRows(page, isolatedSite)
  await expect(live.locator('a.ev-event-link').first()).toBeVisible()
  await expect(offline.locator('a.ev-event-link').first()).toBeVisible()
  const previous = await live
    .locator('a.ev-event-link')
    .evaluateAll((links) => links.map((link) => link.getAttribute('href')))
  const snapshot = () => offline.evaluateAll(rs => rs.map(r => [r.getAttribute('data-alarm'), r.getAttribute('data-state')]))
  const priorList = await snapshot()
  const opened = await page.waitForFunction(
    ({ before, panel }) => {
      for (const row of document.querySelectorAll('tr[data-event-site="' + panel + '"]')) {
        const link = row.querySelector('a')?.getAttribute('href')
        if (link && !before.includes(link) && row.getAttribute('data-state') === 'open') return link
      }
      return null
    },
    { before: previous, panel: liveSite },
    { timeout: 16 * 60 * 1000, polling: 300 }
  )
  const href = (await opened.jsonValue())!
  const alarm = new URL(href, page.url()).searchParams.get('alarm')!
  const row = live.filter({ has: page.locator('a[href*="alarm=' + alarm + '"]') })
  const observedOpen = new Date().toISOString()
  expect(await snapshot()).toEqual(priorList)
  await saveScreen(page, 'offline-events-' + liveSite.slice(-1) + '-open', {
    site: liveSite,
    alarm,
    observed_utc: observedOpen,
  })
  await expect(row.getByRole('cell', { name: 'Normal', exact: true })).toBeVisible({ timeout: 75000 })
  const observedNormal = new Date().toISOString()
  expect(await snapshot()).toEqual(priorList)
  const response = await page.request.get(eventsFor(liveSite))
  expect(response.ok()).toBeTruthy()
  const event = (await response.json()).events.find((entry: { alarm_id: string }) => entry.alarm_id === alarm)
  expect(event.site_id).toBe(liveSite)
  expect(event.state).toBe('normal')
  expect(Date.parse(event.opened_at)).toBeGreaterThanOrEqual(Date.parse(proof.first_tick))
  await saveScreen(page, 'offline-events-' + liveSite.slice(-1) + '-normal', {
    alarm,
    opened_utc: event.opened_at,
    normal_utc: event.closed_at,
    observed_open_utc: observedOpen,
    observed_normal_utc: observedNormal,
    isolated_site: isolatedSite,
    isolated_list_unchanged: true,
  })
})

test(`the open Events screen receives both delayed ${cutLetter} alarms after reconnection`, async ({
  page,
}) => {
  test.skip(
    proof.phase !== 'offline' ||
      (process.env.YONT_IO_WATCH_RECOVERY !== '1' &&
        !(isolatedSite === 'hes-b' && process.env.YONT_IO_WATCH_B_RECOVERY === '1')),
    'Start the observer before the isolated facility reconnects.'
  )
  test.setTimeout(43 * 60 * 1000)
  await openSharedModule(page, 'Events')
  await eventWindow(page, Date.parse(proof.first_tick) - 3600000, Date.parse(proof.isolated_at) + 4*3600000)
  const offline = eventRows(page, isolatedSite)
  await expect(offline.locator('a.ev-event-link').first()).toBeVisible()
  const previous = await offline
    .locator('a.ev-event-link')
    .evaluateAll((links) => links.map((link) => link.getAttribute('href')))
  const armed = new Date().toISOString()
  const cut = Date.parse(proof.isolated_at)
  const scheduledReturn = cut + 30 * 60 * 1000
  expect(Date.parse(armed)).toBeLessThan(scheduledReturn)
  const observed = new Map<string, { first_seen_utc: string; first_state: string }>()
  for (const count of [1, 2]) {
    const found = await page.waitForFunction(
      ({ previous, count, panel }) => {
        const additions = []
        for (const row of document.querySelectorAll('tr[data-event-site="' + panel + '"]')) {
          const href = row.querySelector('a')?.getAttribute('href')
          if (href && !previous.includes(href)) {
            additions.push({ href, state: row.getAttribute('data-state') || '' })
          }
        }
        return additions.length >= count ? additions : null
      },
      { previous, count, panel: isolatedSite },
      { timeout: 40 * 60 * 1000, polling: 350 }
    )
    const seen = new Date().toISOString()
    expect(Date.parse(seen)).toBeGreaterThanOrEqual(scheduledReturn)
    for (const row of (await found.jsonValue())!) {
      const alarm = new URL(row.href, page.url()).searchParams.get('alarm')!
      if (!observed.has(alarm)) observed.set(alarm, { first_seen_utc: seen, first_state: row.state })
    }
  }
  expect(observed.size).toBe(2)
  const result = []
  for (const [alarm, observation] of observed) {
    const link = 'a[href*="alarm=' + alarm + '"]'
    const row = offline.filter({ has: page.locator(link) })
    await expect(offline.locator(link)).toHaveCount(1)
    await expect(row.getByRole('cell', { name: 'Normal', exact: true })).toBeVisible({ timeout: 90000 })
    await expect(eventRows(page, liveSite).locator(link)).toHaveCount(0)
    result.push({ alarm, ...observation, observed_normal_utc: new Date().toISOString() })
  }
  const response = await page.request.get(eventsFor(isolatedSite))
  expect(response.ok()).toBeTruthy()
  const { events } = await response.json()
  for (const item of result) {
    const event = events.find((e: { alarm_id: string }) => e.alarm_id === item.alarm)
    expect(event.site_id).toBe(isolatedSite)
    expect(event.state).toBe('normal')
    expect(Date.parse(event.opened_at)).toBeGreaterThanOrEqual(cut)
    expect(Date.parse(event.closed_at)).toBeLessThan(scheduledReturn)
  }
  await saveScreen(page, 'events-across-reconnection', {
    isolated_site: isolatedSite,
    armed_utc: armed,
    alarms: result,
  })
})

type SourceRow = {
  site_id: Site
  equipment_id: string
  signal: string
  source: string
  epoch: string
  record_id: string
  revision: number
  source_time: string
  value: number
  unit: string
  quality: string
}
type SourceEdge = {
  alarm_id: string
  kind: 'opened' | 'returned_to_normal'
  source_time: string
  record_id: string
  value_c: number
}
type SourceWindow = {
  site: Site
  equipment: string
  start_utc: string
  end_utc_exclusive: string
  ticks: number
  records: SourceRow[]
  expected_transitions: SourceEdge[]
}
const labels: Record<string, string> = { 'pg-report': 'PostgreSQL', 'opcua-report': 'OPC UA' }
const numeric = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 1 })
const normalized = (row: SourceRow) => (row.unit === 'kW' ? row.value / 1000 : row.value)
const displayValue = (row: SourceRow) =>
  numeric.format(normalized(row)) + ' ' + (row.unit === 'kW' ? 'MW' : row.unit)
const clockLabel = (stamp: string, date: boolean) =>
  new Intl.DateTimeFormat('tr-TR', {
    ...(date ? { dateStyle: 'short' as const } : {}),
    timeStyle: 'medium',
    timeZone: 'UTC',
  }).format(new Date(stamp))
const fullKey = (row: SourceRow) =>
  [row.site_id, row.source, row.epoch, row.record_id, row.revision].join('/')
function nativeWindows(): Record<Site, SourceWindow> {
  const raw = (site: Site) =>
    JSON.parse(gunzipSync(readFileSync(resolve(dirname(config!), proof.captures[site]))).toString('utf8'))
  return { 'hes-a': raw('hes-a'), 'hes-b': raw('hes-b') }
}

async function loadRange(page: Page, signal: string, start: number, end: number) {
  const pending = sites.map((site) =>
    page.waitForResponse(
      (response) => {
        if (
          new URL(response.url()).pathname !== '/sites/' + site + '/api/v1/series/query' ||
          response.request().method() !== 'POST'
        )
          return false
        const q = response.request().postDataJSON()
        return (
          q.site_id === site &&
          q.equipment_id === 'generator-1' &&
          q.signal === signal &&
          q.projection === 'chart' &&
          Date.parse(q.start) === start &&
          Date.parse(q.end) === end
        )
      },
      { timeout: 15000 }
    )
  )
  const [responses] = await Promise.all([Promise.all(pending), filters(page, signal, start, end)])
  return Promise.all(
    responses.map(async (response) => {
      expect(response.ok()).toBeTruthy()
      const payload = await response.json()
      expect(payload.truncated).toBeFalsy()
      return payload.samples as Array<
        Pick<SourceRow, 'source' | 'source_time' | 'epoch' | 'record_id' | 'revision' | 'quality'> & {
          normalized_value: number
          normalized_unit: string
          withdrawn: boolean
        }
      >
    })
  )
}

async function chartReadings(page: Page, site: Site, rows: SourceRow[]) {
  const graph = sitePanel(page, site).getByRole('group', { name: /UTC/ })
  const times = [...new Set(rows.map((row) => Date.parse(row.source_time)))].sort((a, b) => a - b)
  const points = await graph
    .locator('svg path')
    .evaluateAll((paths) => paths.map((p) => (p.getAttribute('d')?.match(/[ML]/g) || []).length))
  expect(points).toEqual(Array(new Set(rows.map((r) => r.source)).size).fill(times.length))
  // Exercise the chart's public keyboard controls and read each rendered tooltip.
  const displayed = await graph.evaluate(async (element, count) => {
    const chart = element.closest('.chart')!
    const press = (key: string) =>
      element.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
    element.focus({ preventScroll: true })
    press('Escape')
    await Promise.resolve()
    const result = []
    for (let i = 0; i < count; i++) {
      press('ArrowRight')
      await Promise.resolve()
      const tip = chart.querySelector('.chart-focus')!
      result.push([
        tip.firstChild?.textContent?.trim(),
        ...Array.from(tip.querySelectorAll('span'), (span) => span.textContent!.trim()).sort(),
      ])
    }
    press('Escape')
    return result
  }, times.length)
  expect(displayed).toEqual(
    times.map((time) => [
      clockLabel(new Date(time).toISOString(), false) + ' UTC',
      ...rows
        .filter((r) => Date.parse(r.source_time) === time)
        .map((r) => labels[r.source] + ' ' + displayValue(r) + ' · İyi')
        .sort(),
    ])
  )
}

for (const module of ['Trend', 'Dataport']) {
  test(
    module + ' contains the complete recovered interval under the two original plants',
    async ({ page }) => {
      test.skip(proof.phase !== 'recovered', 'Run after native source capture and central recovery.')
      test.setTimeout(360000)
      const native = nativeWindows()
      expect(native['hes-a'].start_utc).toBe(native['hes-b'].start_utc)
      expect(native['hes-a'].end_utc_exclusive).toBe(native['hes-b'].end_utc_exclusive)
      const begin = Date.parse(native['hes-b'].start_utc),
        stop = Date.parse(native['hes-b'].end_utc_exclusive)
      const seen: Record<Site, Set<string>> = { 'hes-a': new Set(), 'hes-b': new Set() }
      const counts: Record<string, number> = {}
      let queries = 0
      await openSharedModule(page, module)
      for (const signal of ['active_power', 'bearing_temperature']) {
        const power = signal === 'active_power'
        // Bound each time slice to what the actual common module displays (two power sources).
        const length = (5000 * (module === 'Trend' ? 80 : 8)) / (power ? 2 : 1)
        const captureAt = Date.parse(
          native[isolatedSite].expected_transitions.find((e) => e.kind === 'opened')!.source_time
        )
        for (let start = begin; start < stop; start += length) {
          const end = Math.min(stop, start + length)
          const responses = await loadRange(page, signal, start, end)
          queries++
          for (const [index, site] of sites.entries()) {
            const expected = native[site].records
              .filter(
                (r) =>
                  r.signal === signal && Date.parse(r.source_time) >= start && Date.parse(r.source_time) < end
              )
              .sort(
                (a, b) =>
                  Date.parse(b.source_time) - Date.parse(a.source_time) || a.source.localeCompare(b.source)
              )
            const actual = responses[index]
            expect(actual).toHaveLength(expected.length)
            for (const [i, r] of actual.entries()) {
              const row = expected[i]
              expect([row.site_id, row.equipment_id]).toEqual([site, 'generator-1'])
              expect([
                r.source,
                r.epoch,
                r.record_id,
                r.revision,
                Date.parse(r.source_time),
                r.quality,
                r.withdrawn,
              ]).toEqual([
                row.source,
                row.epoch,
                row.record_id,
                row.revision,
                Date.parse(row.source_time),
                row.quality,
                false,
              ])
              expect(r.normalized_unit).toBe(power ? 'MW' : '°C')
              expect(r.normalized_value).toBeCloseTo(normalized(row), 8)
              expect(seen[site].has(fullKey(row))).toBeFalsy()
              seen[site].add(fullKey(row))
            }
            const panel = sitePanel(page, site)
            await expect(
              panel.getByRole('heading', { name: site === 'hes-a' ? 'HES A' : 'HES B', exact: true })
            ).toBeVisible()
            await expect(
              panel.getByRole('heading', {
                name: power ? 'Jeneratör 1 · Aktif güç' : 'Jeneratör 1 · Yatak sıcaklığı',
              })
            ).toBeVisible()
            await expect(panel.locator('time')).toHaveAttribute('datetime', actual[0].source_time)
            await expect(panel.locator('.last-reading strong')).toHaveText(displayValue(expected[0]))
            if (module === 'Trend') await chartReadings(page, site, expected)
            else {
              const cells = await panel
                .locator('tbody tr')
                .evaluateAll((rows) =>
                  rows.map((row) =>
                    Array.from(row.querySelectorAll('td'), (cell) => cell.textContent!.trim())
                  )
                )
              expect(cells).toEqual(
                expected.map((r) => [
                  clockLabel(r.source_time, true),
                  labels[r.source],
                  displayValue(r),
                  'İyi',
                ])
              )
            }
            counts[site + '/' + signal] = (counts[site + '/' + signal] || 0) + expected.length
          }
          if (!power && start <= captureAt && captureAt < end)
            await saveScreen(page, 'restored-' + module.toLowerCase() + '-alarm-interval', {
              start: new Date(start),
              end: new Date(end),
            })
        }
      }
      const identities: Record<string, string> = {}
      for (const site of sites) {
        const expected = native[site].records.map(fullKey).sort()
        expect([...seen[site]].sort()).toEqual(expected)
        identities[site] = createHash('sha256').update(expected.join('\n')).digest('hex')
      }
      await saveScreen(page, 'restored-' + module.toLowerCase(), {
        queries,
        displayed: counts,
        unique_identity_sha256: identities,
      })
    }
  )
}

test('both facilities advance again on the live portal after recovery', async ({ page }) => {
  test.skip(proof.phase !== 'recovered', 'Run with both facility connections restored.')
  test.setTimeout(85000)
  await openSharedModule(page, 'Trend')
  for (const module of ['Trend', 'Dataport']) {
    if (module === 'Dataport') {
      await (await menuLink(page,module)).click()
      await page.getByRole('link', { name:'Canlı tesis ölçümleri' }).click()
    }
    const samples = await checkAdvance(page, sites)
    await saveScreen(page, 'live-again-' + module.toLowerCase(), samples)
  }
})

test('Events contains each buffered alarm once with its original source time and site', async ({ page }) => {
  test.skip(proof.phase !== 'recovered', 'Run after recovery.')
  const native = nativeWindows()
  await openSharedModule(page, 'Events')
  const result = []
  for (const site of sites) {
    const { expected_transitions: edges, start_utc, end_utc_exclusive } = native[site]
    const response = await page.request.get('/sites/' + site + '/api/v1/events?site_id=' + site)
    expect(response.ok()).toBeTruthy()
    const { events } = await response.json()
    await eventWindow(page, Math.min(...events.map((e: {opened_at:string}) => Date.parse(e.opened_at))) - 60000, Date.now() + 60000)
    const ids = await eventIds(page, site)
    expect(ids.slice().sort()).toEqual(events.map((e: { alarm_id: string }) => e.alarm_id).sort())
    expect(new Set(ids).size).toBe(ids.length)
    const bounded = events.filter(
      (e: { opened_at: string }) =>
        Date.parse(e.opened_at) >= Date.parse(start_utc) &&
        Date.parse(e.opened_at) < Date.parse(end_utc_exclusive)
    )
    const openings = edges.filter((e) => e.kind === 'opened')
    expect(bounded.map((e: { alarm_id: string }) => e.alarm_id).sort()).toEqual(
      openings.map((e) => e.alarm_id).sort()
    )
    for (const open of openings) {
      const returned = edges.find((e) => e.kind === 'returned_to_normal' && e.alarm_id === open.alarm_id)!
      const event = bounded.find((e: { alarm_id: string }) => e.alarm_id === open.alarm_id)
      expect([
        event.site_id,
        event.equipment_id,
        event.state,
        Date.parse(event.opened_at),
        Date.parse(event.closed_at),
      ]).toEqual([
        site,
        native[site].equipment,
        'normal',
        Date.parse(open.source_time),
        Date.parse(returned.source_time),
      ])
      await eventWindow(page, Date.parse(open.source_time) - 60000, Date.parse(returned.source_time) + 60000)
      const selector = 'a[href*="alarm=' + open.alarm_id + '"]'
      const link = eventRows(page, site).locator(selector)
      const other = sites.find((s) => s !== site)!
      await expect(eventRows(page, other).locator(selector)).toHaveCount(0)
      await expect(link).toHaveCount(1)
      const row = eventRows(page, site).filter({has: page.locator(selector)})
      await expect(row.getByRole('link',{name:'Yatak sıcaklığı'})).toBeVisible()
      await expect(row).toHaveAttribute('data-equipment',native[site].equipment)
      await expect(row).toHaveAttribute('data-state','normal')
      expect(Date.parse((await row.getAttribute('data-opened-at'))!)).toBe(Date.parse(open.source_time))
      await link.click()
      await expect(page.locator('dl code').first()).toHaveText(open.alarm_id)
      await page.getByText('Kaynak kanıtını göster', { exact: true }).click()
      const evidence = JSON.parse(await page.locator('details pre').innerText())
      expect([evidence.record_id, Number(evidence.value), evidence.epoch]).toEqual([
        open.record_id,
        open.value_c,
        'normal-' + site.slice(-1) + '-thermal-v1',
      ])
      const root = '/sites/' + site + '/api/v1/events/streams/' + native[site].equipment
      const checkpoint = await (await page.request.get(root + '/checkpoint?site_id=' + site)).json()
      const known = proof.facilities[site].transitions.filter(
        (e: { alarm_id: string }) => e.alarm_id === open.alarm_id
      )
      const changes = await page.request.get(root + '/changes', {
        params: {
          site_id: site,
          generation: checkpoint.generation,
          after: known[0].seq - 1,
          through: known[1].seq,
        },
      })
      expect(changes.ok()).toBeTruthy()
      const entries = (await changes.json()).changes.filter(
        (e: { alarm_id: string }) => e.alarm_id === open.alarm_id
      )
      expect(
        entries.map((e: { kind: string; payload: { source_time: string } }) => [
          e.kind,
          Date.parse(e.payload.source_time),
        ])
      ).toEqual([
        ['opened', Date.parse(open.source_time)],
        ['returned_to_normal', Date.parse(returned.source_time)],
      ])
      if (known[0].seq > checkpoint.seq - 40) {
        const log = page.getByLabel('Geçiş günlüğü').getByRole('row').filter({ hasText: open.alarm_id })
        await expect(log.filter({ hasText: 'Alarm açıldı' })).toHaveCount(1)
        await expect(log.filter({ hasText: 'Normal duruma döndü' })).toHaveCount(1)
      }
      result.push({
        site,
        alarm_id: open.alarm_id,
        opened_utc: open.source_time,
        normal_utc: returned.source_time,
        foreign_panel_matches: 0,
      })
      await (await menuLink(page,'Events')).click()
    }
  }
  await expect(page.getByRole('table',{name:'Alarm açılışları'})).toBeVisible()
  await saveScreen(page, 'restored-events', result)
})
