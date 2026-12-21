import { expect, test, type Page } from '@playwright/test'
import { previewCamera } from '../src/atlas/preview'
import type { AtlasSite } from '../src/atlas/sites'
import { solarDay, sunAt, localSun } from '../src/atlas/solar'

const archiveTime = Date.UTC(2025,5,21,9,15)
async function atlas(page:Page, admin=false) {
  const names:Record<string,string>={north:'North hydro',south:'South solar',empty:'Unlocated site'}
  const user={subject:'casey',display_name:'Casey',roles:[admin?'admin':'operator'],sites:Object.keys(names),
    enterprise:'Demo',equipment_ids:null,synthetic:true,simulation:'fleet-demo'}
  const history:number[]=[], requests:string[]=[]
  await page.emulateMedia({ reducedMotion:'reduce' })
  await page.route('**/api/v1/**',route=>{
    const req=route.request(), url=new URL(req.url()), path=url.pathname.split('/api/v1')[1]
    const site=url.pathname.startsWith('/sites/') ? url.pathname.split('/')[2] : ''
    requests.push(url.pathname+url.search)
    const send=(json:unknown,status=200)=>route.fulfill({status,json})
    if(path==='/session/providers') return send({mode:'pilot'})
    if(path==='/session') return send(site?{...user,sites:[site],site_id:site}:{...user,site_catalog:names})
    if(path==='/session/portal') return send({database:'demo',layout:{},revision:1})
    if(path==='/session/presence') {
      if(req.method()==='POST')return route.fulfill({status:204})
      if(url.searchParams.has('details')) return admin ? send({count:1,users:[{subject:'casey',display_name:'Casey Lin',last_seen_at:new Date().toISOString()}]}) : send({},403)
      return send({count:1})
    }
    if(path==='/modules') return send({modules:['atlas','plants'].map(id=>({id,name:id,route:'/'+id}))})
    if(path==='/assets') {
      const point=site==='empty'?{}:{longitude:site==='north'?34.8:33.26,latitude:site==='north'?40.69:37.73}
      return send({assets:[{id:site,site_id:site,kind:'site',name:names[site],capacity_mw:100,technology:site==='north'?'hydro':'solar',...point},
        {id:'g1',site_id:site,kind:'generator',name:'Unit 1',capacity_mw:100,signals:['active_power'],...(site==='empty'?{longitude:42.2,latitude:39.3}:point)},
        ...(site==='south'?[{id:'b1',site_id:site,kind:'battery',technology:'storage',name:'Battery',capacity_mw:10,signals:['active_power'],...point}]:[])]})
    }
    if(path==='/series/query') {
      const q=req.postDataJSON(), time=q.end?Date.parse(q.end)-1:Date.now(), archived=time<Date.now()-3600000
      if(archived) history.push(time)
      const value=q.equipment_id==='b1'?-4:archived?21:68
      return send({samples:[{source:'fleet-demo',source_time:new Date(time+(site==='empty'?-91000:-1000)).toISOString(),
        record_id:'s',revision:1,quality:'good',normalized_unit:'MW',normalized_value:value}]})
    }
    return send({})
  })
  return {history,requests}
}

test('a cold facility deep link opens the selected site while the globe engine is downloading',async({page})=>{
  await atlas(page)
  await page.emulateMedia({reducedMotion:'no-preference'})
  let resume!:()=>void
  const gate=new Promise<void>(resolve=>{resume=resolve})
  await page.route(/\/(assets\/maplibre-gl-[^/]+\.js|node_modules\/\.vite\/deps\/maplibre-gl\.js)/,async route=>{await gate;await route.continue()})
  try{
    await page.goto('/atlas?site=north&equipment=g1&lang=en',{waitUntil:'domcontentloaded'})
    await expect(page.locator('.atlas-place-title')).toContainText('North hydro',{timeout:4500})
    await expect(page.locator('.atlas-viewport .atlas-first-view')).toBeVisible()
    await expect(page.getByRole('button',{name:'Plants',exact:true})).toBeEnabled()
  }finally{resume()}
  await expect(page.locator('.atlas-place [data-model]')).toHaveAttribute('data-state','ready',{timeout:20000})
  await expect(page.locator('.atlas-viewport .atlas-first-view')).toHaveCount(0)
  expect(Number(await page.locator('.atlas-scene').getAttribute('data-zoom'))).toBeGreaterThan(16)
})

test('hydro Atlas close-ups show moving demonstration water and a stable paused frame',async({page})=>{
  test.setTimeout(90000)
  await atlas(page)
  await page.emulateMedia({reducedMotion:'no-preference'})
  await page.clock.setFixedTime(new Date('2026-06-21T10:00:00Z'))
  const shaderErrors:string[]=[]
  page.on('console',message=>{if(/Shader Error|VALIDATE_STATUS|program not valid/i.test(message.text()))shaderErrors.push(message.text())})
  await page.goto('/atlas?lang=en&site=north&equipment=g1')
  const camera=page.getByRole('combobox',{name:'Hydro inspection view'})
  await expect(camera).toBeEnabled({timeout:18000})
  await camera.selectOption('spillway')
  await expect(page.locator('.atlas-place [data-model=illustrative]')).toHaveAttribute('data-state','ready',{timeout:18000})
  await expect(page.locator('.atlas-scene')).toHaveAttribute('data-zoom','19.450',{timeout:14000})
  await page.getByRole('button',{name:'Layer visibility'}).click()
  const play=page.getByRole('checkbox',{name:'Water motion',exact:true})
  await expect(play).toBeChecked()
  const surface=page.locator('.atlas-scene canvas'),bounds=(await surface.boundingBox())!
  const clip={x:Math.round(bounds.x+bounds.width*.38),y:Math.round(bounds.y+bounds.height*.32),width:Math.round(bounds.width*.30),height:Math.round(bounds.height*.34)}
  const frame=()=>page.screenshot({clip})
  const initial=await frame()
  await expect.poll(async()=>!(await frame()).equals(initial),{timeout:16000,intervals:[180,380,640]}).toBeTruthy()
  await play.uncheck()
  await page.waitForTimeout(800)
  const stopped=await frame()
  await page.waitForTimeout(340)
  expect((await frame()).equals(stopped)).toBeTruthy()
  if(process.env.YONT_IO_E2E_CAPTURE)await page.locator('.atlas-viewport').screenshot({path:process.env.YONT_IO_E2E_CAPTURE+'/Atlas-spillway-EN.png'})
  await camera.selectOption('powerhouse')
  await expect(camera).toHaveValue('powerhouse')
  expect(shaderErrors).toEqual([])
})

test('the home frame cycles through authorized exteriors on reload and explains missing locations', async ({ page }) => {
  await atlas(page)
  await page.goto('/')
  const frame = page.locator('.atlas-portal')
  for (const [index, name] of ['North hydro', 'South solar', 'North hydro'].entries()) {
    if (index) await page.reload()
    await expect(frame.getByRole('heading', { name })).toBeVisible()
    await expect(frame.locator('.atlas-scene')).toHaveAttribute('data-map-ready', 'true')
    await expect(frame.locator('.atlas-preview-status')).toHaveCount(0)
    await expect(frame.getByRole('link', { name: 'yont.io Atlas · ' + name })).toBeVisible()
  }
  await frame.getByLabel('Atlas facility').selectOption('empty')
  await expect(frame.getByRole('status')).toHaveText('Location unavailable.')
  await expect(frame.locator('canvas')).toHaveCount(0)
})

test('the home Atlas frames the compact battery yard and opens its first block', async ({page}) => {
  await atlas(page)
  const site = { site_id:'south', longitude:34.03, latitude:38.37, technology:'storage' }
  await page.route('**/sites/south/api/v1/assets*', route => route.fulfill({ json:{ assets:[
    { ...site, id:'south', kind:'site', name:'İç Anadolu BESS' },
    ...[1,2,3,4].map(i => ({ ...site, id:'battery-'+i, kind:'battery', name:'BESS '+i, capacity_mw:2.5, signals:['active_power'] })),
  ] } }))
  await page.goto('/')
  const frame = page.locator('.atlas-portal')
  await frame.getByLabel('Atlas facility').selectOption('south')
  await expect(frame.getByRole('heading', {name:'İç Anadolu BESS'})).toBeVisible()
  await expect(frame.locator('.atlas-scene')).toHaveAttribute('data-map-ready','true')
  await expect(frame.locator('.atlas-preview-status')).toHaveCount(0)
  // The 45 m yard should fill most of the available width, even on a phone.
  for (const width of [1440, 390]) {
    await page.setViewportSize({width, height:900})
    const scene = frame.locator('.atlas-scene')
    const metres = 40075016.686 * Math.cos(site.latitude * Math.PI / 180)
    await expect.poll(async () => {
      const zoom = Number(await scene.getAttribute('data-zoom'))
      return 45 * 512 * 2 ** zoom / metres / (await scene.boundingBox())!.width
    }).toBeGreaterThan(.55)
  }
  await frame.getByRole('link', {name:'yont.io Atlas · İç Anadolu BESS'}).click()
  await expect(page).toHaveURL(/\/atlas\?site=south&equipment=battery-1/)
  await expect(page.locator('.atlas-place [data-model=illustrative]')).toHaveAttribute('data-state','ready')
})

for (const motion of ['no-preference', 'reduce'] as const) {
  test('the home frame keeps its canvas and camera when opened in Atlas with motion ' + motion, async ({ page }) => {
    await atlas(page)
    await page.emulateMedia({ reducedMotion: motion })
    await page.goto('/')
    const scene = page.locator('.atlas-scene')
    await expect(scene).toHaveAttribute('data-map-ready', 'true')
    await expect(page.locator('.atlas-preview-status')).toHaveCount(0)
    const initialBearing = await scene.getAttribute('data-bearing')
    if (motion === 'no-preference') await expect(scene).not.toHaveAttribute('data-bearing', initialBearing!)
    const opening = await page.evaluateHandle(() => {
      const viewport = document.querySelector<HTMLElement>('.atlas-viewport')!
      const globe = viewport.querySelector<HTMLElement>('.atlas-scene')!
      const state = { canvas: globe.querySelector('canvas'), camera: [] as (string | undefined)[], duration: 0 }
      const animate = viewport.animate.bind(viewport)
      viewport.animate = (...args) => {
        const animation = animate(...args)
        state.duration = Number(animation.effect?.getTiming().duration)
        return animation
      }
      viewport.querySelector('.atlas-entry')!.addEventListener('click', () => {
        state.camera = [globe.dataset.zoom, globe.dataset.bearing, globe.dataset.pitch]
      }, { once: true })
      return state
    })
    await page.getByRole('link', { name: 'yont.io Atlas · North hydro' }).press('Enter')
    await expect(page).toHaveURL(/\/atlas\?site=north&equipment=g1/)
    await expect(page.locator('.atlas-place [data-model]')).toHaveAttribute('data-state', 'ready')
    const handoff = await opening.evaluate(state => ({
      sameCanvas: state.canvas === document.querySelector('.atlas-scene canvas'), camera: state.camera, duration: state.duration,
    }))
    expect(handoff.sameCanvas).toBe(true)
    expect(handoff.camera).toEqual(await scene.evaluate(el => [el.dataset.zoom, el.dataset.bearing, el.dataset.pitch]))
    if (motion === 'reduce') {
      expect(handoff.duration).toBe(0)
      expect(handoff.camera[1]).toBe(initialBearing)
    } else expect(handoff.duration).toBeGreaterThan(0)
    await page.getByRole('button', { name: 'Zoom in' }).click()
    await expect.poll(async () => Number(await scene.getAttribute('data-zoom'))).toBeGreaterThan(Number(handoff.camera[0]))
    await page.goBack()
    await expect(page.locator('.atlas-caption h2')).toHaveText('North hydro')
  })
}

test('the home frame requests recent power and shows the last timestamp when the plant stops reporting', async ({ page }) => {
  await atlas(page)
  const last = new Date(Date.now() - 90 * 60_000).toISOString()
  const queries: { start?: string; end: string; site_id: string }[] = []
  await page.route('**/sites/*/api/v1/series/query', route => {
    const query = route.request().postDataJSON()
    queries.push(query)
    return route.fulfill({ json: { samples: query.start ? [] : [{
      source: 'fleet-demo', source_time: last, record_id: 'old', revision: 1,
      normalized_unit: 'MW', normalized_value: 32, quality: 'good',
    }] } })
  })
  await page.goto('/')
  await expect(page.locator('.atlas-timestamp time')).toHaveAttribute('datetime', last)
  await expect(page.locator('.atlas-timestamp strong')).toBeVisible()
  await expect(page.locator('.atlas-kind .is-live')).toHaveCount(0)
  expect(queries.map(query => query.site_id)).toEqual(['north', 'north'])
  expect(Date.parse(queries[0].end) - Date.parse(queries[0].start!)).toBe(15 * 60_000 + 1)
  expect(queries[1].start).toBeUndefined()
})

test('one permitted Atlas site survives refresh and no permission leaves an empty frame', async ({ page }) => {
  const { requests } = await atlas(page)
  let allowSolar = true
  await page.route('**/sites/*/api/v1/modules*', route => route.fulfill({ json: {
    modules: allowSolar && new URL(route.request().url()).pathname.includes('/sites/south/') ? [{ id: 'atlas', name: 'Atlas', route: '/atlas' }] : [],
  } }))
  await page.goto('/')
  await expect(page.locator('.atlas-caption h2')).toHaveText('South solar')
  await page.reload()
  await expect(page.locator('.atlas-caption h2')).toHaveText('South solar')
  await expect(page.getByLabel('Atlas facility')).toHaveCount(0)
  allowSolar = false
  await page.reload()
  await expect(page.locator('.atlas-portal').getByRole('status')).toHaveText('No facility available for Atlas.')
  await expect(page.locator('.atlas-portal').getByRole('link')).toHaveCount(0)
  expect(requests.filter(path => /\/sites\/(north|empty)\/api\/v1\/assets/.test(path))).toEqual([])
})

test('a packaged exterior is framed once and stays loaded across the handoff', async ({ page }) => {
  await atlas(page)
  await page.route('**/sites/north/api/v1/assets?*', route => route.fulfill({ json: { assets: [
    { id: 'north', site_id: 'north', kind: 'site', name: 'Surveyed plant', longitude: 34.8, latitude: 40.69, attributes: { atlas_model: 'exterior.glb', atlas_bearing: 18 } },
    { id: 'g1', site_id: 'north', kind: 'generator', name: 'Unit 1', signals: ['active_power'] },
  ] } }))
  let loads = 0
  await page.route('**/sites/north/api/v1/atlas/exterior?site_id=north', route => {
    loads++
    return route.fulfill({ path: 'public/scenes/powerhouse-r1.glb', contentType: 'model/gltf-binary' })
  })
  await page.goto('/')
  const entry = page.getByRole('link', { name: 'yont.io Atlas · Surveyed plant' })
  await expect(entry).toBeVisible()
  await expect(page.locator('.atlas-preview-status')).toHaveCount(0)
  const zoom = await page.locator('.atlas-scene').getAttribute('data-zoom')
  await entry.click()
  await expect(page.locator('.atlas-place [data-model=package]')).toHaveAttribute('data-state', 'ready')
  await expect(page.locator('.atlas-scene')).toHaveAttribute('data-zoom', zoom!)
  expect(loads).toBe(1)
})

test('globe selection, camera, filters and historical production survive the plant handoff',async({page})=>{
  const calls=await atlas(page,true), errors:string[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.goto('/atlas')
  const globe=page.locator('.atlas-scene')
  await expect(globe).toHaveAttribute('data-map-ready','true')
  await expect(page.getByRole('button',{name:'Now',exact:true})).toHaveAttribute('aria-pressed','true')
  await expect(page.locator('.atlas-pin')).toHaveCount(2)
  await expect(page.locator('.atlas-live')).toContainText('68 MW')
  await page.getByRole('button',{name:/Online.*1/}).click()
  await expect(page.getByRole('dialog',{name:'Online users'})).toContainText('Casey Lin')
  await page.keyboard.press('Escape')
  await page.getByRole('button',{name:'Plants',exact:true}).click()
  const directory=page.getByRole('dialog',{name:'Plants',exact:true})
  await directory.getByRole('searchbox').fill('South solar')
  await directory.getByRole('button',{name:'South solar',exact:true}).click()
  await expect(page).toHaveURL(/site=south/)
  await expect(globe).toHaveAttribute('data-pitch','56.0')
  await expect(page.locator('.atlas-place [data-model]')).toHaveAttribute('data-state','ready')
  await expect(page.locator('.atlas-live')).toContainText('64 MW')
  const pin=page.locator('.atlas-pin[data-site=south]')
  await expect(pin).toContainText('68 MW')
  await expect(pin.locator('.atlas-meter b')).toHaveCSS('width',/px/)
  await page.getByRole('button',{name:'Reset bearing to north'}).click()
  await expect(globe).toHaveAttribute('data-bearing','0.0')
  await page.getByRole('button',{name:'Rotate',exact:true}).click()
  const canvas=globe.locator('canvas')
  const rect=(await canvas.boundingBox())!
  await page.mouse.move(rect.x+80,rect.y+120);await page.mouse.down()
  await page.mouse.move(rect.x+165,rect.y+130,{steps:4});await page.mouse.up()
  await expect(globe).not.toHaveAttribute('data-bearing','0.0')
  await canvas.focus()
  const before=Number(await globe.getAttribute('data-zoom'))
  await page.keyboard.down('e')
  await expect(page.locator('kbd.pressed')).toHaveText('E')
  await expect.poll(async()=>Number(await globe.getAttribute('data-zoom'))).toBeLessThan(before)
  await page.keyboard.up('e')
  await page.getByRole('button',{name:'Night vision'}).click()
  await expect(globe).toHaveAttribute('data-filter','night')
  await page.getByRole('button',{name:'Sunglasses'}).click()
  await expect(globe).toHaveAttribute('data-filter','shades')
  await page.getByRole('button',{name:'Normal',exact:true}).click()
  await page.getByLabel('Map time (UTC)').fill('2025-06-21T09:15:00')
  await expect(pin).toContainText('21 MW')
  await expect(pin).toContainText('21%')
  await expect(page.locator('.atlas-live')).toContainText('64 MW')
  expect(calls.history).toContain(archiveTime)
  await expect(page.locator('.atlas-solar time')).toHaveCount(2)
  await page.getByLabel('Equipment',{exact:true}).selectOption('b1')
  await page.getByRole('link',{name:'Open Plant'}).click()
  await expect(page).toHaveURL(/plants\?site=south.*equipment=b1.*at=/)
  await expect(page.getByRole('heading',{name:'Battery',exact:true})).toBeVisible()
  await expect(page.getByRole('definition').filter({hasText:'-4 MW'})).toBeVisible()
  await expect(page.getByRole('button',{name:'Return to live monitoring'})).toBeVisible()
  expect(errors).toEqual([])
})

test('missing coordinates and stale samples remain unknown, and operators see only the online count',async({page})=>{
  const calls=await atlas(page)
  await page.setViewportSize({width:390,height:844})
  await page.goto('/atlas?site=empty&equipment=g1')
  await expect(page.locator('.atlas-scene')).toHaveAttribute('data-map-ready','true')
  await expect(page.locator('.atlas-place')).toContainText('Location unavailable.')
  await expect(page.locator('.atlas-live')).toContainText('— MW')
  await expect(page.locator('.atlas-presence')).toContainText('1')
  await expect(page.locator('.atlas-presence button')).toHaveCount(0)
  expect(calls.requests.some(p=>p.includes('details=true'))).toBe(false)
  await expect(page.locator('.atlas-pin[data-site=empty]')).toHaveCount(0)
  await expect(page.getByRole('link',{name:'Open Plant'})).toBeInViewport()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
})

test('equatorial daylight and polar day/night follow the selected date in UTC',()=>{
  const solstice=Date.UTC(2025,5,21,12), winter=Date.UTC(2025,11,21,12)
  expect(solarDay(solstice,[18.95,69.65]).polar).toBe('Kutup gündüzü')
  expect(solarDay(winter,[18.95,69.65]).polar).toBe('Kutup gecesi')
  const equinox=Date.UTC(2025,2,20,12), day=solarDay(equinox,[0,0])
  expect(new Date(day.rise!).getUTCHours()).toBe(6)
  expect(new Date(day.set!).getUTCHours()).toBe(18)
  expect(localSun(sunAt(equinox),[0,0]).elevation).toBeGreaterThan(85)
  expect(localSun(sunAt(equinox),[180,0]).elevation).toBeLessThan(-85)
})

test('flight descends in two stages, loads an installed GLB and Home returns to the globe',async({page})=>{
  await atlas(page)
  await page.emulateMedia({reducedMotion:'no-preference'})
  let loads=0
  await page.route('**/sites/north/api/v1/assets?*',r=>r.fulfill({json:{assets:[
    {id:'north',site_id:'north',kind:'site',name:'Surveyed site',latitude:40.69,longitude:34.8,attributes:{atlas_model:'exterior.glb',atlas_bearing:18}},
    {id:'g1',site_id:'north',kind:'generator',name:'Unit 1',capacity_mw:100,signals:['active_power']},
  ]}}))
  await page.route('**/sites/north/api/v1/atlas/exterior?site_id=north',r=>{
    loads++
    return r.fulfill({path:'public/scenes/powerhouse-r1.glb',contentType:'model/gltf-binary'})
  })
  await page.goto('/atlas')
  const globe=page.locator('.atlas-scene')
  const pin=page.locator('.atlas-pin[data-site=north]')
  await pin.click()
  await expect.poll(async()=>Number(await globe.getAttribute('data-zoom'))).toBeGreaterThan(4)
  await expect(page.locator('.atlas-place [data-model=package]')).toHaveAttribute('data-state','ready')
  await expect(globe).toHaveAttribute('data-pitch','56.0')
  expect(loads).toBe(1)
  await page.getByRole('button',{name:'Globe overview'}).click()
  await expect.poll(async()=>Number(await globe.getAttribute('data-zoom'))).toBeLessThan(3)
})

test('unavailable historical samples do not replace live readings and Now resumes the current map',async({page})=>{
  await atlas(page)
  await page.route('**/api/v1/series/query',route=>{
    const q=route.request().postDataJSON()
    if(q.end && Date.parse(q.end)<Date.now()-3600000) return route.fulfill({json:{samples:[]}})
    return route.fallback()
  })
  await page.goto('/atlas?site=north')
  const pin=page.locator('.atlas-pin[data-site=north]')
  await expect(pin).toContainText('68 MW')
  await page.getByLabel('Map time (UTC)').fill('2025-06-21T09:15:00')
  await expect(pin).toContainText('— MW')
  await expect(pin.locator('.atlas-meter b')).toHaveCount(0)
  await expect(page.locator('.atlas-live')).toContainText('68 MW')
  await page.getByRole('button',{name:'Play history'}).click()
  await expect.poll(()=>new URL(page.url()).searchParams.get('at')).not.toBe(new Date(archiveTime).toISOString())
  await page.getByRole('button',{name:'Now',exact:true}).click()
  await expect(pin).toContainText('68 MW')
  expect(new URL(page.url()).searchParams.has('at')).toBe(false)
})

test('home previews frame the dam, turbine and plant independently of the terrain extent', () => {
  const point: [number, number] = [28, 38]
  for (const [exterior, technology, span] of [
    ['yesilirmak-dam', 'hydro', 2400], ['ege-res', 'wind', 5200], ['gediz-jes', 'geothermal', 3600],
  ] as const) {
    const site = { point, exterior, technology, model:'illustrative', bearing:0 } as AtlasSite
    for (const [width, height] of [[644, 540], [342, 318]]) {
      const camera = previewCamera(site, width, height, span)!
      const visibleWidth = width * 40075016.686 * Math.cos(point[1] * Math.PI / 180) / (512 * 2 ** camera.zoom)
      expect(visibleWidth).toBeLessThan(span / 2)
      expect(camera).toEqual(previewCamera(site, width, height))
      if (technology === 'wind') expect(camera.center).not.toEqual(point)
      const installed = previewCamera({...site, model:'package'}, width, height, span)!
      expect(installed.center).toEqual(point)
      expect(installed.zoom).toBeLessThan(camera.zoom)
    }
  }
})
