import { expect, test, type Page } from '@playwright/test'

const historic = Date.UTC(2025,10,11,9,5)
async function fleet(page: Page, admin = false, authMode = 'pilot', initial: { columns?: unknown[]; bare?: boolean } = {}) {
  await page.addInitScript(()=>localStorage.setItem('yont-io.language','en'))
  const names: Record<string,string> = { north:'North station',south:'South station' }
  const user = { subject:'casey',display_name:'Casey',roles:[admin ? 'admin' : 'operator'],
    sites:Object.keys(names),enterprise:'Fleet',equipment_ids:null,synthetic:true,auth_mode:authMode }
  const catalog = {
    north:[
      {id:'north',name:names.north,kind:'site',...(initial.bare ? {} : {commissioned:'2016-03-01',attributes:{region:'North district'}}),capacity_mw:125,technology:'hydro',longitude:33,latitude:39},
      {id:'g1',name:'North 1',kind:'generator',capacity_mw:100,signals:['active_power']},
      {id:'g2',name:'North 2',kind:'wind_turbine',capacity_mw:25,signals:['active_power']},
      {id:'meter',name:'Meter',kind:'meter',capacity_mw:125,signals:['active_power']},
    ],
    south:[
      {id:'south',name:names.south,kind:'site',capacity_mw:75,longitude:38,latitude:38},
      {id:'g1',name:'South 1',kind:'generator',capacity_mw:75,technology:'solar',signals:['active_power']},
      {id:'g2',name:'South 2',kind:'tidal_turbine',technology:'tidal',attributes:{fleet_unit:true},signals:[]},
    ],
  }
  const requests: {site:string;equipment:string;end:number}[] = []
  let columns:unknown[] = initial.columns ?? [], fleetRevision = 1
  let colors:Record<string,string> = {}, revision = 1, held:Promise<void> | undefined
  await page.route('**/api/v1/**',async route=>{
    const request=route.request(),path=new URL(request.url()).pathname
    const site=path.startsWith('/sites/') ? path.split('/')[2] : ''
    const resource=path.slice(path.indexOf('/api/v1')+7)
    const send=(json:unknown,status=200)=>route.fulfill({status,json})
    if (resource==='/session/providers') return send({mode:'pilot'})
    if (resource==='/session') return send(site ? {...user,site_id:site,sites:[site]} : {...user,site_catalog:names})
    if (resource==='/session/portal') return send({database:'fleet',revision:1,layout:{},map_revision:revision,map_colors:colors,fleet_columns:columns,fleet_revision:fleetRevision})
    if (resource==='/session/fleet-columns') {
      const change=request.postDataJSON()
      if (!admin || fleetRevision !== change.revision) return send({},admin ? 409 : 403)
      columns=change.columns
      return send({fleet_columns:columns,fleet_revision:++fleetRevision})
    }
    if (resource==='/session/map-colors') {
      const change=request.postDataJSON()
      if (!admin || revision !== change.revision) return send({},admin ? 409 : 403)
      colors=change.colors
      return send({map_colors:colors,map_revision:++revision})
    }
    if (resource==='/modules') return send({modules:['map','atlas','plants'].map(id=>({id,name:id,route:'/'+id}))})
    if (resource==='/assets') return send({assets:(catalog[site as keyof typeof catalog] || []).map(a=>({...a,site_id:site}))})
    if (resource==='/series/query') {
      const q=request.postDataJSON(),at=q.end ? Date.parse(q.end)-1 : Date.now()
      requests.push({site,equipment:q.equipment_id,end:at+1})
      const past=at<=historic
      const measurement={source:'pg-report',source_time:new Date(at-(site==='south' && !past ? 90000 : 5000)).toISOString(),
        normalized_value:past ? 0 : q.equipment_id==='g1' ? 18 : 0,normalized_unit:'MW',quality:'good',record_id:'m',revision:1}
      if (held && past) await held
      return send({samples:[{...measurement,source_time:new Date(at+90000).toISOString(),normalized_value:77},measurement]})
    }
    return send({})
  })
  return {requests, catalog, changeOtherSession:()=>{revision++;colors={...colors,hydro:'#123456'}},
    hold:(promise?:Promise<void>)=>{held=promise}}
}

test('open fleet updates capacity without navigating or resetting the historical selection',async({page})=>{
  const mock=await fleet(page)
  await page.clock.install()
  await page.goto('/map')
  const total=page.locator('.fleet-legend-total')
  await expect(total).toContainText('200 MW')
  const start=await page.evaluate(()=>performance.timeOrigin)
  const pin=page.locator('.fleet-pin[data-site=north][data-unit=g1]')
  await expect(pin).toHaveAttribute('data-state','running')
  mock.catalog.north[1].capacity_mw=156.3
  await page.clock.fastForward(16000)
  await expect(total).toContainText('256.3 MW')
  await expect(pin).toHaveAttribute('aria-label',/156.3 MW/)
  const field=page.getByLabel('Map time (UTC)')
  await field.fill('2025-11-11T09:05:00'); await field.press('Tab')
  await expect(pin).toHaveAttribute('data-state','stopped')
  mock.catalog.north[1].capacity_mw=101
  await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')))
  await expect(total).toContainText('201 MW')
  await expect(field).toHaveValue(/^2025-11-11T09:05/)
  await expect(pin).toHaveAttribute('data-state','stopped')
  expect(await page.evaluate(()=>performance.timeOrigin)).toBe(start)
})

test('open fleet keeps last known ratings on temporary failure and drops revoked access',async({page})=>{
  const mock=await fleet(page)
  await page.goto('/map')
  const total=page.locator('.fleet-legend-total')
  await expect(total).toContainText('200 MW')
  const resume=()=>page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')))
  let status=503
  await page.route('**/sites/north/api/v1/assets?*',route=>route.fulfill({status,json:{}}))
  await resume()
  await expect(page.locator('.fleet-map-notice')).toBeVisible()
  await expect(total).toContainText('200 MW')
  status=403
  await resume()
  await expect(total).toContainText('75 MW')
  await expect(page.locator('.fleet-pin[data-site=north]')).toHaveCount(0)
  await page.unroute('**/sites/north/api/v1/assets?*')
  mock.catalog.north[1].capacity_mw=156.3
  await resume()
  await expect(total).toContainText('256.3 MW')
  await expect(page.locator('.fleet-map-notice')).toHaveCount(0)
})

test('unit disks encode state and proportional area, share capacity and highlight each site',async({page})=>{
  await fleet(page); await page.goto('/map')
  const pins=page.locator('.fleet-pin'),north=pins.and(page.locator('[data-site=north]'))
  await expect(pins).toHaveCount(4)
  await expect(north.nth(0)).toHaveAttribute('data-state','running')
  await expect(north.nth(1)).toHaveAttribute('data-state','stopped')
  await expect(pins.and(page.locator('[data-site=south][data-unit=g1]'))).toHaveAttribute('data-state','unknown')
  await expect(pins.and(page.locator('[data-site=south][data-unit=g2]'))).toHaveAttribute('data-state','unknown')
  const sizes=await north.evaluateAll(els=>els.map(el=>[el.querySelector('svg')!.getBoundingClientRect().width,el.getBoundingClientRect().x,el.getBoundingClientRect().y]))
  expect((sizes[0][0]/sizes[1][0])**2).toBeCloseTo(4)
  expect(sizes[0].slice(1)).not.toEqual(sizes[1].slice(1))
  const legend=page.locator('.fleet-legend')
  await expect(legend).toContainText('200 MW')
  await expect(legend.locator('.fleet-tech-row').filter({hasText:'Hydropower'})).toContainText('50%')
  await expect(legend.locator('.fleet-tech-row').filter({hasText:'Wind'})).toContainText('12.5%')
  await expect(legend.locator('.fleet-tech-row').filter({hasText:'Solar'})).toContainText('37.5%')
  await expect(legend).toContainText('Units with unknown capacity')
  await north.first().hover()
  await expect(page.locator('.fleet-pin.dimmed[data-site=south]')).toHaveCount(2)
  await expect(page.locator('.fleet-pin.dimmed[data-site=north]')).toHaveCount(0)
  await page.getByRole('heading',{name:'Map',level:1,exact:true}).hover()
  await expect(page.locator('.fleet-pin.dimmed')).toHaveCount(0)
  await north.nth(1).focus(); await page.keyboard.press('Enter')
  await expect(page.locator('.fleet-atlas')).toHaveAttribute('href',/site=north&equipment=g2/)
  await expect(page.locator('#module-sidebar')).toHaveCount(0)
  await page.getByRole('button',{name:'Menu',exact:true}).click()
  await expect(page.locator('#app-sidebar').getByRole('link',{name:'Atlas',exact:true})).toBeVisible()
})

test('presentation visits facilities, pauses, and exits kiosk without changing the selected time',async({page})=>{
  await fleet(page); await page.emulateMedia({reducedMotion:'reduce'}); await page.goto('/map')
  await expect(page.locator('.fleet-pin')).toHaveCount(4)
  await page.getByLabel('Facility interval (seconds)').fill('1')
  const play=page.getByRole('button',{name:'Start presentation'})
  await play.click()
  const detail=page.locator('.fleet-inspector .fleet-card-toggle')
  await expect(detail).toContainText('South station',{timeout:4500})
  await page.getByRole('button',{name:'Pause presentation'}).click()
  await expect.poll(()=>detail.innerText()).toContain('South station')
  await page.getByRole('button',{name:'Kiosk mode',exact:true}).click()
  await expect.poll(()=>page.evaluate(()=>document.fullscreenElement?.classList.contains('fleet-screen'))).toBe(true)
  await expect(page.locator('.fleet-kiosk').getByRole('heading', { name: 'Facility map', level: 1 })).toBeVisible()
  await expect(page.locator('.fleet-screen .fleet-timeline')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.locator('.fleet-kiosk')).toHaveCount(0)
  await expect(detail).toContainText('South station')
  await page.getByRole('button',{name:'Fit Türkiye'}).click()
  await expect(page.locator('.fleet-pin')).toHaveCount(4)
})

test('as-of queries include the selected instant, polling stops in history and older responses cannot replace live data',async({page})=>{
  const mock=await fleet(page); await page.goto('/map')
  const pin=page.locator('.fleet-pin[data-site=north][data-unit=g1]')
  await expect(pin).toHaveAttribute('data-state','running')
  const cadence=page.getByLabel('Data refresh interval')
  await cadence.selectOption('5')
  const initial=mock.requests.length
  await expect.poll(()=>mock.requests.length,{timeout:8000}).toBeGreaterThan(initial)
  const field=page.getByLabel('Map time (UTC)')
  await field.fill('2025-11-11T09:05:00'); await field.press('Tab')
  await expect(pin).toHaveAttribute('data-state','stopped')
  const end=historic+1
  expect(mock.requests.filter(r=>r.end===end)).toHaveLength(3)
  const calls=mock.requests.length
  await page.clock.install()
  await page.clock.fastForward(6500)
  expect(mock.requests.length).toBe(calls)
  await page.getByLabel('Back one minute').click()
  await expect.poll(()=>mock.requests.some(r=>r.end===end-60000)).toBe(true)
  const slider=page.getByRole('slider',{name:'Scrub through the day (UTC)'})
  await slider.focus(); await slider.press('ArrowLeft')
  await expect.poll(()=>mock.requests.some(r=>r.end===end-61000)).toBe(true)
  let release!:()=>void
  mock.hold(new Promise(resolve=>{release=resolve}))
  try {
    await page.getByLabel('Back one minute').click()
    await expect.poll(()=>mock.requests.some(r=>r.end===end-121000)).toBe(true)
    await page.getByRole('button',{name:'Live',exact:true}).click()
    await expect(pin).toHaveAttribute('data-state','running')
  } finally { release() }
  await expect(pin).toHaveAttribute('data-state','running')
})

test('admin palette persists, rejects stale drafts and applies to markers and legend',async({page})=>{
  const mock=await fleet(page,true); await page.goto('/admin/map')
  const color=page.getByLabel('Hydropower',{exact:true}),save=page.getByRole('button',{name:'Save',exact:true})
  await color.fill('#ab451c'); mock.changeOtherSession(); await save.click()
  await expect(page.getByRole('button',{name:'Load current colours'})).toBeVisible()
  await page.getByRole('button',{name:'Load current colours'}).click()
  await expect(color).toHaveValue('#123456')
  await color.fill('#cc44ee')
  await page.getByLabel('Technology key').fill('offshore-test')
  await page.getByRole('button',{name:'Add category'}).click()
  await page.getByLabel('offshore-test',{exact:true}).fill('#aabb44')
  await save.click()
  await expect(page.getByRole('status').filter({hasText:'Map colours saved.'})).toBeVisible()
  await page.goto('/map')
  await expect(page.locator('.fleet-pin[data-site=north][data-unit=g1]')).toHaveCSS('color','rgb(204, 68, 238)')
  await expect(page.locator('.fleet-tech-row').filter({hasText:'Hydropower'}).locator('.fleet-dot')).toHaveCSS('background-color','rgb(204, 68, 238)')
  await page.goto('/admin/map')
  await expect(page.getByLabel('offshore-test',{exact:true})).toHaveValue('#aabb44')
})

test('compact map and top menu fit mobile and landscape',async({page})=>{
  await fleet(page); await page.setViewportSize({width:390,height:844}); await page.goto('/map')
  await expect(page.locator('[data-map-ready=true]')).toBeVisible()
  await expect(page.locator('#module-sidebar')).toHaveCount(0)
  await page.getByRole('button',{name:'Menu',exact:true}).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  for (const [width,height] of [[390,844],[844,390],[320,568],[1280,800]]) {
    await page.setViewportSize({width,height})
    await expect(page.getByRole('heading', { name: 'Map', level: 1, exact: true })).toBeInViewport()
    expect(await page.evaluate(()=>[document.documentElement.scrollWidth <= innerWidth,document.documentElement.scrollHeight <= innerHeight]),width+'×'+height).toEqual([true,true])
    await expect(page.getByLabel('Data refresh interval')).toBeInViewport()
    await expect(page.getByRole('button',{name:'Kiosk mode',exact:true})).toBeInViewport()
  }
})

test('Plants hides a column that is empty for every plant and shows it once a plant has a value',async({page})=>{
  const label=(field:string,en:string)=>({field,label:{en,tr:en},visible:true,format:'text',unit:''})
  const columns=[label('plant','Plant'),label('commissioned','Commissioned'),label('attr.region','District'),label('now','Now (MW)'),label('twin','Digital Twin')]
  const fleetTable=page.getByRole('region',{name:'Plants',exact:true})
  await fleet(page,false,'pilot',{columns,bare:true}); await page.goto('/plants')
  await expect(fleetTable.locator('[data-fleet-site]')).toHaveCount(2)
  // No plant has a commissioning date or a district: both columns are absent, the others stay.
  await expect(fleetTable.getByRole('columnheader')).toHaveText(['Plant','Now (MW)','Digital Twin'])
  await fleet(page,false,'pilot',{columns}); await page.goto('/plants')
  await expect(fleetTable.locator('[data-fleet-site=north] [data-field=commissioned]')).toHaveText('2016-03-01')
  await expect(fleetTable.getByRole('columnheader')).toHaveText(['Plant','Commissioned','District','Now (MW)','Digital Twin'])
  await expect(fleetTable.locator('[data-fleet-site=south] [data-field=commissioned]')).toHaveText('—')
})

test('Plants opens the whole fleet from home and scoped pages, with configurable bilingual and custom columns',async({page})=>{
  await fleet(page,true); await page.goto('/')
  await page.locator('.plants-cta').click()
  await expect(page).toHaveURL(/\/plants$/)
  const dialog=page.getByRole('region',{name:'Plants',exact:true})
  await expect(dialog.getByRole('columnheader')).toHaveText(['Plant','Technology','Commissioned','Units','Now (MW)','Installed (MW)','Digital Twin'])
  await expect(dialog.locator('[data-fleet-site]')).toHaveCount(2)
  await expect(dialog.locator('[data-fleet-site=north] [data-field=commissioned]')).toHaveText('2016-03-01')
  await dialog.getByRole('link',{name:'Digital Twin · North station'}).click()
  await expect(page).toHaveURL(/plants\?site=north/)
  await page.locator('#app-sidebar').getByRole('link',{name:'Plants',exact:true}).click()
  await expect(dialog.locator('[data-fleet-site]')).toHaveCount(2)
  await dialog.getByRole('link',{name:'Digital Twin · South station'}).click()
  await expect(page).toHaveURL(/plants\?site=south/)
  await page.goto('/admin/fleet')
  await page.getByLabel('Show · units',{exact:true}).uncheck()
  await page.getByLabel('Show · atlas',{exact:true}).check()
  await page.getByLabel('EN · plant',{exact:true}).fill('Installation')
  await page.getByLabel('TR · plant',{exact:true}).fill('Kurulum')
  await page.getByLabel('Move up · category',{exact:true}).click()
  await page.getByLabel('Facility attribute').fill('region')
  await page.getByRole('button',{name:'Add column'}).click()
  await page.getByLabel('EN · attr.region').fill('District')
  await page.getByRole('button',{name:'Save',exact:true}).click()
  await expect(page.getByRole('status').filter({hasText:'Fleet columns saved.'})).toBeVisible()
  await page.goto('/plants')
  await expect(dialog.getByRole('columnheader')).toHaveText(['Technology','Installation','Commissioned','Now (MW)','Installed (MW)','Atlas','Digital Twin','District'])
  await expect(dialog.getByRole('link',{name:'Atlas · North station'})).toHaveAttribute('href',/atlas\?site=north/)
  await expect(dialog.locator('[data-fleet-site=north] [data-field="attr.region"]')).toHaveText('North district')
  // The same list still opens as a closable overlay where a page would lose the context (home, Atlas).
  await page.goto('/?fleet=plants')
  const overlay=page.getByRole('dialog',{name:'Plants',exact:true})
  await expect(overlay.locator('[data-fleet-site]')).toHaveCount(2)
  await page.keyboard.press('Escape')
  await expect(overlay).toHaveCount(0)
})

test('plant card edits, personal reactions and removal use the selected facility', async ({page}) => {
  await fleet(page, true)
  const people = [{subject:'casey', display_name:'Casey'}, {subject:'morgan', display_name:'Morgan'}]
  const initial = {
    active:true, revision:1, labels:[] as string[], description:'', icon:'auto',
    card_color:null as string|null, accent_color:null as string|null, contributors:[] as typeof people,
    created_at:'2026-10-01T08:15:10Z', updated_at:'2026-10-01T08:15:10Z', liked:false, favorite:false, like_count:0,
  }
  const cards = { north:{...initial,site_id:'north'}, south:{...initial,site_id:'south'} }
  await page.route('**/sites/south/api/v1/session', route => route.fulfill({json:{roles:['operator'],site_id:'south',sites:['south']}}))
  await page.route('**/api/v1/plant-card**', async route => {
    const request = route.request(), url = new URL(request.url())
    const id = url.searchParams.get('site_id') as keyof typeof cards
    expect(url.pathname.startsWith('/sites/' + id + '/')).toBe(true)
    const card = cards[id]
    if (url.pathname.endsWith('/contributors')) return route.fulfill({json:{people}})
    if (request.method() === 'PUT') {
      const data = request.postDataJSON()
      if (url.pathname.includes('/reactions/')) {
        if (url.pathname.endsWith('/like')) { card.liked = data.selected; card.like_count = Number(card.liked) }
        else card.favorite = data.selected
      } else {
        expect(id).toBe('north')
        if (card.revision !== data.revision) return route.fulfill({status:409,json:{}})
        Object.assign(card, data, {revision:card.revision+1,updated_at:'2026-12-02T16:47:12Z'})
        if (data.contributors) card.contributors = data.contributors.map((key:string) => people.find(p => p.subject === key)!)
      }
    }
    return route.fulfill({json:{card}})
  })
  await page.goto('/plants')
  const north = page.getByRole('article',{name:'North station'}), south = page.getByRole('article',{name:'South station'})
  const edit = page.getByRole('dialog',{name:'Edit card',exact:true})
  await expect(south.getByRole('button',{name:'Edit card'})).toHaveCount(0)
  await north.getByRole('button',{name:'Edit card'}).click()
  cards.north.revision++
  await edit.getByLabel('Description').fill('First draft')
  await edit.getByRole('button',{name:'Save',exact:true}).click()
  await edit.getByRole('button',{name:'Load current card'}).click()
  await expect(edit.getByLabel('Description')).toHaveValue('')
  await edit.getByRole('combobox',{name:'Icon',exact:true}).selectOption('wind')
  await edit.getByLabel('Labels (comma-separated)').fill('Pilot, North bank')
  await edit.getByLabel('Description').fill('Upper reservoir')
  await edit.getByRole('combobox',{name:'Contributor',exact:true}).selectOption('casey')
  await edit.getByRole('combobox',{name:'Second contributor (optional)'}).selectOption('morgan')
  await edit.getByLabel('Card colour',{exact:true}).fill('#234567')
  await edit.getByLabel('Icon and label colour').fill('#aaffcc')
  await edit.getByRole('button',{name:'Save',exact:true}).click()
  await expect(north).toContainText('Upper reservoir')
  await expect(north).toContainText('Casey, Morgan')
  await expect(north).toHaveCSS('background-color','rgb(35, 69, 103)')
  await expect(north.locator('.plant-labels span').last()).toHaveCSS('color','rgb(170, 255, 204)')
  const like = north.getByRole('button',{name:'Like',exact:true})
  await like.click()
  await expect(like).toHaveAttribute('aria-pressed','true')
  await north.getByRole('button',{name:'Favourite'}).click()
  await page.reload()
  await expect(north.getByRole('button',{name:'Favourite'})).toHaveAttribute('aria-pressed','true')
  await expect(south.getByRole('button',{name:'Favourite'})).toHaveAttribute('aria-pressed','false')
  await expect(north.locator('time').first()).toHaveAttribute('datetime',initial.created_at)
  await expect(north.locator('time').last()).toHaveAttribute('datetime',cards.north.updated_at)
  await north.getByRole('button',{name:'Remove',exact:true}).click()
  await north.getByRole('button',{name:'Remove card',exact:true}).click()
  await expect(north).toHaveCount(0)
  await expect(page.locator('[data-fleet-site="north"]')).toBeVisible()
  await page.reload()
  await page.getByText('Inactive cards (1)').click()
  await page.getByRole('button',{name:'Reactivate'}).click()
  await expect(north).toContainText('North bank')
  await expect(like).toHaveAttribute('aria-pressed','true')
  await page.getByRole('searchbox').fill('South')
  await expect(north).toHaveCount(0)
  await expect(south).toBeVisible()
})

test('the identity provider returns to Plants with the original facility and equipment', async ({page}) => {
  await fleet(page, false, 'oidc')
  let signedIn = false
  await page.route('**/api/v1/session/providers', route => route.fulfill({json:{mode:'oidc'}}))
  await page.route('**/api/v1/session', route => signedIn ? route.fallback() : route.fulfill({status:401,json:{}}))
  await page.route('**/api/v1/session/oidc?*', route => {
    signedIn = true
    return route.fulfill({status:302,headers:{location:'/'}})
  })
  await page.goto('/atlas?site=north&equipment=g2&fleet=plants')
  await page.getByRole('link',{name:'Sign in with your organization'}).click()
  const dialog = page.getByRole('dialog',{name:'Plants',exact:true})
  await expect(dialog.locator('[data-fleet-site]')).toHaveCount(2)
  await page.keyboard.press('Escape')
  await expect(page).toHaveURL(/\/atlas\?site=north&equipment=g2$/)
})
