import { identityOf, type Plant, type UnitPlace, unitPlaces } from '../1-equipment'
import type { Alarm } from './alarms'

// Layer 3 · Calculations. Problems grouped by where the units came from: the production batch or the design
// revision. One batch with far more of its units in trouble than the others points at the batch (a material, a
// process step, a supplier change), not at the site. The same grouping serves live alarms and the event history.

export type GroupBy = 'batch' | 'revision'
export type Family = UnitPlace['kind']

/** The unit an alarm points at, as a place that carries an identity; a cell alarm points at its module. */
export function alarmPlace(alarm: Alarm): UnitPlace | null {
  const { part, block, rack, module } = alarm.at
  if (part === 'aux') return { kind: 'aux', block: 1 }
  if (part) return { kind: part, block }
  if (rack === undefined) return null
  return module === undefined ? { kind: 'rack', block, rack } : { kind: 'module', block, rack, module }
}

export type IdentityGroup<T> = {
  key: string
  family: Family
  /** Batch id for batch grouping (balance-of-system units have none and group by revision), and the revision. */
  batch: string | null
  revision: string
  items: T[]
  /** Distinct units in trouble, units of the group in the plant, and the share. */
  units: number
  population: number
  share: number
  /** Share against the rest of the same family: 3 means three times as often as the others. Null without others. */
  lift: number | null
  /** At least two units and twice the rate of the rest of the family. */
  concentrated: boolean
  /** Blocks the troubled units stand in. All in one block of a many-block plant points at the site (cooling, a feeder)
   * as much as at the batch: batches fill blocks in installation order, so the two are easily confused. */
  blocks: number[]
  oneBlock: boolean
}

const keyOf = (family: Family, batch: string | null, revision: string) => `${family}:${batch ?? ''}:${revision}`

/** Group items (alarms, events, faults) by the batch or revision of the unit each points at. */
export function groupByIdentity<T>(plant: Plant, items: readonly T[], placeOf: (item: T) => UnitPlace | null, by: GroupBy): IdentityGroup<T>[] {
  const groups = new Map<string, { family: Family; batch: string | null; revision: string; items: T[]; units: Set<string>; blocks: Set<number> }>()
  const label = (family: Family, place: UnitPlace) => {
    const id = identityOf(plant, place)
    const batch = by === 'batch' && id.batch !== '—' ? id.batch : null
    return { batch, revision: id.revision, key: keyOf(family, batch, id.revision) }
  }
  for (const item of items) {
    const place = placeOf(item)
    if (!place) continue
    const { batch, revision, key } = label(place.kind, place)
    const group = groups.get(key) ?? { family: place.kind, batch, revision, items: [], units: new Set<string>(), blocks: new Set<number>() }
    group.items.push(item)
    group.units.add(JSON.stringify(place))
    group.blocks.add(place.block)
    groups.set(key, group)
  }
  // How many units of each group the plant has, counted unit by unit so hand-set identities count too.
  const population = new Map<string, number>()
  const familyTotal = new Map<Family, number>()
  for (const family of new Set([...groups.values()].map((group) => group.family))) {
    for (const place of unitPlaces(plant, family)) {
      const { key } = label(family, place)
      population.set(key, (population.get(key) ?? 0) + 1)
      familyTotal.set(family, (familyTotal.get(family) ?? 0) + 1)
    }
  }
  const familyHit = new Map<Family, number>()
  for (const group of groups.values()) familyHit.set(group.family, (familyHit.get(group.family) ?? 0) + group.units.size)
  return [...groups.entries()].map(([key, group]) => {
    const pop = population.get(key) ?? group.units.size
    const share = pop ? group.units.size / pop : 0
    const restUnits = (familyHit.get(group.family) ?? 0) - group.units.size
    const restPop = (familyTotal.get(group.family) ?? 0) - pop
    const restShare = restPop > 0 ? restUnits / restPop : null
    const lift = restShare === null ? null : restShare > 0 ? share / restShare : share > 0 ? Number.POSITIVE_INFINITY : 1
    return {
      key, family: group.family, batch: group.batch, revision: group.revision, items: group.items,
      units: group.units.size, population: pop, share, lift, concentrated: group.units.size >= 2 && lift !== null && lift >= 2,
      blocks: [...group.blocks].sort((a, b) => a - b), oneBlock: group.units.size >= 2 && group.blocks.size === 1 && plant.blocks > 1,
    }
  }).sort((a, b) => Number(b.concentrated) - Number(a.concentrated) || b.units - a.units || a.key.localeCompare(b.key))
}
