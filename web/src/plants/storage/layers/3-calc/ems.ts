import {
  dataCenterLoad, dayAheadPrice, evHubLoad, dayPrices, feederLoad, feederVoltage, GENSET, gensetFuelLPerH, gridFrequency, gridUp, LOAD_Q_PER_MW, NOMINAL_HZ, type OutageMode, siteLoad, solar, substationVoltage, TARIFF, type TouPeriod, touHoursLeft, touPeriod,
} from '../2-grid'

// Layer 3 · Calculations. The energy management system (EMS): at every step it reads the site (load, solar, price,
// frequency, tariff period) and the battery's state of charge and sets the plant's power. Its functions are stacked
// by priority, as in a real plant: frequency containment reserve (FCR) takes its share of power off the top; then, in
// order, each function may set the power, and a function lower down acts only while the ones above it leave the
// battery free. Peak shaving is also a limit: no function may charge the battery into a new site peak. The cells'
// own limits (temperature, voltage) are applied after this by the battery management system in the pack model.
//
// When the grid is lost the plant leaves all of that: it islands, becomes grid-forming (it sets the island's voltage
// and frequency instead of following the grid's) and carries the critical load with the solar and, when the charge
// runs low, a diesel generator. Connected, it is grid-following.
//
// On a distribution feeder the plant also holds the voltage at its end: Volt-VAR gives or takes reactive power by
// the voltage it sees, Volt-Watt charges or discharges when reactive power alone is not enough. Active power keeps
// priority in the converter; reactive power gets what its rating leaves.

export type EmsFunction = 'fcr' | 'volt-var' | 'volt-watt' | 'peak-shaving' | 'ramp-smoothing' | 'backup' | 'self-consumption' | 'tou' | 'arbitrage'
export const EMS_FUNCTIONS: EmsFunction[] = ['fcr', 'volt-var', 'volt-watt', 'peak-shaving', 'ramp-smoothing', 'backup', 'self-consumption', 'tou', 'arbitrage']
export type LoadKind = 'factory' | 'datacenter' | 'feeder' | 'evhub'
export type EmsSettings = {
  /** The functions in priority order, first is served first; switched off ones keep their place. */
  stack: { id: EmsFunction; on: boolean }[]
  /** The state-of-charge window the energy functions use, %. FCR may use the battery outside it. */
  socMin: number
  socMax: number
  /** Peak shaving: the grid draw of the site is held at or below this, MW. */
  peakLimitMW: number
  /** FCR: the power held for frequency response, both ways, MW. */
  fcrMW: number
  /** The synthetic site the plant serves behind the meter: its peak load and its solar, MW. */
  loadPeakMW: number
  pvPeakMW: number
  /** What the load is: a factory or store, or a data centre running AI training. */
  loadKind: LoadKind
  /** Ramp smoothing: the fastest the site's grid draw may change, MW per minute. */
  rampMWPerMin: number
  /** Backup: charge kept for an outage, %; the other functions do not discharge below it. */
  backupSoc: number
  /** The grid: always there, lost once a day from `outageStartH` for `outageHours`, or never there (off-grid). */
  outageMode: OutageMode
  outageStartH: number
  outageHours: number
  /** Share of the load that must be carried through an outage, %; the rest is shed. */
  criticalShare: number
  /** Diesel generator on the site, MW (0: none); started below `gensetStartSoc` while islanded, stopped above `gensetStopSoc`. */
  gensetMW: number
  gensetStartSoc: number
  gensetStopSoc: number
  /** The feeder the plant sits at the end of: nominal voltage, kV, and its resistance and reactance, ohm. */
  feederKV: number
  feederROhm: number
  feederXOhm: number
  /** Volt-VAR: no reactive power within ± `vvBand` % of nominal, all that is left at ± `vvFull` %. */
  vvBand: number
  vvFull: number
}
export type EmsPreset = 'ci' | 'ev' | 'utility' | 'datacenter' | 'microgrid' | 'distribution'
/** The presets in the order the EMS page lists them. */
export const EMS_PRESETS: EmsPreset[] = ['ci', 'ev', 'utility', 'datacenter', 'microgrid', 'distribution']
const STACKS: Record<EmsPreset, EmsFunction[]> = {
  ci: ['peak-shaving', 'tou', 'self-consumption'],
  // A fast-charging hub on a grid connection smaller than its chargers: the battery gives the power boost above it.
  ev: ['peak-shaving', 'tou'],
  utility: ['fcr', 'arbitrage'],
  datacenter: ['backup', 'ramp-smoothing', 'peak-shaving'],
  microgrid: ['backup', 'self-consumption'],
  distribution: ['volt-var', 'volt-watt', 'peak-shaving', 'arbitrage'],
}
/** Rounded to a tenth of a megawatt, or to a kilowatt for a plant under a megawatt. */
const tenth = (mw: number) => (Math.abs(mw) >= 1 ? Math.round(mw * 10) / 10 : Math.round(mw * 1000) / 1000)
/** A starting point for a plant of this power: a commercial-industrial site twice its size, or a grid-scale plant. */
export function emsPreset(preset: EmsPreset, plantMW: number): EmsSettings {
  const first = STACKS[preset]
  const dc = preset === 'datacenter', micro = preset === 'microgrid', dist = preset === 'distribution', ev = preset === 'ev'
  return {
    stack: [...first.map((id) => ({ id, on: true })), ...EMS_FUNCTIONS.filter((id) => !first.includes(id)).map((id) => ({ id, on: false }))],
    socMin: 10, socMax: 95,
    peakLimitMW: tenth(plantMW * (dc ? .95 : dist ? .7 : ev ? .6 : 1.2)), fcrMW: tenth(plantMW * (preset === 'utility' ? .4 : .2)),
    loadPeakMW: tenth(plantMW * (dc ? 1.1 : micro ? .8 : dist ? .9 : ev ? 1.4 : 2)), pvPeakMW: tenth(plantMW * (dc ? .2 : dist ? 1.5 : ev ? .1 : 1.2)),
    loadKind: dc ? 'datacenter' : dist ? 'feeder' : ev ? 'evhub' : 'factory',
    rampMWPerMin: tenth(plantMW * .03),
    backupSoc: dc ? 50 : micro ? 30 : 0,
    outageMode: dc ? 'daily' : micro ? 'island' : 'none', outageStartH: 14, outageHours: 2,
    criticalShare: dc ? 100 : 60,
    gensetMW: dc ? tenth(plantMW * 1.1) : micro ? tenth(plantMW * .5) : 0, gensetStartSoc: 25, gensetStopSoc: micro ? 50 : 80,
    feederKV: 34.5, feederROhm: 7, feederXOhm: 9, vvBand: 1, vvFull: 5,
  }
}
/** Settings kept from an earlier version, filled up with this version's fields and functions. */
export function normalizeEms(saved: Partial<EmsSettings> | null | undefined, plantMW: number): EmsSettings {
  const settings = { ...emsPreset('ci', plantMW), ...(saved ?? {}) }
  const known = settings.stack.filter((item) => EMS_FUNCTIONS.includes(item.id))
  settings.stack = [...known, ...EMS_FUNCTIONS.filter((id) => !known.some((item) => item.id === id)).map((id) => ({ id, on: false }))]
  return settings
}

/** What the EMS reads around the plant at a moment. */
export type EmsSite = { loadMW: number; pvMW: number; price: number; hz: number; period: TouPeriod; gridUp?: boolean; vHead?: number }
const LOADS = { factory: siteLoad, datacenter: dataCenterLoad, feeder: feederLoad, evhub: evHubLoad }
const loadAt = (settings: EmsSettings, tS: number) => LOADS[settings.loadKind](tS, settings.loadPeakMW)
export const emsSite = (settings: EmsSettings, tS: number): EmsSite => ({
  loadMW: loadAt(settings, tS), pvMW: solar(tS, settings.pvPeakMW), price: dayAheadPrice(tS), hz: gridFrequency(tS), period: touPeriod(tS),
  gridUp: gridUp(tS, settings.outageMode, settings.outageStartH, settings.outageHours), vHead: substationVoltage(tS),
})
/** Voltage at the plant's point of connection, per unit, with the plant giving `pMW` and `qMVAr` into the feeder. */
export function pccVoltage(settings: EmsSettings, site: EmsSite, pMW: number, qMVAr: number) {
  return feederVoltage(site.vHead ?? 1, site.pvMW - site.loadMW + pMW, qMVAr - site.loadMW * LOAD_Q_PER_MW, settings.feederROhm, settings.feederXOhm, settings.feederKV)
}
/** The converter's apparent power rating, MVA: a little above the plant's active power, as usual, so that it has
 *  reactive power to give at full output. */
export const converterMVA = (plantMW: number) => plantMW * 1.1
/** The Volt-VAR curve: reactive power for a voltage, MVAr, positive given into the feeder. */
export function voltVar(v: number, qMax: number, settings: EmsSettings) {
  const dev = (v - 1) * 100, band = settings.vvBand, full = Math.max(band + .1, settings.vvFull)
  if (Math.abs(dev) <= band) return 0
  return -Math.sign(dev) * qMax * Math.min(1, (Math.abs(dev) - band) / (full - band))
}
/** The reactive power where the curve and the feeder agree: the voltage the plant's own Q makes gives that Q back.
 *  The curve falls as the voltage rises, so there is one such point; found by halving. */
export function settleVoltVar(settings: EmsSettings, site: EmsSite, pMW: number, plantMW: number) {
  const s = converterMVA(plantMW), qMax = Math.sqrt(Math.max(0, s * s - pMW * pMW))
  let lo = -qMax, hi = qMax
  for (let i = 0; i < 30; i++) {
    const q = (lo + hi) / 2
    if (voltVar(pccVoltage(settings, site, pMW, q), qMax, settings) > q) lo = q
    else hi = q
  }
  const q = (lo + hi) / 2
  return { q, v: pccVoltage(settings, site, pMW, q), qMax }
}
/** Volt-Watt: past 4 % from nominal, active power too, all of it at 6 %: charge when high, discharge when low. */
export const VOLT_WATT = { start: 4, full: 6 }
export type EmsBattery = { soc: number; plantMW: number; plantMWh: number }
/** What the EMS carries from one step to the next: the grid draw it last let through, the generator, the island. */
export type EmsState = {
  tS: number | null; gridMW: number | null; gensetOn: boolean; gensetFromS: number; gensetMW: number; islanded: boolean; islandHz: number; qMVAr: number
}
export const emsState = (): EmsState => ({ tS: null, gridMW: null, gensetOn: false, gensetFromS: 0, gensetMW: 0, islanded: false, islandHz: NOMINAL_HZ, qMVAr: 0 })
/** Grid-forming droop of the island: the frequency falls by half a hertz from no load to the plant's full discharge. */
export const ISLAND_DROOP_HZ = .5
export type EmsSetpoint = {
  /** Plant AC power, MW, positive discharge. */
  mw: number
  /** What each function asked for within that, MW. */
  parts: Partial<Record<EmsFunction, number>>
  /** Power held back for frequency response, MW. */
  reservedMW: number
  /** Islanded and grid-forming; the generator's output then, MW. */
  islanded: boolean
  gensetMW: number
  /** Reactive power given into the feeder, MVAr, and the voltage at the connection with it, per unit. */
  mvar: number
  v: number
}

/** FCR droop: no response within ±10 mHz, full reserve at ±200 mHz; a low frequency calls for discharge. */
export const FCR_DEADBAND_HZ = .01
export const FCR_FULL_HZ = .2
export function fcrResponse(hz: number, reserveMW: number) {
  const dev = NOMINAL_HZ - hz
  if (Math.abs(dev) <= FCR_DEADBAND_HZ) return 0
  const share = (Math.abs(dev) - FCR_DEADBAND_HZ) / (FCR_FULL_HZ - FCR_DEADBAND_HZ)
  return Math.sign(dev) * reserveMW * Math.min(1, share)
}
const clamp01 = (v: number) => Math.max(0, Math.min(1, v))

/** Arbitrage on the day-ahead price: charge in the cheapest hours of the day, discharge in the dearest, as many as
 *  the battery's duration; nothing when the spread does not pay for the round-trip losses. */
function arbitrage(tS: number, roomMW: number, battery: EmsBattery) {
  const prices = dayPrices(tS), hours = Math.max(1, Math.min(8, Math.round(battery.plantMWh / Math.max(.1, battery.plantMW))))
  const order = prices.map((price, h) => ({ price, h })).sort((a, b) => a.price - b.price)
  const cheap = order.slice(0, hours), dear = order.slice(-hours)
  if (dear[0].price * .86 <= cheap[cheap.length - 1].price) return null
  const rate = Math.min(roomMW, battery.plantMWh / hours), hour = Math.floor((((tS / 3600) % 24) + 24) % 24)
  if (cheap.some((item) => item.h === hour)) return -rate
  if (dear.some((item) => item.h === hour)) return rate
  return null
}
/** Time of use: fill the battery over the night period, empty it over the peak period, evenly. */
function timeOfUse(tS: number, site: EmsSite, roomMW: number, battery: EmsBattery, settings: EmsSettings) {
  const left = Math.max(.25, touHoursLeft(tS))
  if (site.period === 'night') return -Math.min(roomMW, (Math.max(0, settings.socMax - battery.soc) / 100) * battery.plantMWh / left)
  if (site.period === 'peak') return Math.min(roomMW, (Math.max(0, battery.soc - settings.socMin) / 100) * battery.plantMWh / left)
  return null
}
/** Self-consumption: store the solar the site does not use; from mid-afternoon, cover the site's draw with it. */
function selfConsumption(tS: number, site: EmsSite) {
  const surplus = site.pvMW - site.loadMW
  if (surplus > 0) return -surplus
  return (((tS / 3600) % 24) + 24) % 24 >= 15 ? -surplus : null
}

/** Energy peak shaving will need over the next twelve hours, MWh, from the site's load and solar forecast. The
 *  synthetic curves stand in for the forecast; a project uses its own day-ahead load and solar forecast. */
export function peakReserveMWh(settings: EmsSettings, tS: number) {
  let need = 0
  for (let at = tS + 450; at < tS + 12 * 3600; at += 900)
    need += Math.max(0, loadAt(settings, at) - solar(at, settings.pvPeakMW) - settings.peakLimitMW) * .25
  return need
}

/** Islanded: the plant forms the grid and balances the critical load against the solar and the generator. The
 *  generator starts when the charge runs low and runs until it is well up again, at least at its minimum loading;
 *  what the battery cannot take is curtailed, what it cannot give is not served. */
function island(settings: EmsSettings, site: EmsSite, tS: number, battery: EmsBattery, state: EmsState | undefined): EmsSetpoint {
  const net = (site.loadMW * settings.criticalShare) / 100 - site.pvMW
  const st = state ?? emsState()
  if (settings.gensetMW <= 0) st.gensetOn = false
  // It starts when the charge runs low, or at once when the load is more than the battery can carry on its own.
  else if (!st.gensetOn && (battery.soc < settings.gensetStartSoc || net > battery.plantMW * .95)) { st.gensetOn = true; st.gensetFromS = tS + GENSET.startS }
  else if (st.gensetOn && battery.soc > settings.gensetStopSoc) st.gensetOn = false
  const gen = st.gensetOn && tS >= st.gensetFromS ? Math.min(settings.gensetMW, Math.max(settings.gensetMW * GENSET.minLoad, net + battery.plantMW * .5)) : 0
  const want = net - gen
  const mw = want > 0 ? Math.min(want, battery.plantMW) * clamp01((battery.soc - settings.socMin) / 2) : Math.max(want, -battery.plantMW) * clamp01((settings.socMax - battery.soc) / 2)
  st.gensetMW = gen
  st.islanded = true
  st.gridMW = null
  st.islandHz = NOMINAL_HZ - (ISLAND_DROOP_HZ * mw) / Math.max(.1, battery.plantMW)
  st.qMVAr = 0
  return { mw, parts: { backup: mw }, reservedMW: 0, islanded: true, gensetMW: gen, mvar: 0, v: 1 }
}

/** The plant power for this moment: the stacked functions, then the state-of-charge window and the power limit. */
export function emsSetpoint(settings: EmsSettings, site: EmsSite, tS: number, battery: EmsBattery, state?: EmsState): EmsSetpoint {
  const dtS = state && state.tS !== null && tS > state.tS ? tS - state.tS : 0
  if (state && (state.tS === null || tS > state.tS)) state.tS = tS
  if (site.gridUp === false) return island(settings, site, tS, battery, state)
  if (state) { state.islanded = false; state.gensetOn = false; state.gensetMW = 0; state.islandHz = site.hz }
  const on = settings.stack.filter((item) => item.on).map((item) => item.id)
  const middle = on.includes('backup') && settings.backupSoc > settings.socMin ? (settings.backupSoc + settings.socMax) / 2 : 50
  // Backup keeps its charge: the other functions see a window that starts above it.
  if (on.includes('backup') && settings.backupSoc > settings.socMin) settings = { ...settings, socMin: settings.backupSoc }
  const reservedMW = on.includes('fcr') ? Math.max(0, Math.min(settings.fcrMW, battery.plantMW)) : 0
  const room = battery.plantMW - reservedMW
  const parts: Partial<Record<EmsFunction, number>> = {}
  let p = 0, claimed = false, reserve: number | undefined
  const add = (id: EmsFunction, mw: number) => { parts[id] = (parts[id] ?? 0) + mw; p += mw }
  for (const id of on) {
    if (id === 'fcr') continue
    if (id === 'peak-shaving') {
      const draw = site.loadMW - site.pvMW - p
      if (draw > settings.peakLimitMW) add(id, draw - settings.peakLimitMW)
      continue
    }
    // Ramp smoothing: the grid draw follows the load, at most the ramp limit per minute; the battery takes the rest,
    // and the draw leans a little towards bringing the charge back to the middle.
    if (id === 'ramp-smoothing') {
      const draw = site.loadMW - site.pvMW - p
      const prev = state?.gridMW ?? draw, step = (settings.rampMWPerMin * dtS) / 60
      const lean = Math.max(-1, Math.min(1, (middle - battery.soc) / 25)) * settings.rampMWPerMin * .5
      const target = Math.max(prev - step, Math.min(prev + step, draw + lean))
      add(id, draw - target)
      continue
    }
    // Volt-Watt: when the voltage is still out past its start with Volt-VAR's help, move active power against it.
    if (id === 'volt-watt') {
      const v = on.includes('volt-var') ? settleVoltVar(settings, site, p, battery.plantMW).v : pccVoltage(settings, site, p, 0)
      const dev = (v - 1) * 100, over = (Math.abs(dev) - VOLT_WATT.start) / (VOLT_WATT.full - VOLT_WATT.start)
      if (over > 0) add(id, -Math.sign(dev) * room * Math.min(1, over))
      continue
    }
    if (id === 'volt-var') continue
    // Backup: when the charge is below the reserve, fill it up before any other energy function acts.
    if (id === 'backup') {
      if (!claimed && battery.soc < settings.socMin - 2) { claimed = true; if (p <= 0) add(id, -Math.min(room, battery.plantMW * .3)) }
      continue
    }
    // Only the highest energy function with something to do acts. Peak shaving above it does not silence it: when
    // both discharge, it tops the power up to what it wants; charging against peak shaving waits.
    if (claimed) continue
    let want = id === 'tou' ? timeOfUse(tS, site, room, battery, settings) : id === 'arbitrage' ? arbitrage(tS, room, battery) : selfConsumption(tS, site)
    if (want === null) continue
    claimed = true
    // Discharge for energy keeps back what peak shaving will need later in the day: above the window's taper, with a
    // quarter more for losses and forecast error.
    if (want > 0 && on.includes('peak-shaving')) {
      reserve ??= peakReserveMWh(settings, tS)
      const spare = ((battery.soc - settings.socMin - 3) / 100) * battery.plantMWh - 1.25 * reserve
      want *= clamp01(spare / (.02 * battery.plantMWh))
    }
    if (p === 0 || (Math.sign(want) === Math.sign(p) && Math.abs(want) > Math.abs(p))) add(id, want - p)
  }
  // Peak shaving as a limit: charging may not lift the site's draw over the cap.
  if (on.includes('peak-shaving')) {
    const draw = site.loadMW - site.pvMW - p
    if (draw > settings.peakLimitMW) add('peak-shaving', draw - settings.peakLimitMW)
  }
  // With FCR on and nothing else to do, bring the charge back towards the middle so the reserve lasts both ways.
  if (reservedMW > 0 && p === 0) add('fcr', room * .2 * Math.max(-1, Math.min(1, (battery.soc - 50) / 40)))
  // The window and the power limit, tapering over the last two points of charge so the power does not jump.
  const limited = p > 0 ? Math.min(p, room) * clamp01((battery.soc - settings.socMin) / 2) : p < 0 ? Math.max(p, -room) * clamp01((settings.socMax - battery.soc) / 2) : 0
  const scale = p === 0 ? 1 : limited / p
  for (const id of Object.keys(parts) as EmsFunction[]) parts[id]! *= scale
  let mw = limited
  if (reservedMW > 0) {
    const raw = fcrResponse(site.hz, reservedMW)
    const response = raw > 0 ? raw * clamp01((battery.soc - 1) / 2) : raw * clamp01((99 - battery.soc) / 2)
    parts.fcr = (parts.fcr ?? 0) + response
    mw += response
  }
  if (state) state.gridMW = site.loadMW - site.pvMW - mw
  const vv = on.includes('volt-var') ? settleVoltVar(settings, site, mw, battery.plantMW) : { q: 0, v: pccVoltage(settings, site, mw, 0) }
  if (state) state.qMVAr = vv.q
  return { mw, parts, reservedMW, islanded: false, gensetMW: 0, mvar: vv.q, v: vv.v }
}

// The running record of what the EMS did, against the same site without the battery, for the results it shows.
export type EmsSample = {
  tS: number; loadMW: number; pvMW: number; batteryMW: number; gridMW: number; baseGridMW: number; price: number; hz: number
  islanded: boolean; gensetMW: number; unservedMW: number
  /** Voltage at the connection with and without the plant, per unit, and its reactive power, MVAr. */
  v: number; baseV: number; mvar: number
}
export type EmsLedger = {
  seconds: number
  /** Highest grid draw of the site with and without the battery, MW. */
  peakMW: number
  basePeakMW: number
  /** Energy bought by the site at the tariff, with and without the battery, €. Exported solar is not paid. */
  costEur: number
  baseCostEur: number
  pvMWh: number
  /** Solar used on the site (directly or through the battery), with and without the battery, MWh. */
  pvUsedMWh: number
  basePvUsedMWh: number
  /** The plant's energy traded at the day-ahead price, €: discharge sells, charge buys. */
  marketEur: number
  /** FCR: time switched on, time with charge left both ways, and the reserve held over that time, MWh. */
  fcrS: number
  fcrReadyS: number
  fcrMWh: number
  /** Fastest change of the grid draw, with and without the battery, MW per minute; the time connected, and the time
   *  the draw changed within the ramp limit with and without the battery; the draws of the last step. */
  maxRamp: number
  baseMaxRamp: number
  rampS: number
  rampOkS: number
  baseRampOkS: number
  lastGrid: number | null
  lastBase: number | null
  /** Time since the grid was lost, s. */
  outageS: number
  /** Islanded: time, critical load asked for, and what was not served, with and without the battery, MWh. */
  islandS: number
  criticalMWh: number
  unservedMWh: number
  baseUnservedMWh: number
  /** Generator: running time and fuel, with and without the battery; solar and surplus curtailed. */
  gensetS: number
  baseGensetS: number
  fuelL: number
  baseFuelL: number
  curtailedMWh: number
  /** Feeder voltage: time connected, time outside ±5 % with and without the plant, the extremes, reactive energy. */
  voltS: number
  outsideS: number
  baseOutsideS: number
  vMin: number
  vMax: number
  baseVMin: number
  baseVMax: number
  mvarh: number
  history: EmsSample[]
}
export const emptyLedger = (): EmsLedger => ({
  seconds: 0, peakMW: 0, basePeakMW: 0, costEur: 0, baseCostEur: 0, pvMWh: 0, pvUsedMWh: 0, basePvUsedMWh: 0, marketEur: 0,
  fcrS: 0, fcrReadyS: 0, fcrMWh: 0, maxRamp: 0, baseMaxRamp: 0, rampS: 0, rampOkS: 0, baseRampOkS: 0, lastGrid: null, lastBase: null, outageS: 0,
  islandS: 0, criticalMWh: 0, unservedMWh: 0, baseUnservedMWh: 0, gensetS: 0, baseGensetS: 0, fuelL: 0, baseFuelL: 0, curtailedMWh: 0,
  voltS: 0, outsideS: 0, baseOutsideS: 0, vMin: Infinity, vMax: -Infinity, baseVMin: Infinity, baseVMax: -Infinity, mvarh: 0, history: [],
})
const SAMPLE_S = 120
const KEEP_S = 86400
/** Add one step: the site at its start, the power the plant gave (MW, positive discharge) and its charge after it;
 *  the EMS state tells the generator's output and the island's frequency. */
export function recordEms(ledger: EmsLedger, settings: EmsSettings, tS: number, dtS: number, batteryMW: number, soc: number, state?: EmsState) {
  const site = emsSite(settings, tS), h = dtS / 3600
  const up = site.gridUp !== false
  let base = site.loadMW - site.pvMW, grid = base - batteryMW, gen = 0, unserved = 0
  if (!up) {
    // No grid: the critical load against the solar, the generator and the battery; the same without the battery,
    // with the generator running whenever the solar falls short.
    const net = (site.loadMW * settings.criticalShare) / 100 - site.pvMW
    gen = state?.gensetMW ?? 0
    const balance = net - gen - batteryMW
    unserved = Math.max(0, balance)
    const baseGen = settings.gensetMW > 0 && net > 0 && ledger.outageS >= GENSET.startS ? Math.min(settings.gensetMW, Math.max(settings.gensetMW * GENSET.minLoad, net)) : 0
    ledger.islandS += dtS
    ledger.criticalMWh += Math.max(0, net + site.pvMW) * h
    ledger.unservedMWh += unserved * h
    ledger.baseUnservedMWh += Math.max(0, net - baseGen) * h
    ledger.curtailedMWh += Math.max(0, -balance) * h
    if (gen > 0) { ledger.gensetS += dtS; ledger.fuelL += gensetFuelLPerH(settings.gensetMW, gen) * h }
    if (baseGen > 0) { ledger.baseGensetS += dtS; ledger.baseFuelL += gensetFuelLPerH(settings.gensetMW, baseGen) * h }
    ledger.pvMWh += site.pvMW * h
    ledger.pvUsedMWh += (site.pvMW - Math.max(0, -balance)) * h
    ledger.basePvUsedMWh += Math.min(site.pvMW, Math.max(0, net + site.pvMW)) * h
    ledger.outageS += dtS
    ledger.lastGrid = ledger.lastBase = null
  } else ledger.outageS = 0
  ledger.seconds += dtS
  if (dtS > 0 && up) {
    if (ledger.lastGrid !== null && ledger.lastBase !== null) {
      const ramp = (Math.abs(grid - ledger.lastGrid) * 60) / dtS, baseRamp = (Math.abs(base - ledger.lastBase) * 60) / dtS
      const within = settings.rampMWPerMin * 1.05 + .01
      ledger.maxRamp = Math.max(ledger.maxRamp, ramp)
      ledger.baseMaxRamp = Math.max(ledger.baseMaxRamp, baseRamp)
      ledger.rampS += dtS
      if (ramp <= within) ledger.rampOkS += dtS
      if (baseRamp <= within) ledger.baseRampOkS += dtS
    }
    ledger.lastGrid = grid
    ledger.lastBase = base
  }
  const hz = up ? site.hz : (state?.islandHz ?? NOMINAL_HZ)
  if (!up) {
    pushSample(ledger, { tS: tS + dtS, loadMW: site.loadMW, pvMW: site.pvMW, batteryMW, gridMW: 0, baseGridMW: 0, price: site.price, hz, islanded: true, gensetMW: gen, unservedMW: unserved,
      v: 1, baseV: 1, mvar: 0 }, tS, dtS)
    return
  }
  const mvar = state?.qMVAr ?? 0
  const v = pccVoltage(settings, site, batteryMW, mvar), baseV = pccVoltage(settings, site, 0, 0)
  ledger.voltS += dtS
  if (Math.abs(v - 1) > .05) ledger.outsideS += dtS
  if (Math.abs(baseV - 1) > .05) ledger.baseOutsideS += dtS
  ledger.vMin = Math.min(ledger.vMin, v); ledger.vMax = Math.max(ledger.vMax, v)
  ledger.baseVMin = Math.min(ledger.baseVMin, baseV); ledger.baseVMax = Math.max(ledger.baseVMax, baseV)
  ledger.mvarh += Math.abs(mvar) * h
  ledger.peakMW = Math.max(ledger.peakMW, grid)
  ledger.basePeakMW = Math.max(ledger.basePeakMW, base)
  const rate = TARIFF.energy[site.period]
  ledger.costEur += Math.max(0, grid) * rate * h
  ledger.baseCostEur += Math.max(0, base) * rate * h
  ledger.pvMWh += site.pvMW * h
  ledger.pvUsedMWh += (site.pvMW - Math.max(0, -grid)) * h
  ledger.basePvUsedMWh += (site.pvMW - Math.max(0, -base)) * h
  ledger.marketEur += batteryMW * site.price * h
  if (settings.stack.some((item) => item.id === 'fcr' && item.on)) {
    ledger.fcrS += dtS
    if (soc > 5 && soc < 95) { ledger.fcrReadyS += dtS; ledger.fcrMWh += settings.fcrMW * h }
  }
  pushSample(ledger, { tS: tS + dtS, loadMW: site.loadMW, pvMW: site.pvMW, batteryMW, gridMW: grid, baseGridMW: base, price: site.price, hz, islanded: false, gensetMW: 0, unservedMW: 0, v, baseV, mvar }, tS, dtS)
}
function pushSample(ledger: EmsLedger, sample: EmsSample, tS: number, dtS: number) {
  if (Math.floor((tS + dtS) / SAMPLE_S) > Math.floor(tS / SAMPLE_S) || !ledger.history.length) {
    ledger.history.push(sample)
    const from = tS + dtS - KEEP_S
    if (ledger.history[0].tS < from) ledger.history = ledger.history.filter((item) => item.tS >= from)
  }
}

/** The results the EMS shows, per day of running where it is money or energy. */
export function emsResults(ledger: EmsLedger) {
  const days = Math.max(ledger.seconds / 86400, 1 / 1440)
  return {
    hours: ledger.seconds / 3600,
    peakMW: ledger.peakMW,
    basePeakMW: ledger.basePeakMW,
    /** Demand charge saved over a month at this peak, €. */
    demandSavingEurMonth: Math.max(0, ledger.basePeakMW - ledger.peakMW) * TARIFF.demandPerMWMonth,
    energySavingEurDay: (ledger.baseCostEur - ledger.costEur) / days,
    selfConsumption: ledger.pvMWh > 0 ? ledger.pvUsedMWh / ledger.pvMWh : null,
    baseSelfConsumption: ledger.pvMWh > 0 ? ledger.basePvUsedMWh / ledger.pvMWh : null,
    marketEurDay: ledger.marketEur / days,
    fcrEurDay: (ledger.fcrMWh * TARIFF.fcrPerMWh) / days,
    fcrAvailability: ledger.fcrS > 0 ? ledger.fcrReadyS / ledger.fcrS : null,
    maxRampMWPerMin: ledger.maxRamp,
    baseMaxRampMWPerMin: ledger.baseMaxRamp,
    /** Share of the connected time the grid draw kept within the ramp limit, with and without the battery. */
    rampWithin: ledger.rampS > 0 ? ledger.rampOkS / ledger.rampS : null,
    baseRampWithin: ledger.rampS > 0 ? ledger.baseRampOkS / ledger.rampS : null,
    islandHours: ledger.islandS / 3600,
    /** Share of the critical load served while islanded, with and without the battery. */
    served: ledger.criticalMWh > 0 ? 1 - ledger.unservedMWh / ledger.criticalMWh : null,
    baseServed: ledger.criticalMWh > 0 ? 1 - ledger.baseUnservedMWh / ledger.criticalMWh : null,
    unservedMWh: ledger.unservedMWh,
    gensetHoursDay: ledger.gensetS / 3600 / days,
    baseGensetHoursDay: ledger.baseGensetS / 3600 / days,
    fuelLDay: ledger.fuelL / days,
    baseFuelLDay: ledger.baseFuelL / days,
    fuelSavingEurDay: ((ledger.baseFuelL - ledger.fuelL) * GENSET.fuelEurPerL) / days,
    curtailedMWhDay: ledger.curtailedMWh / days,
    /** Share of the connected time the voltage stayed within ±5 %, with and without the plant; its extremes, pu. */
    voltWithin: ledger.voltS > 0 ? 1 - ledger.outsideS / ledger.voltS : null,
    baseVoltWithin: ledger.voltS > 0 ? 1 - ledger.baseOutsideS / ledger.voltS : null,
    vMin: ledger.vMin, vMax: ledger.vMax, baseVMin: ledger.baseVMin, baseVMax: ledger.baseVMax,
    mvarhDay: ledger.mvarh / days,
  }
}
