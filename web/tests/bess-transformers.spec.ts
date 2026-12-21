import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import type { Asset } from '../src/api'
import { storageEntry } from '../src/plants/storage/entry'
import { checks, representativePlant, transformerOfBlock, transformersOf } from '../src/plants/storage/layers/1-equipment/plant'

const site = 'demo-bess'
const block = (n: number): Asset => ({ id: `battery-${n}`, name: `BESS Blok ${n}`, site_id: site, kind: 'battery' })
const trafo = (n: number, to: string): Asset => ({ id: `transformer-${n}`, name: `Blok Trafosu ${n}`, site_id: site, kind: 'transformer',
  connected_to: to, signals: ['hot_spot_temperature', 'change_verdict'] })
const plant: Asset = { id: site, name: 'İç Anadolu BESS', site_id: site, kind: 'site', technology: 'storage' }

test('the storage plant opens with its block transformers, each pinned to the block it serves', () => {
  // Out of order on purpose: battery-10 is the tenth block, not the second.
  const assets = [plant, block(10), block(2), block(1), trafo(2, 'battery-2'), trafo(1, 'battery-1'), trafo(3, 'battery-10'),
    { ...trafo(9, 'battery-1'), site_id: 'demo-ges' }]
  const opened = storageEntry.open({ site, equipment: site, plant, assets, at: null })
  expect(opened?.props.stations).toEqual([trafo(1, 'battery-1'), trafo(2, 'battery-2'), trafo(3, 'battery-10')])
  expect(opened?.props.blocks).toEqual({ 'transformer-1': 1, 'transformer-2': 2, 'transformer-3': 3 })
})

test('a storage plant without transformers opens as before', () => {
  const opened = storageEntry.open({ site, equipment: site, plant, assets: [plant, block(1)], at: null })
  expect(opened?.props.stations).toEqual([])
  expect(opened?.props.blocks).toEqual({})
})

test('the storage twin’s representative plant has a 3.15 MVA transformer per block, as the plant in yont.io does', () => {
  const plant = representativePlant()
  expect(transformersOf(plant)).toBe(plant.blocks)
  expect([1, 2, 3, 4].map(b => transformerOfBlock(plant, b))).toEqual([1, 2, 3, 4])
  expect(plant.transformer.ratedKVA).toBe(3150)
  expect(checks(plant).filter(c => !c.ok)).toEqual([])
})

test('the block transformers’ pins stay on screen while their verdicts are read again', () => {
  const source = readFileSync(new URL('../src/plants/storage/StorageTwin.vue', import.meta.url), 'utf8')
  const timer = source.slice(source.indexOf('function refresh()'), source.indexOf('onMounted('))
  // Moving the clock alone would drop the read pins until the new ones arrive; a refresh keeps them.
  expect(timer).toContain('reads.refresh()')
})
