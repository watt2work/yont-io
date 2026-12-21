import { COOLING, type CellBehaviour, type CellModel, cellBehaviour, type Plant } from '../1-equipment'

// Layer 3 · Calculations. A cell that behaves like a cell: an equivalent-circuit model stepped through time.
//
//   terminal voltage = OCV(SOC) − R0·I − V1 − V2        (I > 0 discharge, I < 0 charge)
//
// R0 is the ohmic drop, V1 and V2 two RC pairs (a fast and a slow one) that build up under load and relax at rest.
// Charge comes from counting current; heat from the resistive loss plus the reversible (entropic) heat, removed by
// the cooling towards its set point. A battery management system limits the current by rate, temperature and the
// voltage window. All parameters come from the equipment layer; the values there are generic.

export type CellState = {
  /** State of charge, %. */
  soc: number
  /** Voltage across the fast and slow RC pairs, V. */
  v1: number
  v2: number
  tempC: number
}

/** What surrounds the cell: the cooling and its set point, and a small leak to the air outside. */
export type CellEnv = { coolantC: number; coolWK: number; ambientC: number; leakWK: number }

export type LimitReason = 'rate' | 'temperature' | 'voltage'
export type CellStep = {
  state: CellState
  currentA: number
  voltageV: number
  /** Power at the cell terminals, W; positive is discharge. */
  powerW: number
  heatW: number
  /** Set when the request was more than the management system allowed, with the tightest reason. */
  limitedBy: LimitReason | null
  chargeLimitA: number
  dischargeLimitA: number
}

const GAS = 8.314
const KELVIN = 273.15

/** The cell parameters the model needs, resolved once from the equipment layer. */
export function cellParams(cell: CellModel) {
  const b: CellBehaviour = cellBehaviour(cell)
  const dcir = b.dcirMOhm / 1000
  return {
    cell,
    b,
    ah: cell.capacityAh,
    heatCapJK: cell.massKg * b.heatJkgK,
    r0: dcir * b.ohmicShare,
    r1: dcir * b.fastShare,
    r2: dcir * (1 - b.ohmicShare - b.fastShare),
  }
}
export type CellParams = ReturnType<typeof cellParams>

/** The cooling the plant's module type gives one cell. */
export function cellEnv(plant: Plant, cell: CellParams, override: Partial<CellEnv> = {}): CellEnv {
  const cooling = COOLING[plant.module.cooling]
  return { coolantC: cooling.setC, coolWK: cooling.wKkg * cell.cell.massKg, ambientC: 25, leakWK: 0.03 * cell.cell.massKg, ...override }
}

/** Linear lookup in a rising table of [x, y] points, held flat beyond its ends. */
export function lookup(table: readonly (readonly [number, number])[], x: number) {
  if (x <= table[0][0]) return table[0][1]
  for (let i = 1; i < table.length; i++) {
    const [x1, y1] = table[i]
    if (x <= x1) {
      const [x0, y0] = table[i - 1]
      return y0 + ((y1 - y0) * (x - x0)) / (x1 - x0)
    }
  }
  return table[table.length - 1][1]
}

export const ocvAt = (p: CellParams, soc: number) => lookup(p.b.ocv, soc)

/** Charge level whose open-circuit voltage is this, for starting from a rested reading. Ambiguous on a flat plateau. */
export function socAtOcv(p: CellParams, volts: number) {
  const table = p.b.ocv.map(([soc, v]) => [v, soc] as [number, number])
  return lookup(table, volts)
}

/** Resistance multiplier: higher in the cold (Arrhenius) and near empty or full. */
export function resistanceFactor(p: CellParams, soc: number, tempC: number) {
  const thermal = Math.exp((p.b.activationJmol / GAS) * (1 / (tempC + KELVIN) - 1 / (25 + KELVIN)))
  const low = Math.max(0, (15 - soc) / 15)
  const high = Math.max(0, (soc - 90) / 10)
  return thermal * (1 + 0.8 * low * low + 0.5 * high * high)
}

// Share of the rated current the management system allows at a cell temperature. Typical LFP/NMC practice:
// no charging below freezing, full rate in the comfortable band, tapering off when hot.
export const CHARGE_DERATE: [number, number][] = [[-5, 0], [0, 0.05], [10, 0.3], [15, 1], [40, 1], [50, 0.3], [55, 0]]
export const DISCHARGE_DERATE: [number, number][] = [[-25, 0], [-20, 0.2], [0, 0.6], [10, 1], [45, 1], [55, 0.3], [60, 0]]

/** How the cell's state turns into voltage over one step, holding the current constant through it. */
function stepTerms(p: CellParams, s: CellState, dtS: number) {
  const k = resistanceFactor(p, s.soc, s.tempC)
  const e1 = Math.exp(-dtS / p.b.fastTauS)
  const e2 = Math.exp(-dtS / p.b.slowTauS)
  const r0 = p.r0 * k
  const r1 = p.r1 * k
  const r2 = p.r2 * k
  // End-of-step voltage is source − current × resistance, with both read from the RC pairs' exact solution.
  const source = ocvAt(p, s.soc) - s.v1 * e1 - s.v2 * e2
  const resistance = r0 + r1 * (1 - e1) + r2 * (1 - e2)
  return { e1, e2, r0, r1, r2, source, resistance }
}

/** Highest charge and discharge current the management system allows now, and what sets each. */
export function cellLimits(p: CellParams, s: CellState, dtS = 1) {
  const { source, resistance } = stepTerms(p, s, dtS)
  const rated = p.cell.maxC * p.ah
  const parts = (temp: number, volts: number) => {
    const list: [LimitReason, number][] = [['rate', rated], ['temperature', rated * temp], ['voltage', Math.max(0, volts / resistance)]]
    return list.reduce((a, b) => (b[1] < a[1] ? b : a))
  }
  // A full cell takes no more charge and an empty one gives none, whatever the voltage says.
  const charge = parts(lookup(CHARGE_DERATE, s.tempC), s.soc >= 100 ? 0 : p.cell.useMaxV - source)
  const discharge = parts(lookup(DISCHARGE_DERATE, s.tempC), s.soc <= 0 ? 0 : source - p.cell.useMinV)
  return { chargeA: charge[1], chargeBy: charge[0], dischargeA: discharge[1], dischargeBy: discharge[0] }
}

export type CellRequest = { powerW: number } | { currentA: number }

/** One time step of at most a few seconds. Larger spans go through `advanceCell`, which splits them. */
export function stepCell(p: CellParams, s: CellState, request: CellRequest, dtS: number, env: CellEnv): CellStep {
  const t = stepTerms(p, s, dtS)
  // Current for a power request: P = (source − R·I)·I, the smaller root; past the peak, the peak.
  let want: number
  if ('currentA' in request) want = request.currentA
  else {
    const disc = t.source * t.source - 4 * t.resistance * request.powerW
    want = disc > 0 ? (t.source - Math.sqrt(disc)) / (2 * t.resistance) : t.source / (2 * t.resistance)
  }
  const lim = cellLimits(p, s, dtS)
  let current = want
  let limitedBy: LimitReason | null = null
  if (want > lim.dischargeA) { current = lim.dischargeA; limitedBy = lim.dischargeBy }
  else if (want < -lim.chargeA) { current = -lim.chargeA; limitedBy = lim.chargeBy }
  if (Math.abs(current - want) < 1e-9) limitedBy = null

  const voltage = t.source - t.resistance * current
  const v1 = s.v1 * t.e1 + t.r1 * current * (1 - t.e1)
  const v2 = s.v2 * t.e2 + t.r2 * current * (1 - t.e2)
  const ah = (current * dtS) / 3600
  const soc = Math.min(100, Math.max(0, s.soc - ((current < 0 ? ah * p.b.coulombic : ah) / p.ah) * 100))

  // Heat: resistive loss I·(OCV − V) plus the reversible part −I·T·dOCV/dT.
  const heat = current * (ocvAt(p, s.soc) - voltage) - current * (s.tempC + KELVIN) * (p.b.entropicMVK / 1000)
  // Exact solution of C·dT/dt = Q − hc·(T − Tc) − hl·(T − Ta) over the step.
  const h = env.coolWK + env.leakWK
  let tempC: number
  if (h > 0) {
    const settle = (env.coolWK * env.coolantC + env.leakWK * env.ambientC + heat) / h
    tempC = settle + (s.tempC - settle) * Math.exp((-h * dtS) / p.heatCapJK)
  } else tempC = s.tempC + (heat * dtS) / p.heatCapJK

  return {
    state: { soc, v1, v2, tempC },
    currentA: current,
    voltageV: voltage,
    powerW: voltage * current,
    heatW: heat,
    limitedBy,
    chargeLimitA: lim.chargeA,
    dischargeLimitA: lim.dischargeA,
  }
}

/** Advance through any span, in sub-steps of at most `maxStepS`; returns the last step with the span's average power. */
export function advanceCell(p: CellParams, s: CellState, request: CellRequest, spanS: number, env: CellEnv, maxStepS = 5) {
  const n = Math.max(1, Math.ceil(spanS / maxStepS))
  const dt = spanS / n
  let state = s
  let last: CellStep | null = null
  let energyJ = 0
  let heatJ = 0
  let limitedBy: LimitReason | null = null
  for (let i = 0; i < n; i++) {
    last = stepCell(p, state, request, dt, env)
    state = last.state
    energyJ += last.powerW * dt
    heatJ += last.heatW * dt
    limitedBy = last.limitedBy ?? limitedBy
  }
  return { ...(last as CellStep), limitedBy, avgPowerW: energyJ / spanS, energyJ, heatJ }
}

export const restingCell = (soc: number, tempC: number): CellState => ({ soc, v1: 0, v2: 0, tempC })

export type CellSample = { tS: number; soc: number; voltageV: number; currentA: number; powerW: number; tempC: number; heatW: number; limitedBy: LimitReason | null }

/** Run a power profile (W per cell over time, positive discharge) and sample the cell every `sampleS` seconds. */
export function simulateCell(p: CellParams, start: CellState, profile: (tS: number) => number, durationS: number, env: CellEnv, sampleS = 60) {
  const samples: CellSample[] = []
  let state = start
  let chargedJ = 0
  let dischargedJ = 0
  let heatJ = 0
  for (let t = 0; t < durationS; t += sampleS) {
    const span = Math.min(sampleS, durationS - t)
    const step = advanceCell(p, state, { powerW: profile(t) }, span, env)
    state = step.state
    if (step.energyJ > 0) dischargedJ += step.energyJ
    else chargedJ -= step.energyJ
    heatJ += step.heatJ
    samples.push({ tS: t + span, soc: state.soc, voltageV: step.voltageV, currentA: step.currentA, powerW: step.avgPowerW, tempC: state.tempC, heatW: step.heatJ / span, limitedBy: step.limitedBy })
  }
  return { samples, end: state, chargedWh: chargedJ / 3600, dischargedWh: dischargedJ / 3600, heatWh: heatJ / 3600 }
}
