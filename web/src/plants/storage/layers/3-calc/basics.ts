import type { CellModel } from '../1-equipment'

// Layer 3 · Calculations. The basic battery quantities, each a plain formula an operator can check by hand.

/** State of energy: energy available now, from charge, health and nameplate energy (MWh). */
export const soe = (socPct: number, sohPct: number, nameplateMWh: number) => (nameplateMWh * (sohPct / 100) * socPct) / 100

/** State of health: capacity measured in a full test cycle against the starting capacity (%). */
export const soh = (measuredMWh: number, startMWh: number) => (startMWh ? (measuredMWh / startMWh) * 100 : 0)

/** Depth of discharge of a cycle between two charge levels (%). */
export const dod = (fromSocPct: number, toSocPct: number) => Math.abs(fromSocPct - toSocPct)

/** C-rate: power over energy (1/h). 0.5 C empties a full battery in two hours. */
export const cRate = (powerMW: number, energyMWh: number) => (energyMWh ? Math.abs(powerMW) / energyMWh : 0)

/** Round-trip efficiency: energy given back over energy taken in, both at the same meter (%). */
export const rte = (dischargedMWh: number, chargedMWh: number) => (chargedMWh ? (dischargedMWh / chargedMWh) * 100 : 0)

/** Equivalent full cycles: discharged energy over nameplate energy. */
export const efc = (dischargedMWh: number, nameplateMWh: number) => (nameplateMWh ? dischargedMWh / nameplateMWh : 0)

/** Hours to empty or fill at a constant power. */
export const hoursAt = (energyMWh: number, powerMW: number) => (powerMW ? energyMWh / Math.abs(powerMW) : Number.POSITIVE_INFINITY)

/**
 * A simple life estimate: cycle ageing from the rated cycle count plus calendar ageing, both linear to end of life.
 * Real ageing depends on temperature, depth and rate; this is a first estimate, not a warranty figure.
 */
export function lifeYears(cell: CellModel, cyclesPerDay: number, calendarYears = 20) {
  const cycleYears = cyclesPerDay > 0 ? cell.cycles / (cyclesPerDay * 365) : Number.POSITIVE_INFINITY
  return 1 / (1 / cycleYears + 1 / calendarYears)
}

/** Capacity left after some years, falling linearly from 100 % to the end-of-life level. */
export const capacityAfter = (years: number, life: number, endOfLifePct = 70) =>
  Math.max(endOfLifePct, 100 - ((100 - endOfLifePct) * years) / life)
