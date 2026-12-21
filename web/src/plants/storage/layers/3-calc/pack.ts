import { COOLING, cellBehaviour, layoutOf, type Plant } from '../1-equipment'
import type { Fault } from './faults'
import { CHARGE_DERATE, cellParams, DISCHARGE_DERATE, type LimitReason, lookup, ocvAt, resistanceFactor } from './model'
import { zoneTemps } from './thermal'

// Layer 3 · Calculations. Every cell of the plant, run through the cell model at the present operating point.
//
// Cells in a rack are in series, so they carry one current; racks share their block's DC power. Each cell gets a
// small, fixed difference in capacity and resistance, as cells off a production line do. The plant is taken as
// balanced at full charge (usual for LFP), so after a partial discharge a smaller cell sits lower than the rest:
// imbalance and weak cells come out of the model, not out of a table. The weakest cell sets its rack's limits.
// Temperatures are the level each cell settles at under its own heat, the cooling and its two neighbours; the cooling
// each rack gets comes from its zone of the container (thermal.ts).
// The picture is a steady snapshot: RC voltages fully built up for the present current.

/** A fixed spread in [-1, 1] per set of keys, so the same unit always gets the same difference. */
export function spread(...keys: number[]) {
  let h = 2166136261
  for (const key of keys) {
    h ^= key + 0x9e37
    h = Math.imul(h, 16777619)
    h ^= h >>> 13
  }
  return ((h >>> 0) % 2001) / 1000 - 1
}

/** Converter efficiency at a load: peak at mid to high load, falling off at light load (fraction). */
export function pcsEfficiency(plant: Plant, acMW: number) {
  const ratingMW = plant.pcs.ratedKVA / 1000
  const load = ratingMW ? Math.abs(acMW) / ratingMW : 0
  return plant.pcs.peakEff / 100 - 0.03 * Math.exp(-load / 0.08)
}
/** DC power behind an AC power: discharging, the DC side also covers the losses; charging, it gets what is left. */
export const dcOf = (plant: Plant, acMW: number) => (acMW >= 0 ? acMW / pcsEfficiency(plant, acMW) : acMW * pcsEfficiency(plant, acMW))

/** Cell-to-cell differences: capacity ±1.5 %, resistance ±8 %, ageing ±15 %. */
export const CELL_SPREAD = { capacity: 0.015, resistance: 0.08, aging: 0.15 }
/** How each scenario fault changes the cells it sits in. */
export const FAULT_MODEL = {
  /** A worn cell: less capacity and more resistance than its neighbours. */
  weakCapacity: 0.75, weakResistance: 2,
  /** An internal short starting: extra heat, more resistance and a little charge lost to self-discharge. */
  hotHeatW: 60, hotResistance: 2, hotSocLoss: 2,
  /** A failed rack cooler (pump or fan stopped) keeps only this share of its cooling. */
  coolingShare: 0.05,
  /** A stopped chiller or air conditioner (failed, or without auxiliary power): the loop still circulates a little. */
  hvacShare: 0.12,
  /** A cell venting before a fire: much more heat and resistance. */
  ventHeatW: 150, ventResistance: 3,
  /** A converter whose fans stopped or whose filters clogged: its heat sink warms this many times more per kilowatt lost. */
  pcsCoolingFactor: 2,
}
/** A converter's heat sink above the outdoor air per kilowatt it loses, K/kW (sized so a healthy one runs full power up
 * to about 40 °C outdoors), and its time to warm, s. */
export const PCS_SINK_KKW = 1.13
export const PCS_SINK_TAU_S = 600
/** Share of its rating a converter allows at a heat-sink temperature: it derates past 75 °C and stops at 95 °C. */
export const PCS_DERATE: [number, number][] = [[-40, 1], [75, 1], [85, 0.6], [95, 0]]
/** Heat path between neighbouring cells in a module, W/K. */
const CONDUCTION_WK = 1.5

export type PackInputs = {
  plant: Plant; blocks?: number; power: number | null; soc: number | null; rackTemp: number | null; faults?: readonly Fault[]
  /** Plant state of health, %: aged cells have less capacity and more resistance. Missing means new. */
  soh?: number
}
export type Pack = ReturnType<typeof buildPack>

export function packOf(inputs: PackInputs) {
  return inputs.soc === null ? null : buildPack(inputs, inputs.soc)
}

/** Fixed per-cell parameters of a plant: the production spread with the scenario faults on top. */
export function packParams(plant: Plant, blockCount: number, faults: readonly Fault[] = [], soh = 100) {
  const blocks = Math.max(1, blockCount)
  const { racks, modules, cells } = layoutOf(plant)
  const perRack = modules * cells
  const n = blocks * racks * perRack
  const capF = new Float32Array(n)
  const resF = new Float32Array(n)
  const extraW = new Float32Array(n)
  const socLoss = new Float32Array(n)
  const coolOf = new Float32Array(blocks * racks).fill(1)
  /** Blocks whose cooling unit is stopped: a running plant lets their cooling supply drift up. */
  const hvacOff = new Uint8Array(blocks)
  /**
   * The cooling of each rack in a run through time. A stopped chiller there shows as its loop drifting up while the
   * pumps keep it moving, so only lost auxiliary power (pumps stopped too) cuts it; the snapshot, which has no time,
   * stands for the drift by cutting the cooling of the stopped block instead.
   */
  const runCoolOf = new Float32Array(blocks * racks).fill(1)
  /** How many times more each block's converter heat sink warms per kilowatt (1: healthy). */
  const pcsSinkFactor = new Float32Array(blocks).fill(1)
  const lost = Math.min(60, Math.max(0, 100 - soh))
  const growth = cellBehaviour(plant.cell).resistanceGrowth
  for (let b = 0; b < blocks; b++)
    for (let r = 0; r < racks; r++)
      for (let m = 0; m < modules; m++)
        for (let c = 0; c < cells; c++) {
          const i = ((b * racks + r) * modules + m) * cells + c
          capF[i] = 1 + CELL_SPREAD.capacity * spread(21, b + 1, r + 1, m + 1, c + 1)
          resF[i] = 1 + CELL_SPREAD.resistance * spread(23, b + 1, r + 1, m + 1, c + 1)
          // Cells do not age alike: each loses its share of the plant's fade, give or take 15 %.
          if (lost > 0) {
            const loss = (lost * (1 + CELL_SPREAD.aging * spread(31, b + 1, r + 1, m + 1, c + 1))) / 100
            capF[i] *= 1 - loss
            resF[i] *= 1 + growth * loss
          }
        }
  for (const fault of faults) {
    if (fault.kind === 'pcs-heat') { if (fault.block <= blocks) pcsSinkFactor[fault.block - 1] = FAULT_MODEL.pcsCoolingFactor; continue }
    // Without cooling the whole block warms; without auxiliary power every block loses its cooling.
    if (fault.kind === 'hvac-fail' || fault.kind === 'aux-loss') {
      for (let b = 0; b < blocks; b++) if (fault.kind === 'aux-loss' || b === fault.block - 1) hvacOff[b] = 1
      for (let k = 0; k < blocks * racks; k++)
        if (fault.kind === 'aux-loss' || Math.floor(k / racks) === fault.block - 1) {
          coolOf[k] *= FAULT_MODEL.hvacShare
          if (fault.kind === 'aux-loss') runCoolOf[k] *= FAULT_MODEL.hvacShare
        }
      continue
    }
    if (fault.block > blocks || fault.rack === undefined || fault.rack > racks) continue
    const rackIndex = (fault.block - 1) * racks + (fault.rack - 1)
    if (fault.kind === 'cooling') { coolOf[rackIndex] = FAULT_MODEL.coolingShare; runCoolOf[rackIndex] *= FAULT_MODEL.coolingShare }
    if (fault.module === undefined || fault.cell === undefined || fault.module > modules || fault.cell > cells) continue
    const i = rackIndex * perRack + (fault.module - 1) * cells + (fault.cell - 1)
    if (fault.kind === 'weak-cell') { capF[i] *= FAULT_MODEL.weakCapacity; resF[i] *= FAULT_MODEL.weakResistance }
    if (fault.kind === 'hot-cell') { extraW[i] += FAULT_MODEL.hotHeatW; resF[i] *= FAULT_MODEL.hotResistance; socLoss[i] = FAULT_MODEL.hotSocLoss }
    if (fault.kind === 'fire') { extraW[i] += FAULT_MODEL.ventHeatW; resF[i] *= FAULT_MODEL.ventResistance }
  }
  return { blocks, racks, modules, cells, perRack, n, capF, resF, extraW, socLoss, coolOf, runCoolOf, hvacOff, pcsSinkFactor, soh }
}
export type PackParams = ReturnType<typeof packParams>

function buildPack(inputs: PackInputs, plantSoc: number) {
  const { plant } = inputs
  const params = packParams(plant, inputs.blocks ?? plant.blocks, inputs.faults, inputs.soh)
  const { blocks, racks, modules, cells, perRack, n, capF, resF, extraW, socLoss, coolOf } = params
  const p = cellParams(plant.cell)
  const cooling = COOLING[plant.module.cooling]
  const mass = plant.cell.massKg
  const rTotal = p.r0 + p.r1 + p.r2
  const rated = plant.cell.maxC * p.ah
  const entropic = p.b.entropicMVK / 1000

  const soc = new Float32Array(n)
  const volt = new Float32Array(n)
  const temp = new Float32Array(n)
  const rackCurrent = new Float32Array(blocks * racks)
  const rackLimit: (LimitReason | null)[] = new Array(blocks * racks).fill(null)
  const rackHeat = new Float32Array(blocks * racks)

  // Balanced at full: the charge taken out since is the same in ampere-hours, so a smaller cell is lower.
  const removed = 100 - Math.min(100, Math.max(0, plantSoc))
  // The plant's charge reading is a share of its aged capacity, so each cell is measured against that.
  const health = Math.max(0.4, params.soh / 100)
  for (let i = 0; i < n; i++) soc[i] = Math.min(100, Math.max(0, 100 - (removed * health) / capF[i] - socLoss[i]))

  const acBlock = (inputs.power ?? 0) / blocks
  const rackW = (dcOf(plant, acBlock) * 1e6) / racks
  const ocv = new Float32Array(perRack)
  const res = new Float32Array(perRack)
  // Each rack's cooling from its zone of the container, for a first estimate of its heat (series current through the
  // rack's resistance). The plant reading below then sets the overall level.
  const rackV = perRack * plant.cell.nominalV
  const estimateW = (Math.abs(rackW) / rackV) ** 2 * rTotal * resistanceFactor(p, 50, cooling.setC) * perRack
  const zoneRise = zoneTemps(plant, 0, new Float32Array(racks).fill(estimateW)).rackC
  const rackCoolantC = new Float32Array(blocks * racks)

  // One rack at a given offset of the cooling level: current, limits, heat and the temperatures they settle at.
  function solveRack(rackIndex: number, offset: number) {
    const base = rackIndex * perRack
    const coolWK = cooling.wKkg * mass * coolOf[rackIndex]
    const leakWK = 0.03 * mass
    const coolantC = cooling.setC + offset + zoneRise[rackIndex % racks]
    rackCoolantC[rackIndex] = coolantC
    const ambientC = 25 + offset
    for (let j = 0; j < perRack; j++) temp[base + j] = coolantC
    let current = 0
    let limit: LimitReason | null = null
    for (let pass = 0; pass < 3; pass++) {
      let e = 0
      let rSum = 0
      let chargeA = rated
      let dischargeA = rated
      let chargeBy: LimitReason = 'rate'
      let dischargeBy: LimitReason = 'rate'
      for (let j = 0; j < perRack; j++) {
        const i = base + j
        ocv[j] = ocvAt(p, soc[i])
        res[j] = rTotal * resistanceFactor(p, soc[i], temp[i]) * resF[i]
        e += ocv[j]
        rSum += res[j]
        // The rack may go only as far as its tightest cell allows.
        const tc = rated * lookup(CHARGE_DERATE, temp[i])
        const td = rated * lookup(DISCHARGE_DERATE, temp[i])
        const vc = soc[i] >= 100 ? 0 : Math.max(0, (plant.cell.useMaxV - ocv[j]) / res[j])
        const vd = soc[i] <= 0 ? 0 : Math.max(0, (ocv[j] - plant.cell.useMinV) / res[j])
        if (tc < chargeA) { chargeA = tc; chargeBy = 'temperature' }
        if (vc < chargeA) { chargeA = vc; chargeBy = 'voltage' }
        if (td < dischargeA) { dischargeA = td; dischargeBy = 'temperature' }
        if (vd < dischargeA) { dischargeA = vd; dischargeBy = 'voltage' }
      }
      const disc = e * e - 4 * rSum * rackW
      const want = disc > 0 ? (e - Math.sqrt(disc)) / (2 * rSum) : e / (2 * rSum)
      current = want
      limit = null
      if (want > dischargeA) { current = dischargeA; limit = dischargeBy }
      else if (want < -chargeA) { current = -chargeA; limit = chargeBy }
      // Steady temperatures: each cell balances its heat against the cooling, the air and its two neighbours.
      for (let m = 0; m < modules; m++) {
        const first = base + m * cells
        for (let sweep = 0; sweep < 14; sweep++)
          for (let c = 0; c < cells; c++) {
            const i = first + c
            const j = i - base
            const heat = current * current * res[j] - current * (temp[i] + 273.15) * entropic + extraW[i]
            let sum = coolWK * coolantC + leakWK * ambientC + heat
            let g = coolWK + leakWK
            if (c > 0) { sum += CONDUCTION_WK * temp[i - 1]; g += CONDUCTION_WK }
            if (c < cells - 1) { sum += CONDUCTION_WK * temp[i + 1]; g += CONDUCTION_WK }
            temp[i] = sum / g
          }
      }
    }
    for (let j = 0; j < perRack; j++) volt[base + j] = ocv[j] - current * res[j]
    rackCurrent[rackIndex] = current
    // Heat the rack gives off, for the block's cooling load.
    let heatSum = 0
    for (let j = 0; j < perRack; j++) heatSum += current * current * res[j] - current * (temp[base + j] + 273.15) * entropic + extraW[base + j]
    rackHeat[rackIndex] = heatSum
    rackLimit[rackIndex] = limit
  }

  const rackMeans = new Float32Array(blocks * racks)
  const solveAll = (offset: number) => {
    for (let k = 0; k < blocks * racks; k++) {
      solveRack(k, offset)
      let sum = 0
      for (let j = 0; j < perRack; j++) sum += temp[k * perRack + j]
      rackMeans[k] = sum / perRack
    }
  }
  // With a plant temperature reading, shift the cooling level so the typical rack reads what the plant reads.
  solveAll(0)
  let offset = 0
  if (inputs.rackTemp !== null) {
    const sorted = [...rackMeans].sort((a, b) => a - b)
    offset = inputs.rackTemp - sorted[sorted.length >> 1]
    solveAll(offset)
  }

  let dcW = 0
  for (let k = 0; k < blocks * racks; k++) {
    let v = 0
    for (let j = 0; j < perRack; j++) v += volt[k * perRack + j]
    dcW += v * rackCurrent[k]
  }
  const limited = rackLimit.filter((reason): reason is LimitReason => reason !== null)
  return {
    blocks, racks, modules, cells, soc, volt, temp, rackCurrent, rackLimit,
    /** Heat from the cells of each block, W. */
    blockHeatW: blockSums(rackHeat, blocks, racks),
    /** DC power the plant asked of the racks and what they gave, MW. */
    requestMW: (rackW * racks * blocks) / 1e6,
    actualMW: dcW / 1e6,
    /** Racks held back by their management system, and the most common reason. */
    limitedRacks: limited.length,
    limitedBy: limited.length ? mostCommon(limited) : null,
    /** Coolant or air temperature each rack sees from its zone, °C. */
    rackCoolantC,
    /** Cooling level shift that matched the plant reading, K; and the fixed cell parameters. */
    offset, params,
    /** A running plant's converter heat sinks, °C, and the AC power of each block, MW; a snapshot has neither. */
    pcsSinkC: null as Float32Array | null,
    blockAcMW: null as Float32Array | null,
  }
}

export function blockSums(perRack: Float32Array, blocks: number, racks: number) {
  const sums = new Float32Array(blocks)
  for (let k = 0; k < blocks * racks; k++) sums[Math.floor(k / racks)] += perRack[k]
  return sums
}

export function mostCommon<T>(items: T[]) {
  const counts = new Map<T, number>()
  for (const item of items) counts.set(item, (counts.get(item) ?? 0) + 1)
  return [...counts.entries()].reduce((a, b) => (b[1] > a[1] ? b : a))[0]
}

/** Flat index of a cell in the pack arrays; block, rack, module and cell are 1-based. */
export const cellIndex = (pack: Pack, block: number, rack: number, module: number, cell: number) =>
  (((block - 1) * pack.racks + (rack - 1)) * pack.modules + (module - 1)) * pack.cells + (cell - 1)

/** Mean, lowest and highest of one pack array over a unit (a block, a rack, a module or a single cell). */
export function packStats(pack: Pack, values: Float32Array, unit: { block: number; rack?: number; module?: number; cell?: number }) {
  const { block, rack, module, cell } = unit
  if (block < 1 || block > pack.blocks) return null
  const perRack = pack.modules * pack.cells
  let from: number
  let count: number
  if (rack === undefined) { from = (block - 1) * pack.racks * perRack; count = pack.racks * perRack }
  else if (module === undefined) { from = ((block - 1) * pack.racks + (rack - 1)) * perRack; count = perRack }
  else if (cell === undefined) { from = cellIndex(pack, block, rack, module, 1); count = pack.cells }
  else { from = cellIndex(pack, block, rack, module, cell); count = 1 }
  if (from < 0 || from + count > values.length) return null
  let sum = 0
  let min = Number.POSITIVE_INFINITY
  let max = Number.NEGATIVE_INFINITY
  for (let i = from; i < from + count; i++) {
    const v = values[i]
    sum += v
    if (v < min) min = v
    if (v > max) max = v
  }
  return { mean: sum / count, min, max, sum }
}
