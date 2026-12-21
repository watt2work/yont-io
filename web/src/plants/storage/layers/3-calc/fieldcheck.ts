import type { Plant } from '../1-equipment'
import { advanceSim, createSim, type SimClimate, simReadings } from './sim'

// Layer 3 · Calculations. Field data against the model: the measured power is replayed through the plant model from
// the measured starting point, and the measured charge and temperature are compared with what the model expects.
// A steady gap says something about the plant (capacity faded, cooling weaker than modelled, a sensor offset); a
// single sample far off says something about that moment (a spike, a dropout, an event). Outliers are found with a
// robust score (median and median absolute deviation), so a few bad samples do not hide themselves.

export type FieldSample = { tS: number; powerMW: number; soc: number; rackTemp: number }

/** Robust z-scores: distance from the median in units of the scaled median absolute deviation. */
export function robustScores(values: readonly number[]) {
  if (!values.length) return []
  const median = (list: number[]) => {
    const sorted = [...list].sort((a, b) => a - b)
    const mid = sorted.length >> 1
    return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
  }
  const m = median([...values])
  const mad = median(values.map((v) => Math.abs(v - m))) * 1.4826
  return values.map((v) => (mad > 1e-9 ? (v - m) / mad : 0))
}
/** Indexes whose robust score is beyond the limit (3.5 is the usual choice). */
export const robustOutliers = (values: readonly number[], limit = 3.5) =>
  robustScores(values).flatMap((score, i) => (Math.abs(score) > limit ? [i] : []))

/**
 * Field data from a CSV text: time (seconds from the start, or hh:mm), power MW (positive discharge), state of charge
 * %, rack temperature °C. Comma or semicolon separated; with semicolons a decimal comma is fine. A header row is
 * skipped.
 */
export function parseFieldCsv(text: string) {
  const samples: FieldSample[] = []
  const errors: number[] = []
  text.split(/\r?\n/).forEach((raw, i) => {
    const line = raw.trim()
    if (!line) return
    const semicolon = line.includes(';')
    const cells = line.split(semicolon ? ';' : ',').map((cell) => cell.trim())
    const num = (cell: string) => Number(semicolon ? cell.replace(',', '.') : cell)
    const time = (cell: string) => {
      const clock = /^(\d{1,3}):(\d{2})$/.exec(cell)
      return clock ? (Number(clock[1]) * 60 + Number(clock[2])) * 60 : num(cell)
    }
    if (cells.length < 4) { errors.push(i + 1); return }
    const sample = { tS: time(cells[0]), powerMW: num(cells[1]), soc: num(cells[2]), rackTemp: num(cells[3]) }
    if (Object.values(sample).every(Number.isFinite)) samples.push(sample)
    else if (samples.length || i > 0) errors.push(i + 1)
  })
  samples.sort((a, b) => a.tS - b.tS)
  return { samples, errors }
}

export type FieldRow = FieldSample & { modelSoc: number; modelTemp: number; socGap: number; tempGap: number; outlier: boolean }

/** Replay measured power through the model and compare. `soh` is the health the model assumes, %. */
export function compareWithModel(plant: Plant, blocks: number, samples: readonly FieldSample[], soh = 100, climate?: SimClimate) {
  if (samples.length < 2) return null
  const first = samples[0]
  const sim = createSim({ plant, blocks, soc: first.soc, power: first.powerMW, rackTemp: first.rackTemp, soh, climate })
  const rows: FieldRow[] = []
  let prev = first
  for (const sample of samples) {
    const dt = sample.tS - prev.tS
    if (dt > 0) {
      const mw = prev.powerMW
      advanceSim(sim, () => mw, dt, 60)
    }
    const model = simReadings(sim)
    rows.push({ ...sample, modelSoc: model.soc, modelTemp: model.rack, socGap: sample.soc - model.soc, tempGap: sample.rackTemp - model.rack, outlier: false })
    prev = sample
  }
  // Look at how the gap changes from one sample to the next, so a slow drift is not taken for an event. A jump out and
  // straight back is a spike (an outlier sample); a jump that stays is a shift (a sensor offset, a cooling change).
  const steps = (key: 'socGap' | 'tempGap') => rows.map((row, i) => (i ? row[key] - rows[i - 1][key] : 0))
  const jumps = (key: 'socGap' | 'tempGap') => {
    const z = robustScores(steps(key))
    const big = (i: number) => i < z.length && Math.abs(z[i]) > 5
    const spikes: number[] = []
    const shifts: number[] = []
    for (let i = 1; i < z.length; i++) {
      if (!big(i)) continue
      if (big(i + 1) && Math.sign(z[i]) !== Math.sign(z[i + 1])) { spikes.push(i); i++ }
      else shifts.push(i)
    }
    return { spikes, shifts }
  }
  const temps = jumps('tempGap')
  const socs = jumps('socGap')
  for (const i of [...temps.spikes, ...socs.spikes]) rows[i].outlier = true
  const shiftAt = temps.shifts.length ? rows[temps.shifts[0]].tS : null
  const clean = rows.filter((row) => !row.outlier)
  const stat = (key: 'socGap' | 'tempGap') => {
    const values = clean.map((row) => row[key])
    const bias = values.reduce((a, b) => a + b, 0) / Math.max(1, values.length)
    const rmse = Math.sqrt(values.reduce((a, b) => a + b * b, 0) / Math.max(1, values.length))
    return { bias, rmse }
  }
  // Health from how far the charge moved: the same energy moves a smaller (faded) battery further.
  let fieldMove = 0
  let modelMove = 0
  for (let i = 1; i < clean.length; i++) {
    fieldMove += Math.abs(clean[i].soc - clean[i - 1].soc)
    modelMove += Math.abs(clean[i].modelSoc - clean[i - 1].modelSoc)
  }
  const sohEstimate = fieldMove > 5 ? (soh * modelMove) / fieldMove : null
  const soc = stat('socGap')
  const temp = stat('tempGap')
  const findings: ('capacity' | 'temperature' | 'outliers' | 'match')[] = []
  if (sohEstimate !== null && sohEstimate < soh - 2) findings.push('capacity')
  if (Math.abs(temp.bias) > 1.5 || shiftAt !== null) findings.push('temperature')
  if (rows.some((row) => row.outlier)) findings.push('outliers')
  if (!findings.length) findings.push('match')
  return { rows, soc, temp, sohEstimate, findings, shiftAt, outliers: rows.filter((row) => row.outlier).length }
}
export type FieldComparison = NonNullable<ReturnType<typeof compareWithModel>>

/**
 * Example field data for trying the comparison: the model itself run with a faded battery, a temperature sensor that
 * reads high from some hour on, a short spike and a little noise. Generic, not from a real plant.
 */
export function exampleField(plant: Plant, blocks: number, plantMW: number, hours = 12, trueSoh = 92) {
  const sim = createSim({ plant, blocks, soc: 50, power: 0, rackTemp: 28, soh: trueSoh })
  const samples: FieldSample[] = []
  let seed = 7
  const noise = () => { seed = (seed * 16807) % 2147483647; return (seed / 2147483647 - 0.5) * 2 }
  const request = (tS: number) => plantMW * 0.5 * Math.sin((2 * Math.PI * tS) / (6 * 3600))
  for (let tS = 0; tS <= hours * 3600; tS += 600) {
    if (tS) advanceSim(sim, request, 600, 60)
    const r = simReadings(sim)
    const offset = tS >= (hours * 3600) / 2 ? 2 : 0
    const spike = tS === 4 * 3600 ? 9 : 0
    samples.push({ tS, powerMW: +request(tS).toFixed(3) || 0, soc: +(r.soc + 0.1 * noise()).toFixed(2), rackTemp: +(r.rack + offset + spike + 0.15 * noise()).toFixed(2) })
  }
  return samples
}

/** Field samples as CSV text, the format `parseFieldCsv` reads. */
export const fieldCsv = (samples: readonly FieldSample[]) =>
  ['zaman_s,guc_MW,soc_yuzde,raf_C', ...samples.map((s) => `${s.tS},${s.powerMW},${s.soc},${s.rackTemp}`)].join('\n')
