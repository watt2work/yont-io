import { cellBehaviour, type Plant, ratings } from '../1-equipment'
import type { SimSample } from './sim'

// Layer 3 · Calculations. The usage data a battery passport carries for an industrial (stationary) battery: state of
// health, cycles and energy throughput, time spent at each temperature and state of charge, time in extreme
// temperatures (and charging there), and negative events. The EU Batteries Regulation (EU) 2023/1542 asks for data
// "resulting from its use" (Annex XIII, point 4) and the state-of-health parameters of Annex VII; the grouping here
// follows that reading and must be checked against the current consolidated text before it is relied on.

/** Temperatures counted as extreme, °C: below freezing, and above the band where the cells still give full power. */
export const PASSPORT_LIMITS = { coldC: 0, hotC: 45, chargeLowC: 15, chargeHighC: 40 }

/** A negative event as the passport counts it: when, what and how serious. */
export type PassportEvent = { at: string; kind: string; level: 'warning' | 'critical' }

export type UsageInputs = {
  plant: Plant
  /** Plant state of health, %. */
  soh: number
  /** Five-minute log of the plant (the time simulation's history, or field data in the same shape). */
  history: readonly SimSample[]
  /** Totals since the log began. */
  totals: { chargedMWh: number; dischargedMWh: number; cycles: number }
  /** Equivalent full cycles before the log began (the age set on the scenario), added to the log's. */
  priorCycles?: number
  events?: readonly PassportEvent[]
}

const TEMP_BANDS: [number, number][] = [[-40, 0], [0, 15], [15, 25], [25, 35], [35, 45], [45, 80]]
const SOC_BANDS: [number, number][] = [[0, 10], [10, 30], [30, 50], [50, 70], [70, 90], [90, 100.001]]

export function usageData(inputs: UsageInputs) {
  const { plant, soh, history, totals } = inputs
  const r = ratings(plant)
  const hours = (from: number, to: number, pick: (s: SimSample) => number, only: (s: SimSample) => boolean = () => true) => {
    let sum = 0
    for (let i = 1; i < history.length; i++) {
      const s = history[i]
      const v = pick(s)
      if (v >= from && v < to && only(s)) sum += (s.tS - history[i - 1].tS) / 3600
    }
    return sum
  }
  const spanH = history.length > 1 ? (history[history.length - 1].tS - history[0].tS) / 3600 : 0
  const charging = (s: SimSample) => s.actualMW < -0.02 * r.plantMW
  const L = PASSPORT_LIMITS
  const events = inputs.events ?? []
  const byKind: Record<string, number> = {}
  for (const event of events) byKind[event.kind] = (byKind[event.kind] ?? 0) + 1
  const lost = Math.max(0, 100 - soh)
  // Round trip over the log, counting the change in stored energy on the side it came from, so a log that ends
  // emptier (or fuller) than it began does not flatter (or punish) the efficiency.
  const roundTrip = () => {
    const storedMWh = history.length > 1 ? ((history[history.length - 1].soc - history[0].soc) / 100) * r.plantMWh * (soh / 100) : 0
    const into = totals.chargedMWh + Math.max(0, -storedMWh)
    const out = totals.dischargedMWh + Math.max(0, storedMWh)
    return into > 0.01 && out > 0.01 ? (out / into) * 100 : null
  }
  return {
    stateOfHealth: {
      sohPct: soh,
      ratedMWh: r.plantMWh,
      remainingMWh: (r.plantMWh * soh) / 100,
      ratedMW: r.plantMW,
      /** Internal resistance against new, from the ageing model's growth with capacity lost, %. */
      resistancePct: 100 + cellBehaviour(plant.cell).resistanceGrowth * lost,
    },
    throughput: {
      equivalentCycles: (inputs.priorCycles ?? 0) + totals.cycles,
      ratedCycles: plant.cell.cycles,
      chargedMWh: totals.chargedMWh,
      dischargedMWh: totals.dischargedMWh,
      roundTripPct: roundTrip(),
    },
    temperature: {
      bands: TEMP_BANDS.map(([from, to]) => ({ from, to, hours: hours(from, to, (s) => s.rackTemp) })),
      hoursCold: hours(-80, L.coldC, (s) => s.maxCellTemp),
      hoursHot: hours(L.hotC, 200, (s) => s.maxCellTemp),
      chargingOutsideH: hours(-80, L.chargeLowC, (s) => s.maxCellTemp, charging) + hours(L.chargeHighC, 200, (s) => s.maxCellTemp, charging),
      maxCellC: history.length ? Math.max(...history.map((s) => s.maxCellTemp)) : null,
    },
    stateOfCharge: {
      bands: SOC_BANDS.map(([from, to]) => ({ from, to: Math.min(100, to), hours: hours(from, to, (s) => s.soc) })),
      meanPct: history.length ? history.reduce((a, s) => a + s.soc, 0) / history.length : null,
    },
    negativeEvents: { count: events.length, critical: events.filter((e) => e.level === 'critical').length, byKind },
    logSpanH: spanH,
  }
}
export type UsageData = ReturnType<typeof usageData>
