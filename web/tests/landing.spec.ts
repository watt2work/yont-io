import { expect, test, type Page } from '@playwright/test'
import { menuLink } from './shared-facilities'

const ids = ['map','atlas','plants','explorer','dataport','trend','events','vision','artifacts','feedback']
const clock = new Date().toISOString()

async function platform(page: Page, admin = false) {
  await page.addInitScript(() => {
    if (!localStorage.getItem('yont-io.language')) localStorage.setItem('yont-io.language', 'en')
  })
  const user = { subject:'casey', display_name:'Casey Lin', roles:admin ? ['admin'] : ['operator'], sites:['hes-a','hes-b'],
    enterprise:'yont.io', equipment_ids:null, synthetic:true }
  const names: Record<string,string> = { 'hes-a':'HES A', 'hes-b':'HES B' }
  let layout = {}, revision = 1, online = true
  await page.route('**/api/v1/**', async route => {
    const request = route.request(), path = new URL(request.url()).pathname
    const parts = path.split('/'), site = parts[1] === 'sites' ? parts[2] : ''
    const resource = path.slice(path.indexOf('/api/v1') + 7)
    const send = (json:unknown,status=200) => route.fulfill({status,json})
    if (resource === '/session/providers') return send({mode:'pilot'})
    if (resource === '/session') return send(site ? {...user,site_id:site,sites:[site]} : {...user,site_catalog:names})
    if (resource === '/santralpilot') return send({access:'none',admin:false,workers:[],readings:[],runs:[],latest_trial:null,server_time:clock})
    if (resource === '/session/portal') {
      if (!online) return send({},503)
      if (request.method() === 'PUT') {
        const update = request.postDataJSON()
        if (!admin || update.revision !== revision) return send({},admin ? 409 : 403)
        layout = update.layout; revision++
      }
      return send({database:'yont_io_platform',layout,revision})
    }
    if (resource === '/artifact-cards') return send({cards:[]})
    if (resource === '/artifacts') return send({artifacts:[]})
    if (resource === '/modules') return send({modules:ids.map(id=>({id,name:id,route:'/'+id}))})
    if (resource === '/assets') return send({assets:[
      {id:site,kind:'site',name:names[site],site_id:site,latitude:41,longitude:36},
      {id:'generator-1',kind:'generator',name:'Jeneratör 1',site_id:site,signals:['active_power'],latitude:41,longitude:36},
    ]})
    if (resource === '/series/query') return send({samples:[{source:'pg-report',source_time:clock,record_id:'m1',
      normalized_unit:'MW',normalized_value:site==='hes-a'?41:53,quality:'good',revision:1}]})
    return send({})
  })
  return { disconnect:()=>{online=false}, reconnect:()=>{online=true} }
}
const browse = (page:Page) => page.getByRole('button',{name:'Browse modules'}).click()
const account = (page:Page) => page.getByRole('button',{name:/User menu/}).click()

test('all facilities shows each site while another reading crosses the refresh interval', async ({page}) => {
  await platform(page)
  await page.clock.install()
  let release!: () => void
  const delayed = new Promise<void>(resolve => { release = resolve })
  const queries: {start?:string;end?:string}[] = []
  await page.route('**/sites/hes-b/api/v1/series/query', async route => {
    if (route.request().headers()['x-yont-io-module'] === 'facilities') {
      queries.push(route.request().postDataJSON())
      await delayed
    }
    await route.fallback()
  })
  try {
    await page.goto('/santralpilot?lang=tr')
    await (await menuLink(page,'Tüm tesisler')).click()
    const ready = page.locator('.facility[data-site="hes-a"]')
    const waiting = page.locator('.facility[data-site="hes-b"]')
    await expect.poll(() => queries.length).toBe(1)
    await expect(ready.locator('time')).toBeVisible()
    await expect(waiting.getByText('Erişilebilir ekipman')).toBeVisible()
    await expect(waiting.getByRole('status')).toContainText('Ölçüm yükleniyor')
    await page.clock.fastForward(16000)
    release()
    await expect(waiting.locator('time')).toBeVisible()
    expect(queries).toHaveLength(1)
    expect(Date.parse(queries[0].end!) - Date.parse(queries[0].start!)).toBeGreaterThan(0)
    await expect(waiting.locator('.facility-reading')).toContainText('53')
  } finally { release() }
})

test('all facilities keeps equipment visible on measurement failure and retries only that site', async ({page}) => {
  await platform(page)
  await page.setViewportSize({width:320,height:700})
  await page.clock.install()
  let mode: 'offline' | 'online' | 'denied' = 'offline'
  let healthyRequests = 0
  await page.route('**/sites/hes-a/api/v1/series/query', async route => {
    healthyRequests++
    await route.fallback()
  })
  await page.route('**/sites/hes-b/api/v1/series/query', async route => {
    if (mode === 'online') await route.fallback()
    else await route.fulfill({ status:mode === 'denied' ? 403 : 503, json:{} })
  })
  await page.goto('/facilities?lang=en')
  const ready = page.locator('.facility[data-site="hes-a"]')
  const faulty = page.locator('.facility[data-site="hes-b"]')
  await expect(ready.locator('time')).toBeVisible()
  await expect(faulty.getByText('Accessible equipment')).toBeVisible()
  await expect(faulty.getByRole('status')).toContainText('503')
  const beforeRetry = healthyRequests
  mode = 'online'
  await faulty.getByRole('button',{name:'Try again'}).click()
  await expect(faulty.locator('time')).toBeVisible()
  expect(healthyRequests).toBe(beforeRetry)
  mode = 'denied'
  await page.clock.fastForward(16000)
  await expect(faulty).toHaveCount(0)
  await expect(ready.locator('time')).toBeVisible()
})

test('all facilities times out a stalled site and recovers on retry', async ({page}) => {
  await platform(page)
  await page.clock.install()
  let release!: () => void
  const stalled = new Promise<void>(resolve => { release = resolve })
  let attempts = 0
  await page.route('**/sites/hes-b/api/v1/series/query', async route => {
    if (route.request().headers()['x-yont-io-module'] === 'facilities' && ++attempts === 1) await stalled
    await route.fallback()
  })
  try {
    await page.goto('/facilities?lang=tr')
    const card = page.locator('.facility[data-site="hes-b"]')
    await expect.poll(() => attempts).toBe(1)
    await page.clock.fastForward(31000)
    await expect(card.getByRole('status')).toContainText('Hizmet zamanında yanıt vermedi.')
    await expect(card.getByText('Erişilebilir ekipman')).toBeVisible()
    await card.getByRole('button',{name:'Yeniden dene'}).click()
    await expect(card.locator('time')).toBeVisible()
    expect(attempts).toBe(2)
  } finally { release() }
})

test('home leads with hydro and opens both of İrem’s representative battery models',async({page})=>{
  test.setTimeout(90000)
  await page.route('**/api/v1/session/providers',route=>route.fulfill({json:{mode:'pilot',methods:['email','google']}}))
  await page.route('**/api/v1/session',route=>route.fulfill({status:401,json:{}}))
  const access:string[]=[]
  page.on('request',r=>{if(/\/sites\/|\/api\/v1\/(series|assets|santralpilot\/runs)/.test(new URL(r.url()).pathname))access.push(r.url())})
  await page.goto('/?lang=tr')
  const entry=page.locator('.pilot-entry')
  await expect(page.locator('.project-intro').getByRole('img',{name:'Hidroelektrik santralinin temsili kesiti'})).toBeVisible()
  const links=entry.getByRole('link')
  await expect(links.first()).toHaveText('Havzayı incele')
  await entry.getByRole('link',{name:'İrem’in batarya dijital ikizleri'}).click()
  await expect(page).toHaveURL(/\/twins\/battery/)
  const pageBody=page.getByRole('region',{name:'İrem’in batarya dijital ikizleri'})
  // The storage plant twin is the page's only model; the solar plant's battery opens the same twin.
  await expect(pageBody.getByRole('link',{name:/Konya/})).toHaveCount(0)
  // The public demonstration must start with its representative plant, including on a shared browser.
  await page.evaluate(()=>localStorage.setItem('bess-twin.v1.plant',JSON.stringify({name:'PRIVATE-QA-PLANT'})))
  await pageBody.getByRole('button',{name:'Depolama tesisi modelini aç'}).click()
  await expect(pageBody.locator('.storage-twin')).toBeVisible({timeout:15000})
  await expect(pageBody.locator('.storage-twin h1')).not.toHaveText('PRIVATE-QA-PLANT')
  await page.locator('button[data-preference="language"]').click()
  await expect(page.getByRole('region',{name:'İrem’s battery digital twins'}).locator('.storage-twin')).toBeVisible()
  await page.getByRole('link',{name:'Home',exact:true}).click()
  await expect(page).toHaveURL(/\/\?lang=en/)
  expect(access).toEqual([])
})

test('the public sign-in screen links to the AI trial without bypassing access', async ({page}) => {
  await page.route('**/api/v1/session/providers', route => route.fulfill({json:{mode:'pilot',methods:['email','google']}}))
  await page.route('**/api/v1/session', route => route.fulfill({status:401,json:{}}))
  await page.goto('/?lang=en')
  await expect(page.getByRole('heading',{name:'SantralPilot AI',exact:true})).toBeVisible()
  await page.getByRole('button',{name:'Request a demo'}).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('heading',{name:'Request a SantralPilot AI demo'})).toBeVisible()
  await dialog.getByLabel('Email address').fill('demo@example.test')
  let attempts = 0
  await page.route('**/api/v1/santralpilot/demo-requests', route => {
    expect(route.request().postDataJSON()).toEqual({email:'demo@example.test',language:'en'})
    return ++attempts === 1 ? route.fulfill({status:503,json:{}}) : route.fulfill({json:{status:'sent'}})
  })
  await dialog.getByRole('button',{name:'Send request'}).click()
  await expect(dialog.getByRole('alert')).toBeVisible()
  await expect(dialog.getByLabel('Email address')).toHaveValue('demo@example.test')
  await dialog.getByRole('button',{name:'Send request'}).click()
  await expect(dialog.getByRole('status')).toHaveText('Your demo request has been sent.')
  await page.keyboard.press('Escape')
  await page.getByRole('link',{name:'Open the trial'}).click()
  await expect(page.locator('.pilot-entry .case-link')).toHaveAttribute('href','/santralpilot/basin?lang=en')
})

test('the featured SantralPilot AI trial opens from the home and the mobile navigation', async ({page}) => {
  await platform(page)
  await page.goto('/?lang=tr')
  const entry = page.getByRole('region',{name:'SantralPilot AI',exact:true})
  await expect(entry).toBeVisible()
  await expect(entry.getByRole('link',{name:'İrem’in batarya dijital ikizleri'})).toHaveAttribute('href','/twins/battery?lang=tr')
  await expect(entry.locator('img')).toBeVisible()
  await expect(entry.getByRole('button',{name:'Demo talep edin'})).toBeVisible()
  await entry.getByRole('link',{name:'Denemeyi aç'}).focus()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/santralpilot/)
  await expect(page.getByRole('heading',{name:'SantralPilot AI Denemesi',exact:true})).toBeVisible()
  await page.locator('button[data-preference="language"]').click()
  await expect(page.getByRole('heading',{name:'SantralPilot AI Trial',exact:true})).toBeVisible()
  await page.setViewportSize({width:320,height:700})
  await page.getByRole('button',{name:'Menu',exact:true}).click()
  await expect(page.locator('#app-sidebar').getByRole('link',{name:'SantralPilot AI Trial'})).toHaveAttribute('aria-current','page')
})

test('the module menu shows progress while facility permissions are loading', async ({page}) => {
  await platform(page,true)
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/v1/modules', async route => { await pending; await route.fallback() })
  await page.goto('/')
  await browse(page)
  const catalog = page.getByRole('dialog',{name:'Module catalog'}).getByRole('navigation',{name:'Applications',exact:true})
  try {
    await expect(catalog.getByRole('link',{name:'Administration'})).toBeVisible()
    await expect(catalog.getByRole('status')).toHaveText('Loading modules…')
  } finally {
    release()
  }
  await expect(catalog.getByRole('link',{name:'Map',exact:true})).toBeVisible()
  await expect(catalog.getByRole('status')).toHaveCount(0)
})

test('fits the viewport and opens Atlas for the facility shown in the preview', async ({page}) => {
  await platform(page); await page.goto('/')
  await expect(page.locator('.atlas-reading')).toContainText('41 MW')
  await page.getByRole('switch',{name:'Turkish interface'}).click()
  for (const [width,height] of [[1920,1080],[1536,1024],[1024,600],[768,1024],[390,844],[320,568],[844,390],[568,320],[320,480],[540,720],[480,270],[320,240],[256,400]]) {
    await page.setViewportSize({width,height})
    expect(await page.evaluate(() => {
      const root = document.documentElement
      const main = document.querySelector('.landing-workspace')!.getBoundingClientRect()
      const body = document.querySelector('.landing-grid')!.getBoundingClientRect()
      const menu = document.querySelector('.menu-trigger')!.getBoundingClientRect()
      const tour = document.querySelector('.avatar')!.getBoundingClientRect()
      const issues = []
      if (body.top < main.top-1 || body.bottom > main.bottom+1) issues.push('hero outside main')
      if (menu.right > tour.left+1) issues.push('navigation overlap')
      if (root.scrollWidth > innerWidth || root.scrollHeight > innerHeight) issues.push('document ' + root.scrollWidth + '×' + root.scrollHeight)
      for (const selector of ['.portal-nav','.landing-title-row','.browse-cta','.quick-links','.atlas-portal']) {
        const box = document.querySelector(selector)!.getBoundingClientRect()
        if (box.left < -1 || box.right > innerWidth+1 || box.top < -1 || box.bottom > innerHeight+1) issues.push(selector+' '+[box.left,box.top,box.right,box.bottom].join(','))
      }
      return issues
    }),width+'×'+height).toEqual([])
  }
  await page.getByRole('switch',{name:'Türkçe arayüz'}).click()
  await page.getByLabel('Atlas facility').selectOption('hes-b')
  await expect(page.locator('.atlas-reading')).toContainText('53 MW')
  await page.getByRole('link',{name:'yont.io Atlas · HES B'}).click()
  await expect(page).toHaveURL(/\/atlas\?site=hes-b&equipment=generator-1/)
  await expect(page.locator('.atlas-live')).toContainText('53 MW')
})

test('the changelog, tour, profile and the real connection state are accessible', async ({page}) => {
  const db = await platform(page)
  await page.goto('/')
  // Version and tour live in the user menu now: the footer and the separate top bar buttons are gone.
  await account(page)
  await page.getByRole('dialog').getByRole('button',{name:/Changelog/}).click()
  await expect(page.getByRole('dialog')).toContainText('v0.5.0')
  await page.keyboard.press('Escape')
  await account(page)
  await page.getByRole('dialog').getByRole('button',{name:'Take a tour'}).click()
  await page.getByRole('button',{name:'Next'}).click()
  await expect(page.getByRole('dialog')).toContainText('Module catalog')
  await page.getByRole('button',{name:'Next'}).click()
  await page.getByRole('button',{name:'Go to home'}).click()
  await account(page)
  await expect(page.getByRole('dialog').getByRole('link',{name:'Administration'})).toHaveCount(0)
  await page.getByRole('button',{name:'Profile'}).click()
  await expect(page.getByRole('dialog')).toContainText('Casey Lin')
  await page.keyboard.press('Escape')
  const indicator = page.locator('.db-indicator')
  await expect(indicator).toHaveAttribute('data-status','online')
  db.disconnect(); await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')))
  await expect(indicator).toHaveAttribute('data-status','offline')
  db.reconnect(); await page.evaluate(()=>window.dispatchEvent(new Event('online')))
  await expect(indicator).toHaveAttribute('data-status','online')
})

test('an administrator can publish bilingual content, module appearance and ordered quick links',async ({page})=>{
  await platform(page,true); await page.goto('/admin/landing')
  await page.getByLabel('Main heading').fill('Fleet')
  await page.getByLabel('Animate the network and characters').uncheck()
  await page.getByRole('button',{name:'Quick links',exact:true}).click()
  await page.getByLabel('Move up · events').click()
  await page.getByRole('combobox',{name:'View',exact:true}).selectOption('rows')
  await page.getByLabel('Alignment').selectOption('center')
  await page.getByRole('button',{name:'Modules',exact:true}).click()
  await page.getByLabel('Trend · Icon').selectOption('factory')
  await page.getByLabel('Trend · Category').fill('Control room')
  await page.getByRole('button',{name:'Save',exact:true}).click()
  await expect(page.getByRole('status').filter({hasText:'Home settings saved.'})).toBeVisible()
  await page.goto('/')
  await expect(page.getByRole('heading',{name:'Fleet'})).toBeVisible()
  await expect(page.locator('.network-field')).toHaveCount(0)
  await expect(page.locator('.quick-links')).toHaveAttribute('data-style','rows')
  await expect(page.locator('.quick-items a')).toHaveText(['Events','Trend','Dataport'])
  await browse(page)
  const catalog = page.getByRole('dialog',{name:'Module catalog'}).getByRole('navigation',{name:'Applications',exact:true})
  await expect(catalog.locator('section').filter({hasText:'Control room'}).getByRole('link')).toHaveText(['Trend'])
  await expect(catalog.getByRole('link',{name:'Trend',exact:true}).locator('svg')).toHaveClass(/factory/)
  await page.keyboard.press('Escape')
  await page.getByRole('switch',{name:'Turkish interface'}).click()
  await expect(page.getByRole('heading',{name:'yont.io',exact:true})).toBeVisible()
})

test('home starts with an icon rail, distinguishes Reports from Trend and remembers expansion', async ({page}) => {
  await platform(page)
  await page.route('**/api/v1/modules', route => route.fulfill({json:{
    modules:['reports','trend'].map(id=>({id,name:id,route:'/'+id})),
  }}))
  await page.goto('/')
  const sidebar = page.locator('#app-sidebar')
  await expect.soft(sidebar).toHaveClass(/is-rail/)
  await expect.soft(sidebar.locator('[data-app=reports] svg')).toHaveClass(/file-text/)
  await expect(sidebar.locator('[data-app=trend] svg')).toHaveClass(/chart/)
  await page.locator('.menu-trigger').click()
  await expect(sidebar).not.toHaveClass(/is-rail/)
  await page.reload()
  await expect(sidebar.locator('[data-app=reports] span')).toBeVisible()
})

test('Artifacts supports mixed synthetic cases and local hydro calculations on desktop and mobile',async({page})=>{
  await platform(page)
  const errors:string[]=[]
  page.on('pageerror',error=>errors.push(error.message))
  page.on('console',message=>{
    if (['warning','error'].includes(message.type())) errors.push(message.text())
  })
  page.on('request',request=>{
    if (/case-images|hydro-cases|case-library|cfb-monitor|hydro-monitor/.test(request.url())) errors.push(request.url())
  })
  for (const [width,lang] of [[1300,'en'],[390,'tr'],[320,'en']] as const) {
    await page.setViewportSize({width,height:950})
    await page.goto('/artifacts?lang='+lang+(lang==='tr'?'&site=hes-a':''))
    await expect(page).toHaveTitle(/yont.io/i)
    const catalog=page.getByTestId('technology-cases')
    const detail=catalog.locator('[data-case]')
    const search=catalog.getByRole('searchbox')
    const filter=catalog.getByRole('combobox',{name:lang==='tr'?'Vaka teknolojisi':'Case technology'})
    const shuffle=catalog.getByRole('button',{name:lang==='tr'?'Karıştır':'Shuffle'})
    await expect(detail).toHaveAttribute('data-case','HYD-RACK')
    await expect(detail.locator('tr').nth(1).locator('td').last()).toHaveText(lang==='tr'?'+0,26':'+0.26')
    await expect(catalog).toContainText(lang==='tr'?'sentetik':'synthetic')
    await expect(page.getByTestId('catalog-notice')).toHaveCount(0)
    await expect(page.locator('vite-error-overlay')).toHaveCount(0)
    await expect(filter.locator('option')).toHaveCount(6)
    if (width>760) {
      const choices=catalog.locator('.choice')
      await expect(choices).toHaveCount(5)
      await choices.nth(1).click()
      await expect(detail).toHaveAttribute('data-case','PV-STRING')
      await catalog.getByRole('button',{name:'Next cases'}).click()
      await expect(catalog.getByRole('status')).toHaveText('6–10 / 79')
      await catalog.getByRole('button',{name:'Previous cases'}).click()
    } else {
      const select=catalog.getByRole('combobox',{name:lang==='tr'?'Vaka seç':'Choose a case'})
      await expect(select.locator('option')).toHaveCount(79)
      await catalog.getByRole('button',{name:lang==='tr'?'Sonraki vaka':'Next case'}).click()
      await expect(detail).toHaveAttribute('data-case','PV-STRING')
      await select.selectOption({index:2})
      await expect(detail).toHaveAttribute('data-case','WIND-WAKE')
      await catalog.getByRole('button',{name:lang==='tr'?'Önceki vaka':'Previous case'}).click()
      await expect(detail).toHaveAttribute('data-case','PV-STRING')
    }
    if (process.env.YONT_IO_QA_DIR) await page.screenshot({path:process.env.YONT_IO_QA_DIR+'/cases-'+width+'.png'})
    await filter.selectOption('WIND')
    const first=await detail.getAttribute('data-case')
    await shuffle.click()
    await expect(detail).not.toHaveAttribute('data-case',first!)
    await expect(detail).toHaveAttribute('data-case',/^WIND-/)
    await expect(filter).toHaveValue('WIND')
    await search.fill('hyd-guide')
    await expect(detail).toHaveCount(0)
    await expect(shuffle).toBeDisabled()
    await catalog.getByRole('button',{name:lang==='tr'?'Filtreleri temizle':'Clear filters'}).click()
    await expect(filter).toHaveValue('')
    await search.fill('Ayar kanadi')
    await expect(detail).toHaveAttribute('data-case','HYD-GUIDE')
    await expect(detail.locator('tr').last().locator('td').last()).toHaveText(lang==='tr'?'-5 puan':'-5 pp')
    await expect(shuffle).toBeDisabled()
    await search.clear()
    expect(await detail.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true)
    const lab=page.getByTestId('hydro-exercises')
    await lab.locator('summary').click()
    await expect(lab.locator('output')).toHaveText('60 MWh')
    await lab.getByRole('slider').first().press('ArrowRight')
    await expect(lab.locator('output')).toHaveText(lang==='tr'?'60,75 MWh':'60.75 MWh')
    await lab.locator('.restore').click()
    await expect(lab.locator('output')).toHaveText('60 MWh')
    await expect(lab.locator('.picker button')).toHaveCount(4)
    const links=new Set()
    for(const choice of await lab.locator('.picker button').all()){
      await choice.click()
      const link=lab.locator('a')
      await expect(link).toHaveAttribute('href',/^https:/)
      links.add(await link.getAttribute('href'))
    }
    expect(links.size).toBe(4)
    expect(await lab.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true)
    if (process.env.YONT_IO_QA_DIR) await lab.screenshot({path:process.env.YONT_IO_QA_DIR+'/hydro-'+width+'.png'})
  }
  expect(errors).toEqual([])
})
