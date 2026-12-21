import { type CellModel, cellBehaviour, type Plant, ratings } from '../1-equipment'
import type { SimSample } from './sim'

// Layer 3 · Calculations. How cells wear out: a semi-empirical model of the kind used in project studies.
//
//   capacity lost = calendar part + cycle part
//   calendar part = k(T, SOC) · √t          slows with time; faster when warm and when kept full
//   cycle part    = Σ (30 % / rated cycles) · f(DoD) · f(C-rate) · f(T) per equivalent full cycle
//
// The cycle part is calibrated so the rated cycle count (to 70 %, at the reference conditions) comes out of it.
// Resistance grows with the capacity lost. Values are generic for the chemistry; a warranty or test report should
// replace them.

/** How the plant is used: the stress the ageing model sees. */
export type Duty = {
  /** Equivalent full cycles a day. */
  cyclesPerDay: number
  /** Typical depth of one cycle, %. */
  dod: number
  /** Average state of charge over time, %. */
  meanSoc: number
  /** Average cell temperature, °C. */
  cellTempC: number
  /** Typical charge or discharge rate while working, C. */
  cRate: number
}

/** A daily cycle beside solar on a liquid-cooled plant. */
export const TYPICAL_DUTY: Duty = { cyclesPerDay: 1, dod: 85, meanSoc: 50, cellTempC: 28, cRate: 0.25 }

const GAS = 8.314
const REF_K = 298.15

/** The stress factors for one duty, so the rest is simple sums. */
export function agingRates(cell: CellModel, duty: Duty) {
  const b = cellBehaviour(cell)
  const tK = duty.cellTempC + 273.15
  const calendarT = Math.exp((b.calendarJmol / GAS) * (1 / REF_K - 1 / tK))
  const calendarSoc = Math.max(0.2, 1 + (b.calendarSocSlope * (duty.meanSoc - 50)) / 50)
  // Above 25 °C side reactions speed up; below about 15 °C charging starts to plate lithium.
  const cycleT = Math.max(1, Math.exp((b.cycleJmol / GAS) * (1 / REF_K - 1 / tK))) + 0.6 * Math.max(0, (15 - duty.cellTempC) / 10) ** 2
  const dodF = 0.6 + 0.4 * Math.min(1, Math.max(0, duty.dod / 100))
  const cF = 0.7 + 0.6 * Math.min(2, Math.max(0, duty.cRate / Math.max(0.01, cell.maxC)))
  return {
    /** Calendar loss coefficient, % per √year. */
    calendar: b.calendarPct * calendarT * calendarSoc,
    /** Cycle loss, % per equivalent full cycle. */
    perCycle: (30 / Math.max(1, cell.cycles)) * dodF * cF * cycleT,
    resistanceGrowth: b.resistanceGrowth,
  }
}

export type AgingPoint = { year: number; soh: number; calendarLoss: number; cycleLoss: number; resistancePct: number; cycles: number }

/** State of health over the years for a steady duty, month by month; years to 80 % and 70 % if reached. */
export function agingProjection(cell: CellModel, duty: Duty, years = 20) {
  const rates = agingRates(cell, duty)
  const points: AgingPoint[] = []
  const at = (year: number) => {
    const calendarLoss = rates.calendar * Math.sqrt(year)
    const cycles = duty.cyclesPerDay * 365 * year
    const cycleLoss = rates.perCycle * cycles
    const soh = Math.max(0, 100 - calendarLoss - cycleLoss)
    return { year, soh, calendarLoss, cycleLoss, resistancePct: 100 + rates.resistanceGrowth * (100 - soh), cycles }
  }
  for (let month = 0; month <= years * 12; month++) points.push(at(month / 12))
  // Year at which the health first reaches a level, found by halving between months.
  const reach = (level: number) => {
    const i = points.findIndex((point) => point.soh <= level)
    if (i < 1) return null
    let lo = points[i - 1].year
    let hi = points[i].year
    for (let k = 0; k < 30; k++) {
      const mid = (lo + hi) / 2
      if (at(mid).soh > level) lo = mid
      else hi = mid
    }
    return hi
  }
  return { points, rates, at, to80: reach(80), to70: reach(70) }
}

/** Plant health after some years of a duty, % (the starting point for the pack model). */
export const sohAfter = (cell: CellModel, duty: Duty, years: number) => agingProjection(cell, duty, Math.max(1, Math.ceil(years))).at(years)

/** Years to 70 % at a typical duty with this many cycles a day. */
export const lifeEstimate = (cell: CellModel, cyclesPerDay: number) =>
  agingProjection(cell, { ...TYPICAL_DUTY, cyclesPerDay }, 40).to70 ?? 40

/** The duty a run of the time simulation shows: cycles, depth, average charge, temperature and rate. */
export function dutyOf(samples: readonly SimSample[], plant: Plant): Duty | null {
  if (samples.length < 2) return null
  const spanS = samples[samples.length - 1].tS - samples[0].tS
  if (spanS < 6 * 3600) return null
  const { plantMWh, plantMW } = ratings(plant)
  let dischargedMWh = 0
  let activeMW = 0
  let activeS = 0
  for (let i = 1; i < samples.length; i++) {
    const dt = samples[i].tS - samples[i - 1].tS
    const mw = samples[i].actualMW
    if (mw > 0) dischargedMWh += (mw * dt) / 3600
    if (Math.abs(mw) > 0.02 * plantMW) { activeMW += Math.abs(mw) * dt; activeS += dt }
  }
  const socs = samples.map((s) => s.soc)
  const mean = (values: number[]) => values.reduce((a, b) => a + b, 0) / values.length
  return {
    cyclesPerDay: plantMWh ? dischargedMWh / plantMWh / (spanS / 86400) : 0,
    dod: Math.max(...socs) - Math.min(...socs),
    meanSoc: mean(socs),
    cellTempC: mean(samples.map((s) => s.rackTemp)),
    cRate: activeS && plantMWh ? activeMW / activeS / plantMWh : 0,
  }
}
