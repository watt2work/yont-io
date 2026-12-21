// Layout audit: measures the shared skeleton on every module page against the real backend.
//
//   YONT_IO_DEV_LOGIN=1 on a loopback server (see scripts/e2e), then
//   YONT_IO_E2E_URL=http://127.0.0.1:<port> npm --prefix web run test:e2e -- layout-audit.spec.ts
//
// Environment:
//   AUDIT_SHOTS_DIR     directory for <AUDIT_SHOTS_PREFIX>-<route>.png screenshots (skipped when unset)
//   AUDIT_SHOTS_PREFIX  "before" or "after" (default "after")
//   AUDIT_REPORT        file that receives the JSON measurements (skipped when unset)
//
// Checks per route, at 1456x822: (a) h1 left edge identical on non-full-bleed pages, (b) every visible text
// size is on the type scale and at least 12px, (c) at most 3 distinct button heights, (d) no horizontal page
// overflow, (e) Deep Console header: h1 bottom to filter row top under 80px, (f) /admin has one navigation
// for its sections (nested in the app sidebar, none inside the page), (g) /events results card has no
// horizontal overflow with the default columns, (h) /plants shows no column that is empty in every row.
import { mkdir, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { expect, type Page, test } from '@playwright/test'

const routes = ['/', '/plants', '/explorer', '/dataport', '/trend', '/events', '/vision', '/artifacts', '/feedback', '/facilities', '/admin', '/admin/system', '/deep-console/users', '/deep-console/login-events']
// Pages that opt out of the shared container (none of the audited routes: atlas and map are not audited).
const fullBleed = new Set<string>()
const scale = new Set([12, 13, 14, 16, 20])
// Display sizes are allowed on the home hero only.
const hero = (route: string, size: number) => route === '/' && size >= 28
const buttonHeights = new Set([32, 36, 40])
const slug = (route: string) => (route === '/' ? 'home' : route.slice(1).replace(/\//g, '-'))

type Measurement = {
  route: string
  h1Left: number | null
  h1Text: string
  fontSizes: Record<string, number>
  offScale: string[]
  buttonHeights: Record<string, number>
  offButtons: string[]
  overflow: number
  consoleGap: number | null
  adminNavs: number
  pageNavs: number
  resultsOverflow: number | null
  emptyColumns: string[]
}
const report: Measurement[] = []

async function measure(page: Page, route: string): Promise<Measurement> {
  return page.evaluate(
    ({ route, scale, heroRoute }) => {
      const visible = (el: Element) => {
        const box = el.getBoundingClientRect()
        if (box.width < 1 || box.height < 1) return false
        const style = getComputedStyle(el)
        return style.visibility !== 'hidden' && style.display !== 'none' && Number(style.opacity) > 0
      }
      const inView = (el: Element) => {
        // Text clipped by an overflow container (scrolled-away rows) or hidden by aria-hidden/clip is ignored.
        const box = el.getBoundingClientRect()
        return box.bottom > 0 && box.right > 0 && box.top < innerHeight * 3 && box.left < innerWidth
      }
      const h1 = [...document.querySelectorAll('h1')].find(visible)
      const sizes: Record<string, number> = {}
      const off: string[] = []
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const text = node.textContent?.trim()
        const parent = node.parentElement
        if (!text || !parent || ['SCRIPT', 'STYLE', 'OPTION', 'NOSCRIPT'].includes(parent.tagName)) continue
        if (parent.closest('svg, canvas, .maplibregl-map, .sr-only')) continue
        if (!visible(parent) || !inView(parent)) continue
        if (parent.closest('dialog:not([open])')) continue
        const size = Math.round(Number.parseFloat(getComputedStyle(parent).fontSize) * 100) / 100
        const key = `${size}px`
        sizes[key] = (sizes[key] || 0) + 1
        const ok = scale.includes(size) || (heroRoute && size >= 28)
        if (!ok && off.length < 40) off.push(`${key} ${parent.tagName.toLowerCase()}${parent.className && typeof parent.className === 'string' ? `.${parent.className.split(/\s+/)[0]}` : ''} "${text.slice(0, 28)}"`)
      }
      const heights: Record<string, number> = {}
      const offButtons: string[] = []
      for (const button of document.querySelectorAll('button, [role="button"], a.button, input[type="button"], input[type="submit"]')) {
        if (!visible(button) || !inView(button) || button.closest('svg, canvas, .maplibregl-map')) continue
        // A whole tile used as one click target (Vision cards) is not a control.
        if (button.getBoundingClientRect().height >= 64) continue
        const height = Math.round(button.getBoundingClientRect().height)
        const key = `${height}px`
        heights[key] = (heights[key] || 0) + 1
        if (![32, 36, 40].includes(height) && offButtons.length < 60) {
          const cls = typeof button.className === 'string' ? button.className.split(/\s+/).slice(0, 2).join('.') : ''
          offButtons.push(`${height}px ${button.tagName.toLowerCase()}.${cls} "${(button.getAttribute('aria-label') || button.textContent || '').trim().slice(0, 24)}"`)
        }
      }
      let gap: number | null = null
      if (location.pathname.startsWith('/deep-console') && h1) {
        // First filter row, or the results block when the page has no filters, below the h1 in document order.
        const below = [...document.querySelectorAll('main form, main table, main [role="alert"], main .rounded-lg')].find(
          el => visible(el) && Boolean(h1.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING),
        )
        if (below) gap = Math.round(below.getBoundingClientRect().top - h1.getBoundingClientRect().bottom)
      }
      // (f) administration sections: one labelled navigation, inside the sidebar, none in the page content.
      const adminNavs = document.querySelectorAll('nav[aria-label="Yönetim sekmeleri"]').length
      const pageNavs = document.querySelectorAll('#workspace nav, #workspace aside, .admin-shell aside').length
      // (g) the Events results card.
      const wrap = document.querySelector('.ev-results > .table-wrap')
      const resultsOverflow = wrap ? wrap.scrollWidth - wrap.clientWidth : null
      // (h) header cells of the fleet table whose cells are all "—" or blank.
      const emptyColumns: string[] = []
      const fleet = document.querySelector('.plants-table-wrap table')
      if (fleet) {
        const heads = [...fleet.querySelectorAll('thead th')]
        const rows = [...fleet.querySelectorAll('tbody tr')]
        heads.forEach((head, index) => {
          const cells = rows.map(row => row.children[index]).filter(Boolean)
          const filled = cells.some(cell => cell.querySelector('a, button') || !['', '—'].includes((cell.textContent || '').trim()))
          if (cells.length && !filled) emptyColumns.push((head.textContent || '').trim())
        })
      }
      return {
        route,
        adminNavs,
        pageNavs,
        resultsOverflow,
        emptyColumns,
        h1Left: h1 ? Math.round(h1.getBoundingClientRect().left) : null,
        h1Text: h1?.textContent?.trim() ?? '',
        fontSizes: sizes,
        offScale: off,
        buttonHeights: heights,
        offButtons,
        overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        consoleGap: gap,
      }
    },
    { route, scale: [...scale], heroRoute: route === '/' },
  )
}

test.describe.configure({ mode: 'serial' })

test('layout audit', async ({ page, context }) => {
  test.setTimeout(240_000)
  await page.setViewportSize({ width: 1456, height: 822 })
  await context.addInitScript(() => {
    localStorage.setItem('yont-io.language', 'tr')
    localStorage.setItem('yont-io.sidebar', 'expanded')
  })
  const login = await page.request.post('/api/v1/session/dev', { data: { email: 'layout-audit@operator.example' } })
  expect(login.ok(), 'dev login (YONT_IO_DEV_LOGIN=1 on a loopback server)').toBeTruthy()
  const shots = process.env.AUDIT_SHOTS_DIR
  const prefix = process.env.AUDIT_SHOTS_PREFIX || 'after'
  if (shots) await mkdir(shots, { recursive: true })
  for (const route of routes) {
    await page.goto(route)
    await page.locator('h1, h2').first().waitFor({ state: 'visible', timeout: 15_000 }).catch(() => undefined)
    await page.waitForTimeout(2500)
    await page.addStyleTag({ content: '*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important}' })
    if (shots) await page.screenshot({ path: join(shots, `${prefix}-${slug(route)}.png`) })
    report.push(await measure(page, route))
  }
  if (process.env.AUDIT_REPORT) await writeFile(process.env.AUDIT_REPORT, JSON.stringify(report, null, 2))

  const flowing = report.filter(item => !fullBleed.has(item.route))
  const lefts = [...new Set(flowing.map(item => item.h1Left))]
  expect.soft(lefts, `(a) h1 left edge per page: ${flowing.map(item => `${item.route}=${item.h1Left}`).join(' ')}`).toHaveLength(1)
  for (const item of report) {
    const off = Object.keys(item.fontSizes).filter(key => !scale.has(Number.parseFloat(key)) && !hero(item.route, Number.parseFloat(key)))
    expect.soft(off, `(b) ${item.route} off-scale sizes ${JSON.stringify(item.offScale.slice(0, 8))}`).toEqual([])
    const heights = Object.keys(item.buttonHeights)
    expect.soft(heights.length, `(c) ${item.route} button heights ${JSON.stringify(item.buttonHeights)}`).toBeLessThanOrEqual(3)
    expect.soft(
      heights.filter(key => !buttonHeights.has(Number.parseFloat(key))),
      `(c) ${item.route} heights outside sm/md/lg`,
    ).toEqual([])
    expect.soft(item.overflow, `(d) ${item.route} horizontal overflow`).toBeLessThanOrEqual(0)
    if (item.route.startsWith('/admin')) {
      expect.soft(item.adminNavs, `(f) ${item.route} sections navigation count`).toBe(1)
      expect.soft(item.pageNavs, `(f) ${item.route} has no navigation or sidebar inside the page`).toBe(0)
    }
    if (item.route === '/events') expect.soft(item.resultsOverflow, '(g) /events results card horizontal overflow').toBeLessThanOrEqual(0)
    if (item.route === '/plants') expect.soft(item.emptyColumns, '(h) /plants columns empty in every row').toEqual([])
    if (item.route.startsWith('/deep-console')) {
      expect.soft(item.consoleGap, `(e) ${item.route} h1 to filter gap was not measured`).not.toBeNull()
      expect.soft(item.consoleGap ?? 999, `(e) ${item.route} h1 to filter gap`).toBeLessThan(80)
    }
  }
})

test('administration sections: nested list, rail flyout and drawer', async ({ page, context }) => {
  test.setTimeout(90_000)
  await context.addInitScript(() => localStorage.setItem('yont-io.language', 'tr'))
  const login = await page.request.post('/api/v1/session/dev', { data: { email: 'layout-audit@operator.example' } })
  expect(login.ok(), 'dev login (YONT_IO_DEV_LOGIN=1 on a loopback server)').toBeTruthy()
  const sections = (scope: string) => page.locator(scope).getByRole('navigation', { name: 'Yönetim sekmeleri' })

  // Expanded sidebar: the sections nest under "Yönetim", the current one is marked, deep links keep working.
  await page.setViewportSize({ width: 1456, height: 822 })
  await page.goto('/admin/system')
  const nested = sections('#app-sidebar')
  await expect(nested.getByRole('link', { name: 'Sistem', exact: true })).toHaveAttribute('aria-current', 'page')
  const count = await nested.getByRole('link').count()
  expect(count).toBeGreaterThan(10)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Sistem')
  await nested.getByRole('link', { name: 'Kullanım', exact: true }).click()
  await expect(page).toHaveURL(/\/admin\/usage(\?|$)/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Kullanım')

  // Breadcrumb ends with the section, the sidebar does not repeat "Yönetim" as group title and item.
  await expect(page.getByRole('navigation', { name: 'Gezinme yolu' }).getByText('Kullanım', { exact: true })).toBeVisible()
  await expect(page.locator('#app-sidebar').getByRole('heading', { name: 'Yönetim', exact: true })).toHaveCount(0)
  // Same header on every section: title and description on the left, actions on the right.
  await page.goto('/admin/access')
  const title = await page.getByRole('heading', { level: 1 }).boundingBox()
  const description = await page.locator('.page-description').boundingBox()
  const action = await page.locator('#page-actions').getByRole('button').first().boundingBox()
  expect(description!.x).toBeCloseTo(title!.x, 0)
  expect(description!.y).toBeGreaterThan(title!.y + title!.height - 1)
  expect(action!.x).toBeGreaterThan(title!.x + title!.width)
  await page.goBack()

  // Collapsed rail: clicking Yönetim opens a flyout with the same list instead of navigating.
  await page.evaluate(() => localStorage.setItem('yont-io.sidebar', 'collapsed'))
  await page.reload()
  await page.locator('#app-sidebar [data-app="admin"]').click()
  const flyout = page.getByRole('navigation', { name: 'Yönetim sekmeleri' }).and(page.locator('#admin-flyout'))
  await expect(flyout).toBeVisible()
  await expect(page).toHaveURL(/\/admin\/usage(\?|$)/)
  await expect(flyout.getByRole('link', { name: 'Kullanım', exact: true })).toBeFocused()
  await expect(flyout.getByRole('link')).toHaveCount(count)
  // Every group is reachable: the flyout stays inside the window and scrolls when the list is taller.
  const box = await flyout.boundingBox()
  expect(box!.y).toBeGreaterThanOrEqual(0)
  expect(box!.y + box!.height).toBeLessThanOrEqual(822)
  const last = flyout.getByRole('link', { name: 'Explorer', exact: true })
  await last.scrollIntoViewIfNeeded()
  await expect(last).toBeInViewport()
  await page.keyboard.press('Escape')
  await expect(flyout).toHaveCount(0)
  await expect(page.locator('#app-sidebar [data-app="admin"]')).toBeFocused()
  await page.locator('#app-sidebar [data-app="admin"]').click()
  await flyout.getByRole('link', { name: 'Sistem', exact: true }).click()
  await expect(page).toHaveURL(/\/admin\/system(\?|$)/)
  await expect(flyout).toHaveCount(0)

  // Below 1024px the drawer carries the nested list.
  await page.setViewportSize({ width: 800, height: 900 })
  await page.reload()
  await page.getByRole('button', { name: 'Menü', exact: true }).click()
  await expect(sections('#app-sidebar').getByRole('link', { name: 'Sistem', exact: true })).toBeVisible()
})

// Multi-site install (the live demo): the administration header carries exactly one site picker, on the h1 row.
// The account, sites and modules are mocked, so this runs against any server that serves web/dist.
test('administration header has one site picker aligned with the title in multi-site mode', async ({ page, context }) => {
  await context.addInitScript(() => localStorage.setItem('yont-io.language', 'tr'))
  const names: Record<string, string> = { 'demo-ges': 'Konya GES', 'demo-hes': 'Yeşilırmak HES', 'demo-res': 'Ege RES', 'demo-termik': 'Trakya Termik' }
  const user = { subject: 'casey', display_name: 'Casey Lin', roles: ['admin'], sites: Object.keys(names), enterprise: 'yont.io', equipment_ids: null, synthetic: true }
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname
    const parts = path.split('/'), site = parts[1] === 'sites' ? parts[2] : ''
    const resource = path.slice(path.indexOf('/api/v1') + 7)
    const send = (json: unknown, status = 200) => route.fulfill({ status, json })
    if (resource === '/session/providers') return send({ mode: 'pilot' })
    if (resource === '/session') return send(site ? { ...user, site_id: site, sites: [site] } : { ...user, site_catalog: names })
    if (resource === '/session/portal') return send({ database: 'yont_io_platform', layout: {}, revision: 1 })
    if (resource === '/modules') return send({ modules: ['plants', 'explorer', 'events'].map(id => ({ id, name: id, route: '/' + id })) })
    if (resource === '/assets') return send({ assets: [{ id: site, kind: 'site', name: names[site], site_id: site }] })
    return send({})
  })
  await page.setViewportSize({ width: 1456, height: 822 })
  const shots = process.env.AUDIT_SHOTS_DIR
  if (shots) await mkdir(shots, { recursive: true })
  for (const route of ['/admin/access', '/admin']) {
    await page.goto(route)
    const h1 = page.getByRole('heading', { level: 1 })
    await expect(h1).toBeVisible()
    const picker = page.locator('.page-header-context select')
    await expect(picker.first()).toBeVisible()
    if (shots) await page.screenshot({ path: join(shots, `${process.env.AUDIT_SHOTS_PREFIX || 'after'}-multisite-${slug(route)}.png`), animations: 'disabled' })
    await expect(picker).toHaveCount(1)
    await expect(page.getByLabel('Yönetilen tesis', { exact: true })).toHaveCount(1)
    await expect(page.getByLabel('Tesis', { exact: true })).toHaveCount(0)
    const title = (await h1.boundingBox())!, box = (await picker.boundingBox())!
    const gap = Math.abs(box.y + box.height / 2 - (title.y + title.height / 2))
    expect(gap, route + ': picker centre vs h1 centre (px)').toBeLessThan(8)
    // Overview may show every facility; a section that works on one facility at a time names it.
    const options = await picker.locator('option').allTextContents()
    expect(options.includes('Tüm tesisler'), route).toBe(route === '/admin')
    expect(options).toContain('Konya GES')
  }
})
