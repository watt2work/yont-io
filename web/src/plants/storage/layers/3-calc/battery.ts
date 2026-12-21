import { type Layout, layoutOf, type Plant, ratings, transformerOfBlock, transformersOf } from '../1-equipment'
import { type Fault, faultPcsTemp } from './faults'
import { cellIndex, type Pack, packOf, packStats, pcsEfficiency, spread } from './pack'

// Layer 3 · Calculations. Plant-level values come from three readings (battery power, state of charge and rack
// temperature); everything below the plant is representative and derived from them and from the chosen equipment.

export type Readings = { battery?: number | null; soc?: number | null; rack?: number | null; soh?: number | null }
export type Flow = 'charge' | 'discharge' | 'idle'
export type Heat = 'normal' | 'watch' | 'high'
/** The plant as the calculations see it: chosen equipment, catalogued capacity and the number of blocks shown. */
export type Site = { plant: Plant; capacityMW: number; capacityMWh: number; blocks: number }

// Illustrative display thresholds for a rack temperature, not equipment limits.
export function heatBand(rackTemp: number | null): Heat | null {
  if (rackTemp === null) return null
  return rackTemp <= 35 ? 'normal' : rackTemp <= 45 ? 'watch' : 'high'
}

// Positive battery power is discharge.
export function batteryView(values: Readings, site: Site) {
  const { capacityMW, capacityMWh, blocks } = site
  const power = values.battery ?? null
  const soc = values.soc ?? null
  const rackTemp = values.rack ?? null
  const flow: Flow | null =
    power === null ? null : Math.abs(power) < 0.02 * capacityMW ? 'idle' : power > 0 ? 'discharge' : 'charge'
  // An aged plant holds less: the usable energy is the nameplate times the state of health.
  const soh = values.soh ?? null
  const usableMWh = capacityMWh * ((soh ?? 100) / 100)
  const storedMWh = soc === null ? null : (usableMWh * soc) / 100
  const roomMWh = storedMWh === null ? null : usableMWh - storedMWh
  // At the present power, how long until the battery is full (charging) or empty (discharging).
  const until = flow === 'charge' && roomMWh !== null ? 'full' : flow === 'discharge' && storedMWh !== null ? 'empty' : null
  const hours = until === null || power === null ? null : (until === 'full' ? (roomMWh ?? 0) : (storedMWh ?? 0)) / Math.abs(power)
  return {
    blocks,
    power,
    flow,
    usePct: power === null || !capacityMW ? null : (Math.abs(power) / capacityMW) * 100,
    blockMW: power === null || !blocks ? null : power / blocks,
    blockMWh: blocks ? usableMWh / blocks : null,
    soh,
    soc,
    storedMWh,
    blockStoredMWh: storedMWh === null || !blocks ? null : storedMWh / blocks,
    roomMWh,
    until: until as 'full' | 'empty' | null,
    hours,
    rackTemp,
    heat: heatBand(rackTemp),
  }
}
export type BatteryState = ReturnType<typeof batteryView>
export type Unit = { block: number; rack?: number; module?: number; cell?: number }

export type CellInputs = {
  soc: number | null; power: number | null; rackTemp: number | null; capacityMW: number; plant: Plant
  /** Blocks shown; the plant's own count when missing. */
  blocks?: number
  /** Plant state of health, %; missing means new. */
  soh?: number
  /** Outdoor air temperature, °C; 25 when missing. */
  ambientC?: number
  /** Age of the newest data from a block whose link is down, s. */
  commsAgeS?: number
  /** Scenario faults; empty or missing on a healthy plant. */
  faults?: readonly Fault[]
  /** A running plant's cells (from the time simulation); when missing, a steady snapshot of the values above. */
  pack?: Pack | null
}

// The cell-level picture comes from the pack model; one run per set of inputs, shared by every question about it.
const packs = new WeakMap<CellInputs, Pack | null>()
export function packFor(inputs: CellInputs): Pack | null {
  if (inputs.pack !== undefined) return inputs.pack
  let pack = packs.get(inputs)
  if (pack === undefined) {
    pack = packOf(inputs)
    packs.set(inputs, pack)
  }
  return pack
}

/** Mean temperature of a unit (block, rack, module or cell), °C. */
export function unitTemp(inputs: CellInputs, unit: Unit) {
  const pack = packFor(inputs)
  return pack ? (packStats(pack, pack.temp, unit)?.mean ?? null) : null
}
/** Mean state of charge of a unit, %. */
export function unitSoc(inputs: CellInputs, unit: Unit) {
  const pack = packFor(inputs)
  return pack ? (packStats(pack, pack.soc, unit)?.mean ?? null) : null
}
/** Terminal voltage of one cell at the present current, V. */
export function cellVoltage(inputs: CellInputs, unit: Required<Unit>) {
  const pack = packFor(inputs)
  return pack ? (packStats(pack, pack.volt, unit)?.mean ?? null) : null
}
export function cellsOf(inputs: CellInputs, block: number, rack: number, module: number) {
  const { cells } = layoutOf(inputs.plant)
  const pack = packFor(inputs)
  return Array.from({ length: cells }, (_, i) => {
    if (!pack || block > pack.blocks) return { cell: i + 1, volt: null, temp: null, soc: null }
    const k = cellIndex(pack, block, rack, module, i + 1)
    return { cell: i + 1, volt: pack.volt[k] as number | null, temp: pack.temp[k] as number | null, soc: pack.soc[k] as number | null }
  })
}
export function moduleSummary(inputs: CellInputs, block: number, rack: number, module: number) {
  const pack = packFor(inputs)
  const unit = { block, rack, module }
  const volts = pack ? packStats(pack, pack.volt, unit) : null
  const temps = pack ? packStats(pack, pack.temp, unit) : null
  return {
    module, cells: cellsOf(inputs, block, rack, module),
    volt: volts?.sum ?? null, vMin: volts?.min ?? null, vMax: volts?.max ?? null,
    temp: temps?.mean ?? null, tMin: temps?.min ?? null, tMax: temps?.max ?? null,
    soc: unitSoc(inputs, unit),
  }
}
export function rackSummary(inputs: CellInputs, block: number, rack: number) {
  const { modules: count } = layoutOf(inputs.plant)
  const pack = packFor(inputs)
  const modules = Array.from({ length: count }, (_, i) => moduleSummary(inputs, block, rack, i + 1))
  const unit = { block, rack }
  const volts = pack ? packStats(pack, pack.volt, unit) : null
  const k = pack && block <= pack.blocks ? (block - 1) * pack.racks + (rack - 1) : -1
  return {
    modules,
    volt: volts?.sum ?? null, vMin: volts?.min ?? null, vMax: volts?.max ?? null,
    temp: unitTemp(inputs, unit), soc: unitSoc(inputs, unit),
    /** String current, A; positive while discharging. */
    current: pack && k >= 0 ? pack.rackCurrent[k] : null,
    /** What holds the rack back, when its management system limits it. */
    limitedBy: pack && k >= 0 ? pack.rackLimit[k] : null,
  }
}

// Yard equipment, representative: the chosen models' voltages, ratings and simple loss curves follow the battery power.
const amps = (mw: number | null, kv: number) => (mw === null || !kv ? null : (Math.abs(mw) * 1000) / (Math.sqrt(3) * kv))
export const mvKV = (plant: Plant) => plant.transformer.hvKV
export const lvKV = (plant: Plant) => plant.pcs.acV / 1000

export function pcsView(state: BatteryState, inputs: CellInputs, block: number) {
  const { plant } = inputs
  const ratingMW = plant.pcs.ratedKVA / 1000
  // A running plant gives each converter its own power and heat sink (a hot one derates); a snapshot shares them out.
  const live = inputs.pack?.pcsSinkC && inputs.pack.blockAcMW ? { sinkC: inputs.pack.pcsSinkC[block - 1], ac: inputs.pack.blockAcMW[block - 1] } : null
  const ac = live ? live.ac : state.blockMW
  const load = ac === null || !ratingMW ? null : Math.abs(ac) / ratingMW
  const eff = ac === null ? null : pcsEfficiency(plant, ac)
  // Discharging, the DC side also supplies the losses; charging, it receives what is left after them.
  const dc = ac === null || eff === null ? null : ac >= 0 ? ac / eff : ac * eff
  return {
    ratingMW, ac, dc,
    load: load === null ? null : load * 100,
    eff: eff === null ? null : eff * 100,
    lossKW: ac === null || dc === null ? null : Math.abs(dc - ac) * 1000,
    dcVolt: rackSummary(inputs, block, 1).volt,
    acAmps: amps(ac, lvKV(plant)),
    temp: live ? live.sinkC : inputs.rackTemp === null || load === null ? null : inputs.rackTemp + 4 + 14 * load + spread(11, block) * 1.5 + faultPcsTemp(inputs.faults, block),
    fan: load === null ? null : 30 + 70 * Math.min(1, load),
  }
}

/** Power through one step-up transformer: the share of the blocks that feed it. */
export function transformerPower(state: BatteryState, plant: Plant, transformer: number) {
  if (state.blockMW === null) return null
  const fed = Array.from({ length: state.blocks }, (_, i) => transformerOfBlock(plant, i + 1)).filter((t) => t === transformer).length
  return state.blockMW * fed
}

export function trafoView(state: BatteryState, inputs: CellInputs, transformer = 1) {
  const { plant } = inputs
  const model = plant.transformer
  const ratingMVA = model.ratedKVA / 1000
  const power = transformerPower(state, plant, transformer)
  const load = power === null || !ratingMVA ? null : Math.abs(power) / ratingMVA
  // Oil types run hotter at the top of the tank; dry types are read at the winding.
  const rise = model.kind === 'oil' ? 30 : 45
  const oil = inputs.rackTemp === null || load === null ? null : inputs.rackTemp - 2 + rise * load * load
  return {
    ratingMVA, power, kind: model.kind,
    load: load === null ? null : load * 100,
    oil,
    winding: oil === null || load === null ? null : oil + 4 + 12 * load,
    lossKW: load === null ? null : model.noLoadKW + model.loadLossKW * load * load,
    idleKW: model.noLoadKW,
    mvAmps: amps(power, model.hvKV),
    lvAmps: amps(power, model.lvKV),
  }
}

export function mvView(state: BatteryState, inputs: CellInputs) {
  const { plant } = inputs
  let lossKW: number | null = 0
  for (let t = 1; t <= transformersOf(plant); t++) {
    const loss = trafoView(state, inputs, t).lossKW
    lossKW = lossKW === null || loss === null ? null : lossKW + loss
  }
  const gridMW = state.power === null || lossKW === null ? null : state.power - lossKW / 1000
  const direction = gridMW === null || state.flow === null ? null : state.flow === 'idle' ? 'idle' : gridMW > 0 ? 'export' : 'import'
  return {
    gridMW, direction: direction as 'export' | 'import' | 'idle' | null,
    amps: amps(gridMW, mvKV(plant)),
    auxKW: inputs.capacityMW * 1000 * 0.004 + Math.abs(state.power ?? 0) * 0.6,
  }
}

export function lineView(state: BatteryState, inputs: CellInputs, block: number) {
  const { plant } = inputs
  const power = state.blockMW
  const rating = plant.pcs.ratedKVA / 1000
  const load = power === null || !rating ? null : Math.abs(power) / rating
  const direction = state.flow === null ? null : state.flow === 'idle' ? 'idle' : state.flow === 'discharge' ? 'to-grid' : 'to-block'
  return {
    power, direction: direction as 'to-grid' | 'to-block' | 'idle' | null,
    current: amps(power, lvKV(plant)),
    temp: inputs.rackTemp === null || load === null ? null : inputs.rackTemp - 6 + 38 * load * load + spread(13, block),
  }
}

export const layoutFor = (site: Site): Layout => layoutOf(site.plant)
/** Nameplate energy of the plant the equipment layer describes, for comparison with the catalogued capacity. */
export const nameplate = (plant: Plant) => ratings(plant)
