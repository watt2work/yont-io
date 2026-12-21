import { randomUUID } from 'node:crypto'
import { mkdir } from 'node:fs/promises'
import { expect, test, type Locator, type Page } from '@playwright/test'
import { strToU8, zipSync } from 'fflate'
import { fulfillment, average, percent } from '../src/feedback/metrics'
import { states } from '../src/feedback/lifecycle'
import type { Entry } from '../src/feedback/model'
import { useTurkish } from './shared-facilities'

const now = Date.UTC(2026, 10, 30, 12),
  day = 86400000
const stamp = (days: number) => new Date(now + days * day).toISOString()
test('fulfilment uses event dates, carries opening WIP, and counts each delivery once', () => {
  const item = (id: string, events: [number, string][]): Entry =>
    ({
      id,
      site_id: 'a',
      created_at: stamp(events[0][0]),
      target_hours: 72,
      events: events.map(([d, s]) => ({
        at: stamp(d),
        kind: s === 'question' ? 'question' : 'status',
        status: s === 'question' ? null : s,
      })),
    }) as Entry
  const rows = [
    item('one', [
      [-40, 'open'],
      [-35, 'accepted'],
      [-7, 'in_progress'],
      [-5, 'tested'],
      [-4, 'released'],
      [-3, 'closed'],
      [-2, 'in_progress'],
    ]),
    item('two', [
      [-4, 'open'],
      [-3.75, 'question'],
      [-3, 'in_progress'],
      [-2, 'tested'],
      [-1, 'released'],
      [0, 'closed'],
    ]),
    item('backlog', [
      [-44, 'open'],
      [-30, 'in_progress'],
    ]),
  ]
  const seven = fulfillment(rows, 7, now)
  expect(seven.total.arrivals).toBe(1)
  expect(seven.total.delivered).toBe(2)
  expect(average(seven.total, 'lead')).toBe(19.5 * 24)
  expect(average(seven.total, 'cycle')).toBe(2.5 * 24)
  expect(average(seven.total, 'response')).toBe(6)
  expect(average(seven.total, 'deploy')).toBe(24)
  expect(percent(seven.total.within, seven.total.delivered)).toBe(50)
  expect(percent(seven.total.reopenedIds.size, seven.total.eligible.size)).toBe(50)
  expect(seven.bins[0].flow[states.indexOf('in_progress')]).toBe(2)
  expect(seven.total.flow[states.indexOf('in_progress')]).toBe(2)
  expect(fulfillment(rows, 30, now).total.arrivals).toBe(1)
  expect(fulfillment(rows, 90, now).total.arrivals).toBe(3)
  expect(fulfillment(rows, 'all', now).total.arrivals).toBe(3)
})

async function login(page: Page, role: 'operator' | 'engineer') {
  const password =
    role === 'operator' ? process.env.YONT_IO_PILOT_PASSWORD : process.env.YONT_IO_ENGINEER_PASSWORD
  test.skip(!password || process.env.YONT_IO_E2E_WRITE !== '1', 'Requires an isolated writable pilot.')
  await page.goto('/')
  await useTurkish(page)
  await page.getByLabel('Kullanıcı adı').fill(role)
  await page.getByLabel('Parola', { exact: true }).fill(password!)
  await page.getByRole('button', { name: 'Giriş yap', exact: true }).click()
  await expect(page.getByRole('button', { name: /Kullanıcı menüsü/ })).toBeVisible()
}
async function capture(page: Page, name: string) {
  const dir = process.env.YONT_IO_E2E_CAPTURE
  if (dir) {
    await mkdir(dir, { recursive: true })
    await page.screenshot({ path: dir + '/' + name + '.png', animations: 'disabled' })
  }
}
const image = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a5wAAAABJRU5ErkJggg=='

test('Plants directory, Map fullscreen and Vision kiosk open feedback for the originating module', async ({ page }) => {
  const password = process.env.YONT_IO_PILOT_PASSWORD
  test.skip(!password, 'Requires an operator account on a running pilot.')
  const auth = await page.request.post('/api/v1/session/login', { data: { username: 'operator', password } })
  expect(auth.ok()).toBeTruthy()
  const session = await (await page.request.get('/api/v1/session')).json()
  const site = session.sites[0]
  expect(typeof site).toBe('string')
  await page.goto('/')
  await useTurkish(page)

  async function openFrom(surface: Locator, module: string, scoped = false) {
    await surface.getByRole('button', { name: 'Geri bildirim yaz', exact: true }).click()
    const composer = page.getByRole('dialog', { name: 'Yeni geri bildirim' })
    await expect(composer).toBeVisible()
    await expect(composer.getByRole('combobox', { name: 'Modül', exact: true })).toHaveValue(module)
    const target = new URL(page.url())
    expect(target.pathname).toBe('/feedback')
    expect(target.searchParams.get('from')).toBe(module)
    if (scoped) expect(target.searchParams.get('site')).toBe(site)
    await page.keyboard.press('Escape')
    await expect(composer).toBeVisible()
    await composer.getByRole('button', { name: 'İptal', exact: true }).click()
    await expect(composer).not.toBeVisible()
  }

  await page.goto('/?fleet=plants')
  await openFrom(page.getByRole('dialog', { name: 'Plants', exact: true }), 'plants')

  await page.goto('/map?site=' + encodeURIComponent(site))
  await page.getByRole('button', { name: 'Kiosk modu', exact: true }).click()
  await openFrom(page.locator('.fleet-kiosk'), 'map', true)

  await page.goto('/vision?mode=new&site=' + encodeURIComponent(site))
  await page.getByRole('button', { name: 'Önizleme', exact: true }).click()
  await openFrom(page.locator('dialog.vd-kiosk'), 'vision', true)
})

test('portal composer preserves pasted images, ZIP and text through refresh, cancel and submission', async ({
  page,
}) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => {
    if (m.type() === 'error' && !/status of 401/.test(m.text())) errors.push(m.text())
  })
  await login(page, 'operator')
  await page.goto('/dataport?site=hes-a')
  await page.getByRole('button', { name: 'Geri bildirim yaz', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Yeni geri bildirim' }),
    title = 'Grafikte enerji birimi ' + randomUUID().slice(0, 6)
  await expect(page).toHaveURL(/\/feedback\?/)
  await expect(dialog.getByRole('combobox', { name: 'Modül', exact: true })).toHaveValue('dataport')
  await dialog.getByLabel('Başlık', { exact: true }).fill(title)
  await dialog.getByLabel('Açıklama').fill('Üretim trendinin dikey ekseninde MW birimi görünmüyor.')
  await dialog.getByLabel('Açıklama').evaluate((input, png) => {
    const file = new File([Uint8Array.from(atob(png), (c) => c.charCodeAt(0))], 'grafik.png', {
      type: 'image/png',
    })
    const data = new DataTransfer()
    data.items.add(file)
    input.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: data }))
  }, image)
  const zip = Buffer.from(zipSync({ 'notlar.txt': strToU8('Birim örneği') }))
  await dialog
    .locator('input[type=file]')
    .setInputFiles({ name: 'ornek.zip', mimeType: 'application/zip', buffer: zip })
  await expect(dialog.getByText('ornek.zip', { exact: true })).toBeVisible()
  await page.keyboard.press('Escape')
  await page.mouse.click(2, 2)
  await expect(dialog).toBeVisible()
  await page.goBack({ waitUntil: 'commit' })
  await expect(dialog).toBeVisible()
  await page.reload()
  await expect(dialog.getByLabel('Başlık', { exact: true })).toHaveValue(title)
  await expect(dialog.getByText('grafik.png', { exact: true })).toBeVisible()
  await expect(dialog.getByText('ornek.zip', { exact: true })).toBeVisible()
  await capture(page, 'feedback-taslak')
  await dialog.getByRole('button', { name: 'İptal', exact: true }).click()
  await expect(dialog).toHaveCount(0)
  await page.getByRole('button', { name: 'Yeni geri bildirim', exact: true }).click()
  await expect(dialog.getByLabel('Başlık', { exact: true })).toHaveValue(title)
  await dialog.getByRole('button', { name: 'Geri bildirim gönder' }).click()
  await expect(dialog.getByRole('status')).toHaveText('Geri bildirim kaydedildi.')
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: 'Kapat', exact: true }).click()
  const row = page.getByRole('row').filter({ hasText: title })
  await expect(row).toBeVisible()
  await expect(row.getByRole('button', { name: 'Düzenle' })).toBeEnabled()
  await expect(row.getByRole('button', { name: 'Alarma yönlendir' })).toBeDisabled()
  await row.getByRole('button', { name: title }).click()
  await expect(page.getByRole('link', { name: 'ornek.zip' })).toBeVisible()
  const download = await page.request.get(
    (await page.getByRole('link', { name: 'ornek.zip' }).getAttribute('href'))!,
  )
  expect(await download.body()).toEqual(zip)
  await page.getByRole('dialog').getByRole('button', { name: 'Kapat', exact: true }).click()
  await row.getByRole('button', { name: 'Düzenle' }).click()
  await page
    .getByRole('dialog')
    .getByLabel('Başlık', { exact: true })
    .fill(title + ' (MW)')
  await page.getByRole('button', { name: 'Değişiklikleri kaydet' }).click()
  await expect(page.getByRole('dialog').getByRole('status')).toHaveText('Geri bildirim kaydedildi.')
  await page.getByRole('dialog').getByRole('button', { name: 'Kapat', exact: true }).click()
  await page.getByRole('button', { name: 'Kanban', exact: true }).click()
  await expect(page.locator('.fb-lane').first()).toContainText(title + ' (MW)')
  await expect(page.getByRole('heading', { name: 'Kategoriye göre' })).toBeVisible()
  await page.getByRole('button', { name: 'Metrikler', exact: true }).click()
  await expect(page.locator('.fb-kpis article')).toHaveCount(8)
  await expect(page.locator('.fb-times')).toHaveCount(4)
  for (const p of ['7 gün', '90 gün', 'Tümü', '30 gün']) {
    await page.getByRole('button', { name: p, exact: true }).click()
    await expect(page.getByRole('button', { name: p, exact: true })).toHaveAttribute('aria-pressed', 'true')
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.getByRole('heading', { name: 'Modüle göre' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await capture(page, 'feedback-mobil')
  await page.getByRole('button', { name: 'Yeni geri bildirim', exact: true }).click()
  await page.getByRole('button', { name: 'Son gönderinin metnini kullan' }).click()
  await expect(dialog.getByLabel('Başlık', { exact: true })).toHaveValue(title)
  await dialog.getByRole('button', { name: 'İptal' }).click()
  await page.getByRole('button', { name: 'Liste', exact: true }).click()
  await row.getByRole('button', { name: 'Sil', exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Sil', exact: true }).click()
  await expect(row).toHaveCount(0)
  expect(await page.title()).toContain('yont.io')
  expect(await page.locator('vite-error-overlay').count()).toBe(0)
  expect(errors).toEqual([])
})

test('administrator asks the owner, routes an alarm, and sees the owner reply in the record', async ({
  page,
  browser,
  baseURL,
}) => {
  await login(page, 'engineer')
  const owner = await browser.newPage({ baseURL })
  try {
    await login(owner, 'operator')
    const sent = await owner.request.post('/api/v1/feedback', {
      data: {
        site_id: 'hes-a',
        equipment_id: 'generator-1',
        module: 'events',
        kind: 'bug',
        title: 'Alarm bildirimi ' + randomUUID().slice(0, 6),
        description: 'Bildirimin hangi ekipmana ait olduğunu gösterebilir miyiz?',
      },
    })
    expect(sent.ok()).toBeTruthy()
    const item = await sent.json()
    await page.goto('/feedback?site=hes-a')
    const row = page.locator('tr[data-feedback="' + item.id + '"]')
    await row.getByRole('button', { name: 'Talep sahibine sor' }).click()
    await page.getByRole('textbox', { name: 'Sorunuz' }).fill('Hangi ekipmanın bildirimini aldınız?')
    await page.getByRole('button', { name: 'Soruyu gönder' }).click()
    await expect(page.getByRole('dialog').getByText('Soru talep sahibine iletildi.')).toBeVisible()
    await page.getByRole('dialog').getByRole('button', { name: 'Kapat', exact: true }).click()
    const alarms = await (
      await page.request.get('/api/v1/events?site_id=hes-a&equipment_id=generator-1')
    ).json()
    expect(alarms.events.length).toBeGreaterThan(0)
    await row.getByRole('button', { name: 'Alarma yönlendir' }).click()
    await page
      .getByRole('dialog')
      .getByRole('combobox', { name: 'Alarm', exact: true })
      .selectOption(alarms.events[0].alarm_id)
    await page.getByRole('dialog').getByRole('button', { name: 'Kaydet', exact: true }).click()
    await expect(page.getByRole('link', { name: 'Bağlı alarmı aç' })).toHaveAttribute(
      'href',
      new RegExp(alarms.events[0].alarm_id),
    )
    await page.getByRole('dialog').getByRole('button', { name: 'Kapat', exact: true }).click()
    await owner.goto('/feedback?site=hes-a')
    await owner.getByRole('button', { name: 'Bildirimler', exact: true }).click()
    await owner.getByRole('link', { name: new RegExp(item.title) }).click()
    await owner.getByRole('textbox', { name: 'Yanıtınız' }).fill('Jeneratör 1.')
    await owner.getByRole('button', { name: 'Yanıtı gönder' }).click()
    await expect(owner.getByRole('dialog').getByText('Jeneratör 1.', { exact: true })).toBeVisible()
    await row.getByRole('button', { name: item.title, exact: true }).click()
    await expect(page.getByRole('dialog').getByText('Jeneratör 1.', { exact: true })).toBeVisible()
    await page.getByRole('dialog').getByRole('button', { name: 'Kapat', exact: true }).click()
    await row.getByRole('link', { name: 'Geliştirme sekmesini aç' }).click()
    await expect(page).toHaveURL(new RegExp('/admin/development.*' + item.id))
    await expect(page.getByText('Henüz FDE çalışması yok.')).toBeVisible()
  } finally {
    await owner.close()
  }
})

test('row FDE starts a local model run and reconciles actual tokens with the feedback cost', async ({
  page,
}) => {
  test.skip(
    process.env.YONT_IO_FEEDBACK_MODEL_E2E !== '1',
    'Requires configured local code inference on the isolated pilot.',
  )
  test.setTimeout(210000)
  await login(page, 'engineer')
  await page.goto('/admin/development?site=hes-a')
  await page.getByLabel('Giriş fiyatı / 1M token').fill('2')
  await page.getByLabel('Çıkış fiyatı / 1M token').fill('8')
  await page
    .getByLabel('Prompt şablonu')
    .fill('You maintain yont.io. Use the reported steps and expected result. Keep the plan and code concise.')
  await page.getByRole('button', { name: 'Ayarları kaydet', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Ayarlar kaydedildi.' })).toBeVisible()
  const sent = await page.request.post('/api/v1/feedback', {
    data: {
      site_id: 'hes-a',
      module: 'trend',
      kind: 'bug',
      title: 'Show MW on the power axis ' + randomUUID().slice(0, 5),
      description:
        'Write a TypeScript function formatPower(mw: number) that returns the number followed by a space and MW. For example formatPower(12) must return "12 MW". Include this acceptance test.',
    },
  })
  const item = await sent.json()
  await page.goto('/feedback?site=hes-a')
  await page
    .locator('tr[data-feedback="' + item.id + '"]')
    .getByRole('button', { name: /FDE çalışmasını başlat/ })
    .click()
  await expect(page).toHaveURL(new RegExp('/admin/development.*' + item.id))
  const outcome = page.locator('.fb-run header strong').first()
  await expect(outcome).toHaveText(/^(Tamamlandı|Başarısız)$/, {
    timeout: 170000,
  })
  await expect(outcome).toHaveText('Tamamlandı')
  const result = await (await page.request.get('/api/v1/feedback/' + item.id + '/runs')).json()
  const run = result.items[0]
  expect(run.plan.length).toBeGreaterThan(10)
  expect(run.code).toContain('formatPower')
  expect(run.usage.map((u: { stage: string }) => u.stage)).toEqual(['plan', 'code'])
  const cost = run.usage.reduce(
    (v: number, u: { input_tokens: number; output_tokens: number }) =>
      v + (u.input_tokens * 2 + u.output_tokens * 8) / 1e6,
    0,
  )
  expect(Number(run.cost)).toBeCloseTo(cost, 10)
  await page.getByRole('link', { name: 'Geri bildirime dön' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Kapat', exact: true }).click()
  const row = page.locator('tr[data-feedback="' + item.id + '"]')
  await expect(row.locator('.fb-cost')).toContainText('USD')
  console.log(
    'Model usage verified',
    JSON.stringify({ model: run.model_id, usage: run.usage, cost: run.cost, currency: run.currency }),
  )
})
