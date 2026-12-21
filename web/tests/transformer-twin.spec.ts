import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import type { Asset } from '../src/api'
import type { PlantContext } from '../src/plants/registry'
import { transformerEntry } from '../src/plants/transformer/entry'
import { agingText, band, channels, isTransformerTwin, latest, path, rows, shown, verdict } from '../src/plants/transformer/model'

const plant: Asset = { id: 'demo-ges', name: 'Konya GES', site_id: 'demo-ges', kind: 'site', technology: 'solar', capacity_mw: 40 }
const generator: Asset = { id: 'generator-1', name: 'GES Ünite 1', site_id: 'demo-ges', kind: 'generator', technology: 'solar',
  capacity_mw: 40, signals: ['active_power', 'irradiance'] }
const station: Asset = { id: 'transformer-1', name: 'İstasyon Trafosu 1', site_id: 'demo-ges', kind: 'transformer',
  technology: 'solar', connected_to: 'generator-1', attributes: { rated_kva: 2500, cooling: 'ONAN', lv_voltage: 690 },
  signals: [...channels] }
const context = (asset: Asset): PlantContext =>
  ({ site: 'demo-ges', equipment: asset.id, plant, asset, assets: [plant, generator, station], at: null })

test('a station transformer that sends its twin opens the transformer twin, not the plant it sits in', () => {
  expect(transformerEntry.open(context(station))?.props).toMatchObject({ asset: station, plant, at: null })
  expect(transformerEntry.open(context(generator))).toBeUndefined()
  // Asked first: the solar plant's twin would otherwise open for any equipment of the plant.
  const registry = readFileSync(new URL('../src/plants/registry.ts', import.meta.url), 'utf8')
  expect(registry).toMatch(/plantEntries: PlantEntry\[\] = \[transformerEntry,/)
  // A transformer without the twin's channels is equipment like any other.
  expect(isTransformerTwin({ ...station, signals: ['load_current', 'top_oil_temperature'] })).toBe(false)
  expect(isTransformerTwin(generator)).toBe(false)
})

test('every verdict the twin sends has a meaning, and nothing is read into a missing one', () => {
  expect([0, 1, 2, 3].map(v => verdict(v)?.tone)).toEqual(['ok', 'watch', 'alert', 'alert'])
  expect(verdict(2)?.label).toBe('Soğutma bozuluyor')
  expect(verdict(3)?.label).toBe('Üst yağ sensörü kayıyor')
  expect(verdict(null)).toBeUndefined()
  expect(verdict(7)).toBeUndefined()
})

test('records are joined on their time, and a value the plant did not send stays missing', () => {
  const table = rows({
    top_oil_temperature: [{ at: 2000, value: 41 }, { at: 1000, value: 40 }],
    hot_spot_temperature: [{ at: 1000, value: 55 }, { at: 3000, value: 57 }],
    change_verdict: [{ at: 3000, value: 2 }],
  })
  expect(table.map(r => r.at)).toEqual([1000, 2000, 3000])
  expect(table.map(r => r.values.top_oil_temperature)).toEqual([40, 41, null])
  expect(table.map(r => r.values.hot_spot_temperature)).toEqual([55, null, 57])
  const now = latest(table)
  expect([now.values.top_oil_temperature, now.when.top_oil_temperature]).toEqual([41, 2000])
  expect(now.values.change_verdict).toBe(2)
  expect(latest(table, 1500).values.hot_spot_temperature).toBe(55)
})

test('a gap breaks the line and the hot-spot interval instead of bridging it', () => {
  const table = rows({
    hot_spot_temperature_p05: [1, 2, 3, 4, 5].map(at => ({ at, value: at === 3 ? null : 10 })),
    hot_spot_temperature_p95: [1, 2, 3, 4, 5].map(at => ({ at, value: 20 })),
  })
  const x = (at: number) => at, y = (v: number) => v
  expect(path(table, 'hot_spot_temperature_p05', x, y)).toBe('M1.0,10.0L2.0,10.0M4.0,10.0L5.0,10.0')
  expect(band(table, 'hot_spot_temperature_p05', 'hot_spot_temperature_p95', x, y).match(/Z/g)).toHaveLength(2)
})

test('ageing is told against the design rate', () => {
  expect([null, 0.01, 0.5, 1, 2].map(agingText)).toEqual(['—', 'Neredeyse yok', 'Tasarımdan yavaş', 'Tasarım hızında', 'Tasarımdan hızlı'])
})

test('while the oil sensor is frozen no earlier estimate is shown as current', () => {
  const table = rows({
    hot_spot_temperature: [{ at: 1, value: 70 }],
    top_oil_temperature: [{ at: 1, value: 55 }, { at: 2, value: 21 }],
    load_current: [{ at: 2, value: 1500 }],
    oil_sensor_stuck: [{ at: 1, value: 0 }, { at: 2, value: 1 }],
  })
  const now = shown(latest(table).values)
  expect([now.hot_spot_temperature, now.top_oil_temperature, now.load_current]).toEqual([null, 21, 1500])
  expect(shown(latest(table, 1).values).hot_spot_temperature).toBe(70)
})
