import { AUX_MODELS, DISTRIBUTION_MODELS, FIRE_MODELS, HVAC_MODELS, SCADA_MODELS } from './bos'
import { byId, CELLS, MODULES, PCS_MODELS, RACKS, TRANSFORMERS } from './catalog'
import { type Plant, representativePlant } from './plant'
import { representativeProduction } from './production'

// Layer 1 · Equipment. Plant templates: equipment sets that have already been built and run, so a new plant starts
// from something that works and every departure from it is a conscious, visible choice. Generic: classes of plant,
// not anyone's project. "proven" means the set is in service in the field; "pilot" means it is new and still watched.

export type TemplateStatus = 'proven' | 'pilot'
export type PlantTemplate = {
  id: string
  /** Turkish name and one-line use, translated on screen. */
  label: string
  use: string
  status: TemplateStatus
  make: () => Plant
}

const base = (name: string, template: string): Plant => ({ ...representativePlant(), name, template, datasheets: {}, production: representativeProduction() })

export const TEMPLATES: PlantTemplate[] = [
  {
    id: 'liquid-20ft-2h', label: '20 ft sıvı soğutmalı, 2 saat', use: 'Enerji kaydırma ve kapasite piyasası için genel amaçlı', status: 'proven',
    make: () => ({ ...base('20 ft sıvı soğutmalı, 2 saat', 'liquid-20ft-2h') }),
  },
  {
    id: 'liquid-20ft-4h', label: '20 ft sıvı soğutmalı, 4 saat', use: 'Uzun süreli enerji kaydırma; aynı blok, yarı güçte PCS', status: 'proven',
    make: () => ({
      ...base('20 ft sıvı soğutmalı, 4 saat', 'liquid-20ft-4h'),
      blocks: 8, blocksPerTransformer: 4,
      pcs: byId(PCS_MODELS, 'pcs-1250'),
      transformer: byId(TRANSFORMERS, 'oil-onan-6300'),
      hvac: byId(HVAC_MODELS, 'chiller-45'),
      aux: byId(AUX_MODELS, 'aux-400'),
    }),
  },
  {
    id: 'utility-200', label: '200 MW / 400 MWh şebeke ölçekli saha', status: 'proven',
    use: 'Enerji arbitrajı, kapasite ve frekans hizmetleri: 80 adet 20 ft blok, her iki blok bir MV skid, 154 kV trafo merkezinden iletim şebekesine',
    make: () => ({ ...base('200 MW / 400 MWh şebeke ölçekli saha', 'utility-200'), blocks: 80, blocksPerTransformer: 2, aux: byId(AUX_MODELS, 'aux-2500') }),
  },
  {
    id: 'air-20ft-ci', label: '20 ft hava soğutmalı, ticari-sanayi', use: 'Ticari-sanayi tesisi: tepe kırpma ve öz tüketim; string PCS, beton köşkte kuru trafo', status: 'proven',
    make: () => ({
      ...base('20 ft hava soğutmalı, ticari-sanayi', 'air-20ft-ci'),
      blocks: 6, racksPerBlock: 6, blocksPerTransformer: 2,
      cell: byId(CELLS, 'lfp-280'),
      module: byId(MODULES, '1p48s-air'),
      rack: byId(RACKS, 'rack-8'),
      pcs: byId(PCS_MODELS, 'string-1250'),
      transformer: byId(TRANSFORMERS, 'dry-an-2500'),
      hvac: byId(HVAC_MODELS, 'air-20'),
      fire: byId(FIRE_MODELS, 'water-mist'),
      scada: byId(SCADA_MODELS, 'modbus'),
      aux: byId(AUX_MODELS, 'aux-400'),
      distribution: byId(DISTRIBUTION_MODELS, 'dist-160'),
    }),
  },
  {
    id: 'cabinet-215', label: '215 kWh dış mekân kabini, ticari-sanayi', use: 'Fabrika ve ticari bina: peak shaving, öz tüketim ve yedek güç; PCS ve soğutma kabinin içinde, tesisin AG panosuna bağlanır',
    status: 'proven',
    make: () => ({
      ...base('215 kWh dış mekân kabini, ticari-sanayi', 'cabinet-215'),
      enclosure: 'cabinet', blocks: 1, racksPerBlock: 1, blocksPerTransformer: 1,
      cell: byId(CELLS, 'lfp-280'),
      module: byId(MODULES, '1p48s-liquid'),
      rack: byId(RACKS, 'cabinet-5'),
      pcs: byId(PCS_MODELS, 'cab-100'),
      transformer: byId(TRANSFORMERS, 'dry-an-1600'),
      hvac: byId(HVAC_MODELS, 'chiller-8'),
      fire: { ...byId(FIRE_MODELS, 'aerosol-gas'), label: 'Kabin içi aerosol söndürme, gaz + duman + ısı algılama', ventPanels: 1 },
      scada: byId(SCADA_MODELS, 'modbus'),
      aux: byId(AUX_MODELS, 'aux-cab'),
      distribution: byId(DISTRIBUTION_MODELS, 'dist-32'),
    }),
  },
  {
    id: 'liquid-40ft-hp', label: '40 ft sıvı soğutmalı, yüksek güç', use: 'Frekans hizmetleri ve kısa süreli kaydırma: blok başına yüksek güç', status: 'pilot',
    make: () => {
      const transformer = byId(TRANSFORMERS, 'oil-onan-12500')
      return {
        ...base('40 ft sıvı soğutmalı, yüksek güç', 'liquid-40ft-hp'),
        enclosure: '40ft', blocks: 4, racksPerBlock: 16, blocksPerTransformer: 2,
        cell: byId(CELLS, 'lfp-280'),
        pcs: byId(PCS_MODELS, 'pcs-3450'),
        transformer: { ...transformer, label: 'Yağlı ONAN 12,5 MVA, 0,8 kV', lvKV: 0.8 },
        hvac: { ...byId(HVAC_MODELS, 'chiller-60'), label: '2 × 60 kW sıvı soğutma ünitesi (chiller)', coolingKW: 120, heatingKW: 16 },
        fire: { ...byId(FIRE_MODELS, 'aerosol-gas'), ventPanels: 4 },
        aux: byId(AUX_MODELS, 'aux-630'),
      }
    },
  },
]

export const templateById = (id: string | undefined) => TEMPLATES.find((template) => template.id === id)

/** Plant fields compared with the template: counts and every value of every chosen model. */
const ROLES = ['cell', 'module', 'rack', 'pcs', 'transformer', 'hvac', 'fire', 'scada', 'aux', 'distribution'] as const
const COUNTS = ['blocks', 'racksPerBlock', 'blocksPerTransformer', 'enclosure'] as const

export type Deviation = { what: string; template: string; plant: string }
/** How a plant has moved away from the template it started from. Name, datasheet links and production are not design. */
export function templateDeviations(plant: Plant, template: Plant): Deviation[] {
  const out: Deviation[] = []
  const show = (value: unknown) => (value === undefined ? '—' : Array.isArray(value) ? value.join(' × ') : String(value))
  for (const key of COUNTS) {
    if (plant[key] !== template[key]) out.push({ what: key, template: show(template[key]), plant: show(plant[key]) })
  }
  for (const role of ROLES) {
    const a = template[role] as unknown as Record<string, unknown>
    const b = plant[role] as unknown as Record<string, unknown>
    for (const key of [...new Set([...Object.keys(a), ...Object.keys(b)])]) {
      if (key === 'id') continue
      if (show(a[key]) !== show(b[key])) out.push({ what: `${role}.${key}`, template: show(a[key]), plant: show(b[key]) })
    }
  }
  return out
}
