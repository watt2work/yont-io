import { readFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'

type Case = { id: string; category: string; tr: { title: string; gap: string }; en: { title: string; method: string; test: string; interpretation: string } }
const catalogs = Object.fromEntries(['solar', 'gas', 'wind'].map(technology => [technology,
  JSON.parse(readFileSync(new URL('../../server/yont_io/case_library/' + technology + '.json', import.meta.url), 'utf8')) as Case[],
])) as Record<string, Case[]>
const technologies: Record<string, string> = { sun: 'solar', second: 'solar', air: 'wind', heat: 'gas' }
const names = Object.fromEntries(Object.keys(technologies).map(site => [site, 'Test facility ' + site]))
const modules = [{ id: 'artifacts', name: 'Artifacts', route: '/artifacts' }]
const cfb = Array.from({ length: 12 }, (_, index) => {
  const id = 'TC-' + String(index + 1).padStart(2, '0')
  const fixture = catalogs.gas[0]
  return { ...fixture, id, en: { ...fixture.en, title: 'CFB case ' + id }, tr: { ...fixture.tr, title: 'AFY vakası ' + id } }
})

async function mockFleet(page: Page, denied = '', cfbScope?: 'site-reference' | 'mixed' | 'generator-only') {
  const calls: string[] = []
  const siteNames = cfbScope === 'mixed' ? { ...names, boilers: 'Test CFB facility' } : names
  const user = { subject: 'library-reader', display_name: 'Reader', roles: ['operator'], sites: Object.keys(siteNames), enterprise: 'Test enterprise', equipment_ids: null }
  await page.addInitScript(() => localStorage.setItem('yont-io.language', 'en'))
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url())
    const [, site, path] = url.pathname.match(/^(?:\/sites\/([^/]+))?\/api\/v1(\/.*)$/) ?? []
    const send = (json: unknown) => route.fulfill({ json })
    if (path === '/session/providers') return send({ mode: 'pilot' })
    if (path === '/session') return send(site
      ? { ...user, site_id: site, sites: [site], equipment_ids: site === 'heat' && cfbScope === 'generator-only' ? ['unit'] : null }
      : { ...user, site_catalog: siteNames })
    if (path === '/session/portal') return send({ database: 'yont-io', revision: 1, layout: {} })
    if (path === '/session/presence') return send({ count: 1 })
    if (path === '/modules') return send({ modules })
    if (path === '/assets') {
      const assets = [{ id: 'unit', name: 'Unit', kind: 'generator', technology: technologies[site] }]
      if (site !== 'heat' || cfbScope !== 'generator-only') {
        assets.push({ id: 'battery', name: 'Battery', kind: 'battery', technology: 'storage' })
        if (site === 'heat' && cfbScope) {
          assets.push({ id: site, name: siteNames[site], kind: 'site', technology: technologies[site] })
        }
      }
      return send({ assets })
    }
    if (path === '/artifacts/case-library') {
      const equipment = url.searchParams.get('equipment_id')
      calls.push(site + '/' + (equipment ?? ''))
      if (site === denied) return route.fulfill({ status: 403, json: { detail: 'Equipment access required' } })
      const collections = []
      if (equipment !== 'battery' && technologies[site]) {
        collections.push({ technology: technologies[site], cases: catalogs[technologies[site]] })
      }
      if (cfbScope && cfbScope !== 'generator-only' && site === 'heat' && (!equipment || equipment === site)) {
        collections.push({ technology: 'cfb', cases: cfb, reference_only: true })
      }
      if (site === 'boilers') collections.push({ technology: 'cfb', cases: cfb, reference_only: false })
      return send({ site_id: site, collections })
    }
    if (path === '/hydro-cases') return send({ site_id: site, equipment: [], cases: [] })
    if (path === '/artifact-cards') return send({ cards: [] })
    return send({ items: [], artifacts: [] })
  })
  return calls
}

test('fleet library categorizes fifty unique cases across granted sites and scopes category and search', async ({ page }) => {
  await mockFleet(page)
  await page.goto('/artifacts')
  const gallery = page.getByRole('region', { name: 'Anomaly case library' })
  await expect(gallery).toBeVisible({ timeout: 5000 })
  await expect(gallery.locator('[data-anomaly-case]')).toHaveCount(50)
  await expect(gallery.locator('[data-anomaly-case="PV-01"]')).toHaveCount(1)
  const first = gallery.locator('[data-anomaly-case="PV-01"]')
  const thumbnail = first.locator('button img')
  await expect(thumbnail).toHaveAttribute('src', '/case-images/PV-01.webp')
  await thumbnail.click()
  const figure = first.getByRole('figure')
  await expect(figure.locator('img')).toHaveAttribute('src', '/case-images/PV-01.webp')
  await expect(figure.locator('figcaption')).toContainText('Illustrative image')
  await expect(figure.locator('figcaption')).toContainText(/string/i)
  await thumbnail.click()
  await expect(gallery.locator('[data-anomaly-case^="WT-"]')).toHaveCount(17)
  await expect(gallery.locator('[data-anomaly-case^="CCGT-"]')).toHaveCount(18)
  const category = catalogs.wind.find(c => c.id === 'WT-08')!.category
  await gallery.getByRole('combobox', { name: 'Category', exact: true }).selectOption(category)
  const count = Object.values(catalogs).flat().filter(c => c.category === category).length
  await expect(gallery.locator('[data-anomaly-case]')).toHaveCount(count)
  await gallery.getByRole('searchbox', { name: 'Search cases' }).fill('WT-08')
  await expect(gallery.locator('[data-anomaly-case]')).toHaveCount(1)
})

test('deep link opens the right case and exports its anonymous bilingual contents', async ({ page }) => {
  const calls = await mockFleet(page, 'air')
  const record = catalogs.solar[0]
  await page.goto('/artifacts?site=sun&equipment=unit&anomalyCase=' + record.id)
  const gallery = page.getByRole('region', { name: 'Anomaly case library' })
  const card = gallery.locator('[data-anomaly-case="' + record.id + '"]')
  await expect(card.locator('[role=tab]')).toHaveText(['History','Train','Performance','Predict','Add Value','Report'])
  await expect(gallery.locator('[data-anomaly-case]')).toHaveCount(15)
  expect(calls).toContain('sun/unit')
  for (const [tab, copy] of [['Train', record.en.method], ['Performance', record.en.test], ['Predict', record.en.interpretation]]) {
    await card.getByRole('tab', { name: tab, exact: true }).click()
    await expect(card.getByRole('tabpanel')).toContainText(copy)
  }
  await card.getByRole('tab', { name: 'Report' }).click()
  for (const [label, lang] of [['English','en'],['Turkish','tr']] as const) {
    const pending = page.waitForEvent('download')
    await card.getByRole('button', { name: 'Download report (' + label + ')' }).click()
    const file = await pending
    expect(file.suggestedFilename()).toBe(record.id + '-' + lang + '.md')
    const report = readFileSync((await file.path())!, 'utf8')
    expect(report).toContain(record[lang].title)
    expect(report).not.toContain('Test facility')
    expect(report).not.toContain('library-reader')
  }
  await page.reload()
  await expect(card.getByRole('tab', { name: 'History' })).toHaveAttribute('aria-selected','true')
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.goto('/artifacts?site=sun&equipment=battery&anomalyCase=' + record.id)
  await expect.poll(() => calls.includes('sun/battery')).toBe(true)
  await expect(page.locator('[data-anomaly-case]')).toHaveCount(0)
  await page.goto('/artifacts')
  await expect(gallery.locator('[data-anomaly-case]')).toHaveCount(33)
  await expect(gallery.locator('[data-anomaly-case^="WT-"]')).toHaveCount(0)
})

test('authorized CFB examples are labeled at the facility level and remain separate from the gas generator', async ({ page }) => {
  const calls = await mockFleet(page, '', 'site-reference')
  await page.goto('/artifacts?site=heat&anomalyCase=TC-01')
  const shelf = page.getByRole('region', { name: 'Solid-fuel thermal (CFB)', exact: true })
  await expect(shelf.locator('[data-anomaly-case]')).toHaveCount(12)
  await expect(shelf.getByText('Example cases for a unit with a circulating fluidized bed boiler.', { exact: false })).toBeVisible()
  await expect(shelf.locator('[data-anomaly-case="TC-01"] button').first()).toHaveAttribute('aria-expanded', 'true')
  await expect(page.getByRole('combobox', { name: 'Equipment', exact: true })).toHaveValue('heat')
  await page.locator('[data-preference="language"]').click()
  const localized = page.getByRole('region', { name: 'Katı yakıtlı termik (CFB)', exact: true })
  await expect(localized.getByText('Dolaşımlı akışkan yataklı kazan kullanan bir ünite için örnek vakalar.', { exact: false })).toBeVisible()
  const selector = page.getByRole('combobox', { name: 'Ekipman', exact: true })
  await selector.selectOption('unit')
  await expect.poll(() => calls.includes('heat/unit')).toBe(true)
  await expect(page.locator('[data-anomaly-case^="TC-"]')).toHaveCount(0)
  await selector.selectOption('heat')
  await expect(localized.locator('[data-anomaly-case]')).toHaveCount(12)
  await expect(page).not.toHaveURL(/equipment=/)
  await page.goto('/artifacts?site=heat&equipment=unit&anomalyCase=CCGT-01')
  const combined = page.locator('[data-anomaly-case="CCGT-01"]')
  await expect(combined.locator('button[aria-expanded]').first()).toHaveAttribute('aria-expanded', 'true')
  await expect(page.locator('[data-anomaly-case^="TC-"]')).toHaveCount(0)
})

test('fleet aggregation deduplicates CFB cases and recognizes an applicable generating unit', async ({ page }) => {
  await mockFleet(page, '', 'mixed')
  await page.goto('/artifacts')
  const gallery = page.getByRole('region', { name: 'Anomaly case library', exact: true })
  const shelf = gallery.getByRole('region', { name: 'Solid-fuel thermal (CFB)', exact: true })
  await expect(gallery.locator('[data-anomaly-case]')).toHaveCount(62)
  await expect(shelf.locator('[data-anomaly-case]')).toHaveCount(12)
  await expect(shelf.getByText('Example cases for a unit with a circulating fluidized bed boiler.', { exact: false })).toHaveCount(0)
})

test('the Artifacts scope picker omits a facility outside the generator-only grant', async ({ page }) => {
  await mockFleet(page, '', 'generator-only')
  await page.goto('/artifacts?site=heat')
  const selector = page.getByRole('combobox', { name: 'Equipment', exact: true })
  await expect(selector).toHaveValue('unit')
  await expect(selector.getByRole('option')).toHaveText(['Unit'])
  await expect(page.locator('[data-anomaly-case^="CCGT-"]')).toHaveCount(18)
  await expect(page.locator('[data-anomaly-case^="TC-"]')).toHaveCount(0)
})
