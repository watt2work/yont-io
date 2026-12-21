import { expect, test } from '@playwright/test'
import { compactYard } from '../src/plants/storage/layers/4-scene/yard'
import { bessTwinFeed, hasBessTwin } from '../src/plants/solar/bessTwin'
import { fedSliders } from '../src/plants/storage/app/feed'

test('the battery twin is offered only for the capacity its model represents', () => {
  expect(hasBessTwin(10, 20)).toBe(true)
  expect(hasBessTwin(5, 10)).toBe(false)
  expect(hasBessTwin(null, null)).toBe(false)
})

test('the battery twin receives the screen values and keeps missing readings empty', () => {
  expect(bessTwinFeed({ battery: -6, soc: 41 }, 'monitor')).toEqual({ basis: 'monitor', powerMW: -6, soc: 41, rackTemp: null })
  expect(bessTwinFeed({ battery: 0, soc: 0, rack: 31 }, 'simulate')).toEqual({ basis: 'simulate', powerMW: 0, soc: 0, rackTemp: 31 })
})

test('the twin turns the fed power into its slider share and leaves missing readings to its scenario', () => {
  expect(fedSliders({ basis: 'monitor', powerMW: -6, soc: 41, rackTemp: 30 }, 10)).toEqual({ power: -0.6, soc: 41, rack: 30 })
  expect(fedSliders({ basis: 'monitor', powerMW: 14, soc: null, rackTemp: null }, 10)).toEqual({ power: 1, soc: null, rack: null })
})

test('compact Plants yards retain their block, converter and transformer positions', () => {
  const yard = compactYard(4, 2)
  expect(yard.spots).toEqual([{x:-18.46, z:-3.5}, {x:-18.46, z:3.5}])
  expect(yard.lines.map(({n, cx, px, zr, f}) => [n, +cx.toFixed(2), +px.toFixed(2), zr, f])).toEqual([
    [1, -6.43, -1.4, -5.75, 1], [2, 6.23, 1, -5.75, 1],
    [3, -6.43, -1.4, 5.75, -1], [4, 6.23, 1, 5.75, -1],
  ])
  expect(compactYard(3, 2).lines).toEqual(yard.lines.slice(0, 3))
})
