import { expect, test } from '@playwright/test'

const adminPassword=process.env.YONT_IO_TRIAL_QA_ADMIN
const trialPassword=process.env.YONT_IO_TRIAL_QA_OPERATOR
test.skip(!adminPassword || !trialPassword,'Dedicated synthetic trial and enrolled staging Mac required')
test('A request grants only the synthetic trial until a manager revokes it', async ({browser,baseURL})=>{
  test.setTimeout(110000)
  const visitor=await browser.newContext({baseURL,viewport:{width:320,height:840}})
  const manager=await browser.newContext({baseURL,viewport:{width:1440,height:980}})
  try {
    const applicant=await visitor.newPage()
    const admin=await manager.newPage()
    await applicant.goto('/santralpilot?lang=tr')
    await expect(applicant.getByText('C01 denemesini açmak veya erişim istemek için giriş yapın.')).toBeVisible()
    for(const [page,user,password] of [[admin,'engineer',adminPassword],[applicant,'operator',trialPassword]] as const){
      expect((await page.request.post('/api/v1/session/login',{data:{username:user,password}})).ok()).toBeTruthy()
    }
    const prev=await applicant.request.get('/api/v1/santralpilot')
    if((await prev.json()).access==='approved') expect((await admin.request.put('/api/v1/santralpilot/requests/operator',{data:{state:'revoked'}})).ok()).toBeTruthy()
    await admin.goto('/santralpilot?lang=en')
    await applicant.reload()
    await expect(admin.getByRole('heading',{name:'Trial requests'})).toBeVisible()
    await expect(applicant.getByRole('button',{name:'Deneme erişimi iste'})).toBeVisible()
    await applicant.getByRole('button',{name:'Deneme erişimi iste'}).focus()
    await applicant.keyboard.press('Enter')
    await expect(applicant.getByText('Yönetici onayı bekleniyor',{exact:true})).toBeVisible()
    await expect(admin.getByRole('button',{name:'Grant 7 days'})).toBeVisible({timeout:12000})
    await admin.getByRole('button',{name:'Grant 7 days'}).click()
    const run=applicant.getByRole('button',{name:'C01 denemesini çalıştır'})
    await expect(run).toBeEnabled({timeout:15000}); const created=applicant.waitForResponse(r=>r.url().endsWith('/santralpilot/runs')&&r.request().method()==='POST')
    await run.click()
    const id=(await (await created).json()).id
    await applicant.locator('summary').filter({hasText:'Son çalıştırmalarım'}).click()
    const completed=applicant.locator('.runs li').filter({has:applicant.getByText(id,{exact:true})})
    await expect(completed.getByText(/Mühendislik incelemesi|Ölçü ve kontrol|Rutin inceleme|Vardiya sorumlusu/)).toBeVisible({timeout:55000})
    await expect(completed.getByText(/r1, r2, r3, r4, r5, r6/)).toBeVisible()
    await expect(applicant.locator('.outcome .identity')).toContainText(id)
    await expect(applicant.locator('.outcome .facts')).toContainText('+11,24')
    await expect(applicant.locator('.outcome .review')).toContainText('Model önerisi uzman kararıyla uyumlu')
    await expect(applicant.getByRole('complementary',{name:'Kaynak izleme'})).toBeVisible()
    await expect(applicant.getByRole('button',{name:/LoRA/})).toHaveCount(0)
    const saved=id
    await applicant.locator('button[data-preference="language"]').click()
    await expect(applicant.locator('html')).toHaveAttribute('lang','en')
    await expect(applicant.getByText(saved!,{exact:true})).toBeVisible()
    expect(await applicant.locator('.sp').evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBeTruthy()
    await admin.getByRole('button',{name:'Revoke trial'}).click()
    await expect(applicant.getByText('Access revoked',{exact:true})).toBeVisible({timeout:15000})
    await expect(applicant.locator('.runs')).toHaveCount(0)
    await expect(applicant.locator('.monitor')).toHaveCount(0)
  } finally { await visitor.close();await manager.close() }
})
