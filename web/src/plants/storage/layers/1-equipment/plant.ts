import {
  byId, CELLS, type CellModel, MODULES, type ModuleModel, PCS_MODELS, type PcsModel, RACKS, type RackModel, TRANSFORMERS,
  type TransformerModel,
} from './catalog'
import {
  AUX_MODELS, type AuxModel, DISTRIBUTION_MODELS, type DistributionModel, FIRE_MODELS, type FireModel, HVAC_MODELS, type HvacModel, SCADA_MODELS,
  type ScadaModel,
} from './bos'
import { type Production, representativeProduction } from './production'
import type { Enclosure } from './rules'
import type { ZoneStudy } from './zones'

// Layer 1 · Equipment. A plant is a set of chosen models and counts. Each role keeps a link to its datasheet;
// the documents themselves are not stored.
export type Role = 'cell' | 'module' | 'rack' | 'pcs' | 'transformer' | 'switchgear' | 'hvac' | 'fire' | 'scada' | 'aux' | 'distribution'
export type Plant = {
  name: string
  /** Battery blocks (enclosures). Each block has one PCS. */
  blocks: number
  racksPerBlock: number
  /** Blocks whose PCS share one step-up transformer (an MV skid). */
  blocksPerTransformer: number
  cell: CellModel
  module: ModuleModel
  rack: RackModel
  pcs: PcsModel
  transformer: TransformerModel
  /** Balance of system: cooling, fire, controls, auxiliary power and distribution. */
  hvac: HvacModel
  fire: FireModel
  scada: ScadaModel
  aux: AuxModel
  distribution: DistributionModel
  /** Datasheet or drawing address per role. */
  datasheets: Partial<Record<Role, string>>
  /** Production batches, revisions and serial numbers. Optional: older saved plants lack it. */
  production?: Production
  /** Container each block is built in. Optional: without it the smallest one the racks fit. */
  enclosure?: Enclosure
  /** The template the plant started from, if any. */
  template?: string
  /** Zone coefficients from a CFD study of the plant's container, used in place of the typical table. */
  zoneStudy?: ZoneStudy
}

export function representativePlant(): Plant {
  return {
    name: 'Örnek batarya tesisi',
    blocks: 4,
    racksPerBlock: 12,
    // One step-up transformer per block, as yont.io's İç Anadolu BESS has (its block transformers' twins).
    blocksPerTransformer: 1,
    cell: byId(CELLS, 'lfp-314'),
    module: byId(MODULES, '1p52s-liquid'),
    rack: byId(RACKS, 'rack-8'),
    pcs: byId(PCS_MODELS, 'pcs-2500'),
    transformer: byId(TRANSFORMERS, 'oil-onan-3150'),
    hvac: byId(HVAC_MODELS, 'chiller-60'),
    fire: byId(FIRE_MODELS, 'aerosol-gas'),
    scada: byId(SCADA_MODELS, 'iec61850-red'),
    aux: byId(AUX_MODELS, 'aux-400'),
    distribution: byId(DISTRIBUTION_MODELS, 'dist-250'),
    datasheets: {},
    production: representativeProduction(),
    enclosure: '20ft',
    template: 'liquid-20ft-2h',
  }
}

/** Counts the 3D view and the calculations walk through. */
export type Layout = { racks: number; modules: number; cells: number }
export const transformersOf = (plant: Plant) => Math.max(1, Math.ceil(plant.blocks / Math.max(1, plant.blocksPerTransformer)))
/** The transformer (1-based) a block's PCS feeds. */
export const transformerOfBlock = (plant: Plant, block: number) => Math.ceil(block / Math.max(1, plant.blocksPerTransformer))

export const layoutOf = (plant: Plant): Layout => ({
  racks: plant.racksPerBlock, modules: plant.rack.modules, cells: plant.module.series * plant.module.parallel,
})
/** How a module's cells stand seen from above: `rows` from the back to the front (the handles), `cols` across each row.
 *  Cell n (1-based) is in row ⌊(n-1)/cols⌋, place (n-1) mod cols. The scene and the pack heat map share it. */
export function cellArrangement(cells: number) {
  const rows = cells >= 40 ? 4 : cells >= 16 ? 2 : 1
  return { rows, cols: Math.ceil(cells / rows) }
}

// Ratings that follow from the chosen models. Energies are nameplate (nominal voltage × capacity).
export function ratings(plant: Plant) {
  const { cell, module, rack } = plant
  const cellWh = cell.capacityAh * cell.nominalV
  const moduleV = module.series * cell.nominalV
  const moduleKWh = (cellWh * module.series * module.parallel) / 1000
  const series = module.series * rack.modules
  const rackV = { nominal: series * cell.nominalV, min: series * cell.useMinV, max: series * cell.useMaxV }
  const rackKWh = moduleKWh * rack.modules
  const blockMWh = (rackKWh * plant.racksPerBlock) / 1000
  const plantMWh = blockMWh * plant.blocks
  const plantMW = (plant.pcs.ratedKVA * plant.blocks) / 1000
  return {
    cellWh, moduleV, moduleKWh, rackV, rackKWh, blockMWh, plantMWh, plantMW,
    cRate: plantMWh ? plantMW / plantMWh : 0,
    durationH: plantMW ? plantMWh / plantMW : 0,
    cells: plant.blocks * plant.racksPerBlock * rack.modules * module.series * module.parallel,
  }
}

export type Check = { ok: boolean; key: 'dc-window' | 'c-rate' | 'transformer' | 'lv-match' | 'hv-level'; detail: Record<string, number> }

// Basic compatibility checks an engineer runs before a layout goes further.
export function checks(plant: Plant): Check[] {
  const r = ratings(plant)
  const trafoKVA = plant.pcs.ratedKVA * Math.min(plant.blocks, Math.max(1, plant.blocksPerTransformer))
  return [
    { ok: r.rackV.min >= plant.pcs.dcMinV && r.rackV.max <= plant.pcs.dcMaxV, key: 'dc-window',
      detail: { rackMin: r.rackV.min, rackMax: r.rackV.max, pcsMin: plant.pcs.dcMinV, pcsMax: plant.pcs.dcMaxV } },
    { ok: r.cRate <= plant.cell.maxC, key: 'c-rate', detail: { cRate: r.cRate, maxC: plant.cell.maxC } },
    { ok: plant.transformer.ratedKVA >= trafoKVA, key: 'transformer', detail: { need: trafoKVA, have: plant.transformer.ratedKVA } },
    { ok: Math.abs(plant.transformer.lvKV * 1000 - plant.pcs.acV) <= 1, key: 'lv-match', detail: { trafoLV: plant.transformer.lvKV * 1000, pcsAC: plant.pcs.acV } },
    { ok: plant.transformer.hvKV >= 1, key: 'hv-level', detail: { hv: plant.transformer.hvKV } },
  ]
}

/** Blocks needed for a catalogued capacity, with the chosen equipment. */
export function blocksFor(plant: Plant, capacityMWh: number, max = 100) {
  const { blockMWh } = ratings(plant)
  if (!capacityMWh || capacityMWh <= 0 || !blockMWh) return 0
  return Math.min(max, Math.max(1, Math.round(capacityMWh / blockMWh)))
}

export const isLink = (text: string) => /^https?:\/\/\S+$/i.test(text.trim())
