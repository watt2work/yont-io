import { expect, test } from '@playwright/test'
import { checkAdvance, openSharedModule, saveScreen, sitePanel } from './shared-facilities'

const isolatedSite = process.env.YONT_IO_BROKER_CUT_SITE || 'hes-b'
const liveSite = isolatedSite === 'hes-a' ? 'hes-b' : 'hes-a'
const cutName = isolatedSite.toUpperCase().replace('-', ' ')
const liveName = liveSite.toUpperCase().replace('-', ' ')

test(`Dataport keeps both power feeds and ${liveName} temperature live during the ${cutName} broker outage`, async ({
  page,
}) => {
  const start = Date.parse(process.env.YONT_IO_BROKER_CUT_UTC || '')
  test.skip(
    !Number.isFinite(start) || !process.env.YONT_IO_PILOT_PASSWORD,
    'Requires an active HES broker drill.'
  )
  expect(['hes-a', 'hes-b']).toContain(isolatedSite)
  test.setTimeout(90000)
  const observedFrom = new Date()
  const expectedEnd = start + 30 * 60000
  expect(observedFrom.getTime()).toBeGreaterThan(start)
  await page.goto('/')
  if ((await page.locator('html').getAttribute('lang')) === 'en') {
    await page.getByRole('switch', { name: 'Turkish interface' }).click()
  }
  await openSharedModule(page, 'Dataport')
  const power = await checkAdvance(page, ['hes-a', 'hes-b'])
  await page.getByLabel('Sinyal', { exact: true }).selectOption('bearing_temperature')
  await page.getByRole('button', { name: 'Sorgula' }).click()
  const frozen = sitePanel(page, isolatedSite)
  await expect(frozen.locator('.last-reading strong')).toContainText('°C')
  const frozenBefore = (await frozen.locator('time').getAttribute('datetime'))!
  expect(Date.parse(frozenBefore)).toBeLessThan(start)
  expect(start - Date.parse(frozenBefore)).toBeLessThan(10000)
  await expect(sitePanel(page, liveSite).locator('.last-reading strong')).toContainText('°C')
  const temperature = await checkAdvance(page, [liveSite])
  const frozenAfter = (await frozen.locator('time').getAttribute('datetime'))!
  expect(frozenAfter).toBe(frozenBefore)
  const observedUntil = new Date()
  expect(observedUntil.getTime()).toBeLessThan(expectedEnd)
  await saveScreen(page, 'dataport-broker-kesintisi', {
    observed_from: observedFrom.toISOString(),
    observed_until: observedUntil.toISOString(),
    power,
    temperature: { ...temperature, [isolatedSite]: { before: frozenBefore, after: frozenAfter } },
  })
})
