import { inverterIndex, invertersOnStation, type Plant } from '../1-equipment'
import { CONDITION_RULES, type Finding, HEATSINK_HOT_C, OIL_HOT_C, RULE_CASE } from './detect'
import { type DaySeries, ISO_TRIP_KOHM, STEP_HOURS } from './series'

// Layer 3 · Calculation. What a finding costs and how much it matters, so the list can be read from the top. The costs
// are the energy the plant should have delivered in the window and did not, taken against the healthy-plant model.

/** Urgent and high are told by the energy lost; data issues (nothing arrives) and the grid's own limit are kept apart,
 *  because neither is a loss of the plant's own making. */
export type Urgency = 'urgent' | 'high' | 'watch' | 'data' | 'grid'
export const URGENCIES: readonly Urgency[] = ['urgent', 'high', 'watch', 'data', 'grid']
/** Against the time asked about: going on now, over, or not yet begun. */
export type Standing = 'ongoing' | 'ended' | 'later'

export type RankedFinding = Finding & {
  urgency: Urgency
  /** Energy not delivered in the window, kWh; 0 for data issues. */
  lossKwh: number
  standing: Standing
}

/** Energy lost, in kWh, from which a finding is urgent or high. Assumptions of this project. */
export const URGENT_KWH = 1000
export const HIGH_KWH = 250

/** Energy the plant, or the inverters of a unit, should have delivered in a window and did not, kWh. */
function shortfall(plant: Plant, day: DaySeries, reference: DaySeries, finding: Finding) {
  const inWindow = (s: number) => day.hours[s] >= finding.from && day.hours[s] < finding.to
  const inverters: number[] = []
  const strings = plant.stringsPerInverter
  switch (finding.rule) {
    case 'comm-loss': case 'insulation-low': case 'inverter-hot': case 'transformer-hot':
      return 0
    case 'station-offline': case 'station-underperformance': {
      const station = Number(finding.unitId.slice(2, 4))
      const first = inverterIndex(plant, station, 1)
      for (let k = 0; k < invertersOnStation(plant, station); k++) inverters.push(first + k)
      break
    }
    case 'plant-offline': case 'plant-wide-loss': case 'curtailment': case 'unflagged-limit': {
      let total = 0
      for (let s = 0; s < day.hours.length; s++) if (inWindow(s)) total += Math.max(0, reference.plantKw[s] - day.plantKw[s])
      return total * STEP_HOURS
    }
    default: {
      const at = day.ids.indexOf(finding.unitId.split('.').slice(0, 2).join('.'))
      if (at >= 0) inverters.push(at)
    }
  }
  let total = 0
  for (const i of inverters) {
    for (let s = 0; s < day.hours.length; s++) {
      if (!inWindow(s)) continue
      // A string is one of its inverter's strings, taken to lose what its ratio says it lost.
      total += finding.rule === 'string-fault' ? (reference.kw[i][s] / strings) * (1 - (finding.ratio ?? 0)) : Math.max(0, reference.kw[i][s] - day.kw[i][s])
    }
  }
  return total * STEP_HOURS
}

/** A warning about the condition of the equipment costs nothing yet; it is high when it is close to a fault. */
function conditionUrgency(finding: Finding): Urgency {
  const value = finding.value ?? 0
  switch (finding.rule) {
    case 'insulation-low': return value < 1.5 * ISO_TRIP_KOHM ? 'high' : 'watch'
    case 'inverter-hot': return value >= HEATSINK_HOT_C ? 'high' : 'watch'
    case 'transformer-hot': return value >= OIL_HOT_C ? 'high' : 'watch'
    default: return 'watch'
  }
}

/** The findings with their cost, urgency and standing at `now` (local solar hours), the most urgent first and, within an
 *  urgency, the costliest. */
export function rankFindings(plant: Plant, day: DaySeries, reference: DaySeries, findings: readonly Finding[], now: number): RankedFinding[] {
  const ranked = findings.map((finding): RankedFinding => {
    const lossKwh = shortfall(plant, day, reference, finding)
    const urgency: Urgency =
      finding.rule === 'comm-loss' ? 'data'
      : finding.rule === 'curtailment' ? 'grid'
      : CONDITION_RULES.has(finding.rule) ? conditionUrgency(finding)
      : lossKwh >= URGENT_KWH ? 'urgent' : lossKwh >= HIGH_KWH ? 'high' : 'watch'
    const standing: Standing = finding.to <= now ? 'ended' : finding.from > now ? 'later' : 'ongoing'
    return { ...finding, urgency, lossKwh, standing }
  })
  return ranked.sort((a, b) => URGENCIES.indexOf(a.urgency) - URGENCIES.indexOf(b.urgency) || b.lossKwh - a.lossKwh)
}

/** What the findings cost together. The plant's own losses and the grid's limits are totalled apart, and findings that
 *  cannot be told from each other (a station that stops is also its inverters) are counted once, so the sum is an upper
 *  bound: a stopped plant also looks like a lossy one. */
export function stoppageTotals(ranked: readonly RankedFinding[]) {
  let ownKwh = 0, gridKwh = 0, dataIssues = 0
  for (const finding of ranked) {
    if (finding.urgency === 'grid') gridKwh += finding.lossKwh
    else if (finding.urgency === 'data') dataIssues++
    else ownKwh += finding.lossKwh
  }
  return { ownKwh, gridKwh, dataIssues }
}

/** The findings as a table that opens in a spreadsheet: one row per finding. */
export function findingsCsv(ranked: readonly RankedFinding[]) {
  const quote = (text: string) => (/[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text)
  const clock = (hours: number) => `${String(Math.floor(hours)).padStart(2, '0')}:${String(Math.round((hours % 1) * 60)).padStart(2, '0')}`
  const rows = ranked.map((f) =>
    [RULE_CASE[f.rule], f.rule, f.unitId, clock(f.from), clock(f.to), (f.to - f.from).toFixed(2), f.urgency, f.standing, Math.round(f.lossKwh), f.ratio === null ? '' : f.ratio.toFixed(3)].map(String).map(quote).join(','),
  )
  return ['case,rule,unit,from,to,hours,urgency,standing,loss_kwh,ratio', ...rows].join('\n')
}