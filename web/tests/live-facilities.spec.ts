import { eventRows, eventWindow, menuLink } from './shared-facilities'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { mkdir, writeFile } from 'node:fs/promises'
import { expect, test, type Page } from '@playwright/test'
import { checkAdvance, openSharedModule as openModule, saveScreen as save, sitePanel as panel } from './shared-facilities'

type Edge = { alarm_id: string; seq: number; source_time: string; record_id: string; value_c: number }
type Facility = { site: string; equipment: string; start_utc: string; end_utc_exclusive: string; expected_ticks: number;
  streams: Record<string, { source_and_historian_sha256: string }>; power_epoch: string; thermal_epoch: string; live_alarm: Edge[] }
type Row = { site_id: string; equipment_id: string; source: string; signal: string; epoch: string; source_time: string;
  value: number; unit: string; normalized_value: number; normalized_unit: string; quality: string }
const input = process.env.YONT_IO_DUAL_LIVE_PROOF
const facilities: Facility[] = input ? JSON.parse(readFileSync(input, 'utf8')).facilities : []
test.skip(!input || !process.env.YONT_IO_PILOT_PASSWORD, 'Supply a measured two-site window and an operator account.')
const n = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 1 })
const utc = (s: string, date = true) => new Intl.DateTimeFormat('tr-TR', {
  ...(date ? { dateStyle: 'short' as const } : {}), timeStyle: 'medium', timeZone: 'UTC',
}).format(new Date(s))
const value = (r: Row) => n.format(r.normalized_value) + ' ' + r.normalized_unit
const sourceName = (s: string) => s === 'pg-report' ? 'PostgreSQL' : 'OPC UA'

async function sourceRows(page: Page, f: Facility, signal: string) {
  const resp = await page.request.post('/sites/' + f.site + '/api/v1/series/query', { data: {
    site_id: f.site, equipment_id: f.equipment, signal, start: f.start_utc, end: f.end_utc_exclusive, order: 'desc'
  } })
  expect(resp.ok()).toBeTruthy()
  const rows: Row[] = (await resp.json()).samples
  const power = signal === 'active_power'
  const sources = power ? ['pg-report', 'opcua-report'] : ['pg-report']
  expect(rows).toHaveLength(f.expected_ticks * sources.length)
  for (const source of sources) {
    const batch = rows.filter(r => r.source === source).reverse()
    expect(batch).toHaveLength(f.expected_ticks)
    for (const row of batch) {
      expect([row.site_id, row.equipment_id, row.signal, row.epoch, row.quality]).toEqual(
        [f.site, f.equipment, signal, power ? f.power_epoch : f.thermal_epoch, 'good'])
      expect(row.normalized_unit).toBe(power ? 'MW' : '°C')
      expect(row.normalized_value).toBeCloseTo(source === 'opcua-report' ? row.value / 1000 : row.value, 7)
    }
    const raw = batch.map(r => Date.parse(r.source_time) / 1000 + ',' + r.value.toFixed(5)).join('\n')
    expect(createHash('sha256').update(raw).digest('hex')).toBe(f.streams[source + '/' + batch[0].unit].source_and_historian_sha256)
  }
  return rows
}

for (const module of ['Trend', 'Dataport']) {
  test(module + ' refreshes both plants and matches their native power and temperature', async ({ page }) => {
    test.setTimeout(90000)
    await openModule(page, module)
    const advance = await checkAdvance(page, facilities.map(f => f.site))
    const metrics: Record<string, number> = {}
    for (const signal of ['active_power', 'bearing_temperature']) {
      await page.getByLabel('Sinyal', { exact: true }).selectOption(signal)
      for (const [label, iso] of [['Başlangıç (UTC)', facilities[0].start_utc], ['Bitiş (UTC)', facilities[0].end_utc_exclusive]]) {
        await page.getByLabel(label, { exact: true }).fill(new Date(iso).toISOString().slice(0, 19))
      }
      await page.getByRole('button', { name: 'Sorgula' }).click()
      for (const f of facilities) {
        const box = panel(page, f.site)
        const rows = await sourceRows(page, f, signal)
        await expect(box.getByRole('heading', { name: f.site === 'hes-a' ? 'HES A' : 'HES B', exact: true })).toBeVisible()
        await expect(box.locator('time')).toHaveAttribute('datetime', rows[0].source_time)
        await expect(box.locator('.last-reading strong')).toHaveText(value(rows[0]))
        if (module === 'Dataport') {
          const records = box.locator('tbody tr')
          await expect(records).toHaveCount(8)
          for (const [index, row] of rows.slice(0, 8).entries()) {
            await expect(records.nth(index).getByRole('cell')).toHaveText([utc(row.source_time), sourceName(row.source), value(row), 'İyi'])
          }
          metrics[f.site + '/' + signal] = 8
        } else {
          const graph = box.getByRole('group', { name: /UTC/ })
          await expect(graph.locator('svg path')).toHaveCount(signal === 'active_power' ? 2 : 1)
          await graph.press('Escape')
          for (const ts of [...new Set(rows.map(r => r.source_time))].reverse()) {
            await graph.press('ArrowRight')
            const cursor = box.locator('.chart-focus')
            await expect(cursor).toContainText(utc(ts, false) + ' UTC')
            for (const row of rows.filter(r => r.source_time === ts)) {
              await expect(cursor).toContainText(sourceName(row.source) + ' ' + value(row) + ' · İyi')
            }
          }
          metrics[f.site + '/' + signal] = rows.length
        }
      }
      await save(page, module.toLowerCase() + '-' + signal, { advance, points_displayed: metrics })
    }
  })
}

test('Events shows each new alarm and its two native transitions in the correct plant', async ({ page }) => {
  await openModule(page, 'Events')
  const checked = []
  for (const f of facilities) {
    const [open, close] = f.live_alarm
    await eventWindow(page, Date.parse(open.source_time) - 60000, Date.parse(close.source_time) + 60000)
    const link = 'a[href*="alarm=' + open.alarm_id + '"]'
    const row = eventRows(page, f.site).filter({ has: page.locator(link) })
    await expect(row.getByRole('link',{name:'Yatak sıcaklığı'})).toBeVisible()
    await expect(row).toHaveAttribute('data-equipment', f.equipment)
    await expect(row).toHaveAttribute('data-state', 'normal')
    expect(Date.parse((await row.getAttribute('data-opened-at'))!)).toBe(Date.parse(open.source_time))
    await expect(row.locator(link)).toHaveAttribute('href', '/events?site=' + f.site + '&equipment=' + f.equipment + '&alarm=' + open.alarm_id)
    for (const other of facilities.filter(g => g.site !== f.site)) await expect(eventRows(page, other.site).locator(link)).toHaveCount(0)
    const response = await page.request.get('/sites/' + f.site + '/api/v1/events?site_id=' + f.site)
    expect(response.ok()).toBeTruthy()
    const { events } = await response.json()
    const event = events.find((e: { alarm_id: string }) => e.alarm_id === open.alarm_id)
    expect(event.site_id).toBe(f.site)
    expect(event.evidence.epoch).toBe(f.thermal_epoch)
    expect(Date.parse(event.closed_at)).toBe(Date.parse(close.source_time))
    await row.locator(link).click()
    await expect(page.locator('dl code').first()).toHaveText(open.alarm_id)
    await page.getByText('Kaynak kanıtını göster', { exact: true }).click()
    const evidence = JSON.parse(await page.locator('details pre').innerText())
    expect([evidence.epoch, evidence.record_id, Number(evidence.value)]).toEqual([f.thermal_epoch, open.record_id, open.value_c])
    const stream = '/sites/' + f.site + '/api/v1/events/streams/' + f.equipment
    const checkpoint = await page.request.get(stream + '/checkpoint?site_id=' + f.site)
    expect(checkpoint.ok()).toBeTruthy()
    const { seq, generation } = await checkpoint.json()
    const changes = await page.request.get(stream + '/changes', {params: {
      site_id: f.site, generation, after: open.seq - 1, through: close.seq
    }})
    expect(changes.ok()).toBeTruthy()
    const history = (await changes.json()).changes.filter((change: {alarm_id: string}) => change.alarm_id === open.alarm_id)
    expect(history.map((change: {kind: string}) => change.kind)).toEqual(['opened', 'returned_to_normal'])
    if (open.seq > seq - 40) {
      const log = page.getByLabel('Geçiş günlüğü').getByRole('row').filter({ hasText: open.alarm_id })
      await expect(log.filter({hasText: 'Alarm açıldı'})).toHaveCount(1)
      await expect(log.filter({hasText: 'Normal duruma döndü'})).toHaveCount(1)
    }
    checked.push({ site: f.site, alarm_id: open.alarm_id, opened_utc: open.source_time, returned_utc: close.source_time, foreign_panel_matches: 0 })
    await (await menuLink(page,'Events')).click()
  }
  await expect(panel(page, 'hes-b').locator('tbody')).toBeVisible()
  await save(page, 'events', checked)
})

test('Events updates from open to normal in both panels during a live thermal cycle', async ({ page }) => {
  test.skip(process.env.YONT_IO_WATCH_NEXT_ALARM !== '1', 'Observe a full scheduled cycle when requested.')
  test.setTimeout(17 * 60 * 1000)
  await openModule(page, 'Events')
  const dir = process.env.YONT_IO_E2E_CAPTURE
  for (const f of facilities) await expect(eventRows(page, f.site).locator('a.ev-event-link').first()).toBeVisible()
  if (dir) {
    await mkdir(dir, { recursive: true })
    await writeFile(dir + '/observer-ready', new Date().toISOString())
  }
  const observed = await Promise.all(facilities.map(async f => {
    const box = eventRows(page, f.site)
    await expect(box.locator('a.ev-event-link').first()).toBeVisible()
    const previous = await box.locator('a.ev-event-link').evaluateAll(links => links.map(link => link.getAttribute('href')))
    const handle = await page.waitForFunction(({ id, previous }) => {
      for (const row of document.querySelectorAll('tr[data-event-site="' + id + '"]')) {
        const href = row.querySelector('a')?.getAttribute('href')
        if (href && !previous.includes(href) && row.getAttribute('data-state') === 'open') return href
      }
      return null
    }, { id: f.site, previous }, { timeout: 16 * 60 * 1000, polling: 500 })
    const href = (await handle.jsonValue())!
    const alarm = new URL(href, page.url()).searchParams.get('alarm')!
    const opened = new Date().toISOString()
    const selector = 'a[href*="alarm=' + alarm + '"]'
    const other = facilities.find(other => other.site !== f.site)!
    await expect(eventRows(page, other.site).locator(selector)).toHaveCount(0)
    await save(page, 'events-live-open-' + f.site, { site: f.site, alarm, opened })
    const row = box.filter({ has: page.locator(selector) })
    await expect(row).toHaveAttribute('data-state','normal', {timeout: 60000})
    const closed = new Date().toISOString()
    const response = await page.request.get('/sites/' + f.site + '/api/v1/events?site_id=' + f.site)
    expect(response.ok()).toBeTruthy()
    const { events } = await response.json()
    const native = events.find((event: { alarm_id: string }) => event.alarm_id === alarm)
    expect([native.evidence.epoch, native.site_id, native.equipment_id, native.state]).toEqual([f.thermal_epoch, f.site, f.equipment, 'normal'])
    expect(Date.parse(native.closed_at)).toBeGreaterThan(Date.parse(native.opened_at))
    await expect(eventRows(page, other.site).locator(selector)).toHaveCount(0)
    return { site: f.site, alarm, source_opened_utc: native.opened_at, source_closed_utc: native.closed_at,
      screen_opened_utc: opened, screen_closed_utc: closed, source_record: native.evidence.record_id, foreign_panel_matches: 0 }
  }))
  expect(observed[0].alarm).not.toEqual(observed[1].alarm)
  await save(page, 'events-live-cycle', observed)
})
