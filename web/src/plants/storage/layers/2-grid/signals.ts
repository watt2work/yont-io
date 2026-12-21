// Layer 2 · Grid and site. What the plant's energy management sees around it, as synthetic, repeatable curves: the
// load and rooftop solar of a commercial-industrial site, the day-ahead price, the grid frequency, and a three-period
// time-of-use tariff. They are representative shapes, not market data; a project replaces them with its own meter
// readings, price series and tariff.

const DAY_S = 86400
const hourOf = (tS: number) => (((tS / 3600) % 24) + 24) % 24
const dayOf = (tS: number) => Math.floor(tS / DAY_S)
const wave = (tS: number, periodS: number, phase = 0) => Math.sin((2 * Math.PI * tS) / periodS + phase)
/** Straight lines between [hour, value] points. */
function between(points: [number, number][], hour: number) {
  let i = 0
  while (i < points.length - 2 && hour > points[i + 1][0]) i++
  const [h0, v0] = points[i], [h1, v1] = points[i + 1]
  return v0 + ((v1 - v0) * (hour - h0)) / (h1 - h0)
}

// A weekday at a factory or a large store: a night base, the working day with a lunch dip, the evening wind-down,
// and short machine starts on top during working hours. Share of the site's peak load.
const LOAD: [number, number][] = [
  [0, .36], [6, .36], [8, .82], [10, .9], [12, .86], [13, .74], [14, .9], [16.5, .88], [18, .6], [20, .44], [24, .36],
]
/** Site load, MW: the working-day shape with short machine starts. */
export function siteLoad(tS: number, peakMW: number) {
  const hour = hourOf(tS)
  const working = hour >= 8 && hour < 17 ? 1 : 0
  const starts = working * Math.max(0, wave(tS, 1300) * wave(tS, 4100, 1) - .55) * .45
  const drift = .02 * wave(tS, 2900, 2) + .015 * wave(tS, 610, 4)
  return Math.max(0, peakMW * (between(LOAD, hour) + starts + drift))
}

/** Rooftop or ground solar beside the site, MW: a clear-day arc with passing clouds. */
export function solar(tS: number, peakMW: number) {
  const hour = hourOf(tS), rise = 6.5, set = 18.5
  if (hour <= rise || hour >= set) return 0
  const arc = Math.sin((Math.PI * (hour - rise)) / (set - rise)) ** 1.3
  const clouds = 1 - .22 * Math.max(0, wave(tS, 5400, dayOf(tS))) * Math.max(0, wave(tS, 1700, 2))
  return peakMW * arc * clouds
}

// Day-ahead price by hour, €/MWh: the evening peak and the midday trough that solar leaves in many markets.
const PRICE = [92, 84, 78, 75, 76, 82, 98, 118, 126, 110, 82, 58, 42, 38, 40, 52, 86, 138, 172, 166, 140, 118, 104, 96]
/** Day-ahead price of the hour, €/MWh; one price per hour, a little different from day to day. */
export function dayAheadPrice(tS: number) {
  const day = dayOf(tS)
  return PRICE[Math.floor(hourOf(tS))] * (1 + .08 * Math.sin(day * 1.7) + .04 * Math.sin(day * 4.3))
}
/** The 24 hourly prices of the day that holds `tS`, €/MWh. */
export const dayPrices = (tS: number) => PRICE.map((_, h) => dayAheadPrice(dayOf(tS) * DAY_S + h * 3600))

export const NOMINAL_HZ = 50
/** Grid frequency, Hz: small wander around 50 Hz and, every six hours, the dip after a large unit trips. */
export function gridFrequency(tS: number) {
  const wander = .035 * (.6 * wave(tS, 600) + .3 * wave(tS, 170, 1) + .1 * wave(tS, 53, 2))
  const since = (((tS - 3000) % 21600) + 21600) % 21600
  const dip = since < 1800 ? -.17 * Math.exp(-since / 240) : 0
  return NOMINAL_HZ + wander + dip
}

// A three-period tariff as many retail tariffs have it: night, day and peak. Representative prices.
export type TouPeriod = 'night' | 'day' | 'peak'
/** The tariff period of an hour: day 06–17, peak 17–22, night 22–06. */
export function touPeriod(tS: number): TouPeriod {
  const hour = hourOf(tS)
  return hour >= 6 && hour < 17 ? 'day' : hour >= 17 && hour < 22 ? 'peak' : 'night'
}
/** Hours left in the tariff period that holds `tS`. */
export function touHoursLeft(tS: number) {
  const hour = hourOf(tS), period = touPeriod(tS)
  return period === 'day' ? 17 - hour : period === 'peak' ? 22 - hour : hour >= 22 ? 30 - hour : 6 - hour
}
export const TARIFF = {
  /** Energy price of each period, €/MWh. */
  energy: { night: 62, day: 112, peak: 184 } as Record<TouPeriod, number>,
  /** Demand charge on the month's highest grid draw, € per MW and month. */
  demandPerMWMonth: 6500,
  /** Capacity payment for frequency containment reserve, € per MW and hour held. */
  fcrPerMWh: 14,
}

/** A data centre running AI training, MW: the IT and cooling base, and while a training job runs, the GPU swing
 *  between compute (all accelerators busy) and the short checkpoint pauses between, in steps of a fifth of the peak
 *  within a minute. Cooling follows the day's heat. */
export function dataCenterLoad(tS: number, peakMW: number) {
  const hour = hourOf(tS)
  const cooling = .04 * Math.sin((2 * Math.PI * (hour - 9)) / 24)
  const training = wave(tS, 9000, dayOf(tS) * 2.1) > -.35
  const inCycle = ((tS % 1200) + 1200) % 1200
  const swing = training ? (inCycle < 900 ? .26 : .03) : 0
  return Math.max(0, peakMW * (.62 + cooling + swing + .01 * wave(tS, 97)))
}

// An EV fast-charging hub: how likely a charger is busy through the day, with the morning and evening peaks.
const EV_BUSY: [number, number][] = [[0, .05], [6, .1], [8, .55], [10, .35], [12, .45], [15, .35], [17, .75], [19.5, .6], [22, .2], [24, .05]]
export const EV_CHARGERS = 4
/** A repeatable number in [0, 1) for a whole number. */
const hashed = (n: number) => { const x = Math.sin(n * 12.9898) * 43758.5453; return x - Math.floor(x) }
/** An EV fast-charging hub, MW: a few chargers, each taking a car for 25 minutes at full power with a taper at the
 *  end as the battery fills, more often at the morning and evening peaks; a small base for lighting and cooling. The
 *  chargers together can draw `peakMW`. */
export function evHubLoad(tS: number, peakMW: number) {
  const slotS = 2400, sessionS = 1500, taperS = 420
  let busy = 0
  for (let k = 0; k < EV_CHARGERS; k++) {
    // A car may come at any time within a 40-minute slot; whether one comes follows the hour's chance.
    const slot = Math.floor(tS / slotS), into = tS - slot * slotS - hashed(slot * 13 + k + .5) * (slotS - sessionS)
    if (into < 0 || into >= sessionS || hashed(slot * 7 + k) >= between(EV_BUSY, hourOf(slot * slotS))) continue
    busy += into < sessionS - taperS ? 1 : 1 - (.7 * (into - (sessionS - taperS))) / taperS
  }
  return peakMW * (.04 + (.96 * busy) / EV_CHARGERS)
}

export type OutageMode = 'none' | 'daily' | 'island'
/** Whether the grid is there: no outage, one outage each day from `startH` for `hours` (to try the backup), or a
 *  site with no grid at all (an off-grid microgrid). */
export function gridUp(tS: number, mode: OutageMode, startH: number, hours: number) {
  if (mode === 'none') return true
  if (mode === 'island') return false
  const since = (((hourOf(tS) - startH) % 24) + 24) % 24
  return since >= hours
}

/** A diesel generator's fuel by the Willans line: a fixed part for its size and a part for its output, litres per
 *  hour. About 0.28 l/kWh at full load and nearly double that at a third of it; a minute from start to taking load. */
export const GENSET = { minLoad: .3, idleLPerMWh: 84, lPerMWh: 196, fuelEurPerL: 1.4, /** From start to taking load, s. */ startS: 60 }
export const gensetFuelLPerH = (ratedMW: number, outMW: number) => (outMW > 0 ? ratedMW * GENSET.idleLPerMWh + outMW * GENSET.lPerMWh : 0)

// A distribution feeder: homes and small businesses with rooftop solar, the kind of feeder where solar lifts the
// voltage at midday and the evening load pulls it down.
const FEEDER: [number, number][] = [
  [0, .42], [5, .36], [7, .55], [9, .5], [12, .48], [15, .52], [17, .72], [19, .98], [21, .9], [23, .58], [24, .42],
]
/** A distribution feeder's load, MW: low midday, the evening peak when people come home. */
export function feederLoad(tS: number, peakMW: number) {
  const drift = .025 * wave(tS, 3700, 1) + .015 * wave(tS, 830, 3)
  return Math.max(0, peakMW * (between(FEEDER, hourOf(tS)) + drift))
}
/** Reactive power the feeder's loads draw for each MW, MVAr: a power factor of about 0.95. */
export const LOAD_Q_PER_MW = .33
/** Voltage the substation holds at the feeder's head, per unit: its tap set a little high, with small upstream swings. */
export const substationVoltage = (tS: number) => 1.02 + .004 * wave(tS, 5000, 2) + .002 * wave(tS, 900, 1)
/** The voltage at the feeder's end, per unit, by the usual drop approximation ΔV ≈ (R·P + X·Q) / V²: power injected
 *  there (P, Q, MW and MVAr, positive into the feeder) raises it; the feeder's resistance and reactance in ohm at its
 *  nominal voltage in kV. */
export const feederVoltage = (vHead: number, pMW: number, qMVAr: number, rOhm: number, xOhm: number, kV: number) =>
  vHead + (rOhm * pMW + xOhm * qMVAr) / (kV * kV)
