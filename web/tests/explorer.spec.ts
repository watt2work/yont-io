import { execFileSync } from 'node:child_process'
import { mkdir } from 'node:fs/promises'
import { randomUUID } from 'node:crypto'
import ExcelJS from 'exceljs'
import { expect, test, type Page } from '@playwright/test'

const pilot = process.env.YONT_IO_EXPLORER_E2E === '1'
const write = process.env.YONT_IO_EXPLORER_TEST_WRITES === '1'
const capture = process.env.YONT_IO_E2E_CAPTURE
const nav = (p: Page) => p.getByRole('navigation', { name: 'Explorer tabs' })
async function login(page: Page, who: 'operator' | 'engineer') {
  const key = who === 'engineer' ? 'YONT_IO_ENGINEER_PASSWORD' : 'YONT_IO_PILOT_PASSWORD'
  expect(
    (
      await page.request.post('/api/v1/session/login', {
        data: { username: who, password: process.env[key] },
      })
    ).ok(),
  ).toBeTruthy()
}
async function shot(page: Page, name: string) {
  if (capture) {
    await mkdir(capture, { recursive: true })
    await page.screenshot({
      path: capture + '/' + name + '.png',
      animations: 'disabled',
      fullPage: name === 'fleet-overview-tr',
    })
  }
}
test('overview, scoped records, mapping, comparison and real workbooks', async ({ page }) => {
  test.skip(!pilot, 'Requires the local, seeded Explorer QA installation.')
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => {
    if (['error', 'warning'].includes(m.type())) errors.push(m.text())
  })
  await login(page, 'engineer')
  await page.goto('/explorer')
  await expect(page).toHaveTitle('yont.io by watt2work · Your Own Neural Toolkit for Industrial Operations')
  const breadcrumb = page.getByRole('navigation', { name: 'Breadcrumb' })
  await expect(breadcrumb.getByRole('link', { name: 'Home' })).toHaveAttribute('href', '/')
  await expect(breadcrumb.getByText('Explorer', { exact: true })).toHaveAttribute('aria-current', 'page')
  await expect(page.getByRole('main').getByRole('heading', { name: 'Explorer', level: 1 })).toBeVisible()
  await expect(page.getByRole('main').getByRole('heading', { level: 1 })).toHaveCount(1)
  await expect(nav(page).getByRole('button', { name: 'Overview' })).toHaveAttribute('aria-current', 'page')
  await expect(page.getByRole('table', { name: 'Plant inventory' })).toContainText('Grand Total')
  await expect(page.locator('vite-error-overlay')).toHaveCount(0)
  await page.getByRole('button', { name: 'Collapse all' }).click()
  await expect(page.locator('tr[data-level=unit]')).toHaveCount(0)
  await page.getByRole('button', { name: 'Expand all' }).click()
  await expect(page.locator('tr[data-level=unit]')).toHaveCount(1)
  await shot(page, 'overview')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export to Excel' }).click()
  const overview = new ExcelJS.Workbook()
  await overview.xlsx.readFile((await (await download).path())!)
  const inventory = overview.worksheets[0]
  expect(inventory.getRow(1).values).toEqual([
    undefined,
    'Technology',
    'Plant',
    'Vendor',
    'Capacity (MW)',
    'Units',
    'Unit',
    'Alarms',
    'Tags',
  ])
  expect(inventory.getRow(4).outlineLevel).toBe(2)
  expect(inventory.lastRow?.getCell(1).text).toBe('Grand Total')
  await page
    .locator('tr[data-level=unit]')
    .getByRole('button', { name: /Tags \(/ })
    .click()
  await expect(page).toHaveURL(/tab=tags/)
  const rows = page.locator('.exp-grid tbody tr')
  expect(await rows.count()).toBeGreaterThanOrEqual(3)
  await page.getByRole('searchbox', { name: 'Global search' }).fill('active_power')
  await expect(rows).toHaveCount(2)
  await page.getByRole('button', { name: 'Column filters' }).click()
  await page.getByRole('searchbox', { name: 'Filter Eng Units' }).fill('kW')
  await expect(rows).toHaveCount(1)
  await page.getByRole('button', { name: 'Details for active_power' }).click()
  await expect(page.getByRole('dialog')).toContainText('opcua-report')
  await page.getByRole('dialog').press('Escape')
  await page.getByRole('searchbox', { name: 'Filter Eng Units' }).fill('')
  await page.getByRole('button', { name: 'Column filters' }).click()
  await page.getByLabel('Select rows on this page').check()
  await page.getByRole('button', { name: 'Compare', exact: true }).click()
  const compare = page.getByRole('dialog')
  const cells = (name: string) =>
    compare.getByRole('rowheader', { name, exact: true }).locator('..').locator('td')
  await expect(cells('Current Value').first().locator('mark')).toHaveText('000')
  await expect(cells('Current Value').last().locator('mark')).toHaveCount(0)
  await compare.getByRole('button', { name: 'Set as baseline' }).click()
  await expect(compare.locator('thead th').nth(1)).toContainText('pg-report')
  const comparisonHeaders = compare.locator('thead th[draggable="true"]')
  await comparisonHeaders.last().dragTo(comparisonHeaders.first())
  await expect(comparisonHeaders.first()).toContainText('opcua-report')
  await comparisonHeaders.last().dragTo(comparisonHeaders.first())
  await expect(comparisonHeaders.first()).toContainText('pg-report')
  await expect(cells('Name').locator('mark')).toHaveCount(0)
  await expect(cells('Eng Units')).toHaveText(['MW', 'kW'])
  await expect(cells('Eng Units').locator('mark')).toHaveText(['M', 'k'])
  await expect(cells('Current Value').first().locator('mark')).toHaveCount(0)
  await expect(cells('Current Value').last().locator('mark')).toHaveText('000')
  await expect(cells('Current Value').last().locator('span')).toHaveText('48')
  const saveCompare = page.waitForEvent('download')
  await compare.getByRole('button', { name: 'Excel', exact: true }).click()
  const book = new ExcelJS.Workbook()
  const downloadCompare = await saveCompare
  await book.xlsx.readFile((await downloadCompare.path())!)
  const field = (sheet: string, name: string) => {
    const ws = book.getWorksheet(sheet)!
    return ws.getRows(2, ws.rowCount - 1)!.find((r) => r.getCell(1).text === name)!
  }
  const yellow = (cell: ExcelJS.Cell) => {
    const value = cell.value as ExcelJS.CellRichTextValue
    return value.richText.filter((run) => run.font?.color?.argb === 'FFFFE477').map((run) => run.text)
  }
  const source = field('Compare', 'Source')
  expect(source.getCell(2).text).toBe('pg-report')
  expect(source.getCell(3).text).toBe('opcua-report')
  expect(yellow(source.getCell(2))).toEqual(['g'])
  expect(yellow(source.getCell(3))).toEqual(['o', 'cua'])
  expect(yellow(field('Compare', 'Current Value').getCell(3))).toEqual(['000'])
  expect(yellow(field('Compare', 'Eng Units').getCell(3))).toEqual(['k'])
  expect(field('Values', 'Current Value').getCell(3).value).toBe(48000)
  if (capture) await downloadCompare.saveAs(capture + '/compare.xlsx')
  await shot(page, 'compare')
  await compare.press('Escape')
  await page.locator('.exp-selection').getByRole('button', { name: 'Tag Mapping' }).click()
  await expect(page.locator('.exp-grid tbody tr')).toHaveCount(2)
  const columns = page.locator('.exp-grid th[draggable="true"]')
  await columns.filter({ hasText: 'Plant' }).dragTo(columns.filter({ hasText: 'Technology' }))
  await expect(columns.first()).toHaveText('Plant')
  await page.locator('.exp-grid tbody tr').filter({ hasText: 'kW' }).getByRole('checkbox').check()
  await page.locator('.exp-selection').getByRole('button', { name: 'Trend' }).click()
  await expect(page).toHaveURL(/source=opcua-report/)
  await expect(page.getByRole('combobox', { name: 'Source', exact: true })).toHaveValue('opcua-report')
  await page.goBack()
  await expect(nav(page).getByRole('button', { name: 'Tag Mapping' })).toHaveAttribute('aria-current', 'page')
  await nav(page).getByRole('button', { name: 'Alarms', exact: true }).click()
  await page.getByRole('checkbox', { name: 'Select bearing_temperature', exact: true }).check()
  await page.getByRole('button', { name: 'Find in Events' }).click()
  await expect(page.getByRole('heading', { name: 'Events for selected alarms' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Open event' }).first()).toBeVisible()
  await page.getByRole('link', { name: 'Open event' }).first().click()
  await expect(page).toHaveURL(/alarm=/)
  await page.goto('/explorer?tab=health')
  await expect(page.getByRole('table', { name: 'Data Health' })).toContainText(/Stale|Good/)
  await page.goto('/explorer?tab=changelog')
  await expect(page.locator('.exp-grid tbody')).toContainText('bearing_temperature')
  await nav(page).getByRole('button', { name: 'Equipment dictionary', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Equipment tree' })).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/explorer')
  await expect(page.getByRole('table', { name: 'Plant inventory' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await shot(page, 'mobile')
  expect(errors).toEqual([])
})

test('xlsx import, retained columns, pagination, scoped removal and live counts', async ({ page }) => {
  test.skip(!pilot || !write, 'Requires a disposable Explorer test database.')
  await login(page, 'engineer')
  await page.goto('/explorer?tab=tags')
  const base = await (await page.request.get('/api/v1/explorer/counts')).json()
  const name = 'qa-' + randomUUID().slice(0, 8)
  const book = new ExcelJS.Workbook(),
    sheet = book.addWorksheet('Tags')
  sheet.addRow(['equipment_id', 'source', 'name', 'active', 'comment'])
  for (let i = 0; i < 16; i++) sheet.addRow(['generator-1', 'pg-report', name + '-' + i, true, 'test'])
  async function upload() {
    await page.getByRole('button', { name: 'Import', exact: true }).click()
    await page.getByLabel('Excel file').setInputFiles({
      name: 'tags.xlsx',
      mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      buffer: Buffer.from(await book.xlsx.writeBuffer()),
    })
    await page.getByRole('dialog').getByRole('button', { name: 'Import', exact: true }).click()
    await expect(page.getByRole('dialog')).toHaveCount(0)
  }
  await upload()
  await expect(page.getByLabel('Total tags ' + (base.tags + 16), { exact: true })).toBeVisible()
  await page.getByRole('searchbox', { name: 'Global search' }).fill(name)
  await page.getByLabel('Page size').selectOption('10')
  await expect(page.locator('.exp-grid tbody tr')).toHaveCount(10)
  await page.getByRole('button', { name: 'Next page' }).click()
  await expect(page.locator('.exp-grid tbody tr')).toHaveCount(6)
  await page.getByRole('button', { name: 'Columns', exact: true }).click()
  await page.getByRole('dialog').getByLabel('Comment', { exact: true }).uncheck()
  await page.getByRole('dialog').press('Escape')
  await page.reload()
  await expect(page.getByRole('columnheader', { name: 'Comment' })).toHaveCount(0)
  for (let i = 2; i <= 17; i++) sheet.getRow(i).getCell(4).value = false
  await upload()
  await expect(page.getByLabel('Total tags ' + base.tags, { exact: true })).toBeVisible()
  await page.getByLabel('Tag lifecycle').selectOption('removed')
  await page.getByRole('searchbox', { name: 'Global search' }).fill(name)
  await expect(page.locator('.exp-pages')).toContainText('of 16')
  await page.locator('.exp-grid tbody tr').first().getByRole('checkbox').check()
  await page.locator('.exp-selection').getByRole('button', { name: 'Tag Mapping' }).click()
  await expect(page.locator('.exp-grid tbody tr')).toHaveCount(1)
  await expect(page.locator('.exp-grid tbody')).toContainText(name)
})

test('admin overview captions, order and visibility reach both languages', async ({ page }) => {
  test.skip(!pilot || !write, 'Requires the isolated Explorer installation.')
  await login(page, 'engineer')
  const endpoint = '/api/v1/session/explorer-columns'
  const initial = await (await page.request.get(endpoint)).json()
  try {
    await page.goto('/admin/explorer')
    const panel = page
      .locator('.exp-admin section')
      .filter({ has: page.getByRole('heading', { name: 'Overview columns' }) })
    await panel.getByText('Column headings', { exact: true }).click()
    await panel.getByRole('combobox', { name: 'Column', exact: true }).selectOption('tags')
    await panel.getByLabel('English heading').fill('Inventory signals')
    await panel.getByLabel('Turkish heading').fill('Envanter sinyalleri')
    await panel.getByRole('checkbox', { name: 'Vendor' }).uncheck()
    await panel.getByRole('button', { name: 'Move up · Tags' }).click()
    await panel.getByRole('button', { name: 'Save columns' }).click()
    await expect(page.locator('.exp-admin [role=status]')).toBeVisible()
    await page.goto('/explorer')
    const header = page.locator('.exp-overview th')
    await expect(header.last()).toHaveText('Alarms')
    await expect(page.getByRole('columnheader', { name: 'Inventory signals' })).toBeVisible()
    await expect(page.getByRole('columnheader', { name: 'Vendor' })).toHaveCount(0)
    await page.getByRole('switch', { name: 'Turkish interface' }).click()
    await expect(page.getByRole('columnheader', { name: 'Envanter sinyalleri' })).toBeVisible()
  } finally {
    const current = await (await page.request.get(endpoint)).json()
    if (current.revision !== initial.revision) {
      expect(
        (await page.request.put(endpoint, { data: { ...initial, revision: current.revision } })).ok(),
      ).toBe(true)
    }
  }
})

test('approval email and authenticated assignment lead to a completed editor task', async ({ page }) => {
  const mailbox = process.env.YONT_IO_EXPLORER_TEST_MAILBOX
  test.skip(!pilot || !write || !mailbox, 'Requires the isolated local delivery worker and test mailbox.')
  const title = 'QA approval ' + randomUUID().slice(0, 8)
  await login(page, 'operator')
  await login(page, 'engineer')
  await page.goto('/admin/explorer')
  await page.getByRole('combobox', { name: 'Approver', exact: true }).selectOption('operator')
  await page.getByLabel('Approval email', { exact: true }).fill('lead@yont-io.test')
  await page.getByRole('combobox', { name: 'Assigned editor', exact: true }).selectOption('engineer')
  await page.getByLabel('Assignment email', { exact: true }).fill('editor@yont-io.test')
  await page.getByRole('button', { name: 'Save approval route' }).click()
  await expect(page.locator('.exp-admin [role=status]')).toBeVisible()
  await page.goto('/explorer?tab=requests')
  await page.getByRole('button', { name: 'New request' }).click()
  await page.getByLabel('Alarm name').fill(title)
  await page.getByLabel('Reason for request').fill('Validate local approval delivery')
  await page.getByRole('dialog').getByRole('checkbox').first().check()
  await page.getByRole('button', { name: 'Submit for approval' }).click()
  const row = page.locator('tbody tr').filter({ hasText: title })
  await expect(row).toContainText('Pending approval')
  const mail = (recipient: string) =>
    execFileSync(
      'python3',
      [
        '-c',
        [
          'import sys,pathlib,email,email.policy',
          'for p in pathlib.Path(sys.argv[1]).glob("*.eml"):',
          ' m=email.message_from_bytes(p.read_bytes(),policy=email.policy.default)',
          ' body=m.get_body().get_content()',
          ' if str(m["To"])==sys.argv[2] and sys.argv[3] in body: print(body.strip().splitlines()[-1]);break',
        ].join('\n'),
        mailbox!,
        recipient,
        title,
      ],
      { encoding: 'utf8' },
    ).trim()
  await expect.poll(() => Boolean(mail('lead@yont-io.test'))).toBeTruthy()
  await login(page, 'operator')
  await page.goto(mail('lead@yont-io.test'))
  await row.getByRole('button', { name: 'Approve and assign' }).click()
  await expect(row).toContainText('Assigned')
  await expect.poll(() => Boolean(mail('editor@yont-io.test'))).toBeTruthy()
  await login(page, 'engineer')
  await page.goto(mail('editor@yont-io.test'))
  await row.getByRole('button', { name: 'Write alarm definition' }).click()
  await page.getByLabel('Threshold', { exact: true }).fill('95')
  await page.getByRole('button', { name: 'Save alarm' }).click()
  await expect(row).toContainText('Completed')
})

test('four facility databases connect, persist, drill down and refresh live measurements', async ({
  page,
}) => {
  test.skip(process.env.YONT_IO_EXPLORER_FLEET_E2E !== '1', 'Requires the four-facility live demo.')
  await login(page, 'operator')
  await page.goto('/explorer')
  const me = await (await page.request.get('/api/v1/session')).json()
  const sites = Object.keys(me.site_catalog)
  expect(sites.length).toBe(4)
  const counts = await Promise.all(
    sites.map(async (site) => (await page.request.get('/sites/' + site + '/api/v1/explorer/counts')).json()),
  )
  const total = counts.reduce((n, c) => n + c.tags, 0)
  await expect(page.getByLabel('Total tags ' + total, { exact: true })).toBeVisible()
  await expect(page.locator('.exp-overview tr[data-level=total] td').last()).toHaveText(String(total))
  await page.getByRole('switch', { name: 'Turkish interface' }).click()
  await shot(page, 'fleet-overview-tr')
  await page.getByRole('switch', { name: 'Türkçe arayüz' }).click()
  await page.getByRole('button', { name: 'Manage connections' }).click()
  const popup = page.getByRole('dialog')
  await expect(popup.getByRole('checkbox')).toHaveCount(4)
  await popup.getByRole('checkbox').nth(2).uncheck()
  await popup.getByRole('checkbox').nth(3).uncheck()
  await popup.getByRole('button', { name: 'Apply connections' }).click()
  await expect(popup).toHaveCount(0)
  const db = page.locator('.exp-scope select')
  await expect(db.locator('option')).toHaveCount(3)
  await page.reload()
  await expect(db.locator('option')).toHaveCount(3)
  const site = (await db.locator('option').nth(1).getAttribute('value'))!
  await db.selectOption(site)
  await expect(page.locator('.exp-overview tr[data-level=plant]').first()).toHaveAttribute(
    'data-module-site',
    site,
  )
  await expect(db.locator('option')).toHaveCount(3)
  await page
    .locator('.exp-overview tr[data-level=total]')
    .getByRole('button', { name: /Tags \(/ })
    .click()
  await expect(page.getByRole('table', { name: 'Tags' })).toContainText(me.site_catalog[site])
  const row = page.locator('.exp-grid tbody tr').filter({ hasText: 'active_power' }).first()
  await row.getByRole('button', { name: 'Details for active_power' }).click()
  const sampleTime = page
    .getByRole('dialog')
    .locator('dt')
    .filter({ hasText: /^Source time$/ })
    .locator('+dd')
  const before = await sampleTime.textContent()
  await expect
    .poll(() => sampleTime.textContent(), { timeout: 24000, intervals: [500, 1000] })
    .not.toBe(before)
  await page.getByRole('dialog').press('Escape')
  await row.getByRole('checkbox').check()
  await page.locator('.exp-selection').getByRole('button', { name: 'Dataport', exact: true }).click()
  await expect(page).toHaveURL(/tag=/)
  await expect(page.locator('.dp-chosen')).toContainText('active_power')
  await page.goBack()
  await nav(page).getByRole('button', { name: 'Overview' }).click()
  await page.getByRole('button', { name: 'Manage connections' }).click()
  for (const box of await popup.getByRole('checkbox').all()) await box.check()
  await popup.getByRole('button', { name: 'Apply connections' }).click()
  await expect(page.getByLabel('Total tags ' + total, { exact: true })).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(
    page
      .locator('.exp-overview tr[data-level=technology]')
      .first()
      .getByRole('button', { name: /Tags \(/ }),
  ).toBeInViewport()
  await page.getByRole('switch', { name: 'Turkish interface' }).click()
  await shot(page, 'fleet-mobile')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.route('**/sites/' + sites[0] + '/api/v1/explorer/catalog', (route) =>
    route.fulfill({ status: 503, json: { detail: 'Offline' } }),
  )
  await page.getByRole('button', { name: 'Yenile', exact: true }).click()
  await expect(page.locator('.db-indicator')).toHaveAttribute('data-status', 'partial')
  await expect(page.locator('.exp-overview tr[data-level=total]')).toContainText('Kısmi toplam')
  await expect(page.locator('.exp-live b').first()).toHaveText('—')
  await db.selectOption(sites[1])
  await expect(page.locator('.db-indicator')).toHaveAttribute('data-status', 'online')
})
