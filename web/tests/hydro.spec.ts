import { expect, test, type Page } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import { channels, duration, presets, ratedFlow, reference, runScenario, secondsPerStep, type Scenario } from '../src/plants/hydro/model'
import { Group, InstancedMesh, Matrix4, MeshStandardMaterial, Vector3 } from 'three'
import { meanVelocity, observedPose, scenarioPose } from '../src/plants/hydro/flowMotion'
import { guideMechanism } from '../src/plants/hydro/distributor'
import { buildIntakeDetails } from '../src/plants/hydro/intake'
import { francisUnit } from '../src/plants/hydro/francis'
import { waterwayRoutes } from '../src/plants/hydro/waterwayPath'

test('regulating links keep their lengths and the piston meets the barrel through the full stroke',()=>{
  const unit=francisUnit(),distributor=unit.groups.distributor
  const barrels=distributor.getObjectByName('Guide servomotor barrels') as InstancedMesh
  const rods=distributor.getObjectByName('Guide servomotor rods') as InstancedMesh
  const matrix=new Matrix4()
  function end(mesh:InstancedMesh,index:number,fraction:number){
    mesh.getMatrixAt(index,matrix);return new Vector3(0,fraction,0).applyMatrix4(matrix)
  }
  let lastAngle=-Infinity,lastExtension=-Infinity
  for(let opening=0;opening<=100;opening+=5){
    const {crankAngle,crankX,crankZ,pinX,pinZ}=guideMechanism(opening)
    expect(Math.hypot(crankX,crankZ)).toBeCloseTo(.30,9)
    expect(Math.hypot(pinX-crankX,pinZ-crankZ)).toBeCloseTo(.36,9)
    expect(crankAngle).toBeGreaterThan(lastAngle);lastAngle=crankAngle
    unit.update(0,opening,1,false)
    for(let id=0;id<2;id++){
      expect(end(barrels,id,.5).distanceTo(end(rods,id,-.5))).toBeLessThan(1e-5)
      expect(end(barrels,id,.5).distanceTo(end(barrels,id,-.5))).toBeCloseTo(.85,5)
    }
    const extension=end(rods,0,.5).distanceTo(end(rods,0,-.5))
    expect(extension).toBeGreaterThan(lastExtension);lastExtension=extension
  }
})

test('screen deposits follow simulated rack loss and a known forebay surface',()=>{
  const root=new Group(),metal=new MeshStandardMaterial()
  const deposits=buildIntakeDetails(root,metal,metal,metal,metal)
  const rack=root.getObjectByName('Intake rack deposits')!
  const frames=runScenario('rack',60,82,82,3),design=ratedFlow(60)
  const clear=scenarioPose(frames,300,design),blocked=scenarioPose(frames,900,design)
  deposits(clear.rackLoss,8);expect(rack.visible).toBe(false)
  deposits(blocked.rackLoss,8);expect(rack.visible).toBe(true)
  const exposed=(rack.children[0] as InstancedMesh).count
  deposits(blocked.rackLoss!/2,8);expect((rack.children[0] as InstancedMesh).count).toBeLessThan(exposed)
  deposits(blocked.rackLoss,null);expect(rack.visible).toBe(false)
  deposits(observedPose(frames[180],0,0).rackLoss,8);expect(rack.visible).toBe(false)
})

test('the installed 3D materials and new mechanical camera views work on desktop and mobile',async({page})=>{
  test.skip(process.env.YONT_IO_FLEET_DEMO_E2E!=='1' || !process.env.YONT_IO_ENGINEER_PASSWORD)
  test.setTimeout(60000)
  const errors:string[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text())})
  await page.addInitScript(()=>localStorage.setItem('yont-io.language','en'))
  await page.emulateMedia({reducedMotion:'reduce'})
  const login=await page.request.post('/api/v1/session/login',{data:{username:'engineer',password:process.env.YONT_IO_ENGINEER_PASSWORD}})
  expect(login.ok()).toBe(true)
  await page.goto('/plants?site=demo-hes&equipment=generator-1&hydroView=waterway3d&hydroScenario=rack')
  const twin=page.locator('.hy-twin'),course=twin.locator('.hy-waterway-3d'),focus=course.getByRole('combobox',{name:'Waterway focus'})
  await expect(course).toHaveAttribute('data-ready','true')
  const surfaces=['concrete-color','concrete-normal','concrete-arm','bedrock-color','bedrock-normal','bedrock-arm','foundry']
  await expect.poll(()=>page.evaluate(names=>{
    const files=performance.getEntriesByType('resource').map(entry=>new URL(entry.name))
    return names.every(name=>files.some(u=>u.origin===location.origin && u.pathname.includes('/'+name) && /\.(webp|hdr)$/.test(u.pathname)))
  },surfaces)).toBe(true)
  await expect(focus.locator('option')).toHaveCount(8)
  await twin.getByRole('slider',{name:'Scenario time'}).fill('900')
  await focus.selectOption('distributor')
  await expect(focus.locator('option:checked')).toHaveText('Regulating ring and servomotor')
  await expect(course.locator('[data-sensor=guide_vane_position]')).toBeVisible()
  await twin.getByRole('button',{name:'Flow traces',exact:true}).click()
  const gate=twin.getByRole('slider',{name:'Target guide vane opening',exact:true})
  await gate.fill('20')
  const low=await course.locator('canvas').screenshot()
  await gate.fill('90')
  expect((await course.locator('canvas').screenshot()).equals(low)).toBe(false)
  await gate.fill('20')
  expect((await course.locator('canvas').screenshot()).equals(low)).toBe(true)
  await focus.selectOption('generator')
  await expect(focus.locator('option:checked')).toHaveText('Generator windings')
  await expect(course.locator('[data-sensor=active_power]')).toBeVisible()
  await page.setViewportSize({width:390,height:844})
  await focus.selectOption('intake')
  await expect(course.locator('[data-sensor=headwater_level]')).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await focus.selectOption('outlet')
  await expect(course.locator('[data-sensor=tailwater_level]')).toBeVisible()
  expect(errors).toEqual([])
})

test('the 3D waterway has continuous joints and an independent spill route',()=>{
  const unit=francisUnit(),{main,bypass}=waterwayRoutes(unit)
  expect(main.curves).toHaveLength(5)
  for(let i=1;i<main.curves.length;i++){
    expect(main.curves[i-1].getPoint(1).distanceTo(main.curves[i].getPoint(0))).toBeLessThan(1e-8)
  }
  expect(main.curves[2]).toBe(unit.scroll);expect(main.curves[3]).toBe(unit.draft)
  expect(main.getPoint(1).x).toBeGreaterThan(10)
  expect(bypass.getPoint(0).z).toBeLessThan(-4)
  expect(bypass.getPoint(1).x).toBeGreaterThan(6)
})

test('one scenario instant determines both levels, pipe velocity and rotor travel on every seek',()=>{
  const design=ratedFlow(60),run=(id:Scenario)=>runScenario(id,60,presets[id].inflow,presets[id].gate)
  const ramp=run('ramp'),at=(s:number)=>scenarioPose(ramp,s,design)
  const a=at(5),b=at(10),mid=at(7.5)
  expect(mid.head).toBeCloseTo((a.head!+b.head!)/2,9)
  expect(mid.tail).toBeCloseTo((a.tail!+b.tail!)/2,9)
  expect(mid.turbineTravel-a.turbineTravel).toBeCloseTo(2.5*(a.flow!+mid.flow!)/2/(design*30),10)
  expect(at(300).turbineTravel-at(299).turbineTravel).toBeGreaterThan(at(80).turbineTravel-at(79).turbineTravel)
  expect(at(7.5)).toEqual(mid)
  expect(meanVelocity(mid.flow)).toBeCloseTo(mid.flow!/(Math.PI*2.3**2),8)
  expect(meanVelocity(null)).toBeNull()
  const closed=run('stop'),arrival=scenarioPose(closed,240,design),end=scenarioPose(closed,duration,design)
  expect(end.flow).toBe(0);expect(end.turbineTravel).toBe(arrival.turbineTravel)
  const bypass=runScenario('freshet',60,160,0),flood=scenarioPose(bypass,900,design)
  expect(flood.turbineTravel).toBe(0);expect(flood.spillTravel).toBeGreaterThan(0)
  expect(flood.spillTravel).toBeGreaterThan(scenarioPose(bypass,895,design).spillTravel)
})

test('hydraulic scenarios conserve water and energy and distinguish spill, ramp and shutdown', () => {
  const capacity=60, design=ratedFlow(capacity)
  for (const [id,preset] of Object.entries(presets)) {
    const frames=runScenario(id as Scenario,capacity,preset.inflow,preset.gate)
    expect(frames.length).toBe(duration/secondsPerStep+1)
    let volume=0, energy=0
    for(let i=0;i<frames.length;i++){
      const f=frames[i]
      const expected=Math.min(capacity,reference.density*reference.gravity*f.turbine_flow*f.net_head*reference.efficiency/1e6)
      expect(Math.abs(f.active_power-expected)).toBeLessThan(1e-8)
      expect(f.spillway_flow).toBeGreaterThanOrEqual(0)
      if(i+1<frames.length) {
        volume+=(design*preset.inflow/100-f.turbine_flow-f.spillway_flow)*secondsPerStep
        energy+=(f.active_power+frames[i+1].active_power)*.5*secondsPerStep/3600
      }
    }
    const first=frames[0], last=frames[frames.length-1]
    expect((last.headwater_level-first.headwater_level)*design*reference.storageSecondsPerMetre).toBeCloseTo(volume,4)
    expect(last.energy).toBeCloseTo(energy,8)
    if(id==='freshet') expect(last.spillway_flow).toBeGreaterThan(design/2)
    if(id==='dry') expect(last.headwater_level).toBeLessThan(first.headwater_level)
    if(id==='ramp') expect(last.active_power).toBeGreaterThan(first.active_power*2)
    if(id==='stop') {
      expect(frames[240/secondsPerStep].active_power).toBe(0)
      expect(last.turbine_flow).toBe(0)
      expect(last.energy).toBe(frames[240/secondsPerStep].energy)
    }
  }
})

test('rack loss and tailwater rise isolate their effects at equal controls',()=>{
  for(const id of ['rack','tail'] as const){
    const preset=presets[id], capacity=60
    const undisturbed=runScenario(id,capacity,preset.inflow,preset.gate,0)
    expect(undisturbed).toEqual(runScenario('steady',capacity,preset.inflow,preset.gate))
    const disturbed=runScenario(id,capacity,preset.inflow,preset.gate)
    const onset=300/secondsPerStep
    expect(disturbed.slice(0,onset+1)).toEqual(undisturbed.slice(0,onset+1))
    let volume=0
    for(const f of disturbed){
      expect(f.storageChange).toBeCloseTo(volume,5)
      expect(f.storageRate).toBeCloseTo(f.inflow-f.turbine_flow-f.spillway_flow,8)
      expect(f.net_head).toBeCloseTo(f.grossHead-f.pipeLoss-f.rackLoss,8)
      volume+=f.storageRate*secondsPerStep
    }
    const i=900/secondsPerStep
    expect(disturbed[i].turbine_flow).toBeLessThan(undisturbed[i].turbine_flow)
    expect(disturbed[i].active_power).toBeLessThan(undisturbed[i].active_power)
    expect(disturbed.at(-1)!.energy).toBeLessThan(undisturbed.at(-1)!.energy)
    expect(disturbed[i].rackLoss).toBeCloseTo(id==='rack' ? 3*(disturbed[i].turbine_flow/ratedFlow(capacity))**2 : 0,8)
    expect(disturbed[i].backwater).toBe(id==='tail' ? 4 : 0)
  }
})

test('restricted historical telemetry uses declared tags, calibration identity and quality; scenarios stay local',async({page})=>{
  const at=Date.UTC(2026,0,12,12), site='test-water', observed:string[]=[], commands:string[]=[]
  await page.route('**/api/v1/**',route=>{
    const req=route.request(), path=new URL(req.url()).pathname.split('/api/v1')[1]
    const user={subject:'observer',display_name:'Observer',roles:['operator'],sites:[site],site_id:site,
      equipment_ids:['unit-7'],enterprise:'Water station',synthetic:true,simulation:'fleet-demo'}
    const send=(json:unknown)=>route.fulfill({json})
    if(path==='/session/providers')return send({mode:'pilot'})
    if(path==='/session')return send(user)
    if(path==='/session/portal')return send({database:'test',layout:{},revision:1})
    if(path==='/modules')return send({modules:['plants','trend'].map(id=>({id,name:id,route:'/'+id}))})
    if(path==='/assets')return send({assets:[{id:'unit-7',name:'Unit 7',kind:'generator',site_id:site,technology:'hydro',signals:['active_power','bearing_temperature','turbine_flow']}]})
    if(path==='/series/query'){
      const q=req.postDataJSON();expect(q.site_id).toBe(site);expect(q.equipment_id).toBe('unit-7')
      expect(Date.parse(q.end)).toBe(at+1);observed.push(q.signal)
      if(q.signal==='turbine_flow' && q.start && q.projection!=='chart')return send({samples:[]})
      const offset=q.signal==='turbine_flow'?20*60000:0
      const sample={signal:q.signal,source:'pg-report',source_time:new Date(at-offset).toISOString(),
        sensor_id:q.signal==='active_power'?'SITE-P-7':undefined,quality:q.signal==='bearing_temperature'?'bad':'good',
        normalized_unit:reference.sensors[q.signal as keyof typeof reference.sensors].unit,normalized_value:32.5,record_id:'s',revision:1}
      if(q.projection==='chart'){
        expect(q.source).toBe('pg-report');expect(Date.parse(q.start)).toBe(at-900000)
        const row=(ago:number, value:number, extra:Record<string,unknown>={})=>({
          ...sample,source_time:new Date(at-ago).toISOString(),normalized_value:value,...extra,
        })
        return send({samples:[row(0,32.5),row(5000,30),row(35000,24),row(40000,20),
          row(35000,91,{revision:0}),row(10000,92,{quality:'bad'}),row(15000,93,{normalized_unit:'kW'}),
          row(20000,94,{withdrawn:true}),row(25000,95,{source:'other'}),row(-5000,96),row(905000,97)]})
      }
      return send({samples:[{...sample,source_time:new Date(at+5000).toISOString(),normalized_value:99},sample]})
    }
    if(!path.startsWith('/session/') && !path.startsWith('/activity/') && req.method()!=='GET')commands.push(path)
    return send({})
  })
  await page.goto('/plants?site='+site+'&equipment=unit-7&at='+new Date(at).toISOString())
  const twin=page.locator('.hy-twin')
  await expect(twin.locator('[data-channel=active_power]')).toContainText('SITE-P-7')
  await expect(twin.locator('[data-metric=active_power]')).toContainText('32.5')
  await expect(twin.locator('[data-metric=turbine_flow]')).toContainText('—')
  await twin.locator('[data-channel=turbine_flow]').click();await expect(twin.locator('.twin-inspector')).toContainText('Stale sample')
  await expect(twin.locator('.twin-inspector time')).toHaveAttribute('datetime',new Date(at-20*60000).toISOString())
  await twin.locator('[data-channel=bearing_temperature]').click();await expect(twin.locator('.hy-plate')).toHaveAttribute('data-view','waterway3d')
  await expect(twin.locator('.twin-inspector strong')).toContainText('—')
  await twin.locator('[data-channel=net_head]').click();await expect(twin.locator('.twin-inspector')).toContainText('Not in the facility catalog')
  await expect(twin.locator('.twin-inspector a')).toHaveCount(0)
  await twin.locator('[data-channel=active_power]').click()
  const link=new URL((await twin.getByRole('link',{name:'Open in Trend'}).getAttribute('href'))!,'http://local')
  expect(link.searchParams.get('signal')).toBe('active_power');expect(Date.parse(link.searchParams.get('end')!)).toBe(at+1)
  await twin.getByRole('button',{name:'Plant components',exact:true}).click()
  await twin.locator('[data-part-id=generator]').click()
  const history=twin.locator('[data-history=active_power]')
  await expect(history.getByText('Last 15 minutes')).toBeVisible()
  await expect(history.locator('polyline')).toHaveCount(2)
  await expect(history.locator('.range b')).toHaveText(['20 MW','32.5 MW'])
  await expect(page).toHaveURL(/hydroPart=generator/)
  await page.reload();await expect(twin.locator('.hy-inspection')).toHaveAttribute('data-part','generator')
  await twin.locator('[data-part-id=intake]').click();await twin.locator('[data-part-signal=headwater_level]').click()
  await expect(twin.locator('[data-history=headwater_level]')).toContainText('Not in the facility catalog')
  await twin.getByRole('button',{name:'Simulation',exact:true}).click()
  await expect(twin.locator('[data-history=headwater_level]')).toContainText('Scenario profile')
  await twin.getByRole('button',{name:'Waterway',exact:true}).click()
  await twin.getByRole('combobox',{name:'Operating scenario'}).selectOption('stop')
  await twin.getByRole('slider',{name:'Scenario time'}).fill('240')
  await expect(twin.locator('[data-metric=active_power] strong')).toHaveText('0 MW')
  await expect(twin.locator('[data-water-speed]')).toHaveText('0 m/s')
  await twin.getByText('Model assumptions').click();await expect(twin.locator('details')).toContainText('Reference capacity')
  await twin.getByRole('button',{name:'Historical telemetry'}).click()
  await expect(twin.locator('[data-metric=active_power]')).toContainText('32.5')
  await page.evaluate(()=>{
    HTMLCanvasElement.prototype.getContext=new Proxy(HTMLCanvasElement.prototype.getContext,{
      apply(original,canvas,args){return String(args[0]).includes('webgl') ? null : Reflect.apply(original,canvas,args)}
    })
  })
  await twin.getByRole('button',{name:'Turbine section',exact:true}).click()
  await expect(twin.locator('.twin-fallback')).toContainText('3D is unavailable')
  await expect(twin.locator('.hy-render')).toBeVisible()
  await expect(twin.locator('[data-sensor=active_power]')).toContainText('SITE-P-7')
  await twin.getByRole('button',{name:'Waterway',exact:true}).click()
  await expect(twin.locator('.twin-fallback')).toContainText('3D waterway is unavailable')
  await expect(twin.locator('.hy-plate')).toHaveAttribute('data-view','waterway')
  expect([...new Set(observed)].sort()).toEqual(['active_power','bearing_temperature','turbine_flow'].sort())
  expect(commands).toEqual([])
})

test('fleet Atlas hands its exterior, equipment and time to the nine-tag twin and scenario lab',async({page})=>{
  test.skip(process.env.YONT_IO_FLEET_DEMO_E2E!=='1' || !process.env.YONT_IO_ENGINEER_PASSWORD)
  test.setTimeout(90000)
  await page.addInitScript(()=>localStorage.setItem('yont-io.language','tr'))
  await page.emulateMedia({reducedMotion:'reduce'})
  const errors:string[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text())})
  const login=await page.request.post('/api/v1/session/login',{data:{username:'engineer',password:process.env.YONT_IO_ENGINEER_PASSWORD}})
  expect(login.ok()).toBe(true)
  const site='demo-hes',equipment='generator-1',scope={site_id:site,equipment_id:equipment},prefix='/sites/'+site+'/api/v1'
  const latest=await page.request.post(prefix+'/series/query',{data:{...scope,signal:'turbine_flow',limit:1,order:'desc'}})
  const at=(await latest.json()).samples[0].source_time
  await page.goto('/atlas?site='+site+'&equipment='+equipment+'&at='+encodeURIComponent(at))
  await expect(page.locator('.atlas-place [data-model]')).toHaveAttribute('data-state','ready')
  const preview=page.getByRole('button',{name:'HES dış görünümünü büyüt'})
  await preview.click();await expect(page.getByRole('dialog',{name:'HES dış görünümü'})).toBeVisible()
  await page.getByRole('dialog',{name:'HES dış görünümü'}).getByRole('button',{name:'Kapat'}).click()
  await expect(page.locator('.hy-lab,.twin-sensors,.hy-pin')).toHaveCount(0)
  const capture=process.env.YONT_IO_E2E_CAPTURE
  async function shot(p:Page,name:string){
    if(capture){await mkdir(capture,{recursive:true});await p.screenshot({path:capture+'/'+name+'.png',animations:'disabled'})}
  }
  await shot(page,'atlas-hes')
  await page.getByRole('link',{name:'Open Plant'}).click()
  const twin=page.locator('.hy-twin')
  await expect(page).toHaveTitle(/yont.io/)
  await expect(page.locator('vite-error-overlay')).toHaveCount(0)
  await expect(twin.locator('.hy-waterway-3d')).toHaveAttribute('data-ready','true')
  // The renderer mounts independently of the three batches of facility historian reads.
  const readySensors=twin.locator('.twin-rows .ready')
  const historianWait={timeout:16_000}
  await expect(readySensors).toHaveCount(channels.length,historianWait)
  const params=new URL(page.url()).searchParams
  expect(params.get('equipment')).toBe(equipment);expect(Date.parse(params.get('at')!)).toBe(Date.parse(at))
  const sensor=await page.request.post(prefix+'/series/query',{data:{...scope,signal:'turbine_flow',end:new Date(Date.parse(at)+1).toISOString(),limit:1,order:'desc'}})
  const value=(await sensor.json()).samples[0].normalized_value
  await expect(twin.locator('[data-sensor=turbine_flow]')).toContainText(new Intl.NumberFormat('tr-TR',{maximumFractionDigits:1}).format(value))
  await twin.getByRole('button',{name:'Santral bileşenleri',exact:true}).click()
  const inspection=twin.locator('.hy-inspection')
  await expect(inspection.locator('[data-part-id]')).toHaveCount(8)
  await inspection.locator('[data-part-id=runner]').click()
  await inspection.locator('[data-part-signal=active_power]').click()
  await expect(inspection.locator('[data-history=active_power] svg[role=img]')).toBeVisible()
  await expect.poll(()=>inspection.locator('[data-part-id] img').evaluateAll(images=>images.every(i=>(i as HTMLImageElement).naturalWidth>0))).toBe(true)
  await inspection.scrollIntoViewIfNeeded();await shot(page,'hes-bilesenler')
  const live=inspection.locator('.twin-parts-model')
  await expect(live).toHaveAttribute('data-ready','true');await expect(live).toHaveAttribute('data-scope','runner')
  await inspection.locator('[data-part-id=spillway]').click()
  await expect(inspection.locator('.hy-exterior')).toHaveAttribute('data-shot','spillway')
  await expect(inspection.locator('.hy-exterior')).toHaveAttribute('data-ready','true')
  await inspection.locator('[data-part-id=runner]').click();await expect(live).toHaveAttribute('data-scope','runner')
  await inspection.getByRole('button',{name:'3B kesitte odaklan'}).click()
  const rotor=twin.locator('.twin-machine')
  await expect(rotor).toHaveAttribute('data-focus','runner');await expect(rotor).toHaveAttribute('data-ready','true')
  await rotor.getByRole('combobox',{name:'3B bileşen odağı'}).selectOption('all')
  await rotor.getByRole('button',{name:'Parçaları ayır'}).click()
  await expect(rotor).toHaveAttribute('data-exploded','true');await shot(page,'hes-ayristirilmis-turbin')
  await rotor.getByRole('combobox',{name:'3B bileşen odağı'}).selectOption('bearing')
  await expect(rotor).toHaveAttribute('data-focus','bearing')
  await rotor.getByRole('button',{name:'Kamerayı sıfırla'}).click();await expect(rotor).toHaveAttribute('data-exploded','false')
  await twin.getByRole('button',{name:'Dış görünüm',exact:true}).click()
  const site3d=twin.locator('.hy-exterior');await expect(site3d).toHaveAttribute('data-ready','true')
  await site3d.getByRole('combobox',{name:'Dış görünüm odağı'}).selectOption('powerhouse')
  await expect(site3d).toHaveAttribute('data-shot','powerhouse');await expect(twin.locator('.hy-render')).toHaveCount(0)
  await shot(page,'hes-saha-modeli')
  await twin.getByRole('button',{name:'Su yolu',exact:true}).click()
  await page.getByRole('button',{name:'Canlı izlemeye dön'}).click()
  await expect(readySensors).toHaveCount(channels.length,historianWait)
  const sensorTime=twin.locator('.twin-inspector time')
  const first=(await sensorTime.getAttribute('datetime'))!
  await expect.poll(async()=>Date.parse((await sensorTime.getAttribute('datetime')) || ''),{timeout:16000}).toBeGreaterThan(Date.parse(first))
  await expect(twin.locator('.twin-inspector h3')).toContainText('FT-201')
  await expect(twin.locator('.hy-waterway-3d')).toHaveAttribute('data-ready','true')
  await expect(twin.locator('.hy-render')).toHaveCount(0)
  await shot(page,'plants-telemetri')
  await twin.getByRole('button',{name:'Sensör etiketleri',exact:true}).click();await expect(twin.locator('.twin-site-tag')).toHaveCount(0)
  await twin.getByRole('button',{name:'Sensör etiketleri',exact:true}).click();await expect(twin.locator('.twin-site-tag')).toHaveCount(4)
  await twin.getByRole('button',{name:'Simülasyon',exact:true}).click()
  const choose=twin.getByRole('combobox',{name:'İşletme senaryosu'}), scrub=twin.getByRole('slider',{name:'Senaryo zamanı',exact:true})
  await expect(choose.locator('option')).toHaveCount(7)
  for(const [id,label] of [['rack','Anma debisinde ilave ızgara kaybı'],['tail','Dış etkiden mansap kot artışı']]){
    await choose.selectOption(id);await scrub.fill('900')
    await expect(twin.locator('[data-delta=power]')).toHaveText(/^[-−]/)
    await expect(twin.locator('[data-delta=energy]')).toHaveText(/^[-−]/)
    if(id==='rack'){await twin.locator('.hy-balance').scrollIntoViewIfNeeded();await shot(page,'hes-izgara-karsilastirmasi')}
    await twin.getByRole('slider',{name:label}).fill('0')
    await expect(twin.locator('[data-delta=power]')).toHaveText('0 MW')
    await expect(twin.locator('[data-delta=energy]')).toHaveText('0 MWh')
  }
  await choose.selectOption('freshet');await scrub.fill('900')
  const course=twin.locator('.hy-waterway-3d'),focus=course.locator('select')
  await expect(course).toHaveAttribute('data-ready','true')
  const levels=twin.locator('.hy-hydraulics dd'),wet=await levels.allTextContents()
  await course.scrollIntoViewIfNeeded();await shot(page,'hes-3b-su-yolu')
  await choose.selectOption('dry');await scrub.fill('900')
  const dry=await levels.allTextContents()
  expect(dry).toHaveLength(4)
  expect(dry.every((x,i)=>parseFloat(x.replace(',','.'))<parseFloat(wet[i].replace(',','.')))).toBe(true)
  for(const [station,channel] of [['intake','headwater_level'],['penstock','penstock_pressure'],['runner','guide_vane_position'],['outlet','tailwater_level'],['spillway','spillway_flow']]){
    await focus.selectOption(station)
    await expect(course).toHaveAttribute('data-shot',station)
    await expect(course.locator('[data-sensor='+channel+']')).toBeVisible()
  }
  await focus.selectOption('runner')
  await page.emulateMedia({reducedMotion:'no-preference'})
  await choose.selectOption('steady')
  await twin.getByRole('button',{name:'Akış izleri',exact:true}).click()
  const blades=course.locator('canvas')
  const paused=await blades.screenshot()
  expect((await blades.screenshot()).equals(paused)).toBe(true)
  // At 30x playback, 80 ms advances the runner 2.4 model seconds within its first five-second sample.
  const clockStart=new Date()
  await page.clock.install({time:clockStart})
  await page.clock.pauseAt(new Date(clockStart.getTime()+1000))
  await twin.getByRole('button',{name:'Oynat',exact:true}).dispatchEvent('click')
  await page.clock.runFor(80)
  await twin.getByRole('button',{name:'Duraklat',exact:true}).dispatchEvent('click')
  await page.clock.resume()
  await expect(scrub).toHaveValue('0')
  await expect.poll(async()=>!(await blades.screenshot()).equals(paused)).toBe(true)
  await twin.getByRole('button',{name:'Başa al',exact:true}).click()
  await expect.poll(async()=>(await blades.screenshot()).equals(paused)).toBe(true)
  await page.emulateMedia({reducedMotion:'reduce'})
  await twin.getByRole('button',{name:'Akış izleri',exact:true}).click()
  await choose.selectOption('freshet');await scrub.fill('900');await focus.selectOption('spillway')
  await expect(course.locator('[data-sensor=spillway_flow] b')).not.toHaveText(/^0( |$)/)
  await focus.selectOption('all')
  await shot(page,'plants-simulasyon')
  await choose.selectOption('ramp');await twin.getByRole('button',{name:'Oynat',exact:true}).click()
  await expect(twin.locator('.hy-clock')).not.toContainText('00:00 /');await twin.getByRole('button',{name:'Duraklat',exact:true}).click()
  await scrub.fill('360');const before=await twin.locator('[data-metric=active_power] strong').innerText()
  await twin.getByRole('slider',{name:'Hedef kanat açıklığı',exact:true}).fill('45')
  await expect(twin.locator('[data-metric=active_power] strong')).not.toHaveText(before)
  await twin.getByRole('button',{name:'Türbin kesiti',exact:true}).click()
  const machine=twin.locator('.twin-machine');await expect(machine).toHaveAttribute('data-ready','true')
  await machine.focus();await machine.press('ArrowRight');await machine.getByRole('button',{name:'Kamerayı sıfırla'}).click()
  await shot(page,'plants-francis-3b')
  await page.setViewportSize({width:390,height:844})
  await choose.selectOption('stop');await scrub.fill('1800');await expect(twin.locator('[data-metric=active_power] strong')).toHaveText('0 MW')
  await twin.getByRole('button',{name:'Başa al'}).click();await expect(twin.locator('.hy-clock')).toContainText('00:00 /')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}))
  await expect(twin.locator('.hy-plate')).toBeInViewport()
  await shot(page,'plants-mobil')
  await twin.getByRole('button',{name:'Santral bileşenleri',exact:true}).click()
  await twin.locator('.twin-part-picker select').selectOption('draft')
  await expect(twin.locator('.twin-part-detail h3')).toHaveText('Emme borusu')
  await expect(twin.locator('.hy-history')).toContainText('Senaryo profili')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await twin.locator('.twin-part-picker').scrollIntoViewIfNeeded();await shot(page,'hes-bilesen-mobil')
  await twin.getByRole('button',{name:'Su yolu',exact:true}).click()
  await expect(course).toHaveAttribute('data-ready','true')
  await choose.selectOption('freshet');await scrub.fill('900')
  await expect(course.locator('[data-sensor=turbine_flow]')).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await course.scrollIntoViewIfNeeded();await shot(page,'hes-3b-su-yolu-mobil')
  expect(errors).toEqual([])
})
