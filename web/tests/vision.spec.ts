import { randomUUID } from 'node:crypto'
import { zipSync, strToU8 } from 'fflate'
import { expect, test, type Page } from '@playwright/test'

const password = process.env.YONT_IO_PILOT_PASSWORD
test.skip(!password || process.env.YONT_IO_E2E_WRITE !== '1', 'Requires a writable isolated pilot.')
async function login(page: Page) {
  const auth = await page.request.post('/api/v1/session/login', { data: { username: 'operator', password } })
  expect(auth.ok()).toBeTruthy()
  await page.goto('/vision')
  await expect(page.getByRole('heading', { name: 'Displays', exact: true })).toBeVisible()
}
const shot = async (page: Page, name: string) => {
  if (process.env.YONT_IO_E2E_CAPTURE)
    await page.screenshot({ path: process.env.YONT_IO_E2E_CAPTURE + '/' + name + '.png', animations: 'disabled' })
}

test('design, organise, share and launch a personal kiosk', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push([msg.text(), msg.location().url].filter(Boolean).join(' · '))
  })
  const name = 'Turbine overview ' + randomUUID().slice(0, 5)
  await login(page)
  for (const tab of ['All', 'Favourites', 'My displays', 'Recent'])
    await expect(page.getByRole('tab', { name: tab, exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'New folder' }).click()
  await page.getByLabel('Folder name').fill('Operations')
  await page.getByRole('dialog').getByRole('button', { name: 'Save', exact: true }).click()
  await page.getByRole('button', { name: 'New folder' }).click()
  await page.getByLabel('Folder name').fill('Turbines')
  await page.getByRole('dialog').getByRole('button', { name: 'Save', exact: true }).click()
  await page.getByRole('button', { name: 'New Display', exact: true }).click()
  await page.getByRole('button', { name: 'Shift handover', exact: true }).click()
  await page.getByLabel('Display name').fill(name)
  await expect(page.getByLabel('Folder path')).toHaveValue('Operations/Turbines')
  await page.getByLabel('Labels (comma-separated)').fill('Operations, Handover')
  await page.getByRole('button', { name: 'Layers', exact: true }).click()
  await page.locator('.vd-tool-list').getByRole('button', { name: 'Shift note' }).click()
  await page.getByLabel('Note text').fill('Inspect the bearing temperature at shift handover.')
  await page.getByLabel('Widget title').fill('Operator handover')
  await page.getByRole('button', { name: 'Violet', exact: true }).click()
  await page.getByLabel('Height', { exact: true }).fill('2')
  await page.getByLabel('Height', { exact: true }).press('Tab')
  await expect(page.locator('.vd-widget[data-kind=note]')).toHaveCSS('grid-row-end', 'span 2')
  const note = page.locator('.vd-widget[data-kind=note]')
  const handle = await note.locator('.vd-handle').boundingBox()
  if (!handle) throw Error('Missing note move handle')
  await page.mouse.move(handle.x + 6, handle.y + 6)
  await page.mouse.down()
  await page.mouse.move(handle.x + 6, handle.y + 66, { steps: 5 })
  await page.mouse.up()
  await expect(page.getByLabel('Y', { exact: true })).toHaveValue('7')
  await page.getByRole('button', { name: 'Undo', exact: true }).click()
  await expect(note).toHaveCSS('grid-row-start', '7')
  await page.getByRole('button', { name: 'Redo', exact: true }).click()
  await expect(note).toHaveCSS('grid-row-start', '8')
  await note.locator('.vd-handle').click()
  const grip = await note.locator('.vd-resize').boundingBox()
  if (!grip) throw Error('Missing resize handle')
  await page.mouse.move(grip.x + 6, grip.y + 6)
  await page.mouse.down()
  await page.mouse.move(grip.x - 70, grip.y + 6, { steps: 4 })
  await page.mouse.up()
  await expect(page.getByLabel('Width', { exact: true })).toHaveValue('11')
  await page.getByRole('button', { name: 'Save display' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Display saved (revision 1).' })).toBeVisible()
  await expect(page.locator('.vd-widget[data-kind=value] time')).toBeVisible()
  await shot(page, 'vision-designer')
  await page.getByRole('button', { name: 'Preview', exact: true }).click()
  await expect(page.getByRole('dialog')).toContainText('Inspect the bearing temperature')
  await page.getByRole('button', { name: 'Exit kiosk' }).click()
  await page.getByRole('button', { name: 'Back to displays' }).click()
  const tile = page.getByRole('article', { name, exact: true })
  await expect(tile).toContainText('operator')
  await tile.getByRole('button', { name: 'Favourite', exact: true }).click()
  await page.getByRole('tab', { name: 'Favourites', exact: true }).click()
  await expect(tile).toBeVisible()
  await page.getByRole('tab', { name: 'All', exact: true }).click()
  await page.getByRole('button', { name: 'Handover', exact: true }).click()
  await expect(tile).toBeVisible()
  await page.getByRole('searchbox').fill('nothing-matches')
  await expect(page.getByText('No matching displays.')).toBeVisible()
  await page.getByRole('searchbox').fill('')
  await tile.getByRole('button', { name: 'Share', exact: true }).click()
  await page.getByRole('checkbox').check()
  await page.getByRole('dialog').getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByLabel('Display link')).toHaveValue(/display=/)
  await page.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).last().click()
  await tile.getByRole('button', { name: 'Open display · ' + name }).click()
  await page.getByRole('button', { name: 'Set as my start screen' }).click()
  await expect(page.getByRole('button', { name: 'Remove as my start screen' })).toBeVisible()
  await expect(page.locator('.vd-widget[data-kind=trend] time')).toBeVisible()
  await page.getByRole('button', { name: 'Full screen', exact: true }).click()
  await expect.poll(() => page.evaluate(() => Boolean(document.fullscreenElement))).toBe(true)
  await page.getByRole('button', { name: 'Exit full screen', exact: true }).click()
  await expect.poll(() => page.evaluate(() => Boolean(document.fullscreenElement))).toBe(false)
  await shot(page, 'vision-kiosk')
  await page.getByRole('button', { name: 'Exit kiosk' }).click()
  await page.getByRole('button', { name: 'Start Screen', exact: true }).click()
  await expect(page.getByRole('dialog')).toContainText(name)
  await page.keyboard.press('Escape')
  await page.getByRole('tab', { name: 'Recent', exact: true }).click()
  await expect(tile).toBeVisible()
  await page.getByRole('tab', { name: 'All', exact: true }).click()
  await shot(page, 'vision-library')
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.getByRole('button', { name: 'New Display' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await shot(page, 'vision-mobile')
  await tile.getByRole('button', { name: 'Delete', exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(tile).toHaveCount(0)
  expect(errors).toEqual([])
})

for (const format of ['pdix', 'json'] as const)
  test('map PI sources and import a ' + format + ' display', async ({ page }) => {
    const name = 'PI compressor ' + randomUUID().slice(0, 5)
    const doc = {
      Name: name,
      Symbols: [
        {
          Name: 'Discharge pressure',
          SymbolType: 'value',
          DataSources: ['pi:\\\\PISRV\\PRESSURE'],
          Configuration: { Left: 0, Top: 0, Width: 220, Height: 100 },
        },
        {
          Name: 'Shift note',
          SymbolType: 'text',
          Configuration: { Left: 240, Top: 0, Width: 300, Height: 110, Text: 'Review at 08:00.' },
        },
        { Name: 'Custom fan', SymbolType: 'custom-fan', Configuration: {} },
      ],
    }
    const bytes =
      format === 'pdix'
        ? Buffer.from(
            zipSync({
              display_json: strToU8(JSON.stringify(doc)),
              metadata_json: strToU8(JSON.stringify({ Labels: ['Imported'] })),
            }),
          )
        : Buffer.from(JSON.stringify({ Display: doc, Labels: ['Imported'] }))
    await login(page)
    await page.getByRole('button', { name: 'Import from PI Vision', exact: true }).click()
    const dialog = page.getByRole('dialog')
    await dialog
      .locator('input[type=file]')
      .setInputFiles({ name: 'display.' + format, mimeType: 'application/octet-stream', buffer: bytes })
    await expect(dialog).toContainText('Custom fan')
    await expect(dialog.getByRole('button', { name: 'Import into designer' })).toBeDisabled()
    await dialog.locator('select').selectOption(JSON.stringify(['generator-1', 'active_power']))
    await dialog.getByRole('button', { name: 'Import into designer' }).click()
    await expect(page.getByLabel('Display name')).toHaveValue(name)
    await expect(page.getByLabel('Labels (comma-separated)')).toHaveValue('Imported')
    await expect(page.locator('.vd-widget')).toHaveCount(2)
    await expect(page.getByText('Review at 08:00.')).toBeVisible()
    await page.getByRole('button', { name: 'Save display' }).click()
    await expect(page.getByText('Display saved (revision 1).')).toBeVisible()
    await page.reload()
    await expect(page.getByLabel('Display name')).toHaveValue(name)
    await page.getByRole('button', { name: 'Back to displays' }).click()
    await page
      .getByRole('article', { name, exact: true })
      .getByRole('button', { name: 'Delete', exact: true })
      .click()
    await page.getByRole('dialog').getByRole('button', { name: 'Delete', exact: true }).click()
    await expect(page.getByRole('article', { name, exact: true })).toHaveCount(0)
  })

test('an open shared kiosk rechecks access after its owner stops sharing', async ({ browser, page }) => {
  test.skip(!process.env.YONT_IO_ENGINEER_PASSWORD, 'Requires the second pilot account.')
  await login(page)
  const id = randomUUID()
  const path = '/api/v1/vision/displays/' + id
  const content = {
    title: 'Shared shift log',
    revision: 0,
    shared: true,
    cards: [{ id: 'note', kind: 'note', title: 'Note', text: 'Handover detail', x: 0, y: 0, w: 12, h: 3 }],
  }
  const saved = await page.request.put(path, { data: content })
  expect(saved.ok()).toBeTruthy()
  const display = await saved.json()
  const reader = await browser.newContext({ baseURL: process.env.YONT_IO_E2E_URL })
  try {
    const auth = await reader.request.post('/api/v1/session/login', {
      data: { username: 'engineer', password: process.env.YONT_IO_ENGINEER_PASSWORD },
    })
    expect(auth.ok()).toBeTruthy()
    const screen = await reader.newPage()
    await screen.clock.install()
    await screen.goto('/vision?site=hes-a&mode=view&display=' + id)
    await expect(screen.getByRole('dialog')).toContainText('Handover detail')
    await expect(screen.getByRole('button', { name: 'Edit', exact: true })).toHaveCount(0)
    const revoke = await page.request.put(path, { data: { ...display, shared: false } })
    expect(revoke.ok()).toBeTruthy()
    await screen.clock.fastForward(31000)
    await expect(screen.getByRole('alert')).toContainText('This display is unavailable.')
    await expect(screen.getByText('Handover detail')).toHaveCount(0)
  } finally {
    await reader.close()
    const current = await (await page.request.get(path)).json()
    await page.request.delete(path + '?revision=' + current.revision)
  }
})
