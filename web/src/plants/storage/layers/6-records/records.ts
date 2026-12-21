import { identityOf, type Plant, type UnitIdentity, type UnitPlace, unitAddress } from '../1-equipment'
import { type Alarm, type AlarmKind, type AlarmLevel, alarmPlace } from '../3-calc'
import type { Proposal } from './approvals'
import type { Genealogy } from './genealogy'
import type { ContainmentEntry } from './rootcause'
import type { SupplyRisk } from './supply'

// Layer 6 · Records. The plant's memory: what was changed (what, who, when, why), each unit's maintenance and
// service history, and the event and alarm history with acknowledgement. Plain data and pure functions; the screen
// and the app decide where it is kept.

export type ChangeEntry = {
  id: string
  /** When, ISO 8601. */
  at: string
  who: string
  /** What changed, as a field path (cell.capacityAh) or a short text. */
  what: string
  from?: string
  to?: string
  /** Why; may be filled in after the change. */
  why: string
  /** Unit address when the change is about one unit. */
  unit?: string
}

export type ServiceKind = 'inspection' | 'repair' | 'replacement' | 'firmware' | 'cleaning'
export const SERVICE_KINDS: ServiceKind[] = ['inspection', 'repair', 'replacement', 'firmware', 'cleaning']
export type ServiceEntry = {
  id: string
  at: string
  who: string
  unit: string
  kind: ServiceKind
  note: string
  /** A replacement: the unit that came out and the identity of the one that went in. */
  removed?: UnitIdentity
  fitted?: Partial<UnitIdentity>
}

export type EventEntry = {
  id: string
  /** The alarm rule and place it came from; the same alarm while it stays raised is one event. */
  alarmId: string
  kind: AlarmKind
  level: AlarmLevel
  unit: string
  value: number
  valueUnit: string
  raisedAt: string
  /** Plant time of a simulation run, as shown on its clock, when the event came from one. */
  simClock?: string
  clearedAt?: string
  ack?: { by: string; at: string; note?: string }
}

export type RecordBook = {
  version: 1
  changes: ChangeEntry[]
  service: ServiceEntry[]
  events: EventEntry[]
  /** Containment notes opened from the root-cause helper. Optional: older books lack it. */
  containment?: ContainmentEntry[]
  /** Supply risks entered by hand. Optional: older books lack it. */
  risks?: SupplyRisk[]
  /** Unit genealogy from manufacturing (MES export). Optional: older books lack it. */
  genealogy?: Genealogy
  /** Change proposals and their decisions. Optional: older books lack it. */
  proposals?: Proposal[]
}
export const emptyBook = (): RecordBook => ({ version: 1, changes: [], service: [], events: [] })
/** Oldest entries go first past this many of each kind. */
export const KEEP = 1000

let counter = 0
const newId = (prefix: string, at: string) => `${prefix}-${at.replace(/\D/g, '').slice(0, 14)}-${(counter++).toString(36)}`
const capped = <T>(list: T[]) => (list.length > KEEP ? list.slice(list.length - KEEP) : list)

/** A plant as flat field paths and printable values, for comparing two versions. */
export function flatten(value: unknown, prefix = '', out: Record<string, string> = {}) {
  if (value === null || value === undefined) return out
  if (Array.isArray(value)) value.forEach((item, i) => { flatten(item, `${prefix}[${i}]`, out) })
  else if (typeof value === 'object') for (const [key, item] of Object.entries(value)) flatten(item, prefix ? `${prefix}.${key}` : key, out)
  else out[prefix] = String(value)
  return out
}

/** Field-level differences between two versions of a plant. */
export function plantDiff(before: Plant, after: Plant) {
  const a = flatten(before)
  const b = flatten(after)
  const keys = [...new Set([...Object.keys(a), ...Object.keys(b)])].sort()
  return keys.filter((key) => a[key] !== b[key]).map((key) => ({ what: key, from: a[key], to: b[key] }))
}

/** Log the differences between two versions of a plant as change entries. A field whose latest entry already
 * records the same new value is not logged again (a service record logs its own change, with its reason). */
export function logPlantChange(book: RecordBook, before: Plant, after: Plant, who: string, at: string, why = ''): RecordBook {
  const latest = new Map<string, string | undefined>()
  for (const change of book.changes) latest.set(change.what, change.to)
  const diff = plantDiff(before, after).filter((d) => !latest.has(d.what) || latest.get(d.what) !== d.to)
  if (!diff.length) return book
  const entries = diff.map((d) => ({ id: newId('C', at), at, who, why, ...d }))
  return { ...book, changes: capped([...book.changes, ...entries]) }
}

export function setWhy(book: RecordBook, id: string, why: string): RecordBook {
  return { ...book, changes: book.changes.map((entry) => (entry.id === id ? { ...entry, why } : entry)) }
}

/** The unit an alarm points at, as a record address; a cell alarm keeps its cell. */
export function alarmUnit(alarm: Alarm) {
  const place = alarmPlace(alarm)
  if (!place) return `B${alarm.at.block}`
  const address = unitAddress(place)
  return place.kind === 'module' && alarm.at.cell !== undefined ? `${address}-C${alarm.at.cell}` : address
}

/** Alarms now against the open events: a new alarm opens an event, one that is gone clears its event. */
export function syncEvents(book: RecordBook, alarms: readonly Alarm[], at: string, simClock?: string): RecordBook {
  const open = new Map(book.events.filter((event) => !event.clearedAt).map((event) => [event.alarmId, event]))
  const now = new Set(alarms.map((alarm) => alarm.id))
  let changed = false
  const events = book.events.map((event) => {
    if (event.clearedAt || now.has(event.alarmId)) return event
    changed = true
    return { ...event, clearedAt: at }
  })
  for (const alarm of alarms) {
    if (open.has(alarm.id)) continue
    changed = true
    events.push({
      id: newId('E', at), alarmId: alarm.id, kind: alarm.kind, level: alarm.level, unit: alarmUnit(alarm),
      value: alarm.value, valueUnit: alarm.unit, raisedAt: at, ...(simClock ? { simClock } : {}),
    })
  }
  return changed ? { ...book, events: capped(events) } : book
}

export function acknowledge(book: RecordBook, id: string, by: string, at: string, note?: string): RecordBook {
  return { ...book, events: book.events.map((event) => (event.id === id && !event.ack ? { ...event, ack: { by, at, ...(note ? { note } : {}) } } : event)) }
}

/** Events still raised and not yet acknowledged first, then the newest. */
export function eventOrder(events: readonly EventEntry[]) {
  const rank = (event: EventEntry) => (!event.clearedAt && !event.ack ? 0 : !event.clearedAt ? 1 : 2)
  return [...events].sort((a, b) => rank(a) - rank(b) || b.raisedAt.localeCompare(a.raisedAt))
}

/**
 * A service visit on one unit. A replacement also gives the plant the fitted unit's identity (an override in the
 * equipment layer's production record) and logs that change.
 */
export function addService(book: RecordBook, plant: Plant, place: UnitPlace, entry: Omit<ServiceEntry, 'id' | 'unit' | 'removed'>) {
  const unit = unitAddress(place)
  const removed = entry.kind === 'replacement' ? stripMade(identityOf(plant, place)) : undefined
  const service: ServiceEntry = { ...entry, id: newId('S', entry.at), unit, ...(removed ? { removed } : {}) }
  let next: RecordBook = { ...book, service: capped([...book.service, service]) }
  let nextPlant = plant
  if (entry.kind === 'replacement' && entry.fitted && Object.values(entry.fitted).some(Boolean)) {
    const production = plant.production
    if (production) {
      const fitted = Object.fromEntries(Object.entries(entry.fitted).filter(([, v]) => v)) as Partial<UnitIdentity>
      nextPlant = { ...plant, production: { ...production, overrides: { ...production.overrides, [unit]: { ...production.overrides[unit], ...fitted } } } }
      next = logPlantChange(next, plant, nextPlant, entry.who, entry.at, entry.note || entry.kind)
      next = { ...next, changes: next.changes.map((change) => (change.what.startsWith(`production.overrides.${unit}`) ? { ...change, unit } : change)) }
    }
  }
  return { book: next, plant: nextPlant }
}
const stripMade = ({ serial, batch, revision }: UnitIdentity): UnitIdentity => ({ serial, batch, revision })

/** The service history of one unit, newest first. */
export const historyOf = (book: RecordBook, unit: string) => book.service.filter((entry) => entry.unit === unit).sort((a, b) => b.at.localeCompare(a.at))
