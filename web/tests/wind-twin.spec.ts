import { expect, test, type Page } from '@playwright/test'
import { Mesh, PerspectiveCamera, Vector3 } from 'three'
import { mkdir } from 'node:fs/promises'
import type { ChartSample } from '../src/api'
import { bladeLength, bladeSections, profileAt } from '../src/plants/wind/bladeProfile'
import { buildTurbine } from '../src/plants/wind/turbine'
import { buildBladeCutaway } from '../src/plants/wind/bladeCutaway'
import { buildDrivetrain } from '../src/plants/wind/drivetrain'
import { gearPose, parallelStage, planetStages, planetTeeth } from '../src/plants/wind/gearing'
import { historyWindow } from '../src/plants/wind/history'
import { scenarioEvents } from '../src/plants/wind/milestones'
import { basename } from 'node:path'
import { fileURLToPath } from 'node:url'
import { duration, reference, scenarios, signals, simulate, step, type Scenario } from '../src/plants/wind/simulation'

// A built SPA can be served to the test browser on the demo's configured public origin.
// Authenticated API requests still reach the running facility with normal origin checks.
test.beforeEach(async({page,baseURL})=>{
  if (process.env.YONT_IO_E2E_DIST !== '1' || !baseURL) return
  const origin=new URL(baseURL).origin, dist=new URL('../dist/',import.meta.url)
  await page.route(url=>url.origin===origin && !/^\/(api|sites)\//.test(url.pathname),route=>{
    const request=route.request(), path=new URL(request.url()).pathname
    if (request.resourceType()==='document') return route.fulfill({path:fileURLToPath(new URL('index.html',dist))})
    if (path.startsWith('/assets/')) return route.fulfill({path:fileURLToPath(new URL('assets/'+basename(path),dist))})
    return route.fallback()
  })
})

test('wind scenarios reproduce the reference, disturbances, thermal lag and integrated energy', () => {
  const run = (scenario: Scenario, severity=100) => simulate({ scenario, wind:9, severity })
  const baseline = run('normal')
  const unit = simulate({scenario:'normal',wind:9,severity:100,capacityMW:48})
  expect(unit.energy).toBeCloseTo(baseline.energy*48/5,10)
  expect(unit.frames[60].active_power).toBeCloseTo(baseline.frames[60].active_power*48/5,10)
  expect(unit.frames[60].gearbox_oil_temperature).toBe(baseline.frames[60].gearbox_oil_temperature)
  for (const scenario of Object.keys(scenarios) as Scenario[]) {
    const result = run(scenario)
    expect(result.frames).toHaveLength(duration/step+1)
    expect(run(scenario,0)).toEqual(baseline)
    expect(result.frames.every(f=>signals.every(id=>Number.isFinite(f[id])) && f.active_power>=0 && f.active_power<=reference.ratedMW)).toBe(true)
    const integrated = result.frames.slice(1).reduce((mwh,f,i)=>mwh+(result.frames[i].active_power+f.active_power)*step/7200,0)
    expect(result.energy).toBeCloseTo(integrated,10)
  }
  expect(run('gust').energy).toBeGreaterThan(baseline.energy)
  for (const kind of ['yaw','icing','cooling','curtailment'] as const) expect(run(kind).energy).toBeLessThan(baseline.energy)
  const storm=run('storm').frames
  expect(storm.some(f=>f.wind_speed>=reference.cutOut && f.active_power===0 && f.state==='Fırtına duruşu')).toBe(true)
  expect(storm.at(-1)!.state).toBe('Üretimde')
  expect(run('cooling').frames[80].gearbox_oil_temperature).toBeGreaterThan(baseline.frames[80].gearbox_oil_temperature+25)
  expect(run('icing').frames[60].bearing_vibration).toBeGreaterThan(baseline.frames[60].bearing_vibration+1)
})

async function capture(page: Page, name: string, selector?: string) {
  const out=process.env.YONT_IO_E2E_CAPTURE
  if (out) {
    await mkdir(out,{recursive:true})
    await page.evaluate(async()=>{ window.scrollTo({top:0,behavior:'instant'}); await document.fonts.ready; await new Promise(requestAnimationFrame) })
    const path=out+'/'+name+'.png'
    if (selector) await page.locator(selector).screenshot({path,animations:'disabled'})
    else await page.screenshot({path,animations:'disabled',fullPage:true})
  }
}
async function login(page: Page) {
  test.skip(process.env.YONT_IO_FLEET_DEMO_E2E !== '1' || !process.env.YONT_IO_ENGINEER_PASSWORD)
  const response=await page.request.post('/api/v1/session/login',{data:{username:'engineer',password:process.env.YONT_IO_ENGINEER_PASSWORD}})
  expect(response.ok()).toBe(true)
  await page.addInitScript(()=>{ localStorage.setItem('yont-io.language','tr'); localStorage.setItem('yont-io.theme','light') })
  await page.emulateMedia({ reducedMotion:'reduce' })
}
const scope={site_id:'demo-res',equipment_id:'generator-1'}
const plant='/plants?site=demo-res&equipment=generator-1'

test('a scoped wind installation shows quality and missing channels in English and can simulate without WebGL',async({page})=>{
  const at='2025-06-21T09:00:00.000Z', time=Date.parse(at), equipment='t1', site='wind-test'
  const reads: {site_id:string;equipment_id:string;signal:string;start?:string;end:string;projection?:string}[]=[]
  const declared=['wind_speed','rotor_speed','blade_pitch','yaw_error','generator_temperature','gearbox_oil_temperature','active_power']
  await page.addInitScript(()=>{localStorage.setItem('yont-io.language','en');localStorage.setItem('yont-io.theme','dark')})
  await page.route('**/api/v1/**',route=>{
    const path=new URL(route.request().url()).pathname.split('/api/v1')[1]
    const send=(json:unknown)=>route.fulfill({json})
    if (path==='/session/providers') return send({mode:'pilot'})
    if (path==='/session') return send({subject:'operator',roles:['operator'],sites:[site],site_id:site,enterprise:'Wind test',
      equipment_ids:[equipment],synthetic:false})
    if (path==='/session/portal') return send({layout:{},revision:1})
    if (path==='/modules') return send({modules:['plants','trend'].map(id=>({id,name:id,route:'/'+id}))})
    if (path==='/assets') return send({assets:[
      {id:equipment,site_id:site,name:'Turbine 1',kind:'wind_turbine',capacity_mw:10,signals:declared.map((id,i)=>i%2?{id}:id)},
    ]})
    if (path==='/series/query') {
      const query=route.request().postDataJSON()
      reads.push(query)
      const sample={source:'opcua-report',source_time:at,record_id:'m1',revision:1,quality:'good',normalized_unit:reference.sensors[query.signal as keyof typeof reference.sensors].unit,normalized_value:7.2}
      if (query.signal==='wind_speed') {
        if (query.start) return send({samples:[]})
        sample.source_time=new Date(time-21*60000).toISOString()
      }
      if (query.signal==='rotor_speed') sample.quality='bad'
      if (query.signal==='blade_pitch') sample.normalized_unit='rad'
      if (query.signal==='generator_temperature') sample.source_time=new Date(time+1000).toISOString()
      return send({samples:query.signal==='gearbox_oil_temperature'?[]:[{...sample,withdrawn:query.signal==='yaw_error'}]})
    }
    return send({})
  })
  await page.goto('/plants?site='+site+'&equipment='+equipment+'&at='+encodeURIComponent(at))
  const twin=page.getByRole('region',{name:'Wind farm digital twin',exact:true})
  const sensors=twin.locator('.twin-rows')
  await expect(sensors.locator('[data-channel=active_power] strong')).toHaveText('7.2 MW')
  for (const [channel,status] of Object.entries({wind_speed:'Stale sample',rotor_speed:'Bad',blade_pitch:'Unit mismatch',
    bearing_vibration:'Not in catalogue',yaw_error:'No sample',generator_temperature:'No sample',gearbox_oil_temperature:'No sample'})) {
    const row=sensors.locator('[data-channel='+channel+']')
    await expect(row.locator('strong')).toContainText('—')
    await row.click()
    await expect(page.locator('.twin-inspector')).toContainText(status)
  }
  expect([...new Set(reads.map(q=>q.signal))].sort()).toEqual([...declared].sort())
  expect(reads.every(q=>q.site_id===site && q.equipment_id===equipment && Date.parse(q.end)===time+1)).toBe(true)
  const snapshots=reads.filter(q=>!q.projection)
  expect(snapshots.filter(q=>q.signal==='active_power').every(q=>q.start===new Date(time-15*60000).toISOString())).toBe(true)
  expect(snapshots.filter(q=>q.signal==='wind_speed').map(q=>q.start)).toEqual([new Date(time-15*60000).toISOString(),undefined])
  await page.evaluate(()=>{
    const original=HTMLCanvasElement.prototype.getContext
    Object.defineProperty(HTMLCanvasElement.prototype,'getContext',{value:function(this:HTMLCanvasElement,...args:Parameters<typeof original>) {
      return String(args[0]).includes('webgl') ? null : Reflect.apply(original,this,args)
    }})
  })
  await page.getByRole('button',{name:'3D turbine'}).click()
  await expect(page.locator('.wind-scene [role=status]')).toContainText('3D graphics are unavailable')
  await expect(page.locator('.wind-viewport')).toHaveAttribute('data-view','field')
  await page.getByRole('button',{name:'Run simulation'}).click()
  await expect(sensors.locator('[data-channel=bearing_vibration] strong')).not.toContainText('—')
  await page.getByRole('button',{name:'Return to historical data'}).click()
  await expect(sensors.locator('[data-channel=bearing_vibration] strong')).toContainText('—')
  await page.getByRole('button',{name:'Drivetrain assembly',exact:true}).click()
  await page.locator('.wind-viewport [data-part=gearbox]').click()
  await page.getByRole('button',{name:'Plant components',exact:true}).click()
  await expect(page.locator('.wind-history')).toContainText('Not in catalogue')
  expect(reads.some(q=>q.signal==='gearbox_oil_pressure')).toBe(false)
  await page.getByRole('button',{name:'Drivetrain assembly',exact:true}).click()
  await page.getByRole('button',{name:'Open 3D cutaway'}).click()
  await expect(page.locator('.wind-viewport')).toHaveAttribute('data-view','assembly')
  await expect(page.locator('.wind-viewport [data-part]')).toHaveCount(5)
  await page.getByRole('button',{name:'Blade cross-section',exact:true}).click()
  await expect(page.locator('.wind-viewport')).toHaveAttribute('data-view','assembly')
  await expect(page.locator('.wind-scene [role=status]')).toContainText('3D graphics are unavailable')
  await page.goto('/plants?site='+site+'&equipment=ungranted')
  await expect(twin).toHaveCount(0)
  await expect(page.locator('.equipment-list')).toBeVisible()
  await expect(page.locator('.wind-workspace')).toHaveCount(0)
})

test('Atlas shares the wind exterior, hands its equipment and time to Plants, and keeps sensor tools in Plants',async({page})=>{
  await login(page)
  const errors:string[]=[], atlasSignals=new Set<string>()
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',req=>{ if(req.url().endsWith('/series/query') && new URL(page.url()).pathname==='/atlas') atlasSignals.add(req.postDataJSON().signal) })
  const records=await page.request.post('/sites/demo-res/api/v1/series/query',{data:{...scope,signal:'wind_speed',order:'desc',limit:1}})
  expect(records.ok()).toBe(true)
  const [sample]= (await records.json()).samples
  expect(sample?.quality).toBe('good')
  const selectedTime=new Date(sample.source_time).toISOString()
  await page.goto('/atlas?site=demo-res&equipment=generator-1&at='+encodeURIComponent(selectedTime))
  await expect(page.locator('.atlas-wind-exterior')).toBeVisible()
  await expect(page.locator('.atlas-place [data-model=illustrative]')).toHaveAttribute('data-state','ready')
  await expect(page.locator('.atlas-scene')).toHaveAttribute('data-pitch','56.0')
  await expect(page.locator('.wind-lab,.wind-pin,.twin-sensors')).toHaveCount(0)
  expect([...atlasSignals]).toEqual(['active_power'])
  const image=await page.locator('.atlas-wind-exterior').getAttribute('src')
  await page.getByRole('button',{name:'RES dış görünümünü büyüt'}).click()
  await expect(page.getByRole('dialog',{name:'RES dış görünümü'}).locator('img')).toHaveAttribute('src',image!)
  await page.keyboard.press('Escape')
  await capture(page,'atlas-res')
  await page.getByRole('link',{name:'Open Plant'}).click()
  await expect(page.locator('.wind-workspace')).toHaveAttribute('data-mode','history')
  expect(new URL(page.url()).searchParams.get('at')).toBe(selectedTime)
  await expect(page.locator('.wind-viewport>img')).toHaveAttribute('src',image!)
  const wind=page.locator('[data-channel=wind_speed] strong')
  await expect(wind).toContainText(new Intl.NumberFormat('tr-TR',{maximumFractionDigits:1}).format(sample.normalized_value))
  await expect(page.locator('.twin-rows button')).toHaveCount(signals.length)
  await expect(page.locator('.twin-inspector a')).toHaveAttribute('href',/signal=wind_speed.*end=/)
  await page.getByRole('button',{name:'Canlı izlemeye dön'}).click()
  await expect(page.locator('.wind-workspace')).toHaveAttribute('data-mode','site')
  await expect(page.locator('.twin-rows strong').filter({hasText:'—'})).toHaveCount(0)
  await capture(page,'plants-res')
  if (process.env.YONT_IO_E2E_CAPTURE) {
    const day=new Date(selectedTime)
    day.setUTCHours(9,30,0,0)
    if (day.getTime()>Date.now()) day.setUTCDate(day.getUTCDate()-1)
    await page.goto('/atlas?site=demo-res&equipment=generator-1&at='+encodeURIComponent(day.toISOString()))
    await expect(page.locator('.atlas-place [data-model=illustrative]')).toHaveAttribute('data-state','ready')
    await expect(page.locator('.atlas-scene')).toHaveAttribute('data-pitch','56.0')
    await page.waitForFunction(()=>performance.getEntriesByType('resource').some(r=>r.name.includes('ridge-ground')))
    await capture(page,'atlas-res-gunduz')
  }
  expect(errors).toEqual([])
})

test('wind inspection and simulation update tags, stop export in a storm, and return to the facility',async({page})=>{
  await login(page)
  const errors:string[]=[], reads:string[]=[], writes:string[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',req=>{
    if(req.url().endsWith('/series/query')) reads.push(req.postDataJSON().signal)
    if(/\/ingest\/|\/actions$/.test(req.url())) writes.push(req.url())
  })
  await page.goto(plant)
  const workspace=page.getByRole('region',{name:'RES dijital ikizi',exact:true}), lab=workspace.locator('.wind-lab')
  await expect(workspace).toHaveAttribute('data-mode','site')
  await expect(page.locator('[data-channel=wind_speed] strong')).not.toContainText('—')
  await page.locator('[data-channel=gearbox_oil_temperature]').click()
  await expect(page.locator('.wind-viewport')).toHaveAttribute('data-view','cutaway')
  await page.locator('.wind-pin[data-sensor=generator_temperature]').click()
  await expect(page.locator('.twin-inspector')).toHaveAttribute('data-inspect','generator_temperature')
  await page.getByRole('button',{name:'Sensör etiketleri'}).click()
  await expect(page.locator('.wind-pin')).toHaveCount(0)
  await page.getByRole('button',{name:'Sensör etiketleri'}).click()
  await workspace.getByRole('button',{name:'Simülasyon',exact:true}).click()
  await lab.getByRole('combobox',{name:'Senaryo',exact:true}).selectOption('storm')
  await page.getByRole('button',{name:'Simülasyonu başlat'}).click()
  await expect(workspace).toHaveAttribute('data-mode','scenario')
  await page.getByRole('button',{name:'Duraklat',exact:true}).click()
  const seek=page.getByRole('slider',{name:'Simülasyon zamanı'})
  await seek.evaluate((el:HTMLInputElement)=>{el.value='300';el.dispatchEvent(new Event('input',{bubbles:true}))})
  await expect(lab).toContainText('Fırtına duruşu')
  await expect(page.locator('[data-channel=active_power] strong')).toHaveText('0 MW')
  await expect(page.locator('.twin-inspector')).toContainText('T+05:00')
  await page.getByLabel('Grafik sinyali').selectOption('wind_speed')
  await expect(page.locator('.wind-plot svg')).toHaveAttribute('aria-label',/Rüzgâr hızı/)
  const count=reads.length
  await capture(page,'plants-res-nasel')
  await capture(page,'nasel-sensorleri','.wind-viewport')
  await page.getByRole('button',{name:'3B türbin'}).click()
  await expect(page.locator('.wind-orbit')).toHaveAttribute('data-ready','true')
  await expect(page.locator('.wind-orbit')).toHaveAttribute('data-textured','true')
  await page.getByRole('button',{name:'Naseli yakınlaştır'}).click()
  await expect(page.locator('.wind-orbit canvas')).toBeVisible()
  await page.getByRole('button',{name:'Kamerayı sıfırla'}).click()
  await page.locator('.wind-orbit canvas').press('ArrowRight')
  expect(reads.length).toBe(count)
  await capture(page,'plants-res-3b')
  await workspace.getByRole('button',{name:'Telemetri',exact:true}).click()
  await expect(workspace).toHaveAttribute('data-mode','site')
  await expect.poll(()=>reads.length).toBeGreaterThan(count)
  await workspace.getByRole('button',{name:'Simülasyon',exact:true}).click()
  await lab.getByRole('combobox',{name:'Simülasyon kapsamı'}).selectOption('unit')
  await lab.getByRole('combobox',{name:'Senaryo',exact:true}).selectOption('normal')
  await page.getByRole('button',{name:'Simülasyonu başlat'}).click()
  await expect(page.locator('[data-channel=active_power]')).toContainText('Ünite aktif gücü')
  await expect(lab).toContainText('Güç ve enerji ünite kapasitesine ölçeklenir.')
  await workspace.getByRole('button',{name:'Telemetri',exact:true}).click()
  await page.setViewportSize({width:390,height:844})
  await page.getByRole('button',{name:'Saha görünümü'}).click()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await expect(page.locator('.wind-pin')).toHaveCount(4)
  await capture(page,'plants-res-mobil')
  expect(writes).toEqual([]); expect(errors).toEqual([])
})

test('drivetrain disturbances preserve the shaft ratio, separate fast and slow responses, and locate physical events', () => {
  const settings={wind:9,severity:100}
  const normal=simulate({...settings,scenario:'normal'}), oil=simulate({...settings,scenario:'lubrication'}), bearing=simulate({...settings,scenario:'bearing'})
  for (const run of [normal,oil,bearing]) {
    expect(run.frames.every(f=>f.generator_speed===f.rotor_speed*reference.gearboxRatio && f.gearbox_oil_pressure>0)).toBe(true)
  }
  const pressureLoss=oil.frames.findIndex((f,i)=>normal.frames[i].gearbox_oil_pressure-f.gearbox_oil_pressure>1)
  const oilRise=oil.frames.findIndex((f,i)=>f.gearbox_oil_temperature-normal.frames[i].gearbox_oil_temperature>10)
  expect(pressureLoss).toBeGreaterThan(0); expect(oilRise).toBeGreaterThan(pressureLoss)
  expect(oil.frames[60].gearbox_oil_pressure).toBeLessThan(normal.frames[60].gearbox_oil_pressure*.4)
  expect(bearing.frames[60].bearing_vibration).toBeGreaterThan(normal.frames[60].bearing_vibration+2)
  expect(bearing.frames[80].main_bearing_temperature).toBeGreaterThan(normal.frames[80].main_bearing_temperature+15)
  expect(oil.energy).toBeLessThan(normal.energy); expect(bearing.energy).toBeLessThan(normal.energy)
  const events=scenarioEvents('lubrication',oil.frames,normal.frames)
  expect(events.map(e=>e.channel)).toEqual(['gearbox_oil_pressure','gearbox_oil_temperature'])
  for (const e of events) {
    expect(e.value).toBe(oil.frames[e.time/step][e.channel])
    expect(e.delta).toBeCloseTo(e.value-normal.frames[e.time/step][e.channel],10)
  }
  expect(scenarioEvents('lubrication',normal.frames,normal.frames)).toEqual([])
})

test('sensor history separates source epochs, quality gaps, timing gaps and invalid units', () => {
  const make=(seconds:number,value:number,change:Partial<ChartSample>={}):ChartSample=>({
    source:'A',source_time:new Date(seconds*1000).toISOString(),record_id:String(seconds),epoch:'1',revision:1,quality:'good',
    normalized_value:value,normalized_unit:'bar',...change,
  })
  const samples=[make(0,1),make(5,2),make(10,3,{quality:'bad'}),make(15,4),make(20,5,{epoch:'2'}),
    make(25,6,{normalized_unit:'kPa'}),make(30,7),make(31,8,{source:'B'}),make(96,9),make(97,10,{withdrawn:true}),make(105,11)]
  const window=historyWindow(samples,0,100000,'bar','A')
  expect(window.total).toBe(8)
  expect(window.segments.map(rows=>rows.map(p=>p.value))).toEqual([[1,2],[4],[5],[7],[9]])
  expect(historyWindow(samples,31000,32000,'bar').points.map(p=>p.value)).toEqual([8])
  expect(historyWindow(samples,0,100000,'bar','missing').points).toEqual([])
})

test('the component inspector links the mechanical cutaway, historian and lubrication simulation', async({page})=>{
  test.setTimeout(90000)
  await login(page)
  const errors:string[]=[], reads:{signal:string;projection?:string;source?:string;start?:string;end:string}[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.url().endsWith('/series/query')) reads.push(r.postDataJSON())})
  const response=await page.request.post('/sites/demo-res/api/v1/series/query',{data:{...scope,signal:'gearbox_oil_pressure',order:'desc',limit:1}})
  const [observed]=(await response.json()).samples
  expect(observed?.quality).toBe('good')
  const instant=new Date(observed.source_time).toISOString()
  await page.goto(plant+'&at='+encodeURIComponent(instant))
  await page.getByRole('button',{name:'Bileşen açılımı',exact:true}).click()
  const stage=page.locator('.wind-viewport'), info=page.locator('.wind-component-inspection')
  await expect(stage.locator('[data-part]')).toHaveCount(5)
  await stage.locator('[data-part=gearbox]').click()
  await expect.poll(()=>new URL(page.url()).searchParams.get('component')).toBe('gearbox')
  await page.reload()
  await expect(stage).toHaveAttribute('data-view','assembly')
  const components=page.getByRole('button',{name:'Santral bileşenleri',exact:true})
  await components.click()
  await expect(info).toHaveAttribute('data-component','gearbox')
  expect(new URL(page.url()).searchParams.get('at')).toBe(instant)
  await expect(info.getByRole('img',{name:'Yağlama basıncı · Sensör geçmişi'})).toBeVisible()
  const history=info.locator('.wind-history'), range=history.getByRole('slider',{name:'Geçmiş örneği'})
  await expect(range).toBeEnabled()
  await history.getByRole('button',{name:'2 dk',exact:true}).click()
  await expect.poll(()=>[...reads].reverse().find(q=>q.projection==='chart' && q.signal==='gearbox_oil_pressure')?.start)
    .toBe(new Date(Date.parse(instant)-120000).toISOString())
  expect(reads.filter(q=>q.projection==='chart' && q.signal==='gearbox_oil_pressure').every(q=>q.source==='fleet-demo' && Date.parse(q.end)===Date.parse(instant)+1)).toBe(true)
  await range.focus(); await range.press('Home'); await expect(range).toHaveValue('0')
  await capture(page,'bilesen-yag-gecmisi','.wind-component-inspection')
  await page.getByRole('button',{name:'Bileşen açılımı',exact:true}).click()
  await capture(page,'bilesen-acilimi','.wind-scene')
  await stage.getByRole('button',{name:'3B kesitte aç'}).click()
  await expect(stage.locator('.wind-orbit')).toHaveAttribute('data-open','true')
  const gap=stage.getByRole('slider',{name:'Parça aralığı'})
  await gap.focus(); await gap.press('End')
  await expect(stage.locator('.wind-orbit')).toHaveAttribute('data-separation','100')
  await expect(stage.locator('[data-sensor=gearbox_oil_pressure]')).toBeVisible()
  await capture(page,'bilesen-3b','.wind-viewport')
  await components.click()
  await info.locator('[data-scenario=lubrication]').click()
  await expect(page.locator('.wind-workspace')).toHaveAttribute('data-mode','scenario')
  await expect(info.locator('[data-comparison=gearbox_oil_pressure]')).toBeVisible()
  const lab=page.locator('.wind-lab')
  await expect(lab.getByLabel('Senaryo',{exact:true})).toHaveValue('lubrication')
  const count=reads.length
  await lab.locator('[data-event-channel=gearbox_oil_temperature]').click()
  await expect(info.locator('[data-comparison=gearbox_oil_temperature]')).toBeVisible()
  await expect(lab.getByLabel('Grafik sinyali')).toHaveValue('gearbox_oil_temperature')
  expect(reads.length).toBe(count)
  await capture(page,'bilesen-senaryosu','.wind-lab')
  await info.getByRole('button',{name:'Ölçüm geçmişine dön'}).click()
  await expect(history.getByRole('img')).toBeVisible()
  await page.setViewportSize({width:390,height:844})
  await page.getByRole('button',{name:'Bileşen açılımı',exact:true}).click()
  await stage.locator('[data-part=bearing]').click()
  await expect.poll(()=>new URL(page.url()).searchParams.get('component')).toBe('bearing')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await capture(page,'bilesen-mobil','.wind-scene')
  expect(errors).toEqual([])
})


test('planetary and parallel stages drive the supported shaft ratio and keep probes attached to each component', () => {
  for (const stage of planetStages) expect(stage.sun+2*planetTeeth(stage)).toBe(stage.ring)
  for (const angle of [0,.25,1.7,Math.PI*2,-.8]) {
    const pose=gearPose(angle)
    expect(pose.first.sun).toBeCloseTo(4*angle,10)
    expect(pose.second.sun).toBeCloseTo(20*angle,10)
    expect(pose.output).toBeCloseTo(-reference.gearboxRatio*angle,10)
    expect(pose.output*parallelStage.pinion+pose.wheel*parallelStage.wheel).toBeCloseTo(0,9)
  }
  const model=buildDrivetrain()
  const start=model.parts.generator.position.z
  model.separate(1);model.rotate(2.1,8)
  expect(model.parts.generator.position.z).toBeLessThan(start)
  expect(model.anchors.generator_temperature.parent).toBe(model.parts.generator)
  model.isolate('gearbox')
  expect(Object.values(model.parts).filter(part=>part.visible)).toEqual([model.parts.gearbox])
  model.isolate(null)
  expect(Object.values(model.parts).every(part=>part.visible)).toBe(true)
})

test('a 3D deep link inspects all five assemblies and allows a manual turn without altering historian data', async({page})=>{
  test.setTimeout(90000)
  await login(page)
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message))
  await page.goto(plant+'&component=gearbox&view=3d')
  const stage=page.locator('.wind-orbit'), tools=page.locator('.wind-mechanical-tools')
  await expect(stage).toHaveAttribute('data-ready','true')
  await expect(stage).toHaveAttribute('data-focus','gearbox')
  await expect(page.locator('.wind-viewport [data-sensor=gearbox_oil_pressure]')).toBeVisible()
  const focus=tools.getByRole('combobox',{name:'3B odak'})
  await tools.getByRole('button',{name:'Bileşeni ayır'}).click()
  await expect(stage).toHaveAttribute('data-isolated','true')
  await tools.getByRole('button',{name:'Elle çevir'}).click()
  const turn=tools.getByRole('slider',{name:'Rotor açısı'})
  await turn.focus(); await turn.press('End')
  await expect(stage).toHaveAttribute('data-hand-angle','360')
  await stage.getByRole('button',{name:'Eksen boyunca bak'}).click()
  const gear=tools.getByRole('combobox',{name:'Dişli kademesi'})
  for(const [id,labels] of [['first',3],['second',3],['parallel',2]] as const){
    await gear.selectOption(id)
    await expect(stage).toHaveAttribute('data-gear-stage',id)
    await expect(page.locator('.wind-gear-marker')).toHaveCount(labels)
    await expect.poll(()=>new URL(page.url()).searchParams.get('stage')).toBe(id)
    if(id==='first')await capture(page,'3b-planet-kademeleri','.wind-scene')
    if(id==='parallel'){
      await page.reload()
      await expect(stage).toHaveAttribute('data-gear-stage','parallel')
      await expect(page.locator('.wind-gear-marker').filter({hasText:'Pinyon'})).toContainText('20')
      await expect(tools.locator('.wind-stage-speed b')).toHaveText(/[0-9].*→.*[0-9].*rpm/)
      await capture(page,'3b-helisel-cikis','.wind-scene')
    }
  }
  await gear.selectOption('')
  await expect(page.locator('.wind-gear-marker')).toHaveCount(0)
  await tools.getByRole('button',{name:'Elle çevir'}).click()
  for(const [id,tag] of [['rotor','blade_pitch'],['bearing','bearing_vibration'],['generator','generator_speed'],['yaw','yaw_error']]) {
    await focus.selectOption(id)
    await expect(stage).toHaveAttribute('data-focus',id)
    await expect(page.locator('.wind-viewport [data-sensor='+tag+']')).toBeVisible()
    await expect.poll(()=>new URL(page.url()).searchParams.get('component')).toBe(id)
    await capture(page,'3b-parca-'+id,'.wind-viewport')
  }
  await tools.getByRole('button',{name:'Elle çevir'}).click()
  await expect(stage).not.toHaveAttribute('data-hand-angle','360')
  await focus.selectOption('')
  await expect(stage).toHaveAttribute('data-isolated','false')
  await stage.getByRole('button',{name:'Kamerayı sıfırla'}).click()
  await capture(page,'3b-aktarma-hatti','.wind-scene')
  const canvas=stage.locator('canvas')
  const contact=await page.locator('.wind-viewport').evaluate(view=>{
    const buttons=Array.from(view.querySelectorAll<HTMLButtonElement>('[data-sensor]'))
    const index=buttons.findIndex(pin=>pin.dataset.sensor==='generator_temperature')
    const line=view.querySelectorAll<SVGPolylineElement>('.wind-leaders polyline')[index]
    const dot=line.points.getItem(0),rect=view.querySelector('canvas')!.getBoundingClientRect()
    return {x:rect.width*dot.x/100,y:rect.height*dot.y/100}
  })
  await canvas.click({position:contact})
  await expect(focus).toHaveValue('generator')
  await expect.poll(()=>new URL(page.url()).searchParams.get('component')).toBe('generator')

  await page.setViewportSize({width:390,height:844})
  await focus.selectOption('gearbox')
  await expect(page.locator('.wind-viewport [data-sensor=gearbox_oil_pressure]')).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await capture(page,'3b-mobil','.wind-scene')
  await stage.getByRole('button',{name:'Naseli kapat'}).click()
  await expect(stage).toHaveAttribute('data-open','false')
  await expect(tools).toHaveCount(0)
  await stage.getByRole('button',{name:'Kule girişine yaklaş'}).click()
  await expect(stage).toHaveAttribute('data-exterior-stop','tower')
  await page.setViewportSize({width:1440,height:1000})
  await capture(page,'3b-kule-girisi','.wind-viewport')
  await stage.getByRole('button',{name:'Naseli yakınlaştır'}).click()
  await expect(stage).toHaveAttribute('data-exterior-stop','nacelle')
  await capture(page,'3b-nasel-disi','.wind-viewport')
  await stage.getByRole('button',{name:'Bakım platformunu incele'}).click()
  await expect(stage).toHaveAttribute('data-exterior-stop','service')
  await capture(page,'nasel-bakim-platformu','.wind-viewport')
  expect(errors).toEqual([])
})

test('the shared blade perimeter and the three section models agree with the reference blade', () => {
  expect(bladeLength).toBeCloseTo(61.5,3)
  const root=profileAt(0), shoulder=profileAt(14.35), outer=profileAt(47.15)
  expect(root.height(.5,true)-root.height(.5,false)).toBeCloseTo(3.542,6)
  expect(shoulder.chord).toBeCloseTo(4.652,5)
  expect(outer.twist).toBeCloseTo(2.319,4)
  expect(profileAt((14.35+18.45)/2).chord).toBeCloseTo((4.652+4.458)/2,6)
  expect(shoulder.height(.35,true)-shoulder.height(.35,false)).toBeGreaterThan(outer.height(.35,true)-outer.height(.35,false))
  const turbine=buildTurbine({movingExterior:true})
  let meshCount=0
  turbine.root.traverse(node=>{if(node instanceof Mesh)meshCount++})
  expect(meshCount).toBeLessThan(35)
  expect(turbine.blades.every(blade=>blade.parent?.rotation.x===reference.precone*Math.PI/180)).toBe(true)
  expect(turbine.anchors.blade_pitch.parent).toBe(turbine.blades[0])
  for(const station of bladeSections) {
    const model=buildBladeCutaway(station.id)
    expect(model.chord).toBe(profileAt(station.span).chord)
    expect(model.lid.parent).toBe(model.root)
    const axis=new Vector3(model.pitchAxis,0,0)
    expect(model.setPitch(85)).toBeLessThan(0)
    expect(model.root.localToWorld(axis.clone()).distanceTo(axis)).toBeLessThan(1e-8)
    expect(model.anchors.length).toBe(station.labels.length)
    expect(model.anchors.every(point=>point.toArray().every(Number.isFinite))).toBe(true)
  }
})

test('the whole blade section stays inside the camera at operating and feathered pitch',()=>{
  for(const station of bladeSections) {
    const model=buildBladeCutaway(station.id)
    for(const pitch of [-6,0,45,85]) for(const aspect of [16/9,1,0.7]) {
      model.setPitch(pitch)
      const camera=new PerspectiveCamera(40,aspect,.07,80),target=model.root.localToWorld(model.center.clone())
      const back=new Vector3(2.75,2.23,5.55).normalize()
      camera.position.copy(back).multiplyScalar(model.viewDistance(target,back,aspect,camera.fov)).add(target)
      camera.lookAt(target);camera.updateMatrixWorld(true)
      const extent=model.outline.reduce((max,point)=>{
        const projected=point.clone().applyMatrix4(model.root.matrixWorld).project(camera)
        return Math.max(max,Math.abs(projected.x),Math.abs(projected.y))
      },0)
      expect(extent).toBeLessThan(.841)
    }
  }
})

test('blade construction opens from Plants, follows pitch and preserves the section through reload', async({page})=>{
  test.setTimeout(95000)
  await login(page)
  const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message))
  await page.goto(plant)
  await page.getByRole('button',{name:'Kanat kesiti',exact:true}).click()
  const orbit=page.locator('.wind-orbit'), tools=page.locator('.wind-blade-tools')
  await expect(orbit).toHaveAttribute('data-ready','true')
  await expect(orbit).toHaveAttribute('data-blade-section','shoulder')
  await expect(tools).toContainText('DU 35')
  await expect(page.locator('.wind-section-marker')).toHaveCount(3)
  await expect.poll(()=>new URL(page.url()).searchParams.get('section')).toBe('shoulder')
  await capture(page,'kanat-omzu','.wind-scene')
  await tools.getByRole('button',{name:'Kabuk kapalı'}).click()
  await expect(orbit).toHaveAttribute('data-shell','closed')
  await capture(page,'kanat-kapali','.wind-scene')
  await tools.getByRole('button',{name:'Yalnız iç yapı'}).click()
  await expect(orbit).toHaveAttribute('data-shell','core')
  await tools.getByRole('button',{name:'Üst kabuk açık'}).click()
  await expect(orbit).toHaveAttribute('data-shell','open')
  await tools.getByRole('button',{name:'Kanat kökü',exact:true}).click()
  await expect(page.locator('.wind-section-marker').filter({hasText:'Çelik kök burcu'})).toBeVisible()
  await expect(page.locator('.wind-section-marker')).toHaveCount(3)
  await capture(page,'kanat-koku','.wind-scene')
  await tools.getByRole('button',{name:'Dış kanat',exact:true}).click()
  await expect(tools).toContainText('NACA 64')
  await expect.poll(()=>new URL(page.url()).searchParams.get('section')).toBe('outer')
  await page.reload()
  await expect(orbit).toHaveAttribute('data-blade-section','outer')
  await expect(page.locator('.wind-section-marker').filter({hasText:'Yıldırım iletkeni'})).toBeVisible()
  await capture(page,'dis-kanat','.wind-scene')
  await tools.getByRole('button',{name:/Hatveyi uygula/}).click()
  await expect(orbit).toHaveAttribute('data-section-pitch',/^-?\d+(\.\d+)?$/)
  await expect(tools.getByRole('button',{name:/Hatveyi uygula/})).toHaveAttribute('aria-pressed','true')
  await page.setViewportSize({width:390,height:844})
  await orbit.locator('canvas').press('Home')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await expect(tools.getByRole('button',{name:'Dış kanat'})).toBeVisible()
  await capture(page,'kanat-mobil','.wind-scene')
  await page.getByRole('button',{name:'3B türbin',exact:true}).click()
  await expect(orbit).toHaveAttribute('data-focus','rotor')
  await expect(orbit).not.toHaveAttribute('data-blade-section',/./)
  await expect.poll(()=>new URL(page.url()).searchParams.has('section')).toBe(false)
  await expect(page.locator('.wind-viewport [data-sensor=blade_pitch]')).toBeVisible()
  expect(errors).toEqual([])
})
