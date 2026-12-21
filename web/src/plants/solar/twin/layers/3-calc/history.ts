import type { Plant } from '../1-equipment'
import { alarmKind } from './alarms'
import { detect, fullLoadExcess, heatsinkExcess, ISO_WARN_KOHM, oilExcess, simulatedSignals } from './detect'
import { COOLING_EXTRA_C, energyKwh, expectedDay, ISO_TRIP_KOHM, measuredInsulation, measuredKw, OIL_EXTRA_C, type SimAlarm, simulateDay, STEP_HOURS, unit01 } from './series'
import { type Forecast, forecast, HORIZON_DAYS, theilSen } from './trend'

// Layer 3 · Calculation. Many days of one plant, for what a single day cannot show: a slow fault on its way (insulation
// falling, a cooling fault growing, soiling building up) and a fault that keeps coming back. Each day is simulated
// whole and kept only as a summary: per inverter its morning insulation and how much hotter than its peers it runs at
// full load, per station the same for the transformer oil, the plant's energy against the model, and the stops the
// rules found. A trend through those summaries says when a limit will be reached (predictive maintenance). The slow
// faults are drifts this project makes up, and every rate and limit is an assumption.

/** Full-load heat sink excess at which the heat sink reaches its limit and the inverter starts to derate, and full-load
 *  oil excess at which the transformer's temperature alarm comes. */
export const COOLING_DERATE_C = 20
export const OIL_ALARM_C = 30
/** A trend is read over the last this many days: an older stretch, before a fault began, would flatten it. */
export const TREND_WINDOW = 14
/** Changes a day smaller than these are no trend: insulation (share), temperature (°C). */
const LEAST_ISO_SHARE = 0.005, LEAST_C = 0.1

/** A slow fault, from day `from` of the history (0 = the first day). */
export type Drift =
  /** Insulation (kΩ) from `start`, losing the share `perDay` each day; the inverter trips when it falls under its trip
   *  level, and is mended the day after. */
  | { signal: 'insulation'; unitId: string; from: number; start: number; perDay: number }
  /** A cooling fault on an inverter (`cooling`) or a station's transformer (`oil`), as a share of the usual one,
   *  growing by `perDay` a day. Past its limit the inverter derates, or the transformer's alarm comes. */
  | { signal: 'cooling' | 'oil'; unitId: string; from: number; start: number; perDay: number }
  /** Soiling building up by `perDay` a day, washed off by rain on the days in `rain`. */
  | { signal: 'soiling'; perDay: number; rain: number[] }
  /** An inverter that trips on the days in `days`, from 10:00 for `hours`. */
  | { signal: 'trips'; unitId: string; days: number[]; hours: number }

/** A sample history for the representative plant: one of each. */
export const SAMPLE_DRIFTS: Drift[] = [
  { signal: 'insulation', unitId: 'TM05.INV03', from: 0, start: 600, perDay: 0.05 },
  { signal: 'cooling', unitId: 'TM09.INV04', from: 8, start: 0.2, perDay: 0.04 },
  { signal: 'oil', unitId: 'TM11', from: 0, start: 0.3, perDay: 0.035 },
  { signal: 'soiling', perDay: 0.0012, rain: [8] },
  { signal: 'trips', unitId: 'TM03.INV05', days: [4, 12, 18, 23, 26, 28], hours: 2 },
]

export const addDays = (date: string, days: number) => {
  const [y, m, d] = date.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10)
}

export type HistoryEvent = { unitId: string; what: 'trip' | 'derate' | 'oil-alarm' }

/** What the drifts do on day `d`: the alarms of that day, and what they lead to. */
export function alarmsOn(drifts: readonly Drift[], d: number): { alarms: SimAlarm[]; events: HistoryEvent[]; rain: boolean } {
  const alarms: SimAlarm[] = [], events: HistoryEvent[] = []
  let rain = false
  for (const drift of drifts) {
    switch (drift.signal) {
      case 'insulation': {
        // A little scatter from one morning to the next; the first day under the trip level is a trip, and the fault is
        // mended after it.
        const level = (k: number) => drift.start * (1 - drift.perDay) ** (k - drift.from) * (0.96 + 0.08 * unit01(`${drift.unitId}#iso${k}`))
        let tripped = -1
        for (let k = drift.from; k <= d; k++) {
          if (level(k) < ISO_TRIP_KOHM) {
            tripped = k
            break
          }
        }
        if (d < drift.from || (tripped >= 0 && d > tripped)) break
        if (d === tripped) {
          alarms.push({ kind: alarmKind('inverter-insulation'), unitId: drift.unitId, level: level(d) })
          events.push({ unitId: drift.unitId, what: 'trip' })
        } else alarms.push({ kind: alarmKind('inverter-insulation-drift'), unitId: drift.unitId, level: level(d) })
        break
      }
      case 'cooling': case 'oil': {
        if (d < drift.from) break
        const level = drift.start + drift.perDay * (d - drift.from)
        if (drift.signal === 'cooling') {
          alarms.push({ kind: alarmKind('inverter-cooling'), unitId: drift.unitId, level })
          if (COOLING_EXTRA_C * level >= COOLING_DERATE_C) {
            alarms.push({ kind: alarmKind('inverter-derate'), unitId: drift.unitId })
            events.push({ unitId: drift.unitId, what: 'derate' })
          }
        } else if (OIL_EXTRA_C * level >= OIL_ALARM_C) {
          alarms.push({ kind: alarmKind('transformer-temp'), unitId: drift.unitId, level })
          events.push({ unitId: drift.unitId, what: 'oil-alarm' })
        } else alarms.push({ kind: alarmKind('transformer-cooling'), unitId: drift.unitId, level })
        break
      }
      case 'soiling': {
        rain ||= drift.rain.includes(d)
        const since = Math.max(0, ...drift.rain.filter((day) => day <= d))
        const extra = drift.perDay * (d - since)
        if (extra > 0) alarms.push({ kind: alarmKind('soiling-high'), unitId: 'MET01', level: extra })
        break
      }
      case 'trips':
        if (drift.days.includes(d)) alarms.push({ kind: alarmKind('inverter-trip'), unitId: drift.unitId, from: 10, to: 10 + drift.hours })
        break
    }
  }
  return { alarms, events, rain }
}

export type HistoryDay = {
  date: string
  /** The plant's energy and the healthy model's, kWh. */
  energyKwh: number
  expectedKwh: number
  /** The median inverter's energy against the model: what is common to the whole plant (soiling, mostly). */
  plantRatio: number
  /** Hours with the sun up. */
  sunHours: number
  /** Per inverter: morning insulation (kΩ) and heat sink above peers at full load (°C); per station: oil above peers
   *  at full load (°C). NaN where nothing arrived. */
  insulation: number[]
  heatsink: number[]
  oil: number[]
  /** Stops the rules found on an inverter: a fault or a plain stop. */
  stops: { unitId: string; from: number; to: number; fault: boolean }[]
  /** Whether the weather station's rain gauge saw rain enough to wash the modules. */
  rain: boolean
  /** What the drifts led to that day (not read by the rules: kept to check a forecast against). */
  events: HistoryEvent[]
}

export type History = { plant: Plant; dates: string[]; ids: string[]; stationIds: string[]; days: HistoryDay[] }

/** `count` days of a plant ending on `endDate`, with the drifts in force. */
export function simulateHistory(plant: Plant, endDate: string, count: number, drifts: readonly Drift[]): History {
  const dates = Array.from({ length: count }, (_, k) => addDays(endDate, k - count + 1))
  const days = dates.map((date, d): HistoryDay => {
    const { alarms, events, rain } = alarmsOn(drifts, d)
    const day = simulateDay(plant, date, alarms)
    const expected = expectedDay(plant, date)
    const ratios = day.ids.map((_, i) => {
      const model = energyKwh(expected.kw[i])
      return model > 0 ? energyKwh(measuredKw(day, i).map((kw) => (Number.isNaN(kw) ? 0 : kw))) / model : Number.NaN
    })
    const findings = detect(simulatedSignals(plant, day, alarms))
    return {
      date,
      energyKwh: energyKwh(day.plantKw),
      expectedKwh: energyKwh(expected.plantKw),
      plantRatio: median(ratios.filter((value) => Number.isFinite(value))),
      sunHours: day.specific.filter((value) => value > 0).length * STEP_HOURS,
      insulation: day.ids.map((_, i) => measuredInsulation(day, i)),
      heatsink: fullLoadExcess(heatsinkExcess(plant, day), 1),
      oil: fullLoadExcess(oilExcess(plant, day), 2),
      stops: findings
        .filter((f) => f.rule === 'inverter-fault' || f.rule === 'inverter-offline')
        .map((f) => ({ unitId: f.unitId, from: f.from, to: f.to, fault: f.rule === 'inverter-fault' })),
      rain,
      events,
    }
  })
  const first = simulateDay(plant, dates[0])
  return { plant, dates, ids: first.ids, stationIds: first.stationIds, days }
}

const median = (values: number[]) => {
  if (!values.length) return Number.NaN
  const sorted = [...values].sort((a, b) => a - b)
  const mid = sorted.length >> 1
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

// ---- what the history says ----

export type ConditionSignal = 'insulation' | 'heatsink' | 'oil'

export type MaintenanceItem = {
  unitId: string
  signal: ConditionSignal
  /** The daily values, oldest first, and the limit the forecast runs to, in the signal's unit (kΩ or °C). */
  values: number[]
  limit: number
  forecast: Forecast
}

/** The units whose condition is heading to a limit within the horizon, or is already in warning: soonest first. */
export function maintenanceForecasts(history: History): MaintenanceItem[] {
  const items: MaintenanceItem[] = []
  const consider = (unitId: string, signal: ConditionSignal, values: number[], limit: number, warn: (value: number) => boolean) => {
    const window = values.slice(-TREND_WINDOW)
    const ahead =
      signal === 'insulation'
        ? forecast(window, limit, 'down', { log: true, least: LEAST_ISO_SHARE })
        : forecast(window, limit, 'up', { least: LEAST_C })
    const last = [...window].reverse().find((value) => Number.isFinite(value))
    if (ahead.days !== null || (last !== undefined && warn(last))) items.push({ unitId, signal, values, limit, forecast: ahead })
  }
  history.ids.forEach((id, i) => {
    consider(id, 'insulation', history.days.map((day) => day.insulation[i]), ISO_TRIP_KOHM, (value) => value < ISO_WARN_KOHM)
    consider(id, 'heatsink', history.days.map((day) => day.heatsink[i]), COOLING_DERATE_C, (value) => value >= COOLING_DERATE_C / 2)
  })
  history.stationIds.forEach((id, k) => {
    consider(id, 'oil', history.days.map((day) => day.oil[k]), OIL_ALARM_C, (value) => value >= OIL_ALARM_C / 2)
  })
  return items.sort((a, b) => (a.forecast.days ?? Infinity) - (b.forecast.days ?? Infinity))
}

export type RepeatFault = {
  unitId: string
  /** Stops over the history, and how many of them the inverter called a fault. */
  count: number
  faults: number
  downHours: number
  /** Mean time to repair, and mean time between failures (sun hours it ran, over the stops), hours. */
  mttrHours: number
  mtbfHours: number
  /** Days between one stop and the next, oldest first. */
  gaps: number[]
  lastDate: string
}

/** Inverters that stopped at least `least` times over the history, the most often first. */
export function repeatedFaults(history: History, least = 2): RepeatFault[] {
  const byUnit = new Map<string, { day: number; hours: number; fault: boolean }[]>()
  history.days.forEach((day, d) => {
    for (const stop of day.stops) byUnit.set(stop.unitId, [...(byUnit.get(stop.unitId) ?? []), { day: d, hours: stop.to - stop.from, fault: stop.fault }])
  })
  const sunHours = history.days.reduce((total, day) => total + day.sunHours, 0)
  const out: RepeatFault[] = []
  for (const [unitId, stops] of byUnit) {
    if (stops.length < least) continue
    const downHours = stops.reduce((total, stop) => total + stop.hours, 0)
    out.push({
      unitId, count: stops.length, faults: stops.filter((stop) => stop.fault).length, downHours,
      mttrHours: downHours / stops.length, mtbfHours: (sunHours - downHours) / stops.length,
      gaps: stops.slice(1).map((stop, k) => stop.day - stops[k].day), lastDate: history.dates[stops[stops.length - 1].day],
    })
  }
  return out.sort((a, b) => b.count - a.count || a.mtbfHours - b.mtbfHours)
}

export type WashAdvice = {
  /** The plant's ratio to the model on the last day and on the cleanest day; the share lost to soiling now. */
  ratioNow: number
  ratioClean: number
  lossShare: number
  /** Soiling lost a day now (kWh) and how fast that grows (kWh a day, each day). */
  lossNowKwh: number
  growthKwh: number
  /** Since the last clean (rain or a wash): days, energy lost (kWh) and what it was worth. */
  sinceDate: string
  sinceDays: number
  sinceKwh: number
  sinceValue: number
  washCost: number
  /** A wash pays for itself once the loss since the last clean is worth what the wash costs: now, or in this many days
   *  at the trend (null: not within the horizon). */
  paysNow: boolean
  daysToPay: number | null
}

/** When to wash, from the last rain: the usual rule for soiling that grows steadily, to wash once the loss since the last clean is worth the
 *  cost of a wash. `price` is a unit of money a MWh, `washCost` in the same money. */
export function washAdvice(history: History, price: number, washCost: number): WashAdvice {
  const ratios = history.days.map((day) => day.plantRatio)
  // The last clean is the last rain the gauge saw (a wash would be logged the same way); without one, the first day.
  const since = Math.max(0, history.days.map((day) => day.rain).lastIndexOf(true))
  const ratioClean = Math.max(...ratios.filter((value) => Number.isFinite(value)))
  const losses = history.days.map((day) => (Number.isFinite(day.plantRatio) ? day.expectedKwh * Math.max(0, ratioClean - day.plantRatio) / ratioClean : 0))
  const run = losses.slice(since)
  const sinceKwh = run.reduce((total, value) => total + value, 0)
  const line = theilSen(run.map((_, k) => k), run)
  const last = run.length - 1
  const lossNowKwh = Math.max(0, line.intercept + line.slope * last)
  const sinceValue = (sinceKwh / 1000) * price
  let daysToPay: number | null = null
  if (sinceValue >= washCost) daysToPay = 0
  else if (line.slope > 0 || lossNowKwh > 0) {
    let total = sinceValue
    for (let k = 1; k <= HORIZON_DAYS; k++) {
      total += (Math.max(0, lossNowKwh + line.slope * k) / 1000) * price
      if (total >= washCost) {
        daysToPay = k
        break
      }
    }
  }
  const ratioNow = ratios[ratios.length - 1]
  return {
    ratioNow, ratioClean, lossShare: Math.max(0, (ratioClean - ratioNow) / ratioClean), lossNowKwh, growthKwh: line.slope,
    sinceDate: history.dates[since], sinceDays: history.days.length - since, sinceKwh, sinceValue, washCost,
    paysNow: daysToPay === 0, daysToPay,
  }
}
