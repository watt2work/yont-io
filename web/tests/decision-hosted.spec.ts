import {test, expect} from '@playwright/test'

test('hosted presenter uses the protected portal for both workers and the decision note',async({page})=>{
  const calls:string[]=[]
  const digest='a'.repeat(64)
  await page.route('**/api/v1/session', r=>r.fulfill({json:{subject:'test',roles:[],sites:[],platform_admin:true,site_catalog:{},synthetic:true}}))
  await page.route('**/api/v1/santralpilot/resources?minutes=1',r=>r.fulfill({json:{
    server_time:new Date().toISOString(),
    samples:['training-gpu','inference-mac'].map((worker,i)=>({worker,at:new Date().toISOString(),cpu_pct:13+i,
      gpu_pct:34+i,ram_used:8*2**30,ram_total:24*2**30,gpu_used:2**30})),
  }}))
  await page.route('**/api/v1/santralpilot/cases/*/*', r=>{
    const req=r.request()
    const [op,packet]=req.url().split('/').slice(-2)
    expect(req.headers()['x-yont-io-case']).toBe('1')
    expect(req.postData()).toBeNull()
    if(op==='infer')expect(req.headers()['x-model']).toBe(digest)
    calls.push(op+'/'+packet)
    if(op==='train')return r.fulfill({json:{steps:160,rows:12,device:'CUDA',loss:[1,.04],ms:2130,sha256:digest,bytes:340}})
    if(op==='review')return r.fulfill({json:{choice:'VERIFY_OBSERVATION_TIME',tr:'Saat teyidi',en:'Confirm time',ms:1320}})
    return r.fulfill({json:{packet,choice:0,alternative:1,ms:900,sha256:digest}})
  })
  await page.goto('/santralpilot/well?lang=tr')
  await page.locator('.case-phases button').last().click()
  await expect(page.locator('.app-sidebar')).toHaveCount(0)
  await expect(page.locator('.portal-nav-guest')).toBeVisible()
  await expect(page.locator('.machine').nth(0)).toContainText('CPU 13%')
  await expect(page.locator('.machine').nth(1)).toContainText('GPU 35%')
  for(const name of ['CachyOS’ta eğit','inference-mac’e aktar ve çalıştır','inference-mac ile incele'])
    await page.getByRole('button',{name,exact:true}).click()
  await expect(page.locator('.live-review')).toContainText('Saat teyidi')
  await expect(page.locator('.live-review')).toContainText('EMA Lightning')
  expect(calls).toEqual(['train/well-now','infer/well-now','review/well-now'])
  await page.setViewportSize({width:320,height:850})
  await page.locator('button[data-preference="language"]').click()
  await expect(page.locator('.live-review')).toContainText('Confirm time')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true)
})

test('an ordinary signed-in account stays in rule mode and can explore the training example',async({page})=>{
  const calls:string[]=[]
  page.on('request',r=>{if(r.url().includes('/api/v1/santralpilot/')||r.url().includes('/rehearsal/'))calls.push(r.url())})
  await page.route('**/api/v1/session', r=>r.fulfill({json:{subject:'test',roles:['admin'],sites:[],platform_admin:false,site_catalog:{},synthetic:true}}))
  await page.goto('/santralpilot/well?lang=tr')
  await page.locator('.case-phases button').last().click()
  await page.getByRole('button',{name:'Tesise özel model nasıl geliştirilir?'}).click()
  await expect(page.locator('.local-review')).toContainText('12 sentetik örnek')
  await expect(page.locator('.local-review')).toContainText('Fark 5 t/h')
  await page.getByRole('button',{name:'09.10',exact:true}).click()
  await expect(page.locator('.local-review')).toContainText('Fark 0 t/h')
  await expect(page.locator('.machine')).toHaveCount(0)
  expect(calls).toEqual([])
})

test('training reports quota and retry time rather than blaming the worker',async({page})=>{
  await page.route('**/api/v1/session', r=>r.fulfill({json:{subject:'test',roles:[],sites:[],platform_admin:true,site_catalog:{},synthetic:true}}))
  await page.route('**/api/v1/santralpilot/cases/train/*', r=>r.fulfill({
    status:429,headers:{'Retry-After':'5400'},json:{detail:'Günlük yapay zekâ kotası doldu.'},
  }))
  await page.goto('/santralpilot/basin?lang=tr')
  await page.locator('.case-phases button').last().click()
  await page.getByRole('button',{name:'CachyOS’ta eğit'}).click()
  await expect(page.locator('.local-review')).toContainText('Günlük yapay zekâ kotası doldu.')
  await expect(page.locator('.local-review')).toContainText('90 dakika')
  await expect(page.locator('.local-review')).not.toContainText('CachyOS bağlantısını kontrol edin.')
})

test('a full live queue is not reported as the daily account quota',async({page})=>{
  await page.route('**/api/v1/session', r=>r.fulfill({json:{subject:'test',roles:[],sites:[],platform_admin:true,site_catalog:{},synthetic:true}}))
  await page.route('**/api/v1/santralpilot/cases/train/*',r=>r.fulfill({status:429,json:{detail:'Too Many Requests'}}))
  await page.goto('/santralpilot/basin?lang=tr')
  await page.locator('.case-phases button').last().click()
  await page.getByRole('button',{name:'CachyOS’ta eğit'}).click()
  await expect(page.locator('.local-review')).toContainText('Çok fazla istek var.')
  await expect(page.locator('.local-review')).not.toContainText('Günlük yapay zekâ kotası doldu.')
})
