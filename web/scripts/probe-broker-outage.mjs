/** Observe both facilities in Admin and follow the selected broker's outage and queue recovery. */
import { appendFile, mkdir, rename, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium, expect } from '@playwright/test'

const [cutAt, directory, isolatedSite = process.env.YONT_IO_BROKER_CUT_SITE || 'hes-b', firstSlot = 'a'] = process.argv.slice(2)
const sites = ['hes-a', 'hes-b']
if (![...sites, 'both'].includes(isolatedSite)) throw Error('Select hes-a, hes-b or both.')
if (!['a', 'b'].includes(firstSlot)) throw Error('Select a or b as the first broker to restore.')
const slot = isolatedSite.slice(-1)
const end = Date.parse(cutAt) + 1800_000
const baseURL = process.env.YONT_IO_E2E_URL || 'http://127.0.0.1:18579'
const password = process.env.YONT_IO_ENGINEER_PASSWORD
if (!Number.isFinite(end) || !directory || !password)
  throw Error('Supply cutoff UTC, output directory and engineer password.')
await mkdir(directory, { recursive: true })
const browser = await chromium.launch({ executablePath: process.env.YONT_IO_CHROME_PATH || undefined })
const context = await browser.newContext({
  baseURL,
  locale: 'tr-TR',
  viewport: { width: 1440, height: 1000 },
})
const page = await context.newPage()
const log = (value) =>
  appendFile(
    join(directory, 'admin.jsonl'),
    JSON.stringify({ at: new Date().toISOString(), ...value }) + '\n'
  )
const capture = (name) => page.screenshot({ path: join(directory, name + '.png'), animations: 'disabled' })

async function openOverview() {
  const landing = await page.goto('/admin', { waitUntil: 'networkidle', timeout: 12000 })
  if (!landing?.ok()) throw Error('Admin HTTP ' + landing?.status())
  if ((await page.locator('html').getAttribute('lang')) === 'en') {
    await page.getByRole('switch', { name: 'Turkish interface' }).click({ timeout: 5000 })
  }
  const login = page.getByLabel('Kullanıcı adı')
  if (await login.isVisible()) {
    await login.fill('engineer')
    await page.getByLabel('Parola', { exact: true }).fill(password)
    await page.getByRole('button', { name: 'Giriş yap' }).click()
  }
  await page.getByRole('table', { name: 'Tesislerin durumu' }).waitFor({ timeout: 10000 })
}

async function readOverview() {
  const refresh = page.getByRole('button', { name: 'Yenile', exact: true })
  if (!(await refresh.isVisible())) await openOverview()
  const replies = sites.map((id) =>
    page.waitForResponse((r) => new URL(r.url()).pathname === '/sites/' + id + '/api/v1/admin/system', {
      timeout: 10000,
    })
  )
  const results = await Promise.all([...replies, refresh.click({ timeout: 5000 })])
  const rows = {}
  for (const [i, id] of sites.entries()) {
    const response = results[i]
    if (!response.ok()) throw Error(id + ' admin HTTP ' + response.status())
    const body = await response.json()
    expect(body.site_id).toBe(id)
    const broker = body.topology.find((r) => r.target === 'MQTT bağlantısı')
    const queues = body.topology.filter((r) => r.target.startsWith('Bekleyen ölçümler · '))
    expect(queues.map((r) => r.target).sort()).toEqual([
      'Bekleyen ölçümler · opcua-report',
      'Bekleyen ölçümler · pg-report',
    ])
    for (const r of [broker, ...queues]) {
      expect(Number.isSafeInteger(r.reading) && r.reading >= 0).toBe(true)
      expect(Math.abs(Date.now() - Date.parse(r.observed_at))).toBeLessThan(30000)
    }
    expect([0, 1]).toContain(broker.reading)
    expect(broker.status).toBe(broker.reading === 1 ? 'Güncel' : 'Erişilemiyor')
    expect(queues.every((r) => r.status === 'Güncel' && r.observed_at === queues[0].observed_at)).toBe(true)
    const total = queues.reduce((sum, q) => sum + q.reading, 0)
    const row = page.locator('.health-table tr[data-module-site="' + id + '"]')
    const connection = row.locator('[data-state]')
    const pending = row.getByRole('cell').nth(2).locator('span').last()
    await expect(connection).toHaveText(broker.reading ? 'Erişilebilir' : 'Erişilemiyor')
    await expect(pending).toHaveText(total.toLocaleString('tr-TR'))
    rows[id] = {
      connection: await connection.innerText(),
      pending: total,
      broker_at: broker.observed_at,
      queue_at: queues[0].observed_at,
      sources: Object.fromEntries(queues.map((q) => [q.target.split(' · ')[1], q.reading])),
    }
  }
  return rows
}

async function observeSingle() {
  let offline = false,
    nearEnd = false,
    connected = false,
    drained = false
  while (Date.now() < end + 15 * 60_000 && !drained) {
    try {
      const rows = await readOverview()
      await log({ stage: 'view', sites: rows })
      const isolated = rows[isolatedSite]
      if (isolated.connection === 'Erişilemiyor' && isolated.pending > 0) {
        if (!offline) await capture(slot + '-erisim-kesildi')
        offline = true
        if (!nearEnd && Date.now() >= end - 25000) {
          await capture(slot + '-kesinti-sonu')
          nearEnd = true
        }
      }
      if (offline && isolated.connection === 'Erişilebilir' && Date.parse(isolated.broker_at) >= end) {
        if (!connected) await capture(slot + '-geri-baglandi')
        connected = true
        if (isolated.pending === 0 && Date.parse(isolated.queue_at) >= end) {
          await capture(slot + '-kuyruk-sifir')
          await log({ stage: 'zero', sites: rows })
          drained = true
        }
      }
    } catch (error) {
      await log({ stage: 'observer_error', error: error.message.split('\n')[0] })
    }
    if (!drained) await delay(Date.now() >= end - 45000 ? 2000 : 22000)
  }
  if (!drained) throw Error('No post-reconnection zero was seen before the observation deadline.')
}

async function observeBoth() {
  const secondSlot = firstSlot === 'a' ? 'b' : 'a'
  let ready = false, cut = 0, late = false, firstResumed = false, firstDrained = false, secondResumed = false
  const saveGate = async (name, sites) => {
    const view = { at: new Date().toISOString(), sites }
    await capture(name)
    const file = join(directory, name + '.json')
    await writeFile(file + '.part', JSON.stringify(view) + '\n')
    await rename(file + '.part', file)
  }
  while (Date.now() < end + 15 * 60_000) {
    try {
      const rows = await readOverview()
      const first = rows['hes-' + firstSlot]
      const second = rows['hes-' + secondSlot]
      const firstUp = first.connection === 'Erişilebilir'
      const secondUp = second.connection === 'Erişilebilir'
      await log({ stage: 'view', sites: rows })
      if (!ready && firstUp && secondUp && first.pending === 0 && second.pending === 0) {
        await saveGate('baseline', rows)
        ready = true
      }
      if (ready && !firstUp && !secondUp && first.pending > 0 && second.pending > 0) {
        if (!cut) {
          cut = Date.now()
          await capture('both-offline')
        }
        if (!late && Date.now() >= cut + 29 * 60_000 + 30_000) {
          await capture('both-offline-late')
          late = true
        }
      }
      if (cut && firstUp && !secondUp && second.pending > 0) {
        if (!firstResumed) await capture(firstSlot + '-reconnected')
        firstResumed = true
        if (!firstDrained && first.pending === 0) {
          await saveGate(firstSlot + '-drained', rows)
          firstDrained = true
        }
      }
      if (firstDrained && firstUp && secondUp) {
        if (!secondResumed) await capture(secondSlot + '-reconnected')
        secondResumed = true
        if (first.pending === 0 && second.pending === 0) {
          await saveGate('both-drained', rows)
          return
        }
      }
    } catch (error) {
      await log({ stage: 'observer_error', error: error.message.split('\n')[0] })
    }
    await delay(!cut || Date.now() > cut + 29 * 60_000 ? 1500 : 12000)
  }
  throw Error('The two brokers did not complete their ordered recovery in Yönetim.')
}

try {
  if (isolatedSite === 'both') await observeBoth()
  else await observeSingle()
} finally {
  await browser.close()
}
