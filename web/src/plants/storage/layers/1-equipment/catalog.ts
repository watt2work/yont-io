// Layer 1 · Equipment. Generic product models: typical values for each class of equipment, with no maker or
// product name. A plant picks one model per role and may overwrite any value with the figures of its own datasheet.

export type Chemistry = 'LFP' | 'NMC' | 'LTO'
export type CellFormat = 'prismatic' | 'pouch' | 'cylindrical'

export type CellModel = {
  id: string
  label: string
  chemistry: Chemistry
  format: CellFormat
  capacityAh: number
  nominalV: number
  minV: number
  maxV: number
  /** Window the battery management system keeps the cell in during operation. */
  useMinV: number
  useMaxV: number
  /** Width × height × thickness in millimetres. */
  sizeMm: [number, number, number]
  massKg: number
  /** Rated cycles to 70 % of the starting capacity, at the rated C-rate and 25 °C. */
  cycles: number
  /** Highest continuous charge or discharge rate, in C. */
  maxC: number
  /** Direct-current internal resistance at 25 °C and half charge, over a 10 s pulse, in milliohms. Optional: older saved plants lack it. */
  dcirMOhm?: number
  /** Specific heat of the cell, J/(kg·K). Optional, as above. */
  heatJkgK?: number
}

export type ModuleModel = { id: string; label: string; series: number; parallel: number; cooling: 'air' | 'liquid' }
export type RackModel = { id: string; label: string; modules: number }

export type PcsModel = {
  id: string
  label: string
  ratedKVA: number
  dcMinV: number
  dcMaxV: number
  acV: number
  /** Peak conversion efficiency, %. */
  peakEff: number
  /**
   * Central: one large cabinet per block. String: several small converters on a steel frame over a DC combiner box.
   * Integrated: a small converter built into the battery cabinet itself. Optional: older saved plants lack it and are central.
   */
  kind?: 'central' | 'string' | 'integrated'
  /** String converters per block. */
  units?: number
}

export type TransformerModel = {
  id: string
  label: string
  kind: 'oil' | 'dry'
  cooling: 'ONAN' | 'ONAF' | 'AN' | 'AF'
  ratedKVA: number
  hvKV: number
  lvKV: number
  vector: string
  /** Short-circuit impedance, %. */
  impedance: number
  noLoadKW: number
  loadLossKW: number
}

export const CELLS: CellModel[] = [
  { id: 'lfp-314', label: 'LFP 314 Ah prizmatik', chemistry: 'LFP', format: 'prismatic', capacityAh: 314, nominalV: 3.2, minV: 2.5, maxV: 3.65, useMinV: 2.8, useMaxV: 3.6,
    sizeMm: [174, 207, 72], massKg: 5.6, cycles: 8000, maxC: 0.5, dcirMOhm: 0.35, heatJkgK: 1000 },
  { id: 'lfp-280', label: 'LFP 280 Ah prizmatik', chemistry: 'LFP', format: 'prismatic', capacityAh: 280, nominalV: 3.2, minV: 2.5, maxV: 3.65, useMinV: 2.8, useMaxV: 3.6,
    sizeMm: [174, 207, 72], massKg: 5.4, cycles: 6000, maxC: 1, dcirMOhm: 0.4, heatJkgK: 1000 },
  { id: 'nmc-94', label: 'NMC 94 Ah prizmatik', chemistry: 'NMC', format: 'prismatic', capacityAh: 94, nominalV: 3.68, minV: 2.7, maxV: 4.2, useMinV: 3, useMaxV: 4.15,
    sizeMm: [173, 125, 45], massKg: 2.1, cycles: 4000, maxC: 2, dcirMOhm: 0.9, heatJkgK: 1050 },
]

/**
 * How each chemistry behaves, for the equivalent-circuit model in the calculations layer. Typical, published-range
 * values for the class, not one product: a plant's own test data should replace them.
 */
export type ChemistryBehaviour = {
  /** Open-circuit voltage against state of charge: [SOC %, V], rising. 100 % is where a slow charge reaches the upper cutoff. */
  ocv: [number, number][]
  /** Share of the 10 s DC resistance that is ohmic (R0); the rest splits between a fast and a slow RC pair. */
  ohmicShare: number
  fastShare: number
  /** Time constants of the fast and slow RC pairs, seconds. */
  fastTauS: number
  slowTauS: number
  /** Arrhenius activation energy of the resistance, J/mol: higher means resistance climbs faster in the cold. */
  activationJmol: number
  /** Entropic coefficient dOCV/dT, mV/K; sets the reversible heat. */
  entropicMVK: number
  /** Coulombic efficiency on charge. */
  coulombic: number
  /** Calendar ageing: capacity lost in the first year at 25 °C and half charge, %; it grows with the square root of time. */
  calendarPct: number
  /** Arrhenius activation energy of calendar ageing, J/mol: about 50 kJ/mol doubles the rate every 10 K. */
  calendarJmol: number
  /** How much a high average charge speeds calendar ageing: factor 1 + slope × (SOC − 50) / 50. */
  calendarSocSlope: number
  /** Activation energy of cycle ageing above 25 °C, J/mol. */
  cycleJmol: number
  /** Resistance growth per unit of capacity lost: 2 means +60 % resistance at 70 % capacity. */
  resistanceGrowth: number
}

export const CHEMISTRY: Record<Chemistry, ChemistryBehaviour> = {
  LFP: {
    ocv: [[0, 2.5], [2, 2.9], [5, 3.1], [10, 3.2], [20, 3.25], [30, 3.27], [40, 3.285], [50, 3.295], [60, 3.305], [70, 3.325],
      [80, 3.33], [90, 3.335], [95, 3.36], [98, 3.4], [99, 3.45], [100, 3.6]],
    ohmicShare: 0.55, fastShare: 0.25, fastTauS: 15, slowTauS: 600, activationJmol: 25000, entropicMVK: -0.03, coulombic: 0.999,
    calendarPct: 1.8, calendarJmol: 50000, calendarSocSlope: 0.6, cycleJmol: 30000, resistanceGrowth: 2,
  },
  NMC: {
    ocv: [[0, 3], [3, 3.35], [5, 3.45], [10, 3.52], [20, 3.58], [30, 3.62], [40, 3.66], [50, 3.71], [60, 3.78], [70, 3.86],
      [80, 3.94], [90, 4.04], [95, 4.1], [100, 4.18]],
    ohmicShare: 0.5, fastShare: 0.3, fastTauS: 10, slowTauS: 400, activationJmol: 30000, entropicMVK: -0.05, coulombic: 0.998,
    calendarPct: 2.5, calendarJmol: 55000, calendarSocSlope: 1, cycleJmol: 32000, resistanceGrowth: 2.5,
  },
  LTO: {
    ocv: [[0, 1.8], [5, 2.1], [10, 2.18], [20, 2.24], [50, 2.32], [80, 2.4], [90, 2.47], [95, 2.55], [100, 2.7]],
    ohmicShare: 0.6, fastShare: 0.25, fastTauS: 8, slowTauS: 300, activationJmol: 20000, entropicMVK: 0, coulombic: 0.9995,
    calendarPct: 0.8, calendarJmol: 40000, calendarSocSlope: 0.3, cycleJmol: 25000, resistanceGrowth: 1.5,
  },
}

/** Heat each cooling kind removes per kelvin of difference, per kilogram of cell, and the temperature it holds. */
export const COOLING: Record<'air' | 'liquid', { wKkg: number; setC: number }> = {
  liquid: { wKkg: 0.55, setC: 22 },
  air: { wKkg: 0.22, setC: 25 },
}

/** Fallbacks for cells saved before the behaviour fields existed: typical values by chemistry and size. */
export function cellBehaviour(cell: CellModel) {
  const chem = CHEMISTRY[cell.chemistry]
  // Resistance falls roughly with capacity: about 110 mΩ·Ah for LFP, 85 for NMC, 60 for LTO.
  const scale = { LFP: 110, NMC: 85, LTO: 60 }[cell.chemistry]
  const dcirMOhm = cell.dcirMOhm && cell.dcirMOhm > 0 ? cell.dcirMOhm : scale / Math.max(1, cell.capacityAh)
  const heatJkgK = cell.heatJkgK && cell.heatJkgK > 0 ? cell.heatJkgK : 1000
  return { ...chem, dcirMOhm, heatJkgK }
}
export type CellBehaviour = ReturnType<typeof cellBehaviour>

export const MODULES: ModuleModel[] = [
  { id: '1p52s-liquid', label: '1P52S sıvı soğutmalı', series: 52, parallel: 1, cooling: 'liquid' },
  { id: '1p48s-air', label: '1P48S hava soğutmalı', series: 48, parallel: 1, cooling: 'air' },
  { id: '1p24s-air', label: '1P24S hava soğutmalı', series: 24, parallel: 1, cooling: 'air' },
  { id: '1p48s-liquid', label: '1P48S sıvı soğutmalı (kabin)', series: 48, parallel: 1, cooling: 'liquid' },
]

export const RACKS: RackModel[] = [
  { id: 'rack-8', label: '8 modüllü raf', modules: 8 },
  { id: 'rack-10', label: '10 modüllü raf', modules: 10 },
  { id: 'cabinet-5', label: '5 modüllü kabin dizisi', modules: 5 },
]

export const PCS_MODELS: PcsModel[] = [
  { id: 'pcs-2500', label: '2,5 MVA merkezi PCS', ratedKVA: 2500, dcMinV: 1000, dcMaxV: 1500, acV: 690, peakEff: 98.8 },
  { id: 'pcs-1250', label: '1,25 MVA merkezi PCS', ratedKVA: 1250, dcMinV: 950, dcMaxV: 1500, acV: 690, peakEff: 98.6 },
  { id: 'pcs-3450', label: '3,45 MVA merkezi PCS', ratedKVA: 3450, dcMinV: 1050, dcMaxV: 1500, acV: 800, peakEff: 98.9 },
  { id: 'cab-100', label: '100 kVA kabin içi PCS', ratedKVA: 100, dcMinV: 600, dcMaxV: 900, acV: 400, peakEff: 98.2, kind: 'integrated' },
  { id: 'string-1250', label: '1,25 MVA string PCS (5 × 250 kVA)', ratedKVA: 1250, dcMinV: 900, dcMaxV: 1500, acV: 690, peakEff: 98.9, kind: 'string', units: 5 },
]
export const isStringPcs = (pcs: PcsModel) => pcs.kind === 'string'
/** String converters per block, at least one. */
export const stringUnits = (pcs: PcsModel) => Math.max(1, Math.round(pcs.units ?? 1))

export const TRANSFORMERS: TransformerModel[] = [
  { id: 'oil-onan-12500', label: 'Yağlı ONAN 12,5 MVA', kind: 'oil', cooling: 'ONAN', ratedKVA: 12500, hvKV: 34.5, lvKV: 0.69, vector: 'Dy11',
    impedance: 8, noLoadKW: 9.5, loadLossKW: 85 },
  { id: 'oil-onan-6300', label: 'Yağlı ONAN 6,3 MVA', kind: 'oil', cooling: 'ONAN', ratedKVA: 6300, hvKV: 34.5, lvKV: 0.69, vector: 'Dy11',
    impedance: 7, noLoadKW: 5.6, loadLossKW: 48 },
  { id: 'oil-onan-3150', label: 'Yağlı ONAN 3,15 MVA', kind: 'oil', cooling: 'ONAN', ratedKVA: 3150, hvKV: 34.5, lvKV: 0.69, vector: 'Dy11',
    impedance: 6.25, noLoadKW: 3.2, loadLossKW: 28 },
  { id: 'dry-an-1600', label: 'Kuru tip AN 1,6 MVA, 0,4 kV (tesisin mevcut trafosu)', kind: 'dry', cooling: 'AN', ratedKVA: 1600, hvKV: 34.5, lvKV: 0.4, vector: 'Dyn11',
    impedance: 6, noLoadKW: 3.4, loadLossKW: 17 },
  { id: 'dry-an-2500', label: 'Kuru tip AN 2,5 MVA', kind: 'dry', cooling: 'AN', ratedKVA: 2500, hvKV: 34.5, lvKV: 0.69, vector: 'Dyn11',
    impedance: 6, noLoadKW: 4.8, loadLossKW: 24 },
]

export function byId<T extends { id: string }>(list: T[], id: string): T {
  const found = list.find((item) => item.id === id)
  if (!found) throw new Error(`unknown model: ${id}`)
  return structuredClone(found)
}
