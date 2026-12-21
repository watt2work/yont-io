import { identityOf, type Plant, parseUnitAddress, unitAddress, unitPlaces } from '../1-equipment'
import { type Family, type GroupBy, groupByIdentity, type IdentityGroup } from '../3-calc'
import type { RecordBook } from './records'

// Layer 6 · Records. A root-cause helper: the faults the records hold (events and repair or replacement visits) grouped
// by the batch or revision of the unit, so a batch with far more trouble than the rest stands out. From a group, the
// containment steps (hold the batch, inspect its units, quarantine them) are opened as notes that list the units they
// cover and stay open until someone closes them. It suggests; people decide.

export type Fault = { source: 'event' | 'service'; id: string; unit: string; kind: string; at: string; critical: boolean }
export type ContainmentStep = 'hold' | 'inspect' | 'quarantine'
export const CONTAINMENT_STEPS: ContainmentStep[] = ['hold', 'inspect', 'quarantine']
export type ContainmentEntry = {
  id: string
  at: string
  who: string
  step: ContainmentStep
  /** The group it was opened for. */
  family: Family
  batch: string | null
  revision: string
  /** Addresses of the units of that batch or revision in the plant when it was opened. */
  units: string[]
  note: string
  closed?: { by: string; at: string; note?: string }
}

/** Faults in the records: every event, and repair or replacement visits (an inspection or cleaning is not a fault). */
export function faultsOf(book: RecordBook, since?: string): Fault[] {
  const events = book.events.map((event) => ({
    source: 'event' as const, id: event.id, unit: event.unit, kind: event.kind, at: event.raisedAt,
    critical: event.level === 'critical' || event.kind === 'fire',
  }))
  const service = book.service.filter((entry) => entry.kind === 'repair' || entry.kind === 'replacement').map((entry) => ({
    source: 'service' as const, id: entry.id, unit: entry.unit, kind: entry.kind, at: entry.at, critical: false,
  }))
  return [...events, ...service].filter((fault) => !since || fault.at >= since)
}

export const rootCauseGroups = (plant: Plant, book: RecordBook, by: GroupBy, since?: string) =>
  groupByIdentity(plant, faultsOf(book, since), (fault) => parseUnitAddress(fault.unit), by)

/**
 * Steps a group calls for. Trouble spread over a batch's units in several blocks: hold the batch and inspect its units;
 * with a critical event (fire, a hot cell) among them, quarantine as well. Trouble all in one block, or a single unit:
 * inspect first, as the cause may be the site rather than the batch.
 */
export function suggestedSteps(group: IdentityGroup<Fault>): ContainmentStep[] {
  const critical = group.items.some((fault) => fault.critical)
  if (!group.concentrated || group.oneBlock) return critical ? ['inspect', 'quarantine'] : ['inspect']
  return critical ? ['hold', 'inspect', 'quarantine'] : ['hold', 'inspect']
}

/** Addresses of the units of a group's batch or revision in the plant. */
export function unitsOfGroup(plant: Plant, group: Pick<IdentityGroup<Fault>, 'family' | 'batch' | 'revision'>) {
  return unitPlaces(plant, group.family)
    .filter((place) => {
      const id = identityOf(plant, place)
      return id.revision === group.revision && (group.batch === null || id.batch === group.batch)
    })
    .map(unitAddress)
}

let counter = 0
export function openContainment(book: RecordBook, plant: Plant, group: Pick<IdentityGroup<Fault>, 'family' | 'batch' | 'revision'>,
  step: ContainmentStep, who: string, at: string, note = ''): RecordBook {
  const entry: ContainmentEntry = {
    id: `K-${at.replace(/\D/g, '').slice(0, 14)}-${(counter++).toString(36)}`, at, who, step,
    family: group.family, batch: group.batch, revision: group.revision, units: unitsOfGroup(plant, group), note,
  }
  return { ...book, containment: [...(book.containment ?? []), entry] }
}

export function closeContainment(book: RecordBook, id: string, by: string, at: string, note?: string): RecordBook {
  return {
    ...book,
    containment: (book.containment ?? []).map((entry) =>
      entry.id === id && !entry.closed ? { ...entry, closed: { by, at, ...(note ? { note } : {}) } } : entry),
  }
}

/** Open steps for a group, so the same step is not opened twice. */
export const openStepsFor = (book: RecordBook, group: Pick<IdentityGroup<Fault>, 'family' | 'batch' | 'revision'>) =>
  (book.containment ?? []).filter((entry) => !entry.closed && entry.family === group.family && entry.batch === group.batch && entry.revision === group.revision)

/**
 * Example records for trying the helper on the representative plant: cell faults in batch MB-02 spread over blocks 2
 * and 3, one of them critical, a module replaced, and one unrelated fault in MB-01. Generic, not from a real plant.
 */
export function exampleFaultBook(): RecordBook {
  const event = (n: number, unit: string, kind: 'weak-cell' | 'hot-cell', day: number) => ({
    id: `E-EX-${n}`, alarmId: `${kind}:${unit}`, kind, level: kind === 'hot-cell' ? ('critical' as const) : ('warning' as const), unit,
    value: kind === 'hot-cell' ? 41 : 3.21, valueUnit: kind === 'hot-cell' ? '°C' : 'V', raisedAt: `2026-0${day < 10 ? 3 : 4}-${String((day % 28) + 1).padStart(2, '0')}T10:00:00.000Z`,
    clearedAt: `2026-0${day < 10 ? 3 : 4}-${String((day % 28) + 1).padStart(2, '0')}T14:00:00.000Z`,
  })
  return {
    version: 1, changes: [],
    events: [
      event(1, 'B2-R11-M4-C12', 'weak-cell', 2), event(2, 'B3-R02-M6-C30', 'weak-cell', 5), event(3, 'B2-R12-M8-C3', 'weak-cell', 9),
      event(4, 'B3-R09-M1-C44', 'hot-cell', 14), event(5, 'B1-R03-M2-C8', 'weak-cell', 20),
    ],
    service: [{ id: 'S-EX-1', at: '2026-04-20T09:00:00.000Z', who: 'Örnek', unit: 'B3-R09-M1', kind: 'replacement', note: 'Isınan hücreli modül değişti' }],
  }
}
