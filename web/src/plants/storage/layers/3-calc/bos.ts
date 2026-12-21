import { CONTROL_LOAD_KW, COOLING, derivedQuantities, type HvacModel, type Plant } from '../1-equipment'
import { type CellInputs, packFor, unitTemp } from './battery'
import type { Fault } from './faults'

// Layer 3 · Calculations. The balance of system as a monitoring system would read it: the cooling unit of each block
// (load, capacity, power draw), its fire detectors, the data link to it, and the auxiliary supply with its UPS.

/** Heat that reaches a 20 ft container besides the cells: controls and lighting, and through the walls, kW. */
export const INTERNAL_KW = 0.6
/** Insulated container wall: heat let through per kelvin between outside and inside, kW/K. */
export const ENVELOPE_KWK = 0.12
/** Sun on the roof and walls at midday, kW. */
export const SOLAR_KW = 0.8
/** Rise of the cooling supply per kW the unit is short of, K/kW: the loop warms until walls and racks take up the rest. */
export const SHORTFALL_KKW = 0.5

const has = (faults: readonly Fault[] | undefined, kind: Fault['kind'], block?: number) =>
  (faults ?? []).some((fault) => fault.kind === kind && (block === undefined || fault.block === block))

/** Cooling capacity at an outdoor temperature: a little more in cool air, less above the derating point, kW. */
export function hvacCapacity(hvac: HvacModel, ambientC: number) {
  const air = Math.min(1.2, 1 + 0.012 * (35 - ambientC))
  const hot = ambientC <= hvac.derateFromC ? 1 : Math.max(0, (hvac.maxAmbientC - ambientC) / (hvac.maxAmbientC - hvac.derateFromC))
  return hvac.coolingKW * air * hot
}
/** Coefficient of performance at an outdoor temperature: falls about 2 % per kelvin above 35 °C. */
export const hvacCop = (hvac: HvacModel, ambientC: number) => Math.max(1, hvac.cop * (1 - 0.02 * (ambientC - 35)))

/** A cooling unit with a fouled condenser coil (dust, pollen, leaves) or short of refrigerant: it still removes the heat,
 * but its coefficient of performance falls to this share. */
export const FOULED_COP = 0.55
/** Electricity a block's cooling unit draws to remove a heat load, kW: what it can remove, over its COP at this air. */
export function hvacElectricKW(hvac: HvacModel, loadKW: number, ambientC: number, fouled = false) {
  return Math.min(loadKW, hvacCapacity(hvac, ambientC)) / (hvacCop(hvac, ambientC) * (fouled ? FOULED_COP : 1))
}

/** Heat the cooling unit of one block must remove, kW: cells, controls, walls and sun. */
export function blockHeatLoad(cellsKW: number, ambientC: number, insideC: number, sun = 1) {
  return Math.max(0, cellsKW + INTERNAL_KW + ENVELOPE_KWK * (ambientC - insideC) + SOLAR_KW * sun)
}

export function bosView(inputs: CellInputs, block: number) {
  const { plant, faults } = inputs
  const ambientC = inputs.ambientC ?? 25
  const pack = packFor(inputs)
  const cellsKW = pack && block <= pack.blocks ? pack.blockHeatW[block - 1] / 1000 : 0
  const setC = COOLING[plant.module.cooling].setC
  const powered = !has(faults, 'aux-loss')
  const running = powered && !has(faults, 'hvac-fail', block)
  const capacityKW = hvacCapacity(plant.hvac, ambientC)
  const loadKW = blockHeatLoad(cellsKW, ambientC, 25)
  const blockTemp = unitTemp(inputs, { block })
  // The supply holds its set point while the unit keeps up; short of capacity, or stopped, it drifts up.
  const supplyC = running
    ? setC + Math.max(0, loadKW - capacityKW) * SHORTFALL_KKW
    : blockTemp === null ? setC + 6 : Math.max(setC, blockTemp - 1)
  // A venting cell gives off hydrogen and carbon monoxide well before smoke or flame.
  const venting = has(faults, 'fire', block)
  const gas = plant.fire.gasDetection
  const online = !has(faults, 'comms-loss', block)
  return {
    hvac: {
      running, capacityKW, loadKW, supplyC, setC,
      loadPct: capacityKW ? (loadKW / capacityKW) * 100 : null,
      powerKW: running ? hvacElectricKW(plant.hvac, loadKW, ambientC, has(faults, 'hvac-fouled', block)) : 0,
    },
    fire: {
      h2ppm: gas ? (venting ? 420 : 1) : null,
      coppm: gas ? (venting ? 140 : 2) : null,
      smoke: venting ? 1.6 : 0,
      status: (venting ? 'alarm' : 'normal') as 'alarm' | 'normal',
      cylinders: derivedQuantities(plant).cylindersPerBlock,
    },
    scada: { online, ageS: online ? plant.scada.pollS : (inputs.commsAgeS ?? 600), staleS: plant.scada.staleS },
  }
}
export type BosState = ReturnType<typeof bosView>

/** The plant's own consumption and the auxiliary supply behind it. */
export function auxView(inputs: CellInputs, blocks: number) {
  const { plant, faults } = inputs
  const powered = !has(faults, 'aux-loss')
  let hvacKW = 0
  for (let b = 1; b <= blocks; b++) hvacKW += bosView(inputs, b).hvac.powerKW
  const controlKW = CONTROL_LOAD_KW * blocks
  const loadKW = hvacKW + controlKW + 2
  // Without the auxiliary supply the UPS carries the controls, protection, fire and communication loads only.
  const upsLeftPct = powered ? 100 : 60
  const upsMin = (plant.aux.upsKWh * (upsLeftPct / 100) * 60) / Math.max(0.1, Math.min(plant.aux.upsKW, controlKW))
  return {
    powered, hvacKW, controlKW, loadKW,
    loadPct: plant.aux.transformerKVA ? (loadKW / (plant.aux.transformerKVA * 0.9)) * 100 : null,
    upsLeftPct, upsMin: powered ? null : upsMin,
  }
}

/** Is a plant's cooling enough for its blocks at an outdoor temperature? Heat at full power against capacity. */
export function hvacSizing(plant: Plant, cellsKWAtFull: number, ambientC: number) {
  const loadKW = blockHeatLoad(cellsKWAtFull, ambientC, 25)
  const capacityKW = hvacCapacity(plant.hvac, ambientC)
  return { loadKW, capacityKW, ok: capacityKW >= loadKW, marginPct: capacityKW ? ((capacityKW - loadKW) / capacityKW) * 100 : -100 }
}
