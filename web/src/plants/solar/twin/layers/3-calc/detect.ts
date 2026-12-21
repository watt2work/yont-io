import { invertersOnStation, locate, type Plant, stringId } from '../1-equipment'
import { AVAILABLE_POA, CLIPPED_SHARE, expectedDay, type DaySeries, measuredInsulation, measuredInverterC, measuredKw, measuredState, type SimAlarm, STATE_FAULT, STEP_HOURS, PR_MIN_STEPS, stringSeries } from './series'

// Layer 3 · Calculation. Findings read off the signals a data feed gives, without looking at any alarm: an inverter's
// AC power and status word (nothing where its data does not arrive), the irradiance, the DC power of each string, the
// grid operator's curtailment flag and set point. Each rule says what it looks at, so a real feed with the same signals
// can be run through the same rules.
//
// A rule compares a unit with its peers (the other inverters, the other strings of an inverter) or with the model
// of a healthy plant, step by step; a run of steps that stands out is a finding with a start and an end. The limits are
// assumptions of this project, tuned on simulated days; none is checked against a real plant.

export type RuleId =
  | 'inverter-offline' | 'inverter-fault' | 'station-offline' | 'plant-offline' | 'comm-loss'
  | 'inverter-underperformance' | 'station-underperformance' | 'inverter-derating'
  | 'string-fault' | 'curtailment' | 'unflagged-limit' | 'plant-wide-loss'
  | 'insulation-low' | 'inverter-hot' | 'transformer-hot'

/** Rules about the condition of the equipment: a warning before a fault, with no energy lost yet. */
export const CONDITION_RULES: ReadonlySet<RuleId> = new Set(['insulation-low', 'inverter-hot', 'transformer-hot'])

/** The case (see docs/performans-ve-vakalar.md) each rule belongs to. */
export const RULE_CASE: Record<RuleId, string> = {
  'inverter-offline': 'G01', 'inverter-fault': 'G01', 'station-offline': 'G12', 'plant-offline': 'G12', 'comm-loss': 'G11',
  'inverter-underperformance': 'G01', 'station-underperformance': 'G01', 'inverter-derating': 'G02',
  'string-fault': 'G06', curtailment: 'G08', 'unflagged-limit': 'G08', 'plant-wide-loss': 'G03',
  'insulation-low': 'G07', 'inverter-hot': 'G15', 'transformer-hot': 'G16',
}

export type Finding = {
  rule: RuleId
  /** Address of the unit the finding is about. */
  unitId: string
  /** Start, and end (the step after the last one that stood out), in local solar hours. */
  from: number
  to: number
  /** Output against the peers' (or the model's) over the run, 0 to 1; null where that has no meaning. */
  ratio: number | null
  /** For the condition rules, what was measured: the insulation resistance (kΩ), or the most the heat sink or the oil ran
   *  above its peers or its model (°C). */
  value?: number
}

/** What the rules read: a day of measurements, the same day of a healthy plant (the reference model), and the DC power of
 *  the strings of an inverter. */
export type Signals = { plant: Plant; day: DaySeries; reference: DaySeries; strings: (inverter: number) => Float64Array[] }

/** Signals out of the simulator: a plant's day with alarms, and its healthy counterpart. */
export function simulatedSignals(plant: Plant, day: DaySeries, alarms: readonly SimAlarm[]): Signals {
  return { plant, day, reference: expectedDay(plant, day.date), strings: (i) => stringSeries(plant, day, alarms, i) }
}

// ---- limits ----

/** Peers must be at least this share of the AC rating for a step to say anything. */
const PEERS_PRODUCING = 0.1
/** An inverter below this share of its rating, while its peers produce, is not producing. */
const NOT_PRODUCING = 0.02
const UNDER_PEERS = 0.9
const STRING_UNDER_PEERS = 0.85
/** A string-fault finding whose ratio is at or below this share is an open string rather than a low one. */
export const STRING_OPEN_SHARE = 0.1
const PLANT_WIDE = 0.97
const HOT_CELL_C = 45
/** Steps in a row that must stand out (a quarter hour each). */
const MIN_STEPS = { offline: 3, comm: 2, under: 4, string: 4, curtail: 4, wide: 4, heat: 3, oil: 4 }
/** Insulation: a warning under this resistance (kΩ, twice a usual trip level), or under this share of the peers' median. */
export const ISO_WARN_KOHM = 200
const ISO_UNDER_PEERS = 0.25
/** Heat sink and oil temperature above peers at the same load: a warning from the first, hotter from the second, °C. */
export const HEATSINK_WARM_C = 5, HEATSINK_HOT_C = 10
export const OIL_WARM_C = 8, OIL_HOT_C = 15
/** Load share below which a temperature says too little to compare. */
const MIN_LOAD = 0.2
/** A stop is a fault when the inverter says so in at least this share of its steps. */
const FAULT_SHARE = 0.8
/** A plant output this flat (top to bottom within the share) below the model, with no curtailment flag, is a limit nobody flagged. */
const FLAT_WITHIN = 0.01
/** Share of the export limit an unflagged flat output must stay below; at the limit itself the plant is just full. */
const BELOW_EXPORT = 0.9

/** Where each limit comes from. Every one is this project's own assumption, to be confirmed against a real plant. */
export const LIMITS: { name: string; value: number; meaning: string; source: 'assumption' }[] = [
  { name: 'PEERS_PRODUCING', value: PEERS_PRODUCING, meaning: 'Peers\' median must reach this share of the AC rating for a step to say anything', source: 'assumption' },
  { name: 'NOT_PRODUCING', value: NOT_PRODUCING, meaning: 'Below this share of the AC rating, while peers produce, an inverter is not producing', source: 'assumption' },
  { name: 'UNDER_PEERS', value: UNDER_PEERS, meaning: 'An inverter under this share of its peers\' median is below its peers', source: 'assumption' },
  { name: 'STRING_UNDER_PEERS', value: STRING_UNDER_PEERS, meaning: 'A string under this share of its inverter\'s median string is below its peers', source: 'assumption' },
  { name: 'STRING_OPEN_SHARE', value: STRING_OPEN_SHARE, meaning: 'A string at or under this share is read as open (no current), not low', source: 'assumption' },
  { name: 'PLANT_WIDE', value: PLANT_WIDE, meaning: 'Median inverter under this share of the model, for most inverters at once, is a loss all over the plant', source: 'assumption' },
  { name: 'HOT_CELL_C', value: HOT_CELL_C, meaning: 'Cell temperature (°C) from which a shortfall is read as derating', source: 'assumption' },
  { name: 'FAULT_SHARE', value: FAULT_SHARE, meaning: 'Share of a stop\'s steps in which the status word must say fault', source: 'assumption' },
  { name: 'FLAT_WITHIN', value: FLAT_WITHIN, meaning: 'Spread of an output still counted as held flat', source: 'assumption' },
  { name: 'BELOW_EXPORT', value: BELOW_EXPORT, meaning: 'Share of the export limit a flat output must stay under to be a limit', source: 'assumption' },
  { name: 'AVAILABLE_POA', value: AVAILABLE_POA, meaning: 'Irradiance (W/m²) from which an interval counts for availability and the filtered performance ratio', source: 'assumption' },
  { name: 'CLIPPED_SHARE', value: CLIPPED_SHARE, meaning: 'Share of the export limit from which the plant counts as clipped and is left out of the filtered ratio', source: 'assumption' },
  { name: 'PR_MIN_STEPS', value: PR_MIN_STEPS, meaning: 'Intervals the filtered performance ratio needs', source: 'assumption' },
  { name: 'ISO_WARN_KOHM', value: ISO_WARN_KOHM, meaning: 'Morning insulation resistance (kΩ) under which an inverter gets a warning', source: 'assumption' },
  { name: 'ISO_UNDER_PEERS', value: ISO_UNDER_PEERS, meaning: "Share of the peers' median insulation under which an inverter gets a warning", source: 'assumption' },
  { name: 'HEATSINK_WARM_C', value: HEATSINK_WARM_C, meaning: 'Heat sink above its peers at the same load (°C): warm', source: 'assumption' },
  { name: 'HEATSINK_HOT_C', value: HEATSINK_HOT_C, meaning: 'Heat sink above its peers at the same load (°C): hot', source: 'assumption' },
  { name: 'OIL_WARM_C', value: OIL_WARM_C, meaning: 'Transformer oil above what the load explains (°C): warm', source: 'assumption' },
  { name: 'OIL_HOT_C', value: OIL_HOT_C, meaning: 'Transformer oil above what the load explains (°C): hot', source: 'assumption' },
  { name: 'MIN_LOAD', value: MIN_LOAD, meaning: 'Load share below which a temperature is not compared', source: 'assumption' },
  { name: 'MIN_STEPS.offline', value: MIN_STEPS.offline, meaning: 'Quarter hours in a row for a stop', source: 'assumption' },
  { name: 'MIN_STEPS.comm', value: MIN_STEPS.comm, meaning: 'Quarter hours in a row for lost data', source: 'assumption' },
  { name: 'MIN_STEPS.under', value: MIN_STEPS.under, meaning: 'Quarter hours in a row for underperformance', source: 'assumption' },
  { name: 'MIN_STEPS.string', value: MIN_STEPS.string, meaning: 'Quarter hours in a row for a string', source: 'assumption' },
  { name: 'MIN_STEPS.curtail', value: MIN_STEPS.curtail, meaning: 'Quarter hours in a row for a curtailment or an unflagged limit', source: 'assumption' },
  { name: 'MIN_STEPS.wide', value: MIN_STEPS.wide, meaning: 'Quarter hours in a row for a loss all over the plant', source: 'assumption' },
  { name: 'MIN_STEPS.heat', value: MIN_STEPS.heat, meaning: 'Quarter hours in a row for a warm inverter', source: 'assumption' },
  { name: 'MIN_STEPS.oil', value: MIN_STEPS.oil, meaning: 'Quarter hours in a row for a warm transformer', source: 'assumption' },
]

// ---- helpers ----

const median = (values: number[]) => {
  if (!values.length) return Number.NaN
  const sorted = [...values].sort((a, b) => a - b)
  return sorted[Math.floor(sorted.length / 2)]
}

/** Steps are 1 (stands out), 0 (does not) or -1 (nothing to say). A run starts and ends on a step that stands out and
 *  goes on through steps with nothing to say; a step that does not stand out ends it. Runs with too few steps are dropped. */
function runs(states: Int8Array, minimum: number): [number, number][] {
  const found: [number, number][] = []
  let first = -1, last = -1, count = 0
  const close = () => {
    if (first >= 0 && count >= minimum) found.push([first, last])
    first = last = -1
    count = 0
  }
  for (let s = 0; s < states.length; s++) {
    if (states[s] === 1) {
      if (first < 0) first = s
      last = s
      count++
    } else if (states[s] === 0) close()
  }
  close()
  return found
}

// ---- the condition of the equipment, step by step ----

/** How much hotter than its peers each unit runs at its load, °C per step (NaN where the load is too low to say or the
 *  data does not arrive), and its load (0 to 1). The peers' rise is taken per unit of load (the heat sink) or per square
 *  of the load (the transformer oil), so a unit is compared with what its peers would run at its own load. */
export type Excess = { excess: Float64Array[], load: Float64Array[] }

function excessOver(temperature: ArrayLike<number>[], load: Float64Array[], ambient: number[], daylight: boolean[], power: number): Excess {
  const steps = ambient.length
  const excess = temperature.map(() => new Float64Array(steps).fill(Number.NaN))
  for (let s = 0; s < steps; s++) {
    if (!daylight[s]) continue
    const perLoad: number[] = []
    for (let j = 0; j < temperature.length; j++) {
      if (load[j][s] > MIN_LOAD && !Number.isNaN(temperature[j][s])) perLoad.push((temperature[j][s] - ambient[s]) / load[j][s] ** power)
    }
    if (perLoad.length < 3) continue
    const typical = median(perLoad)
    for (let j = 0; j < temperature.length; j++) {
      if (load[j][s] > MIN_LOAD && !Number.isNaN(temperature[j][s])) excess[j][s] = temperature[j][s] - ambient[s] - typical * load[j][s] ** power
    }
  }
  return { excess, load }
}

export function heatsinkExcess(plant: Plant, day: DaySeries): Excess {
  const acKW = plant.inverter.acKW
  const load = day.ids.map((_, i) => Float64Array.from(measuredKw(day, i), (kw) => kw / acKW))
  return excessOver(day.ids.map((_, i) => measuredInverterC(day, i)), load, day.ambientC, day.specific.map((value) => value > 0), 1)
}

export function oilExcess(plant: Plant, day: DaySeries): Excess {
  const acKW = plant.inverter.acKW, steps = day.hours.length
  const load = day.stationIds.map((station) => {
    const members = day.ids.map((id, i) => (id.startsWith(`${station}.`) ? i : -1)).filter((i) => i >= 0)
    return Float64Array.from({ length: steps }, (_, s) => members.reduce((total, i) => total + day.kw[i][s], 0) / (members.length * acKW))
  })
  return excessOver(day.transformerC, load, day.ambientC, day.specific.map((value) => value > 0), 2)
}

/** What a unit runs above its peers at full load, over the day: the median of its excess scaled up to full load. One
 *  number a day per unit, the input of a trend. NaN where nothing was compared. */
export function fullLoadExcess({ excess, load }: Excess, power: 1 | 2) {
  return excess.map((series, j) => {
    const scaled: number[] = []
    for (let s = 0; s < series.length; s++) if (!Number.isNaN(series[s]) && load[j][s] > 0.5) scaled.push(series[s] / load[j][s] ** power)
    return scaled.length >= 3 ? median(scaled) : Number.NaN
  })
}

const stateArray = (steps: number) => new Int8Array(steps).fill(-1)

// ---- the rules ----

export function detect({ plant, day, reference, strings }: Signals): Finding[] {
  const steps = day.hours.length, n = day.ids.length, acKW = plant.inverter.acKW, exportKW = plant.exportMW * 1000
  const hourOf = (s: number) => day.hours[s], endOf = (s: number) => day.hours[s] + STEP_HOURS
  const measured = day.ids.map((_, i) => measuredKw(day, i))
  const daylight = day.specific.map((value) => value > 0)

  // What the inverters of a step do together: the peers' median, and whether it says anything.
  const peers = new Float64Array(steps), usable = new Uint8Array(steps)
  for (let s = 0; s < steps; s++) {
    if (!daylight[s]) continue
    const column: number[] = []
    for (let i = 0; i < n; i++) if (!Number.isNaN(measured[i][s])) column.push(measured[i][s])
    peers[s] = median(column)
    usable[s] = peers[s] > PEERS_PRODUCING * acKW ? 1 : 0
  }

  const out: Finding[] = []
  const offline: Finding[] = [], under: Finding[] = [], heated = new Set<Finding>()

  for (let i = 0; i < n; i++) {
    const id = day.ids[i], power = measured[i]
    const missing = stateArray(steps), idle = stateArray(steps), low = stateArray(steps), ratio = new Float64Array(steps)
    for (let s = 0; s < steps; s++) {
      if (!daylight[s]) continue
      missing[s] = Number.isNaN(power[s]) ? 1 : 0
      if (!usable[s] || Number.isNaN(power[s])) continue
      idle[s] = power[s] < NOT_PRODUCING * acKW ? 1 : 0
      ratio[s] = power[s] / peers[s]
      low[s] = idle[s] === 0 && ratio[s] < UNDER_PEERS ? 1 : idle[s] === 1 ? -1 : 0
    }
    for (const [a, b] of runs(missing, MIN_STEPS.comm)) out.push({ rule: 'comm-loss', unitId: id, from: hourOf(a), to: endOf(b), ratio: null })
    // The status word tells a fault from a plain stop; a stop is what it is without one.
    const state = measuredState(day, i)
    for (const [a, b] of runs(idle, MIN_STEPS.offline)) {
      let faults = 0, counted = 0
      for (let s = a; s <= b; s++) {
        if (idle[s] !== 1) continue
        counted++
        if (state[s] === STATE_FAULT) faults++
      }
      offline.push({ rule: counted > 0 && faults / counted >= FAULT_SHARE ? 'inverter-fault' : 'inverter-offline', unitId: id, from: hourOf(a), to: endOf(b), ratio: 0 })
    }
    for (const [a, b] of runs(low, MIN_STEPS.under)) {
      let mean = 0, hot = 0, counted = 0
      for (let s = a; s <= b; s++) {
        if (low[s] !== 1) continue
        mean += ratio[s]
        counted++
        if (day.cellC[s] >= HOT_CELL_C) hot++
      }
      const heat = counted > 0 && hot / counted >= 0.8
      const finding: Finding = { rule: 'inverter-underperformance', unitId: id, from: hourOf(a), to: endOf(b), ratio: counted ? mean / counted : null }
      if (heat) heated.add(finding)
      under.push(finding)
    }
  }

  // Every inverter of a station standing out together is the station, and every station is the plant.
  const group = (findings: Finding[], stationRule: RuleId) => {
    const byStation = new Map<string, Finding[]>()
    for (const finding of findings) byStation.set(finding.unitId.split('.')[0], [...(byStation.get(finding.unitId.split('.')[0]) ?? []), finding])
    const grouped: Finding[] = []
    for (const [station, members] of byStation) {
      const number = Number(station.slice(2))
      if (members.length === invertersOnStation(plant, number) && members.length > 1) {
        grouped.push({
          rule: stationRule, unitId: station, from: Math.min(...members.map((m) => m.from)), to: Math.max(...members.map((m) => m.to)),
          ratio: members.every((m) => m.ratio !== null) ? members.reduce((total, m) => total + (m.ratio ?? 0), 0) / members.length : null,
        })
      } else grouped.push(...members)
    }
    return grouped
  }
  out.push(...group(offline, 'station-offline'))

  // The whole plant down leaves no peers to compare with, so it is read against the model of a healthy plant.
  {
    const states = stateArray(steps)
    for (let s = 0; s < steps; s++) {
      if (daylight[s] && reference.plantKw[s] > 0.1 * exportKW) states[s] = day.plantKw[s] < NOT_PRODUCING * reference.plantKw[s] ? 1 : 0
    }
    for (const [a, b] of runs(states, MIN_STEPS.offline)) out.push({ rule: 'plant-offline', unitId: 'PLANT', from: hourOf(a), to: endOf(b), ratio: 0 })
  }
  // Standing out only in the heat of the day is derating; standing out otherwise is plain underperformance.
  for (const finding of group(under, 'station-underperformance')) out.push(heated.has(finding) ? { ...finding, rule: 'inverter-derating' } : finding)

  // Strings against the other strings of their inverter, where the inverter itself runs.
  for (let i = 0; i < n; i++) {
    const unit = locate(plant, day.ids[i])
    if (!unit || unit.type !== 'inverter') continue
    const series = strings(i), power = measured[i]
    const column = (s: number) => series.map((string) => string[s])
    const medians = Array.from({ length: steps }, (_, s) => (daylight[s] && !Number.isNaN(power[s]) && power[s] > NOT_PRODUCING * acKW ? median(column(s)) : 0))
    for (let k = 0; k < series.length; k++) {
      const states = stateArray(steps), shares = new Float64Array(steps)
      for (let s = 0; s < steps; s++) {
        if (!(medians[s] > 0)) continue
        shares[s] = series[k][s] / medians[s]
        states[s] = shares[s] < STRING_UNDER_PEERS ? 1 : 0
      }
      for (const [a, b] of runs(states, MIN_STEPS.string)) {
        let mean = 0, counted = 0
        for (let s = a; s <= b; s++) if (states[s] === 1) { mean += shares[s]; counted++ }
        out.push({ rule: 'string-fault', unitId: stringId(unit.station, unit.local, k + 1), from: hourOf(a), to: endOf(b), ratio: counted ? mean / counted : null })
      }
    }
  }

  // ---- the condition of the equipment: warnings before a fault ----

  // Insulation: one reading a morning per inverter, against a level and against the peers. A humid morning lowers every
  // inverter together, so the peers keep it from being read as a fault.
  {
    const readings = day.ids.map((_, i) => measuredInsulation(day, i))
    const peersIso = median(readings.filter((value) => Number.isFinite(value)))
    const first = daylight.indexOf(true), last = daylight.lastIndexOf(true)
    if (first >= 0) {
      readings.forEach((value, i) => {
        if (!Number.isFinite(value) || !(value < ISO_WARN_KOHM || value < ISO_UNDER_PEERS * peersIso)) return
        out.push({ rule: 'insulation-low', unitId: day.ids[i], from: hourOf(first), to: endOf(last), ratio: peersIso > 0 ? value / peersIso : null, value })
      })
    }
  }

  // Heat sink and transformer oil: each against what its peers run at the same load.
  const runsOver = (excess: Float64Array, warm: number, least: number) => {
    const states = stateArray(steps)
    for (let s = 0; s < steps; s++) if (!Number.isNaN(excess[s])) states[s] = excess[s] >= warm ? 1 : 0
    return runs(states, least).map(([a, b]) => {
      let most = 0
      for (let s = a; s <= b; s++) if (states[s] === 1) most = Math.max(most, excess[s])
      return { from: hourOf(a), to: endOf(b), most }
    })
  }
  heatsinkExcess(plant, day).excess.forEach((excess, i) => {
    for (const run of runsOver(excess, HEATSINK_WARM_C, MIN_STEPS.heat)) out.push({ rule: 'inverter-hot', unitId: day.ids[i], from: run.from, to: run.to, ratio: null, value: run.most })
  })
  oilExcess(plant, day).excess.forEach((excess, k) => {
    for (const run of runsOver(excess, OIL_WARM_C, MIN_STEPS.oil)) out.push({ rule: 'transformer-hot', unitId: day.stationIds[k], from: run.from, to: run.to, ratio: null, value: run.most })
  })

  // The grid operator says it curtails: that is what the flag is for. The output the plant gives meanwhile, against the
  // model, tells how much it held back (1 when the limit did not bind).
  const plantKw = day.plantKw
  const flagged = new Uint8Array(steps)
  {
    const states = stateArray(steps)
    for (let s = 0; s < steps; s++) {
      if (!daylight[s]) continue
      flagged[s] = day.curtailed[s]
      states[s] = day.curtailed[s] ? 1 : 0
    }
    for (const [a, b] of runs(states, MIN_STEPS.curtail)) {
      let total = 0, counted = 0
      for (let s = a; s <= b; s++) {
        if (states[s] !== 1 || !(reference.plantKw[s] > 0)) continue
        total += Math.min(1, plantKw[s] / reference.plantKw[s])
        counted++
      }
      out.push({ rule: 'curtailment', unitId: 'PLANT', from: hourOf(a), to: endOf(b), ratio: counted ? total / counted : null })
    }
  }

  // The plant held flat below what the sun would give, with no flag: a limit nobody reported (a set point at the plant
  // controller, a grid limit not on the feed), or a fault that happens to look flat.
  {
    const states = stateArray(steps)
    for (let s = 0; s < steps; s++) {
      if (!daylight[s] || flagged[s]) continue
      states[s] = reference.plantKw[s] > plantKw[s] * 1.05 ? 1 : 0
    }
    for (const [a, b] of runs(states, MIN_STEPS.curtail)) {
      let top = 0, bottom = Infinity, total = 0, counted = 0
      for (let s = a; s <= b; s++) {
        if (states[s] !== 1) continue
        top = Math.max(top, plantKw[s])
        bottom = Math.min(bottom, plantKw[s])
        total += plantKw[s] / reference.plantKw[s]
        counted++
      }
      if (counted >= MIN_STEPS.curtail && top > 0 && (top - bottom) / top <= FLAT_WITHIN && top < BELOW_EXPORT * exportKW) {
        out.push({ rule: 'unflagged-limit', unitId: 'PLANT', from: hourOf(a), to: endOf(b), ratio: total / counted })
        for (let s = a; s <= b; s++) flagged[s] = 1
      }
    }
  }

  // Every inverter a little under the model at once, where the sun is not clipped away: a loss all over the plant.
  {
    const states = stateArray(steps), shares = new Float64Array(steps)
    for (let s = 0; s < steps; s++) {
      if (!daylight[s] || flagged[s]) continue
      const column: number[] = []
      for (let i = 0; i < n; i++) {
        const expected = reference.kw[i][s]
        if (!Number.isNaN(measured[i][s]) && expected > 0.1 * acKW && expected < 0.9 * acKW) column.push(measured[i][s] / expected)
      }
      if (column.length < Math.max(3, n / 2)) continue
      shares[s] = median(column)
      states[s] = shares[s] < PLANT_WIDE && column.filter((value) => value < PLANT_WIDE).length >= 0.8 * column.length ? 1 : 0
    }
    for (const [a, b] of runs(states, MIN_STEPS.wide)) {
      let mean = 0, counted = 0
      for (let s = a; s <= b; s++) if (states[s] === 1) { mean += shares[s]; counted++ }
      out.push({ rule: 'plant-wide-loss', unitId: 'PLANT', from: hourOf(a), to: endOf(b), ratio: counted ? mean / counted : null })
    }
  }

  return out.sort((a, b) => a.from - b.from || a.unitId.localeCompare(b.unitId))
}
