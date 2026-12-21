import { BOS_ROLES, identityOf, parseUnitAddress, type Plant, type UnitPlace, unitAddress, unitPlaces } from '../1-equipment'

// Layer 6 · Records. Unit genealogy from manufacturing (an MES export, level 1): which process steps each unit went
// through, at which station, with which measured parameters and result. It comes in as a CSV file, one row per unit
// and step, and is matched to the plant's units by serial number. The root-cause helper uses it to ask whether the
// faulty units of a batch share a station or a parameter range that the rest of the batch does not.

export type StepResult = 'pass' | 'fail'
export type GenealogyStep = {
  serial: string
  step: string
  station: string
  /** When the step ran, as written in the file. */
  at?: string
  result?: StepResult
  /** The remaining columns: numbers where they read as numbers, else text. */
  params: Record<string, number | string>
}
export type Genealogy = { importedAt: string; who: string; file?: string; steps: GenealogyStep[] }
export type ParseProblem = { line: number; reason: 'columns' | 'missing' | 'result' }
/** Rows kept from one file; a bigger export is cut here, as the records live in the browser. */
export const MAX_GENEALOGY_ROWS = 50_000

// Column names in English and Turkish; letters are compared without case, spaces or accents.
const fold = (text: string) => text.trim().toLocaleLowerCase('tr').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ı/g, 'i').replace(/[\s_-]+/g, '')
const COLUMNS: Record<'serial' | 'step' | 'station' | 'at' | 'result', string[]> = {
  serial: ['serial', 'serialno', 'serialnumber', 'seri', 'serino', 'serinumarasi'],
  step: ['step', 'operation', 'process', 'adim', 'operasyon', 'proses', 'islem'],
  station: ['station', 'workstation', 'istasyon', 'tezgah', 'hat'],
  at: ['at', 'time', 'date', 'timestamp', 'tarih', 'zaman'],
  result: ['result', 'status', 'sonuc', 'durum'],
}
const RESULTS: Record<string, StepResult> = {
  pass: 'pass', ok: 'pass', passed: 'pass', gecti: 'pass', uygun: 'pass', tamam: 'pass',
  fail: 'fail', nok: 'fail', failed: 'fail', kaldi: 'fail', red: 'fail', uygunsuz: 'fail',
}

/** One CSV line split into fields; a field in double quotes may hold the separator and doubled quotes. */
function splitLine(line: string, separator: string) {
  const out: string[] = []
  let field = '', quoted = false
  for (let i = 0; i < line.length; i++) {
    const c = line[i]
    if (quoted) {
      if (c === '"' && line[i + 1] === '"') { field += '"'; i++ }
      else if (c === '"') quoted = false
      else field += c
    } else if (c === '"' && field === '') quoted = true
    else if (c === separator) { out.push(field); field = '' }
    else field += c
  }
  out.push(field)
  return out.map((value) => value.trim())
}

/**
 * Rows of a genealogy CSV. The separator is a comma, a semicolon or a tab, whichever the header has most of; with a
 * semicolon or a tab a decimal comma is read as well. Serial, step and station columns are required.
 */
export function parseGenealogyCsv(text: string): { steps: GenealogyStep[]; problems: ParseProblem[]; missingColumns: string[]; cut: boolean } {
  const lines = text.replace(/^﻿/, '').split(/\r?\n/)
  const header = lines[0] ?? ''
  const separator = [',', ';', '\t'].map((s) => [s, header.split(s).length] as const).sort((a, b) => b[1] - a[1])[0][0]
  const names = splitLine(header, separator)
  const index = (key: keyof typeof COLUMNS) => names.findIndex((name) => COLUMNS[key].includes(fold(name)))
  const at = { serial: index('serial'), step: index('step'), station: index('station'), at: index('at'), result: index('result') }
  const missingColumns = (['serial', 'step', 'station'] as const).filter((key) => at[key] < 0)
  if (missingColumns.length) return { steps: [], problems: [], missingColumns, cut: false }
  const known = new Set(Object.values(at).filter((i) => i >= 0))
  const decimalComma = separator !== ','
  const steps: GenealogyStep[] = [], problems: ParseProblem[] = []
  let cut = false
  for (let n = 1; n < lines.length; n++) {
    if (!lines[n].trim()) continue
    if (steps.length >= MAX_GENEALOGY_ROWS) { cut = true; break }
    const fields = splitLine(lines[n], separator)
    if (fields.length !== names.length) { problems.push({ line: n + 1, reason: 'columns' }); continue }
    const serial = fields[at.serial], step = fields[at.step], station = fields[at.station]
    if (!serial || !step || !station) { problems.push({ line: n + 1, reason: 'missing' }); continue }
    const row: GenealogyStep = { serial, step, station, params: {} }
    if (at.at >= 0 && fields[at.at]) row.at = fields[at.at]
    if (at.result >= 0 && fields[at.result]) {
      const result = RESULTS[fold(fields[at.result])]
      if (!result) { problems.push({ line: n + 1, reason: 'result' }); continue }
      row.result = result
    }
    names.forEach((name, i) => {
      if (known.has(i) || !name || fields[i] === '') return
      const raw = decimalComma ? fields[i].replace(',', '.') : fields[i]
      const value = Number(raw)
      row.params[name] = /^[-+]?\d*\.?\d+(e[-+]?\d+)?$/i.test(raw) && Number.isFinite(value) ? value : fields[i]
    })
    steps.push(row)
  }
  return { steps, problems, missingColumns: [], cut }
}

/** Unit address by serial number for every unit of the plant that carries one. */
export function serialIndex(plant: Plant) {
  const out = new Map<string, string>()
  const kinds: UnitPlace['kind'][] = ['module', 'rack', ...BOS_ROLES]
  for (const kind of kinds) for (const place of unitPlaces(plant, kind)) out.set(identityOf(plant, place).serial, unitAddress(place))
  return out
}

/** How the file's serial numbers meet the plant: units found, and serials no unit carries. */
export function genealogyMatch(plant: Plant, steps: readonly GenealogyStep[]) {
  const index = serialIndex(plant)
  const units = new Set<string>(), unknown = new Set<string>()
  for (const row of steps) {
    const unit = index.get(row.serial)
    if (unit) units.add(unit)
    else unknown.add(row.serial)
  }
  return { units: units.size, unknown: [...unknown] }
}

export const genealogySteps = (genealogy: Genealogy) => [...new Set(genealogy.steps.map((row) => row.step))]

/** The steps of each unit, by unit address. */
function stepsByUnit(plant: Plant, genealogy: Genealogy) {
  const index = serialIndex(plant)
  const out = new Map<string, GenealogyStep[]>()
  for (const row of genealogy.steps) {
    const unit = index.get(row.serial)
    if (!unit) continue
    const list = out.get(unit)
    if (list) list.push(row)
    else out.set(unit, [row])
  }
  return out
}

export type StationRow = {
  step: string
  station: string
  /** Units of the population that went through this station for this step. */
  units: number
  faulty: number
  /** Faulty share here against the faulty share of the step across all its stations; null when there is none. */
  lift: number | null
  /** Most of the faulty units went through here, clearly more often than the rest of the population. */
  stands: boolean
}
export type ParamRange = { min: number; max: number; mean: number; n: number }
export type ParamRow = { step: string; param: string; faulty: ParamRange; others: ParamRange; /** Faulty ranges apart from the others'. */ apart: boolean }
export type ProcessFinding = { stations: StationRow[]; params: ParamRow[]; covered: number; faultyCovered: number }

const range = (values: number[]): ParamRange => {
  const n = values.length
  if (!n) return { min: Number.NaN, max: Number.NaN, mean: Number.NaN, n: 0 }
  let min = Number.POSITIVE_INFINITY, max = Number.NEGATIVE_INFINITY, sum = 0
  for (const v of values) { min = Math.min(min, v); max = Math.max(max, v); sum += v }
  return { min, max, mean: sum / n, n }
}

/**
 * The process history of faulty units against the rest of their population (the units of the same batch or
 * revision). For each step and station: how many units went through, how many of them are faulty. A station stands
 * out when at least two faulty units and more than half of the faulty ones went through it, at twice the faulty share
 * of the step overall or more. For each numeric parameter: the range of the faulty units against the others; apart
 * when the two ranges do not overlap.
 */
export function processFinding(plant: Plant, genealogy: Genealogy, faultyUnits: readonly string[], population: readonly string[]): ProcessFinding {
  const byUnit = stepsByUnit(plant, genealogy)
  const normal = (address: string) => {
    const place = parseUnitAddress(address)
    return place ? unitAddress(place) : address
  }
  const faulty = new Set(faultyUnits.map(normal))
  const units = [...new Set([...population.map(normal), ...faulty])].filter((unit) => byUnit.has(unit))
  const stationCount = new Map<string, { step: string; station: string; units: number; faulty: number }>()
  const stepTotals = new Map<string, { units: number; faulty: number }>()
  const params = new Map<string, { step: string; param: string; faulty: number[]; others: number[] }>()
  for (const unit of units) {
    const bad = faulty.has(unit)
    for (const row of byUnit.get(unit) ?? []) {
      const key = `${row.step}\u0000${row.station}`
      const s = stationCount.get(key) ?? { step: row.step, station: row.station, units: 0, faulty: 0 }
      s.units++
      if (bad) s.faulty++
      stationCount.set(key, s)
      const total = stepTotals.get(row.step) ?? { units: 0, faulty: 0 }
      total.units++
      if (bad) total.faulty++
      stepTotals.set(row.step, total)
      for (const [param, value] of Object.entries(row.params)) {
        if (typeof value !== 'number') continue
        const pk = `${row.step}\u0000${param}`
        const p = params.get(pk) ?? { step: row.step, param, faulty: [], others: [] }
        if (bad) p.faulty.push(value)
        else p.others.push(value)
        params.set(pk, p)
      }
    }
  }
  const stations = [...stationCount.values()].map((s) => {
    const total = stepTotals.get(s.step) ?? { units: 0, faulty: 0 }
    const overall = total.units ? total.faulty / total.units : 0
    const lift = overall > 0 && s.units ? s.faulty / s.units / overall : null
    const stands = s.faulty >= 2 && s.faulty > total.faulty / 2 && lift !== null && lift >= 2
    return { ...s, lift, stands }
  }).sort((a, b) => a.step.localeCompare(b.step) || b.faulty - a.faulty || a.station.localeCompare(b.station))
  const paramRows = [...params.values()].filter((p) => p.faulty.length && p.others.length).map((p) => {
    const f = range(p.faulty), o = range(p.others)
    return { step: p.step, param: p.param, faulty: f, others: o, apart: f.n >= 2 && (f.max < o.min || f.min > o.max) }
  }).sort((a, b) => Number(b.apart) - Number(a.apart) || a.step.localeCompare(b.step) || a.param.localeCompare(b.param))
  return { stations, params: paramRows, covered: units.length, faultyCovered: units.filter((unit) => faulty.has(unit)).length }
}

/**
 * An example genealogy CSV for the representative plant, matching the example fault records: every module goes
 * through cell matching, laser welding at one of two stations, an insulation test and an end-of-line test. The
 * modules with faults in the example records were welded at the second station with a lower weld energy. Generic,
 * not from a real line.
 */
export function exampleGenealogyCsv(plant: Plant) {
  const faulty = new Set(['B2-R11-M4', 'B3-R02-M6', 'B2-R12-M8', 'B3-R09-M1'])
  const rows = ['serial;step;station;at;result;weld_energy_J;insulation_MOhm']
  const places = unitPlaces(plant, 'module')
  places.forEach((place, i) => {
    const address = unitAddress(place)
    const id = identityOf(plant, place)
    const day = `${id.made || '2025-03'}-${String((i % 27) + 1).padStart(2, '0')}`
    const second = faulty.has(address) || i % 7 === 3
    const wobble = ((i * 37) % 11) / 10
    const weld = second && faulty.has(address) ? 40.2 + wobble / 2 : 44 + wobble
    const insulation = 520 + ((i * 53) % 90)
    rows.push(`${id.serial};Hücre eşleştirme;ESL-1;${day};pass;;`)
    rows.push(`${id.serial};Lazer kaynak;${second ? 'KYN-2' : 'KYN-1'};${day};pass;${weld.toFixed(1).replace('.', ',')};`)
    rows.push(`${id.serial};Yalıtım testi;TST-1;${day};pass;;${insulation}`)
    rows.push(`${id.serial};Son test;TST-2;${day};pass;;`)
  })
  return rows.join('\n')
}
