import { mkdir, writeFile } from 'node:fs/promises'
import { expect, type Page } from '@playwright/test'

export const sitePanel = (page: Page, site: string) => page.locator('[data-module-site="' + site + '"]')
export const eventRows = (page: Page, site: string) => page.locator('tr[data-event-site="' + site + '"]')

export async function eventWindow(page: Page, start: number, end: number) {
  const dates = page.locator('.ev-filter-row input[type="datetime-local"]')
  await dates.first().fill(new Date(Math.floor(start / 60000) * 60000).toISOString().slice(0, 16))
  await dates.last().fill(new Date(Math.ceil(end / 60000) * 60000).toISOString().slice(0, 16))
  await dates.last().blur()
  await page.getByRole('combobox', { name: 'Tarih aralığının kapsamı' }).selectOption('started')
}

export async function eventIds(page: Page, site: string) {
  const ids: string[] = []
  const next = page.getByRole('button', { name: 'Sonraki sayfa' })
  const previous = page.getByRole('button', { name: 'Önceki sayfa' })
  await expect(page.locator('.ev-results')).toHaveAttribute('aria-busy','false')
  while (await previous.isEnabled()) {
    await previous.click()
    await expect(page.locator('.ev-results')).toHaveAttribute('aria-busy','false')
  }
  await expect(page.locator('.ev-results-head')).toContainText('Yeniden eskiye')
  for (let index = 1; ; index++) {
    await expect(page.locator('.ev-pager')).toContainText('Sayfa ' + index + ' /')
    await expect(page.locator('.ev-results')).toHaveAttribute('aria-busy','false')
    ids.push(...await eventRows(page, site).evaluateAll((rows) => rows.map((row) => row.getAttribute('data-alarm')!)))
    if (!(await next.isEnabled())) return ids
    await next.click()
  }
}

export async function useTurkish(page: Page) {
  if (await page.locator('html').getAttribute('lang') === 'en') {
    await page.getByRole('switch', { name: 'Turkish interface' }).click()
  }
}

export async function menuLink(page: Page, name: string) {
  const menu = page.getByRole('button', { name:'Menü', exact:true })
  if (await menu.getAttribute('aria-expanded') !== 'true') await menu.click()
  return page.locator('#app-sidebar').getByRole('link', {name,exact:true})
}

export async function openSharedModule(page: Page, module: string) {
  await page.goto('/')
  await useTurkish(page)
  await page.getByLabel('Kullanıcı adı').fill('operator')
  await page.getByLabel('Parola', { exact: true }).fill(process.env.YONT_IO_PILOT_PASSWORD!)
  await page.getByRole('button', { name: 'Giriş yap' }).click()
  await page.getByRole('button', { name: 'Modüllere göz at' }).click()
  await page
    .getByRole('dialog', { name: 'Modül kataloğu' })
    .getByRole('navigation', { name: 'Uygulamalar', exact: true })
    .getByRole('link', { name: module, exact: true })
    .click()
  if (module === 'Dataport') await page.getByRole('link', { name:'Canlı tesis ölçümleri' }).click()
  if (module === 'Events') {
    await expect(page.getByRole('table',{name:'Alarm açılışları'})).toBeVisible()
    await page.getByRole('combobox',{name:'Sayfa başına satır'}).selectOption('100')
    await expect(page.locator('.ev-tools').getByRole('combobox',{name:'Tesis',exact:true}).locator('option')).toHaveCount(3)
  } else await expect(page.locator('[data-module-site]')).toHaveCount(2)
}

export async function saveScreen(page: Page, name: string, result: unknown) {
  const dir = process.env.YONT_IO_E2E_CAPTURE
  if (!dir) return
  await mkdir(dir, { recursive: true })
  await page.screenshot({ path: dir + '/' + name + '.png', fullPage: true, animations: 'disabled' })
  await writeFile(dir + '/' + name + '.json', JSON.stringify(result, null, 2))
}

export async function checkAdvance(page: Page, sites: readonly string[]) {
  const pairs: Record<string, { before: string; after: string }> = {}
  for (const site of sites) {
    const clock = sitePanel(page, site).locator('time')
    await expect(clock).toHaveAttribute('datetime', /T/)
    const before = (await clock.getAttribute('datetime'))!
    const age = Date.now() - Date.parse(before)
    expect(age).toBeGreaterThanOrEqual(-5000)
    expect(age).toBeLessThan(30000)
    pairs[site] = { before, after: '' }
  }
  await Promise.all(
    sites.map(async (site) => {
      const clock = sitePanel(page, site).locator('time')
      await expect
        .poll(async () => Date.parse((await clock.getAttribute('datetime')) || ''), { timeout: 32000 })
        .toBeGreaterThan(Date.parse(pairs[site].before))
      pairs[site].after = (await clock.getAttribute('datetime'))!
    })
  )
  return pairs
}
