// Layer 1 · Equipment. Generic product models: typical values for each class of equipment, with no maker or
// product name. A plant picks one model per role and may overwrite any value with the figures of its own datasheet.

export type ModuleModel = {
  id: string
  label: string
  /** Peak power at standard test conditions, in watts. */
  wp: number
  lengthM: number
  widthM: number
  /** Open-circuit voltage, maximum-power voltage, short-circuit current and maximum-power current at STC. */
  voc: number
  vmp: number
  isc: number
  imp: number
  /** Temperature coefficients in % per °C (negative for voltage). */
  tempCoeffVoc: number
  tempCoeffVmp: number
  tempCoeffPmax: number
  bifacial: boolean
  /** Highest system voltage the module is rated for. */
  maxSystemV: number
}

/** A string inverter takes the strings straight in: there are no combiner boxes in this model. */
export type InverterModel = {
  id: string
  label: string
  acKW: number
  acKVA: number
  /** Line-to-line AC output voltage. */
  acV: number
  mppts: number
  maxStringsPerMppt: number
  /** MPP tracking window and the highest DC input voltage. */
  mpptMinV: number
  mpptMaxV: number
  maxDcV: number
  /** Highest short-circuit current one MPPT input accepts. */
  maxIscPerMppt: number
  /** Highest ratio of DC modules to AC output the maker allows. */
  maxDcAcRatio: number
}

export type TransformerModel = { id: string; label: string; ratedKVA: number; lvKV: number; hvKV: number; cooling: 'oil' | 'dry' }

/** One-axis tracker with a drive of its own. `trackersPerController` is how many drives one controller serves. */
export type TrackerModel = {
  kind: 'tracker'
  id: string
  label: string
  /** Modules on one tracker, in one row (1P). */
  modules: number
  maxAngleDeg: number
  /** Wind speed at which the trackers go to the safe flat position, in m/s. */
  stowWindMS: number
  trackersPerController: number
}
/** Fixed table, two modules high (2P), facing south. */
export type FixedModel = { kind: 'fixed'; id: string; label: string; modules: number; tiltDeg: number }
export type StructureModel = TrackerModel | FixedModel

export type SensorKind = 'ghi' | 'poa' | 'poaRear' | 'tAmbient' | 'tModule' | 'wind' | 'rain' | 'soiling'
export type WeatherModel = { id: string; label: string; sensors: readonly SensorKind[] }

export const MODULES: readonly ModuleModel[] = [
  {
    id: 'bifacial-600', label: 'Çift yüzlü 600 Wp modül', wp: 600, lengthM: 2.384, widthM: 1.134, voc: 50, vmp: 42, isc: 14.9, imp: 14.3,
    tempCoeffVoc: -0.25, tempCoeffVmp: -0.29, tempCoeffPmax: -0.3, bifacial: true, maxSystemV: 1500,
  },
  {
    id: 'mono-550', label: 'Tek yüzlü 550 Wp modül', wp: 550, lengthM: 2.279, widthM: 1.134, voc: 49.6, vmp: 41.5, isc: 14, imp: 13.25,
    tempCoeffVoc: -0.27, tempCoeffVmp: -0.3, tempCoeffPmax: -0.34, bifacial: false, maxSystemV: 1500,
  },
]

export const INVERTERS: readonly InverterModel[] = [
  {
    id: 'string-250', label: '250 kW string inverter', acKW: 250, acKVA: 250, acV: 800, mppts: 10, maxStringsPerMppt: 2,
    mpptMinV: 600, mpptMaxV: 1300, maxDcV: 1500, maxIscPerMppt: 60, maxDcAcRatio: 1.5,
  },
  {
    id: 'string-320', label: '320 kW string inverter', acKW: 320, acKVA: 320, acV: 800, mppts: 12, maxStringsPerMppt: 2,
    mpptMinV: 600, mpptMaxV: 1300, maxDcV: 1500, maxIscPerMppt: 60, maxDcAcRatio: 1.5,
  },
]

export const TRANSFORMERS: readonly TransformerModel[] = [
  { id: 'oil-3150', label: '3150 kVA yağlı trafo', ratedKVA: 3150, lvKV: 0.8, hvKV: 34.5, cooling: 'oil' },
  { id: 'oil-4000', label: '4000 kVA yağlı trafo', ratedKVA: 4000, lvKV: 0.8, hvKV: 34.5, cooling: 'oil' },
]

export const STRUCTURES: readonly StructureModel[] = [
  { kind: 'tracker', id: 'tracker-1p-52', label: 'Tek eksenli tracker, 52 modül', modules: 52, maxAngleDeg: 55, stowWindMS: 18, trackersPerController: 40 },
  { kind: 'fixed', id: 'fixed-2p-52', label: 'Sabit eğimli tabla, 2×26 modül', modules: 52, tiltDeg: 25 },
]

export const WEATHER_MODELS: readonly WeatherModel[] = [
  { id: 'met-basic', label: 'Temel hava istasyonu', sensors: ['ghi', 'poa', 'tAmbient', 'tModule', 'wind', 'rain'] },
  { id: 'met-full', label: 'Tam hava istasyonu (arka yüz ve kirlenme ölçümlü)', sensors: ['ghi', 'poa', 'poaRear', 'tAmbient', 'tModule', 'wind', 'rain', 'soiling'] },
]

/** A copy of the catalogue entry, so a plant can overwrite values without touching the catalogue. */
export function byId<T extends { id: string }>(list: readonly T[], id: string): T {
  const found = list.find((item) => item.id === id)
  if (!found) throw new Error(`Unknown catalogue id: ${id}`)
  return structuredClone(found)
}
