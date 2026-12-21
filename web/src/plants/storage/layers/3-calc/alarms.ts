import { layoutOf } from '../1-equipment'
import { type BatteryState, type CellInputs, pcsView, rackSummary } from './battery'
import { auxView, bosView } from './bos'
import type { FaultKind } from './faults'
import { cellParams, ocvAt } from './model'

// Layer 3 · Calculations. Alarms found from the values alone, by comparing each unit with its peers: a cell with its
// module, a rack with the typical rack, a converter with the other converters. Thresholds are illustrative.
// A cell's voltage may stray either way: a worn cell sags under discharge and climbs under charge.
export type AlarmLevel = 'warning' | 'critical'
/** Where an alarm points: a cell, module or rack inside a block, or a block's converter. */
export type AlarmPlace = { part?: 'pcs' | 'hvac' | 'fire' | 'aux'; block: number; rack?: number; module?: number; cell?: number }
/** What an alarm is about: an injected fault's signature, or a cooling unit short of capacity. */
// A fouled cooling unit raises no alarm of its own: it only draws more power (B08 finds it from the energy).
export type AlarmKind = Exclude<FaultKind, 'hvac-fouled'> | 'hvac-capacity'
export type Alarm = {
  id: string
  kind: AlarmKind
  level: AlarmLevel
  at: AlarmPlace
  /** The value that tripped the rule and the peer value it was compared with. */
  value: number
  reference: number
  unit: '°C' | 'V' | 'ppm' | 's' | '%' | 'min'
  /** Cells of the same module past the same rule. One alarm stands for them all, at the worst cell, so heat spreading
   * to the neighbours does not flood the list (alarm grouping as alarm-management practice asks). */
  cells?: number
}
export const ALARM_LIMITS = { cellHot: 8, cellVolt: 0.06, plateauSoc: 10, loadDropV: 0.05, rackWarm: 4, pcsHot: 10, hydrogenPpm: 100, smoke: 1, hvacLoadPct: 100 }

const median = (items: number[]) => {
  const sorted = [...items].sort((a, b) => a - b)
  const mid = sorted.length >> 1
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

export function alarmsOf(state: BatteryState, inputs: CellInputs): Alarm[] {
  const alarms: Alarm[] = []
  const { racks } = layoutOf(inputs.plant)
  const summaries = Array.from({ length: state.blocks }, (_, b) => Array.from({ length: racks }, (_, r) => rackSummary(inputs, b + 1, r + 1)))
  const rackTemps = summaries.flat().map((item) => item.temp).filter((temp): temp is number => temp !== null)
  const typical = rackTemps.length ? median(rackTemps) : null
  // Each block's cooling unit, read once. A stopped unit warms every rack of its block: its one alarm stands for them all,
  // so the racks do not each raise a cooling alarm of their own and bury the cause under a flood.
  const bos = Array.from({ length: state.blocks }, (_, i) => bosView(inputs, i + 1))
  // Where the LFP plateau ends at the bottom, with a margin for the drop under load: below it every cell falls steeply
  // and a module's cells spread apart by their small capacity differences, so a battery management system judges
  // imbalance on the plateau. A worn cell still stands out there, against the rest of its module.
  const plateauFloor = ocvAt(cellParams(inputs.plant.cell), ALARM_LIMITS.plateauSoc) - ALARM_LIMITS.loadDropV
  for (let block = 1; block <= state.blocks; block++) {
    const unitStopped = !bos[block - 1].hvac.running
    for (let rack = 1; rack <= racks; rack++) {
      const summary = summaries[block - 1][rack - 1]
      if (!unitStopped && summary.temp !== null && typical !== null && summary.temp - typical > ALARM_LIMITS.rackWarm)
        alarms.push({ id: `cooling:${block}:${rack}`, kind: 'cooling', level: 'warning', at: { block, rack }, value: summary.temp, reference: typical, unit: '°C' })
      for (const item of summary.modules) {
        const temps = item.cells.map((cell) => cell.temp).filter((temp): temp is number => temp !== null)
        const volts = item.cells.map((cell) => cell.volt).filter((volt): volt is number => volt !== null)
        const tMid = temps.length ? median(temps) : null, vMid = volts.length ? median(volts) : null
        const hot = tMid === null ? [] : item.cells.filter((cell) => cell.temp !== null && cell.temp - tMid > ALARM_LIMITS.cellHot)
        const off = vMid === null || vMid < plateauFloor ? [] : item.cells.filter((cell) => cell.volt !== null && Math.abs(cell.volt - vMid) > ALARM_LIMITS.cellVolt)
        const worst = (cells: typeof hot, gap: (cell: (typeof hot)[number]) => number) => cells.reduce((a, b) => (gap(b) > gap(a) ? b : a))
        if (hot.length && tMid !== null) {
          const cell = worst(hot, (c) => c.temp!)
          alarms.push({ id: `hot-cell:${block}:${rack}:${item.module}:${cell.cell}`, kind: 'hot-cell', level: 'critical',
            at: { block, rack, module: item.module, cell: cell.cell }, value: cell.temp!, reference: tMid, unit: '°C', cells: hot.length })
        }
        if (off.length && vMid !== null) {
          const cell = worst(off, (c) => Math.abs(c.volt! - vMid))
          alarms.push({ id: `weak-cell:${block}:${rack}:${item.module}:${cell.cell}`, kind: 'weak-cell', level: 'warning',
            at: { block, rack, module: item.module, cell: cell.cell }, value: cell.volt!, reference: vMid, unit: 'V', cells: off.length })
        }
      }
    }
  }
  const pcs = Array.from({ length: state.blocks }, (_, i) => pcsView(state, inputs, i + 1).temp)
  pcs.forEach((temp, i) => {
    // Each converter is compared with the others, so one hot unit among two still stands out.
    const others = pcs.filter((other, j): other is number => j !== i && other !== null)
    if (temp === null || !others.length) return
    const mid = median(others)
    if (temp - mid > ALARM_LIMITS.pcsHot)
      alarms.push({ id: `pcs-heat:${i + 1}`, kind: 'pcs-heat', level: 'critical', at: { part: 'pcs', block: i + 1 }, value: temp, reference: mid, unit: '°C' })
  })
  // Balance of system: each block's cooling, fire detection and data link, then the auxiliary supply.
  for (let block = 1; block <= state.blocks; block++) {
    const unit = bos[block - 1]
    const at = { block }
    if (!unit.hvac.running)
      alarms.push({ id: `hvac-fail:${block}`, kind: 'hvac-fail', level: 'warning', at: { part: 'hvac', block }, value: unit.hvac.supplyC, reference: unit.hvac.setC, unit: '°C' })
    else if (unit.hvac.loadPct !== null && unit.hvac.loadPct > ALARM_LIMITS.hvacLoadPct)
      alarms.push({ id: `hvac-capacity:${block}`, kind: 'hvac-capacity', level: 'warning', at: { part: 'hvac', block }, value: unit.hvac.loadPct, reference: 100, unit: '%' })
    const h2 = unit.fire.h2ppm
    if ((h2 !== null && h2 > ALARM_LIMITS.hydrogenPpm) || unit.fire.smoke > ALARM_LIMITS.smoke)
      alarms.push(h2 !== null && h2 > ALARM_LIMITS.hydrogenPpm
        ? { id: `fire:${block}`, kind: 'fire', level: 'critical', at: { part: 'fire', block }, value: h2, reference: ALARM_LIMITS.hydrogenPpm, unit: 'ppm' }
        : { id: `fire:${block}`, kind: 'fire', level: 'critical', at: { part: 'fire', block }, value: unit.fire.smoke, reference: ALARM_LIMITS.smoke, unit: '%' })
    if (unit.scada.ageS > unit.scada.staleS)
      alarms.push({ id: `comms-loss:${block}`, kind: 'comms-loss', level: 'warning', at, value: unit.scada.ageS, reference: unit.scada.staleS, unit: 's' })
  }
  const aux = auxView(inputs, state.blocks)
  if (!aux.powered)
    alarms.push({ id: 'aux-loss:1', kind: 'aux-loss', level: 'critical', at: { part: 'aux', block: 1 }, value: aux.upsMin ?? 0, reference: 0, unit: 'min' })
  // Critical first, then by place.
  return alarms.sort((a, b) => (a.level === b.level ? a.id.localeCompare(b.id) : a.level === 'critical' ? -1 : 1))
}
