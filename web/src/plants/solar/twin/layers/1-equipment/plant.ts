import {
  byId, INVERTERS, type InverterModel, MODULES, type ModuleModel, STRUCTURES, type StructureModel, TRANSFORMERS, type TransformerModel,
  WEATHER_MODELS, type WeatherModel,
} from './catalog'

// Layer 1 · Equipment. A plant is a set of chosen models and counts, and every unit in it has one address.
// The strings go straight into string inverters (no combiner boxes); inverters are grouped under MV stations.
//
//   TM01                  MV station 1 (transformer and switchgear)
//   TM01.INV03            its third inverter
//   TM01.INV03.S07        string 7 of that inverter
//   TM01.INV03.TK02       tracker 2 of that inverter (a fixed plant has tables: TB02)
//   TM01.NCU1             tracker controller 1 of the station (trackers only)
//   MET01                 weather station 1
//   PLANT                 the whole plant
export type Role = 'module' | 'inverter' | 'transformer' | 'structure' | 'weather'
export type Mounting = StructureModel['kind']

export type Plant = {
  name: string
  inverters: number
  /** Strings on each inverter. A whole number of structures. */
  stringsPerInverter: number
  /** Modules in series in one string. */
  stringModules: number
  /** Most inverters one MV station carries; the inverters are spread evenly over the stations needed. */
  invertersPerStation: number
  weatherStations: number
  /** Export limit at the grid connection. */
  exportMW: number
  /** Grid connection voltage. */
  poiKV: number
  /** Design temperatures: coldest air and hottest cell temperature the strings must stand. */
  design: { coldC: number; hotCellC: number }
  module: ModuleModel
  inverter: InverterModel
  transformer: TransformerModel
  structure: StructureModel
  weather: WeatherModel
  /** Datasheet address per role. Only the link is kept. */
  datasheets: Partial<Record<Role, string>>
}

/** Ratio of DC modules to AC output a new plant is sized for. */
const DC_AC_TARGET: Record<Mounting, number> = { tracker: 1.25, fixed: 1.15 }
/** One weather station for each started 25 MW of AC capacity (a rule of this project, not a standard). */
export const MW_PER_WEATHER_STATION = 25

export type PlantChoices = { name?: string; inverterId?: string; moduleId?: string; stringModules?: number }

/** A plant for a target AC capacity, sized from the catalogue. The transformer is the smallest one that carries a
 *  station's inverters. A string length the structure cannot hold in whole strings (anything but 13, 26 or 52 for a
 *  52-module structure) gives one string per structure's worth of modules, and the checks flag it. */
export function plantFor(acMW: number, mounting: Mounting, choices: PlantChoices = {}): Plant {
  const inverter = byId(INVERTERS, choices.inverterId ?? 'string-250')
  const module = byId(MODULES, choices.moduleId ?? 'bifacial-600')
  const structure = byId(STRUCTURES.filter((s) => s.kind === mounting), mounting === 'tracker' ? 'tracker-1p-52' : 'fixed-2p-52')
  const stringModules = Math.max(1, Math.round(choices.stringModules ?? 26))
  const whole = structure.modules % stringModules === 0
  const perStructure = whole ? structure.modules / stringModules : 1
  const stringKW = (stringModules * module.wp) / 1000
  const wanted = (inverter.acKW * DC_AC_TARGET[mounting]) / stringKW
  const inverters = Math.max(1, Math.ceil((acMW * 1000) / inverter.acKW - 1e-9))
  const invertersPerStation = 12
  const need = invertersPerStation * inverter.acKVA
  const transformer = byId(TRANSFORMERS, (TRANSFORMERS.find((t) => t.ratedKVA >= need) ?? TRANSFORMERS[TRANSFORMERS.length - 1]).id)
  return {
    name: choices.name ?? 'Örnek GES',
    inverters,
    stringsPerInverter: Math.max(perStructure, Math.round(wanted / perStructure) * perStructure),
    stringModules,
    invertersPerStation,
    weatherStations: Math.max(1, Math.ceil(acMW / MW_PER_WEATHER_STATION - 1e-9)),
    exportMW: acMW,
    poiKV: 154,
    design: { coldC: -15, hotCellC: 70 },
    module,
    inverter,
    transformer,
    structure,
    weather: byId(WEATHER_MODELS, 'met-full'),
    datasheets: {},
  }
}

/** The plant the app opens with: medium to large, 50 MW AC. */
export const representativePlant = (mounting: Mounting = 'tracker'): Plant => plantFor(50, mounting)

export const stringsPerStructure = (plant: Plant) => plant.structure.modules / plant.stringModules
export const structuresPerInverter = (plant: Plant) => plant.stringsPerInverter / stringsPerStructure(plant)
export const stringKwp = (plant: Plant) => (plant.stringModules * plant.module.wp) / 1000
export const inverterKwp = (plant: Plant) => plant.stringsPerInverter * stringKwp(plant)

// ---- stations ----

export const stationsOf = (plant: Plant) => Math.max(1, Math.ceil(plant.inverters / Math.max(1, plant.invertersPerStation)))
/** Inverters on a station (1-based): spread evenly, the first stations take the remainder. */
export function invertersOnStation(plant: Plant, station: number) {
  const stations = stationsOf(plant), base = Math.floor(plant.inverters / stations), extra = plant.inverters % stations
  return station >= 1 && station <= stations ? base + (station <= extra ? 1 : 0) : 0
}
/** Trackers a station carries. */
export const structuresOnStation = (plant: Plant, station: number) => invertersOnStation(plant, station) * structuresPerInverter(plant)
/** Tracker controllers of a station; fixed plants have none. */
export function controllersOnStation(plant: Plant, station: number) {
  const s = plant.structure
  return s.kind === 'tracker' ? Math.ceil(structuresOnStation(plant, station) / s.trackersPerController) : 0
}

// ---- ratings ----

export function ratings(plant: Plant) {
  const stations = stationsOf(plant), perInverter = structuresPerInverter(plant)
  const strings = plant.inverters * plant.stringsPerInverter
  const modules = strings * plant.stringModules
  const dcKwp = modules * plant.module.wp / 1000
  const acKW = plant.inverters * plant.inverter.acKW
  const structures = plant.inverters * perInverter
  let controllers = 0
  for (let station = 1; station <= stations; station++) controllers += controllersOnStation(plant, station)
  return {
    stations, strings, modules, structures, controllers, dcKwp, acKW,
    /** One drive per tracker. */
    motors: plant.structure.kind === 'tracker' ? structures : 0,
    dcAcRatio: acKW ? dcKwp / acKW : 0,
    inverterKwp: inverterKwp(plant),
    areaModulesM2: modules * plant.module.lengthM * plant.module.widthM,
  }
}

// ---- addresses ----

const pad = (n: number) => String(n).padStart(2, '0')
export const stationId = (station: number) => `TM${pad(station)}`
export const inverterId = (station: number, local: number) => `${stationId(station)}.INV${pad(local)}`
export const stringId = (station: number, local: number, string: number) => `${inverterId(station, local)}.S${pad(string)}`
export const structureId = (plant: Plant, station: number, local: number, index: number) =>
  `${inverterId(station, local)}.${plant.structure.kind === 'tracker' ? 'TK' : 'TB'}${pad(index)}`
export const controllerId = (station: number, index: number) => `${stationId(station)}.NCU${index}`
export const weatherId = (index: number) => `MET${pad(index)}`
export const PLANT_ID = 'PLANT'

export type Unit =
  | { type: 'plant' }
  | { type: 'station'; station: number }
  | { type: 'inverter'; station: number; local: number }
  | { type: 'string'; station: number; local: number; index: number }
  | { type: 'structure'; station: number; local: number; index: number }
  | { type: 'controller'; station: number; index: number }
  | { type: 'weather'; index: number }

/** Reads an address back into the unit it names, or null when the plant has no such unit. */
export function locate(plant: Plant, id: string): Unit | null {
  if (id === PLANT_ID) return { type: 'plant' }
  const met = /^MET(\d+)$/.exec(id)
  if (met) return Number(met[1]) >= 1 && Number(met[1]) <= plant.weatherStations ? { type: 'weather', index: Number(met[1]) } : null
  const m = /^TM(\d+)(?:\.(?:INV(\d+)(?:\.(S|TK|TB)(\d+))?|NCU(\d+)))?$/.exec(id)
  if (!m) return null
  const station = Number(m[1])
  if (station < 1 || station > stationsOf(plant)) return null
  if (m[5] !== undefined) {
    const index = Number(m[5])
    return index >= 1 && index <= controllersOnStation(plant, station) ? { type: 'controller', station, index } : null
  }
  if (m[2] === undefined) return { type: 'station', station }
  const local = Number(m[2])
  if (local < 1 || local > invertersOnStation(plant, station)) return null
  if (m[3] === undefined) return { type: 'inverter', station, local }
  const index = Number(m[4])
  if (m[3] === 'S') return index >= 1 && index <= plant.stringsPerInverter ? { type: 'string', station, local, index } : null
  const wanted = plant.structure.kind === 'tracker' ? 'TK' : 'TB'
  return m[3] === wanted && index >= 1 && index <= structuresPerInverter(plant) ? { type: 'structure', station, local, index } : null
}

/** The tracker controller a tracker reports to. */
export function controllerOfStructure(plant: Plant, local: number, index: number) {
  const s = plant.structure
  if (s.kind !== 'tracker') return 0
  return Math.ceil(((local - 1) * structuresPerInverter(plant) + index) / s.trackersPerController)
}

/** Position of an inverter in the whole plant, counted from 0 in address order. */
export function inverterIndex(plant: Plant, station: number, local: number) {
  const stations = stationsOf(plant), base = Math.floor(plant.inverters / stations), extra = plant.inverters % stations
  return (station - 1) * base + Math.min(station - 1, extra) + (local - 1)
}

/** The strings behind a unit as a range [from, to) over all strings of the plant, counted in address order, or null when
 *  the unit carries none (a weather station, or a controller in a fixed plant). Strings of one structure are neighbours,
 *  so the same numbers also give structures. */
export function stringRange(plant: Plant, unit: Unit): [number, number] | null {
  const perInverter = plant.stringsPerInverter, perStructure = stringsPerStructure(plant)
  switch (unit.type) {
    case 'plant': return [0, ratings(plant).strings]
    case 'station': {
      const first = inverterIndex(plant, unit.station, 1)
      return [first * perInverter, (first + invertersOnStation(plant, unit.station)) * perInverter]
    }
    case 'inverter': {
      const first = inverterIndex(plant, unit.station, unit.local) * perInverter
      return [first, first + perInverter]
    }
    case 'string': {
      const first = inverterIndex(plant, unit.station, unit.local) * perInverter + unit.index - 1
      return [first, first + 1]
    }
    case 'structure': {
      const first = inverterIndex(plant, unit.station, unit.local) * perInverter + (unit.index - 1) * perStructure
      return [first, first + perStructure]
    }
    case 'controller': {
      const s = plant.structure
      if (s.kind !== 'tracker') return null
      const firstTracker = inverterIndex(plant, unit.station, 1) * structuresPerInverter(plant)
      const from = firstTracker + (unit.index - 1) * s.trackersPerController
      const to = Math.min(from + s.trackersPerController, firstTracker + structuresOnStation(plant, unit.station))
      return [from * perStructure, to * perStructure]
    }
    case 'weather': return null
  }
}

/** The structures behind a unit as a range [from, to). */
export function structureRange(plant: Plant, unit: Unit): [number, number] | null {
  const range = stringRange(plant, unit)
  const perStructure = stringsPerStructure(plant)
  return range ? [Math.floor(range[0] / perStructure), Math.ceil(range[1] / perStructure)] : null
}

/** DC modules (kWp) behind a unit: what it can no longer deliver when it stops. A weather station carries none. */
export function capacityAt(plant: Plant, unit: Unit): number {
  const range = stringRange(plant, unit)
  return range ? (range[1] - range[0]) * stringKwp(plant) : 0
}

// ---- checks ----

export type Check = {
  ok: boolean
  key: 'string-voltage' | 'mppt-window' | 'mppt-inputs' | 'dc-ac' | 'structure-strings' | 'transformer' | 'lv-match' | 'export' | 'weather'
  detail: Record<string, number>
}

// Basic compatibility checks an engineer runs before a layout goes further.
export function checks(plant: Plant): Check[] {
  const { module: mod, inverter, design, stringModules: n } = plant
  const cold = 1 + (Math.abs(mod.tempCoeffVoc) * (25 - design.coldC)) / 100
  const coldVmp = 1 + (Math.abs(mod.tempCoeffVmp) * (25 - design.coldC)) / 100
  const hotVmp = 1 - (Math.abs(mod.tempCoeffVmp) * (design.hotCellC - 25)) / 100
  const vocCold = n * mod.voc * cold, vmpCold = n * mod.vmp * coldVmp, vmpHot = n * mod.vmp * hotVmp
  const limit = Math.min(inverter.maxDcV, mod.maxSystemV)
  const perMppt = Math.ceil(plant.stringsPerInverter / inverter.mppts)
  const r = ratings(plant)
  const stationKVA = inverter.acKVA * Math.max(...Array.from({ length: r.stations }, (_, i) => invertersOnStation(plant, i + 1)))
  const perStructure = stringsPerStructure(plant)
  return [
    { ok: vocCold <= limit, key: 'string-voltage', detail: { vocCold, limit } },
    { ok: vmpHot >= inverter.mpptMinV && vmpCold <= inverter.mpptMaxV, key: 'mppt-window', detail: { vmpHot, vmpCold, min: inverter.mpptMinV, max: inverter.mpptMaxV } },
    {
      ok: plant.stringsPerInverter <= inverter.mppts * inverter.maxStringsPerMppt && perMppt * mod.isc <= inverter.maxIscPerMppt,
      key: 'mppt-inputs', detail: { strings: plant.stringsPerInverter, inputs: inverter.mppts * inverter.maxStringsPerMppt, iscPerMppt: perMppt * mod.isc, maxIsc: inverter.maxIscPerMppt },
    },
    { ok: inverterKwp(plant) / inverter.acKW <= inverter.maxDcAcRatio, key: 'dc-ac', detail: { ratio: inverterKwp(plant) / inverter.acKW, max: inverter.maxDcAcRatio } },
    {
      ok: Number.isInteger(perStructure) && Number.isInteger(structuresPerInverter(plant)),
      key: 'structure-strings', detail: { modulesPerStructure: plant.structure.modules, stringModules: n, stringsPerInverter: plant.stringsPerInverter },
    },
    { ok: plant.transformer.ratedKVA >= stationKVA, key: 'transformer', detail: { need: stationKVA, have: plant.transformer.ratedKVA } },
    { ok: Math.abs(plant.transformer.lvKV * 1000 - inverter.acV) <= 1, key: 'lv-match', detail: { trafoLV: plant.transformer.lvKV * 1000, inverterAC: inverter.acV } },
    { ok: r.acKW >= plant.exportMW * 1000, key: 'export', detail: { installedMW: r.acKW / 1000, exportMW: plant.exportMW } },
    {
      ok: plant.weatherStations >= Math.ceil(r.acKW / 1000 / MW_PER_WEATHER_STATION - 1e-9),
      key: 'weather', detail: { have: plant.weatherStations, need: Math.ceil(r.acKW / 1000 / MW_PER_WEATHER_STATION - 1e-9) },
    },
  ]
}

export const isLink = (text: string) => /^https?:\/\/\S+$/i.test(text.trim())
