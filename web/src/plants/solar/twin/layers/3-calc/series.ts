import { inverterId, inverterIndex, invertersOnStation, locate, type Plant, ratings, stationId, stationsOf, stringKwp, type Unit } from '../1-equipment'
import { sunAt, trackerAngleDeg } from '../2-site'
import type { AlarmKind } from './alarms'

// Layer 3 · Calculation. One day of the plant as a data source: sky, and the AC power of every inverter every quarter
// hour. The simulator below stands in for a plant's data feed; whatever reads a DaySeries does not care whether the
// numbers were simulated or came from a historian. The model is deliberately plain (clear-sky beam plus a little
// diffuse, a temperature coefficient, flat DC losses, an inverter efficiency curve, clipping at the AC rating) and its
// numbers are assumptions of this project, not measurements.
//
// What an alarm does to the energy is taken from the alarms that are active, each from its start to its end. Alarms of
// a tracker plant (motor, angle, controller, stow) are not simulated yet: they are listed in `NOT_SIMULATED`.

export const STEP_HOURS = 0.25
export const FIRST_HOUR = 4, LAST_HOUR = 20
/** Wiring and mismatch losses on the DC side. */
const DC_LOSS = 0.03
/** Soiling every plant has; the alarm "soiling-high" adds to it. */
const SOIL_BASE = 0.02, SOIL_HIGH = 0.06

/** Output share an inverter keeps while it derates for heat, and the cell temperature that starts it. */
const DERATE_SHARE = 0.7, DERATE_FROM_C = 45
/** Output share the plant keeps while the grid operator curtails it. */
const CURTAIL_SHARE = 0.6
/** Output share a hot transformer lets its station keep. */
const HOT_TRANSFORMER_SHARE = 0.85
/** Output share of a string that is "low" against its peers. */
const LOW_STRING_SHARE = 0.7
const BIFACIAL_GAIN = 1.04

// The condition of the equipment: the signals that change before a fault does. Every number is an assumption of this
// project, to be checked against data sheets and a real plant.
/** Insulation resistance of a healthy inverter's DC side, measured each morning before it connects, kΩ (a range over the
 *  inverters); on a humid morning every inverter reads lower together. */
const ISO_HEALTHY_KOHM = [3000, 8000] as const, ISO_HUMID_SHARE = 0.35
/** The level an inverter trips at, and what one that is drifting towards it reads. */
export const ISO_TRIP_KOHM = 100
const ISO_DRIFT_KOHM = 150, ISO_FAULT_KOHM = 60
/** Heat sink above the air at full load, and the extra a fan or filter fault adds (both in proportion to the load). */
export const HEATSINK_RISE_C = 25, COOLING_EXTRA_C = 14
/** Transformer top oil above the air at full load, and the extra a cooling fault adds (both with the square of the load).
 *  No thermal lag: the oil follows the load at once, which a real transformer does not. */
export const OIL_RISE_C = 45, OIL_EXTRA_C = 20

/** Why a plant delivers less than it should, in the order the loss is taken off. */
export type Cause = 'stop' | 'derate' | 'string' | 'soiling' | 'curtail'
export const CAUSES: readonly Cause[] = ['stop', 'derate', 'string', 'soiling', 'curtail']

/** Alarm kinds that change the simulated energy, and the ones that do not (yet). */
const SIMULATED = new Set([
  'inverter-trip', 'inverter-insulation', 'station-breaker', 'poi-breaker', 'inverter-derate', 'transformer-temp',
  'string-open', 'string-low', 'soiling-high', 'plant-curtailment', 'inverter-comm', 'inverter-insulation-drift', 'inverter-cooling',
  'transformer-cooling',
])
/** True when raising the alarm changes the simulated day. Tracker alarms are left out until trackers are simulated. */
export const affectsSimulation = (kind: AlarmKind) => SIMULATED.has(kind.id)

/** An alarm in force from `from` up to (not including) `to`, in local solar hours; without them, the whole day. `level`
 *  says how far a slow fault has gone, for the kinds that drift: the insulation it reads (kΩ), the share of a full cooling
 *  fault's extra heat (inverter or transformer, 1 = the usual), the extra soiling (0 to 1). Without it, the usual. */
export type SimAlarm = { kind: AlarmKind; unitId: string; from?: number; to?: number; level?: number }
const activeAt = (alarm: SimAlarm, hour: number) => hour >= (alarm.from ?? -Infinity) && hour < (alarm.to ?? Infinity)

/** Bits of `DaySeries.flags`. A fault is a stop the inverter reports as a fault. */
export const STOPPED = 1, BLIND = 2, FAULT = 4

/** What an inverter's status word says, as a data feed would give it (0: nothing arrives). */
export const STATE_NO_DATA = 0, STATE_RUNNING = 1, STATE_STANDBY = 2, STATE_STOPPED = 3, STATE_FAULT = 4

export type DaySeries = {
  date: string
  /** Local solar hours of each step. */
  hours: number[]
  /** Plane-of-array irradiance, W/m². */
  poa: number[]
  ambientC: number[]
  cellC: number[]
  /** Inverter addresses in address order, and what each one delivers, kW AC. */
  ids: string[]
  kw: Float64Array[]
  /** Per inverter and step: `STOPPED` (the inverter does not run) and `BLIND` (its data does not arrive; it may well be
   *  producing). What the simulator knows and a data feed would not. */
  flags: Uint8Array[]
  /** Plant output after the export limit or a curtailment, kW. */
  plantKw: Float64Array
  /** The grid operator's curtailment flag (1 while it curtails, whether or not the limit binds) and the output limit it
   *  sets, kW: the export limit when there is no curtailment. */
  curtailed: Uint8Array
  setpointKw: Float64Array
  /** DC power per kWp of a healthy string, kW, with the usual soiling included: what each string would give. */
  specific: number[]
  /** Extra soiling an alarm adds on top of the usual, per step. */
  soilExtra: number[]
  /** Per inverter: its insulation resistance as measured this morning, kΩ. */
  insulationKohm: number[]
  /** Per inverter and step: the heat sink temperature, °C. */
  inverterC: Float64Array[]
  /** Station addresses, and per station and step the transformer's top-oil temperature, °C. */
  stationIds: string[]
  transformerC: Float64Array[]
}

// ---- small helpers ----

/** A repeatable number in [0, 1) for a text: the same address always gets the same spread. */
export function unit01(text: string) {
  let h = 2166136261
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619)
  h ^= h >>> 13
  h = Math.imul(h, 0x5bd1e995)
  h ^= h >>> 15
  return (h >>> 0) / 4294967296
}

/** Fraction of the clear-sky light that gets through: most days are nearly clear, a few have clouds passing. */
function clearness(date: string, hour: number) {
  const day = unit01(`${date}#sky`) ** 2
  let dip = 0
  for (let k = 0; k < 3; k++) {
    const centre = 7 + 10 * unit01(`${date}#c${k}`), width = 0.4 + 0.9 * unit01(`${date}#w${k}`)
    dip += (0.15 + 0.5 * unit01(`${date}#d${k}`)) * day * Math.exp(-(((hour - centre) / width) ** 2))
  }
  return Math.max(0.2, 1 - dip)
}

function dayOfYear(date: string) {
  const [y, m, d] = date.split('-').map(Number)
  return Math.round((Date.UTC(y || 2026, (m || 6) - 1, d || 21) - Date.UTC(y || 2026, 0, 0)) / 86_400_000)
}

const inverterEfficiency = (load: number) => 0.985 - 0.015 * Math.exp(-load * 12)

/** Addresses of all inverters in address order. */
export function inverterIds(plant: Plant) {
  const ids: string[] = []
  for (let station = 1; station <= stationsOf(plant); station++) for (let local = 1; local <= invertersOnStation(plant, station); local++) ids.push(inverterId(station, local))
  return ids
}

/** The inverters behind a unit as a range [from, to) over all inverters, or null for units that carry none. */
function invertersOf(plant: Plant, unit: Unit): [number, number] | null {
  switch (unit.type) {
    case 'plant': return [0, plant.inverters]
    case 'station': {
      const first = inverterIndex(plant, unit.station, 1)
      return [first, first + invertersOnStation(plant, unit.station)]
    }
    case 'inverter': case 'string': {
      const first = inverterIndex(plant, unit.station, unit.local)
      return [first, first + 1]
    }
    default: return null
  }
}

// ---- what the active alarms do ----

type Plan = {
  stopped: boolean[]
  faulted: boolean[]
  /** Insulation resistance the inverter reads (NaN: healthy), and the extra heat of a cooling fault, as a 0 or 1. */
  insulation: number[]
  cooling: number[]
  /** Per station (index station - 1): 1 where its transformer's cooling is poor. */
  oilHot: number[]
  blind: boolean[]
  /** Share of the inverter's strings that are lost, 0 to 1. */
  lost: number[]
  /** Output share kept while hot, and always. */
  hotShare: number[]
  alwaysShare: number[]
  soilExtra: number
  curtail: boolean
}

function planFor(plant: Plant, alarms: readonly SimAlarm[], causes: ReadonlySet<Cause>): Plan {
  const n = plant.inverters
  const plan: Plan = {
    stopped: new Array<boolean>(n).fill(false), faulted: new Array<boolean>(n).fill(false), blind: new Array<boolean>(n).fill(false), lost: new Array<number>(n).fill(0),
    hotShare: new Array<number>(n).fill(1), alwaysShare: new Array<number>(n).fill(1), soilExtra: 0, curtail: false,
    insulation: new Array<number>(n).fill(Number.NaN), cooling: new Array<number>(n).fill(0), oilHot: new Array<number>(stationsOf(plant)).fill(0),
  }
  for (const { kind, unitId, level } of alarms) {
    const unit = locate(plant, unitId)
    if (!unit || unit.type !== kind.scope || (kind.mounting !== 'both' && kind.mounting !== plant.structure.kind)) continue
    const range = invertersOf(plant, unit)
    const each = (apply: (i: number) => void) => {
      if (range) for (let i = range[0]; i < range[1]; i++) apply(i)
    }
    switch (kind.id) {
      case 'inverter-trip':
        if (causes.has('stop')) each((i) => { plan.stopped[i] = true; plan.faulted[i] = true })
        break
      case 'inverter-insulation':
        if (causes.has('stop')) each((i) => { plan.stopped[i] = true; plan.faulted[i] = true })
        each((i) => { plan.insulation[i] = ISO_FAULT_KOHM })
        break
      case 'inverter-insulation-drift':
        each((i) => { plan.insulation[i] = Math.min(Number.isNaN(plan.insulation[i]) ? Infinity : plan.insulation[i], level ?? ISO_DRIFT_KOHM) })
        break
      case 'inverter-cooling':
        each((i) => { plan.cooling[i] = Math.max(plan.cooling[i], level ?? 1) })
        break
      case 'transformer-cooling':
        if (unit.type === 'station') plan.oilHot[unit.station - 1] = Math.max(plan.oilHot[unit.station - 1], level ?? 1)
        break
      case 'station-breaker': case 'poi-breaker':
        // Without grid the inverters stand still; they do not call it a fault of their own.
        if (causes.has('stop')) each((i) => { plan.stopped[i] = true })
        break
      case 'inverter-derate':
        if (causes.has('derate')) each((i) => { plan.hotShare[i] = Math.min(plan.hotShare[i], DERATE_SHARE) })
        break
      case 'transformer-temp':
        if (causes.has('derate')) each((i) => { plan.alwaysShare[i] = Math.min(plan.alwaysShare[i], HOT_TRANSFORMER_SHARE) })
        // The alarm is the oil running hot: the same signal a poor cooling raises, gone further.
        if (unit.type === 'station') plan.oilHot[unit.station - 1] = Math.max(plan.oilHot[unit.station - 1], level ?? 1)
        break
      case 'string-open': case 'string-low':
        if (causes.has('string') && range) plan.lost[range[0]] = Math.min(1, plan.lost[range[0]] + (1 - (kind.id === 'string-open' ? 0 : LOW_STRING_SHARE)) / plant.stringsPerInverter)
        break
      case 'soiling-high':
        if (causes.has('soiling')) plan.soilExtra = Math.max(plan.soilExtra, level ?? SOIL_HIGH)
        break
      case 'plant-curtailment':
        if (causes.has('curtail')) plan.curtail = true
        break
      case 'inverter-comm':
        each((i) => { plan.blind[i] = true })
        break
    }
  }
  return plan
}

// ---- the simulation ----

export type RunOptions = {
  /** Causes that count; the others are left out, which is how a loss is split by cause. Default: all. */
  causes?: ReadonlySet<Cause>
  /** The small difference between inverters that no alarm explains. Default: on. */
  spread?: boolean
}

/** Spread of one inverter around its peers, a few tenths of a percent, the same every day. */
const spreadOf = (id: string) => 0.99 + 0.012 * unit01(`${id}#spread`)

export function simulateDay(plant: Plant, date: string, alarms: readonly SimAlarm[] = [], options: RunOptions = {}): DaySeries {
  const causes = options.causes ?? new Set(CAUSES)
  const ids = inverterIds(plant), n = ids.length
  const kwpInverter = ratings(plant).inverterKwp, acKW = plant.inverter.acKW
  const exportKW = plant.exportMW * 1000
  const coefficient = plant.module.tempCoeffPmax / 100, gain = plant.module.bifacial ? BIFACIAL_GAIN : 1
  const tilt = plant.structure.kind === 'fixed' ? (plant.structure.tiltDeg * Math.PI) / 180 : 0
  const spreads = ids.map((id) => (options.spread === false ? 1 : spreadOf(id)))
  const season = 12 + 12 * Math.sin(((2 * Math.PI) / 365) * (dayOfYear(date) - 110))

  // The plan depends only on which alarms are in force, so it is worked out once per set.
  const plans = new Map<string, Plan>()
  const planAt = (hour: number) => {
    const indices: number[] = []
    alarms.forEach((alarm, k) => {
      if (activeAt(alarm, hour)) indices.push(k)
    })
    const key = indices.join(',')
    const known = plans.get(key)
    if (known) return known
    const plan = planFor(plant, indices.map((k) => alarms[k]), causes)
    plans.set(key, plan)
    return plan
  }

  const steps = Math.round((LAST_HOUR - FIRST_HOUR) / STEP_HOURS) + 1
  const hours: number[] = [], poa: number[] = [], ambientC: number[] = [], cellC: number[] = [], specific: number[] = [], soilExtra: number[] = []
  const kw = ids.map(() => new Float64Array(steps)), flags = ids.map(() => new Uint8Array(steps)), plantKw = new Float64Array(steps)
  const curtailed = new Uint8Array(steps), setpointKw = new Float64Array(steps)
  const inverterC = ids.map(() => new Float64Array(steps))
  const stations = stationsOf(plant), stationIds = Array.from({ length: stations }, (_, k) => stationId(k + 1))
  const transformerC = stationIds.map(() => new Float64Array(steps))
  const firstOf = stationIds.map((_, k) => inverterIndex(plant, k + 1, 1))
  const insulationKohm = new Array<number>(n).fill(Number.NaN)
  const humid = unit01(`${date}#dew`) < 0.3

  for (let s = 0; s < steps; s++) {
    const hour = FIRST_HOUR + s * STEP_HOURS
    const sun = sunAt(date, hour)
    let irradiance = 0
    if (sun.up > 0.02) {
      const dni = 1353 * 0.7 ** (Math.min(1 / sun.up, 38) ** 0.678)
      let cosIncidence: number
      if (plant.structure.kind === 'tracker') {
        const beta = (trackerAngleDeg(sun, plant.structure.maxAngleDeg) * Math.PI) / 180
        cosIncidence = sun.east * Math.sin(beta) + sun.up * Math.cos(beta)
      } else cosIncidence = -sun.north * Math.sin(tilt) + sun.up * Math.cos(tilt)
      irradiance = (dni * Math.max(0, cosIncidence) + 0.1 * dni * sun.up) * clearness(date, hour) * gain
    }
    const ambient = season + 6 * Math.sin(((hour - 9) / 24) * 2 * Math.PI)
    const cell = ambient + 0.032 * irradiance
    const perKwp = (irradiance / 1000) * (1 + coefficient * (cell - 25)) * (1 - DC_LOSS) * (1 - SOIL_BASE)
    const plan = planAt(hour)
    hours.push(hour); poa.push(irradiance); ambientC.push(ambient); cellC.push(cell); specific.push(Math.max(0, perKwp)); soilExtra.push(plan.soilExtra)
    const hot = cell >= DERATE_FROM_C

    let total = 0
    for (let i = 0; i < n; i++) {
      flags[i][s] = (plan.stopped[i] ? STOPPED : 0) | (plan.blind[i] ? BLIND : 0) | (plan.faulted[i] ? FAULT : 0)
      if (plan.stopped[i] || specific[s] <= 0) continue
      const dc = kwpInverter * (1 - plan.lost[i]) * spreads[i] * specific[s] * (1 - plan.soilExtra)
      const ceiling = acKW * Math.min(plan.alwaysShare[i], hot ? plan.hotShare[i] : 1)
      const out = Math.min(dc * inverterEfficiency(dc / acKW), ceiling)
      kw[i][s] = out
      total += out
    }
    const limit = plan.curtail ? Math.min(exportKW, exportKW * CURTAIL_SHARE) : exportKW
    curtailed[s] = plan.curtail ? 1 : 0
    setpointKw[s] = limit
    if (total > limit) {
      const scale = limit / total
      for (let i = 0; i < n; i++) kw[i][s] *= scale
      total = limit
    }
    plantKw[s] = total

    // The condition signals follow the load the step ended with.
    for (let i = 0; i < n; i++) inverterC[i][s] = ambient + (HEATSINK_RISE_C + COOLING_EXTRA_C * plan.cooling[i]) * (kw[i][s] / acKW)
    for (let k = 0; k < stations; k++) {
      let stationKw = 0
      const count = invertersOnStation(plant, k + 1)
      for (let j = 0; j < count; j++) stationKw += kw[firstOf[k] + j][s]
      const load = stationKw / (count * acKW)
      transformerC[k][s] = ambient + (OIL_RISE_C + OIL_EXTRA_C * plan.oilHot[k]) * load * load
    }
    // Each inverter measures its insulation once, the first time the sun is up.
    if (specific[s] > 0 && Number.isNaN(insulationKohm[0])) {
      for (let i = 0; i < n; i++) {
        const healthy = (ISO_HEALTHY_KOHM[0] + (ISO_HEALTHY_KOHM[1] - ISO_HEALTHY_KOHM[0]) * unit01(`${ids[i]}#iso`)) * (humid ? ISO_HUMID_SHARE : 1)
        insulationKohm[i] = Number.isNaN(plan.insulation[i]) ? healthy : Math.min(healthy, plan.insulation[i])
      }
    }
  }
  return { date, hours, poa, ambientC, cellC, ids, kw, flags, plantKw, curtailed, setpointKw, specific, soilExtra, insulationKohm, inverterC, stationIds, transformerC }
}

/** The day of a healthy plant: what the plant should have delivered. */
export const expectedDay = (plant: Plant, date: string) => simulateDay(plant, date, [], { causes: new Set(), spread: false })

// ---- numbers read off a day ----

const sum = (values: ArrayLike<number>) => {
  let total = 0
  for (let i = 0; i < values.length; i++) total += values[i]
  return total
}
/** Energy of a power series, kWh. */
export const energyKwh = (power: ArrayLike<number>) => sum(power) * STEP_HOURS

/** An inverter's power as its data feed would show it: not a number where the data does not arrive. */
export function measuredKw(day: DaySeries, i: number) {
  const out = Float64Array.from(day.kw[i])
  for (let s = 0; s < out.length; s++) if (day.flags[i][s] & BLIND) out[s] = Number.NaN
  return out
}

/** An inverter's status word as its data feed would show it: standby while the sun is down, nothing where its data does
 *  not arrive. */
export function measuredState(day: DaySeries, i: number) {
  const out = new Int8Array(day.hours.length)
  for (let s = 0; s < out.length; s++) {
    const flags = day.flags[i][s]
    out[s] = flags & BLIND ? STATE_NO_DATA : day.specific[s] <= 0 ? STATE_STANDBY : flags & FAULT ? STATE_FAULT : flags & STOPPED ? STATE_STOPPED : STATE_RUNNING
  }
  return out
}

/** An inverter's heat sink temperature and morning insulation resistance as its data feed gives them: nothing where its
 *  data does not arrive. */
export function measuredInverterC(day: DaySeries, i: number) {
  const out = Float64Array.from(day.inverterC[i])
  for (let s = 0; s < out.length; s++) if (day.flags[i][s] & BLIND) out[s] = Number.NaN
  return out
}
export function measuredInsulation(day: DaySeries, i: number) {
  const first = day.specific.findIndex((value) => value > 0)
  return first < 0 || day.flags[i][first] & BLIND ? Number.NaN : day.insulationKohm[i]
}

const daylightSteps = (day: DaySeries) => day.specific.reduce((count, value) => count + (value > 0 ? 1 : 0), 0)

/** Irradiance (W/m²) from which an interval counts for availability and for the filtered performance ratio. */
export const AVAILABLE_POA = 100
/** A plant at this share of its export limit or more is clipped: no longer a fair measure of its modules. */
export const CLIPPED_SHARE = 0.99
/** Intervals a filtered performance ratio needs to mean anything. */
export const PR_MIN_STEPS = 6

/** Part of a day, from `from` up to (not including) `to` in local solar hours; at least one step is kept. */
export function sliceDay(day: DaySeries, from: number, to: number): DaySeries {
  const last = day.hours.length - 1
  let first = day.hours.findIndex((hour) => hour >= from)
  if (first < 0) first = last
  let end = first
  for (let s = first; s <= last; s++) if (day.hours[s] < to) end = s
  const cut = <T extends { slice(start: number, end: number): T }>(values: T) => values.slice(first, end + 1)
  return {
    date: day.date, hours: cut(day.hours), poa: cut(day.poa), ambientC: cut(day.ambientC), cellC: cut(day.cellC), ids: day.ids,
    kw: day.kw.map(cut), flags: day.flags.map(cut), plantKw: cut(day.plantKw), curtailed: cut(day.curtailed), setpointKw: cut(day.setpointKw),
    specific: cut(day.specific), soilExtra: cut(day.soilExtra), insulationKohm: day.insulationKohm, inverterC: day.inverterC.map(cut),
    stationIds: day.stationIds, transformerC: day.transformerC.map(cut),
  }
}

export type PlantDay = {
  energyKwh: number
  expectedKwh: number
  /** Plane-of-array irradiation, kWh/m². */
  poaKwhM2: number
  /** Performance ratio: energy over what the modules' rating would give for that irradiation. */
  pr: number
  /** Specific yield, kWh per kWp. */
  yieldKwhKwp: number
  peakKw: number
  /** Share of inverter-hours (intervals with the sun at `AVAILABLE_POA` or more) in which the inverter is not stopped. */
  availability: number
  /** Inverter-hours in fault, and stopped for any other reason, over the same intervals. */
  faultHours: number
  stopHours: number
  /** Performance ratio over the intervals that are not curtailed or clipped and have `AVAILABLE_POA` or more; null with
   *  fewer than six. And the same with the modules' temperature taken out: what the ratio would be at 25 °C. */
  prFiltered: number | null
  prTemperature: number | null
  /** Share of inverter-hours in daylight whose data does not arrive. */
  blindShare: number
  /** The hottest the cells get, °C. */
  peakCellC: number
}

export function plantDay(plant: Plant, day: DaySeries, expected: DaySeries = expectedDay(plant, day.date)): PlantDay {
  const dcKwp = ratings(plant).dcKwp, poaKwhM2 = (sum(day.poa) * STEP_HOURS) / 1000
  const energy = energyKwh(day.plantKw)
  let stopped = 0, faults = 0, blind = 0, peak = 0, bright = 0
  for (let i = 0; i < day.plantKw.length; i++) peak = Math.max(peak, day.plantKw[i])
  for (let s = 0; s < day.hours.length; s++) if (day.poa[s] >= AVAILABLE_POA) bright++
  for (const flags of day.flags) {
    for (let s = 0; s < flags.length; s++) {
      if (day.specific[s] <= 0) continue
      if (flags[s] & BLIND) blind++
      if (day.poa[s] < AVAILABLE_POA) continue
      if (flags[s] & FAULT) faults++
      else if (flags[s] & STOPPED) stopped++
    }
  }
  const hours = day.ids.length * daylightSteps(day), inverterHours = day.ids.length * bright
  // The ratio over the fair intervals only, and with the temperature taken out (the modules' coefficient is negative).
  const coefficient = plant.module.tempCoeffPmax / 100, exportKW = plant.exportMW * 1000
  let fairKwh = 0, fairPoa = 0, fairPoaTemperature = 0, fair = 0
  for (let s = 0; s < day.hours.length; s++) {
    if (day.poa[s] < AVAILABLE_POA || day.curtailed[s] || day.plantKw[s] >= CLIPPED_SHARE * exportKW) continue
    fair++
    fairKwh += day.plantKw[s] * STEP_HOURS
    fairPoa += (day.poa[s] / 1000) * dcKwp * STEP_HOURS
    fairPoaTemperature += (day.poa[s] / 1000) * dcKwp * (1 + coefficient * (day.cellC[s] - 25)) * STEP_HOURS
  }
  return {
    energyKwh: energy,
    expectedKwh: energyKwh(expected.plantKw),
    poaKwhM2,
    pr: poaKwhM2 > 0 && dcKwp > 0 ? energy / (poaKwhM2 * dcKwp) : 0,
    yieldKwhKwp: dcKwp > 0 ? energy / dcKwp : 0,
    peakKw: peak,
    availability: inverterHours ? 1 - (stopped + faults) / inverterHours : 0,
    faultHours: faults * STEP_HOURS,
    stopHours: stopped * STEP_HOURS,
    prFiltered: fair >= PR_MIN_STEPS && fairPoa > 0 ? fairKwh / fairPoa : null,
    prTemperature: fair >= PR_MIN_STEPS && fairPoaTemperature > 0 ? fairKwh / fairPoaTemperature : null,
    blindShare: hours ? blind / hours : 0,
    peakCellC: Math.max(...day.cellC),
  }
}

// ---- inverter ranking ----

/** How an inverter stands against its peers: the colour classes of the heat view. */
export type HeatClass = 'normal' | 'slight' | 'low' | 'severe' | 'stopped' | 'nodata'

export type InverterRow = {
  id: string
  kwh: number
  expectedKwh: number
  /** Performance ratio of the inverter over the hours its data arrives; null when it hardly ever does. */
  pr: number | null
  /** Performance ratio against the median of the plant's inverters, as a ratio minus one; null without data. */
  vsPeers: number | null
  heat: HeatClass
}

export const HEAT_CLASSES: readonly HeatClass[] = ['normal', 'slight', 'low', 'severe', 'stopped', 'nodata']

export function heatOf(vsPeers: number | null, stopped: boolean): HeatClass {
  if (stopped) return 'stopped'
  if (vsPeers === null) return 'nodata'
  if (vsPeers >= -0.03) return 'normal'
  if (vsPeers >= -0.1) return 'slight'
  if (vsPeers >= -0.3) return 'low'
  return 'severe'
}

/** Every inverter against the others, worst first; inverters without data come last. An inverter that was stopped for
 *  half the daylight or more counts as stopped. */
export function rankInverters(plant: Plant, day: DaySeries, expected: DaySeries = expectedDay(plant, day.date)): InverterRow[] {
  const kwpInverter = ratings(plant).inverterKwp, daylight = daylightSteps(day)
  const rows = day.ids.map((id, i) => {
    let seenKwh = 0, seenPoa = 0, seen = 0, stopped = 0
    for (let s = 0; s < day.hours.length; s++) {
      if (day.specific[s] <= 0) continue
      if (day.flags[i][s] & STOPPED) stopped++
      if (day.flags[i][s] & BLIND) continue
      seen++
      seenKwh += day.kw[i][s] * STEP_HOURS
      seenPoa += (day.poa[s] / 1000) * STEP_HOURS
    }
    const rated = seenPoa * kwpInverter
    return {
      id, kwh: energyKwh(day.kw[i]), expectedKwh: energyKwh(expected.kw[i]),
      pr: seen < daylight / 2 || rated <= 0 ? null : seenKwh / rated, stopped: stopped >= daylight / 2,
    }
  })
  const known = rows.filter((row) => row.pr !== null).map((row) => row.pr as number).sort((a, b) => a - b)
  const median = known.length ? known[Math.floor(known.length / 2)] : 0
  const result = rows.map((row): InverterRow => {
    const vsPeers = row.pr === null || median <= 0 ? null : row.pr / median - 1
    return { id: row.id, kwh: row.kwh, expectedKwh: row.expectedKwh, pr: row.pr, vsPeers, heat: heatOf(vsPeers, row.stopped) }
  })
  return result.sort((a, b) => (a.vsPeers ?? Infinity) - (b.vsPeers ?? Infinity) || a.id.localeCompare(b.id))
}

// ---- strings of one inverter ----

/** DC power of every string of an inverter at every step, kW: what a string-level data feed would give. A stopped
 *  inverter's strings carry no current. */
export function stringSeries(plant: Plant, day: DaySeries, alarms: readonly SimAlarm[], i: number): Float64Array[] {
  const count = plant.stringsPerInverter, steps = day.hours.length, kwpString = stringKwp(plant), id = day.ids[i]
  const spread = Array.from({ length: count }, (_, k) => 0.995 + 0.008 * unit01(`${id}.S${k + 1}#spread`))
  const faults: { alarm: SimAlarm; index: number; share: number }[] = []
  for (const alarm of alarms) {
    const at = locate(plant, alarm.unitId)
    if (!at || at.type !== 'string' || at.type !== alarm.kind.scope || inverterIndex(plant, at.station, at.local) !== i) continue
    if (alarm.kind.id === 'string-open') faults.push({ alarm, index: at.index - 1, share: 0 })
    else if (alarm.kind.id === 'string-low') faults.push({ alarm, index: at.index - 1, share: LOW_STRING_SHARE })
  }
  const out = Array.from({ length: count }, () => new Float64Array(steps))
  for (let s = 0; s < steps; s++) {
    if (day.flags[i][s] & STOPPED || day.specific[s] <= 0) continue
    const base = kwpString * day.specific[s] * (1 - day.soilExtra[s])
    for (let k = 0; k < count; k++) out[k][s] = base * spread[k]
    for (const fault of faults) if (activeAt(fault.alarm, day.hours[s])) out[fault.index][s] = Math.min(out[fault.index][s], base * spread[fault.index] * fault.share)
  }
  return out
}

export type StringRow = {
  index: number
  /** DC energy the string gives, kWh, against what a healthy one would. */
  kwh: number
  expectedKwh: number
  /** Output against the median of the inverter's strings, minus one. */
  vsPeers: number
}

/** The strings of an inverter side by side. Their energy is DC energy: before the inverter clips it. */
export function stringsOf(plant: Plant, day: DaySeries, alarms: readonly SimAlarm[], id: string): StringRow[] {
  const unit = locate(plant, id)
  if (!unit || unit.type !== 'inverter') return []
  const series = stringSeries(plant, day, alarms, inverterIndex(plant, unit.station, unit.local))
  const expectedKwh = stringKwp(plant) * sum(day.specific) * STEP_HOURS
  const rows = series.map((power, k) => ({ index: k + 1, kwh: energyKwh(power), expectedKwh }))
  const sorted = rows.map((row) => row.kwh).sort((a, b) => a - b), median = sorted[Math.floor(sorted.length / 2)]
  return rows.map((row) => ({ ...row, vsPeers: median > 0 ? row.kwh / median - 1 : 0 }))
}

// ---- where the energy went ----

export type LossStep = { cause: Cause | 'spread'; kwh: number }

/** Expected energy to delivered energy, one cause at a time, in the order of `CAUSES`; what no alarm explains is left as
 *  `spread`. The steps add up to the difference. */
/** Plant output a day lost against a base day, kW per step, never below zero. */
export function lossSeries(base: DaySeries, day: DaySeries) {
  return Float64Array.from(base.plantKw, (kw, s) => Math.max(0, kw - day.plantKw[s]))
}

/** What one alarm alone takes from the plant, kW per step, against the same day without alarms (`base`, simulated
 *  without spread). Null for kinds the simulation does not model yet: no number rather than a false zero. */
export function alarmLossSeries(plant: Plant, date: string, alarm: SimAlarm, base: DaySeries) {
  if (!affectsSimulation(alarm.kind)) return null
  return lossSeries(base, simulateDay(plant, date, [alarm], { spread: false }))
}

/** A loss series read at an hour: the power it takes at that step, kW AC, and the energy lost before it, kWh. */
export function lossUpTo(series: ArrayLike<number>, hours: readonly number[], hour: number) {
  let nowKw = 0, soFarKwh = 0
  for (let s = 0; s < hours.length && hours[s] <= hour; s++) {
    nowKw = series[s]
    if (hours[s] < hour) soFarKwh += series[s] * STEP_HOURS
  }
  return { nowKw, soFarKwh }
}

export function lossBreakdown(plant: Plant, date: string, alarms: readonly SimAlarm[], range?: [number, number]) {
  const energyOf = (series: DaySeries) => energyKwh(range ? sliceDay(series, range[0], range[1]).plantKw : series.plantKw)
  const expected = energyOf(expectedDay(plant, date))
  const steps: LossStep[] = []
  const taken = new Set<Cause>()
  let before = expected
  for (const cause of CAUSES) {
    taken.add(cause)
    const now = energyOf(simulateDay(plant, date, alarms, { causes: new Set(taken), spread: false }))
    steps.push({ cause, kwh: before - now })
    before = now
  }
  const actual = energyOf(simulateDay(plant, date, alarms))
  steps.push({ cause: 'spread', kwh: before - actual })
  return { expectedKwh: expected, actualKwh: actual, steps }
}
