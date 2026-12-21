import { BOS_ROLES, identityOf, type Plant, type UnitIdentity, type UnitPlace, unitAddress, unitPlaces } from '../1-equipment'
import type { RecordBook, ServiceEntry } from './records'

// Layer 6 · Records. The plant's bill of materials as designed set against the one in service. The design BOM is what
// the production record puts in each place: batches in installation order, a revision per batch or role. The service
// BOM is what stands there now: the same, with every unit fitted in service in place of the one it replaced. Units that
// differ are listed with the service visit that changed them.

export type BomKind = UnitPlace['kind']
export const BOM_KINDS: BomKind[] = ['module', 'rack', ...BOS_ROLES]
/** One batch and revision of a kind: how many units the design had of it, and how many stand in service. */
export type BomLine = { batch: string; revision: string; design: number; service: number }
export type BomGroup = { kind: BomKind; units: number; lines: BomLine[]; changed: number }
export type BomChange = {
  address: string
  kind: BomKind
  design: UnitIdentity
  service: UnitIdentity
  /** The newest replacement on the unit, when the records hold one. */
  visit?: Pick<ServiceEntry, 'at' | 'who' | 'note'>
}
export type BomComparison = { groups: BomGroup[]; changes: BomChange[]; units: number; changed: number }

const strip = ({ serial, batch, revision }: UnitIdentity): UnitIdentity => ({ serial, batch, revision })

export function bomCompare(plant: Plant, book: RecordBook): BomComparison {
  // The design is the production record with no unit set by hand.
  const designed: Plant = plant.production ? { ...plant, production: { ...plant.production, overrides: {} } } : plant
  const replacements = new Map<string, ServiceEntry>()
  for (const entry of book.service) {
    if (entry.kind !== 'replacement') continue
    const last = replacements.get(entry.unit)
    if (!last || entry.at > last.at) replacements.set(entry.unit, entry)
  }
  const groups: BomGroup[] = [], changes: BomChange[] = []
  for (const kind of BOM_KINDS) {
    const lines = new Map<string, BomLine>()
    const line = (id: UnitIdentity) => {
      const key = `${id.batch}|${id.revision}`
      let found = lines.get(key)
      if (!found) { found = { batch: id.batch, revision: id.revision, design: 0, service: 0 }; lines.set(key, found) }
      return found
    }
    const places = unitPlaces(plant, kind)
    let changed = 0
    for (const place of places) {
      const design = strip(identityOf(designed, place)), service = strip(identityOf(plant, place))
      line(design).design++
      line(service).service++
      if (design.serial === service.serial && design.batch === service.batch && design.revision === service.revision) continue
      changed++
      const address = unitAddress(place), visit = replacements.get(address)
      changes.push({ address, kind, design, service, ...(visit ? { visit: { at: visit.at, who: visit.who, note: visit.note } } : {}) })
    }
    const sorted = [...lines.values()].sort((a, b) => a.batch.localeCompare(b.batch) || a.revision.localeCompare(b.revision))
    groups.push({ kind, units: places.length, lines: sorted, changed })
  }
  changes.sort((a, b) => (b.visit?.at ?? '').localeCompare(a.visit?.at ?? '') || a.address.localeCompare(b.address))
  return { groups, changes, units: groups.reduce((sum, group) => sum + group.units, 0), changed: changes.length }
}
