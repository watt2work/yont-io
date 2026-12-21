import { expect, test } from '@playwright/test'
import { mkdir } from 'node:fs/promises'

test('live demo sends fresh historian samples for every generating site and the linked solar battery',async({page})=>{
  test.skip(process.env.YONT_IO_FLEET_DEMO_E2E !== '1' || !process.env.YONT_IO_ENGINEER_PASSWORD)
  // The fleet writes every 15 s by default (YONT_IO_FLEET_PERIOD): a sample is fresh within two periods, and the next one arrives within one period plus the ingest.
  const period=Number(process.env.YONT_IO_FLEET_PERIOD || 15)*1000
  test.setTimeout(90000+period*2)
  const logged=await page.request.post('/api/v1/session/login',{data:{username:'engineer',password:process.env.YONT_IO_ENGINEER_PASSWORD}})
  expect(logged.ok()).toBe(true)
  await page.addInitScript(()=>localStorage.setItem('yont-io.language','tr'))
  const errors:string[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  const me=await (await page.request.get('/api/v1/session')).json()
  expect(me.simulation).toBe('fleet-demo')
  expect(me.sites.slice().sort()).toEqual(['demo-bess','demo-ges','demo-hes','demo-jes','demo-res','demo-termik'])
  // demo-bess has no generator-1: its battery is checked on the map and in Plants.
  const members=[...me.sites.filter((site:string)=>site!=='demo-bess').map((site:string)=>[site,'generator-1','active_power']),['demo-ges','battery-1','active_power'],['demo-ges','battery-1','state_of_charge']]
  async function samples(site:string,equipment:string,signal:string,limit=1) {
    const response=await page.request.post('/sites/'+site+'/api/v1/series/query',{data:{site_id:site,equipment_id:equipment,signal,limit,order:'desc',projection:'chart'}})
    expect(response.ok()).toBe(true)
    return (await response.json()).samples as {source_time:string;normalized_value:number;source:string}[]
  }
  async function times(){return Promise.all(members.map(async m=>Date.parse((await samples(m[0],m[1],m[2]))[0].source_time)))}
  const before=await times()
  expect(before.every(at=>Date.now()-at<period*2+5000 && at<=Date.now()+2000)).toBe(true)
  await expect.poll(async()=>(await times()).every((at,i)=>at>before[i]),{timeout:period+15000}).toBe(true)
  const power=await samples('demo-ges','battery-1','active_power',361)
  expect(power.some(p=>p.normalized_value<0) && power.some(p=>p.normalized_value>0)).toBe(true)
  const levels=await samples('demo-ges','battery-1','state_of_charge',361)
  expect(levels.every(p=>p.normalized_value>=0 && p.normalized_value<=100)).toBe(true)
  const out=process.env.YONT_IO_E2E_CAPTURE
  if(out) await mkdir(out,{recursive:true})
  async function capture(name:string) {if(out) await page.screenshot({path:out+'/'+name+'.png',animations:'disabled'})}
  await page.setViewportSize({width:1440,height:900});await page.emulateMedia({reducedMotion:'reduce'})
  await page.goto('/map')
  // The map draws its pins once the basemap and every site's units have loaded.
  await expect(page.locator('.fleet-pin')).toHaveCount(21,{timeout:30000})
  // HES 60 + RES 12 × 2 + GES 40 + GES battery 10 + Termik 100 + BESS 4 × 2.5 + JES 12.3 MW, one pin per generator or battery (21).
  await expect(page.locator('.fleet-legend-total')).toContainText('256,3')
  await expect(page.locator('.fleet-capacity-split')).toContainText('236,3 MW')
  await page.locator('.fleet-pin[data-site="demo-ges"][data-unit="battery-1"]').click()
  await expect(page.locator('.fleet-battery')).toContainText('20 MWh')
  await expect(page.locator('.fleet-battery')).toContainText('Bağlı ünite · GES Ünite 1')
  await expect(page.locator('.fleet-battery-link')).toHaveCount(1)
  await page.getByRole('heading',{name:'Map',level:1,exact:true}).hover()
  await capture('filo-haritasi')
  await page.getByRole('button',{name:'Kiosk modu',exact:true}).click()
  await expect.poll(()=>page.evaluate(()=>Boolean(document.fullscreenElement))).toBe(true)
  await capture('filo-kiosk')
  await page.getByRole('button',{name:'Kiosktan çık',exact:true}).click()
  await page.getByLabel('Açık tema').click()
  await capture('filo-acik-tema')
  await page.getByLabel('Açık tema').click()
  await page.locator('.fleet-card-toggle').filter({hasText:'Konya GES'}).click()
  await page.locator('#app-sidebar').getByRole('link',{name:'Plants',exact:true}).click()
  const dialog=page.getByRole('region',{name:'Plants',exact:true}), solar=dialog.locator('[data-fleet-site=demo-ges]')
  await expect(dialog.locator('[data-fleet-site]')).toHaveCount(6)
  await expect(dialog.getByRole('article')).toHaveCount(6)
  await expect(solar.locator('[data-field=commissioned]')).toHaveText('2022-07-01')
  await expect(solar.locator('[data-field=units]')).toHaveText('2')
  await expect(solar.locator('[data-field=now]')).not.toHaveText('—')
  await expect(solar.locator('[data-field=installed]')).toHaveText('40')
  await capture('plants-filo')
  await page.setViewportSize({width:390,height:844})
  await expect(dialog).toBeInViewport()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await capture('plants-mobil')
  await page.goto('/atlas?site=demo-ges')
  await expect(page).toHaveURL(/atlas\?site=demo-ges/)
  await page.locator('.atlas-place').getByLabel('Ekipman',{exact:true}).selectOption('battery-1')
  await expect(page).toHaveURL(/equipment=battery-1/)
  await page.getByRole('link',{name:'Open Plant'}).click()
  await expect(page.locator('.twin-detail')).toContainText('20 MWh')
  await page.getByRole('button',{name:'Menü',exact:true}).click()
  await page.locator('#app-sidebar').getByRole('link',{name:'Plants',exact:true}).click()
  await solar.getByRole('link',{name:'Dijital ikiz · Konya GES'}).click()
  await expect(page).toHaveURL(/plants\?site=demo-ges/)
  await page.getByRole('button',{name:/GES Batarya 1/}).click()
  await expect(page.locator('.twin-detail')).toContainText('20 MWh')
  await expect(page.locator('.twin-detail')).toContainText('GES Ünite 1')
  await page.goto('/map')
  await expect(page.locator('.fleet-pin')).toHaveCount(21)
  await capture('filo-mobil')
  await page.goto('/admin/map');await expect(page.getByLabel('Depolama',{exact:true})).toBeVisible()
  await page.goto('/admin/fleet');await expect(page.getByLabel('TR · plant',{exact:true})).toBeVisible()
  await page.goto('/admin/topology');await expect(page.getByRole('region',{name:'Sentetik filo'})).toBeVisible()
  expect(errors).toEqual([])
})
