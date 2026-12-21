import { blocksFor, CONTROL_LOAD_KW, COOLING, identityOf, layoutOf, type Plant, type Production, ratings, representativeProduction, type UnitPlace, unitPlaces } from '../1-equipment'
import { type Duty, sohAfter, TYPICAL_DUTY } from './aging'
import { blockHeatLoad, hvacElectricKW } from './bos'
import { ALARM_LIMITS } from './alarms'
import { type Fault, scenarioFaults } from './faults'
import { groupByIdentity } from './groups'
import { CHARGE_DERATE, cellParams, DISCHARGE_DERATE } from './model'
import { dcOf, PCS_DERATE, packStats } from './pack'
import { RUNAWAY, runawaySpread, runawaySummary } from './runaway'
import { advanceSim, createSim, type PlantSim, setSimFaults, simPack } from './sim'
import { sunAt } from './thermal'

// Layer 3 · Calculations. Operator cases: a question a shift would ask, answered from the twin's own model run. Each
// case starts the plant healthy, lets one fault appear, watches the readings a monitoring system would have, and keeps
// the evidence an advisor (a rule here, a local language model later) needs: readings with an id, a time and a
// quality, the checks made on them, and the team the alarm goes to. The decision stays with the team.
//
// The unit an operator acts on is the module (it can be replaced) and the rack (it can be switched off), never a cell,
// so a case reads module values: the hottest sensor of a module and its lowest cell voltage, as a battery management
// system reports them.
export type CaseId = 'B01' | 'B02' | 'B03' | 'B04' | 'B05' | 'B06' | 'B07' | 'B08'
export const CASE_IDS: CaseId[] = ['B01', 'B02', 'B03', 'B04', 'B05', 'B06', 'B07', 'B08']
/** The team a case goes to for review. */
export type CaseQueue = 'battery' | 'hvac' | 'pcs' | 'scada' | 'electrical' | 'asset' | 'emergency'
export type CaseLevel = 'warning' | 'critical'
/** Where a reading or a decision points, down to the module. */
export type CasePlace = { block: number; rack?: number; module?: number }
/** What a reading measures. */
export type CaseSignal = 'module-max-temp' | 'peer-module-max-temp' | 'neighbour-module-max-temp' | 'module-min-volt' | 'peer-module-min-volt' | 'rack-coolant' | 'block-coolant' | 'rack-current' | 'block-rack-current'
  | 'outdoor-temp' | 'hvac-set' | 'block-supply' | 'peer-block-supply' | 'block-max-temp' | 'peer-block-max-temp' | 'block-temp-limited-racks'
  | 'block-power-request' | 'block-power' | 'peer-block-rack-current' | 'neighbour-module-min-volt' | 'rack-soc' | 'peer-rack-soc'
  | 'discharge-energy-before' | 'discharge-energy' | 'discharge-power' | 'discharge-hours-before' | 'discharge-hours' | 'soh-before' | 'soh' | 'soh-expected'
  | 'duty-cycles' | 'duty-cell-temp' | 'discharge-temp-limited-racks' | 'rack-stop-spread'
  | 'pcs-sink' | 'peer-pcs-sink' | 'pcs-loss' | 'peer-pcs-loss' | 'pcs-power-request' | 'pcs-power'
  | 'batch-failed' | 'batch-units' | 'batch-rate' | 'rest-rate' | 'batch-blocks' | 'mixed-batch-rate' | 'mixed-rest-rate'
  | 'h2' | 'h2-far' | 'co' | 'smoke' | 'agent-released'
  | 'outdoor-peak' | 'aux-energy' | 'aux-expected' | 'aux-share' | 'day-discharged' | 'plan-discharged' | 'hvac-energy' | 'peer-hvac-energy'
  | 'heat-removed' | 'peer-heat-removed' | 'hvac-cop' | 'peer-hvac-cop' | 'peer-hvac-set'
  | 'failed-cell-temp' | 'peer-cell-temp' | 'heat-lift' | 'batch-lift' | 'batch-failed-early' | 'batch-failed-late' | 'failed-racks'
export type CaseReading = {
  /** Short id the advice cites, r1, r2 … */
  id: string
  /** Seconds from the start of the run (months from commissioning for a case read in months, B07). */
  tS: number
  signal: CaseSignal
  at: CasePlace
  value: number
  unit: '°C' | 'V' | 'A' | 'MW' | 'racks' | '%' | 'MWh' | 'h' | 'min' | 'cycles' | 'kW' | 'modules' | 'blocks' | '×' | 'kWh' | 'COP' | 'ppm' | 'state'
  /** Synthetic readings are all good; a live link may mark them suspect or stale, and the advice must then hold back. */
  quality: 'good' | 'suspect' | 'stale'
}
/** A check made on the readings, with the readings it rests on and whether its condition holds. */
export type CaseCheck = {
  kind: 'local' | 'cooling' | 'load' | 'sensor' | 'block-wide' | 'site' | 'imbalance' | 'thermal' | 'capacity' | 'dispatch' | 'early-rack' | 'ageing-rate' | 'battery'
    | 'batch' | 'spread' | 'same-air' | 'trend' | 'weather' | 'setpoint' | 'short' | 'suppression'
  holds: boolean; refs: string[]
}
/** What the advice asks for: take a rack offline, have the cooling unit repaired, swap a module, or keep watching. */
export type CaseAction = 'isolate-rack' | 'repair-hvac' | 'replace-module' | 'capacity-test' | 'service-pcs' | 'contain-batch' | 'inspect-block' | 'service-hvac' | 'emergency-isolate' | 'verify-gas' | 'watch'
export type CaseResult = {
  id: CaseId
  /** The injected fault; none when the case is wear rather than a fault (B04). */
  fault: Fault | null
  /** Where the case points: the module and the rack that would be switched off, or a whole block. */
  place: CasePlace
  /** Power the plant ran at, as a share of its rating (positive: discharge). */
  share: number
  startSoc: number
  /** Outdoor air the run had, °C. */
  ambientC: number
  /** When the fault appeared, when the warning and the critical alarm rose, and when the run stopped (s). */
  onsetS: number
  warnS: number | null
  criticalS: number | null
  endS: number
  /** Every five minutes, the series the case is read from (named by the case: B01 module, peers, gap; B02 power …).
   * A case read over months (B07) counts its times in months from commissioning instead of seconds; a case over a day
   * (B08) in seconds from midnight. */
  trace: { tS: number[]; series: Record<string, number[]>; unit?: 'month' | 'day' }
  readings: CaseReading[]
  checks: CaseCheck[]
  advice: { level: CaseLevel | null; queue: CaseQueue; notifyShift: boolean; action: CaseAction }
  /** Energy the case cost, MWh: what the plant was asked for and could not give or take. */
  lostMWh: number
  /** The plant at the decision moment, to open the twin on. */
  sim: PlantSim
  /** For a wear case: the plant's age and duty, so the twin opens at the same health. */
  ageing?: { years: number; duty: Duty }
  /** B06: when the cell vented and when its runaway is expected (s), and what the runaway model projects an hour on. */
  runaway?: { ventS: number | null; runawayS: number | null; cells60: number; modules60: number; racks60: number; smokeS: number | null }
  /** B05: when the converter first gave less than asked (s), if it did. */
  derateS?: number | null
  /** B07: every module that failed (each with a weak cell), so the twin opens with all of them; and the batch it points at. */
  faults?: Fault[]
  batch?: { id: string; made: string; others: string[]; mixedOther: string }
}

/** Module warning and critical gaps to the other modules of the rack, K; a cooling or load difference counts above these. */
export const CASE_LIMITS = {
  moduleWarn: 5, moduleCritical: ALARM_LIMITS.cellHot, neighbourK: 1, coolantK: 1, currentShare: 0.05, voltGapV: 0.004, sensorStepK: 5,
  /** B03: a module's lowest cell this far below the other modules' is a warning; a step this big in five minutes, a
   * sensor; a module within this of the others is with them, V; and a module this much warmer than the others, K. */
  voltDriftV: 0.1, voltStepV: 0.15, voltWithV: 0.03, warmK: 2,
  /** B04: energy and health falling by the same share within this, points; health this far below the expected curve is
   * a warning, points; racks stopping within this of each other stopped together, min. */
  capacityMatchPct: 1.5, fadeExtraPct: 2, stopSpreadMin: 15,
  /** B05: a converter's heat sink this far above the others' is a warning, K (the alarm rule's limit); one that warms this
   * many times more per kilowatt lost than the others is short of cooling; and a heat sink this hot, close to where the
   * converter stops, is critical, °C. */
  pcsHotK: ALARM_LIMITS.pcsHot, pcsCoolingRatio: 1.5, pcsCriticalC: 90,
  /** B07: a batch with at least this many failed modules and this many times the failure rate of the rest stands out;
   * failed modules this much warmer than their block's others point at heat, K (warmK above). */
  batchUnits: 3, batchLift: 2,
  /** B08: the plant's own consumption this far above what the twin expects for the day's weather and dispatch is a
   * warning, %; a block's cooling unit drawing this many times its peers' energy stands out, and one removing heat with
   * this share of its peers' COP, or taking in this many times their heat, tells its cooling from its load. */
  auxExcessPct: 5, hvacRatio: 1.3, copShare: 0.8, heatRatio: 1.15,
}
const SAMPLE_S = 300
/** A case's run starts at 13:00, so its times read as a shift's clock. */
export const CASE_CLOCK_START = 13 * 3600
export function caseClock(tS: number) {
  const minutes = Math.round((CASE_CLOCK_START + tS) / 60) % 1440
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
}

/** First month of a case read in months (B07): when the plant was commissioned. */
export const COMMISSIONED = { year: 2025, month: 6 }
/** A month from commissioning as YYYY-MM, the same in either language. */
export function caseMonth(months: number) {
  const index = COMMISSIONED.year * 12 + COMMISSIONED.month - 1 + Math.round(months)
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, '0')}`
}
/** A case's time as it reads: a month for a case read in months, the shift's clock otherwise. */
export const caseTime = (run: Pick<CaseResult, 'trace'>, tS: number) => (run.trace.unit === 'month' ? caseMonth(tS) : run.trace.unit === 'day' ? dayClock(tS) : caseClock(tS))
/** Time of a day from midnight, up to 24:00. */
export function dayClock(tS: number) {
  const minutes = Math.round(tS / 60)
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
}

const median = (items: number[]) => {
  const sorted = [...items].sort((a, b) => a - b)
  const mid = sorted.length >> 1
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

/** B01 · A module hotter than the other modules of its rack: a heat source inside it, a cooling fault or a bad sensor? */
export function moduleHeatCase(plant: Plant, options: { share?: number; startSoc?: number; onsetS?: number; maxS?: number; healthy?: boolean } = {}): CaseResult {
  // A healthy run never gets the fault and runs to the end: any alarm in it is a false alarm.
  const { share = 0.4, startSoc = 90, onsetS = 1200, maxS = 4 * 3600, healthy = false } = options
  const r = ratings(plant)
  const blocks = blocksFor(plant, r.plantMWh)
  const fault = scenarioFaults('hot-cell', plant, blocks)[0]
  const { racks, modules } = layoutOf(plant)
  const place = { block: fault.block, rack: fault.rack ?? 1, module: fault.module ?? 1 }
  const rackIndex = (rack: number) => (place.block - 1) * racks + rack - 1
  const mw = share * r.plantMW
  const sim = createSim({ soc: startSoc, power: mw, rackTemp: 28, plant, blocks, faults: [] })
  const others = Array.from({ length: modules }, (_, i) => i + 1).filter((m) => m !== place.module)
  const look = () => {
    const pack = simPack(sim)
    const temp = (module: number) => packStats(pack, pack.temp, { block: place.block, rack: place.rack, module })?.max ?? Number.NaN
    const volt = (module: number) => packStats(pack, pack.volt, { block: place.block, rack: place.rack, module })?.min ?? Number.NaN
    const rackOf = (values: Float32Array) => Array.from({ length: racks }, (_, i) => values[rackIndex(i + 1)])
    const neighbours = [place.module - 1, place.module + 1].filter((m) => m >= 1 && m <= modules)
    return {
      tS: sim.tS, module: temp(place.module), peers: median(others.map(temp)), neighbour: Math.max(...neighbours.map(temp)),
      volt: volt(place.module), peerVolt: median(others.map(volt)),
      coolant: pack.rackCoolantC[rackIndex(place.rack)], blockCoolant: median(rackOf(pack.rackCoolantC)),
      current: pack.rackCurrent[rackIndex(place.rack)], blockCurrent: median(rackOf(pack.rackCurrent)),
    }
  }
  type Look = ReturnType<typeof look>
  const looks: Look[] = [look()]
  let warnS: number | null = null
  let criticalS: number | null = null
  let faulty = false
  while (sim.tS < maxS && criticalS === null) {
    if (!healthy && !faulty && sim.tS >= onsetS) { setSimFaults(sim, [fault]); faulty = true }
    advanceSim(sim, () => mw, SAMPLE_S)
    const now = look()
    looks.push(now)
    const gap = now.module - now.peers
    if (warnS === null && gap > CASE_LIMITS.moduleWarn) warnS = now.tS
    if (gap > CASE_LIMITS.moduleCritical) criticalS = now.tS
  }
  const first = looks.find((item) => item.tS >= onsetS) ?? looks[0]
  const before = looks.filter((item) => item.tS <= onsetS).at(-1) ?? looks[0]
  const warned = looks.find((item) => item.tS === warnS) ?? null
  const last = looks[looks.length - 1]

  // The evidence packet: the module's temperature before, at the warning and now; its peers and neighbours now; the
  // voltage, cooling and current of its rack now.
  const readings: CaseReading[] = []
  const add = (tS: number, signal: CaseSignal, at: CasePlace, value: number, unit: CaseReading['unit']) => {
    const id = `r${readings.length + 1}`
    readings.push({ id, tS, signal, at, value, unit, quality: 'good' })
    return id
  }
  const moduleAt = { ...place }, rackAt = { block: place.block, rack: place.rack }, blockAt = { block: place.block }
  const rBefore = add(before.tS, 'module-max-temp', moduleAt, before.module, '°C')
  const rWarn = warned ? add(warned.tS, 'module-max-temp', moduleAt, warned.module, '°C') : null
  const rNow = add(last.tS, 'module-max-temp', moduleAt, last.module, '°C')
  const rPeers = add(last.tS, 'peer-module-max-temp', rackAt, last.peers, '°C')
  const rNeighbour = add(last.tS, 'neighbour-module-max-temp', rackAt, last.neighbour, '°C')
  const rVolt = add(last.tS, 'module-min-volt', moduleAt, last.volt, 'V')
  const rPeerVolt = add(last.tS, 'peer-module-min-volt', rackAt, last.peerVolt, 'V')
  const rCoolant = add(last.tS, 'rack-coolant', rackAt, last.coolant, '°C')
  const rBlockCoolant = add(last.tS, 'block-coolant', blockAt, last.blockCoolant, '°C')
  const rCurrent = add(last.tS, 'rack-current', rackAt, last.current, 'A')
  const rBlockCurrent = add(last.tS, 'block-rack-current', blockAt, last.blockCurrent, 'A')

  // The checks an engineer would make. Heat that stays in one module while its neighbours, its rack's cooling and its
  // current are normal points inside the module; a slow rise with a voltage sag says the heat is real, not a sensor.
  const steps = looks.slice(1).map((item, i) => item.module - looks[i].module)
  const local = last.neighbour - last.peers < CASE_LIMITS.neighbourK
  const coolingFault = last.coolant - last.blockCoolant > CASE_LIMITS.coolantK
  // Currents are compared by size: charging currents are negative, and an empty or full plant carries none.
  const loadHigh = Math.abs(last.current) - Math.abs(last.blockCurrent) > Math.max(CASE_LIMITS.currentShare * Math.abs(last.blockCurrent), 1)
  const jumped = Math.max(...steps) > CASE_LIMITS.sensorStepK
  const sagging = last.peerVolt - last.volt > CASE_LIMITS.voltGapV
  const checks: CaseCheck[] = [
    { kind: 'local', holds: local, refs: [rNow, rPeers, rNeighbour] },
    { kind: 'cooling', holds: coolingFault, refs: [rCoolant, rBlockCoolant] },
    { kind: 'load', holds: loadHigh, refs: [rCurrent, rBlockCurrent] },
    { kind: 'sensor', holds: jumped && !sagging, refs: [rBefore, ...(rWarn ? [rWarn] : []), rNow, rVolt, rPeerVolt] },
  ]
  const level: CaseLevel | null = criticalS !== null ? 'critical' : warnS !== null ? 'warning' : null
  // A real heat source in one module: switch its rack off and swap the module. Anything else is watched and goes to the
  // team the check points at.
  const inside = local && !coolingFault && !loadHigh && !(jumped && !sagging)
  return {
    id: 'B01', fault, place, share, startSoc, ambientC: 25, onsetS: first.tS > onsetS ? onsetS : first.tS, warnS, criticalS, endS: last.tS,
    trace: {
      tS: looks.map((item) => item.tS),
      series: { module: looks.map((item) => item.module), peers: looks.map((item) => item.peers), gap: looks.map((item) => item.module - item.peers) },
    },
    readings, checks,
    advice: {
      level, queue: coolingFault ? 'hvac' : jumped && !sagging ? 'scada' : 'battery', notifyShift: level === 'critical',
      action: inside && level !== null ? 'isolate-rack' : 'watch',
    },
    lostMWh: 0,
    sim,
  }
}

/** The temperature above which the battery management system starts to cut the current, °C, charging or discharging. */
export const derateFromC = (charging: boolean) => (charging ? CHARGE_DERATE : DISCHARGE_DERATE).filter(([, f]) => f >= 1).at(-1)![0]
/** B02 levels: the derate is a warning; cells at this temperature, close to where the current stops, are critical, °C. */
export const B02_CRITICAL_C = 50

/**
 * B02 · Why did a block cut its power? The cooling unit of one block stops on a summer afternoon while the plant charges
 * at full power. Nothing takes the heat out of that block, its cells warm, and past the derate temperature the battery
 * management system cuts the current of every rack in it. The plant falls short of what it was asked for.
 */
export function blockDerateCase(plant: Plant, options: { share?: number; startSoc?: number; ambientC?: number; onsetS?: number; maxS?: number; healthy?: boolean } = {}): CaseResult {
  const { share = -1, startSoc = 10, ambientC = 35, onsetS = 1200, maxS = 3 * 3600, healthy = false } = options
  const r = ratings(plant)
  const blocks = blocksFor(plant, r.plantMWh)
  const fault = scenarioFaults('hvac-fail', plant, blocks)[0]
  const { racks } = layoutOf(plant)
  const block = fault.block
  const mw = share * r.plantMW
  const charging = share < 0
  // The sun follows the case's own clock, so 13:00 has the afternoon sun on the containers.
  const climate = { ambientAt: () => ambientC, sunAt: (tS: number) => sunAt(((CASE_CLOCK_START + tS) / 3600) % 24) }
  const sim = createSim({ soc: startSoc, power: mw, rackTemp: 28, plant, blocks, faults: [], climate })
  const setC = COOLING[plant.module.cooling].setC
  const others = Array.from({ length: blocks }, (_, i) => i + 1).filter((b) => b !== block)
  const look = () => {
    const pack = simPack(sim)
    const hottest = (b: number) => packStats(pack, pack.temp, { block: b })?.max ?? Number.NaN
    const currents = (b: number) => Array.from(sim.rackCurrent.slice((b - 1) * racks, b * racks))
    const sum = (items: number[]) => items.reduce((total, item) => total + item, 0)
    const all = sum(Array.from(sim.rackCurrent))
    // The block's share of the plant's power by its share of the current: the racks of a plant sit at about one voltage.
    const blockMW = all ? (sim.actualMW * sum(currents(block))) / all : 0
    return {
      tS: sim.tS, request: sim.requestMW / blocks, power: blockMW,
      temp: hottest(block), peerTemp: median(others.map(hottest)),
      supply: setC + sim.offset + sim.supplyRise[block - 1], peerSupply: median(others.map((b) => setC + sim.offset + sim.supplyRise[b - 1])),
      limited: sim.rackLimit.slice((block - 1) * racks, block * racks).filter((reason) => reason === 'temperature').length,
      peerLimited: Math.max(...others.map((b) => sim.rackLimit.slice((b - 1) * racks, b * racks).filter((reason) => reason === 'temperature').length)),
      current: median(currents(block)), peerCurrent: median(others.flatMap(currents)),
      soc: Array.from(sim.soc).reduce((total, item) => total + item, 0) / sim.soc.length,
    }
  }
  type Look = ReturnType<typeof look>
  const looks: Look[] = [look()]
  let warnS: number | null = null
  let criticalS: number | null = null
  let faulty = false
  let lostMWh = 0
  // The run stops twenty minutes into the derate, at the critical temperature, when the plant is full or empty, or late.
  const ended = (now: Look) => (warnS !== null && now.tS >= warnS + 1200) || criticalS !== null || (charging ? now.soc >= 99 : now.soc <= 1)
  while (sim.tS < maxS && !ended(looks[looks.length - 1])) {
    if (!healthy && !faulty && sim.tS >= onsetS) { setSimFaults(sim, [fault]); faulty = true }
    advanceSim(sim, () => mw, SAMPLE_S)
    const now = look()
    looks.push(now)
    if (now.limited > 0 || now.peerLimited > 0) {
      if (warnS === null) warnS = now.tS
      lostMWh += Math.max(0, Math.abs(now.request) - Math.abs(now.power)) * (SAMPLE_S / 3600)
    }
    if (criticalS === null && Math.max(now.temp, now.peerTemp) >= B02_CRITICAL_C) criticalS = now.tS
  }
  const before = looks.filter((item) => item.tS <= onsetS).at(-1) ?? looks[0]
  const last = looks[looks.length - 1]

  // The evidence packet: the weather and the set point, the cooling supply of the block and of the others, the block's
  // hottest cells then and now against the other blocks, the racks cut for temperature, and its power and current.
  const readings: CaseReading[] = []
  const add = (tS: number, signal: CaseSignal, value: number, unit: CaseReading['unit']) => {
    const id = `r${readings.length + 1}`
    readings.push({ id, tS, signal, at: { block }, value, unit, quality: 'good' })
    return id
  }
  const rOutdoor = add(before.tS, 'outdoor-temp', ambientC, '°C')
  const rSet = add(before.tS, 'hvac-set', setC, '°C')
  const rSupply = add(last.tS, 'block-supply', last.supply, '°C')
  const rPeerSupply = add(last.tS, 'peer-block-supply', last.peerSupply, '°C')
  const rTempBefore = add(before.tS, 'block-max-temp', before.temp, '°C')
  const rTemp = add(last.tS, 'block-max-temp', last.temp, '°C')
  const rPeerTemp = add(last.tS, 'peer-block-max-temp', last.peerTemp, '°C')
  const rLimited = add(last.tS, 'block-temp-limited-racks', last.limited, 'racks')
  const rRequest = add(last.tS, 'block-power-request', last.request, 'MW')
  const rPower = add(last.tS, 'block-power', last.power, 'MW')
  const rCurrent = add(last.tS, 'block-rack-current', last.current, 'A')
  const rPeerCurrent = add(last.tS, 'peer-block-rack-current', last.peerCurrent, 'A')

  // The checks: the block's cooling supply runs above the others' (the unit is not cooling); the cut is for temperature
  // and takes the whole block, not one rack; the other blocks run normally, so it is not the weather or the grid; and
  // the cells warmed step by step with the supply, so no sensor made it up.
  const steps = looks.slice(1).map((item, i) => item.temp - looks[i].temp)
  const coolingFault = last.supply - last.peerSupply > CASE_LIMITS.coolantK
  const blockWide = last.limited >= Math.ceil(racks * 0.8)
  const siteNormal = last.peerLimited === 0 && last.peerTemp < derateFromC(charging)
  const jumped = Math.max(0, ...steps) > CASE_LIMITS.sensorStepK
  const checks: CaseCheck[] = [
    { kind: 'cooling', holds: coolingFault, refs: [rSet, rSupply, rPeerSupply] },
    { kind: 'block-wide', holds: blockWide, refs: [rTemp, rLimited] },
    { kind: 'site', holds: siteNormal, refs: [rPeerTemp, rCurrent, rPeerCurrent] },
    { kind: 'sensor', holds: jumped && !coolingFault, refs: [rTempBefore, rTemp, rSupply] },
  ]
  // The outdoor reading is cited by the advice, not by a check.
  void rOutdoor; void rRequest; void rPower
  const level: CaseLevel | null = criticalS !== null ? 'critical' : warnS !== null ? 'warning' : null
  return {
    id: 'B02', fault, place: { block }, share, startSoc, ambientC, onsetS, warnS, criticalS, endS: last.tS,
    trace: {
      tS: looks.map((item) => item.tS),
      series: {
        request: looks.map((item) => Math.abs(item.request)), power: looks.map((item) => Math.abs(item.power)),
        temp: looks.map((item) => item.temp), peerTemp: looks.map((item) => item.peerTemp),
      },
    },
    readings, checks,
    advice: {
      level, queue: coolingFault ? 'hvac' : 'battery',
      // A block that cannot give its share changes what the plant can promise: the shift has to know at once.
      notifyShift: level !== null,
      action: level !== null && coolingFault ? 'repair-hvac' : 'watch',
    },
    lostMWh, sim,
  }
}

/**
 * B03 · Why does one rack's voltage fall away at the end of a discharge? A worn cell in one module has less capacity and
 * a little more resistance than the others. At the top of the charge the whole rack reads alike; as the charge runs out
 * the worn cell gets there first, its voltage drops off the LFP plateau and drags its module down, and at the cut-off
 * voltage the battery management system stops the rack while the others go on. The rack strands what its good cells
 * still hold. Balancing cannot give a cell back the capacity it lost: the module is replaced.
 */
export function weakModuleCase(plant: Plant, options: { share?: number; startSoc?: number; maxS?: number; healthy?: boolean } = {}): CaseResult {
  const { share = 1, startSoc = 90, maxS = 8 * 3600, healthy = false } = options
  const r = ratings(plant)
  const blocks = blocksFor(plant, r.plantMWh)
  const fault = scenarioFaults('weak-cell', plant, blocks)[0]
  const { racks, modules } = layoutOf(plant)
  const place = { block: fault.block, rack: fault.rack ?? 1, module: fault.module ?? 1 }
  const rackIndex = (rack: number) => (place.block - 1) * racks + rack - 1
  const mw = share * r.plantMW
  // A worn cell does not appear during a discharge: it is there from the start, and the case follows one discharge.
  const sim = createSim({ soc: startSoc, power: mw, rackTemp: 28, plant, blocks, faults: healthy ? [] : [fault] })
  const others = Array.from({ length: modules }, (_, i) => i + 1).filter((m) => m !== place.module)
  const otherRacks = Array.from({ length: racks }, (_, i) => i + 1).filter((k) => k !== place.rack)
  const neighbour = place.module < modules ? place.module + 1 : place.module - 1
  const look = () => {
    const pack = simPack(sim)
    const volt = (module: number) => packStats(pack, pack.volt, { block: place.block, rack: place.rack, module })?.min ?? Number.NaN
    const temp = (module: number) => packStats(pack, pack.temp, { block: place.block, rack: place.rack, module })?.max ?? Number.NaN
    const soc = (rack: number) => packStats(pack, pack.soc, { block: place.block, rack })?.mean ?? Number.NaN
    return {
      tS: sim.tS, volt: volt(place.module), peerVolt: median(others.map(volt)), neighbourVolt: volt(neighbour),
      temp: temp(place.module), peerTemp: median(others.map(temp)),
      soc: soc(place.rack), peerSoc: median(otherRacks.map(soc)),
      current: pack.rackCurrent[rackIndex(place.rack)], peerCurrent: median(otherRacks.map((k) => pack.rackCurrent[rackIndex(k)])),
      stopped: pack.rackLimit[rackIndex(place.rack)] === 'voltage',
      request: sim.requestMW, actual: sim.actualMW,
    }
  }
  type Look = ReturnType<typeof look>
  const looks: Look[] = [look()]
  let warnS: number | null = null
  let criticalS: number | null = null
  let lostMWh = 0
  // The run stops twenty minutes after the rack stopped, when the plant is nearly empty, or late.
  const ended = (now: Look) => (criticalS !== null && now.tS >= criticalS + 1200) || now.peerSoc <= 3
  while (sim.tS < maxS && !ended(looks[looks.length - 1])) {
    advanceSim(sim, () => mw, SAMPLE_S)
    const now = look()
    looks.push(now)
    if (warnS === null && now.peerVolt - now.volt > CASE_LIMITS.voltDriftV) warnS = now.tS
    // Stopped early: cut off at its voltage while the other racks of the block still carry most of their current.
    const early = now.stopped && now.current < 0.5 * now.peerCurrent
    if (criticalS === null && early) criticalS = now.tS
    if (early) lostMWh += Math.max(0, Math.abs(now.request) - Math.abs(now.actual)) * (SAMPLE_S / 3600)
  }
  const first = looks[0]
  const warned = looks.find((item) => item.tS === warnS) ?? null
  const last = looks[looks.length - 1]
  // The packet reads the module when the voltage fell away (or now, if it never did), not after the rack stopped.
  const seen = warned ?? last

  const readings: CaseReading[] = []
  const add = (tS: number, signal: CaseSignal, at: CasePlace, value: number, unit: CaseReading['unit']) => {
    const id = `r${readings.length + 1}`
    readings.push({ id, tS, signal, at, value, unit, quality: 'good' })
    return id
  }
  const moduleAt = { ...place }, rackAt = { block: place.block, rack: place.rack }, blockAt = { block: place.block }
  const rStartVolt = add(first.tS, 'module-min-volt', moduleAt, first.volt, 'V')
  const rStartPeer = add(first.tS, 'peer-module-min-volt', rackAt, first.peerVolt, 'V')
  const rVolt = add(seen.tS, 'module-min-volt', moduleAt, seen.volt, 'V')
  const rPeerVolt = add(seen.tS, 'peer-module-min-volt', rackAt, seen.peerVolt, 'V')
  const rNeighbour = add(seen.tS, 'neighbour-module-min-volt', { ...place, module: neighbour }, seen.neighbourVolt, 'V')
  const rSoc = add(seen.tS, 'rack-soc', rackAt, seen.soc, '%')
  const rTemp = add(seen.tS, 'module-max-temp', moduleAt, seen.temp, '°C')
  const rPeerTemp = add(seen.tS, 'peer-module-max-temp', rackAt, seen.peerTemp, '°C')
  const rCurrent = add(last.tS, 'rack-current', rackAt, last.current, 'A')
  const rPeerCurrent = add(last.tS, 'block-rack-current', blockAt, last.peerCurrent, 'A')
  const rPeerSoc = add(last.tS, 'peer-rack-soc', blockAt, last.peerSoc, '%')

  // The checks: the drop is in one module (its neighbour reads with the others); the module was with the others at the
  // top of the charge, so this is not a charge offset that balancing evens out but a cell that runs out first; it is no
  // warmer than the others, so no internal short or loose joint heats it; and the voltage slid step by step while the
  // rack's own management system acted on it, so no sensor made it up.
  const steps = looks.slice(1).map((item, i) => looks[i].volt - item.volt)
  const local = Math.abs(seen.neighbourVolt - seen.peerVolt) < CASE_LIMITS.voltWithV && seen.peerVolt - seen.volt > CASE_LIMITS.voltWithV
  const imbalance = first.peerVolt - first.volt > CASE_LIMITS.voltDriftV / 2
  const warm = seen.temp - seen.peerTemp > CASE_LIMITS.warmK
  const jumped = Math.max(0, ...steps.slice(0, Math.max(1, looks.indexOf(seen)))) > CASE_LIMITS.voltStepV
  const checks: CaseCheck[] = [
    { kind: 'local', holds: local, refs: [rVolt, rPeerVolt, rNeighbour] },
    { kind: 'imbalance', holds: imbalance, refs: [rStartVolt, rStartPeer, rVolt, rSoc] },
    { kind: 'thermal', holds: warm, refs: [rTemp, rPeerTemp] },
    { kind: 'sensor', holds: jumped && criticalS === null, refs: [rStartVolt, rVolt, rCurrent, rPeerCurrent] },
  ]
  const level: CaseLevel | null = criticalS !== null ? 'critical' : warnS !== null ? 'warning' : null
  // A cell that runs out first: swap its module. A warm module goes to the battery team as heat, a jump as a sensor.
  const worn = local && !imbalance && !warm && !jumped
  void rPeerSoc
  return {
    id: 'B03', fault, place, share, startSoc, ambientC: 25, onsetS: 0, warnS, criticalS, endS: last.tS,
    trace: {
      tS: looks.map((item) => item.tS),
      series: {
        volt: looks.map((item) => item.volt), peerVolt: looks.map((item) => item.peerVolt),
        current: looks.map((item) => item.current), peerCurrent: looks.map((item) => item.peerCurrent),
        gap: looks.map((item) => item.peerVolt - item.volt),
      },
    },
    readings, checks,
    advice: {
      level, queue: jumped && !warm ? 'scada' : 'battery',
      // A rack that stops early takes energy out of what the plant can promise at the end of a discharge.
      notifyShift: criticalS !== null,
      action: worn && level !== null ? 'replace-module' : 'watch',
    },
    lostMWh, sim,
  }
}

/** B04's plant: two years old, cycling one and a half times a day with warm cells, against the duty the warranty assumes. */
export const B04_DUTY: Duty = { cyclesPerDay: 1.5, dod: 90, meanSoc: 55, cellTempC: 32, cRate: 0.4 }
export const B04_YEARS = 2
/** A plant run close to the warranty's duty, as real plants are: a little more cycling and a little warmer. Its ageing
 * strays a little from the curve, and the rule must not call that a fault. */
export const B04_NEAR_DUTY: Duty = { ...TYPICAL_DUTY, cyclesPerDay: 1.1, cellTempC: 29 }
const DAYS_A_MONTH = 30

/** One full discharge from full at a fixed power, five minutes at a time, until the plant cannot hold half of it. */
function fullDischarge(plant: Plant, blocks: number, mw: number, soh: number, maxS = 10 * 3600) {
  const sim = createSim({ soc: 100, power: mw, rackTemp: 28, plant, blocks, faults: [], soh })
  const tS = [0], power = [0], energy = [0]
  let mwh = 0, tempLimited = 0, firstStop: number | null = null, allStop: number | null = null
  const racks = sim.rackLimit.length
  while (sim.tS < maxS) {
    advanceSim(sim, () => mw, SAMPLE_S)
    mwh += (sim.actualMW * SAMPLE_S) / 3600
    tS.push(sim.tS); power.push(sim.actualMW); energy.push(mwh)
    tempLimited = Math.max(tempLimited, sim.rackLimit.filter((reason) => reason === 'temperature').length)
    const stopped = sim.rackLimit.filter((reason) => reason === 'voltage').length
    if (firstStop === null && stopped > 0) firstStop = sim.tS
    if (allStop === null && stopped >= racks * 0.9) allStop = sim.tS
    if (sim.actualMW < 0.5 * mw) break
  }
  return { sim, tS, power, energy, mwh, hours: sim.tS / 3600, tempLimited, spreadMin: firstStop !== null && allStop !== null ? (allStop - firstStop) / 60 : 0 }
}

/**
 * B04 · Why did the plant give less this month? The monthly report shows fewer MWh than the same month a year ago. The
 * case runs the same full discharge on the plant as it was then and as it is now. If the energy fell by the same share
 * as the health, the cells lost capacity: the EMS did not ask for less, no rack stopped early, no temperature cut it.
 * It then reads the duty: a plant that cycles more or runs warmer than the warranty assumed ages faster than its curve.
 */
export function capacityFadeCase(plant: Plant, options: { share?: number; years?: number; duty?: Duty; healthy?: boolean } = {}): CaseResult {
  const { share = 0.5, years = B04_YEARS, healthy = false } = options
  // A healthy plant ran close to the duty the warranty assumes, so it ages close to the expected curve.
  const duty = healthy ? B04_NEAR_DUTY : (options.duty ?? B04_DUTY)
  const r = ratings(plant)
  const blocks = blocksFor(plant, r.plantMWh)
  const mw = share * r.plantMW
  const sohBefore = sohAfter(plant.cell, duty, years - 1).soh
  const sohNow = sohAfter(plant.cell, duty, years).soh
  const expected = sohAfter(plant.cell, TYPICAL_DUTY, years).soh
  const before = fullDischarge(plant, blocks, mw, sohBefore)
  const now = fullDischarge(plant, blocks, mw, sohNow)

  const readings: CaseReading[] = []
  const add = (signal: CaseSignal, value: number, unit: CaseReading['unit'], tS = 0) => {
    const id = `r${readings.length + 1}`
    readings.push({ id, tS, signal, at: { block: 0 }, value, unit, quality: 'good' })
    return id
  }
  const rEnergyBefore = add('discharge-energy-before', before.mwh, 'MWh')
  const rEnergy = add('discharge-energy', now.mwh, 'MWh', now.sim.tS)
  const rPower = add('discharge-power', mw, 'MW')
  const rHoursBefore = add('discharge-hours-before', before.hours, 'h')
  const rHours = add('discharge-hours', now.hours, 'h', now.sim.tS)
  const rSohBefore = add('soh-before', sohBefore, '%')
  const rSoh = add('soh', sohNow, '%')
  const rExpected = add('soh-expected', expected, '%')
  const rCycles = add('duty-cycles', duty.cyclesPerDay, 'cycles')
  const rCellTemp = add('duty-cell-temp', duty.cellTempC, '°C')
  const rLimited = add('discharge-temp-limited-racks', now.tempLimited, 'racks', now.sim.tS)
  const rSpread = add('rack-stop-spread', now.spreadMin, 'min', now.sim.tS)

  // The checks: the energy fell by the share the health fell, so capacity explains it; the same power was asked from
  // full both times (the EMS did not ask for less); the racks stopped together (no weak rack, B03); no rack was cut for
  // temperature (B02); and the health sits below the curve the warranty duty gives.
  const energyDrop = (1 - now.mwh / before.mwh) * 100
  const sohDrop = (1 - sohNow / sohBefore) * 100
  const capacity = Math.abs(energyDrop - sohDrop) < CASE_LIMITS.capacityMatchPct
  const early = now.spreadMin > CASE_LIMITS.stopSpreadMin
  const hot = now.tempLimited > 0
  const faster = sohNow < expected - CASE_LIMITS.fadeExtraPct
  const checks: CaseCheck[] = [
    { kind: 'capacity', holds: capacity, refs: [rEnergyBefore, rEnergy, rSohBefore, rSoh] },
    { kind: 'dispatch', holds: false, refs: [rPower, rHoursBefore, rHours] },
    { kind: 'early-rack', holds: early, refs: [rSpread] },
    { kind: 'thermal', holds: hot, refs: [rLimited] },
    { kind: 'ageing-rate', holds: faster, refs: [rSoh, rExpected, rCycles, rCellTemp] },
  ]
  const level: CaseLevel | null = faster ? 'warning' : null
  // The two runs on one axis: the longer one sets it, the shorter one holds its last value (energy) or zero (power).
  const pad = (values: number[], fill: number) => [...values, ...Array(Math.max(0, before.tS.length - values.length)).fill(fill)]
  return {
    id: 'B04', fault: null, place: { block: 0 }, share, startSoc: 100, ambientC: 25, onsetS: 0, warnS: faster ? now.sim.tS : null, criticalS: null, endS: now.sim.tS,
    trace: {
      tS: before.tS,
      series: { energyBefore: before.energy, energy: pad(now.energy, now.mwh), powerBefore: before.power, power: pad(now.power, 0) },
    },
    readings, checks,
    advice: { level, queue: 'asset', notifyShift: false, action: capacity && !early && !hot ? (faster ? 'capacity-test' : 'watch') : 'watch' },
    // What the month gives less: the energy per discharge times the discharges of a month.
    lostMWh: Math.max(0, before.mwh - now.mwh) * duty.cyclesPerDay * DAYS_A_MONTH,
    sim: now.sim,
    ageing: { years, duty },
  }
}

/** Where a converter starts to cut its power, °C of its heat sink. */
export const pcsDerateFromC = PCS_DERATE.filter(([, f]) => f >= 1).at(-1)![0]

/**
 * B05 · Why does one converter give less power? On a hot afternoon of full discharge the fans of one block's converter
 * stop (or its filters clog). Its heat sink warms twice as much per kilowatt lost as the others'; past its derate
 * temperature the converter cuts its own power, and the block gives less than asked while its battery is fine. At lower
 * power it only runs hot: the rule finds it then, before it costs energy.
 */
export function pcsDerateCase(plant: Plant, options: { share?: number; startSoc?: number; ambientC?: number; onsetS?: number; maxS?: number; healthy?: boolean } = {}): CaseResult {
  const { share = 1, startSoc = 95, ambientC = 35, onsetS = 1200, maxS = 3 * 3600, healthy = false } = options
  const r = ratings(plant)
  const blocks = blocksFor(plant, r.plantMWh)
  const fault = scenarioFaults('pcs-heat', plant, blocks)[0]
  const { racks } = layoutOf(plant)
  const block = fault.block
  const mw = share * r.plantMW
  const charging = share < 0
  const ratingMW = plant.pcs.ratedKVA / 1000
  const climate = { ambientAt: () => ambientC, sunAt: (tS: number) => sunAt(((CASE_CLOCK_START + tS) / 3600) % 24) }
  const sim = createSim({ soc: startSoc, power: mw, rackTemp: 28, plant, blocks, faults: [], climate })
  const others = Array.from({ length: blocks }, (_, i) => i + 1).filter((b) => b !== block)
  const look = () => {
    const pack = simPack(sim)
    const loss = (b: number) => {
      const ac = sim.blockAcMW[b - 1]
      return Math.abs(dcOf(plant, ac) - ac) * 1000
    }
    const hottest = (b: number) => packStats(pack, pack.temp, { block: b })?.max ?? Number.NaN
    return {
      tS: sim.tS, request: sim.requestMW / blocks, power: sim.blockAcMW[block - 1],
      sink: sim.pcsSinkC[block - 1], peerSink: median(others.map((b) => sim.pcsSinkC[b - 1])),
      loss: loss(block), peerLoss: median(others.map(loss)), peerPower: median(others.map((b) => sim.blockAcMW[b - 1])),
      temp: hottest(block), peerTemp: median(others.map(hottest)),
      limited: sim.rackLimit.slice((block - 1) * racks, block * racks).filter((reason) => reason === 'temperature').length,
      // What the converter allows against the others: cutting alone, with the others at full, is its own doing.
      allows: sim.pcsLimit[block - 1], peerAllows: Math.min(...others.map((b) => sim.pcsLimit[b - 1])),
      soc: Array.from(sim.soc).reduce((total, item) => total + item, 0) / sim.soc.length,
    }
  }
  type Look = ReturnType<typeof look>
  const looks: Look[] = [look()]
  let warnS: number | null = null
  let criticalS: number | null = null
  let deratedS: number | null = null
  let faulty = false
  let lostMWh = 0
  // The run stops half an hour into the warning, at the critical temperature, when the plant is full or empty, or late.
  const ended = (now: Look) => (warnS !== null && now.tS >= warnS + 1800) || criticalS !== null || (charging ? now.soc >= 97 : now.soc <= 5)
  while (sim.tS < maxS && !ended(looks[looks.length - 1])) {
    if (!healthy && !faulty && sim.tS >= onsetS) { setSimFaults(sim, [fault]); faulty = true }
    advanceSim(sim, () => mw, SAMPLE_S)
    const now = look()
    looks.push(now)
    const alone = now.allows < 0.99 && now.peerAllows >= 0.99
    if (warnS === null && (now.sink - now.peerSink > CASE_LIMITS.pcsHotK || alone)) warnS = now.tS
    // Energy lost to the converter's own cut, not to the battery running empty.
    const short = Math.abs(now.request) - now.allows * ratingMW
    if (now.allows < 0.99 && short > 0) {
      if (deratedS === null) deratedS = now.tS
      lostMWh += short * (SAMPLE_S / 3600)
    }
    if (criticalS === null && now.sink >= CASE_LIMITS.pcsCriticalC) criticalS = now.tS
  }
  const before = looks.filter((item) => item.tS <= onsetS).at(-1) ?? looks[0]
  const last = looks[looks.length - 1]

  // The evidence packet: the weather, the converter's heat sink then and now against the others, its losses against
  // theirs, its power against the request, and the block's battery (hottest cell, racks cut for temperature).
  const readings: CaseReading[] = []
  const add = (tS: number, signal: CaseSignal, value: number, unit: CaseReading['unit'], at: CasePlace = { block }) => {
    const id = `r${readings.length + 1}`
    readings.push({ id, tS, signal, at, value, unit, quality: 'good' })
    return id
  }
  const rOutdoor = add(before.tS, 'outdoor-temp', ambientC, '°C')
  const rSinkBefore = add(before.tS, 'pcs-sink', before.sink, '°C')
  const rSink = add(last.tS, 'pcs-sink', last.sink, '°C')
  const rPeerSink = add(last.tS, 'peer-pcs-sink', last.peerSink, '°C')
  const rLoss = add(last.tS, 'pcs-loss', last.loss, 'kW')
  const rPeerLoss = add(last.tS, 'peer-pcs-loss', last.peerLoss, 'kW')
  const rRequest = add(last.tS, 'pcs-power-request', Math.abs(last.request), 'MW')
  const rPower = add(last.tS, 'pcs-power', Math.abs(last.power), 'MW')
  const rTemp = add(last.tS, 'block-max-temp', last.temp, '°C')
  const rPeerTemp = add(last.tS, 'peer-block-max-temp', last.peerTemp, '°C')
  const rLimited = add(last.tS, 'block-temp-limited-racks', last.limited, 'racks')

  // The checks: only this converter runs hot (the others sit together, so not the weather); it warms more per kilowatt
  // than the others (its cooling, not its losses); it loses no more than they do for its power; the block's battery is
  // normal, so the cut is the converter's own (not B02); and the heat sink rose step by step with the power cut.
  const perKW = (sink: number, loss: number) => (loss > 0 ? (sink - ambientC) / loss : 0)
  const local = last.sink - last.peerSink > CASE_LIMITS.pcsHotK || (last.allows < 0.99 && last.peerAllows >= 0.99)
  const cooling = perKW(last.sink, last.loss) > CASE_LIMITS.pcsCoolingRatio * perKW(last.peerSink, last.peerLoss)
  const lossy = last.loss / Math.max(1e-6, Math.abs(last.power)) > 1.1 * (last.peerLoss / Math.max(1e-6, Math.abs(last.peerPower)))
  const batteryLimited = last.limited > 0 || last.temp > derateFromC(charging)
  const steps = looks.slice(1).map((item, i) => item.sink - looks[i].sink)
  const jumped = Math.max(0, ...steps) > 3 * CASE_LIMITS.pcsHotK
  const checks: CaseCheck[] = [
    { kind: 'local', holds: local, refs: [rSink, rPeerSink, rOutdoor] },
    { kind: 'cooling', holds: cooling, refs: [rOutdoor, rSink, rPeerSink, rLoss, rPeerLoss] },
    { kind: 'load', holds: lossy, refs: [rLoss, rPeerLoss, rPower] },
    { kind: 'battery', holds: batteryLimited, refs: [rTemp, rPeerTemp, rLimited] },
    { kind: 'sensor', holds: jumped, refs: [rSinkBefore, rSink, rPower, rRequest] },
  ]
  const level: CaseLevel | null = criticalS !== null ? 'critical' : warnS !== null ? 'warning' : null
  return {
    id: 'B05', fault, place: { block }, share, startSoc, ambientC, onsetS, warnS, criticalS, endS: last.tS,
    trace: {
      tS: looks.map((item) => item.tS),
      series: {
        request: looks.map((item) => Math.abs(item.request)), power: looks.map((item) => Math.abs(item.power)),
        sink: looks.map((item) => item.sink), peerSink: looks.map((item) => item.peerSink),
      },
    },
    readings, checks,
    advice: {
      level, queue: 'pcs',
      // A converter that cuts its power changes what the plant can promise; one that only runs hot can wait for service.
      notifyShift: deratedS !== null,
      action: level !== null && local && cooling && !batteryLimited && !jumped ? 'service-pcs' : 'watch',
    },
    lostMWh, sim,
    derateS: deratedS,
  }
}

/**
 * B07's failure model. Each module may develop a weak cell; its time to do so follows a Weibull law, faster where its
 * cells run warmer (twice as fast every 10 K, the usual Arrhenius rule of thumb for cell wear). Every module carries a
 * rare random failure and the normal wear-out of its cells; the modules of a flawed batch carry a third, much earlier
 * wear-out (a material or a process step that went wrong in that batch). Where a module stands sets its temperature:
 * one block of the representative site runs a little warmer (its cooling unit is weaker), so heat is a fair suspect too.
 */
export const B07_MODEL = {
  random: { etaMonths: 1500, shape: 1 },
  wear: { etaMonths: 120, shape: 3 },
  defect: { etaMonths: 45, shape: 3 },
  defectBatch: 'MB-02',
  refCellC: TYPICAL_DUTY.cellTempC, doubleK: 10,
  /** The warmer block and by how much, K; and how far the racks of a block spread around its mean, K. */
  warmBlock: 3, warmK: 3, rackSpreadK: 1,
  months: 18,
}
/** A fixed number in [0, 1) for a module and a failure mode, so every run of the case gives the same plant. */
function draw(index: number, mode: number) {
  const x = Math.sin(index * 12.9898 + mode * 78.233) * 43758.5453
  return x - Math.floor(x)
}
/** Month a module's Weibull failure mode strikes, for its draw and how much faster its temperature ages it. */
const weibullMonth = (u: number, mode: { etaMonths: number; shape: number }, speed: number) => (mode.etaMonths * (-Math.log(1 - u)) ** (1 / mode.shape)) / speed

type ModulePlace = { kind: 'module'; block: number; rack: number; module: number }
export type B07Options = {
  /** Scale of the flawed batch's wear-out, months; null for no flawed batch. */
  defectEtaMonths?: number | null
  /** Put the flawed batch in the last block alone, so batch and place cannot be told apart. */
  oneBlock?: boolean
  /** Extra warmth of the warm block, K. */
  warmK?: number
  months?: number
}

/**
 * B07 · Are these failures from the same batch? Over a year and a half, modules in several racks and blocks have
 * raised weak-cell alarms and been replaced one by one. The case lays every failed module next to where it came from:
 * the batch with its failure rate against the rest, the blocks it spreads over, a block where its modules and another
 * batch's share the same air, how warm the failed modules ran, and whether failures come faster as the batch ages.
 */
export function batchCase(plant: Plant, options: B07Options = {}): CaseResult {
  const found = batchEvidence(plant, options)
  // The twin opens near the end of a discharge, where the weak cells show.
  const r = ratings(plant)
  const sim = createSim({ soc: found.startSoc, power: found.share * r.plantMW, rackTemp: 28, plant, blocks: blocksFor(plant, r.plantMWh), faults: found.faults ?? [] })
  advanceSim(sim, () => found.share * r.plantMW, 1200)
  return { ...found, sim }
}

/** B07's evidence without the twin to open: what the case and its performance read. */
function batchEvidence(plant: Plant, options: B07Options = {}): Omit<CaseResult, 'sim'> {
  const { defectEtaMonths = B07_MODEL.defect.etaMonths, oneBlock = false, warmK = B07_MODEL.warmK, months = B07_MODEL.months } = options
  // With one block alone, the flawed batch is installed last and fills the last block.
  const base = plant.production ?? representativeProduction()
  const production: Production = oneBlock
    ? { ...base, moduleBatches: [{ ...base.moduleBatches[0], share: 0.5 }, { ...base.moduleBatches[2], share: 0.25 }, { ...base.moduleBatches[1], share: 0.25 }] }
    : base
  const shown: Plant = { ...plant, production }
  const r = ratings(plant)
  const blocks = blocksFor(plant, r.plantMWh)
  const { racks, cells } = layoutOf(plant)
  const places = unitPlaces(shown, 'module').filter((place) => place.block <= blocks) as ModulePlace[]
  const batchOf = (place: UnitPlace) => identityOf(shown, place).batch
  const flawed = B07_MODEL.defectBatch
  // Each module's temperature: the site's typical cells, the warm block, and its rack's place in the block's air.
  const tempOf = (place: ModulePlace) =>
    B07_MODEL.refCellC + (place.block === Math.min(B07_MODEL.warmBlock, blocks) ? warmK : 0) + B07_MODEL.rackSpreadK * (2 * draw(place.block * 100 + place.rack, 7) - 1)
  const failures = places.map((place, i) => {
    const speed = 2 ** ((tempOf(place) - B07_MODEL.refCellC) / B07_MODEL.doubleK)
    const month = Math.min(
      weibullMonth(draw(i, 1), B07_MODEL.random, 1),
      weibullMonth(draw(i, 2), B07_MODEL.wear, speed),
      defectEtaMonths !== null && batchOf(place) === flawed ? weibullMonth(draw(i, 3), { ...B07_MODEL.defect, etaMonths: defectEtaMonths }, speed) : Number.POSITIVE_INFINITY,
    )
    return { place, month, temp: tempOf(place), speed, batch: batchOf(place) }
  })
  const failedBy = (month: number) => failures.filter((item) => item.month <= month)
  // The rule each month: group the failures so far by batch; a batch stands out with enough failures, at twice the
  // others' rate or more.
  const groupsAt = (month: number) => groupByIdentity(shown, failedBy(month), (item) => item.place, 'batch')
  const standsOut = (month: number) => groupsAt(month).find((group) => group.units >= CASE_LIMITS.batchUnits && (group.lift ?? 0) >= CASE_LIMITS.batchLift) ?? null
  let warnS: number | null = null
  for (let m = 1; m <= months; m++) if (warnS === null && standsOut(m)) warnS = m
  const now = failedBy(months)
  // The batch the case looks at: the one that stands out now, or the one with the most failures.
  const groups = groupsAt(months)
  const top = standsOut(months) ?? groups[0] ?? null
  const batchId = top?.batch ?? flawed
  const inBatch = (item: { batch: string }) => item.batch === batchId
  const population = failures.filter(inBatch).length
  const failed = now.filter(inBatch)
  const restPopulation = failures.length - population
  const restFailed = now.length - failed.length
  const rate = (n: number, of: number) => (of ? (n / of) * 100 : 0)
  const batchBlocks = [...new Set(failed.map((item) => item.place.block))].sort((a, b) => a - b)
  // A block where the batch and others share the air: the one holding most of both.
  const mixed = Array.from({ length: blocks }, (_, b) => b + 1)
    .map((block) => {
      const here = failures.filter((item) => item.place.block === block)
      const mine = here.filter(inBatch), theirs = here.filter((item) => !inBatch(item))
      return { block, mine, theirs, size: Math.min(mine.length, theirs.length) }
    })
    .sort((a, b) => b.size - a.size)[0]
  const mixedRate = rate(mixed.mine.filter((item) => item.month <= months).length, mixed.mine.length)
  const mixedRest = rate(mixed.theirs.filter((item) => item.month <= months).length, mixed.theirs.length)
  // How warm the failed modules ran against the plant's other modules, and how many times more often the batch would fail
  // from its temperatures alone: wear-out goes as (time × speed)^shape, so a module aged `speed` times faster fails
  // speed^shape times as often early in life.
  const mean = (items: number[]) => (items.length ? items.reduce((sum, value) => sum + value, 0) / items.length : Number.NaN)
  const failedTemp = mean(failed.map((item) => item.temp))
  const peerTemp = mean(failures.filter((item) => item.month > months).map((item) => item.temp))
  const heatOf = (items: typeof failures) => mean(items.map((item) => item.speed ** B07_MODEL.wear.shape))
  const heatLift = heatOf(failures.filter(inBatch)) / heatOf(failures.filter((item) => !inBatch(item)))
  const half = months / 3
  const early = failed.filter((item) => item.month > months - 2 * half && item.month <= months - half).length
  const late = failed.filter((item) => item.month > months - half).length
  const failedRacks = new Set(now.map((item) => `${item.place.block}/${item.place.rack}`)).size

  const readings: CaseReading[] = []
  const add = (signal: CaseSignal, value: number, unit: CaseReading['unit'], at: CasePlace = { block: 0 }) => {
    const id = `r${readings.length + 1}`
    readings.push({ id, tS: months, signal, at, value, unit, quality: 'good' })
    return id
  }
  const rFailed = add('batch-failed', failed.length, 'modules')
  const rUnits = add('batch-units', population, 'modules')
  const rRate = add('batch-rate', rate(failed.length, population), '%')
  const rRest = add('rest-rate', rate(restFailed, restPopulation), '%')
  const rBlocks = add('batch-blocks', batchBlocks.length, 'blocks')
  const rMixed = add('mixed-batch-rate', mixedRate, '%', { block: mixed.block })
  const rMixedRest = add('mixed-rest-rate', mixedRest, '%', { block: mixed.block })
  const lift = rate(restFailed, restPopulation) > 0 ? rate(failed.length, population) / rate(restFailed, restPopulation) : Number.POSITIVE_INFINITY
  const rLift = add('batch-lift', Number.isFinite(lift) ? lift : failed.length * 100, '×')
  const rTemp = add('failed-cell-temp', failedTemp, '°C')
  const rPeerTemp = add('peer-cell-temp', peerTemp, '°C')
  const rHeat = add('heat-lift', heatLift, '×')
  const rEarly = add('batch-failed-early', early, 'modules')
  const rLate = add('batch-failed-late', late, 'modules')
  add('failed-racks', failedRacks, 'racks')

  const isBatch = failed.length >= CASE_LIMITS.batchUnits && lift >= CASE_LIMITS.batchLift
  const spread = batchBlocks.length > 1
  const sameAir = mixed.size > 0 && mixed.mine.some((item) => item.month <= months) && mixedRate >= CASE_LIMITS.batchLift * mixedRest
  // Heat explains the batch's failures when its temperatures alone would make it fail at half its excess or more.
  const warm = lift <= CASE_LIMITS.batchLift * heatLift
  const rising = late > early
  const checks: CaseCheck[] = [
    { kind: 'batch', holds: isBatch, refs: [rFailed, rUnits, rRate, rRest, rLift] },
    { kind: 'spread', holds: spread, refs: [rBlocks, rFailed] },
    { kind: 'same-air', holds: sameAir, refs: [rMixed, rMixedRest] },
    { kind: 'thermal', holds: warm, refs: [rTemp, rPeerTemp, rHeat, rLift] },
    { kind: 'trend', holds: rising, refs: [rEarly, rLate] },
  ]
  // A batch shown apart from its place (several blocks, or beside another batch in the same air) and not by heat is the
  // batch's; one that only sits in one block may be the block, so that block is looked at first.
  const action: CaseAction = isBatch && (spread || sameAir) && !warm ? 'contain-batch' : isBatch ? 'inspect-block' : 'watch'

  // The month-by-month record: each batch's failure rate so far, and the mixed block's two groups.
  const ids = [...new Set(failures.map((item) => item.batch))].sort()
  const tS = Array.from({ length: months + 1 }, (_, m) => m)
  const series: Record<string, number[]> = {}
  for (const id of ids) {
    const all = failures.filter((item) => item.batch === id)
    series[id] = tS.map((m) => rate(all.filter((item) => item.month <= m).length, all.length))
  }
  series.mixedBatch = tS.map((m) => rate(mixed.mine.filter((item) => item.month <= m).length, mixed.mine.length))
  series.mixedRest = tS.map((m) => rate(mixed.theirs.filter((item) => item.month <= m).length, mixed.theirs.length))

  // Energy: a weak cell stops its rack at the end of each discharge with a quarter of the rack's energy left.
  const rackMWh = r.plantMWh / (blocks * racks)
  const lostMWh = failedRacks * rackMWh * 0.25 * TYPICAL_DUTY.cyclesPerDay * DAYS_A_MONTH

  const faults: Fault[] = now.map((item) => ({ kind: 'weak-cell', block: item.place.block, rack: item.place.rack, module: item.place.module, cell: 1 + Math.floor(draw(item.place.module * 31 + item.place.rack, 5) * cells) }))
  const share = 0.5, startSoc = 25
  const made = base.moduleBatches.find((item) => item.id === batchId)?.made ?? ''
  return {
    id: 'B07', fault: faults[0] ?? null,
    place: { block: 0 },
    share, startSoc, ambientC: 25, onsetS: 0, warnS, criticalS: null, endS: months,
    trace: { tS, series, unit: 'month' },
    readings, checks,
    advice: { level: isBatch ? 'warning' : null, queue: 'asset', notifyShift: false, action },
    lostMWh, faults,
    batch: { id: batchId, made, others: ids.filter((id) => id !== batchId), mixedOther: mixed.theirs[0]?.batch ?? '—' },
  }
}

/**
 * B06's physics. An internal short in one cell turns part of its energy into heat inside it, more as it grows: the cell
 * warms, its voltage sags as the short drains it, and at its vent temperature its safety vent opens and lets out
 * electrolyte vapour with hydrogen and carbon monoxide. Minutes later it goes into thermal runaway, and the heat spreads
 * to its neighbours as the runaway model says. The gas mixes in the block's free air; the detector by the racks sees it
 * after a short transport delay, the one at the far end later and weaker. Values are representative orders of magnitude
 * for an LFP cell in a 20 ft block, not test results: the cell's vent gas test (UL 9540A) gives the numbers.
 */
export const B06_MODEL = {
  /** Heat of the short at its start, W; it doubles every this many seconds, up to the most it reaches, W. */
  shortW: 10, doubleS: 120, maxW: 3000,
  /** Cell temperature at which the vent opens, °C; seconds from venting to thermal runaway. */
  ventC: 120, ventToRunawayS: 360,
  /** Free air of the block, m³; gas the first vent lets out, L, over this many seconds, and its hydrogen and CO shares. */
  freeM3: 25, ventL: 50, ventGasS: 60, h2Share: 0.2, coShare: 0.1,
  /** Detectors: transport delay, s, and response, s, of the one by the racks and the one at the far end (which also sees
   * this share of the mix, before it evens out). */
  nearLagS: 15, farLagS: 40, tauS: 10, farShare: 0.8,
  /** Clean air, ppm; a drifting detector, ppm. */
  h2Clean: 1, coClean: 2, driftPpm: 150,
  /** Smoke detectors see a runaway this long after it starts, s; the decision is taken this long after the gas alarm, s. */
  smokeAfterS: 30, decideAfterS: 60,
}
/** The fire systems B06 is measured with. */
export type B06Condition = { gas: boolean; suppression: boolean; barriers: boolean }
export const B06_CONDITIONS: B06Condition[] = [
  { gas: true, suppression: true, barriers: false }, { gas: true, suppression: true, barriers: true },
  { gas: false, suppression: true, barriers: false }, { gas: true, suppression: false, barriers: false },
]

/**
 * B06 · Gas detected in a block: real or a sensor, and what now? On an afternoon discharge one cell's internal short
 * grows. Its module warms first (the B01 warning), then the cell vents and the block's gas detector goes off. The case
 * keeps the readings the shift has at that moment, checks whether the gas is real (two detectors and CO together, a hot
 * module with a sagging cell) or a drifting sensor, and projects with the runaway model what follows.
 */
export function gasCase(plant: Plant, options: { condition?: B06Condition; share?: number; onsetS?: number; healthy?: boolean; drift?: boolean; ambientC?: number } = {}): CaseResult {
  const { condition = { gas: plant.fire.gasDetection, suppression: true, barriers: false }, share = 0.5, onsetS = 1200, healthy = false, drift = false, ambientC = 30 } = options
  const M = B06_MODEL
  const r = ratings(plant)
  const blocks = blocksFor(plant, r.plantMWh)
  const fault = scenarioFaults('fire', plant, blocks)[0]
  const { racks, modules, cells } = layoutOf(plant)
  const place = { block: fault.block, rack: fault.rack ?? 1, module: fault.module ?? 1 }
  const origin = { ...place, cell: fault.cell ?? 1 }
  const cellIndex = (((place.block - 1) * racks + place.rack - 1) * modules + place.module - 1) * cells + origin.cell - 1
  const mw = share * r.plantMW
  const sim = createSim({ soc: 80, power: mw, rackTemp: 28, plant, blocks, faults: [], climate: { ambientAt: () => ambientC } })
  const p = cellParams(plant.cell)
  const faulty = !healthy && !drift
  const mixed = (since: number) => {
    const released = since <= 0 ? 0 : Math.min(1, since / M.ventGasS) * M.ventL
    const share = released / (M.freeM3 * 1000)
    return { h2: share * M.h2Share * 1e6, co: share * M.coShare * 1e6 }
  }
  let ventS: number | null = null
  let gasS: number | null = null
  let warnS: number | null = null
  const near = { h2: M.h2Clean, co: M.coClean }, far = { h2: M.h2Clean }
  type Look = { tS: number; temp: number; peer: number; neighbour: number; volt: number; peerVolt: number; h2: number; h2Far: number; co: number }
  const look = (): Look => {
    const pack = simPack(sim)
    const temps = (m: number) => packStats(pack, pack.temp, { ...place, module: m })?.max ?? Number.NaN
    const volts = (m: number) => packStats(pack, pack.volt, { ...place, module: m })?.min ?? Number.NaN
    const others = Array.from({ length: modules }, (_, i) => i + 1).filter((m) => m !== place.module)
    const nextTo = [place.module - 1, place.module + 1].filter((m) => m >= 1 && m <= modules)
    return {
      tS: sim.tS, temp: temps(place.module), peer: median(others.map(temps)), neighbour: Math.max(...nextTo.map(temps)),
      volt: volts(place.module), peerVolt: median(others.map(volts)),
      h2: near.h2 + (drift && sim.tS >= onsetS ? M.driftPpm : 0), h2Far: far.h2, co: near.co,
    }
  }
  const looks: Look[] = [look()]
  // Until the short starts the run moves in five-minute steps; then in five-second steps, as the cell heats fast.
  advanceSim(sim, () => mw, onsetS, 60)
  looks.push(look())
  if (faulty) setSimFaults(sim, [fault])
  const end = () => (gasS !== null ? gasS + M.decideAfterS : onsetS + 3600)
  while (sim.tS < end()) {
    const dt = 5
    if (faulty) {
      // The short: its heat replaces the venting fault's fixed heat, and the current through it drains the cell.
      const watts = Math.min(M.maxW, M.shortW * 2 ** ((sim.tS - onsetS) / M.doubleS))
      sim.params.extraW[cellIndex] = watts
      sim.soc[cellIndex] = Math.max(0, sim.soc[cellIndex] - ((watts / Math.max(1, sim.volt[cellIndex])) * dt * 100) / (3600 * p.ah))
    }
    advanceSim(sim, () => mw, dt, dt)
    if (faulty && ventS === null && sim.temp[cellIndex] >= M.ventC) ventS = sim.tS
    // The gas mixes, reaches each detector after its transport delay, and the detector follows it with its response.
    const relax = 1 - Math.exp(-dt / M.tauS)
    const atNear = ventS === null ? { h2: 0, co: 0 } : mixed(sim.tS - ventS - M.nearLagS)
    const atFar = ventS === null ? { h2: 0 } : mixed(sim.tS - ventS - M.farLagS)
    near.h2 += (M.h2Clean + atNear.h2 - near.h2) * relax
    near.co += (M.coClean + atNear.co - near.co) * relax
    far.h2 += (M.h2Clean + atFar.h2 * M.farShare - far.h2) * relax
    const now = look()
    looks.push(now)
    if (warnS === null && now.temp - now.peer > CASE_LIMITS.moduleWarn) warnS = sim.tS
    if (gasS === null && condition.gas && now.h2 > ALARM_LIMITS.hydrogenPpm) gasS = sim.tS
    // Without gas detection the first alarm is smoke, once the runaway starts.
    if (gasS === null && !condition.gas && ventS !== null && sim.tS >= ventS + M.ventToRunawayS + M.smokeAfterS) gasS = sim.tS
  }
  const last = looks[looks.length - 1]
  const before = looks.filter((item) => item.tS <= onsetS).at(-1) ?? looks[0]
  const atWarn = warnS === null ? null : looks.find((item) => item.tS === warnS) ?? null
  const runawayS = ventS === null ? null : ventS + M.ventToRunawayS
  const smokeS = runawayS === null ? null : runawayS + M.smokeAfterS
  // What follows, from the runaway model: the agent goes out when the alarm is raised, and the heat spreads.
  const spread = runawayS === null ? null : runawaySpread(plant, origin, { suppression: condition.suppression, barriers: condition.barriers })
  const later = spread ? runawaySummary(spread, 3600) : { cells: 0, modules: 0, racks: 0 }
  const released = condition.suppression && gasS !== null && last.tS >= gasS + RUNAWAY.releaseS

  const readings: CaseReading[] = []
  const add = (tS: number, signal: CaseSignal, value: number, unit: CaseReading['unit'], at: CasePlace = { block: place.block }) => {
    const id = `r${readings.length + 1}`
    readings.push({ id, tS, signal, at, value, unit, quality: 'good' })
    return id
  }
  const rH2 = add(last.tS, 'h2', last.h2, 'ppm')
  const rH2Far = add(last.tS, 'h2-far', last.h2Far, 'ppm')
  const rCo = add(last.tS, 'co', last.co, 'ppm')
  const rSmoke = add(last.tS, 'smoke', last.tS >= (smokeS ?? Number.POSITIVE_INFINITY) ? 1 : 0, 'state')
  const rAgent = add(last.tS, 'agent-released', released ? 1 : 0, 'state')
  const rTempBefore = add(atWarn?.tS ?? before.tS, 'module-max-temp', atWarn?.temp ?? before.temp, '°C', place)
  const rTemp = add(last.tS, 'module-max-temp', last.temp, '°C', place)
  const rPeer = add(last.tS, 'peer-module-max-temp', last.peer, '°C', place)
  const rNeighbour = add(last.tS, 'neighbour-module-max-temp', last.neighbour, '°C', place)
  const rVolt = add(last.tS, 'module-min-volt', last.volt, 'V', place)
  const rPeerVolt = add(last.tS, 'peer-module-min-volt', last.peerVolt, 'V', place)

  // The checks: is the gas real (both detectors and CO rise, and a module heats), is there one source (a hot module
  // whose cell sags: an internal short), has it reached the neighbours, and is the agent out?
  const gasHigh = last.h2 > ALARM_LIMITS.hydrogenPpm
  const confirmed = last.h2Far > 2 * M.h2Clean * 10 && last.co > 5 * M.coClean
  const hot = last.temp - last.peer > CASE_LIMITS.moduleWarn
  const sensor = gasHigh && !confirmed && !hot
  const local = hot && last.neighbour - last.peer < CASE_LIMITS.moduleWarn
  const short = last.peerVolt - last.volt > CASE_LIMITS.voltGapV * 5
  const reached = last.neighbour - last.peer > CASE_LIMITS.moduleWarn
  const checks: CaseCheck[] = [
    { kind: 'sensor', holds: sensor, refs: [rH2, rH2Far, rCo, rTemp] },
    { kind: 'local', holds: local, refs: [rTemp, rPeer, rNeighbour] },
    { kind: 'short', holds: short, refs: [rVolt, rPeerVolt, rTempBefore] },
    { kind: 'spread', holds: reached, refs: [rNeighbour, rPeer] },
    { kind: 'suppression', holds: released, refs: [rAgent, rSmoke] },
  ]
  const real = gasHigh && !sensor
  const shown = looks.filter((item) => item.tS >= onsetS)
  const action: CaseAction = real || hot ? 'emergency-isolate' : sensor ? 'verify-gas' : 'watch'
  return {
    id: 'B06', fault: faulty ? fault : null, place, share, startSoc: 80, ambientC, onsetS, warnS, criticalS: real ? gasS : null, endS: last.tS,
    // The trace starts as the short does: the quiet hour before it would squeeze the event into the chart's edge.
    trace: {
      tS: shown.map((item) => item.tS),
      series: {
        temp: shown.map((item) => item.temp), peer: shown.map((item) => item.peer),
        h2: shown.map((item) => item.h2), h2Far: shown.map((item) => item.h2Far), co: shown.map((item) => item.co),
      },
    },
    readings, checks,
    advice: { level: action === 'watch' ? null : action === 'verify-gas' ? 'warning' : 'critical', queue: action === 'verify-gas' ? 'scada' : 'emergency', notifyShift: action !== 'watch', action },
    lostMWh: 0, sim,
    runaway: { ventS, runawayS, cells60: later.cells, modules60: later.modules, racks60: later.racks, smokeS },
  }
}
export type B06Performance = {
  faulty: { condition: B06Condition; alarmAfterVentS: number | null; leadMin: number | null; cells60: number; modules60: number; racks60: number; action: CaseAction }[]
  healthy: { label: 'hot-day' | 'drift'; alarms: number; action: CaseAction }[]
}
export function gasPerformance(plant: Plant): B06Performance {
  return {
    faulty: B06_CONDITIONS.map((condition) => {
      const run = gasCase(plant, { condition })
      const vent = run.runaway?.ventS ?? null, alarm = run.criticalS
      return {
        condition, alarmAfterVentS: vent !== null && alarm !== null ? alarm - vent : null,
        leadMin: alarm !== null && run.runaway?.runawayS != null ? (run.runaway.runawayS - alarm) / 60 : null,
        cells60: run.runaway?.cells60 ?? 0, modules60: run.runaway?.modules60 ?? 0, racks60: run.runaway?.racks60 ?? 0, action: run.advice.action,
      }
    }),
    // No venting cell: a hot day at full power, and one detector drifting high. Neither may call an emergency.
    healthy: [
      { label: 'hot-day' as const, run: gasCase(plant, { healthy: true, share: 1, ambientC: 45 }) },
      { label: 'drift' as const, run: gasCase(plant, { drift: true }) },
    ].map(({ label, run }) => ({ label, alarms: run.advice.action === 'emergency-isolate' ? 1 : 0, action: run.advice.action })),
  }
}

/** B08's day: outdoor air from a night low to an afternoon high, and a dispatch that charges at midday and discharges in
 * the evening, the same energy whatever the power (half the plant's energy each way). */
export const B08_DAY = { lowBelowPeakK: 12, peakHour: 15, chargeFrom: 11, dischargeFrom: 19, startSoc: 25 }
const dayAmbient = (peakC: number) => (tS: number) => {
  const hour = (tS / 3600) % 24
  return peakC - B08_DAY.lowBelowPeakK / 2 + (B08_DAY.lowBelowPeakK / 2) * Math.cos((2 * Math.PI * (hour - B08_DAY.peakHour)) / 24)
}
/** Loads of the plant besides the cooling units: the plant controller, lighting and the auxiliary transformer, kW. */
export const PLANT_LOAD_KW = 2

/**
 * B08 · Why is the plant's own consumption high? The auxiliary meter reads more than usual and no alarm stands behind
 * it. One block's cooling unit has a fouled condenser: it still holds its set point, so nothing alarms, but it draws
 * nearly twice the electricity for the same heat. The case runs a summer day with its dispatch, measures what the
 * plant drew, sets it against what the twin expects for the same weather and dispatch, and looks for where the excess
 * goes: the weather, more throughput, one block's cooling, more heat into that block, or a changed set point.
 */
export function auxConsumptionCase(plant: Plant, options: { share?: number; peakC?: number; healthy?: boolean } = {}): CaseResult {
  const { share = 0.5, peakC = 35, healthy = false } = options
  const r = ratings(plant)
  const blocks = blocksFor(plant, r.plantMWh)
  const fault = scenarioFaults('hvac-fouled', plant, blocks)[0]
  const { racks } = layoutOf(plant)
  const block = fault.block
  const others = Array.from({ length: blocks }, (_, i) => i + 1).filter((b) => b !== block)
  const ambientAt = dayAmbient(peakC)
  const hours = 1 / Math.max(0.1, Math.abs(share))
  const mw = Math.abs(share) * r.plantMW
  const request = (tS: number) => {
    const hour = tS / 3600
    if (hour >= B08_DAY.chargeFrom && hour < B08_DAY.chargeFrom + hours) return -mw
    if (hour >= B08_DAY.dischargeFrom && hour < B08_DAY.dischargeFrom + hours) return mw
    return 0
  }
  const sim = createSim({ soc: B08_DAY.startSoc, power: 0, rackTemp: 28, plant, blocks, faults: [], climate: { ambientAt } })
  const fouled = (b: number) => !healthy && b === block
  // Per block over the day: heat its cooling unit removed and the electricity it drew, kWh; and the same draw had the
  // unit been clean, which is what the twin expects.
  const heatKWh = new Float64Array(blocks), hvacKWh = new Float64Array(blocks), cleanKWh = new Float64Array(blocks)
  let now = { hvac: new Float64Array(blocks), clean: new Float64Array(blocks) }
  const controlKW = CONTROL_LOAD_KW * blocks + PLANT_LOAD_KW
  const onStep = (s: PlantSim, fromS: number, dtS: number) => {
    const ambientC = ambientAt(fromS), sun = sunAt((fromS / 3600) % 24)
    const hvac = new Float64Array(blocks), clean = new Float64Array(blocks)
    for (let b = 0; b < blocks; b++) {
      let cellsW = 0
      for (let k = b * racks; k < (b + 1) * racks; k++) cellsW += s.rackHeat[k]
      const loadKW = blockHeatLoad(cellsW / 1000, ambientC, COOLING[plant.module.cooling].setC, sun)
      hvac[b] = hvacElectricKW(plant.hvac, loadKW, ambientC, fouled(b + 1))
      clean[b] = hvacElectricKW(plant.hvac, loadKW, ambientC)
      heatKWh[b] += (loadKW * dtS) / 3600
      hvacKWh[b] += (hvac[b] * dtS) / 3600
      cleanKWh[b] += (clean[b] * dtS) / 3600
    }
    now = { hvac, clean }
  }
  const sum = (values: ArrayLike<number>) => Array.from(values).reduce((total, value) => total + value, 0)
  const tS: number[] = [], measured: number[] = [], expected: number[] = [], mine: number[] = [], peers: number[] = []
  const record = () => {
    tS.push(sim.tS)
    measured.push(sum(now.hvac) + controlKW)
    expected.push(sum(now.clean) + controlKW)
    mine.push(now.hvac[block - 1])
    peers.push(median(others.map((b) => now.hvac[b - 1])))
  }
  let warnS: number | null = null
  record()
  while (sim.tS < 86400 - 1) {
    advanceSim(sim, request, SAMPLE_S, 150, onStep)
    record()
    const peerKWh = median(others.map((b) => hvacKWh[b - 1]))
    if (warnS === null && hvacKWh[block - 1] > 2 && hvacKWh[block - 1] > CASE_LIMITS.hvacRatio * peerKWh) warnS = sim.tS
  }
  const day = 24
  const auxKWh = sum(hvacKWh) + controlKW * day
  const expectedKWh = sum(cleanKWh) + controlKW * day
  const dischargedMWh = sim.dischargedMWh
  const planMWh = mw * hours
  const cop = (b: number) => (hvacKWh[b - 1] > 0 ? heatKWh[b - 1] / hvacKWh[b - 1] : 0)
  const setC = COOLING[plant.module.cooling].setC

  const readings: CaseReading[] = []
  const add = (signal: CaseSignal, value: number, unit: CaseReading['unit'], at: CasePlace = { block: 0 }) => {
    const id = `r${readings.length + 1}`
    readings.push({ id, tS: sim.tS, signal, at, value, unit, quality: 'good' })
    return id
  }
  const rAux = add('aux-energy', auxKWh, 'kWh')
  const rExpected = add('aux-expected', expectedKWh, 'kWh')
  const rOutdoor = add('outdoor-peak', peakC, '°C')
  const rShare = add('aux-share', dischargedMWh > 0 ? (auxKWh / 1000 / dischargedMWh) * 100 : 0, '%')
  const rDay = add('day-discharged', dischargedMWh, 'MWh')
  const rPlan = add('plan-discharged', planMWh, 'MWh')
  const rHvac = add('hvac-energy', hvacKWh[block - 1], 'kWh', { block })
  const rPeerHvac = add('peer-hvac-energy', median(others.map((b) => hvacKWh[b - 1])), 'kWh', { block })
  const rHeat = add('heat-removed', heatKWh[block - 1], 'kWh', { block })
  const rPeerHeat = add('peer-heat-removed', median(others.map((b) => heatKWh[b - 1])), 'kWh', { block })
  const rCop = add('hvac-cop', cop(block), 'COP', { block })
  const rPeerCop = add('peer-hvac-cop', median(others.map(cop)), 'COP', { block })
  const rSet = add('hvac-set', setC, '°C', { block })
  const rPeerSet = add('peer-hvac-set', setC, '°C', { block })

  const excess = expectedKWh > 0 ? ((auxKWh - expectedKWh) / expectedKWh) * 100 : 0
  const weather = excess <= CASE_LIMITS.auxExcessPct
  const more = dischargedMWh > 1.05 * planMWh
  const local = hvacKWh[block - 1] > CASE_LIMITS.hvacRatio * median(others.map((b) => hvacKWh[b - 1]))
  const load = heatKWh[block - 1] > CASE_LIMITS.heatRatio * median(others.map((b) => heatKWh[b - 1]))
  const cooling = cop(block) < CASE_LIMITS.copShare * median(others.map(cop))
  const setpoint = false
  const checks: CaseCheck[] = [
    { kind: 'weather', holds: weather, refs: [rAux, rExpected, rOutdoor] },
    { kind: 'dispatch', holds: more, refs: [rDay, rPlan, rShare] },
    { kind: 'local', holds: local, refs: [rHvac, rPeerHvac] },
    { kind: 'load', holds: load, refs: [rHeat, rPeerHeat] },
    { kind: 'cooling', holds: cooling, refs: [rCop, rPeerCop] },
    { kind: 'setpoint', holds: setpoint, refs: [rSet, rPeerSet] },
  ]
  // One block's unit drawing more for the same heat is its own fault, whether or not the plant's meter shows it yet: on a
  // mild day the excess hides in the controls' steady load.
  const action: CaseAction = local && cooling && !load && !setpoint ? 'service-hvac' : 'watch'
  return {
    id: 'B08', fault: healthy ? null : fault, place: { block }, share, startSoc: B08_DAY.startSoc, ambientC: peakC,
    onsetS: 0, warnS, criticalS: null, endS: sim.tS,
    trace: { tS, series: { measured, expected, mine, peers }, unit: 'day' },
    readings, checks,
    advice: { level: weather && action === 'watch' ? null : 'warning', queue: 'hvac', notifyShift: false, action },
    // The excess over a month of such days, MWh.
    lostMWh: (Math.max(0, auxKWh - expectedKWh) * DAYS_A_MONTH) / 1000,
    sim,
  }
}
/** Conditions B08 is measured at: half power on a mild, a warm and a hot day, and full power on a warm one. */
export const B08_CONDITIONS: CaseCondition[] = [
  { share: 0.5, ambientC: 25 }, { share: 0.5, ambientC: 35 }, { share: 0.5, ambientC: 42 }, { share: 1, ambientC: 35 },
]

/** Conditions B07 is measured at: the flawed batch's wear-out from early to late, and one installed in a block alone. */
export type B07Condition = { defectEtaMonths: number | null; oneBlock: boolean; warmK: number; months: number }
export const B07_CONDITIONS: B07Condition[] = [
  { defectEtaMonths: 30, oneBlock: false, warmK: 3, months: 18 }, { defectEtaMonths: 45, oneBlock: false, warmK: 3, months: 18 },
  { defectEtaMonths: 70, oneBlock: false, warmK: 3, months: 18 }, { defectEtaMonths: 45, oneBlock: true, warmK: 3, months: 18 },
]
/** Without a flawed batch: a warm block, mildly and much warmer, over the case's span and twice as long. */
export const B07_HEALTHY: B07Condition[] = [
  { defectEtaMonths: null, oneBlock: false, warmK: 3, months: 18 }, { defectEtaMonths: null, oneBlock: false, warmK: 8, months: 18 },
  { defectEtaMonths: null, oneBlock: false, warmK: 8, months: 36 },
]
export type B07Performance = {
  faulty: { condition: B07Condition; firstMonth: number | null; flagMonth: number | null; failedAtFlag: number; lostMWh: number; action: CaseAction }[]
  /** Without one: months a batch was flagged, the largest lift any batch reached, and the advice at the end. */
  healthy: { condition: B07Condition; flaggedMonths: number; peakLift: number; action: CaseAction }[]
}
export function batchPerformance(plant: Plant): B07Performance {
  return {
    faulty: B07_CONDITIONS.map((condition) => {
      const run = batchEvidence(plant, condition)
      const first = run.trace.series[run.batch?.id ?? '']?.findIndex((value) => value > 0) ?? -1
      const flag = run.warnS
      const failedAtFlag = flag === null ? 0 : batchEvidence(plant, { ...condition, months: flag }).readings.find((item) => item.signal === 'batch-failed')?.value ?? 0
      return { condition, firstMonth: first < 0 ? null : first, flagMonth: flag, failedAtFlag, lostMWh: run.lostMWh, action: run.advice.action }
    }),
    healthy: B07_HEALTHY.map((condition) => {
      const run = batchEvidence(plant, condition)
      let flaggedMonths = 0, peakLift = 0
      for (let m = 1; m <= condition.months; m++) {
        const at = batchEvidence(plant, { ...condition, months: m })
        const value = (signal: CaseSignal) => at.readings.find((item) => item.signal === signal)?.value ?? 0
        const rest = value('rest-rate')
        const lift = rest > 0 ? value('batch-rate') / rest : value('batch-failed') > 0 ? Number.POSITIVE_INFINITY : 0
        if (Number.isFinite(lift)) peakLift = Math.max(peakLift, lift)
        if (at.advice.action === 'contain-batch') flaggedMonths++
      }
      return { condition, flaggedMonths, peakLift, action: run.advice.action }
    }),
  }
}

/** A condition a case is measured at: the plant's power as a share of its rating, and the outdoor air. */
export type CaseCondition = { share: number; ambientC: number }
export type CasePerformance = {
  /** With the fault: minutes from its start to the warning and the critical alarm, the energy lost and the advice given. */
  faulty: { condition: CaseCondition; warnMin: number | null; criticalMin: number | null; lostMWh: number; action: CaseAction; dropPct?: number }[]
  /** Without it: the largest value the rule watches, and how many samples raised an alarm. */
  healthy: { condition: CaseCondition; hours: number; peak: number; unit: '°C' | 'K' | 'V' | '%' | 'pct'; alarms: number }[]
  /** B07, measured over months rather than minutes: its own rows. */
  batch?: B07Performance
  /** B06, measured by fire system: its own rows. */
  fire?: B06Performance
}
/** Powers B01 is measured at, as shares of the rating: charging, idle, half and full discharge. */
export const PERFORMANCE_SHARES = [-0.5, 0, 0.4, 1]
/** Conditions B02 is measured at: full charge on days from mild to very hot, and full discharge on hot days. */
export const B02_CONDITIONS: CaseCondition[] = [
  { share: -1, ambientC: 25 }, { share: -1, ambientC: 30 }, { share: -1, ambientC: 35 }, { share: -1, ambientC: 40 },
  { share: 1, ambientC: 35 }, { share: 1, ambientC: 40 },
]
/** Conditions B05 is measured at: full discharge from mild to very hot days, half discharge and full charge on a hot one. */
export const B05_CONDITIONS: CaseCondition[] = [
  { share: 1, ambientC: 25 }, { share: 1, ambientC: 35 }, { share: 1, ambientC: 40 }, { share: 0.5, ambientC: 35 }, { share: -1, ambientC: 35 },
]
/** Powers B03 is measured at: a slow, a half and a full discharge from 90 %. */
export const B03_SHARES = [0.25, 0.5, 1]
const minutes = (from: number, to: number | null) => (to === null ? null : (to - from) / 60)
/** How a case's rule does on the twin: how soon it finds the fault in each condition, and whether it raises false alarms. */
export function casePerformance(id: CaseId, plant: Plant, hours = 2): CasePerformance {
  const startSoc = (share: number) => (share < 0 ? (id === 'B02' ? 10 : 20) : 90)
  if (id === 'B01') {
    return {
      faulty: PERFORMANCE_SHARES.map((share) => {
        const run = moduleHeatCase(plant, { share, startSoc: startSoc(share) })
        return { condition: { share, ambientC: 25 }, warnMin: minutes(run.onsetS, run.warnS), criticalMin: minutes(run.onsetS, run.criticalS), lostMWh: 0, action: run.advice.action }
      }),
      healthy: PERFORMANCE_SHARES.map((share) => {
        const run = moduleHeatCase(plant, { share, startSoc: startSoc(share), healthy: true, maxS: hours * 3600 })
        const gap = run.trace.series.gap
        return { condition: { share, ambientC: 25 }, hours, peak: Math.max(...gap), unit: 'K', alarms: gap.filter((value) => value > CASE_LIMITS.moduleWarn).length }
      }),
    }
  }
  if (id === 'B07') return { faulty: [], healthy: [], batch: batchPerformance(plant) }
  if (id === 'B06') return { faulty: [], healthy: [], fire: gasPerformance(plant) }
  if (id === 'B08') {
    return {
      faulty: B08_CONDITIONS.map((condition) => {
        const run = auxConsumptionCase(plant, { share: condition.share, peakC: condition.ambientC })
        return { condition, warnMin: minutes(run.onsetS, run.warnS), criticalMin: null, lostMWh: run.lostMWh, action: run.advice.action }
      }),
      // Every unit clean, on hot days: they all draw more, but none may stand out from the others or from the twin.
      healthy: [{ share: 0.5, ambientC: 42 }, { share: 0.5, ambientC: 45 }, { share: 1, ambientC: 45 }].map((condition) => {
        const run = auxConsumptionCase(plant, { share: condition.share, peakC: condition.ambientC, healthy: true })
        const { mine, peers } = run.trace.series
        const gaps = mine.map((value, i) => (peers[i] > 0.5 ? (value / peers[i] - 1) * 100 : 0))
        return { condition, hours: run.endS / 3600, peak: Math.max(...gaps), unit: 'pct', alarms: (run.warnS === null ? 0 : 1) + (run.advice.action === 'service-hvac' ? 1 : 0) }
      }),
    }
  }
  if (id === 'B05') {
    return {
      faulty: B05_CONDITIONS.map((condition) => {
        const run = pcsDerateCase(plant, { ...condition, startSoc: condition.share < 0 ? 5 : 95 })
        return { condition, warnMin: minutes(run.onsetS, run.warnS), criticalMin: minutes(run.onsetS, run.criticalS), lostMWh: run.lostMWh, action: run.advice.action }
      }),
      // Every fan running, on the hottest days: all converters may derate together, but none may stand out.
      healthy: [{ share: 1, ambientC: 40 }, { share: 1, ambientC: 45 }].map((condition) => {
        const run = pcsDerateCase(plant, { ...condition, healthy: true, maxS: hours * 3600 })
        const gaps = run.trace.series.sink.map((sink, i) => sink - run.trace.series.peerSink[i])
        return { condition, hours: run.endS / 3600, peak: Math.max(...gaps), unit: 'K', alarms: gaps.filter((gap) => gap > CASE_LIMITS.pcsHotK).length }
      }),
    }
  }
  if (id === 'B04') {
    const drop = (run: CaseResult) => {
      const value = (signal: CaseSignal) => run.readings.find((reading) => reading.signal === signal)!.value
      return (1 - value('discharge-energy') / value('discharge-energy-before')) * 100
    }
    const shortfall = (run: CaseResult) => {
      const value = (signal: CaseSignal) => run.readings.find((reading) => reading.signal === signal)!.value
      return value('soh-expected') - value('soh')
    }
    return {
      faulty: B03_SHARES.map((share) => {
        const run = capacityFadeCase(plant, { share })
        return { condition: { share, ambientC: 25 }, warnMin: null, criticalMin: null, lostMWh: run.lostMWh, action: run.advice.action, dropPct: drop(run) }
      }),
      // The same plant run close to the warranty duty: it ages a little off the curve, and the rule must stay quiet.
      healthy: B03_SHARES.map((share) => {
        const run = capacityFadeCase(plant, { share, healthy: true })
        return { condition: { share, ambientC: 25 }, hours: run.endS / 3600, peak: shortfall(run), unit: '%', alarms: run.advice.level === null ? 0 : 1 }
      }),
    }
  }
  if (id === 'B03') {
    return {
      faulty: B03_SHARES.map((share) => {
        const run = weakModuleCase(plant, { share })
        return { condition: { share, ambientC: 25 }, warnMin: minutes(0, run.warnS), criticalMin: minutes(0, run.criticalS), lostMWh: run.lostMWh, action: run.advice.action }
      }),
      // Full discharges of a healthy plant down to empty: the spread of its cells must stay under the warning.
      healthy: B03_SHARES.map((share) => {
        const run = weakModuleCase(plant, { share, healthy: true })
        const gap = run.trace.series.gap
        return { condition: { share, ambientC: 25 }, hours: run.endS / 3600, peak: Math.max(...gap), unit: 'V', alarms: gap.filter((value) => value > CASE_LIMITS.voltDriftV).length }
      }),
    }
  }
  return {
    faulty: B02_CONDITIONS.map((condition) => {
      const run = blockDerateCase(plant, { ...condition, startSoc: startSoc(condition.share) })
      return { condition, warnMin: minutes(run.onsetS, run.warnS), criticalMin: minutes(run.onsetS, run.criticalS), lostMWh: run.lostMWh, action: run.advice.action }
    }),
    // The hottest days with every cooling unit running: no block may be cut.
    healthy: [{ share: -1, ambientC: 40 }, { share: 1, ambientC: 40 }].map((condition) => {
      const run = blockDerateCase(plant, { ...condition, startSoc: startSoc(condition.share), healthy: true, maxS: hours * 3600 })
      const temps = [...run.trace.series.temp, ...run.trace.series.peerTemp]
      return { condition, hours: run.endS / 3600, peak: Math.max(...temps), unit: '°C', alarms: run.warnS === null ? 0 : 1 }
    }),
  }
}

/** One case run on a plant. */
export function runCase(id: CaseId, plant: Plant): CaseResult {
  switch (id) {
    case 'B01': return moduleHeatCase(plant)
    case 'B02': return blockDerateCase(plant)
    case 'B03': return weakModuleCase(plant)
    case 'B04': return capacityFadeCase(plant)
    case 'B05': return pcsDerateCase(plant)
    case 'B06': return gasCase(plant)
    case 'B07': return batchCase(plant)
    case 'B08': return auxConsumptionCase(plant)
  }
}
