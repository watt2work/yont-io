import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { gesTwinFeed, hasGesTwin } from '../src/plants/solar/gesTwin'
import { fedPlantMW, openingClock, solarClock, twinHour } from '../src/plants/solar/twin/feed'
import { solarTwinEnglish } from '../src/plants/solar/twin/messages'
import { ALARM_KINDS as alarmKinds, alarmLossSeries, CONDITION_RULES, lossUpTo, simulateDay } from '../src/plants/solar/twin/layers/3-calc'
import { plantFor } from '../src/plants/solar/twin/layers/1-equipment'
import { PV_CASE, pvCaseOf } from '../src/plants/solar/twin/pvCases'
import { openingView } from '../src/plants/solar/twin/layers/2-site'

test('the solar twin is offered for plant sizes its model can build', () => {
  expect(hasGesTwin(40)).toBe(true)
  expect(hasGesTwin(1)).toBe(true)
  expect(hasGesTwin(200)).toBe(true)
  expect(hasGesTwin(0.5)).toBe(false)
  expect(hasGesTwin(350)).toBe(false)
  expect(hasGesTwin(null)).toBe(false)
  expect(hasGesTwin(undefined)).toBe(false)
})

test('the solar twin receives the screen values and keeps missing readings empty', () => {
  const at = Date.UTC(2026, 5, 21, 9, 0)
  expect(gesTwinFeed({ poa: 812, ambient: 27, module: 49, pv: 31.5 }, 'monitor', at, 32.5)).toEqual({
    basis: 'monitor', at, longitude: 32.5, poa: 812, ambient: 27, module: 49, powerMW: 31.5,
  })
  expect(gesTwinFeed({}, 'simulate', at, null)).toEqual({
    basis: 'simulate', at, longitude: null, poa: null, ambient: null, module: null, powerMW: null,
  })
})

test('the twin turns the screen time into local solar time at the site', () => {
  // 09:00 UTC at 30° east is 11:00 solar time.
  expect(solarClock(Date.UTC(2026, 5, 21, 9, 0), 30)).toEqual({ date: '2026-06-21', hour: 11 })
  // Late evening UTC east of Greenwich is already the next day.
  expect(solarClock(Date.UTC(2026, 5, 21, 23, 0), 45)).toEqual({ date: '2026-06-22', hour: 2 })
  // The time bar runs from 04:00 to 20:00: night hours stop at its ends.
  expect(twinHour(2)).toBe(4)
  expect(twinHour(22.5)).toBe(20)
  expect(twinHour(11.37)).toBe(11.4)
})

test('the twin reads the fed power only when it is a number', () => {
  const at = Date.UTC(2026, 5, 21, 9, 0)
  expect(fedPlantMW({ basis: 'monitor', at, longitude: null, poa: null, ambient: null, module: null, powerMW: 12.4 })).toBe(12.4)
  expect(fedPlantMW({ basis: 'monitor', at, longitude: null, poa: null, ambient: null, module: null, powerMW: null })).toBeNull()
})

test('every Turkish text of the solar twin has its English', () => {
  for (const kind of alarmKinds) expect(solarTwinEnglish[kind.name], kind.name).toBeTruthy()
})

test('the twin names each finding with the portal case it matches', () => {
  expect(pvCaseOf('string-fault')).toBe('PV-01')
  expect(pvCaseOf('plant-wide-loss')).toBe('PV-03')
  expect(pvCaseOf('inverter-offline')).toBe('PV-04')
  expect(pvCaseOf('curtailment')).toBe('PV-05')
  expect(pvCaseOf('inverter-derating')).toBe('PV-07')
  expect(pvCaseOf('insulation-low')).toBe('PV-08')
  expect(pvCaseOf('comm-loss')).toBe('PV-12')
  expect(pvCaseOf('inverter-fault')).toBe('PV-14')
  // A rule with no case in the portal's library gets none, rather than a near miss.
  expect(pvCaseOf('transformer-hot')).toBeNull()
  for (const rule of CONDITION_RULES) expect(pvCaseOf(rule) ?? 'none').toMatch(/^(PV-\d\d|none)$/)
  for (const code of Object.values(PV_CASE)) expect(code).toMatch(/^PV-(0[1-9]|1[0-5])$/)
})

test('the twin lays itself out by the width it is given, not by the window', () => {
  // Inside the portal the twin sits beside the navigation, so its box is much narrower than the window: its narrow
  // layouts must follow its own width.
  const css = readFileSync(new URL('../src/plants/solar/twin/app/app.css', import.meta.url), 'utf8')
  expect(css).toMatch(/\.ges-twin\s*\{[^}]*container-type:\s*inline-size/)
  expect(css).not.toMatch(/@media\s*\([^)]*width/)
  // Three columns need about a thousand pixels; below that the scene goes on top at full width.
  expect(css).toMatch(/@container\s*\(max-width:\s*1000px\)/)
})

test('the twin opens beside an inverter, above the rows, while the sun is up, and over the site at night', () => {
  expect(openingView('2026-06-21', 11.2)).toBe('field')
  expect(openingView('2026-12-21', 8.5)).toBe('field')
  // Before sunrise and after sunset an eye-level view would be dark: the site from above shows more.
  expect(openingView('2026-12-21', 6)).toBe('site')
  expect(openingView('2026-06-21', 20)).toBe('site')
})

test('when the screen time is night the twin opens on the morning of that day and leaves the screen clock', () => {
  // 00:13 UTC at 32.5° E is 02:23 solar time: dark.
  expect(openingClock(Date.UTC(2026, 11, 11, 0, 13), 32.5)).toEqual({ date: '2026-12-11', hour: 10, follow: false })
  // 09:00 UTC is 11:10 solar time: the sun is up, so the twin follows the screen.
  expect(openingClock(Date.UTC(2026, 5, 21, 9, 0), 32.5)).toEqual({ date: '2026-06-21', hour: 11.2, follow: true })
})

test('an alarm row tells the power it takes now and the energy it has cost so far, not only the capacity behind it', () => {
  const plant = plantFor(40, 'tracker'), date = '2026-06-21'
  const base = simulateDay(plant, date, [], { spread: false })
  const kind = (id: string) => alarmKinds.find((k) => k.id === id)!
  const trip = alarmLossSeries(plant, date, { kind: kind('inverter-trip'), unitId: 'TM03.INV05', from: 9.5, to: 13 }, base)
  expect(trip).not.toBeNull()
  // Before the trip nothing is lost.
  expect(lossUpTo(trip!, base.hours, 9)).toEqual({ nowKw: 0, soFarKwh: 0 })
  // At 11:00 the stopped inverter takes about its AC rating (250 kW), and an hour and a half of it is gone.
  const at11 = lossUpTo(trip!, base.hours, 11)
  expect(at11.nowKw).toBeGreaterThan(150)
  expect(at11.nowKw).toBeLessThanOrEqual(250)
  expect(at11.soFarKwh).toBeGreaterThan(200)
  expect(at11.soFarKwh).toBeLessThanOrEqual(1.5 * 250)
  // After it clears the loss stops growing.
  expect(lossUpTo(trip!, base.hours, 15).nowKw).toBe(0)
  expect(lossUpTo(trip!, base.hours, 15).soFarKwh).toBeCloseTo(lossUpTo(trip!, base.hours, 13).soFarKwh, 6)
  // Tracker alarms do not change the simulated energy yet: no number rather than a false zero.
  expect(alarmLossSeries(plant, date, { kind: kind('tracker-motor'), unitId: 'TM05.INV01.TK07' }, base)).toBeNull()
})
