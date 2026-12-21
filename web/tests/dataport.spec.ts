import { randomUUID } from 'node:crypto'
import { mkdir, readFile } from 'node:fs/promises'
import { expect, test, type Locator, type Page } from '@playwright/test'
import ExcelJS from 'exceljs'

const enabled = process.env.YONT_IO_DATAPORT_E2E === '1'
const capture = process.env.YONT_IO_E2E_CAPTURE
test.skip(!enabled, 'Requires a synthetic fleet with hydro and solar/battery historians.')
async function login(page: Page) {
  const response = await page.request.post('/api/v1/session/login', { data: {username:'operator',password:process.env.YONT_IO_PILOT_PASSWORD} })
  expect(response.ok()).toBeTruthy()
  await page.goto('/dataport')
  await expect(page.getByRole('heading',{name:'Search Tags'})).toBeVisible()
}
async function shot(page: Page, name: string) {
  if (!capture) return
  await mkdir(capture, {recursive:true})
  await page.screenshot({path:capture + '/' + name + '.png', animations:'disabled'})
}
async function file(page: Page, section: Locator, name: string) {
  const wait = page.waitForEvent('download')
  await section.getByRole('button',{name,exact:true}).click()
  const download = await wait
  expect(await download.failure()).toBeNull()
  return (await download.path())!
}
test('multi-database tag search, historian modes, chronological preview and exports', async ({page}) => {
  test.setTimeout(90000)
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.message))
  page.on('console', msg => { if (['error','warning'].includes(msg.type())) errors.push(msg.text()) })
  await login(page)
  await expect(page).toHaveTitle(/yont.io/)
  await expect(page).toHaveURL(/\/dataport$/)
  await expect(page.locator('vite-error-overlay')).toHaveCount(0)
  const time = page.locator('.dp-time'), hits = page.locator('.dp-tag-list')
  const result = page.getByRole('region', {name:'Result',exact:true})
  const stats = page.getByRole('region', {name:'Statistics'})
  const preview = page.getByRole('table',{name:'First 25 records'})
  await expect(result).toHaveCount(0)
  await expect(time.getByRole('button',{name:'Fetch data'})).toBeDisabled()
  await expect(hits.getByRole('checkbox').first()).toBeVisible()
  await page.getByRole('button',{name:'More filters'}).click()
  for (const box of await page.locator('.dp-match select').all()) {
    await expect(box.locator('option')).toHaveText(['Contains','Exact match','Starts with','Ends with'])
  }
  await page.getByRole('button',{name:'More filters'}).click()
  const panels = await page.locator('.dp-columns > .panel').evaluateAll(p => p.map(el => el.getBoundingClientRect().top))
  expect(panels[0]).toBe(panels[1])
  await shot(page,'desktop-query')
  const database = page.getByLabel('Database',{exact:true})
  await database.selectOption('demo-hes')
  await page.getByLabel('Tag name',{exact:true}).fill('act?ve_*')
  await page.getByLabel('Tag name match').selectOption('exact')
  await expect(hits.getByRole('checkbox')).toHaveCount(1)
  await hits.getByRole('checkbox').check()
  await database.selectOption('demo-ges')
  await page.getByLabel('Tag name',{exact:true}).fill('state_of_charge')
  await expect(hits.getByRole('checkbox')).toHaveCount(1)
  await hits.getByRole('checkbox').check()
  await expect(time).toContainText('2 tags selected')
  await database.selectOption('')
  await page.getByLabel('Tag name',{exact:true}).fill('')
  await time.getByLabel('Start',{exact:true}).fill('now-15m')
  await time.getByLabel('Retrieval mode').selectOption('raw')
  await expect(time.getByLabel('Interval',{exact:true})).toHaveCount(0)
  await time.getByRole('button',{name:'Fetch data'}).click()
  await expect(result.locator('canvas')).toBeVisible()
  await expect(result.locator('.dp-legend button')).toHaveCount(2)
  await expect(stats.locator('tbody tr')).toHaveCount(2)
  await expect(preview.locator('tbody tr')).toHaveCount(25)
  await result.getByRole('group').press('ArrowRight')
  await expect(result.locator('.dp-cursor-values')).toContainText('UTC')
  await result.getByRole('group').press('Escape')
  const first = await preview.locator('time').first().getAttribute('datetime')
  const preferredCsv = await readFile(await file(page,result,'CSV'),'utf8')
  expect(preferredCsv.split('\r\n')[1]).toContain((await preview.locator('time').first().innerText()).trim())
  await result.getByLabel('Export date format').selectOption('iso')
  const csv = await readFile(await file(page,result,'CSV'),'utf8')
  const lines = csv.trim().split('\r\n')
  expect(lines.length).toBeGreaterThan(26)
  expect(lines[0]).toContain('"Record ID"')
  expect(lines[1]).toContain(new Date(first!).toISOString().replace('.000Z','Z'))
  const book = new ExcelJS.Workbook()
  await book.xlsx.readFile(await file(page,result,'Excel'))
  expect(book.worksheets[0].rowCount).toBe(lines.length)
  expect(typeof book.worksheets[0].getRow(2).getCell(8).value).toBe('number')
  const png = await readFile(await file(page,result,'PNG'))
  expect(png.subarray(1,4).toString()).toBe('PNG')
  expect(png.readUInt32BE(16)).toBeGreaterThan(600)
  const statCsv = (await readFile(await file(page,stats,'CSV'),'utf8')).trim().split('\r\n')
  expect(statCsv).toHaveLength(3)
  expect(statCsv[0]).toContain('Std dev')
  const summary = new ExcelJS.Workbook()
  await summary.xlsx.readFile(await file(page,stats,'Excel'))
  expect(summary.worksheets[0].rowCount).toBe(3)
  const count = (i:number) => Number(summary.worksheets[0].getRow(i).getCell(7).value)
  expect(count(2) + count(3)).toBe(lines.length-1)
  await shot(page,'desktop-result')
  for (const mode of ['interpolated','time_weighted']) {
    await time.getByLabel('Retrieval mode').selectOption(mode)
    await time.getByLabel('Interval',{exact:true}).fill('30s')
    await time.getByRole('button',{name:'Fetch data'}).click()
    await expect(stats.locator('tbody tr').first().locator('td').nth(2)).toHaveText('30')
    await expect(preview.locator('tbody tr')).toHaveCount(25)
  }
  await page.setViewportSize({width:390,height:844})
  await time.getByRole('button',{name:'Absolute'}).click()
  await expect(time.getByRole('textbox',{name:'Start (UTC)',exact:true})).toBeVisible()
  await time.getByLabel('Open Start calendar').click()
  await page.keyboard.press('Escape')
  await time.getByLabel('Open Start calendar').fill('2026-10-17')
  await expect(time.getByRole('textbox',{name:'Start (UTC)',exact:true})).toHaveValue(/17\/10\/2026/)
  await page.evaluate(() => window.scrollTo(0,0))
  await shot(page,'mobile-query')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByRole('switch',{name:'Turkish interface'}).click()
  await expect(page.getByRole('heading',{name:'Tag ara'})).toBeVisible()
  await expect(page.getByRole('heading',{name:'İstatistikler'})).toBeAttached()
  expect(errors).toEqual([])
})

test('a site and equipment link opens with its tag selected', async ({page}) => {
  await login(page)
  await page.goto('/dataport?site=demo-hes&equipment=generator-1&signal=active_power&source=fleet-demo')
  await expect(page.getByLabel('Database',{exact:true})).toHaveValue('demo-hes')
  await expect(page.locator('.dp-tag-list input')).toHaveCount(1)
  await expect(page.getByRole('checkbox',{name:/active_power/})).toBeChecked()
  const time = page.locator('.dp-time')
  await expect(time.getByRole('button',{name:'Fetch data'})).toBeEnabled()
  await time.getByLabel('Start',{exact:true}).fill('now+1h')
  await time.getByRole('button',{name:'Fetch data'}).click()
  await expect(time.getByRole('alert')).toContainText('End must be later')
  await expect(page.getByRole('heading',{name:'Result',exact:true})).toHaveCount(0)
  await time.getByLabel('Start',{exact:true}).fill('now-1d')
  await time.getByLabel('End',{exact:true}).fill('now-23h')
  await time.getByLabel('Retrieval mode').selectOption('raw')
  await time.getByRole('button',{name:'Fetch data'}).click()
  await expect(page.getByRole('region',{name:'Result',exact:true})).toBeVisible()
})

test('saved wildcard and personal date preference survive a new page', async ({page}) => {
  test.skip(process.env.YONT_IO_E2E_WRITE !== '1', 'Writes to the isolated synthetic test account.')
  await login(page)
  const library = '/api/v1/session/dataport'
  const original = (await (await page.request.get(library)).json()).date_format
  const name = 'Dataport QA ' + randomUUID()
  try {
    const time = page.locator('.dp-time')
    await time.getByLabel('My date format').selectOption('MM/DD/YYYY')
    await expect.poll(async () => (await (await page.request.get(library)).json()).date_format).toBe('MM/DD/YYYY')
    await page.getByLabel('Tag name',{exact:true}).fill('active_*')
    await page.getByLabel('Tag name match').selectOption('starts')
    await page.locator('.dp-saved summary').click()
    await page.getByLabel('Search name').fill(name)
    await page.getByLabel('Visibility').selectOption('shared')
    await page.getByRole('button',{name:'Save',exact:true}).click()
    await expect(page.getByText('Search saved.')).toBeVisible()
    await page.reload()
    await expect(time.getByLabel('My date format')).toHaveValue('MM/DD/YYYY')
    await page.locator('.dp-saved summary').click()
    const saved = page.getByLabel('Choose a saved search')
    const option = saved.locator('option').filter({hasText:name})
    await expect(option).toHaveCount(1)
    await saved.selectOption((await option.getAttribute('value'))!)
    await page.getByRole('button',{name:'Apply'}).click()
    await expect(page.getByLabel('Tag name',{exact:true})).toHaveValue('active_*')
    await expect(page.getByLabel('Tag name match')).toHaveValue('starts')
    await time.getByRole('button',{name:'Absolute'}).click()
    await time.getByLabel('Open Start calendar').fill('2026-11-28')
    await expect(time.getByRole('textbox',{name:'Start (UTC)',exact:true})).toHaveValue(/^11\/28\/2026/)
  } finally {
    await page.request.put(library+'/preferences',{data:{date_format:original}})
    const items = (await (await page.request.get(library)).json()).searches
    for (const s of items.filter((s:{name:string}) => s.name === name)) await page.request.delete(library+'/searches/'+s.id)
  }
})

test('library errors identify the operation and request, and retry keeps selected tags', async ({page}) => {
  const library = '**/api/v1/session/dataport'
  await page.route(library, route => route.fulfill({
    status:500, json:{ detail:'Beklenmeyen sunucu hatası.' }, headers:{'X-Request-ID':'qa-library-12345'},
  }), { times:1 })
  await login(page)
  const notice = page.locator('.dataport').getByRole('alert')
  await expect(notice).toContainText('Saved searches and date format could not be loaded.')
  await expect(notice).toContainText('HTTP 500')
  await expect(notice).toContainText('Request ID')
  await expect(notice).toContainText('qa-library-12345')
  const tag = page.locator('.dp-tag-list input').first()
  await tag.check()
  await page.getByRole('switch',{name:'Turkish interface'}).click()
  await expect(notice).toContainText('Kayıtlı aramalar ve tarih biçimi yüklenemedi.')
  await expect(notice).toContainText('İstek kimliği')
  await shot(page,'library-error-tr')
  const retry = page.waitForResponse(response => response.url().endsWith('/api/v1/session/dataport'))
  await notice.getByRole('button',{name:'Yeniden dene'}).click()
  expect((await retry).status()).toBe(200)
  await expect(notice).toHaveCount(0)
  await expect(tag).toBeChecked()
  await expect(page.getByRole('button',{name:'Veri çek'})).toBeEnabled()
  await shot(page,'library-recovered-tr')
})

test('retrying a date format saves the chosen value after a service outage', async ({page}) => {
  test.skip(process.env.YONT_IO_E2E_WRITE !== '1', 'Writes to the isolated synthetic test account.')
  await login(page)
  const library = '/api/v1/session/dataport'
  const original = (await (await page.request.get(library)).json()).date_format
  const value = original === 'DD/MM/YYYY' ? 'YYYY-MM-DD' : 'DD/MM/YYYY'
  const selector = page.getByLabel('My date format')
  await page.route('**' + library + '/preferences', route => route.fulfill({
    status:503, contentType:'text/html', body:'<h1>Service unavailable</h1>',
  }), { times:1 })
  try {
    await selector.selectOption(value)
    const notice = page.locator('.dp-time').getByRole('alert')
    await expect(notice).toContainText('Your date format could not be saved.')
    await expect(notice).toContainText('HTTP 503')
    await expect(notice).toContainText(/unavailable/i)
    await expect(notice).not.toContainText('Request ID')
    const retry = page.waitForRequest(req => req.url().endsWith('/preferences') && req.method() === 'PUT')
    await notice.getByRole('button',{name:'Try again'}).click()
    expect((await retry).postDataJSON()).toEqual({date_format:value})
    await expect(notice).toHaveCount(0)
    await expect(selector).toHaveValue(value)
    await page.reload()
    await expect(selector).toHaveValue(value)
  } finally {
    await page.request.put(library + '/preferences', {data:{date_format:original}})
  }
})

test('tag search retries only the failed facility and distinguishes a lost connection', async ({page}) => {
  let otherFacilityRequests = 0
  page.on('request', req => {
    if (req.url().includes('/sites/') && req.url().endsWith('/dataport/tags') &&
        !req.url().includes('/sites/demo-ges/')) otherFacilityRequests++
  })
  const solar = '**/sites/demo-ges/api/v1/dataport/tags'
  await page.route(solar, route => route.abort('internetdisconnected'), {times:1})
  await page.route(solar, route => route.fulfill({
    status:503, json:{detail:'Veritabanı bağlantısı zamanında alınamadı.'}, headers:{'X-Request-ID':'qa-solar-12345'},
  }), {times:1})
  await login(page)
  const notice = page.locator('.dp-search').getByRole('alert')
  await expect(notice).toContainText('Tags could not be loaded for Konya GES.')
  await expect(notice).toContainText('timed out waiting for a database connection')
  await expect(notice).toContainText('qa-solar-12345')
  const hits = page.locator('.dp-tag-list')
  const selected = hits.getByRole('checkbox').first()
  await selected.check()
  const initialRequests = otherFacilityRequests
  expect(initialRequests).toBeGreaterThan(0)
  await notice.getByRole('button',{name:'Try again'}).click()
  await expect(notice).toContainText('Could not connect to the server.')
  await expect(notice).not.toContainText(/HTTP|qa-solar-12345/)
  await notice.getByRole('button',{name:'Try again'}).click()
  await expect(notice).toHaveCount(0)
  await expect(hits.getByRole('checkbox',{name:/Konya GES/}).first()).toBeVisible()
  await expect(selected).toBeChecked()
  expect(otherFacilityRequests).toBe(initialRequests)
})
