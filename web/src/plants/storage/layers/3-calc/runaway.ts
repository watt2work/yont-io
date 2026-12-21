import { layoutOf, type Plant } from '../1-equipment'

// Layer 3 · Calculations. Thermal runaway propagation after one cell vents. When each cell of the block goes into
// runaway is found as the earliest arrival over a graph of neighbours: the cells beside it in its module, the same place
// in the module above and below, and in the rack beside it. The delays are representative orders of magnitude for LFP
// modules, not test results: a propagation test on the real module (UL 9540A cell, module and unit levels) gives the
// numbers to put in RUNAWAY. A gas or aerosol system, once released, stops the fire passing from rack to rack and slows
// the spread from module to module, but cannot reach inside a module, where the heat passes cell to cell.

export type RunawayOptions = {
  /** The fire system detects the off-gas and releases its agent. */
  suppression: boolean
  /** Thermal barriers (mica or aerogel sheets) between the cells of a module. */
  barriers: boolean
}
export const RUNAWAY = {
  /** s, from a cell going into runaway to its neighbour in the same row, and to the one across the module. */
  cellS: 95, acrossS: 140,
  /** Barriers between cells slow the cell-to-cell spread this many times. */
  barrierFactor: 5,
  /** s, to the same place in the module above (the heat rises) and below. */
  upS: 330, downS: 720,
  /** s, to the same place in the rack beside it on the same side of the container. */
  besideS: 1500,
  /** Once the agent is released, module-to-module delays grow this many times; rack to rack stops. */
  suppressedFactor: 2.5,
  /** s, off-gas (hydrogen) detection after venting, and the agent's release after detection (pre-discharge warning). */
  detectS: 25, releaseS: 30,
  /** °C: inside the container before, at the onset of self-heating, and at the peak of runaway. */
  ambientC: 30, onsetC: 180, peakC: 650,
  /** s of heating before a cell's onset once a neighbour burns, s for its rise to the peak, s for the slow decay. */
  warmS: 80, riseS: 20, decayS: 2400,
}

export type CellPlace = { block: number; rack: number; module: number; cell: number }
export type Runaway = {
  origin: CellPlace
  options: RunawayOptions
  racks: number
  modules: number
  cells: number
  /** Onset time of every cell of the block, s after venting (Infinity: never), indexed by `runawayIndex`. */
  onset: Float64Array
  /** When the agent is released, s; null without suppression. */
  releaseAt: number | null
}

export const runawayIndex = (r: Pick<Runaway, 'modules' | 'cells'>, rack: number, module: number, cell: number) =>
  ((rack - 1) * r.modules + (module - 1)) * r.cells + (cell - 1)

/** The racks beside a rack on its own side of the container: the first half stands behind the front doors. */
function besideRacks(rack: number, racks: number) {
  const per = Math.ceil(racks / 2), front = rack <= per
  const first = front ? 1 : per + 1, last = front ? per : racks
  return [rack - 1, rack + 1].filter((n) => n >= first && n <= last)
}

/** A small binary heap of [time, index], earliest first. */
class Queue {
  private items: [number, number][] = []
  get size() { return this.items.length }
  push(item: [number, number]) {
    const a = this.items
    a.push(item)
    for (let i = a.length - 1; i > 0;) {
      const p = (i - 1) >> 1
      if (a[p][0] <= a[i][0]) break
      ;[a[p], a[i]] = [a[i], a[p]]; i = p
    }
  }
  pop() {
    const a = this.items, top = a[0], end = a.pop()!
    if (a.length) {
      a[0] = end
      for (let i = 0; ;) {
        const l = 2 * i + 1, r = l + 1
        let m = i
        if (l < a.length && a[l][0] < a[m][0]) m = l
        if (r < a.length && a[r][0] < a[m][0]) m = r
        if (m === i) break
        ;[a[m], a[i]] = [a[i], a[m]]; i = m
      }
    }
    return top
  }
}

export function runawaySpread(plant: Plant, origin: CellPlace, options: RunawayOptions): Runaway {
  const { racks, modules, cells } = layoutOf(plant)
  const r = { racks, modules, cells }
  const onset = new Float64Array(racks * modules * cells).fill(Number.POSITIVE_INFINITY)
  const releaseAt = options.suppression ? RUNAWAY.detectS + RUNAWAY.releaseS : null
  const row = Math.ceil(cells / 2)
  const cellStep = RUNAWAY.cellS * (options.barriers ? RUNAWAY.barrierFactor : 1)
  const acrossStep = RUNAWAY.acrossS * (options.barriers ? RUNAWAY.barrierFactor : 1)
  const queue = new Queue()
  const start = runawayIndex(r, origin.rack, origin.module, origin.cell)
  onset[start] = 0
  queue.push([0, start])
  const reach = (time: number, index: number) => { if (time < onset[index]) { onset[index] = time; queue.push([time, index]) } }
  while (queue.size) {
    const [time, index] = queue.pop()
    if (time > onset[index]) continue
    const c = index % cells, m = Math.floor(index / cells) % modules, k = Math.floor(index / (cells * modules))
    const base = index - c
    // Inside the module: the cells beside it in its row, and the one across.
    const inRow = c < row ? [0, row] : [row, cells]
    for (const n of [c - 1, c + 1]) if (n >= inRow[0] && n < inRow[1]) reach(time + cellStep, base + n)
    const across = c < row ? c + row : c - row
    if (across >= 0 && across < cells) reach(time + acrossStep, base + across)
    // The module above and below: slower once the agent is out.
    const slow = (arrive: number) => (releaseAt !== null && arrive > releaseAt ? releaseAt + (arrive - releaseAt) * RUNAWAY.suppressedFactor : arrive)
    if (m + 1 < modules) reach(slow(time + RUNAWAY.upS), index + cells)
    if (m > 0) reach(slow(time + RUNAWAY.downS), index - cells)
    // The rack beside: only while no agent has been released.
    for (const n of besideRacks(k + 1, racks)) {
      const arrive = time + RUNAWAY.besideS
      if (releaseAt === null || arrive <= releaseAt) reach(arrive, runawayIndex(r, n, m + 1, c + 1))
    }
  }
  return { origin, options, ...r, onset, releaseAt }
}

/** Temperature of a cell t s after venting, °C, from its onset time. */
export function cellTemp(onset: number, t: number) {
  const R = RUNAWAY
  if (!Number.isFinite(onset) || t < onset - R.warmS) return R.ambientC
  if (t < onset) return R.ambientC + (R.onsetC - R.ambientC) * ((t - (onset - R.warmS)) / R.warmS) ** 2
  const since = t - onset
  if (since < R.riseS) return R.onsetC + (R.peakC - R.onsetC) * (since / R.riseS)
  return R.ambientC + (R.peakC - R.ambientC) * Math.exp(-(since - R.riseS) / R.decayS)
}

/** Hottest cell of a unit (block, rack, module or cell) t s after venting, °C; null for a unit in another block. */
export function runawayTemp(run: Runaway, t: number, at: { block?: number; rack?: number; module?: number; cell?: number }) {
  if (at.block !== run.origin.block) return null
  const racks = at.rack ? [at.rack] : Array.from({ length: run.racks }, (_, i) => i + 1)
  let hottest = RUNAWAY.ambientC
  for (const rack of racks) {
    const modules = at.module ? [at.module] : Array.from({ length: run.modules }, (_, i) => i + 1)
    for (const module of modules) {
      const first = runawayIndex(run, rack, module, at.cell ?? 1), count = at.cell ? 1 : run.cells
      for (let i = first; i < first + count; i++) {
        const onset = run.onset[i]
        if (onset - RUNAWAY.warmS > t) continue
        hottest = Math.max(hottest, cellTemp(onset, t))
      }
    }
  }
  return hottest
}

/** What has gone into runaway by time t: cells, modules and racks with at least one cell past onset; `endsAt` is the last onset up to t. */
export function runawaySummary(run: Runaway, t: number) {
  let cells = 0
  const modules = new Set<string>(), racks = new Set<number>()
  let last = 0
  for (let i = 0; i < run.onset.length; i++) {
    const onset = run.onset[i]
    if (!Number.isFinite(onset) || onset > t) continue
    last = Math.max(last, onset)
    cells++
    const m = Math.floor(i / run.cells) % run.modules, k = Math.floor(i / (run.cells * run.modules))
    modules.add(`${k + 1}-${m + 1}`); racks.add(k + 1)
  }
  return { cells, modules: modules.size, racks: racks.size, releaseAt: run.releaseAt, endsAt: last }
}
