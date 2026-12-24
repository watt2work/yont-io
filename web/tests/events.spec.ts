import { expect, test, type Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const isolated = process.env.YONT_IO_E2E_EVENTS_ISOLATED === '1'
test.skip(
  !isolated,
  'Uses a dedicated, writable Events fixture with two source tags and at least eleven openings.',
)
const fromTab = (page: Page, name: string) =>
  page.getByRole('navigation', { name: 'Events tabs' }).getByRole('button', { name, exact: true })
const occurrence = (page: Page) =>
  page
    .locator('tr[data-alarm]')
    .filter({ has: page.getByRole('link', { name: 'Generator load excursion' }) })
    .first()
const currentRule = (page: Page) => page.getByRole('searchbox', { name: 'Find in event records' })
const capture = process.env.YONT_IO_E2E_CAPTURE
test.beforeEach(async ({ page }) => {
  const login = await page.request.post('/api/v1/session/login', {
    data: { username: 'operator', password: process.env.YONT_IO_PILOT_PASSWORD },
  })
  expect(login.ok()).toBeTruthy()
  await page.goto('/events?lang=en')
  await expect(fromTab(page, 'Events')).toHaveAttribute('aria-current', 'page')
  await page.getByRole('combobox', { name: 'Time preset', exact: true }).selectOption('7d')
  await expect(occurrence(page)).toBeVisible()
})

test('operator filters, pages, acknowledges, annotates, exports, pivots and schedules', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await expect(page).toHaveTitle(/yont.io/)
  await expect(page.locator('vite-error-overlay')).toHaveCount(0)
  const live = page.getByRole('button', { name: 'Live', exact: true })
  await live.click()
  await expect(live).toHaveAttribute('aria-pressed', 'false')
  await page.getByLabel('Rows per page').selectOption('10')
  await expect(page.locator('tr[data-alarm]')).toHaveCount(10)
  const first = await page.locator('tr[data-alarm]').first().getAttribute('data-alarm')
  await page.getByRole('button', { name: 'Next page', exact: true }).click()
  await expect(page.locator('tr[data-alarm]').first()).not.toHaveAttribute('data-alarm', first!)
  await page.getByRole('button', { name: 'Previous page', exact: true }).click()
  await expect(page.locator('tr[data-alarm]').first()).toHaveAttribute('data-alarm', first!)
  await page.getByRole('button', { name: 'Columns', exact: true }).click()
  await page.getByRole('checkbox', { name: 'Annotation-Reason' }).check()
  await page.getByRole('checkbox', { name: 'Ack after' }).check()
  await expect(page.getByRole('columnheader', { name: 'Ack after' })).toBeVisible()
  await page.getByRole('checkbox', { name: 'Ack after' }).uncheck()
  await expect(page.getByRole('columnheader', { name: 'Ack after' })).toHaveCount(0)
  await page.keyboard.press('Escape')
  await page.getByLabel('Group by').selectOption('severity')
  await expect(page.locator('tr.ev-group').first()).toBeVisible()
  await page.getByLabel('Group by').selectOption('')
  await page.getByRole('button', { name: 'Hide categories' }).click()
  await expect(page.getByRole('navigation', { name: 'Categories' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Show categories' }).click()
  await expect(page.getByRole('navigation', { name: 'Categories' })).toBeVisible()
  await currentRule(page).fill('Generator load excursion')
  await currentRule(page).press('Enter')
  const r = occurrence(page),
    aid = await r.getAttribute('data-alarm')
  await r.getByRole('button', { name: /^Favorite/ }).click()
  await expect(r.getByRole('button', { name: /^Favorite/ })).toHaveAttribute('aria-pressed', 'true')
  let releaseAck!: () => void
  const release = new Promise<void>((resolve) => (releaseAck = resolve))
  await page.route('**/events/*/actions', async (route) => {
    if (route.request().postDataJSON().action === 'acknowledge') await release
    await route.continue()
  })
  await r.getByRole('button', { name: /^Acknowledge/ }).click()
  try {
    await expect(r.getByRole('button', { name: /^Comment/ })).toBeDisabled()
  } finally {
    releaseAck()
  }
  await expect(r.getByRole('button', { name: /^Acknowledge/ })).toBeDisabled()
  await r.getByRole('button', { name: /^Comment/ }).click()
  await page.getByRole('dialog').getByRole('textbox').fill('Inspected the operating log')
  await page.getByRole('button', { name: 'Save comment' }).click()
  await expect(r).toContainText('Inspected the operating log')
  await r.getByRole('button', { name: /^Alarm history/ }).click()
  const modal = page.getByRole('dialog')
  await modal.getByRole('button', { name: /Last 24 hours/ }).click()
  await expect(modal.locator('tbody tr').first()).toContainText(/Open|\d/)
  await expect(modal.getByText('Currently open', { exact: true })).toBeVisible()
  if (capture) await page.screenshot({ path: capture + '/history.png', animations: 'disabled' })
  await page.keyboard.press('Escape')
  await fromTab(page, 'Summary table').click()
  await expect(page.locator('.ev-secondary tfoot')).toContainText(/Total\s*\d+/)
  await page.getByRole('combobox', { name: 'Rows', exact: true }).selectOption('unit')
  await expect(page.locator('.ev-secondary tbody')).toContainText('Jeneratör 1')
  await fromTab(page, 'Export').click()
  const downloading = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download CSV' }).click()
  const file = await downloading
  expect(await readFile((await file.path())!, 'utf8')).toContain('Inspected the operating log')
  await fromTab(page, 'Scheduled reports').click()
  await page.getByLabel('Report name').fill('Shift Events QA')
  await page.getByLabel('Recipient email').fill('watch@yont-io.test')
  await page.getByLabel('Frequency').selectOption('hourly')
  await page.getByRole('button', { name: 'Schedule report', exact: true }).click()
  const plan = page.locator('.ev-secondary tbody tr').filter({ hasText: 'Shift Events QA' }).first()
  await expect(plan).toContainText('Generator load excursion')
  await plan.getByRole('button', { name: 'Pause' }).click()
  await expect(plan.getByRole('button', { name: 'Resume' })).toBeVisible()
  await fromTab(page, 'Watch log').click()
  await expect(page.locator('.ev-secondary tbody')).toContainText(aid!)
  await expect(page.locator('.ev-secondary tbody')).toContainText('Inspected the operating log')
  await page.getByRole('combobox', { name: 'Time preset', exact: true }).selectOption('yesterday')
  await expect(page.locator('.ev-secondary tbody')).not.toContainText('Inspected the operating log')
  expect(errors).toEqual([])
})

test('analysis transfers the selected source tags and period to all three workspaces', async ({ page }) => {
  for (const name of ['Dataport', 'Explorer', 'Trend']) {
    await page.goto('/events?lang=en')
    await occurrence(page)
      .getByRole('button', { name: /^Event analysis/ })
      .click()
    const dialog = page.getByRole('dialog')
    await expect(dialog.getByRole('checkbox', { checked: true })).toHaveCount(2)
    await expect(dialog).toContainText(/\d+ previous occurrences/)
    if (capture && name === 'Dataport')
      await page.screenshot({ path: capture + '/analysis.png', animations: 'disabled' })
    const queries: string[] = []
    page.on('request', (req) => {
      if (
        req.url().includes('/series/query') &&
        req.method() === 'POST' &&
        req.postDataJSON()?.projection === 'chart'
      ) {
        const q = req.postDataJSON()
        if (q.signal === 'active_power' && q.start && q.end) queries.push(q.source)
      }
    })
    if (name === 'Explorer')
      await dialog.getByRole('checkbox', { name: 'active_power / opcua-report' }).uncheck()
    await dialog.getByRole('button', { name, exact: true }).click()
    await expect(page).toHaveURL(new RegExp('/' + name.toLowerCase() + '\\?'))
    if (name === 'Dataport') {
      await expect(page.locator('.dp-chosen button')).toHaveCount(2)
      await expect(page.locator('.dp-chosen')).toContainText('opcua-report')
      await expect(page.locator('.dp-chosen')).toContainText('pg-report')
    } else if (name === 'Explorer') {
      await expect(page.locator('.exp-grid tbody tr')).toHaveCount(1)
      await expect(page.locator('.exp-grid tbody')).toContainText('PG-P-01')
    } else {
      await expect.poll(() => [...new Set(queries)].sort()).toEqual(['opcua-report', 'pg-report'])
      await expect(page.locator('.tw-workbench, .tw-shell, .trend-workbench').first()).toBeVisible()
    }
  }
})

test('live recurring openings signal once, retained watches and mobile controls work', async ({ page }) => {
  const sourceKey = process.env.YONT_IO_E2E_EVENTS_SOURCE_FILE
  test.skip(!sourceKey, 'Requires the isolated ingestion fixture.')
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.evaluate(() => {
    const original = HTMLMediaElement.prototype.play
    ;(window as unknown as { tones: number }).tones = 0
    HTMLMediaElement.prototype.play = function (...args) {
      ;(window as unknown as { tones: number }).tones++
      return original.apply(this, args)
    }
  })
  const sounds = page.getByRole('button', { name: 'Alert sound' })
  await sounds.click()
  await page.getByLabel('Play alerts on this device').check()
  await page.getByRole('button', { name: 'Wood taps' }).click()
  await page.getByLabel('Sound for critical alarms').uncheck()
  await page.getByRole('button', { name: 'Preview', exact: true }).click()
  const tones = () => page.evaluate(() => (window as unknown as { tones: number }).tones)
  await expect.poll(tones).toBe(1)
  await page.keyboard.press('Escape')
  const r = occurrence(page)
  await r.getByRole('button', { name: /^Sound on recurrence/ }).click()
  await expect(r.getByRole('button', { name: /^Sound on recurrence/ })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  const previous = await r.getAttribute('data-alarm')
  const token = (await readFile(sourceKey!, 'utf8')).trim()
  const at = Date.now()
  for (const [i, value] of [47, 59].entries()) {
    const res = await page.request.post('/api/v1/ingest/measurements', {
      headers: { 'X-YONT-IO-Proxy-Token': token, 'X-YONT-IO-Client-CN': 'hes-a.pg-report' },
      data: {
        live_demo_tick: true,
        records: [
          {
            site_id: 'hes-a',
            equipment_id: 'generator-1',
            source: 'pg-report',
            signal: 'active_power',
            epoch: 'events-qa-live',
            record_id: String(at + i),
            revision: 1,
            unit: 'MW',
            quality: 'good',
            value,
            source_time: new Date(at + i).toISOString(),
          },
        ],
      },
    })
    expect(res.ok()).toBeTruthy()
  }
  await expect(r).not.toHaveAttribute('data-alarm', previous!)
  await expect(r).toHaveClass(/ev-flash/)
  await expect.poll(tones).toBe(2)
  await page.waitForResponse((response) => response.url().endsWith('/console/pulse') && response.ok())
  expect(await tones()).toBe(2)
  if (capture) await page.screenshot({ path: capture + '/events-desktop.png', animations: 'disabled' })
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(sounds).toBeVisible()
  await page.getByRole('button', { name: 'Hide categories' }).click()
  await sounds.click()
  await expect(page.getByRole('button', { name: 'Reset to default' })).toBeVisible()
  await page.getByRole('button', { name: 'Reset to default' }).click()
  await expect(page.getByLabel('Sound for critical alarms')).toBeChecked()
  await page.keyboard.press('Escape')
  if (capture) {
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.screenshot({ path: capture + '/events-mobile.png', animations: 'disabled' })
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  expect(errors).toEqual([])
})

test('event filters and all four audio files work with browser playback disabled by default', async ({page}) => {
  await page.getByRole('radio',{name:'Opening time'}).check()
  await expect(page.getByRole('radio',{name:'Opening time'})).toBeChecked()
  await page.getByRole('radio',{name:'Active interval'}).check()
  await expect(page.getByRole('radio',{name:'Active interval'})).toBeChecked()
  await page.getByRole('button',{name:'Alert sound'}).click()
  await expect(page.getByLabel('Play alerts on this device')).not.toBeChecked()
  const seen:string[]=[]
  page.on('response', response=>{
    if (response.url().includes('/event-audio/') && response.ok()) seen.push(response.url())
  })
  for(const name of ['Water drop','Wood taps','Latch','Ratchet']){
    await page.getByRole('button',{name,exact:true}).click()
    await page.getByRole('button',{name:'Preview',exact:true}).click()
    await expect.poll(()=>new Set(seen).size).toBeGreaterThan(0)
    await expect(page.locator('.ev-sound [role="alert"]')).toHaveCount(0)
  }
  await expect.poll(()=>new Set(seen).size).toBe(4)
  const durations=await page.evaluate(async urls=>{
    const context=new AudioContext()
    try {
      return await Promise.all(urls.map(async url=>{
        const response=await fetch(url)
        return (await context.decodeAudioData(await response.arrayBuffer())).duration
      }))
    } finally { await context.close() }
  },Array.from(new Set(seen)))
  expect(durations.every(duration=>duration>0.25 && duration<1)).toBe(true)
  await expect(page.getByLabel('Play alerts on this device')).not.toBeChecked()
})
