import type { Plant } from './plant'

// Layer 1 · Equipment. Which production batch and design revision each unit came from, and its serial number.
// Modules and racks fill their batches in installation order (block 1 first), as they usually arrive on site;
// each balance-of-system role has its own revision. A unit replaced in service gets its own identity on top.
// Serial numbers here are generated from the unit's place; a plant enters its real ones as overrides.

export type UnitIdentity = { serial: string; batch: string; revision: string }

export type Batch = {
  id: string
  revision: string
  /** Share of the units of this kind that came from the batch, 0–1. Shares add up to 1. */
  share: number
  /** Month the batch was made, YYYY-MM. */
  made: string
}

export type BosRole = 'pcs' | 'hvac' | 'fire' | 'scada' | 'aux' | 'distribution'
export const BOS_ROLES: BosRole[] = ['pcs', 'hvac', 'fire', 'scada', 'aux', 'distribution']

export type Production = {
  moduleBatches: Batch[]
  rackBatches: Batch[]
  bos: Record<BosRole, { revision: string; made: string }>
  /** Identities set by hand, by unit address (see `unitAddress`); a replaced unit lands here. */
  overrides: Record<string, Partial<UnitIdentity>>
}

export function representativeProduction(): Production {
  return {
    moduleBatches: [
      { id: 'MB-01', revision: 'A', share: 0.4, made: '2025-03' },
      { id: 'MB-02', revision: 'A', share: 0.35, made: '2025-04' },
      { id: 'MB-03', revision: 'B', share: 0.25, made: '2025-05' },
    ],
    rackBatches: [
      { id: 'RB-01', revision: 'C', share: 0.5, made: '2025-02' },
      { id: 'RB-02', revision: 'C', share: 0.5, made: '2025-04' },
    ],
    bos: {
      pcs: { revision: 'B', made: '2025-04' }, hvac: { revision: 'A', made: '2025-03' }, fire: { revision: 'A', made: '2025-03' },
      scada: { revision: 'D', made: '2025-05' }, aux: { revision: 'A', made: '2025-01' }, distribution: { revision: 'A', made: '2025-02' },
    },
    overrides: {},
  }
}

/** A unit that carries an identity: a rack or module in a block, or a balance-of-system unit (block 1 for plant-wide). */
export type UnitPlace = { kind: 'rack' | 'module'; block: number; rack: number; module?: number } | { kind: BosRole; block: number }

/** Address of a unit as the records use it: B2-R05-M3 for a module, HVAC-1 for a cooling unit. */
export function unitAddress(place: UnitPlace) {
  if (place.kind === 'rack' || place.kind === 'module') {
    const rack = `B${place.block}-R${String(place.rack).padStart(2, '0')}`
    return place.kind === 'module' ? `${rack}-M${place.module ?? 1}` : rack
  }
  return `${place.kind.toUpperCase()}-${place.block}`
}

/** A unit address read back into a place: B2-R05-M3, B2-R05, HVAC-1. A cell suffix (-C17) is dropped. */
export function parseUnitAddress(address: string): UnitPlace | null {
  const unit = /^B(\d+)-R(\d+)(?:-M(\d+))?(?:-C\d+)?$/.exec(address)
  if (unit) {
    const [, block, rack, module] = unit
    return module ? { kind: 'module', block: +block, rack: +rack, module: +module } : { kind: 'rack', block: +block, rack: +rack }
  }
  const bos = /^([A-Z]+)-(\d+)$/.exec(address)
  const kind = bos?.[1].toLowerCase() as BosRole | undefined
  return bos && kind && BOS_ROLES.includes(kind) ? { kind, block: +bos[2] } : null
}

/** Units of each kind a plant has: racks and modules in every block, one PCS, cooling unit, fire system and board per
 * block, one plant controller and one auxiliary supply. */
export function unitPlaces(plant: Plant, kind: UnitPlace['kind']): UnitPlace[] {
  const out: UnitPlace[] = []
  if (kind === 'rack' || kind === 'module') {
    for (let block = 1; block <= plant.blocks; block++)
      for (let rack = 1; rack <= plant.racksPerBlock; rack++)
        if (kind === 'rack') out.push({ kind, block, rack })
        else for (let module = 1; module <= plant.rack.modules; module++) out.push({ kind, block, rack, module })
    return out
  }
  const count = kind === 'scada' || kind === 'aux' ? 1 : plant.blocks
  for (let block = 1; block <= count; block++) out.push({ kind, block })
  return out
}

/** The batch a unit falls in, by its place in the installation order. */
function batchAt(batches: Batch[], index: number, count: number) {
  if (!batches.length) return { id: '—', revision: '—', share: 1, made: '' }
  const total = batches.reduce((sum, batch) => sum + Math.max(0, batch.share), 0) || 1
  const at = (index + 0.5) / Math.max(1, count)
  let edge = 0
  for (const batch of batches) {
    edge += Math.max(0, batch.share) / total
    if (at < edge) return batch
  }
  return batches[batches.length - 1]
}

const SERIAL_PREFIX: Record<UnitPlace['kind'], string> = {
  rack: 'R', module: 'M', pcs: 'PCS', hvac: 'HV', fire: 'FS', scada: 'SC', aux: 'AX', distribution: 'DB',
}

/** Serial, batch and revision of a unit: generated from its place, unless set by hand. */
export function identityOf(plant: Plant, place: UnitPlace): UnitIdentity & { made: string } {
  const production = plant.production ?? representativeProduction()
  const racks = plant.racksPerBlock
  const modules = plant.rack.modules
  let base: UnitIdentity & { made: string }
  if (place.kind === 'rack' || place.kind === 'module') {
    const rackIndex = (place.block - 1) * racks + (place.rack - 1)
    const index = place.kind === 'module' ? rackIndex * modules + ((place.module ?? 1) - 1) : rackIndex
    const count = place.kind === 'module' ? plant.blocks * racks * modules : plant.blocks * racks
    const batch = batchAt(place.kind === 'module' ? production.moduleBatches : production.rackBatches, index, count)
    base = { serial: `${SERIAL_PREFIX[place.kind]}-${String(index + 1).padStart(5, '0')}`, batch: batch.id, revision: batch.revision, made: batch.made }
  } else {
    const role = production.bos[place.kind] ?? { revision: '—', made: '' }
    base = { serial: `${SERIAL_PREFIX[place.kind]}-${String(place.block).padStart(3, '0')}`, batch: '—', revision: role.revision, made: role.made }
  }
  const own = production.overrides[unitAddress(place)]
  return own ? { ...base, ...own } : base
}

/** How many modules and racks came from each batch. */
export function batchCounts(plant: Plant) {
  const production = plant.production ?? representativeProduction()
  const count = (batches: Batch[], total: number) => {
    const units = new Map(batches.map((batch) => [batch.id, 0]))
    for (let i = 0; i < total; i++) {
      const id = batchAt(batches, i, total).id
      units.set(id, (units.get(id) ?? 0) + 1)
    }
    return batches.map((batch) => ({ ...batch, units: units.get(batch.id) ?? 0 }))
  }
  return {
    modules: count(production.moduleBatches, plant.blocks * plant.racksPerBlock * plant.rack.modules),
    racks: count(production.rackBatches, plant.blocks * plant.racksPerBlock),
  }
}
