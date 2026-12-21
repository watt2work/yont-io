import { expect, test, type Page } from '@playwright/test'

const cases = [
  ['well', '09.10', 'Gözlem saatini doğrula', 'Sonraki debi değişimini incele', 'Review the subsequent flow change'],
  ['basin', 'Zamanında döndü', 'Bakım dönüşünü doğrula', 'Plan varsayımlarını gözden geçir', 'Review planning assumptions'],
  ['route', '02 · Viraj', 'Saha gözlemi iste', 'Net geçiş genişliğini ölç', 'Measure the clear width'],
] as const

async function localPreview(page:Page, id:string) {
  await page.route('**/santralpilot/'+id+'?lang=tr',async route=>{
    const res=await route.fetch()
    await route.fulfill({response:res,body:(await res.text()).replace('<head>', '<head><meta name="yont-io-rehearsal" content="local">')})
  })
  await page.route('**/rehearsal/resources/*',route=>route.fulfill({json:{
    at:Date.now(),cpu:12,gpu:route.request().url().endsWith('training-gpu')?38:21,ram:8*2**30,
    total:24*2**30,graphics:2**30,vram:16*2**30,
  }}))
  await page.goto('/santralpilot/'+id+'?lang=tr')
  await page.locator('.case-phases button').last().click()
}

const digest='fa739b16'.repeat(8), revised='1a9d58b2'.repeat(8)
const receipt={sha256:digest,steps:160,rows:12,device:'CUDA',loss:[1.1,.56,.04],ms:1630,bytes:350}

for(const [id,change,before,after,english] of cases) {
  for(const width of [1440,320]) {
    test(id+' uses the training computer and inference-mac at '+width+'px', async ({page})=>{
      await page.setViewportSize({width,height:900})
      const requests:string[]=[]
      await page.route('**/rehearsal/train/*',route=>{
        const req=route.request()
        expect(req.method()).toBe('POST')
        expect(req.postData()).toBeNull()
        const parent=req.headers()['x-model']
        requests.push('train')
        if(parent){
          expect(parent).toBe(digest)
          expect(req.headers()['x-label']).toBe('0')
        }
        return route.fulfill({json:parent?{...receipt,sha256:revised,rows:13}:receipt})
      })
      await page.route('**/rehearsal/infer/*',route=>{
        const req=route.request()
        const sha256=req.headers()['x-model']
        const packet=req.url().split('/').pop()!
        const updated=/earlier|basin-1|bend/.test(packet)
        expect(sha256).toBe(requests.filter(x=>x==='train').length>1?revised:digest)
        requests.push('infer')
        return route.fulfill({json:{packet,sha256,choice:updated?(id==='basin'?3:1):0,alternative:0,ms:275}})
      })
      await localPreview(page,id)
      const panel=page.locator('.local-review')
      const click=(name:string)=>page.getByRole('button',{name,exact:true}).click()
      const fits=async()=>expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true)
      await expect(panel.getByRole('button',{name:'CachyOS’ta eğit'})).toBeVisible()
      await expect(panel).not.toContainText('Modeli bu cihazda eğit')
      const machines=panel.locator('.machine')
      await expect(machines).toHaveCount(2)
      await expect(machines.nth(0)).toContainText('38%')
      await expect(machines.nth(1)).toContainText('21%')
      expect(await machines.evaluateAll(nodes=>Math.abs(nodes[0].getBoundingClientRect().top-nodes[1].getBoundingClientRect().top))).toBeLessThan(2)
      await click('CachyOS’ta eğit')
      await expect(panel).toContainText(digest.slice(0,10))
      expect(requests).toEqual(['train'])
      await expect(panel.locator('output')).toHaveCount(0)
      await click('inference-mac’e aktar ve çalıştır')
      await expect(panel.locator('output')).toHaveText(before)
      await expect(panel).toContainText('SHA-256 eşleşti')
      await fits()
      await click(change)
      await expect(panel.locator('output')).toHaveText(after)
      expect(requests).toEqual(['train','infer','infer'])
      await page.locator('button[data-preference="language"]').click()
      await expect(panel.locator('output')).toHaveText(english)
      await panel.locator('.inspect').click()
      await panel.locator('select').selectOption({index:1})
      await click('Add example and retrain')
      await expect(panel).toContainText('v2')
      await expect(panel.locator('li')).toHaveCount(13)
      await expect(panel.locator('output')).toHaveCount(0)
      await click('Transfer to inference-mac and run')
      await expect(panel).toContainText('SHA-256 matched')
      await expect(panel).toContainText(revised.slice(0,10))
      await fits()
      await click('Restart')
      await page.locator('.case-phases button').last().click()
      await expect(panel.locator('output')).toHaveCount(0)
      await expect(panel).not.toContainText(revised.slice(0,10))
    })
  }
}

test('a failed training run or a different Mac digest never produces a prediction',async({page})=>{
  await localPreview(page,'well')
  const panel=page.locator('.local-review')
  await page.route('**/rehearsal/train/*',route=>route.fulfill({status:503}))
  await panel.getByRole('button',{name:'CachyOS’ta eğit'}).click()
  await expect(panel).toContainText('Eğitim sonucu doğrulanamadı. Biraz sonra tekrar deneyin.')
  await expect(panel.locator('output')).toHaveCount(0)
  await page.route('**/rehearsal/train/*',route=>route.fulfill({json:receipt}))
  await panel.getByRole('button',{name:'CachyOS’ta eğit'}).click()
  await page.route('**/rehearsal/infer/*',route=>route.fulfill({json:{packet:'well-now',sha256:revised,choice:0,alternative:1,ms:314}}))
  await panel.getByRole('button',{name:'inference-mac’e aktar ve çalıştır'}).click()
  await expect(panel).toContainText('Çıkarım doğrulanamadı')
  await expect(panel.locator('output')).toHaveCount(0)
  await expect(panel).not.toContainText('SHA-256 eşleşti')
})

test('the general portal never calls a workstation or trains in the browser',async({page})=>{
  const calls:string[]=[]
  page.on('request',req=>{if(req.url().includes('/rehearsal/')) calls.push(req.url())})
  await page.goto('/santralpilot/well?lang=tr')
  await page.locator('.case-phases button').last().click()
  await expect(page.locator('.local-review')).toContainText('Kurallı inceleme')
  await expect(page.getByRole('button',{name:/eğit|aktar ve çalıştır/})).toHaveCount(0)
  await page.context().setOffline(true)
  await page.getByRole('button',{name:'09.10',exact:true}).click()
  await expect(page.locator('aside')).toContainText('119 / 119 t/h')
  expect(calls).toEqual([])
})

test('a mismatched review cannot narrate a joint decision',async({page})=>{
  await localPreview(page,'well')
  await page.route('**/rehearsal/train/*',route=>route.fulfill({json:receipt}))
  await page.route('**/rehearsal/infer/*',route=>route.fulfill({json:{
    packet:'well-now',sha256:digest,choice:2,alternative:1,ms:314,
  }}))
  await page.route('**/rehearsal/review/well-now',route=>route.fulfill({json:{
    choice:'VERIFY_OBSERVATION_TIME',tr:'Örnek karar',en:'Example decision',ms:550,
  }}))
  await page.getByRole('button',{name:'CachyOS’ta eğit'}).click()
  await page.getByRole('button',{name:'inference-mac’e aktar ve çalıştır'}).click()
  await expect(page.locator('.local-review output')).toContainText('kalibrasyonunu')
  await page.getByRole('button',{name:'inference-mac ile incele'}).click()
  await expect(page.locator('.live-review')).toContainText('İki model farklı kontroller önerdi')
  await expect(page.locator('.live-note')).toHaveCount(0)
  await expect(page.getByRole('button',{name:/Kararı dinle/})).toHaveCount(0)
})

test('an earlier inference response cannot overwrite new evidence',async({page})=>{
  await localPreview(page,'well')
  let release!:()=>void
  const gate=new Promise<void>(resolve=>{release=resolve})
  await page.route('**/rehearsal/train/*',route=>route.fulfill({json:receipt}))
  await page.route('**/rehearsal/infer/*',async route=>{
    const old=route.request().url().endsWith('/well-now')
    if(old) await gate
    await route.fulfill({json:{packet:old?'well-now':'well-earlier',sha256:digest,choice:old?0:1,alternative:0,ms:135}})
  })
  await page.getByRole('button',{name:'CachyOS’ta eğit'}).click()
  const started=page.waitForRequest('**/rehearsal/infer/well-now')
  await page.getByRole('button',{name:'inference-mac’e aktar ve çalıştır'}).click()
  await started
  try{
    await page.getByRole('button',{name:'09.10',exact:true}).click()
    await expect(page.locator('.local-review output')).toHaveText('Sonraki debi değişimini incele')
  }finally{release()}
  await page.locator('button[data-preference="language"]').click()
  await expect(page.locator('.local-review output')).toHaveText('Review the subsequent flow change')
})
