import { expect, test } from '@playwright/test'
import type { Asset } from '../src/api'
import { heatColor, partFor, stationAssets, stationSpots, stationState, stationTag } from '../src/plants/transformer/scene'

const station = (n: number): Asset => ({ id: `transformer-${n}`, name: `İstasyon Trafosu ${n}`, site_id: 'demo-ges', kind: 'transformer',
  signals: ['hot_spot_temperature', 'change_verdict', 'oil_sensor_stuck'] })

test('the 3D model marks the part the verdict points to', () => {
  expect(partFor({ change_verdict: 2, oil_sensor_stuck: 0 })).toBe('fins')
  expect(partFor({ change_verdict: 3, oil_sensor_stuck: 0 })).toBe('thermo')
  // A frozen sensor is the thermometer's fault, whatever the last verdict was.
  expect(partFor({ change_verdict: 0, oil_sensor_stuck: 1 })).toBe('thermo')
  expect(partFor({ change_verdict: 0, oil_sensor_stuck: 0 })).toBeNull()
  expect(partFor({ change_verdict: 1, oil_sensor_stuck: null })).toBeNull()
})

test('heat runs from blue when cold to red at the hot-spot limit', () => {
  expect(heatColor(20)).toEqual(heatColor(30))
  expect(heatColor(30)).toBe('#2f6bd8')
  expect(heatColor(130)).toBe('#e8251a')
  expect(heatColor(200)).toBe('#e8251a')
  expect(heatColor(80)).toBe('#e0b13a')
})

test('a station takes the colour of its twin’s verdict, and a missing one stays grey', () => {
  expect(stationState(0, 0).tone).toBe('ok')
  expect(stationState(1, 0).tone).toBe('watch')
  expect(stationState(2, 0).tone).toBe('alert')
  expect(stationState(3, 0).tone).toBe('alert')
  expect(stationState(0, 1)).toMatchObject({ tone: 'watch', label: 'Üst yağ sensörü donmuş' })
  expect(stationState(null, null).tone).toBe('none')
})

test('the plant scene shows the station transformers whose twin the plant sends, in order', () => {
  const assets: Asset[] = [
    { id: 'demo-ges', name: 'Konya GES', site_id: 'demo-ges', kind: 'site' },
    station(2), { id: 'generator-1', name: 'GES Ünite 1', site_id: 'demo-ges', kind: 'generator' }, station(1),
    { id: 'transformer-9', name: 'Ölçümsüz trafo', site_id: 'demo-ges', kind: 'transformer', signals: ['top_oil_temperature'] },
  ]
  expect(stationAssets(assets).map(a => a.id)).toEqual(['transformer-1', 'transformer-2'])
})

test('station transformers stand in a row south of the inverter station, clear of it and far enough apart for their tags', () => {
  const spots = stationSpots(3)
  expect(spots).toHaveLength(3)
  for (const [x, z] of spots) {
    expect(z).toBeGreaterThan(32 + 2) // the inverter enclosure ends at z 32
    expect(x).toBeGreaterThan(-20); expect(x).toBeLessThan(45) // between the array's west end and the battery yard
  }
  for (let i = 1; i < spots.length; i++) expect(spots[i][0] - spots[i - 1][0]).toBeGreaterThanOrEqual(10)
  expect(stationSpots(0)).toEqual([])
})

test('a station’s tag in the yard is short', () => {
  expect(stationTag('transformer-1')).toBe('TR-1')
  expect(stationTag('transformer-12')).toBe('TR-12')
})
