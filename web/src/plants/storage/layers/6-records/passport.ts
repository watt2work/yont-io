import { type Plant, ratings, representativeProduction } from '../1-equipment'
import type { PassportEvent, UsageData } from '../3-calc'
import type { EventEntry, RecordBook } from './records'

// Layer 6 · Records. A battery passport document put together from the layers: what the battery is (equipment),
// where its parts came from (production batches and revisions, replaced units), how it has been used (layer 3) and
// what happened to it (negative events and service). A plain JSON file; it is not an official passport format, and the
// field grouping must be checked against the current consolidated text of Regulation (EU) 2023/1542.

export const PASSPORT_SCHEMA = 'bess-twin.passport/0.1'

/** Events the passport counts as negative: critical alarms, and fire or loss of cooling of any level. */
const isNegative = (event: EventEntry) => event.level === 'critical' || event.kind === 'fire' || event.kind === 'hvac-fail'
export function passportEvents(book: RecordBook): PassportEvent[] {
  return book.events
    .filter(isNegative)
    .map((event) => ({ at: event.raisedAt, kind: event.kind, level: event.level }))
}

export function passportDocument(plant: Plant, usage: UsageData, book: RecordBook, generatedAt: string) {
  const r = ratings(plant)
  const production = plant.production ?? representativeProduction()
  return {
    schema: PASSPORT_SCHEMA,
    generatedAt,
    notice: {
      tr: 'Temsili bir ikizden üretilmiştir; resmî pasaport biçimi değildir. Alan grupları AB 2023/1542 Ek XIII madde 4 ve Ek VII okumasına göredir; güncel konsolide metinle doğrulanmalıdır.',
      en: 'Produced by a representative twin; not an official passport format. Field groups follow a reading of Regulation (EU) 2023/1542 Annex XIII point 4 and Annex VII; check against the current consolidated text.',
    },
    battery: {
      name: plant.name,
      category: 'industrial (stationary energy storage)',
      chemistry: plant.cell.chemistry,
      cellModel: plant.cell.label,
      cellCapacityAh: plant.cell.capacityAh,
      cellNominalV: plant.cell.nominalV,
      ratedEnergyMWh: r.plantMWh,
      ratedPowerMW: r.plantMW,
      ratedCycles: plant.cell.cycles,
      blocks: plant.blocks,
      racks: plant.blocks * plant.racksPerBlock,
      modules: plant.blocks * plant.racksPerBlock * plant.rack.modules,
      cells: r.cells,
    },
    production: {
      moduleBatches: production.moduleBatches,
      rackBatches: production.rackBatches,
      balanceOfSystem: production.bos,
      unitsReplaced: production.overrides,
    },
    usage,
    negativeEvents: book.events
      .filter(isNegative)
      .map(({ raisedAt, clearedAt, kind, level, unit, ack }) => ({ raisedAt, clearedAt: clearedAt ?? null, kind, level, unit, acknowledged: ack ?? null })),
    service: book.service.map(({ at, unit, kind, note, removed, fitted }) => ({ at, unit, kind, note, removed: removed ?? null, fitted: fitted ?? null })),
    changeLog: { entries: book.changes.length, last: book.changes.at(-1)?.at ?? null },
  }
}
export type PassportDocument = ReturnType<typeof passportDocument>

/** File name for a passport export: plant name and date, safe for any file system. */
export const passportFileName = (plant: Plant, generatedAt: string) =>
  `pasaport-${plant.name.toLocaleLowerCase('tr').replace(/ı/g, 'i').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^\w]+/g, '-').replace(/^-|-$/g, '') || 'tesis'}-${generatedAt.slice(0, 10)}.json`
