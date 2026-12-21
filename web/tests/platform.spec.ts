import { mkdir, writeFile } from 'node:fs/promises'
import { expect, test, type Page } from '@playwright/test'
import { menuLink, useTurkish } from './shared-facilities'
import topology from '../src/topology/catalog.json' with { type: 'json' }

const apps = ['Map','Atlas','Plants','Explorer','Dataport','Trend','Events','Vision','Artifacts','Feedback']
const siteIds = ['hes-a','hes-b']
const deployment = topology.views.find(view => view.id === 'deployment')!
const deploymentConnections = deployment.links.reduce((count, edge) => count + (
  deployment.facilityNodes.includes(edge.from) || deployment.facilityNodes.includes(edge.to) ? siteIds.length : 1
), 0)
const homeApps = (page: Page) => page.getByRole('dialog',{name:'Modül kataloğu'}).getByRole('navigation', { name: 'Uygulamalar', exact: true })
const scope = (page: Page) => page.getByRole('group', { name: 'Modül kapsamı' }).getByLabel('Tesis', { exact: true })
const facility = (page: Page, id: string) => page.locator('[data-module-site="' + id + '"]')

async function signIn(page: Page, user: 'operator' | 'engineer' = 'operator') {
  const password = user === 'operator' ? process.env.YONT_IO_PILOT_PASSWORD : process.env.YONT_IO_ENGINEER_PASSWORD
  test.skip(process.env.YONT_IO_PLATFORM_E2E !== '1' || !password, 'Requires the running inference-mac platform and this account.')
  await page.goto('/')
  await useTurkish(page)
  await page.getByLabel('Kullanıcı adı').fill(user)
  await page.getByLabel('Parola', { exact: true }).fill(password!)
  await page.getByRole('button', { name: 'Giriş yap' }).click()
  await page.getByRole('button',{name:'Modüllere göz at'}).click()
  await expect(homeApps(page).getByRole('link', { name:'Map', exact:true })).toBeVisible({ timeout: 15000 })
}

async function capture(page: Page, name: string) {
  const dir = process.env.YONT_IO_E2E_CAPTURE
  if (!dir) return
  await mkdir(dir, { recursive: true })
  await page.screenshot({ path: dir + '/' + name + '.png', animations: 'disabled', fullPage: true })
}

test('all ten home modules open both facilities with their own records', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => {
    if (message.type() === 'error' && !/^Failed to load resource: the server responded with a status of 401/.test(message.text())) errors.push(message.text())
  })
  await page.setViewportSize({ width: 1440, height: 900 })
  await signIn(page)
  await expect(homeApps(page).getByRole('link')).toHaveCount(10)
  await expect(page.getByLabel('Tesis', { exact:true })).toHaveCount(0)
  await page.getByRole('dialog').getByRole('link', {name:'Tüm tesisler', exact:true}).click()
  await expect(page.locator('.facility a')).toHaveCount(0)
  await expect(page.locator('.facility time')).toHaveCount(2)
  await (await menuLink(page,'Ana sayfa')).click()
  await expect(page.locator('.atlas-timestamp time')).toBeVisible()
  await capture(page, 'moduller')
  for (const name of apps) {
    await page.getByRole('button',{name:'Modüllere göz at'}).click()
    await homeApps(page).getByRole('link', { name, exact:true }).click()
    if (name === 'Plants') {
      await expect(page.locator('[data-fleet-site]')).toHaveCount(2)
      await (await menuLink(page,'Ana sayfa')).click()
      continue
    }
    await expect(page).toHaveURL(new RegExp('/' + name.toLowerCase() + '$'))
    const breadcrumb = page.getByRole('navigation', { name: 'Gezinme yolu' })
    await expect(breadcrumb.getByText(name, { exact: true })).toHaveAttribute('aria-current', 'page')
    await expect(page.getByRole('main').getByRole('heading', { name, level: 1, exact: true })).toBeVisible()
    await expect(page.getByRole('main').getByRole('heading', { level: 1 })).toHaveCount(1)
    if (name === 'Atlas') {
      await expect(page.locator('.atlas-scene')).toHaveAttribute('data-map-ready','true')
      await page.getByRole('button',{name:'Plants',exact:true}).click()
      for (const id of siteIds) await expect(page.getByRole('dialog').locator('[data-fleet-site="'+id+'"]')).toBeVisible()
      await page.keyboard.press('Escape')
      await (await menuLink(page,'Ana sayfa')).click()
      continue
    }
    if (name === 'Events') {
      await expect(page.getByRole('navigation',{name:'Events sekmeleri'}).getByRole('button',{name:'Events',exact:true})).toHaveAttribute('aria-current','page')
      const plants = page.locator('.ev-tools').getByRole('combobox',{name:'Tesis',exact:true})
      await expect(plants).toHaveValue('')
      const dates = page.locator('.ev-filter-row input[type="datetime-local"]')
      const start = await dates.first().inputValue()
      const end = await dates.last().inputValue()
      for (const id of siteIds) {
        await plants.selectOption(id)
        const result = await page.request.post('/sites/'+id+'/api/v1/events/console/list',{data:{start:start+'Z',end:end+'Z',covers:'overlap',limit:25}})
        expect(result.ok()).toBeTruthy()
        const {items}=await result.json()
        await expect(page.locator('tr[data-alarm]')).toHaveCount(items.length)
        for (const item of items) await expect(page.locator('tr[data-alarm="'+item.alarm_id+'"]')).toHaveAttribute('data-event-site',id)
      }
      await plants.selectOption('')
      await capture(page,'events-ortak')
      await (await menuLink(page,'Ana sayfa')).click()
      continue
    }
    if (name === 'Feedback') {
      const expected: string[] = []
      for (const site of siteIds) {
        const data = await (await page.request.get('/sites/' + site + '/api/v1/feedback?site_id=' + site)).json()
        expected.push(...data.items.map((r: {id:string}) => r.id))
      }
      await expect(page.getByRole('table',{name:'Geri bildirim kayıtları'})).toBeVisible()
      await expect(page.locator('tr[data-feedback]')).toHaveCount(Math.min(30,expected.length))
      await expect(page.getByRole('heading',{name:'Modüle göre'})).toBeVisible()
      await page.getByRole('button',{name:'Kanban',exact:true}).click()
      await expect(page.locator('.fb-lane')).toHaveCount(7)
      await (await menuLink(page,'Ana sayfa')).click()
      continue
    }
    if (name === 'Dataport') {
      await expect(page.getByRole('heading', { name:'Tag ara' })).toBeVisible()
      await expect(page.getByLabel('Veritabanı', { exact:true }).locator('option')).toHaveCount(3)
      await expect(page.getByRole('heading', { name:'Sonuç', exact:true })).toHaveCount(0)
      await page.getByRole('link', { name:'Canlı tesis ölçümleri' }).click()
    }
    if (name === 'Explorer') {
      await expect(page.getByRole('navigation',{name:'Explorer sekmeleri'}).getByRole('button',{name:'Genel bakış'})).toHaveAttribute('aria-current','page')
      await expect(page.getByRole('table',{name:'Tesis envanteri'})).toContainText('Genel toplam')
      for (const id of siteIds) await expect(facility(page,id).first()).toBeVisible()
      await (await menuLink(page,'Ana sayfa')).click()
      continue
    }
    await expect(scope(page)).toHaveValue('')
    await expect(scope(page).locator('option')).toHaveCount(3)
    if (name === 'Map') {
      await expect(page.locator('[data-map-ready="true"]')).toBeVisible()
      await expect(page.locator('.map-list button')).toHaveCount(2)
    } else {
      for (const id of siteIds) {
        const panel = facility(page, id)
        if (name === 'Vision') {
          await expect(page.getByRole('tab', {name:'Tümü',exact:true})).toHaveAttribute('aria-selected','true')
          const response = await page.request.get('/sites/' + id + '/api/v1/vision/displays?site_id=' + id)
          expect(response.ok()).toBeTruthy()
          const { displays } = await response.json()
          await expect(panel).toHaveCount(displays.length)
          for (const display of displays) await expect(panel.filter({hasText:display.title}).first()).toBeVisible()
          continue
        }
        await expect(panel).toBeVisible()
        if (name === 'Plants') await expect(panel.getByRole('link', {name:'Jeneratör 1'})).toBeVisible()
        if (['Dataport','Trend'].includes(name)) {
          await expect(panel.locator('time')).toHaveAttribute('datetime', /T/)
          if (name === 'Trend') await expect(panel.getByRole('group', {name:/UTC/}).locator('svg')).toBeVisible()
          else await expect(panel.locator('tbody tr').first()).toContainText(/PostgreSQL|OPC UA/)
        }
        if (name === 'Feedback' || name === 'Artifacts') {
          const endpoint = name.toLowerCase()
          const response = await page.request.get('/sites/' + id + '/api/v1/' + endpoint + '?site_id=' + id)
          const result = await response.json()
          const items = result.artifacts
          if (items.length) await expect(panel.getByText(items[0].title,{ exact:true }).first()).toBeVisible()
          else await expect(panel.getByText(name === 'Feedback' ? 'Geri bildirim kaydı yok.' : 'Erişilebilir arayüz paketi yok.')).toBeVisible()
        }
      }
      if (name === 'Trend') await capture(page, name.toLowerCase() + '-ortak')
    }
    await (await menuLink(page,'Ana sayfa')).click()
  }
  await page.setViewportSize({ width:390, height:844 })
  await expect(page.locator('.atlas-timestamp time')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await capture(page,'moduller-mobil')
  await page.getByRole('button',{name:'Modüllere göz at'}).click()
  await expect(homeApps(page).getByRole('link')).toHaveCount(10)
  await homeApps(page).getByRole('link',{name:'Events',exact:true}).click()
  await expect(page.getByRole('table',{name:'Alarm açılışları'})).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  expect(errors).toEqual([])
})

test('changing display preferences preserves a draft filter, the route and the loaded facilities', async ({ page }) => {
  await signIn(page)
  await homeApps(page).getByRole('link', { name: 'Trend', exact: true }).click()
  for (const id of siteIds) await expect(facility(page, id).locator('.chart svg')).toBeVisible()
  const route = page.url()
  await page.getByLabel('Kaynak', { exact: true }).fill('pg-report')
  await page.getByRole('switch', { name: 'Türkçe arayüz' }).press('Enter')
  await expect(page.getByLabel('Source', { exact: true })).toHaveValue('pg-report')
  await expect(page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Home' })).toBeVisible()
  for (const id of siteIds) {
    await expect(facility(page, id).getByRole('heading', { name: 'Generator 1 · Active power' })).toBeVisible()
  }
  await page.getByRole('switch', { name: 'Light theme' }).press('Space')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.getByRole('switch', { name: 'Turkish interface' }).click()
  await expect(page.getByLabel('Kaynak', { exact: true })).toHaveValue('pg-report')
  await expect(facility(page, 'hes-a').getByRole('heading', { name: 'Jeneratör 1 · Aktif güç' })).toBeVisible()
  await expect(page).toHaveURL(route)
  await page.reload()
  await expect(page.getByRole('switch', { name: 'Türkçe arayüz' })).toBeChecked()
  await expect(page.getByRole('switch', { name: 'Açık tema' })).toBeChecked()
})

test('in-module selection, query, bookmarks and logout keep the correct facility', async ({ page }) => {
  let logins = 0
  page.on('request', r => { if (r.url().endsWith('/session/login')) logins++ })
  await signIn(page)
  await homeApps(page).getByRole('link',{name:'Trend',exact:true}).click()
  await page.getByLabel('Sinyal', {exact:true}).selectOption('bearing_temperature')
  await page.getByLabel('Kaynak', {exact:true}).fill('pg-report')
  await page.getByRole('button',{name:'Sorgula'}).click()
  for (const id of siteIds) {
    await expect(facility(page,id).getByRole('heading',{name:'Jeneratör 1 · Yatak sıcaklığı'})).toBeVisible()
    await expect(facility(page,id).locator('time')).toHaveAttribute('datetime', /T/)
  }
  await scope(page).selectOption('hes-b')
  await expect(page).toHaveURL(/\/trend\?.*site=hes-b/)
  await expect(page).toHaveURL(/signal=bearing_temperature/)
  await page.reload()
  await expect(scope(page)).toHaveValue('hes-b')
  await (await menuLink(page,'Events')).click()
  await expect(page).toHaveURL(/\/events$/)
  await page.locator('.ev-tools').getByRole('combobox',{name:'Tesis',exact:true}).selectOption('hes-b')
  await page.getByRole('combobox',{name:'Tarih aralığı',exact:true}).selectOption('30d')
  const bLink = page.locator('tr[data-event-site="hes-b"] a.ev-event-link').first()
  const details = await bLink.getAttribute('href')
  await bLink.click()
  await expect(page).toHaveURL(url => url.pathname + url.search === details)
  await expect(page.getByRole('button',{name:'Events listesine dön'})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Alarm geçmişi'})).toBeVisible()
  const aTab = await page.context().newPage()
  await aTab.goto('/?site=hes-a')
  await expect(aTab.getByTestId('power-source-time')).toHaveAttribute('data-epoch','normal-a-v1')
  await expect(scope(page)).toHaveValue('hes-b')
  await (await menuLink(page,'Plants')).click()
  await page.locator('[data-fleet-site="hes-b"]').getByRole('link',{name:/Dijital ikiz/}).click()
  await expect(page.locator('[data-scene-ready="true"]')).toBeVisible()
  await scope(page).selectOption('')
  await expect(page.getByRole('region',{name:'Plants',exact:true})).toBeVisible()
  await (await menuLink(page,'Map')).click()
  await expect(page).toHaveURL(/\/map$/)
  await scope(page).selectOption('hes-b')
  await expect(page.locator('.map-list button')).toHaveCount(1)
  await expect(page.locator('.map-list button')).toHaveText(/HES B/)
  await page.getByRole('button', {name:/Kullanıcı menüsü/}).click()
  await page.getByLabel('Oturumu kapat').click()
  await expect(page.getByRole('heading', {name:'Operasyon portalına giriş'})).toBeVisible()
  for (const id of siteIds) expect((await aTab.request.get('/sites/' + id + '/api/v1/assets')).status()).toBe(401)
  await aTab.close()
  expect(logins).toBe(1)
})

test('engineer compares management metrics from both facilities and opens scoped settings', async ({ page }) => {
  await signIn(page,'engineer')
  const snapshots = Promise.all(siteIds.map(async site => {
    const read = (section: string) => page.waitForResponse(response =>
      new URL(response.url()).pathname === '/sites/' + site + '/api/v1/admin/' + section && response.ok()
    ).then(response => response.json())
    const [usage, system] = await Promise.all([read('usage'), read('system')])
    return { site, usage, system }
  }))
  await homeApps(page).getByRole('link',{name:'Yönetim',exact:true}).click()
  await expect(page).toHaveURL(/\/admin$/)
  const tabs = page.getByRole('navigation',{name:'Yönetim sekmeleri'})
  const users = page.getByRole('table',{name:'Tesis bazında etkin kullanıcılar'})
  const moduleTotals = new Map<string, number>()
  let actions = 0, sources = 0
  for (const { site, usage, system } of await snapshots) {
    for (const record of usage.items) {
      actions += record.actions
      moduleTotals.set(record.module, (moduleTotals.get(record.module) || 0) + record.actions)
    }
    sources += system.items.filter((item: {active: boolean}) => item.active).length
    const name = site === 'hes-a' ? 'HES A' : 'HES B'
    await expect(users.getByRole('row').filter({ has: page.getByRole('rowheader',{name,exact:true}) }).getByRole('cell'))
      .toHaveText([String(usage.daily_active), String(usage.weekly_active)])
    await expect(facility(page,site).getByRole('link',{name:name + ' sistemini aç'})).toBeVisible()
  }
  await expect(page.locator('.summary-band dd')).toHaveText(['2', String(sources), actions.toLocaleString('tr-TR')])
  const chart = page.getByRole('region',{name:'Modül kullanımı'})
  await expect(chart.locator('summary > strong')).toHaveText([...moduleTotals.values()].sort((a,b) => b-a).slice(0,5).map(n => n.toLocaleString('tr-TR')))
  await chart.locator('summary').first().focus()
  await chart.locator('summary').first().press('Enter')
  await expect(chart.locator('details[open] li')).toHaveCount(2)
  await chart.locator('summary').first().press('Enter')
  await page.getByRole('heading',{name:'Yönetim',exact:true}).click()
  await capture(page,'yonetim-genel-bakis')
  await facility(page,'hes-b').getByRole('link',{name:'HES B sistemini aç'}).click()
  await expect(page).toHaveURL(/\/admin\/system\?.*site=hes-b/)
  await expect(scope(page)).toHaveValue('hes-b')
  await expect(page.getByText('Veritabanı', { exact:true }).first()).toBeVisible()
  await tabs.getByRole('link',{name:'Portal',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Portal tercihleri'})).toBeVisible()
  await expect(page.locator('.target-site')).toHaveText('HES B')
  await page.reload()
  await expect(scope(page)).toHaveValue('hes-b')
  await tabs.getByRole('link',{name:'Sistem',exact:true}).click()
  await scope(page).selectOption('')
  for (const id of siteIds) await expect(facility(page,id).getByRole('columnheader',{name:'Veritabanı boyutu'})).toBeVisible()
  await tabs.getByRole('link',{name:'Kullanım',exact:true}).click()
  for (const id of siteIds) await expect(facility(page,id).getByRole('columnheader',{name:'İşlem sayısı'})).toBeVisible()
  await tabs.getByRole('link',{name:'Erişim',exact:true}).click()
  for (const id of siteIds) await expect(facility(page,id).getByRole('columnheader',{name:'Roller'})).toBeVisible()
  await tabs.getByRole('link',{name:'Geliştirme',exact:true}).click()
  for (const id of siteIds) await expect(facility(page,id).getByRole('columnheader',{name:'Koltuk tahsisi'})).toBeVisible()
  await page.getByRole('button', {name:/Kullanıcı menüsü/}).click()
  await page.getByLabel('Oturumu kapat').click()
})

test('live facility MQTT and pending readings match the overview and system tables', async ({page}) => {
  type Reading = { target:string; status:string; reading:number; observed_at:string }
  const offline = (process.env.YONT_IO_EXPECT_UNREACHABLE_MQTT || '').split(',').filter(Boolean)
  expect(offline.every(site => siteIds.includes(site))).toBe(true)
  const samples: {view:string; at:string; site:string; broker:Reading; queues:Reading[]; total:number}[] = []
  const systemResponse = (site:string) => page.waitForResponse(r =>
    new URL(r.url()).pathname === '/sites/' + site + '/api/v1/admin/system' && r.ok())
  async function readings(response: Awaited<ReturnType<typeof systemResponse>>, site:string, view:string) {
    const body = await response.json()
    expect(body.site_id).toBe(site)
    const topology:Reading[] = body.topology
    const broker = topology.find(r => r.target === 'MQTT bağlantısı')!
    const queues = topology.filter(r => r.target.startsWith('Bekleyen ölçümler · '))
    expect(queues.map(r => r.target).sort()).toEqual(['Bekleyen ölçümler · opcua-report','Bekleyen ölçümler · pg-report'])
    expect(broker.reading).toBe(offline.includes(site) ? 0 : 1)
    for (const row of [broker, ...queues]) {
      expect(row.status).toBe(row === broker && offline.includes(site) ? 'Erişilemiyor' : 'Güncel')
      expect(Number.isSafeInteger(row.reading) && row.reading >= 0).toBe(true)
      const age = Date.now() - Date.parse(row.observed_at)
      expect(age).toBeGreaterThanOrEqual(-1000)
      expect(age).toBeLessThan(30000)
    }
    const total = queues.reduce((sum,r) => sum + r.reading, 0)
    if (offline.includes(site)) expect(total).toBeGreaterThan(0)
    samples.push({view, at:new Date().toISOString(), site, broker, queues, total})
    return {broker, queues, total}
  }
  await signIn(page,'engineer')
  for (const step of ['open','refresh']) {
    if (step === 'refresh') {
      await Promise.all(samples.map(({site,queues}) => expect.poll(async () => {
        const response = await page.request.get('/sites/' + site + '/api/v1/admin/system')
        const data = await response.json()
        const next = data.topology.find((r:Reading) => r.target === queues[0].target)
        return Date.parse(next?.observed_at)
      }, { timeout:12000 }).toBeGreaterThan(Date.parse(queues[0].observed_at))))
    }
    const replies = Promise.all(siteIds.map(systemResponse))
    if (step === 'open') await homeApps(page).getByRole('link',{name:'Yönetim',exact:true}).click()
    else await page.getByRole('button',{name:'Yenile',exact:true}).click()
    const results = await replies
    for (const [i, id] of siteIds.entries()) {
      const { total, queues } = await readings(results[i], id, 'overview-' + step)
      if (step === 'refresh') {
        const previous = samples.find(s => s.site === id && s.view === 'overview-open')!
        expect(Date.parse(queues[0].observed_at)).toBeGreaterThan(Date.parse(previous.queues[0].observed_at))
      }
      const row = facility(page,id)
      await expect(row.locator('[data-state]')).toHaveText(offline.includes(id) ? 'Erişilemiyor' : 'Erişilebilir')
      await expect(row.getByRole('cell').nth(2).locator('span').last()).toHaveText(total.toLocaleString('tr-TR'))
    }
    await capture(page, step === 'open' ? 'yonetim-tesis-izleme-ilk' : 'yonetim-tesis-izleme')
  }
  for (const id of siteIds) {
    const reply = systemResponse(id)
    await page.goto('/admin/system?site=' + id)
    const { broker, queues } = await readings(await reply, id, 'system')
    await expect(scope(page)).toHaveValue(id)
    const table = page.getByRole('region',{name:'Tesis izleme',exact:true})
    for (const reading of [broker, ...queues]) {
      const cells = table.getByRole('row').filter({has:page.getByRole('cell',{name:reading.target,exact:true})}).getByRole('cell')
      await expect(cells.nth(1)).toHaveText(reading.status)
      await expect(cells.nth(2)).toHaveText(String(reading.reading))
    }
  }
  if (process.env.YONT_IO_E2E_CAPTURE) {
    await writeFile(process.env.YONT_IO_E2E_CAPTURE + '/yonetim-tesis-izleme.json', JSON.stringify(samples,null,2) + '\n')
  }
  await page.getByRole('button', {name:/Kullanıcı menüsü/}).click()
  await page.getByLabel('Oturumu kapat').click()
})

test('management keeps partial monitoring unknown and refreshes the missing facility', async ({page}) => {
  let unavailable = true
  await page.route('**/sites/hes-b/api/v1/admin/system?*', async r => {
    if (unavailable) await r.fulfill({ status: 503, json: {} })
    else await r.continue()
  })
  await signIn(page,'engineer')
  await page.goto('/admin')
  await expect(page.getByRole('status').filter({hasText:'HES B'})).toContainText('Sistem verileri alınamadı')
  await expect(page.locator('.summary-band dd').nth(1)).toHaveText('—')
  await expect(facility(page,'hes-b')).toContainText('Sayı bilinmiyor')
  await expect(facility(page,'hes-a').getByRole('link')).toBeVisible()
  unavailable = false
  await page.getByRole('button',{name:'Yenile',exact:true}).click()
  await expect(page.locator('.summary-band dd').nth(1)).toHaveText(/^\d+$/)
  await expect(page.getByText(/Sistem verileri alınamadı/)).toHaveCount(0)
})

test('management separates a mismatched usage response and per-facility administration roles', async ({page}) => {
  await page.route('**/sites/hes-b/api/v1/session', async route => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...await response.json(), roles:['fde'] } })
  })
  await page.route('**/sites/hes-b/api/v1/admin/usage?*', async route => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...await response.json(), site_id:'hes-a' } })
  })
  const bAccessReads: string[] = []
  page.on('request', r => { if (r.url().includes('/sites/hes-b/api/v1/admin/access')) bAccessReads.push(r.url()) })
  await signIn(page,'engineer')
  await page.goto('/admin')
  await expect(page.getByText(/Yanıtın tesis kimliği eşleşmedi/)).toBeVisible()
  await expect(page.locator('.summary-band dd').last()).toHaveText('—')
  const chart = page.getByRole('region',{name:'Modül kullanımı'})
  await expect(chart.getByRole('list',{name:'Grafikteki tesisler'}).getByRole('listitem')).toHaveText(['HES A'])
  await expect(chart.locator('summary').first()).toBeVisible()
  await page.getByRole('link',{name:'Erişim',exact:true}).click()
  await expect(facility(page,'hes-a').getByRole('columnheader',{name:'Roller'})).toBeVisible()
  await expect(facility(page,'hes-b')).toHaveCount(0)
  await page.goto('/admin/access?site=hes-b')
  await expect(page.getByText('Bu bölüm için yönetici yetkisi gerekli.')).toBeVisible()
  await expect(scope(page)).toHaveValue('hes-b')
  await expect(page.getByRole('link',{name:'Erişim',exact:true})).toHaveCount(0)
  expect(bAccessReads).toEqual([])
})

test('mobile management shows both plants and operator access stays scoped', async ({page}) => {
  await signIn(page,'engineer')
  await page.setViewportSize({width:390,height:844})
  await page.goto('/admin')
  await expect(facility(page,'hes-b').getByRole('link')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await capture(page,'yonetim-mobil')
  await scope(page).selectOption('hes-a')
  await expect(facility(page,'hes-b')).toHaveCount(0)
  await expect(page.locator('.summary-band dd').first()).toHaveText('1')
  await page.getByRole('button', {name:/Kullanıcı menüsü/}).click()
  await page.getByLabel('Oturumu kapat').click()
  await expect(page.getByLabel('Kullanıcı adı')).toBeVisible()
  await page.setViewportSize({width:1440,height:1000})
  await signIn(page)
  await expect(homeApps(page).getByRole('link',{name:'Yönetim',exact:true})).toHaveCount(0)
  const adminReads: string[] = []
  page.on('request', r => { if (r.url().includes('/api/v1/admin/')) adminReads.push(r.url()) })
  await page.goto('/admin')
  await expect(page.getByText('Yönetim paneline erişim yetkiniz yok.')).toBeVisible()
  await page.goto('/admin/portal?site=hes-b')
  await expect(page.getByText('Yönetim paneline erişim yetkiniz yok.')).toBeVisible()
  await page.goto('/admin/topology')
  await expect(page.getByText('Yönetim paneline erişim yetkiniz yok.')).toBeVisible()
  await expect(page.locator('.diagram-board')).toHaveCount(0)
  expect(adminReads).toEqual([])
})

test('a site with an unavailable or disabled module does not hide the other site', async ({ page }) => {
  let trendEnabled = false
  await page.route('**/sites/hes-b/api/v1/modules', async r => {
    const response = await r.fetch()
    const body = await response.json()
    await r.fulfill({ response, json: { ...body, modules: body.modules.filter((m: {id: string}) => trendEnabled || m.id !== 'trend') } })
  })
  await signIn(page)
  await homeApps(page).getByRole('link', {name:'Trend',exact:true}).click()
  await expect(facility(page,'hes-a').locator('time')).toBeVisible()
  await expect(facility(page,'hes-b')).toHaveCount(0)
  await expect(scope(page).locator('option')).toHaveCount(2)
  trendEnabled = true
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await expect(facility(page,'hes-b').locator('time')).toBeVisible()
  await page.route('**/sites/hes-b/api/v1/events/console/list', r => r.fulfill({status:503,json:{}}))
  await (await menuLink(page,'Events')).click()
  await expect(page.locator('.ev-attention')).toContainText('Veri alınan tesislerde')
  await expect(page.locator('.ev-console').getByRole('alert').filter({hasText:'HES B'})).toBeVisible()
  await page.unrouteAll({ behavior:'wait' })
  await page.goto('/events?site=unassigned')
  await expect(page.getByRole('alert')).toHaveText('Seçilen tesise erişiminiz yok.')
  await expect(page.locator('[data-module-site]')).toHaveCount(0)
})

test('topology draws the two facilities separately and preserves the selected flow', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await signIn(page,'engineer')
  await homeApps(page).getByRole('link',{name:'Yönetim',exact:true}).click()
  await page.getByRole('navigation',{name:'Yönetim sekmeleri'}).getByRole('link',{name:'Topoloji'}).click()
  const board = page.getByRole('group',{name:'Etkileşimli topoloji çizimi'})
  const inspector = page.getByRole('region',{name:'Bileşen ayrıntıları'})
  const views = page.getByRole('group',{name:'Topoloji görünümleri'})
  await expect(board.locator('.wires > path')).toHaveCount(deploymentConnections)
  await expect(page.locator('[data-topology-site] time')).toHaveCount(2)
  await capture(page,'topoloji-yerlesim')
  await board.getByRole('button',{name:'HES B · Tesis API’si',exact:true}).press('Enter')
  await expect(inspector.getByRole('heading')).toHaveText('HES B · Tesis API’si')
  await expect(inspector.getByRole('button',{name:/HES B · Ölçüm geçmişi/})).toBeVisible()
  await expect(inspector.getByRole('button',{name:/HES A/})).toHaveCount(0)
  await page.locator('.edge-list summary').click()
  await expect(page.locator('.edge-list li')).toHaveCount(deploymentConnections)
  await expect(page.locator('.edge-list li').filter({hasText:/HES A.*HES B|HES B.*HES A/})).toHaveCount(0)
  await views.getByRole('button',{name:'Ölçüm akışı'}).click()
  await expect(board.locator('.wires > path')).toHaveCount(topology.views.find(view => view.id === 'measurements')!.links.length)
  await board.getByRole('button',{name:'MQTT broker',exact:true}).click()
  await expect(inspector).toContainText('Teslim kuyruğu')
  await expect(inspector).toContainText('Ölçüm geçmişi')
  await expect(page.locator('[data-topology-site] time')).toHaveCount(2)
  await capture(page,'topoloji-olcum')
  await scope(page).selectOption('hes-b')
  await expect(views.getByRole('button',{name:'Ölçüm akışı'})).toHaveAttribute('aria-pressed','true')
  await expect(page.locator('[data-topology-site]')).toHaveCount(1)
  await expect(page.locator('[data-topology-site="hes-b"] time')).toBeVisible()
  await views.getByRole('button',{name:'Yerleşim',exact:true}).click()
  await expect(board.getByRole('button',{name:/HES A/})).toHaveCount(0)
  await expect(board.getByRole('button',{name:/HES B/})).toHaveCount(deployment.facilityNodes.length)
  await scope(page).selectOption('')
  await views.getByRole('button',{name:'Donanım',exact:true}).click()
  await expect(board.locator('.wires > path[stroke-dasharray]')).toHaveCount(1)
  await board.getByRole('button',{name:'Test broker’ı',exact:true}).click()
  await expect(inspector).toContainText('özel yük denemesinde')
  await expect(page.locator('[data-topology-site] time')).toHaveCount(2)
  await capture(page,'topoloji-donanim')
  await views.getByRole('button',{name:'Depolama',exact:true}).click()
  await board.getByRole('button',{name:'Kullanım önbelleği'}).click()
  await expect(inspector).toContainText('30 saniye')
  await views.getByRole('button',{name:'İzleme',exact:true}).click()
  await board.getByRole('button',{name:'Sistem API’si'}).click()
  await expect(inspector).toContainText('Son 30 saniyede')
  await page.getByRole('switch',{name:'Türkçe arayüz'}).click()
  await expect(page.getByRole('heading',{name:'System topology'})).toBeVisible()
  await expect(page.getByRole('region',{name:'Component details'})).toContainText('last 30 seconds')
  await page.reload()
  await expect(page.getByRole('group',{name:'Topology views'}).getByRole('button',{name:'Monitoring'})).toHaveAttribute('aria-pressed','true')
  expect(errors).toEqual([])
})

test('topology on mobile keeps its diagram usable when facility readings are stale or missing', async ({ page }) => {
  await page.setViewportSize({width:390,height:844})
  await signIn(page,'engineer')
  let scenario = 'stale'
  await page.route('**/sites/hes-b/api/v1/admin/system?*', async route => {
    const real = await route.fetch()
    const body = await real.json()
    if (scenario === 'mismatch') body.site_id = 'hes-a'
    if (scenario === 'stale') {
      for (const row of body.topology) row.observed_at = new Date(Date.now() - 90000).toISOString()
    }
    await route.fulfill({response:real,json:body})
  })
  await page.goto('/admin/topology?view=measurements')
  const a = page.locator('[data-topology-site="hes-a"]'), b = page.locator('[data-topology-site="hes-b"]')
  await expect(a.locator('time')).toBeVisible()
  await expect(b.locator('time')).toBeVisible()
  await expect(b.getByText('İzlenemiyor',{exact:true})).toHaveCount(2)
  scenario = 'mismatch'
  await page.getByRole('button',{name:'Yenile',exact:true}).click()
  await expect(b).toContainText('Yanıtın tesis kimliği eşleşmedi.')
  await expect(b.locator('time')).toHaveCount(0)
  await expect(a.locator('time')).toBeVisible()
  scenario = 'healthy'
  await page.getByRole('button',{name:'Yenile',exact:true}).click()
  await expect(b.locator('time')).toBeVisible()
  const graph = page.getByRole('group',{name:'Etkileşimli topoloji çizimi'})
  await graph.getByRole('button',{name:'HTTPS geçidi'}).click()
  await expect(page.getByRole('heading',{name:'HTTPS geçidi'})).toBeFocused()
  await page.getByRole('button',{name:'Çizime dön'}).click()
  await expect(graph.getByRole('button',{name:'HTTPS geçidi'})).toBeFocused()
  await page.getByRole('switch',{name:'Açık tema'}).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme','light')
  await expect(page.locator('.wires')).toBeHidden()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await capture(page,'topoloji-mobil')
  await page.unrouteAll({behavior:'wait'})
})
