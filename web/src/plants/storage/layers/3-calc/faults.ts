import { layoutOf, type Plant } from '../1-equipment'

// Layer 3 · Calculations. Injected faults for the scenario. Cell and rack faults change the cell model's parameters
// (see FAULT_MODEL in pack.ts); the converter fault adds heat to its heat sink; a fouled cooling unit keeps cooling but
// draws more electricity for it. The alarm rules find them from the
// resulting values alone. Live data replaces these later.
export type FaultKind = 'hot-cell' | 'weak-cell' | 'cooling' | 'pcs-heat' | 'hvac-fail' | 'hvac-fouled' | 'fire' | 'comms-loss' | 'aux-loss'
export const FAULT_KINDS: FaultKind[] = ['hot-cell', 'weak-cell', 'cooling', 'pcs-heat', 'hvac-fail', 'hvac-fouled', 'fire', 'comms-loss', 'aux-loss']
/** Faults in the balance of system rather than in the batteries or converters. */
export const BOS_FAULTS: FaultKind[] = ['hvac-fail', 'hvac-fouled', 'fire', 'comms-loss', 'aux-loss']
/** Where a fault sits. A cooling fault uses block and rack; converter, HVAC and communication faults only the block; a
 * venting cell (fire) the full address; loss of auxiliary power is plant-wide and uses block 1. */
export type Fault = { kind: FaultKind; block: number; rack?: number; module?: number; cell?: number }

/** Heat-sink temperature added to a converter by the faults, °C. */
export function faultPcsTemp(faults: readonly Fault[] | undefined, block: number) {
  return (faults ?? []).some((fault) => fault.kind === 'pcs-heat' && fault.block === block) ? 18 : 0
}

// Fixed places for the scenario's faults, kept inside the chosen plant's counts.
export type FaultScenario = 'none' | FaultKind | 'all'
export function scenarioFaults(scenario: FaultScenario, plant: Plant, blocks: number): Fault[] {
  if (scenario === 'none' || blocks < 1) return []
  const { racks, modules, cells } = layoutOf(plant)
  const at = (n: number, count: number) => Math.min(n, count)
  const place: Record<FaultKind, Fault> = {
    'hot-cell': { kind: 'hot-cell', block: at(2, blocks), rack: at(7, racks), module: at(4, modules), cell: at(12, cells) },
    'weak-cell': { kind: 'weak-cell', block: 1, rack: at(3, racks), module: at(6, modules), cell: at(30, cells) },
    cooling: { kind: 'cooling', block: at(3, blocks), rack: at(10, racks) },
    'pcs-heat': { kind: 'pcs-heat', block: at(4, blocks) },
    'hvac-fail': { kind: 'hvac-fail', block: 1 },
    'hvac-fouled': { kind: 'hvac-fouled', block: at(2, blocks) },
    fire: { kind: 'fire', block: at(3, blocks), rack: at(2, racks), module: at(3, modules), cell: at(20, cells) },
    'comms-loss': { kind: 'comms-loss', block: at(4, blocks) },
    'aux-loss': { kind: 'aux-loss', block: 1 },
  }
  return scenario === 'all' ? FAULT_KINDS.map((kind) => place[kind]) : [place[scenario]]
}
