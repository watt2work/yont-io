import { expect, test, type Page } from '@playwright/test'
import { strToU8, zipSync } from 'fflate'
import { mkdir } from 'node:fs/promises'
import { join } from 'node:path'

test.skip(process.env.YONT_IO_E2E_STUDIES !== '1', 'Requires a disposable pilot with current local ClamAV signatures.')

const title = 'Francis türbini · kısmi yük eğrisi'
const second = 'Buhar kayıpları değerlendirmesi'
const origin = process.env.YONT_IO_E2E_URL
async function login(page: Page, user: string) {
  const password = user === 'engineer' ? process.env.YONT_IO_ENGINEER_PASSWORD : process.env.YONT_IO_PILOT_PASSWORD
  expect((await page.request.post('/api/v1/session/login', {data:{username:user,password}})).ok()).toBe(true)
  await page.addInitScript(() => { if (window === window.top) localStorage.setItem('yont-io.language','tr') })
}
async function screenshot(page: Page, name: string) {
  const directory = process.env.YONT_IO_E2E_EVIDENCE
  if (directory) { await mkdir(directory, {recursive:true}); await page.screenshot({path:join(directory,name+'.png')}) }
}

test('Feedback ZIP becomes an interactive scoped study with Plants controls and personal favorites', async ({page,browser})=>{
  test.setTimeout(150000)
  const issues: string[] = []
  page.on('pageerror', error => issues.push(error.message))
  page.on('console', message => { if (['error','warning'].includes(message.type())) issues.push(message.text()) })
  await login(page,'operator')
  await page.goto('/artifacts?site=hes-a')
  await expect(page).toHaveTitle(/yont.io/i)
  await page.getByRole('link',{name:'Çalışma gönder'}).click()
  const form = page.getByRole('dialog',{name:'Yeni geri bildirim'})
  await expect(form.getByLabel('Kategori')).toHaveValue('artifacts')
  await form.getByLabel('Başlık').fill(title)
  await form.getByLabel('Açıklama').fill('Sentetik yük senaryolarında türbin veriminin nasıl değiştiğini inceleyen etkileşimli örnek.')
  await form.getByLabel('Ekler').setInputFiles({name:'turbin-egri.zip', mimeType:'application/zip', buffer:Buffer.from(zipSync({
    'study/index.html':strToU8('<html lang="tr"><head><link rel="stylesheet" href="style.css"></head><body><main><small>SENTETİK ÖN ÇALIŞMA</small><h1>Türbin verim eğrisi</h1><p>Yük senaryosunu seçerek verim tahminini karşılaştırın.</p><output>%78</output><button id="scenario">Yük senaryosunu değiştir</button></main><script src="controls.js"></script></body></html>'),
    'study/style.css':strToU8('body{margin:0;background:#ecf5f2;color:#163e39;font:16px/1.5 system-ui}main{padding:6vw}small{letter-spacing:.15em}h1{font-size:2.4rem}output{display:block;font-size:3rem;color:#267668}button{background:#19564a;color:white;border:0;padding:10px 18px;border-radius:4px}'),
    'study/controls.js':strToU8("document.querySelector('#scenario').onclick=()=>{document.querySelector('output').textContent='%86'}"),
    'study/varsayımlar.md':strToU8('# Sentetik yük senaryoları'),
  }))})
  await form.getByRole('button',{name:'Geri bildirim gönder'}).click()
  await expect(form.getByRole('status').filter({hasText:'Geri bildirim kaydedildi.'})).toBeVisible()
  await form.getByRole('button',{name:'Kapat',exact:true}).click()
  const id=crypto.randomUUID()
  expect((await page.request.put('/api/v1/feedback/blobs/'+id+'?site_id=hes-a&filename=buhar.zip',{
    data:Buffer.from(zipSync({'varsayımlar.md':strToU8('Sentetik enerji dengesi')})), headers:{'content-type':'application/octet-stream'},
  })).ok()).toBeTruthy()
  expect((await page.request.post('/api/v1/feedback',{data:{site_id:'hes-a', title:second, description:'Buhar hattı için sentetik enerji dengesi ve varsayımlar.', kind:'artifacts',module:'artifacts',blob_ids:[id]}})).ok()).toBeTruthy()
  await page.goto('/artifacts?site=hes-a')
  const gallery=page.getByRole('region',{name:'Ön çalışmalar'})
  const tile=gallery.getByRole('article',{name:title,exact:true})
  await expect(gallery.getByRole('article')).toHaveCount(2,{timeout:100000})
  await gallery.getByLabel('Sıralama').selectOption('name')
  await expect(gallery.getByRole('article').first()).toHaveAttribute('aria-label',second)
  await gallery.getByLabel('Çalışma ara').fill('turbin-egri')
  await expect(gallery.getByRole('article')).toHaveCount(1)
  await tile.getByRole('button',{name:'Favori',exact:true}).click()
  await expect(tile.getByRole('button',{name:'Favori',exact:true})).toHaveAttribute('aria-pressed','true')
  await tile.getByRole('button',{name:'Beğen',exact:true}).click()
  await expect(tile.getByRole('button',{name:'Beğen',exact:true})).toHaveAttribute('aria-pressed','true')
  await gallery.getByLabel('Çalışma ara').fill('')
  await gallery.getByRole('button',{name:'Favorilerim'}).click()
  await expect(gallery.getByRole('article')).toHaveCount(1)
  await page.reload()
  await expect(tile.getByRole('button',{name:'Favori',exact:true})).toHaveAttribute('aria-pressed','true')
  await tile.getByRole('button',{name:title}).click()
  const modal=page.getByRole('dialog',{name:title})
  const frame=modal.frameLocator('iframe')
  await expect(frame.getByRole('heading',{name:'Türbin verim eğrisi'})).toBeVisible()
  expect(await frame.locator('body').evaluate(el=>getComputedStyle(el).backgroundColor)).toBe('rgb(236, 245, 242)')
  await frame.getByRole('button',{name:'Yük senaryosunu değiştir'}).click()
  await expect(frame.locator('output')).toHaveText('%86')
  await expect(modal.locator('iframe')).toHaveAttribute('sandbox','allow-scripts')
  await screenshot(page,'calisma')
  await modal.getByRole('button',{name:'Kaynak kodu'}).click()
  await expect(modal.locator('pre')).toContainText('controls.js')
  await modal.getByLabel('Dosya').selectOption('study/varsayımlar.md')
  await expect(modal.locator('pre')).toContainText('# Sentetik yük')
  await modal.getByRole('button',{name:'Kapat'}).click()
  await expect(tile.getByRole('button',{name:'Kartı düzenle'})).toHaveCount(0)

  const admin=await browser.newContext({baseURL:origin})
  try {
    const other=await admin.newPage()
    await login(other,'engineer'); await other.goto('/artifacts?site=hes-a')
    const card=other.getByRole('article',{name:title,exact:true})
    await expect(card.getByRole('button',{name:'Favori',exact:true})).toHaveAttribute('aria-pressed','false')
    await card.getByRole('button',{name:'Kartı düzenle'}).click()
    const editor=other.locator('dialog[open]')
    await editor.getByLabel('Kategori',{exact:true}).fill('Hidroelektrik')
    await editor.getByLabel('Etiketler (virgülle ayırın)').fill('Francis, Verim')
    await editor.getByRole('button',{name:'Kaydet',exact:true}).click()
    await expect(card).toContainText('Hidroelektrik')
    await other.getByLabel('Kategori',{exact:true}).selectOption({label:'Hidroelektrik'})
    await expect(other.locator('[data-study-card]')).toHaveCount(1)
    await card.getByRole('button',{name:'Kaldır',exact:true}).click()
    await card.getByRole('button',{name:'Kartı kaldır',exact:true}).click()
    await other.getByText('Devre dışı kartlar',{exact:false}).click()
    await other.getByRole('button',{name:'Yeniden etkinleştir'}).click()
    await expect(card).toContainText('Francis')
  } finally { await admin.close() }
  await page.reload()
  await expect(tile).toContainText('Hidroelektrik')
  await screenshot(page,'galeri')
  await page.setViewportSize({width:390,height:844})
  await expect(tile).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await screenshot(page,'mobil')
  expect(page.url()).toContain('/artifacts')
  await expect(page.locator('vite-error-overlay')).toHaveCount(0)
  expect(issues).toEqual([])
})
