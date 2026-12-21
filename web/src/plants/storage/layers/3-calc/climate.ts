import { COOLING, type Plant, ratings } from '../1-equipment'
import { altitudeFactor, type SiteProfile } from '../2-grid'
import { ENVELOPE_KWK, hvacCapacity, hvacCop, INTERNAL_KW, SHORTFALL_KKW, SOLAR_KW } from './bos'
import { CHARGE_DERATE, cellEnv, cellParams, DISCHARGE_DERATE, lookup, resistanceFactor, restingCell, simulateCell } from './model'

// Layer 3 · Calculations. What the weather does to the plant: how warm the cells sit at each outdoor temperature,
// with the block's cooling and heater doing what they can, and the power and energy left at that temperature.
// It is a steady estimate at rated power, for planning; the time simulation follows the same physics hour by hour.

/** Cells of one block. */
const cellsPerBlock = (plant: Plant) => plant.racksPerBlock * plant.rack.modules * plant.module.series * plant.module.parallel

/** Heat from the cells of one block at a power (MW AC, the share of one block), kW, at a cell temperature. */
export function blockCellHeatKW(plant: Plant, blockMW: number, cellC: number) {
  const p = cellParams(plant.cell)
  const n = cellsPerBlock(plant)
  const amps = (Math.abs(blockMW) * 1e6) / n / plant.cell.nominalV
  const ohms = (p.r0 + p.r1 + p.r2) * resistanceFactor(p, 50, cellC)
  return (n * amps * amps * ohms) / 1000
}

export type ClimatePoint = {
  ambientC: number
  /** Cells at rest (waiting for a dispatch) and running at rated power, °C. */
  idleC: number
  cellC: number
  /** Cooling supply while running at rated power, °C. */
  supplyC: number
  /** Cooling capacity at this temperature (altitude included) and the heat it has to remove while running, kW per block. */
  capacityKW: number
  loadKW: number
  /** Electricity the block's cooling or heater draws, at rest and running, kW. */
  idleKW: number
  hvacKW: number
  /** The heater works at rest. */
  heating: boolean
  /** Share of rated plant power the management system allows, charging and discharging, %: the tighter of the start
   * of a dispatch (cells at rest) and the running state. */
  chargePct: number
  dischargePct: number
  /** Energy one rated discharge gives at this temperature, starting from rest, against 25 °C, %. */
  energyPct: number
}

/**
 * One outdoor temperature, in two states of a block. At rest the cells make no heat: the heater holds the set point
 * in the cold while it can, the cooling covers the walls and the sun in the heat. Running at rated power the cells'
 * heat comes on top: the cooling holds its set point while it keeps up, then its supply drifts up with the shortfall;
 * in a hard frost the heater makes up what the cells' own heat does not.
 */
export function climatePoint(plant: Plant, site: Pick<SiteProfile, 'altitudeM'>, ambientC: number, energy = true): ClimatePoint {
  const r = ratings(plant)
  const blockMW = r.plantMW / Math.max(1, plant.blocks)
  const cooling = COOLING[plant.module.cooling]
  const setC = cooling.setC
  const p = cellParams(plant.cell)
  const n = cellsPerBlock(plant)
  const coolKW = (cooling.wKkg * plant.cell.massKg * n) / 1000
  const capacityKW = hvacCapacity(plant.hvac, ambientC) * altitudeFactor(site.altitudeM)
  const cop = hvacCop(plant.hvac, ambientC)
  const heaterKW = plant.hvac.heatingKW
  const sun = ambientC > 15 ? SOLAR_KW : 0
  // Heat the block gains besides the cells (negative: it loses heat to the cold outside), kW.
  const gainKW = INTERNAL_KW + ENVELOPE_KWK * (ambientC - setC) + sun
  const settle = (cellsKW: number) => {
    const net = cellsKW + gainKW
    if (net <= 0) {
      const heat = Math.min(heaterKW, -net)
      // Short of heater the block settles where its heat meets the walls' loss.
      const supplyC = -net <= heaterKW ? setC : ambientC + (heaterKW + INTERNAL_KW + cellsKW + sun) / ENVELOPE_KWK
      return { supplyC, loadKW: 0, electricKW: heat }
    }
    return { supplyC: setC + Math.max(0, net - capacityKW) * SHORTFALL_KKW, loadKW: net, electricKW: Math.min(net, capacityKW) / cop }
  }
  const idle = settle(0)
  let cellC = setC
  let run = settle(0)
  for (let pass = 0; pass < 3; pass++) {
    const cellsKW = blockCellHeatKW(plant, blockMW, cellC)
    run = settle(cellsKW)
    cellC = run.supplyC + cellsKW / coolKW
  }
  const idleC = idle.supplyC
  // The rate a cell may take or give at its temperature, against the rate the plant asks of it.
  const ask = Math.max(0.01, r.cRate)
  const share = (table: [number, number][]) => Math.min(100, ((Math.min(lookup(table, idleC), lookup(table, cellC)) * plant.cell.maxC) / ask) * 100)
  const dischargeEnergy = (startC: number, coolantC: number) => {
    const watts = ask * p.ah * plant.cell.nominalV
    const env = cellEnv(plant, p, { coolantC, ambientC: coolantC })
    return simulateCell(p, restingCell(100, startC), () => watts, (3 / ask) * 3600, env, 120).dischargedWh
  }
  return {
    ambientC, idleC, cellC, supplyC: run.supplyC, capacityKW, loadKW: run.loadKW,
    idleKW: idle.electricKW, hvacKW: run.electricKW, heating: idle.loadKW === 0 && idle.electricKW > 0,
    chargePct: share(CHARGE_DERATE),
    dischargePct: share(DISCHARGE_DERATE),
    energyPct: energy ? (dischargeEnergy(idleC, run.supplyC) / dischargeEnergy(setC, setC)) * 100 : 100,
  }
}

/** The plant across outdoor temperatures, from a hard frost to a heatwave, every 2.5 K. */
export function climateEnvelope(plant: Plant, site: Pick<SiteProfile, 'altitudeM'>, fromC = -40, toC = 55) {
  const points: ClimatePoint[] = []
  for (let t = fromC; t <= toC + 1e-9; t += 2.5) points.push(climatePoint(plant, site, t))
  return points
}

/** Hottest outdoor temperature at which the block's cooling still keeps up with rated power, °C. */
export function coolingLimitC(plant: Plant, site: Pick<SiteProfile, 'altitudeM'>) {
  let lo = -40
  let hi = plant.hvac.maxAmbientC
  const short = (t: number) => {
    const point = climatePoint(plant, site, t, false)
    return point.loadKW > point.capacityKW
  }
  if (!short(hi)) return hi
  if (short(lo)) return null
  for (let k = 0; k < 30; k++) {
    const mid = (lo + hi) / 2
    if (short(mid)) hi = mid
    else lo = mid
  }
  return lo
}

/**
 * The cooling and heating sizing check for a site: heat load at the hottest design hour against the capacity left
 * there, and the heater against the walls' loss at the coldest.
 */
export function hvacCheck(plant: Plant, site: SiteProfile) {
  const hot = climatePoint(plant, site, site.designHotC, false)
  const cold = climatePoint(plant, site, site.designColdC, false)
  const setC = COOLING[plant.module.cooling].setC
  const heatNeedKW = Math.max(0, ENVELOPE_KWK * (setC - site.designColdC) - INTERNAL_KW)
  return {
    hot, cold,
    coolingOk: hot.capacityKW >= hot.loadKW,
    marginPct: hot.capacityKW ? ((hot.capacityKW - hot.loadKW) / hot.capacityKW) * 100 : -100,
    limitC: coolingLimitC(plant, site),
    heatNeedKW,
    heatingOk: plant.hvac.heatingKW >= heatNeedKW,
  }
}
