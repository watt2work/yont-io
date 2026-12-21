import { COOLING, ratings } from '../1-equipment'
import type { Fault } from './faults'
import { CHARGE_DERATE, type CellParams, cellParams, DISCHARGE_DERATE, type LimitReason, lookup, ocvAt, resistanceFactor } from './model'
import { blockSums, dcOf, mostCommon, type Pack, type PackInputs, PCS_DERATE, PCS_SINK_KKW, PCS_SINK_TAU_S, packOf, packParams, pcsEfficiency } from './pack'
import { stillAirC, sunAt, supplyTarget, zoneTemps } from './thermal'

// Layer 3 · Calculations. The pack model run through time: every cell keeps its charge, its RC voltages and its
// temperature from one step to the next, so charge drifts apart, heat builds up slowly and the management system
// steps in when a cell reaches a limit. It starts from the steady snapshot of the scenario values.
// Around the cells: the outdoor temperature and sun of the hour set each block's cooling load; short of capacity, the
// cooling supply drifts up over minutes; each rack takes its cooling from its zone of the container (thermal.ts).

/** Where the power request comes from: the scenario slider, a daily schedule, or frequency support. */
export type ProfileKind = 'manual' | 'daily' | 'frequency'
export const PROFILE_KINDS: ProfileKind[] = ['manual', 'daily', 'frequency']

// A typical day for a storage plant beside solar: a small morning peak, charging at midday, the evening peak.
// Share of plant power by hour of day, positive discharge, with ten-minute ramps.
const DAY: [number, number][] = [
  [0, 0], [7, 0], [7.17, 0.3], [9, 0.3], [9.17, 0], [10, 0], [10.17, -0.45], [15, -0.45], [15.17, 0], [18, 0], [18.17, 0.45],
  [22, 0.45], [22.17, 0], [24, 0],
]

/** Requested AC power as a share of plant power at a time of day, positive discharge; null means "use the slider". */
export function profileShare(kind: ProfileKind, tS: number): number | null {
  if (kind === 'manual') return null
  const day = (((tS / 3600) % 24) + 24) % 24
  if (kind === 'daily') return lookup(DAY, day)
  // Frequency support: the plant follows the grid's frequency both ways around zero. A smooth stand-in signal.
  const w = (period: number, phase = 0) => Math.sin((2 * Math.PI * tS) / period + phase)
  return 0.35 * (0.55 * w(900) + 0.3 * w(2700, 1) + 0.15 * w(7300, 2))
}

export type SimSample = {
  tS: number
  requestMW: number
  actualMW: number
  soc: number
  rackTemp: number
  maxCellTemp: number
  minCellV: number
  maxCellV: number
  limitedRacks: number
  /** Outdoor temperature and the warmest cooling supply of the blocks, °C. */
  ambientC: number
  supplyC: number
}

const SAMPLE_S = 300
const KEEP_S = 24 * 3600
const KELVIN = 273.15
const CONDUCTION_WK = 1.5

// The model's curves sampled once into tables, so a step over twenty thousand cells needs no exponentials or searches.
const SOC_STEP = 0.1
const T_MIN = -40
const T_STEP = 0.1
const T_COUNT = 1401
function tablesOf(p: CellParams) {
  const ocv = new Float32Array(1001)
  const socR = new Float32Array(1001)
  for (let i = 0; i <= 1000; i++) {
    ocv[i] = ocvAt(p, i * SOC_STEP)
    socR[i] = resistanceFactor(p, i * SOC_STEP, 25)
  }
  const tempR = new Float32Array(T_COUNT)
  const charge = new Float32Array(T_COUNT)
  const discharge = new Float32Array(T_COUNT)
  for (let i = 0; i < T_COUNT; i++) {
    const t = T_MIN + i * T_STEP
    tempR[i] = resistanceFactor(p, 50, t)
    charge[i] = lookup(CHARGE_DERATE, t)
    discharge[i] = lookup(DISCHARGE_DERATE, t)
  }
  return { ocv, socR, tempR, charge, discharge }
}
const socAt = (soc: number) => Math.round(soc / SOC_STEP)
// The open-circuit curve is steep at the ends, so it is read between table points rather than at the nearest one.
function ocvFrom(table: Float32Array, soc: number) {
  const x = Math.min(1000, Math.max(0, soc / SOC_STEP))
  const i = Math.min(999, Math.floor(x))
  return table[i] + (table[i + 1] - table[i]) * (x - i)
}
const tempAt = (t: number) => Math.min(T_COUNT - 1, Math.max(0, Math.round((t - T_MIN) / T_STEP)))

/** What surrounds the running plant: outdoor temperature over time (from the site layer) and cooling derating. */
export type SimClimate = {
  ambientAt: (tS: number) => number; capacityFactor?: number
  /** Sun on the enclosures, 0 to 1; by default from the run's time as the hour of the day. */
  sunAt?: (tS: number) => number
}

export function createSim(inputs: PackInputs & { soc: number; climate?: SimClimate }) {
  const pack = packOf(inputs) as Pack
  const { plant } = inputs
  const { n } = pack.params
  const p = cellParams(plant.cell)
  const v1 = new Float32Array(n)
  const v2 = new Float32Array(n)
  // Start with the RC pairs built up for the snapshot's current, as the snapshot assumes.
  const perRack = pack.modules * pack.cells
  for (let k = 0; k < pack.rackCurrent.length; k++)
    for (let j = 0; j < perRack; j++) {
      const i = k * perRack + j
      const f = resistanceFactor(p, pack.soc[i], pack.temp[i]) * pack.params.resF[i]
      v1[i] = p.r1 * f * pack.rackCurrent[k]
      v2[i] = p.r2 * f * pack.rackCurrent[k]
    }
  // Each converter's heat sink starts settled at its loss for the starting power, at the starting outdoor air.
  const ratingMW = plant.pcs.ratedKVA / 1000
  const startBlockMW = (inputs.power ?? 0) / pack.blocks
  const startLossKW = Math.abs(dcOf(plant, startBlockMW) - startBlockMW) * 1000
  const startAmbient = inputs.climate ? inputs.climate.ambientAt(0) : 25
  const pcsSinkC = Float32Array.from(pack.params.pcsSinkFactor, (factor) => startAmbient + PCS_SINK_KKW * factor * startLossKW)
  const sim = {
    plant,
    p,
    /** Converter heat sinks, °C; the share of its rating each converter allows; and each block's AC power, MW. */
    pcsSinkC,
    pcsLimit: Float32Array.from(pcsSinkC, (c) => (ratingMW ? lookup(PCS_DERATE, c) : 1)),
    blockAcMW: new Float32Array(pack.blocks).fill(startBlockMW),
    tables: tablesOf(p),
    params: pack.params,
    offset: pack.offset,
    soc: Float32Array.from(pack.soc),
    temp: Float32Array.from(pack.temp),
    volt: Float32Array.from(pack.volt),
    v1,
    v2,
    rackCurrent: Float32Array.from(pack.rackCurrent),
    rackHeat: new Float32Array(pack.rackCurrent.length),
    rackLimit: [...pack.rackLimit],
    climate: inputs.climate ?? null,
    /** Cooling supply of each block above its set point, K, and each rack's coolant or air above the supply. */
    supplyRise: new Float32Array(pack.blocks),
    rackCoolantC: Float32Array.from(pack.rackCoolantC),
    tS: 0,
    requestMW: inputs.power ?? 0,
    actualMW: inputs.power ?? 0,
    chargedMWh: 0,
    dischargedMWh: 0,
    heatMWh: 0,
    limitedS: 0,
    history: [] as SimSample[],
  }
  sim.history.push(sampleOf(sim))
  return sim
}
export type PlantSim = ReturnType<typeof createSim>

/** A fault that appears (or clears) while the plant runs: the cells keep their state, their parameters change. */
export function setSimFaults(sim: PlantSim, faults: readonly Fault[]) {
  sim.params = packParams(sim.plant, sim.params.blocks, faults, sim.params.soh)
}

/** One step of at most a minute or so at a fixed AC power request (MW, positive discharge). */
export function stepSim(sim: PlantSim, acMW: number, dtS: number) {
  const { plant, p, params, tables } = sim
  const { blocks, racks, modules, cells, perRack, capF, resF, extraW, runCoolOf } = params
  const cooling = COOLING[plant.module.cooling]
  const mass = plant.cell.massKg
  const leakWK = 0.03 * mass
  const ambientC = 25 + sim.offset
  updateCooling(sim, dtS)
  const rated = plant.cell.maxC * p.ah
  const entropic = p.b.entropicMVK / 1000
  const e1 = Math.exp(-dtS / p.b.fastTauS)
  const e2 = Math.exp(-dtS / p.b.slowTauS)
  const acBlock = acMW / blocks
  // Each block asks its converter for its share; a hot converter gives only what its derate allows.
  const ratingMW = plant.pcs.ratedKVA / 1000
  const blockAc = Float32Array.from({ length: blocks }, (_, b) => {
    const allowed = ratingMW ? sim.pcsLimit[b] * ratingMW : Math.abs(acBlock)
    return Math.sign(acBlock) * Math.min(Math.abs(acBlock), allowed)
  })
  const blockRackW = Float32Array.from(blockAc, (ac) => (dcOf(plant, ac) * 1e6) / racks)
  const blockDcW = new Float32Array(blocks)
  const source = new Float32Array(perRack)
  const res = new Float32Array(perRack)
  const ocv = new Float32Array(perRack)
  const r1 = new Float32Array(perRack)
  const r2 = new Float32Array(perRack)
  const heat = new Float32Array(perRack)
  const before = new Float32Array(perRack)
  let heatW = 0
  let limitedAny = false

  for (let k = 0; k < blocks * racks; k++) {
    const base = k * perRack
    const rackW = blockRackW[Math.floor(k / racks)]
    let e = 0
    let rSum = 0
    let chargeA = rated
    let dischargeA = rated
    let chargeBy: LimitReason = 'rate'
    let dischargeBy: LimitReason = 'rate'
    for (let j = 0; j < perRack; j++) {
      const i = base + j
      const si = socAt(sim.soc[i])
      const ti = tempAt(sim.temp[i])
      const f = tables.socR[si] * tables.tempR[ti] * resF[i]
      ocv[j] = ocvFrom(tables.ocv, sim.soc[i])
      r1[j] = p.r1 * f
      r2[j] = p.r2 * f
      source[j] = ocv[j] - sim.v1[i] * e1 - sim.v2[i] * e2
      res[j] = p.r0 * f + r1[j] * (1 - e1) + r2[j] * (1 - e2)
      e += source[j]
      rSum += res[j]
      const tc = rated * tables.charge[ti]
      const td = rated * tables.discharge[ti]
      const vc = sim.soc[i] >= 100 ? 0 : Math.max(0, (plant.cell.useMaxV - source[j]) / res[j])
      const vd = sim.soc[i] <= 0 ? 0 : Math.max(0, (source[j] - plant.cell.useMinV) / res[j])
      if (tc < chargeA) { chargeA = tc; chargeBy = 'temperature' }
      if (vc < chargeA) { chargeA = vc; chargeBy = 'voltage' }
      if (td < dischargeA) { dischargeA = td; dischargeBy = 'temperature' }
      if (vd < dischargeA) { dischargeA = vd; dischargeBy = 'voltage' }
    }
    const disc = e * e - 4 * rSum * rackW
    const want = disc > 0 ? (e - Math.sqrt(disc)) / (2 * rSum) : e / (2 * rSum)
    let current = want
    let limit: LimitReason | null = null
    if (want > dischargeA) { current = dischargeA; limit = dischargeBy }
    else if (want < -chargeA) { current = -chargeA; limit = chargeBy }
    sim.rackCurrent[k] = current
    sim.rackLimit[k] = limit
    if (limit) limitedAny = true

    const coolWK = cooling.wKkg * mass * runCoolOf[k]
    const coolantC = sim.rackCoolantC[k]
    const ah = (current * dtS) / 3600
    let rackV = 0
    let rackHeat = 0
    for (let j = 0; j < perRack; j++) {
      const i = base + j
      const v = source[j] - res[j] * current
      sim.volt[i] = v
      rackV += v
      sim.v1[i] = sim.v1[i] * e1 + r1[j] * current * (1 - e1)
      sim.v2[i] = sim.v2[i] * e2 + r2[j] * current * (1 - e2)
      const taken = current < 0 ? ah * p.b.coulombic : ah
      sim.soc[i] = Math.min(100, Math.max(0, sim.soc[i] - (taken / (p.ah * capF[i])) * 100))
      heat[j] = current * (ocv[j] - v) - current * (sim.temp[i] + KELVIN) * entropic + extraW[i]
      heatW += heat[j]
      rackHeat += heat[j]
      before[j] = sim.temp[i]
    }
    // Each cell relaxes towards the level its heat, the cooling, the air and its two neighbours (as they were at the
    // start of the step) would hold it at: exact for its own terms, so any step length stays stable.
    for (let m = 0; m < modules; m++)
      for (let c = 0; c < cells; c++) {
        const j = m * cells + c
        let sum = coolWK * coolantC + leakWK * ambientC + heat[j]
        let g = coolWK + leakWK
        if (c > 0) { sum += CONDUCTION_WK * before[j - 1]; g += CONDUCTION_WK }
        if (c < cells - 1) { sum += CONDUCTION_WK * before[j + 1]; g += CONDUCTION_WK }
        const settle = sum / g
        sim.temp[base + j] = settle + (before[j] - settle) * Math.exp((-g * dtS) / (mass * p.b.heatJkgK))
      }
    blockDcW[Math.floor(k / racks)] += rackV * current
    sim.rackHeat[k] = rackHeat
  }

  // Back to the AC side through each block's converter; its losses warm its heat sink, which sets what it allows next.
  const ambient = simAmbient(sim)
  const sinkRelax = 1 - Math.exp(-dtS / PCS_SINK_TAU_S)
  let ac = 0
  for (let b = 0; b < blocks; b++) {
    const dcMW = blockDcW[b] / 1e6
    const eff = pcsEfficiency(plant, blockAc[b])
    const blockAcMW = dcMW >= 0 ? dcMW * eff : dcMW / eff
    sim.blockAcMW[b] = blockAcMW
    ac += blockAcMW
    const target = ambient + PCS_SINK_KKW * params.pcsSinkFactor[b] * Math.abs(dcMW - blockAcMW) * 1000
    sim.pcsSinkC[b] += (target - sim.pcsSinkC[b]) * sinkRelax
    sim.pcsLimit[b] = ratingMW ? lookup(PCS_DERATE, sim.pcsSinkC[b]) : 1
  }
  sim.requestMW = acMW
  sim.actualMW = ac
  if (ac > 0) sim.dischargedMWh += (ac * dtS) / 3600
  else sim.chargedMWh -= (ac * dtS) / 3600
  sim.heatMWh += (heatW * dtS) / 3600 / 1e6
  if (limitedAny) sim.limitedS += dtS
  sim.tS += dtS
}

/** Supply rise time of the cooling loop when the unit falls short (or catches up), s. */
const LOOP_TAU_S = 600
/** Time the loop and container air of a block with its cooling unit stopped take to follow its cells, s. */
const STOPPED_TAU_S = 1800
/** Mean cell temperature of one block, °C. */
function blockMeanTemp(sim: PlantSim, block: number) {
  const { racks, perRack } = sim.params
  const from = block * racks * perRack, to = from + racks * perRack
  let sum = 0
  for (let i = from; i < to; i++) sum += sim.temp[i]
  return sum / (to - from)
}
/** Each block's cooling: the load of the hour against the capacity, and the zones the racks sit in. */
function updateCooling(sim: PlantSim, dtS: number) {
  const { blocks, racks } = sim.params
  const setC = COOLING[sim.plant.module.cooling].setC
  const ambientC = sim.climate ? sim.climate.ambientAt(sim.tS) : 25
  const sun = sim.climate ? (sim.climate.sunAt ?? ((tS: number) => sunAt((tS / 3600) % 24)))(sim.tS) : 0
  const relax = 1 - Math.exp(-dtS / LOOP_TAU_S)
  const stoppedRelax = 1 - Math.exp(-dtS / STOPPED_TAU_S)
  for (let b = 0; b < blocks; b++) {
    const heat = sim.rackHeat.subarray(b * racks, (b + 1) * racks)
    let cellsW = 0
    for (let r = 0; r < racks; r++) cellsW += heat[r]
    if (sim.params.hvacOff[b] === 1) {
      // A stopped cooling unit takes no heat away: the loop and the container air drift towards the block's cells, and
      // never below the still air of the closed block, as the HVAC panel shows (supply about a kelvin under the block).
      // Slower than a running unit falling short, as the container's own mass warms with it.
      // The racks' coolant sits above the supply by what the loop carries from rack to rack; it is the coolant that
      // follows the cells, or the loop would warm them and chase itself up.
      const carried = zoneTemps(sim.plant, 0, heat).rackC
      const rise = carried.reduce((sum, c) => sum + c, 0) / carried.length
      const target = Math.max(blockMeanTemp(sim, b) - 1 - rise, stillAirC(ambientC, sun)) - setC
      sim.supplyRise[b] += (target - sim.supplyRise[b]) * stoppedRelax
    } else if (sim.climate) {
      const target = supplyTarget(sim.plant, cellsW, ambientC, sun, sim.climate.capacityFactor).supplyC - setC
      sim.supplyRise[b] += (target - sim.supplyRise[b]) * relax
    } else if (sim.supplyRise[b] !== 0) sim.supplyRise[b] -= sim.supplyRise[b] * relax
    const zones = zoneTemps(sim.plant, setC + sim.offset + sim.supplyRise[b], heat).rackC
    for (let r = 0; r < racks; r++) sim.rackCoolantC[b * racks + r] = zones[r]
  }
}

/**
 * Run through a span with a power request that may change over time; records a sample every five minutes. The request
 * may read the plant as it runs (an energy management system does); `onStep` hears of each step once it is taken,
 * with the time it started at.
 */
export function advanceSim(sim: PlantSim, request: (tS: number) => number, spanS: number, maxStepS = 30, onStep?: (sim: PlantSim, fromS: number, dtS: number) => void) {
  const steps = Math.max(1, Math.ceil(spanS / maxStepS))
  const dt = spanS / steps
  for (let s = 0; s < steps; s++) {
    const before = Math.floor(sim.tS / SAMPLE_S), from = sim.tS
    stepSim(sim, request(sim.tS), dt)
    onStep?.(sim, from, dt)
    if (Math.floor(sim.tS / SAMPLE_S) > before) sim.history.push(sampleOf(sim))
  }
  const from = sim.tS - KEEP_S
  if (sim.history.length && sim.history[0].tS < from) sim.history = sim.history.filter((sample) => sample.tS >= from)
}

const median = (values: number[]) => {
  const sorted = [...values].sort((a, b) => a - b)
  return sorted[sorted.length >> 1]
}

/** Mean state of charge of the cells, %. */
export function simSoc(sim: PlantSim) {
  let sum = 0
  for (let i = 0; i < sim.soc.length; i++) sum += sim.soc[i]
  return sum / sim.soc.length
}

/** Plant-level readings from the cells, as a monitoring system would report them. */
export function simReadings(sim: PlantSim) {
  const { perRack, blocks, racks } = sim.params
  let socSum = 0
  const rackTemps: number[] = []
  for (let k = 0; k < blocks * racks; k++) {
    let t = 0
    for (let j = 0; j < perRack; j++) {
      socSum += sim.soc[k * perRack + j]
      t += sim.temp[k * perRack + j]
    }
    rackTemps.push(t / perRack)
  }
  return { battery: sim.actualMW, soc: socSum / sim.soc.length, rack: median(rackTemps) }
}

function sampleOf(sim: PlantSim): SimSample {
  const readings = simReadings(sim)
  let maxT = Number.NEGATIVE_INFINITY
  let minV = Number.POSITIVE_INFINITY
  let maxV = Number.NEGATIVE_INFINITY
  for (let i = 0; i < sim.temp.length; i++) {
    if (sim.temp[i] > maxT) maxT = sim.temp[i]
    if (sim.volt[i] < minV) minV = sim.volt[i]
    if (sim.volt[i] > maxV) maxV = sim.volt[i]
  }
  return {
    tS: sim.tS, requestMW: sim.requestMW, actualMW: sim.actualMW, soc: readings.soc, rackTemp: readings.rack,
    maxCellTemp: maxT, minCellV: minV, maxCellV: maxV, limitedRacks: sim.rackLimit.filter(Boolean).length,
    ambientC: simAmbient(sim), supplyC: COOLING[sim.plant.module.cooling].setC + Math.max(...sim.supplyRise),
  }
}

/** Outdoor temperature now, °C (25 without a site). */
export const simAmbient = (sim: PlantSim) => (sim.climate ? sim.climate.ambientAt(sim.tS) : 25)

/** The running plant in the shape the summaries read, so the scene, panel and alarms show it unchanged. */
export function simPack(sim: PlantSim): Pack {
  const { blocks, racks, modules, cells } = sim.params
  const limited = sim.rackLimit.filter((reason): reason is LimitReason => reason !== null)
  return {
    blocks, racks, modules, cells,
    soc: sim.soc, volt: sim.volt, temp: sim.temp, rackCurrent: sim.rackCurrent, rackLimit: sim.rackLimit,
    blockHeatW: blockSums(sim.rackHeat, blocks, racks),
    requestMW: dcOf(sim.plant, sim.requestMW / blocks) * blocks,
    actualMW: sim.actualMW,
    limitedRacks: limited.length,
    limitedBy: limited.length ? mostCommon(limited) : null,
    rackCoolantC: sim.rackCoolantC,
    offset: sim.offset, params: sim.params,
    pcsSinkC: sim.pcsSinkC, blockAcMW: sim.blockAcMW,
  }
}

/** Running totals: energy in and out at the AC side, heat in the cells, and how long a rack was held back. */
export function simTotals(sim: PlantSim) {
  const nameplate = ratings(sim.plant).plantMWh
  return {
    chargedMWh: sim.chargedMWh,
    dischargedMWh: sim.dischargedMWh,
    heatMWh: sim.heatMWh,
    limitedH: sim.limitedS / 3600,
    cycles: nameplate ? sim.dischargedMWh / nameplate : 0,
  }
}
