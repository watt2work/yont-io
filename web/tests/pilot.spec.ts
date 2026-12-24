import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { randomUUID } from 'node:crypto'
import { expect, test, type Page } from '@playwright/test'
import { menuLink, useTurkish } from './shared-facilities'

const capture = process.env.YONT_IO_E2E_CAPTURE
const operatorPassword = process.env.YONT_IO_PILOT_PASSWORD
const engineerPassword = process.env.YONT_IO_ENGINEER_PASSWORD
const write = process.env.YONT_IO_E2E_WRITE === '1'
const liveValues = process.env.YONT_IO_E2E_LIVE_VALUES === '1'

async function signIn(page: Page, username: string, password: string, checkCompactChart = false) {
  await page.goto('/', { waitUntil: 'domcontentloaded' })
  await useTurkish(page)
  await expect(page).toHaveTitle('yont.io by watt2work · Your Own Neural Toolkit for Industrial Operations')
  await expect(page.getByRole('heading', { name: 'Operasyon portalına giriş' })).toBeVisible()
  await page.getByLabel('Kullanıcı adı').fill(username)
  await page.getByLabel('Parola', { exact: true }).fill(password)
  const compactChart = checkCompactChart
    ? page.waitForResponse(response => response.ok() && response.url().endsWith('/api/v1/series/query')
      && response.request().postDataJSON()?.projection === 'chart', { timeout: 15000 })
    : undefined
  const [chart] = await Promise.all([compactChart, page.getByRole('button', { name: 'Giriş yap', exact: true }).click()])
  if (chart) expect(chart.headers()['content-encoding']).toBe('gzip')
  await page.getByRole('button', { name: 'Menü', exact:true }).click()
  await page.getByRole('link', { name: 'Operasyon özeti', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Operasyon özeti' })).toBeVisible()
}
function errors(page: Page) {
  const messages: string[] = []
  page.on('pageerror', error => messages.push(error.message))
  page.on('console', message => {
    if (message.type() === 'error' && !/^Failed to load resource: the server responded with a status of 401/.test(message.text())) messages.push(message.text() + ' ' + message.location().url)
  })
  return messages
}
async function openAlarmDetails(page: Page) {
  await (await menuLink(page,'Events')).click()
  await expect(page.getByRole('navigation',{name:'Events sekmeleri'})).toBeVisible()
  const dates = page.locator('.ev-filter-row input[type="datetime-local"]')
  await dates.first().fill('2020-01-01T00:00')
  await dates.last().fill('2100-01-01T00:00')
  await dates.last().blur()
  await page.locator('.ev-event-link').first().click()
}

async function screenshot(page: Page, name: string) {
  if (!capture) return
  await mkdir(capture, { recursive: true })
  await page.screenshot({ path: capture + '/' + name + '.png', animations:'disabled' })
}

async function recordEvidence(name: string, data: Record<string,unknown>) {
  const directory = process.env.YONT_IO_E2E_EVIDENCE
  if (!directory) return
  await mkdir(directory,{recursive:true})
  await writeFile(directory + '/' + name + '.json',JSON.stringify({observed_at:new Date().toISOString(),...data},null,2) + '\n')
}

test('operator visits Map, Atlas, 3D Plants, dual-source series, and Events', async ({ page }) => {
  test.setTimeout(90000)
  test.skip(!operatorPassword, 'Requires a running synthetic pilot and YONT_IO_PILOT_PASSWORD.')
  const clientErrors = errors(page)
  await signIn(page, 'operator', operatorPassword!, process.env.YONT_IO_E2E_EXPECT_COMPACT === '1')
  await expect(page.getByText('Sentetik tekrar', { exact: true })).toBeVisible()
  await expect(page.getByTestId('power-source-time')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Operasyon göstergeleri' })).toContainText('MW')
  await screenshot(page,'dashboard')
  await (await menuLink(page,'Map')).click()
  await expect(page.getByRole('heading', { name: 'Map', level: 1, exact: true })).toBeVisible()
  await expect(page.locator('[data-map-ready="true"]')).toBeVisible()
  const mapPower = liveValues ? /^\d[\d.,]* \/ 60 MW$/ : '48 / 60 MW'
  await expect(page.getByText(mapPower, { exact: true })).toBeVisible()
  await screenshot(page,'map')
  await page.getByRole('link', { name: 'Tesisi Atlas’ta aç' }).click()
  await expect(page.getByRole('heading',{name:'Atlas',level:1,exact:true})).toBeVisible()
  await expect(page.locator('[data-map-ready="true"]')).toBeVisible()
  await page.getByRole('button',{name:'Katman görünürlüğü'}).click()
  await page.getByLabel('Su yolu').uncheck()
  await expect(page.getByLabel('Su yolu')).not.toBeChecked()
  await page.getByLabel('Su yolu').check()
  await screenshot(page,'atlas')
  await page.getByRole('link', { name: 'Open Plant' }).click()
  const twin = page.getByRole('region', { name: 'HES dijital ikizi' })
  await expect(twin.locator('.hy-waterway-3d')).toHaveAttribute('data-ready','true',{timeout:20000})
  await twin.getByRole('button',{name:'Türbin kesiti', exact:true}).click()
  const rotor=twin.locator('.twin-machine')
  await expect(rotor).toHaveAttribute('data-ready','true',{timeout:20000})
  await rotor.getByRole('button',{name:'Düzlem',exact:true}).click()
  await expect(rotor).toHaveAttribute('data-cut','plane')
  await rotor.getByRole('combobox',{name:'3B bileşen odağı'}).selectOption('bearing')
  await expect(rotor).toHaveAttribute('data-focus','bearing')
  const equipment=page.getByRole('combobox',{name:'Ekipman',exact:true})
  await equipment.selectOption('turbine-1')
  await expect(page).toHaveURL(/equipment=turbine-1/)
  await expect(equipment).toHaveValue('turbine-1')
  await equipment.selectOption('generator-1')
  await expect(page).toHaveURL(/equipment=generator-1/)
  await expect(twin).toContainText('Jeneratör 1')
  await screenshot(page,'plants')
  await twin.getByRole('link',{name:'Trend’de aç',exact:true}).click()
  await expect(page).toHaveURL(/equipment=generator-1/)
  const records = page.locator('#trend-records')
  const source = records.getByRole('combobox',{name:'Kaynak',exact:true})
  await expect(source).toHaveValue('opcua-report')
  await source.selectOption({label:'Tüm yetkili kaynaklar'})
  await records.getByRole('button',{name:'Sorgula',exact:true}).click()
  const table = records.getByRole('table')
  await expect(table.getByText('PostgreSQL',{exact:true}).first()).toBeVisible()
  await expect(table.getByText('OPC UA',{exact:true}).first()).toBeVisible()
  await expect(table.getByText(liveValues ? /^\d[\d.,]* kW$/ : '48.000 kW',{exact:true}).first()).toBeVisible()
  await expect(table.getByText(liveValues ? /^\d[\d.,]* MW$/ : '48 MW',{exact:true}).first()).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('button',{name:'CSV indir'}).click()
  const saved = await download
  expect(saved.suggestedFilename()).toBe('yont-io-series.csv')
  const path = await saved.path()
  expect(await readFile(path!,'utf8')).toContain('opcua-report')
  await openAlarmDetails(page)
  await expect(page.getByRole('heading',{name:'Alarm geçmişi'})).toBeVisible()
  await expect(page.getByText('Kanıt revizyonu',{exact:true})).toBeVisible()
  const actions = page.getByLabel('Operatör işlemi')
  if (write && await actions.locator('option[value="open_case"]').count()) {
    await actions.selectOption('open_case')
    await page.getByRole('button',{name:'Bakım vakası aç',exact:true}).click()
    await expect(page.getByText('İşlem kaydedildi.',{exact:true})).toBeVisible()
  }
  const state = page.locator('.ledger').filter({ hasText: 'Bakım vakası' })
  if (write) await expect(state).toContainText(/Bakım vakası\s*[0-9a-f]{8}-[0-9a-f-]{27}/i)
  await screenshot(page,'events')
  await (await menuLink(page,'Explorer')).click()
  await expect(page.getByRole('table',{name:'Tesis envanteri'})).toContainText('Genel toplam')
  await page.getByRole('navigation',{name:'Explorer sekmeleri'}).getByRole('button',{name:'Ekipman sözlüğü'}).click()
  await expect(page.getByRole('table',{name:'Sensör eşlemeleri'}).or(page.getByRole('heading',{name:'KPI sözlüğü'}))).toBeVisible()
  expect(clientErrors).toEqual([])
})

test('engineer can open each administration section and the home editor', async ({ page }) => {
  test.skip(!engineerPassword, 'Requires a running synthetic pilot and YONT_IO_ENGINEER_PASSWORD.')
  const clientErrors = errors(page)
  await signIn(page,'engineer',engineerPassword!)
  await (await menuLink(page,'Yönetim')).click()
  const tabs = page.getByRole('navigation',{name:'Yönetim sekmeleri'})
  await expect(page.getByRole('heading',{name:'Tesislerin durumu'})).toBeVisible()
  for (const [tab,heading] of [
    ['Kullanım','Günlük etkin kullanıcı'],['Erişim','Kullanıcı ve ekipman kapsamı'],['Portal','Portal tercihleri'],
    ['Geliştirme','Yapay zekâ oturumları'],['Sistem','Depolama ve topoloji'],['Topoloji','Sistem topolojisi'],
  ]) {
    await tabs.getByRole('link',{name:tab,exact:true}).click()
    await expect(page.getByRole('heading',{name:heading,exact:true})).toBeVisible()
  }
  await tabs.getByRole('link',{name:'Ana sayfa düzeni',exact:true}).click()
  await expect(page.getByRole('checkbox',{name:'Ağ ve karakter animasyonu'})).toBeVisible()
  expect(clientErrors).toEqual([])
})

test('portal preferences survive reload and a stale edit recovers the current revision', async ({ page }) => {
  test.skip(!engineerPassword || process.env.YONT_IO_E2E_ADMIN_PREFERENCES !== '1', 'Requires an isolated, writable administration fixture.')
  await signIn(page,'engineer',engineerPassword!)
  await (await menuLink(page,'Yönetim')).click()
  await page.getByRole('navigation',{name:'Yönetim sekmeleri'}).getByRole('link',{name:'Portal',exact:true}).click()
  const field = page.getByLabel('Kurulum adı')
  const save = page.getByRole('button',{name:'Tercihleri kaydet'})
  const api = '/api/v1/admin/portal'
  const original = await (await page.request.get(api)).json()
  const name = original.display_name + ' QA'
  try {
    await field.fill(name)
    await save.click()
    await expect(page.getByRole('main').getByRole('status').filter({hasText:'Portal tercihleri kaydedildi.'})).toBeVisible()
    await page.reload()
    await expect(field).toHaveValue(name)
    const persisted = await (await page.request.get(api)).json()
    expect(persisted.revision).toBe(original.revision + 1)
    expect(persisted.display_name).toBe(name)
    expect((await page.request.patch(api,{data:{...persisted, display_name:original.display_name}})).ok()).toBe(true)
    await field.fill(name + ' eski')
    await save.click()
    await expect(page.getByRole('alert')).toContainText('başka bir oturumda değişti')
    await page.getByRole('button',{name:'Güncel tercihleri yükle'}).click()
    await expect(field).toHaveValue(original.display_name)
  } finally {
    const latest = await (await page.request.get(api)).json()
    if (latest.display_name !== original.display_name) {
      expect((await page.request.patch(api,{data:{...original, revision:latest.revision}})).ok()).toBe(true)
    }
  }
})

test('mobile navigation and chart stay within viewport', async ({ page }) => {
  test.skip(!operatorPassword, 'Requires a running synthetic pilot and YONT_IO_PILOT_PASSWORD.')
  await page.setViewportSize({width:390,height:844})
  const clientErrors = errors(page)
  await signIn(page,'operator',operatorPassword!)
  await expect(page.getByRole('heading',{name:'Aktif güç trendi'})).toBeVisible()
  await expect(page.getByTestId('power-source-time')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await screenshot(page,'mobile')
  await page.getByRole('button',{name:'Menü',exact:true}).click()
  await page.getByRole('dialog').getByRole('link',{name:'Dataport',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Dataport',level:1,exact:true})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Tag ara',exact:true})).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  expect(clientErrors).toEqual([])
})

test('operator saves a board, registers an artifact, and submits feedback', async ({ page }) => {
  test.skip(!operatorPassword || !write,'Requires YONT_IO_E2E_WRITE=1 on an isolated synthetic pilot.')
  await signIn(page,'operator',operatorPassword!)
  const suffix = randomUUID().slice(0,8)
  await (await menuLink(page,'Vision')).click()
  await page.getByRole('button',{name:'Yeni ekran',exact:true}).click()
  await page.getByLabel('Ekran adı').fill('Pilot pano ' + suffix)
  await page.locator('.vd-tool-list').getByRole('button',{name:'Trend',exact:true}).click()
  await page.getByRole('button',{name:'Ekranı kaydet'}).click()
  await expect(page.getByText(/Ekran kaydedildi \(revizyon \d+\)/)).toBeVisible()
  await expect(page.getByRole('heading',{name:'Aktif güç',exact:true}).first()).toBeVisible()
  await (await menuLink(page,'Artifacts')).click()
  await page.getByRole('button',{name:'Yeni taslak'}).click()
  await page.getByLabel('Paket adı').fill('Pilot paket ' + suffix)
  await page.getByLabel('Sürüm',{exact:true}).fill('1.0.0')
  await page.getByLabel('HTML içeriği').fill('<!doctype html><html lang="tr"><title>Pilot</title><h1>Pilot paket</h1></html>')
  await page.getByLabel('Jeneratör 1',{exact:true}).check()
  await page.getByRole('button',{name:'Taslağı kaydet'}).click()
  await expect(page.getByRole('row').filter({hasText:'Pilot paket ' + suffix})).toBeVisible()
  await (await menuLink(page,'Feedback')).click()
  await page.getByRole('button',{name:'Yeni geri bildirim',exact:true}).click()
  await page.getByLabel('Başlık').fill('Pilot geri bildirim ' + suffix)
  await page.getByLabel('Açıklama').fill('Sentetik portal tarayıcı testi.')
  await page.getByRole('button',{name:'Geri bildirim gönder'}).click()
  await expect(page.getByRole('dialog').getByRole('status')).toHaveText('Geri bildirim kaydedildi.')
  await page.getByRole('dialog').getByRole('button',{name:'Kapat',exact:true}).click()
  await expect(page.getByRole('row').filter({hasText:'Pilot geri bildirim ' + suffix})).toBeVisible()
})

test('published artifact reads authorized data through an opaque sandbox and is withdrawn', async ({ page, browser }) => {
  test.skip(!engineerPassword || !operatorPassword || process.env.YONT_IO_E2E_ARTIFACT !== '1',
    'Requires synthetic artifact origin, signing and YONT_IO_E2E_ARTIFACT=1.')
  const artifact = 'Köprü pilotu ' + randomUUID().slice(0,8)
  const clientErrors = errors(page)
  await signIn(page,'engineer',engineerPassword!)
  await (await menuLink(page,'Artifacts')).click()
  await page.getByRole('button',{name:'Yeni taslak'}).click()
  await page.getByLabel('Paket adı').fill(artifact)
  await page.getByLabel('Sürüm',{exact:true}).fill('1.0.0')
  await page.getByLabel('HTML içeriği').fill(`<!doctype html><html lang="tr"><title>Pilot</title>
    <p id="reading">Taslak</p><p id="denied"></p>
    <script>
    window.addEventListener('message',function(event){
      if(event.source!==window.parent || event.data.type!=='yont-io:ready' || !event.ports[0])return;
      const port=event.ports[0]; const nonce=event.data.nonce;
      port.onmessage=function(e){
        const value=e.data;
        if(value.id==='out-of-scope'){document.querySelector('#denied').textContent=value.error;return;}
        const sample=value.samples && value.samples[0];
        document.querySelector('#reading').textContent=sample ? sample.value+' '+sample.unit : (value.error||'Ölçüm yok');
      };
      port.postMessage({type:'yont-io:series:query',nonce,id:'out-of-scope',equipment_id:'turbine-1',limit:1});
      port.postMessage({type:'yont-io:series:query',nonce,id:'read-power',equipment_id:'generator-1',signal:'active_power',limit:1});
    },{once:true});
    </script></html>`)
  await page.getByLabel('Jeneratör 1',{exact:true}).check()
  const create = page.waitForResponse(request => request.request().method() === 'POST' && request.url().endsWith('/api/v1/artifacts'))
  await page.getByRole('button',{name:'Taslağı kaydet'}).click()
  const created = await (await create).json()
  const row = page.getByRole('row').filter({hasText:artifact})
  await row.getByRole('button',{name:'Önizle'}).click()
  const frame = page.frameLocator('iframe')
  await expect(frame.getByText('Taslak',{exact:true})).toBeVisible()
  await expect(page.locator('iframe')).toHaveAttribute('sandbox','allow-scripts')
  await page.getByRole('button',{name:'Önizlemeyi kapat'}).click()
  await row.getByRole('button',{name:'Yayını incele'}).click()
  await page.getByRole('button',{name:'Yayını onayla'}).click()
  await expect(row).toContainText('Yayında')
  let releasedMeasurement = ''
  const operator = await browser.newContext({ baseURL: process.env.YONT_IO_E2E_URL || 'http://127.0.0.1:8000' })
  try {
    const viewer = await operator.newPage()
    const viewerErrors = errors(viewer)
    await signIn(viewer,'operator',operatorPassword!)
    await (await menuLink(viewer,'Artifacts')).click()
    await viewer.getByRole('row').filter({hasText:artifact}).getByRole('button',{name:'Önizle'}).click()
    const child = viewer.frameLocator('iframe')
    await expect(child.locator('#reading')).toHaveText(/^(48 MW|48000 kW)$/)
    releasedMeasurement = await child.locator('#reading').innerText()
    await expect(child.locator('#denied')).toHaveText('İstenen ölçüm kapsamı bu sürümde izinli değil.')
    await expect(viewer.getByText('Veri köprüsü bağlı',{exact:true})).toBeVisible()
    expect(viewerErrors).toEqual([])
  } finally {
    await operator.close()
  }
  await row.getByRole('button',{name:'Geri çekmeyi incele'}).click()
  await page.getByRole('button',{name:'Geri çek',exact:true}).click()
  await expect(row).toContainText('Geri çekildi')
  await expect(row.getByRole('button',{name:'Önizle'})).toHaveCount(0)
  const withdrawn = await page.request.get('/api/v1/artifacts/' + created.id + '/preview')
  expect(withdrawn.status()).toBe(410)
  expect(clientErrors).toEqual([])
  await recordEvidence('artifact-withdrawal',{
    run_origin:process.env.YONT_IO_E2E_URL || 'http://127.0.0.1:8000',
    package_digest:created.digest, state_sequence:['draft','published','withdrawn'], sandbox:'allow-scripts',
    live_measurement:releasedMeasurement, outside_equipment_denied:true, preview_after_withdrawal_http:withdrawn.status(),
    console_errors:clientErrors,
  })
})

test('signed A-only release renders an eleventh module and can be rolled back', async ({ page, browser }) => {
  const signedPath = process.env.YONT_IO_E2E_RELEASE
  const bURL = process.env.YONT_IO_E2E_B_URL
  const bPassword = process.env.YONT_IO_E2E_B_PASSWORD
  test.skip(!signedPath || !engineerPassword || !bURL || !bPassword,'Requires signed fixture and independent synthetic B.')
  test.setTimeout(150_000)
  const manifestText = await readFile(signedPath!,'utf8')
  const envelope = JSON.parse(manifestText)
  const name = envelope.manifest.modules[0].name as string
  const site = envelope.manifest.site_id as string
  const expectedModel = envelope.manifest.models[0]?.revision as string | undefined
  const admin = async () => (await menuLink(page,'Yönetim')).click()
  const development = () => page.getByRole('navigation',{name:'Yönetim sekmeleri'}).getByRole('link',{name:'Geliştirme',exact:true}).click()
  const clientErrors = errors(page)
  let observedRevision: string | undefined
  let bodyHasFunction = false
  let bDenied: number | undefined
  let rollbackGeneration: number | undefined
  await signIn(page,'engineer',engineerPassword!)
  const current = await (await page.request.get('/api/v1/extensions/state?site_id=' + site)).json()
  expect(current.active_digest).toBeNull()
  await admin()
  await development()
  await page.getByLabel('Yayın JSON içeriği').fill(manifestText)
  await page.getByLabel('Değişiklik gerekçesi').fill('İzole sentetik pilot modül ve uyumlu model denemesi.')
  await page.getByRole('button',{name:'İmzayı doğrula ve uygula'}).click()
  await expect(page.getByText(/Yayın uygulandı\. Nesil /)).toBeVisible({timeout:95000})
  const activated = await (await page.request.get('/api/v1/extensions/state?site_id=' + site)).json()
  try {
    if (expectedModel) await expect(page.getByRole('region',{name:'Yerel model uyumluluk kanıtı'})).toContainText(expectedModel)
    await (await menuLink(page,name)).click()
    await expect(page.getByRole('heading',{name,exact:true})).toBeVisible()
    await expect(page.getByRole('heading',{name:'Aktif güç',exact:true})).toBeVisible()
    await expect(page.getByRole('group',{name:/Aktif güç — UTC/})).toBeVisible()
    await screenshot(page,'extension')
    if (process.env.YONT_IO_E2E_RELEASE_INFERENCE === '1') {
      await openAlarmDetails(page)
      const evidence = page.getByRole('region',{ name:'Yetkili AI kanıt araması',exact:true })
      await evidence.getByRole('combobox',{name:'İşlem',exact:true}).selectOption('code')
      await evidence.getByLabel('Sorgu').fill('Write only a simple Python function kw_to_mw(value) that divides by 1000.')
      const ask = page.waitForResponse(response => response.url().endsWith('/api/v1/ai/ask'),{timeout:70000})
      await evidence.getByRole('button',{ name:'Gönder', exact:true }).click()
      const reply = await ask
      expect(reply.ok(), await reply.text()).toBe(true)
      const output = await reply.json()
      observedRevision = output.model_revision
      bodyHasFunction = /kw_to_mw/.test(output.draft)
      await expect(page.getByRole('heading',{name:'İnceleme taslağı'})).toBeVisible({timeout:9000})
      await expect(evidence).toContainText(expectedModel!)
    }
    const b = await browser.newContext({baseURL:bURL!})
    try {
      const other = await b.newPage()
      await signIn(other,'engineer',bPassword!)
      await expect(await menuLink(other,'Map')).toBeVisible()
      await expect(await menuLink(other,name)).toHaveCount(0)
      const rejected = await other.request.post('/api/v1/extensions/apply',{data:{...envelope,expected_generation:1,reason:'A paketinin B kapsam sınırı denetimi.'}})
      expect(rejected.status()).toBe(403)
      bDenied = rejected.status()
    } finally { await b.close() }
  } finally {
    await admin()
    await development()
    await page.getByLabel('Geri dönülecek nesil').selectOption(String(current.generation))
    await page.getByLabel('Geri dönüş gerekçesi').fill('İzole sentetik pilot başlangıç durumuna dönüş.')
    await page.getByRole('button',{name:'Önceki nesle dön'}).click()
    await expect(page.getByText(/Önceki yayın durumu geri yüklendi/)).toBeVisible({timeout:95000})
    await expect(await menuLink(page,name)).toHaveCount(0)
    const restored = await (await page.request.get('/api/v1/extensions/state?site_id=' + site)).json()
    expect(restored.active_digest).toBeNull()
    rollbackGeneration = restored.generation
    if (envelope.manifest.models[0]?.id) {
      const catalog = await (await page.request.get('/api/v1/ai/models')).json()
      expect(catalog.models.every((model:{id:string}) => model.id !== envelope.manifest.models[0].id)).toBe(true)
    }
    expect(restored.history.slice(0,2).map((row:{operation:string})=>row.operation)).toEqual(['rollback','apply'])
  }
  expect(clientErrors).toEqual([])
  await recordEvidence('signed-a-b-release',{
    a_origin:process.env.YONT_IO_E2E_URL || 'http://127.0.0.1:8000', b_origin:bURL,
    module:envelope.manifest.modules[0].id, a_site:site, release_id:envelope.manifest.release_id,
    digest:activated.active_digest, module_rendered_on_a:true, module_absent_on_b:true, b_apply_http:bDenied,
    cpu_model_probe:activated.release?.model_evidence?.map((entry: { id:string; revision:string; sha256:string; execution:string }) =>
      ({ id:entry.id, revision:entry.revision, sha256:entry.sha256, execution:entry.execution })),
    inferred_model_revision:observedRevision, response_has_requested_function:bodyHasFunction,
    generations:{ before:current.generation, applied:activated.generation, rolled_back:rollbackGeneration },
    module_and_candidate_absent_after_rollback:true, console_errors:clientErrors,
  })
})

test('operator reviews real condition windows, model status and waveform', async ({ page }) => {
  test.skip(!operatorPassword || process.env.YONT_IO_E2E_CONDITION !== '1', 'Requires A pilot seeded with condition replay.')
  const clientErrors = errors(page)
  await signIn(page,'operator',operatorPassword!)
  await openAlarmDetails(page)
  await page.getByRole('button',{name:'Koşul izlemeyi aç'}).click()
  await expect(page.getByRole('region',{name:'Model revizyonları'})).toContainText('pca')
  await expect(page.getByRole('region',{name:'Son model skorları'})).toBeVisible()
  await expect(page.getByRole('region',{name:'Son hesaplanan özellikler'})).toBeVisible()
  const waveform = page.getByLabel('Titreşim dalga kaydı')
  const firstWave = await waveform.locator('option').nth(1).getAttribute('value')
  await waveform.selectOption(firstWave!)
  const image = page.getByRole('img',{name:'Seçilen titreşim dalga kaydının zaman grafiği'})
  await expect(image).toBeVisible()
  await expect.poll(() => image.evaluate(node => (node as HTMLImageElement).naturalWidth)).toBeGreaterThan(0)
  await screenshot(page,'condition')
  expect(clientErrors).toEqual([])
})

test('administrator limits and restores operator equipment grants', async ({ page, browser }) => {
  test.skip(!operatorPassword || !engineerPassword || process.env.YONT_IO_E2E_ACCESS !== '1',
    'Requires an isolated synthetic pilot and YONT_IO_E2E_ACCESS=1.')
  await signIn(page,'engineer',engineerPassword!)
  await (await menuLink(page,'Yönetim')).click()
  await page.getByRole('link',{name:'Erişim',exact:true}).click()
  const row = page.getByRole('row').filter({ has: page.getByText('Saha operatörü',{exact:true}) })
  const actor = await (await page.request.get('/api/v1/session')).json()
  const siteQuery = '?' + new URLSearchParams({site_id:actor.site_id})
  const original = await (await page.request.get('/api/v1/admin/access' + siteQuery)).json()
  const grant = original.items.find((entry:{subject:string}) => entry.subject === 'operator')
  expect(grant.equipment).toBeNull()
  await row.getByRole('button',{name:'Yetkileri düzenle'}).click()
  await page.getByLabel('Tüm ekipman',{exact:true}).uncheck()
  await page.getByLabel('Türbin 1',{exact:true}).check()
  await page.getByRole('button',{name:'Yetkileri kaydet'}).click()
  await expect(page.getByText('Kullanıcı yetkileri kaydedildi.',{exact:true})).toBeVisible()
  const user = await browser.newContext({baseURL:process.env.YONT_IO_E2E_URL || 'http://127.0.0.1:8000'})
  try {
    const operator = await user.newPage()
    await signIn(operator,'operator',operatorPassword!)
    await expect(operator.getByLabel('Ekipman',{exact:true})).toHaveValue('turbine-1')
    const allowed = await operator.request.get('/api/v1/assets/turbine-1' + siteQuery)
    expect(allowed.status()).toBe(200)
    const denied = await operator.request.get('/api/v1/assets/generator-1' + siteQuery)
    expect(denied.status()).toBe(403)
    await expect(operator.getByLabel('Ekipman',{exact:true}).locator('option')).toHaveCount(1)
  } finally {
    await user.close()
    const restored = await page.request.patch('/api/v1/admin/access/users/operator',{data:{
      site_id:actor.site_id, roles:grant.roles,equipment_ids:grant.equipment,active:grant.active,
    }})
    expect(restored.ok()).toBe(true)
  }
})

test('published Python artifact queues a scoped job and withdraws it', async ({ page }) => {
  const pythonMode = process.env.YONT_IO_E2E_PYTHON
  test.skip(!engineerPassword || !pythonMode,'Requires synthetic artifact jobs and YONT_IO_E2E_PYTHON=queued or run.')
  test.setTimeout(120_000)
  const title = 'Python işi ' + randomUUID().slice(0,8)
  await signIn(page,'engineer',engineerPassword!)
  await (await menuLink(page,'Artifacts')).click()
  await page.getByRole('button',{name:'Yeni taslak'}).click()
  await page.getByLabel('Paket adı').fill(title)
  await page.getByLabel('Sürüm',{exact:true}).fill('1.0.0')
  await page.getByLabel('HTML içeriği').fill('<h1>Sentetik bakım özeti</h1>')
  await page.getByLabel('Python işlevi (isteğe bağlı)').fill('def run(payload):\n    return {"sample_count": len(payload["samples"])}\n')
  await page.getByLabel('Jeneratör 1',{exact:true}).check()
  await page.getByRole('button',{name:'Taslağı kaydet'}).click()
  const row = page.getByRole('row').filter({hasText:title})
  await expect(row).toContainText('Python işlevi')
  await expect(row.getByRole('button',{name:'Python işleri'})).toHaveCount(0)
  await row.getByRole('button',{name:'Yayını incele'}).click()
  await page.getByRole('button',{name:'Yayını onayla'}).click()
  await row.getByRole('button',{name:'Python işleri'}).click()
  const panel = page.getByRole('region',{name:'Python işleri',exact:true})
  await panel.getByRole('combobox',{name:'Ölçüm',exact:true}).selectOption('bearing_temperature',{timeout:7000})
  await panel.getByLabel('Kayıt sınırı').fill('12')
  await panel.getByRole('button',{name:'Python işini sıraya al'}).click()
  await expect(panel.getByLabel('İş kimliği')).toHaveValue(/^[0-9a-f-]{36}$/)
  const id = await panel.getByLabel('İş kimliği').inputValue()
  if (pythonMode === 'run') {
    await expect(page.getByRole('region',{name:'Python iş sonucu'})).toContainText('"sample_count": 12',{timeout:80000})
    await screenshot(page,'artifact-python')
  } else await expect(panel.getByText(/Sırada|Çalışıyor|Tamamlandı/)).toBeVisible()
  await row.getByRole('button',{name:'Geri çekmeyi incele'}).click()
  await page.getByRole('button',{name:'Geri çek',exact:true}).click()
  await expect(row).toContainText('Geri çekildi')
  const blocked = await page.request.get('/api/v1/artifact-jobs/' + id)
  expect(blocked.status()).toBe(410)
})

test('real AI evidence search filters documents by equipment and role', async ({ page, browser }) => {
  test.skip(!engineerPassword || !operatorPassword || process.env.YONT_IO_E2E_AI !== '1',
    'Requires the local embedding service and a pgvector pilot.')
  test.setTimeout(120_000)
  const suffix = randomUUID().slice(0,8)
  const subject = 'Yatak titreşim sentetik kanıt ' + suffix
  const evidence = page.getByRole('region',{name:'Yetkili AI kanıt araması',exact:true})
  await signIn(page,'engineer',engineerPassword!)
  await openAlarmDetails(page)
  for (const tag of ['ortak','FDE']) {
    await evidence.getByRole('button',{name:'Kanıt belgesi ekle'}).click()
    await evidence.getByLabel('Belge başlığı').fill(subject + ' · ' + tag)
    await evidence.getByLabel('Bakım belgesi metni').fill(subject + ' jeneratör yatağı sıcaklığı, titreşim, bakım kontrolü ve sentetik inceleme notu ' + tag)
    if (tag === 'FDE') await evidence.getByRole('checkbox',{name:'fde',exact:true}).check()
    await evidence.getByRole('button',{name:'Kanıt belgesini kaydet'}).click()
    await expect(evidence.getByText(/Kanıt belgesi kaydedildi/)).toBeVisible({timeout:40000})
  }
  await evidence.getByLabel('Sorgu',{exact:true}).fill(subject)
  await evidence.getByRole('button',{name:'Gönder',exact:true}).click()
  await expect(evidence.getByText(subject + ' · FDE',{exact:false})).toBeVisible({timeout:40000})
  const operator = await browser.newContext({baseURL:process.env.YONT_IO_E2E_URL || 'http://127.0.0.1:8000'})
  try {
    const reader = await operator.newPage()
    await signIn(reader,'operator',operatorPassword!)
    await openAlarmDetails(reader)
    const panel = reader.getByRole('region',{name:'Yetkili AI kanıt araması',exact:true})
    await panel.getByLabel('Sorgu',{exact:true}).fill(subject)
    await panel.getByRole('button',{name:'Gönder',exact:true}).click()
    await expect(panel.getByText(subject + ' · ortak',{exact:false})).toBeVisible({timeout:40000})
    await expect(panel.getByText(subject + ' · FDE',{exact:false})).toHaveCount(0)
  } finally { await operator.close() }
})

test('site notification inbox and synthetic mail queue are reachable from the portal', async ({ page }) => {
  test.skip(!engineerPassword || process.env.YONT_IO_E2E_MAIL !== '1',
    'Requires a site-scoped pilot with an isolated .test mailbox.')
  await signIn(page,'engineer',engineerPassword!)
  const bell = page.getByRole('button',{name:'Bildirimler',exact:true})
  await bell.click()
  const inbox = page.getByRole('region',{name:'Bildirim kutusu'})
  await expect(inbox.getByRole('link').first()).toBeVisible()
  await inbox.getByRole('link').first().click()
  await expect(page.getByRole('heading',{name:'Events',level:1,exact:true})).toBeVisible()
  await expect(inbox).toHaveCount(0)
  await (await menuLink(page,'Yönetim')).click()
  await page.getByRole('link',{name:'Portal',exact:true}).click()
  const mail = page.getByRole('region',{name:'Posta bildirimleri'})
  await mail.getByLabel('Bildirim alıcısı').fill('watch@yont-io.test')
  await mail.getByRole('checkbox',{name:'Posta gönderimi etkin',exact:true}).check()
  await mail.getByRole('button',{name:'Posta ayarlarını kaydet'}).click()
  await expect(mail.getByText(/Posta ayarları kaydedildi/)).toBeVisible()
  await mail.getByRole('button',{name:'Test iletisi sıraya al'}).click()
  await expect(mail.getByText(/Test iletisi sıraya alındı/)).toBeVisible()
  await screenshot(page,'mail')
})

test('administrator scopes a source connector and preserves scope on an active-only save', async ({ page }) => {
  test.skip(!engineerPassword || process.env.YONT_IO_E2E_SOURCE_SCOPE !== '1', 'Requires an isolated pilot with source equipment grants.')
  await signIn(page,'engineer',engineerPassword!)
  const actor = await (await page.request.get('/api/v1/session')).json()
  const accessPath = '/api/v1/admin/access?site_id=' + encodeURIComponent(actor.site_id)
  const sources = async () => (await (await page.request.get(accessPath)).json()).sources
  const original = (await sources()).find((item:{source_id:string}) => item.source_id === 'pg-report')
  expect(original).toHaveProperty('equipment_ids')
  expect(original.equipment_ids === null || Array.isArray(original.equipment_ids)).toBe(true)
  const target = original.equipment_ids?.includes('turbine-1') ? 'generator-1' : 'turbine-1'
  const catalog = (await (await page.request.get('/api/v1/assets?site_id=' + encodeURIComponent(actor.site_id))).json()).assets as {id:string;name:string;kind:string}[]
  const sourcePath = '/api/v1/admin/access/sources/' + encodeURIComponent(original.source_id)
  await (await menuLink(page,'Yönetim')).click()
  await page.getByRole('link',{name:'Erişim',exact:true}).click()
  const connector = page.getByRole('region',{name:'Bağlayıcı sertifikaları'}).getByRole('row').filter({has:page.getByText('pg-report',{exact:true})})
  const change = connector.getByRole('button',{name:'Durumu düzenle'})
  const save = page.getByRole('button',{name:'Durumu kaydet',exact:true})
  const acknowledgement = page.getByText('Bağlayıcı yetkisi kaydedildi.',{exact:true})
  try {
    await change.click()
    await page.getByRole('checkbox',{name:'Bağlayıcı için tüm ekipman',exact:true}).uncheck()
    for (const asset of catalog.filter(item => item.kind !== 'site')) {
      await page.getByRole('checkbox',{name:asset.name,exact:true}).setChecked(asset.id === target)
    }
    await save.click()
    await expect(acknowledgement).toBeVisible()
    const selected = (await sources()).find((item:{source_id:string}) => item.source_id === 'pg-report')
    expect(selected.equipment_ids).toEqual([target])
    await change.click()
    await page.getByRole('checkbox',{name:'Bağlayıcı etkin',exact:true}).setChecked(!original.active)
    const request = page.waitForRequest(req => req.method() === 'PATCH' && req.url().endsWith(sourcePath))
    await save.click()
    expect((await request).postDataJSON()).not.toHaveProperty('equipment_ids')
    await expect(acknowledgement).toBeVisible()
    const disabled = (await sources()).find((item:{source_id:string}) => item.source_id === 'pg-report')
    expect(disabled.equipment_ids).toEqual([target])
    expect(disabled.active).toBe(!original.active)
    await change.click()
    await page.getByRole('checkbox',{name:'Bağlayıcı için tüm ekipman',exact:true}).check()
    await save.click()
    await expect(acknowledgement).toBeVisible()
    const all = (await sources()).find((item:{source_id:string}) => item.source_id === 'pg-report')
    expect(all.equipment_ids.slice().sort()).toEqual(catalog.filter(item => item.kind !== 'site').map(item => item.id).sort())
  } finally {
    const restored = await page.request.patch(sourcePath,{data:{
      site_id:actor.site_id,active:original.active,equipment_ids:original.equipment_ids,
    }})
    expect(restored.ok()).toBe(true)
  }
  const restored = (await sources()).find((item:{source_id:string}) => item.source_id === 'pg-report')
  expect(restored.equipment_ids).toEqual(original.equipment_ids)
  expect(restored.active).toBe(original.active)
  await recordEvidence('source-grant-admin',{
    site:actor.site_id,source_id:'pg-report',scoped_to:[target],active_only_save_preserved_scope:true,
    active_toggle_verified:true, restored_equipment:restored.equipment_ids,
  })
})

test('System shows four unavailable monitoring targets and still enforces site scope', async ({ page }) => {
  test.skip(!engineerPassword || process.env.YONT_IO_E2E_SYSTEM_UNCONFIGURED !== '1',
    'Requires an isolated site with no Prometheus URL configured.')
  const clientErrors = errors(page)
  await signIn(page,'engineer',engineerPassword!)
  const actor = await (await page.request.get('/api/v1/session')).json()
  const wrongSite = actor.site_id === 'hes-a' ? 'hes-b' : 'hes-a'
  await (await menuLink(page,'Yönetim')).click()
  await page.getByRole('link',{name:'Sistem',exact:true}).click()
  const topology = page.getByRole('region',{name:'Tesis izleme',exact:true})
  await expect(topology.getByRole('cell',{name:'İzlenemiyor',exact:true})).toHaveCount(4)
  const own = await (await page.request.get('/api/v1/admin/system?site_id=' + actor.site_id)).json()
  expect(own.topology).toHaveLength(4)
  expect(own.topology.every((row:{reading:unknown;observed_at:unknown}) => row.reading === null && row.observed_at === null)).toBe(true)
  const other = await page.request.get('/api/v1/admin/system?site_id=' + wrongSite)
  expect(other.status()).toBe(403)
  expect(clientErrors).toEqual([])
  await recordEvidence('system-unavailable',{
    site:actor.site_id,targets:own.topology,outside_site_http:other.status(),
  })
})
