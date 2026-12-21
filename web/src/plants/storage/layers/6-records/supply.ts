import { identityOf, parseUnitAddress, type Plant, type UnitPlace, unitAddress, unitPlaces } from '../1-equipment'
import type { RecordBook } from './records'
import { faultsOf } from './rootcause'

// Layer 6 · Records. Supply risks: a finding about a supplier (a quality notice, a late delivery, a part going out of
// production, a rule change) entered by hand, tied to a kind of unit and, when it names them, a batch and a revision.
// The record shows which units of the plant it covers and how much trouble those units already had. No agent looks
// for findings here; people enter them, and close them when they are settled.

export type RiskKind = 'quality' | 'delivery' | 'obsolescence' | 'regulation' | 'other'
export const RISK_KINDS: RiskKind[] = ['quality', 'delivery', 'obsolescence', 'regulation', 'other']
export type RiskLevel = 'low' | 'medium' | 'high'
export const RISK_LEVELS: RiskLevel[] = ['low', 'medium', 'high']

export type SupplyRisk = {
  id: string
  at: string
  who: string
  supplier: string
  kind: RiskKind
  level: RiskLevel
  /** The kind of unit it is about. */
  family: UnitPlace['kind']
  /** The batch it names; null when it is about every batch. */
  batch: string | null
  /** The revision it names; null when it is about every revision. */
  revision: string | null
  note: string
  /** Where the finding comes from: a notice number or an http(s) link. */
  source?: string
  closed?: { by: string; at: string; note?: string }
}

let counter = 0
export function addRisk(book: RecordBook, entry: Omit<SupplyRisk, 'id'>): RecordBook {
  const risk: SupplyRisk = { ...entry, id: `T-${entry.at.replace(/\D/g, '').slice(0, 14)}-${(counter++).toString(36)}` }
  return { ...book, risks: [...(book.risks ?? []), risk] }
}

export function closeRisk(book: RecordBook, id: string, by: string, at: string, note?: string): RecordBook {
  return {
    ...book,
    risks: (book.risks ?? []).map((risk) => (risk.id === id && !risk.closed ? { ...risk, closed: { by, at, ...(note ? { note } : {}) } } : risk)),
  }
}

const covers = (plant: Plant, risk: Pick<SupplyRisk, 'family' | 'batch' | 'revision'>, place: UnitPlace) => {
  if (place.kind !== risk.family) return false
  const id = identityOf(plant, place)
  return (risk.batch === null || id.batch === risk.batch) && (risk.revision === null || id.revision === risk.revision)
}

/** Addresses of the units a risk covers in the plant as it stands now (a replaced unit counts with its own identity). */
export const riskUnits = (plant: Plant, risk: Pick<SupplyRisk, 'family' | 'batch' | 'revision'>) =>
  unitPlaces(plant, risk.family).filter((place) => covers(plant, risk, place)).map(unitAddress)

export type RiskImpact = { units: string[]; blocks: number[]; faults: number; critical: number }

/** The units a risk covers, the blocks they stand in, and the faults the records already hold on them. */
export function riskImpact(plant: Plant, book: RecordBook, risk: Pick<SupplyRisk, 'family' | 'batch' | 'revision'>): RiskImpact {
  const units = riskUnits(plant, risk)
  const set = new Set(units)
  const blocks = [...new Set(units.map((unit) => parseUnitAddress(unit)?.block ?? 0))].filter(Boolean).sort((a, b) => a - b)
  let faults = 0, critical = 0
  for (const fault of faultsOf(book)) {
    const place = parseUnitAddress(fault.unit)
    if (!place || !set.has(unitAddress(place))) continue
    faults++
    if (fault.critical) critical++
  }
  return { units, blocks, faults, critical }
}

/** Open risks that cover a unit, highest level first. */
export function risksForUnit(plant: Plant, book: RecordBook, address: string) {
  const place = parseUnitAddress(address)
  if (!place) return []
  const rank = { high: 0, medium: 1, low: 2 }
  return (book.risks ?? []).filter((risk) => !risk.closed && covers(plant, risk, place)).sort((a, b) => rank[a.level] - rank[b.level])
}

/** Open risks first, then the highest level, then the newest. */
export function riskOrder(risks: readonly SupplyRisk[]) {
  const rank = { high: 0, medium: 1, low: 2 }
  return [...risks].sort((a, b) => Number(!!a.closed) - Number(!!b.closed) || rank[a.level] - rank[b.level] || b.at.localeCompare(a.at))
}
