import { expect, test, type Page } from '@playwright/test'
import { cycleBalance } from '../src/plants/thermal/balance'
import { mkdir } from 'node:fs/promises'
import { Box3, DoubleSide, Mesh, MeshBasicMaterial, Raycaster, Vector3 } from 'three'
import { combustionLiner, condenserTubeCenters, openCondenserTube, tubeSheet } from '../src/plants/thermal/machinedDetails'
import { buildMachinery } from '../src/plants/thermal/machinery'
import { instrumentLocation, parts, partSignals } from '../src/plants/thermal/inspection'
import type { EquipmentId } from '../src/plants/thermal/equipment'
import { duration, initialFrame, scenarios, signals, simulate, stepSeconds, type Scenario } from '../src/plants/thermal/model'

test('combined-cycle scenarios preserve the starting frame and produce distinct, bounded responses', () => {
  const base = initialFrame(100, { active_power: 81, main_steam_pressure: 79 }).frame
  expect(base.main_steam_pressure).toBe(79)
  expect(initialFrame(100, { active_power: 0, main_steam_pressure: 0 }).frame.active_power).toBe(80)
  const end = Object.fromEntries((Object.keys(scenarios) as Scenario[]).map(name => {
    const frames = simulate(100, base, name, scenarios[name].initial)
    expect(frames.length).toBe(1+duration/stepSeconds)
    expect(frames[0]).toEqual(base)
    expect(frames.every(f => signals.every(id => Number.isFinite(f[id]) && f[id] >= 0) && f.active_power <= 100)).toBe(true)
    return [name, frames.at(-1)!]
  }))
  expect(base.active_power).toBe(81)
  expect(end.ramp.active_power).toBeGreaterThan(base.active_power)
  expect(end.turndown.fuel_gas_flow).toBeLessThan(base.fuel_gas_flow)
  expect(end.ambient.intake_air_temperature).toBeGreaterThan(base.intake_air_temperature)
  expect(end.ambient.active_power).toBeLessThan(base.active_power)
  expect(end.cooling.condenser_pressure).toBeGreaterThan(base.condenser_pressure)
  expect(end.cooling.active_power).toBeLessThan(base.active_power)
  expect(end.recovery.stack_temperature).toBeGreaterThan(base.stack_temperature)
  expect(end.recovery.steam_flow).toBeLessThan(base.steam_flow)
})

test('the generator ledger closes at every step and each disturbance follows its equipment', () => {
  for (const mw of [40, 80, 100]) {
    const base = initialFrame(100, {active_power: mw}).frame
    const fuelInput = base.fuel_gas_flow * 48 / 3.6
    expect(cycleBalance(base).rejectedHeat!).toBeLessThan(fuelInput - base.active_power)
    for (const scenario of Object.keys(scenarios) as Scenario[]) {
      for (const size of [scenarios[scenario].min, scenarios[scenario].max]) {
        const frames = simulate(100, base, scenario, size)
        for (const frame of frames) {
          expect(Math.abs(cycleBalance(frame).net! - frame.active_power)).toBeLessThan(1e-8)
          expect(frame.cooling_water_outlet_temperature).toBeGreaterThan(frame.cooling_water_inlet_temperature)
        }
      }
    }
  }
  const base = initialFrame(100, {}).frame
  const filter = simulate(100, base, 'filter', 5).at(-1)!
  expect(filter.inlet_filter_dp).toBeGreaterThan(base.inlet_filter_dp)
  expect(filter.compressor_discharge_pressure).toBeLessThan(base.compressor_discharge_pressure)
  expect(filter.gt_gross_power).toBeLessThan(base.gt_gross_power)
  const reducedFlow = simulate(100, base, 'circulation', 20).at(-1)!
  expect(reducedFlow.cooling_water_flow / base.cooling_water_flow).toBeCloseTo(.8, 4)
  expect(reducedFlow.condenser_pressure).toBeGreaterThan(base.condenser_pressure)
  expect(reducedFlow.cooling_water_outlet_temperature).toBeGreaterThan(base.cooling_water_outlet_temperature)
  expect(cycleBalance(reducedFlow).rejectedHeat).toBeCloseTo(cycleBalance(base).rejectedHeat!, 6)
  const extraLoad = simulate(100, base, 'auxiliary', 3).at(-1)!
  expect(extraLoad.gt_gross_power).toBeCloseTo(base.gt_gross_power, 8)
  expect(extraLoad.st_gross_power).toBeCloseTo(base.st_gross_power, 8)
  expect(extraLoad.auxiliary_power - base.auxiliary_power).toBeCloseTo(3, 5)
  expect(extraLoad.active_power).toBeCloseTo(base.active_power - 3, 5)
  const offset = { ...base, active_power: base.active_power - .5 }
  const final = simulate(100, offset, 'filter', 4).at(-1)!
  expect(cycleBalance(final).net! - final.active_power).toBeCloseTo(.5, 8)
})

test('calculated indicators require only their own synchronized and valid inputs', () => {
  const base = initialFrame(100, {}).frame
  const times = Object.fromEntries(signals.map(key => [key,100000]))
  const result = cycleBalance(base, times)
  expect(result.net).toBeCloseTo(80)
  expect(result.waterRise).toBeCloseTo(9)
  expect(result.efficiency).toBeCloseTo(80 * 3.6 / (10.68 * 48) * 100)
  expect(result.rejectedHeat).toBeCloseTo(4680 * 4.18 * 9 / 3600)
  const mixed = cycleBalance({...base, active_power: undefined}, {...times, gt_gross_power: 94000})
  expect(mixed.net).toBeUndefined()
  expect(mixed.efficiency).toBeUndefined()
  expect(mixed.rejectedHeat).toBe(result.rejectedHeat)
  expect(cycleBalance({...base, fuel_gas_flow: 0}).efficiency).toBeUndefined()
  expect(cycleBalance(base, {...times, cooling_water_flow: 94999}).rejectedHeat).toBeUndefined()
  expect(cycleBalance(base, {...times, cooling_water_flow: 95000}).rejectedHeat).toBe(result.rejectedHeat)
})

async function openDemo(page: Page) {
  test.skip(process.env.YONT_IO_FLEET_DEMO_E2E !== '1' || !process.env.YONT_IO_ENGINEER_PASSWORD)
  expect((await page.request.post('/api/v1/session/login', { data: {
    username:'engineer', password:process.env.YONT_IO_ENGINEER_PASSWORD,
  } })).ok()).toBe(true)
  await page.addInitScript(() => { localStorage.setItem('yont-io.language','tr'); localStorage.setItem('yont-io.theme','dark') })
  await page.emulateMedia({ reducedMotion: 'reduce' })
}
async function capture(page: Page, name: string, equipmentOnly = false) {
  const dir = process.env.YONT_IO_E2E_CAPTURE
  if (dir) {
    await mkdir(dir, {recursive:true})
    const view = equipmentOnly ? page.locator('.thermal-stage') : page
    await view.screenshot({path:dir+'/'+name+'.png', animations:'disabled'})
  }
}

test('Atlas exterior opens the scoped instrumented twin and its isolated scenario controls', async ({page}) => {
  await openDemo(page)
  test.setTimeout(90000)
  const errors: string[] = [], writes: string[] = []
  page.on('pageerror', e=>errors.push(e.message))
  page.on('request', r=>{if (/\/ingest\/|\/actions(?:\?|$)/.test(r.url())) writes.push(r.url())})
  await page.goto('/atlas?site=demo-termik&equipment=generator-1')
  await expect(page.locator('.atlas-place [data-model=illustrative]')).toHaveAttribute('data-state','ready',{timeout:20000})
  await expect(page.locator('.thermal-lab')).toHaveCount(0)
  const exterior = page.getByRole('button',{name:'Termik dış görünümü büyüt'})
  const exteriorSrc = await exterior.locator('img').getAttribute('src')
  await exterior.click()
  const photo = page.getByRole('dialog',{name:'Termik santralin dış görünümü'})
  await expect(photo.locator('img')).toHaveAttribute('src',exteriorSrc!)
  await photo.getByRole('button',{name:'Kapat'}).click()
  await capture(page,'termik-atlas')
  await page.getByRole('link',{name:'Open Plant'}).click()
  const twin = page.locator('.thermal-workspace'), lab=page.locator('.thermal-lab'), register=page.locator('.thermal-register')
  await expect(twin).toHaveAttribute('data-mode','observation')
  await expect(register.getByText('İyi',{exact:true})).toHaveCount(signals.length)
  await expect(twin.locator('[data-pin]')).toHaveCount(6)
  await expect(twin.locator('img')).toHaveJSProperty('naturalWidth',1672)
  await expect(register.locator('[data-signal=main_steam_pressure]')).toContainText('Demo simülatörü')
  await capture(page,'termik-plants')
  await twin.getByRole('button',{name:'Dış görünüm',exact:true}).click()
  await expect(twin.locator('.thermal-viewport img')).toHaveAttribute('src',exteriorSrc!)
  await twin.getByRole('button',{name:'Kesit',exact:true}).click()
  await register.getByRole('button',{name:'HRSG-TT-303'}).click()
  await expect(twin.locator('[data-pin=stack_temperature]')).toHaveAttribute('aria-pressed','true')
  await expect(page.locator('.thermal-sensor-detail')).toContainText('Baca gazı sıcaklığı')
  await twin.getByRole('button',{name:'3B',exact:true}).click()
  await expect(twin.locator('.thermal-scene canvas')).toBeVisible()
  await expect(twin.locator('[data-pin]')).toHaveCount(6)
  await twin.getByRole('button',{name:'Ekipmana yaklaş'}).click()
  await twin.getByRole('button',{name:'Genel görünüm'}).click()
  await capture(page,'termik-3b')
  await twin.getByRole('button',{name:'Kesit',exact:true}).click()
  await twin.getByRole('button',{name:'Simülasyon',exact:true}).click()
  await lab.getByLabel('Senaryo',{exact:true}).selectOption('cooling')
  await lab.getByLabel('Oynatma hızı').selectOption('60')
  await lab.getByRole('button',{name:'Simülasyonu başlat'}).click()
  await expect(twin).toHaveAttribute('data-mode','running')
  await lab.getByRole('button',{name:'Duraklat',exact:true}).click()
  await expect(twin).toHaveAttribute('data-mode','paused')
  const time = lab.getByRole('slider',{name:'Senaryo zamanı'})
  await time.focus(); await time.press('End'); await time.press('ArrowLeft')
  await lab.getByRole('button',{name:'Sürdür',exact:true}).click()
  await expect(twin).toHaveAttribute('data-mode','complete')
  await expect(register.locator('[data-signal=condenser_pressure] td').last()).toHaveText(/^\+/)
  await expect(register.locator('[data-signal=active_power] td').last()).toHaveText(/^-/)
  await capture(page,'termik-senaryo')
  await lab.getByRole('button',{name:'İzlemeye dön'}).click()
  await expect(register.getByText('İyi',{exact:true})).toHaveCount(signals.length)
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await twin.getByRole('button',{name:'Sensör etiketleri',exact:true}).click()
  await expect(twin.locator('[data-pin]')).toHaveCount(0)
  await twin.getByRole('button',{name:'Sensör etiketleri',exact:true}).click()
  await expect(twin.locator('[data-pin]')).toHaveCount(6)
  await page.evaluate(()=>scrollTo(0,0))
  await capture(page,'termik-mobil')
  expect(errors).toEqual([]); expect(writes).toEqual([])
})

test('Plants directory, bilingual controls and reference scenarios work without telemetry or WebGL', async ({page}) => {
  test.setTimeout(90000)
  await openDemo(page)
  await page.route('**/sites/demo-termik/api/v1/series/query',r=>r.fulfill({json:{samples:[],truncated:false}}))
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = function(type: string, ...options: unknown[]) {
      if (type.startsWith('webgl')) return null
      return Reflect.apply(getContext,this,[type,...options])
    } as typeof getContext
  })
  await page.goto('/?fleet=plants')
  const dialog = page.getByRole('dialog',{name:'Plants',exact:true})
  await dialog.locator('[data-fleet-site=demo-termik]').getByRole('link',{name:'Dijital ikiz · Trakya Termik'}).click()
  const twin = page.locator('.thermal-workspace'), lab = twin.locator('.thermal-lab')
  await expect(twin).toBeVisible()
  await page.getByRole('switch',{name:'Türkçe arayüz'}).click()
  await page.getByRole('switch',{name:'Light theme'}).click()
  await twin.getByRole('button',{name:'Simulation',exact:true}).click()
  await expect(lab.getByRole('heading',{name:/^Scenario lab(?:oratory)?$/})).toBeVisible()
  await expect(lab.locator('.thermal-base')).toContainText('80%',{timeout:12000})
  await twin.getByRole('button',{name:'3D',exact:true}).click()
  await expect(twin.locator('.stage-footer')).toContainText('3D graphics are unavailable')
  await expect(twin.locator('[data-pin]')).toHaveCount(6)
  for (const id of Object.keys(scenarios)) {
    await twin.getByRole('button',{name:'Simulation',exact:true}).click()
    await lab.getByRole('combobox',{name:'Scenario',exact:true}).selectOption(id)
    await lab.getByRole('button',{name:'Run simulation',exact:true}).click()
    await expect(twin.locator('[data-signal=active_power] td').nth(4)).toHaveText('80 MW')
    const time=lab.getByRole('slider',{name:'Scenario time'})
    await time.focus(); await time.press('End')
    await expect(twin).toHaveAttribute('data-mode','complete')
    await lab.getByRole('button',{name:'Return to monitoring'}).click()
  }
  await expect(twin.locator('[data-signal=active_power] .reading-value')).toHaveText('— MW')
})

test('historical timestamp, bad quality, stale data, unit mismatch and older catalogues remain explicit', async ({page}) => {
  test.setTimeout(90000)
  await openDemo(page)
  const at=Date.now()-120000, historical=new Date(at).toISOString()
  const endQueries: string[]=[]
  await page.route('**/sites/demo-termik/api/v1/series/query',route=>{
    const q=route.request().postDataJSON()
    endQueries.push(q.end)
    const sample=(signal:string,value:number,unit:string,age:number,quality='good')=>({
      signal,source:'fleet-demo',source_time:new Date(at-age).toISOString(),normalized_value:value,
      normalized_unit:unit,quality,revision:1,record_id:signal,withdrawn:false,
    })
    return route.fulfill({json:{samples:[sample('active_power',75,'MW',0),sample('gt_exhaust_temperature',500,'°C',0,'bad'),
      sample('condenser_pressure',6,'kPa(a)',65000),sample('main_steam_pressure',75,'psi',0)],truncated:false}})
  })
  await page.goto('/atlas?site=demo-termik&equipment=generator-1&at='+encodeURIComponent(historical))
  await page.getByRole('link',{name:'Open Plant'}).click()
  await expect(page).toHaveURL(/\/plants\?site=demo-termik.*equipment=generator-1.*at=/,{timeout:20000})
  await expect(page.locator('.thermal-workspace')).toBeVisible({timeout:20000})
  const register=page.locator('.thermal-register')
  await expect(register.locator('[data-signal=active_power] .reading-value')).toHaveText('75 MW')
  await expect(register.locator('[data-signal=gt_exhaust_temperature]')).toContainText('Hatalı')
  await expect(register.locator('[data-signal=condenser_pressure]')).toContainText('Eski örnek')
  await expect(register.locator('[data-signal=main_steam_pressure]')).toContainText('Birim uyuşmuyor')
  await expect(register.locator('[data-signal=main_steam_pressure] .reading-value')).toContainText('—')
  expect(endQueries).toContain(new Date(at+1).toISOString())
  await expect(page.locator('.thermal-base')).toContainText('1/'+signals.length)
  await expect(page.locator('.thermal-base')).toContainText((signals.length-1)+' etiket modelden tamamlandı')
  await page.route('**/sites/demo-termik/api/v1/assets?*',r=>r.fulfill({json:{assets:[
    {id:'demo-termik',name:'Trakya Termik',kind:'site',technology:'gas'},
    {id:'generator-1',name:'Termik Ünite 1',kind:'generator',technology:'gas',capacity_mw:100,signals:['active_power']},
  ]}}))
  await page.reload()
  await expect(page.locator('.thermal-workspace')).toBeVisible({timeout:20000})
  await expect(register.getByText('Katalogda yok',{exact:true})).toHaveCount(signals.length-1)
  await page.getByRole('button',{name:'Simülasyon',exact:true}).click()
  await page.getByRole('button',{name:'Simülasyonu başlat'}).click()
  await expect(page.locator('.thermal-workspace')).toHaveAttribute('data-mode','running')
  await page.goto('/plants?site=demo-termik&equipment=out-of-scope')
  await expect(page.locator('.unit-twin')).toBeVisible()
  await expect(page.locator('.thermal-workspace')).toHaveCount(0)
})

test('four equipment plates locate all instruments and two scenarios share one baseline and clock', async ({page}) => {
  await openDemo(page)
  await page.goto('/plants?site=demo-termik&equipment=generator-1')
  const twin = page.locator('.thermal-workspace'), lab = twin.locator('.thermal-lab')
  const detail = twin.locator('.thermal-sensor-detail'), photo = twin.locator('.thermal-viewport img')
  await expect(twin.locator('.thermal-register').getByText('İyi',{exact:true})).toHaveCount(signals.length)
  await twin.getByRole('button',{name:'Ekipmanı incele',exact:true}).click()
  const plates = twin.getByRole('group',{name:'Ekipman seçimi'})
  const instrument = twin.getByLabel('Ekipman sensörü')
  const images = new Set<string>(), instruments = new Set<string>()
  for (const [name,id] of [['Gaz türbini','gas'],['Atık ısı kazanı','hrsg'],['Buhar türbini ve jeneratör','steam'],['Kondenser','cooling']]) {
    await plates.getByRole('button',{name,exact:true}).click()
    await expect(photo).toHaveAttribute('data-equipment',id)
    await expect(photo).toHaveAttribute('data-state','ready',{timeout:20000})
    await expect(photo).toHaveJSProperty('naturalWidth',1672)
    images.add((await photo.getAttribute('src'))!)
    const ids = await instrument.locator('option').evaluateAll(options => options.map(o => (o as HTMLOptionElement).value))
    for (const signal of ids) {
      instruments.add(signal)
      await instrument.selectOption(signal)
      await expect(twin.locator('[data-pin='+signal+']')).toHaveAttribute('aria-pressed','true')
    }
    await expect(twin.locator('[data-pin]')).toHaveCount(3)
  }
  expect(images.size).toBe(4)
  expect([...instruments].sort()).toEqual([...signals].sort())
  await page.getByRole('button',{name:'GT-PDT-103',exact:true}).click()
  await expect(photo).toHaveAttribute('data-equipment','gas')
  await expect(detail).toContainText('Emiş filtresi basınç farkı')
  await twin.locator('.thermal-balance').getByRole('button',{name:/Santral iç tüketimi/}).click()
  await expect(photo).toHaveAttribute('data-equipment','steam')
  await expect(twin.locator('[data-pin=auxiliary_power]')).toHaveAttribute('aria-pressed','true')
  await plates.getByRole('button',{name:'Kondenser',exact:true}).click()
  await instrument.selectOption('cooling_water_outlet_temperature')
  await page.evaluate(()=>scrollTo(0,0))
  await expect(photo).toHaveAttribute('data-state','ready',{timeout:20000})
  await capture(page,'termik-ekipman-kondenser')
  await page.locator('.thermal-workspace').getByRole('button',{name:'Simülasyon',exact:true}).click()
  await lab.getByLabel('Senaryo',{exact:true}).selectOption('circulation')
  await lab.getByLabel('İkinci senaryoyla karşılaştır').check()
  await lab.getByLabel('Karşılaştırma senaryosu',{exact:true}).selectOption('auxiliary')
  await lab.getByRole('button',{name:'Simülasyonu başlat'}).click()
  const time = lab.getByRole('slider',{name:'Senaryo zamanı'})
  await time.focus(); await time.press('Home')
  await expect(detail.locator('[data-comparison-gap] b')).toHaveText('0 °C')
  await time.press('End')
  await expect(twin).toHaveAttribute('data-mode','complete')
  await expect(detail.locator('[data-comparison-gap] b')).toHaveText(/^-/)
  await expect(detail.locator('.alternative')).toHaveCount(1)
  await expect(lab.getByLabel('Karşılaştırma senaryosu')).toBeDisabled()
  await page.getByRole('button',{name:'GEN-JT-701',exact:true}).click()
  await expect(photo).toHaveAttribute('data-equipment','steam')
  await expect(detail.locator('[data-comparison-gap] b')).toHaveText(/^-.+MW$/)
  await twin.locator('.twin-workbench').scrollIntoViewIfNeeded()
  await expect(photo).toHaveAttribute('data-state','ready',{timeout:20000})
  await capture(page,'termik-senaryo-karsilastirma')
  await lab.getByRole('button',{name:'İzlemeye dön'}).click()
  await expect(detail.locator('.compare-values')).toHaveCount(0)
  await page.setViewportSize({width:390,height:844})
  await plates.getByRole('button',{name:'Atık ısı kazanı',exact:true}).click()
  await instrument.selectOption('drum_pressure')
  await expect(twin.locator('[data-pin=drum_pressure]')).toHaveAttribute('aria-pressed','true')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await page.evaluate(()=>scrollTo(0,0))
  await capture(page,'termik-ekipman-mobil')
  await page.getByRole('switch',{name:'Türkçe arayüz'}).click()
  await expect(twin.getByLabel('Equipment sensor')).toBeVisible()
  await expect(detail).toContainText('Steam drum pressure')
  await expect(twin.getByRole('heading',{name:'Cycle balance'})).toBeVisible()
  await expect(page).toHaveURL(/assembly=hrsg/)
  await page.reload()
  await expect(photo).toHaveAttribute('data-equipment','hrsg')
  await expect(instrument).toHaveValue('main_steam_temperature')
})

test('an equipment link carries the plant and cutaway through organizational sign-in', async ({page}) => {
  await openDemo(page)
  let returned = false
  await page.route('**/api/v1/session/providers', route => route.fulfill({json:{mode:'oidc'}}))
  const identity = await (await page.request.get('/api/v1/session')).json()
  await page.route('**/api/v1/session', route => returned
    ? route.fulfill({json:{...identity,auth_mode:'oidc'}}) : route.fulfill({status:401,json:{}}))
  await page.route('**/api/v1/session/oidc?*', route => {
    returned = true
    return route.fulfill({status:302,headers:{location:'/'}})
  })
  await page.goto('/plants?site=demo-termik&equipment=generator-1&assembly=cooling')
  await page.locator('a[href*="/session/oidc"]').click()
  await expect(page.locator('.thermal-viewport img')).toHaveAttribute('data-equipment','cooling')
  const query = new URL(page.url()).searchParams
  expect(query.get('site')).toBe('demo-termik')
  expect(query.get('equipment')).toBe('generator-1')
  expect(query.get('assembly')).toBe('cooling')
})

test('sensor tags wait for the matching equipment plate and recover from image failure', async ({page}) => {
  await openDemo(page)
  let release!: () => void
  const paused = new Promise<void>(resolve => { release = resolve })
  await page.route(/equipment-cooling[^/]*\.webp$/, async route => {
    await paused
    await route.abort()
  }, { times: 1 })
  await page.goto('/plants?site=demo-termik&equipment=generator-1&assembly=steam')
  const stage = page.locator('.thermal-stage'), plate = stage.locator('img[data-equipment]')
  await expect(plate).toHaveAttribute('data-state','ready',{timeout:20000})
  await stage.getByRole('group',{name:'Ekipman seçimi'}).getByRole('button',{name:'Kondenser'}).click()
  await expect(plate).toHaveAttribute('data-equipment','cooling')
  await expect(stage.getByText('Ekipman kesiti yükleniyor…')).toBeVisible()
  await expect(stage.locator('[data-pin]')).toHaveCount(0)
  release()
  await expect(stage.getByText('Ekipman kesiti yüklenemedi.')).toBeVisible()
  await expect(stage.locator('[data-pin]')).toHaveCount(0)
  await stage.getByRole('button',{name:'Yeniden dene'}).click()
  await expect(plate).toHaveAttribute('data-state','ready',{timeout:20000})
  await expect(stage.locator('[data-pin=condenser_pressure]')).toBeVisible()
})

test('all mechanical assemblies section and separate with their own instruments', () => {
  const covered = new Set<string>()
  for (const id of Object.keys(parts) as EquipmentId[]) {
    const model = buildMachinery(id)
    try {
      expect(model.parts.size).toBe(4)
      model.configure('closed',1,parts[id][0].id)
      expect(model.covers.length).toBeGreaterThan(0)
      expect(model.covers.every(g=>g.visible)).toBe(true)
      const assembled = new Box3().setFromObject(model.root)
      for (const spec of parts[id]) {
        const mesh = model.parts.get(spec.id)!
        const size = new Box3().setFromObject(mesh).getSize(new Vector3())
        expect(Math.min(size.x,size.y,size.z)).toBeGreaterThan(.1)
        for (const local of Object.values(spec.instruments))
          expect(mesh.localToWorld(new Vector3(...local)).toArray()).toEqual(local)
        for (const signal of partSignals(spec)) {
          const meter = instrumentLocation(id,signal)!
          expect(model.parts.has(meter.owner)).toBe(true)
          covered.add(signal)
        }
      }
      model.configure('exploded',.85,parts[id][2].id)
      expect(model.covers.every(g=>!g.visible)).toBe(true)
      expect(new Box3().setFromObject(model.root).getSize(new Vector3()).length()).toBeGreaterThan(assembled.getSize(new Vector3()).length())
      for (const spec of parts[id]) {
        const mesh = model.parts.get(spec.id)!
        expect(mesh.position.toArray()).toEqual(spec.offset.map(v=>v*.85))
      }
      model.configure('section',1,parts[id][0].id)
      expect(model.covers.every(g=>!g.visible)).toBe(true)
      expect([...model.parts.values()].every(group=>group.position.length()===0)).toBe(true)
    } finally { model.dispose() }
  }
  expect([...covered].sort()).toEqual([...signals].sort())
  expect(instrumentLocation('steam','st_gross_power')?.owner).toBe('generator')
  expect(instrumentLocation('hrsg','drum_pressure')?.owner).toBe('drum')
  expect(instrumentLocation('cooling','cooling_water_outlet_temperature')?.owner).toBe('water-box')
})

test('a linked 3D compressor can be picked, cut open, exploded and run with the scenario clock', async ({page}) => {
  await openDemo(page)
  test.setTimeout(100000)
  const errors:string[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.goto('/plants?site=demo-termik&equipment=generator-1&mode=3d&assembly=gas&inspect=compressor')
  const stage=page.locator('.thermal-stage'), canvas=stage.locator('canvas'), scene=stage.locator('.thermal-scene')
  const groups=stage.getByRole('group',{name:'Ekipman seçimi'}), options=stage.getByRole('group',{name:'Parça seçimi'})
  const layout=stage.getByRole('group',{name:'3B görünüm düzeni'})
  await expect(canvas).toBeVisible({timeout:20000})
  await expect(options.getByRole('button',{name:'Kompresör',exact:true})).toHaveAttribute('aria-pressed','true')
  await expect(stage.locator('[data-pin=compressor_discharge_pressure]')).toBeVisible()
  await stage.getByLabel('Parçayla ilişkili sensör').selectOption('compressor_discharge_temperature')
  await expect(stage.locator('[data-pin=compressor_discharge_temperature]')).toHaveAttribute('aria-pressed','true')
  await stage.getByRole('button',{name:'Sensör etiketleri',exact:true}).click()
  const section=await canvas.screenshot()
  await layout.getByRole('button',{name:'Kapalı gövde'}).click()
  await expect.poll(async()=>!(await canvas.screenshot()).equals(section)).toBe(true)
  // Click the right-hand exhaust of the rendered assembly, then drag back across
  // the casing. A drag rotates the camera and must not pick another mesh.
  const b=(await canvas.boundingBox())!
  await page.mouse.click(b.x+b.width*.79,b.y+b.height*.49)
  await expect(page).toHaveURL(/inspect=hot-section/)
  await page.mouse.move(b.x+b.width*.30,b.y+b.height*.5)
  await page.mouse.down(); await page.mouse.move(b.x+b.width*.69,b.y+b.height*.56,{steps:8}); await page.mouse.up()
  await expect(options.getByRole('button',{name:'Gaz türbini kademeleri'})).toHaveAttribute('aria-pressed','true')
  await scene.focus(); await scene.press('Home')
  await layout.getByRole('button',{name:'Ayrıştırılmış'}).click()
  const spacing=stage.getByRole('slider',{name:'Parça aralığı'})
  await spacing.focus(); await spacing.press('Home')
  const together=await canvas.screenshot()
  await spacing.press('End')
  await expect.poll(async()=>!(await canvas.screenshot()).equals(together)).toBe(true)
  await options.getByRole('button',{name:'Kompresör',exact:true}).click()
  await stage.getByRole('button',{name:'Sensör etiketleri',exact:true}).click()
  await stage.getByRole('button',{name:'Parçaya yaklaş'}).click()
  await expect(stage.locator('[data-pin=compressor_discharge_pressure]')).toBeVisible()
  await capture(page,'termik-3b-kompresor',true)
  await groups.getByRole('button',{name:'Atık ısı kazanı'}).click()
  await options.getByRole('button',{name:'Buhar tamburu'}).click()
  await expect(stage.locator('[data-pin=drum_pressure]')).toBeVisible()
  await groups.getByRole('button',{name:'Buhar türbini ve jeneratör'}).click()
  await options.getByRole('button',{name:'Mil kaplini'}).click()
  await expect(stage.locator('[data-pin=st_gross_power]')).toBeVisible()
  await groups.getByRole('button',{name:'Kondenser',exact:true}).click()
  await options.getByRole('button',{name:'Boru demeti'}).click()
  const lab=page.locator('.thermal-lab')
  await page.locator('.thermal-workspace').getByRole('button',{name:'Simülasyon',exact:true}).click()
  await lab.getByLabel('Senaryo',{exact:true}).selectOption('circulation')
  await lab.getByRole('button',{name:'Simülasyonu başlat'}).click()
  const time=lab.getByRole('slider',{name:'Senaryo zamanı'})
  await time.focus(); await time.press('Home')
  await stage.getByLabel('Parçayla ilişkili sensör').selectOption('cooling_water_outlet_temperature')
  const tag=stage.locator('[data-pin=cooling_water_outlet_temperature] b')
  const baseline=await tag.innerText()
  await time.focus(); await time.press('End')
  await expect(tag).not.toHaveText(baseline)
  await expect(stage.locator('.stage-footer')).toContainText('Tarayıcı simülasyonu')
  await expect(page).toHaveURL(/inspect=bundle/)
  await page.evaluate(()=>scrollTo(0,0))
  await capture(page,'termik-3b-kondenser',true)
  await lab.getByRole('button',{name:'İzlemeye dön'}).click()
  await scene.focus(); await scene.press('ArrowLeft'); await scene.press('Home')
  await page.setViewportSize({width:390,height:844})
  await scene.press('Home')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await page.evaluate(()=>scrollTo(0,0))
  await capture(page,'termik-3b-mobil')
  await page.getByRole('switch',{name:'Türkçe arayüz'}).click()
  await expect(stage.getByRole('button',{name:'Tube bundle',exact:true})).toHaveAttribute('aria-pressed','true')
  await expect(stage.locator('.part-info p')).toContainText('Cooling water flows inside')
  await page.reload()
  await expect(stage.getByRole('button',{name:'Boru demeti',exact:true})).toHaveAttribute('aria-pressed','true')
  await stage.getByRole('button',{name:'Tesis bütünü'}).click()
  await expect(canvas).toBeVisible()
  await expect(stage.locator('[data-pin]')).toHaveCount(6)
  expect(new URL(page.url()).searchParams.has('assembly')).toBe(false)
  await scene.scrollIntoViewIfNeeded()
  const inlet=await stage.locator('[data-pin=intake_air_temperature]').evaluate(pin=>{
    const dot=pin.previousElementSibling!.getBoundingClientRect()
    return {x:dot.x+dot.width/2,y:dot.y+dot.height/2}
  })
  await page.mouse.click(inlet.x,inlet.y)
  await expect(page).toHaveURL(/assembly=gas/)
  expect(errors).toEqual([])
})

test('losing graphics during an equipment inspection recovers the matching cutaway and timestamp', async ({page}) => {
  await openDemo(page)
  const at=new Date(Date.now()-60000).toISOString()
  await page.goto('/plants?site=demo-termik&equipment=generator-1&mode=3d&assembly=gas&inspect=compressor&at='+encodeURIComponent(at))
  const stage=page.locator('.thermal-stage')
  await expect(stage.locator('canvas')).toBeVisible()
  await page.locator('.thermal-register [data-signal=drum_pressure] button').click()
  await expect(page).toHaveURL(/inspect=drum/)
  await expect(stage.locator('[data-pin=drum_pressure]')).toHaveAttribute('aria-pressed','true')
  await stage.locator('canvas').evaluate(element=>{
    element.getContext('webgl2')!.getExtension('WEBGL_lose_context')!.loseContext()
  })
  await expect(stage.locator('img[data-equipment=hrsg]')).toHaveAttribute('data-state','ready')
  await expect(stage.getByRole('status')).toContainText('3B grafik kullanılamıyor')
  await expect(stage.locator('[data-pin=drum_pressure]')).toHaveAttribute('aria-pressed','true')
  const query=new URL(page.url()).searchParams
  expect(query.get('at')).toBe(at)
  expect(query.has('mode')).toBe(false)
})

test('liner ports, tube bores and the rotating pump eye have physical geometry', () => {
  const centers=condenserTubeCenters()
  const surface=new MeshBasicMaterial({side:DoubleSide})
  const sheet=new Mesh(tubeSheet(centers),surface), tube=new Mesh(openCondenserTube(),surface)
  const liner=new Mesh(combustionLiner(),surface), pump=buildMachinery('cooling')
  try {
    const axial=new Vector3(-1,0,0)
    for(const [y,z] of centers) {
      const ray=new Raycaster(new Vector3(.2,y,z),axial,0,.4)
      expect(ray.intersectObject(sheet)).toHaveLength(0)
    }
    expect(new Raycaster(new Vector3(.2,0,0),axial).intersectObject(sheet).length).toBeGreaterThan(0)
    expect(new Raycaster(new Vector3(4,0,0),axial).intersectObject(tube)).toHaveLength(0)
    expect(new Raycaster(new Vector3(4,.073,0),axial).intersectObject(tube).length).toBeGreaterThan(0)
    const angle=Math.PI/12-.013/.305
    const radial=new Vector3(0,Math.cos(angle),Math.sin(angle))
    const atPort=radial.clone().multiplyScalar(.5)
    const inward=radial.clone().negate()
    expect(new Raycaster(atPort,inward,0,.3).intersectObject(liner)).toHaveLength(0)
    expect(new Raycaster(atPort.setX(.12),inward,0,.3).intersectObject(liner).length).toBeGreaterThan(0)
    pump.configure('section',0,'pump')
    const rotor=pump.rotors[0], pivot=rotor.getWorldPosition(new Vector3())
    expect(pivot.toArray()).toEqual([4.24,-1.14,1.4])
    rotor.rotation.x=Math.PI/2
    expect(rotor.getWorldPosition(new Vector3()).distanceTo(pivot)).toBeLessThan(1e-9)
    pump.configure('exploded',1,'pump')
    expect(rotor.getWorldPosition(new Vector3()).sub(pivot).toArray().map(n=>Number(n.toFixed(2))))
      .toEqual(parts.cooling.find(p=>p.id==='pump')!.offset)
  } finally {
    sheet.geometry.dispose(); tube.geometry.dispose(); liner.geometry.dispose(); surface.dispose(); pump.dispose()
  }
})

test('machinery closeups reveal each assembly, track spacing and share one workshop', async ({page}) => {
  await openDemo(page)
  test.setTimeout(120000)
  const errors:string[]=[], hdrRequests:string[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  let release!:()=>void
  const hold=new Promise<void>(resolve=>{release=resolve})
  await page.route('**/machine-shop-*.hdr',async route=>{
    hdrRequests.push(route.request().url()); await hold; await route.continue()
  })
  await page.goto('/plants?site=demo-termik&equipment=generator-1&mode=3d')
  const stage=page.locator('.thermal-stage'), canvas=stage.locator('canvas')
  const equipment=stage.getByRole('group',{name:'Ekipman seçimi'})
  const components=stage.getByRole('group',{name:'Parça seçimi'})
  const layout=stage.getByRole('group',{name:'3B görünüm düzeni'})
  await expect(canvas).toBeVisible()
  expect(hdrRequests).toHaveLength(0)
  await equipment.getByRole('button',{name:'Gaz türbini',exact:true}).click()
  await components.getByRole('button',{name:'Yanma odası',exact:true}).click()
  await expect(stage.locator('[data-pin=fuel_gas_flow]')).toBeVisible()
  const fallback=await canvas.screenshot()
  const loaded=page.waitForResponse(r=>r.url().endsWith('.hdr') && r.ok())
  release(); await loaded
  await expect.poll(async()=>!(await canvas.screenshot()).equals(fallback)).toBe(true)
  await capture(page,'termik-atolye-gaz',true)
  await layout.getByRole('button',{name:'Kapalı gövde'}).click()
  await stage.getByRole('button',{name:'Delikli yanma gömleği'}).click()
  await expect(layout.getByRole('button',{name:'Gövde kesiti'})).toHaveAttribute('aria-pressed','true')
  await capture(page,'termik-yakin-gomlek',true)
  for(const [assembly,part,feature,filename] of [
    ['Atık ısı kazanı','Ekonomizer','Kanatçıklı borular','kazan'],
    ['Buhar türbini ve jeneratör','Jeneratör','Stator sacları ve sargı başları','stator'],
    ['Kondenser','Boru demeti','Boru aynası ve boru ağızları','boru'],
    ['Kondenser','Sirkülasyon pompası','Pompa çarkı ve salyangoz','pompa'],
  ]) {
    await equipment.getByRole('button',{name:assembly,exact:true}).click()
    await components.getByRole('button',{name:part,exact:true}).click()
    await stage.getByRole('button',{name:feature,exact:true}).click()
    await expect(components.getByRole('button',{name:part,exact:true})).toHaveAttribute('aria-pressed','true')
    await capture(page,'termik-yakin-'+filename,true)
  }
  expect(hdrRequests).toHaveLength(1)
  await expect(layout.getByRole('button',{name:'Ayrıştırılmış'})).toHaveAttribute('aria-pressed','true')
  const leader=stage.locator('.leaders line').first()
  const x=Number(await leader.getAttribute('x1')), y=Number(await leader.getAttribute('y1'))
  const spacing=stage.getByRole('slider',{name:'Parça aralığı'})
  await spacing.focus(); await spacing.press('End')
  await expect(spacing).toHaveValue('100')
  expect(Number(await leader.getAttribute('x1'))).toBeCloseTo(x,4)
  expect(Number(await leader.getAttribute('y1'))).toBeCloseTo(y,4)
  await page.setViewportSize({width:390,height:844})
  await stage.getByRole('button',{name:'Pompa çarkı ve salyangoz'}).click()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await capture(page,'termik-yakin-mobil',true)
  await page.getByRole('switch',{name:'Türkçe arayüz'}).click()
  await expect(stage.getByRole('button',{name:'Pump impeller and volute'})).toBeVisible()
  expect(errors).toEqual([])
})

test('unavailable workshop photos leave the actual 3D geometry inspectable', async ({page}) => {
  await openDemo(page)
  await page.route(/(?:machine-shop-[^/]+\.hdr|workshop-floor[^/]+\.webp)$/,r=>r.abort())
  await page.goto('/plants?site=demo-termik&equipment=generator-1&mode=3d&assembly=hrsg&inspect=economizer')
  const stage=page.locator('.thermal-stage')
  await expect(stage.locator('canvas')).toBeVisible()
  await stage.getByRole('button',{name:'Kanatçıklı borular'}).click()
  await stage.getByRole('button',{name:'Ekipmanı kadraja al'}).click()
  await expect(stage.locator('[data-pin=feedwater_flow]')).toBeVisible()
  await expect(stage.locator('.stage-footer')).not.toContainText('3B grafik kullanılamıyor')
})
