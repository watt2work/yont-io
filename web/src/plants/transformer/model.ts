import type { Asset } from '../../api'

/**
 * The transformer twin's channels as the plant sends them (ops/demo/transformer.py replays the twin's own traces):
 * the measurements, then what the twin computes from them. The twin runs outside yont.io; this view only shows it.
 */
export const channels = [
  'load_current', 'top_oil_temperature', 'ambient_temperature', 'twin_top_oil_temperature',
  'hot_spot_temperature', 'hot_spot_temperature_p05', 'hot_spot_temperature_p95', 'relative_aging_rate',
  'cooling_resistance_factor', 'oil_sensor_bias', 'change_evidence_cooling', 'change_evidence_sensor',
  'change_balance', 'change_verdict', 'oil_sensor_stuck',
] as const
export type Channel = (typeof channels)[number]
export type Values = Record<Channel, number | null>
/** One time step: its time (ms) and each channel's value there, null where the plant sent none. */
export type Row = { at: number; values: Values }

/** A transformer whose twin's channels the plant sends opens this view. */
export function isTransformerTwin(asset?: Asset) {
  if (asset?.kind !== 'transformer') return false
  const ids = new Set(asset.signals?.map(s => typeof s === 'string' ? s : s.id ?? s.signal))
  return ids.has('hot_spot_temperature') && ids.has('change_verdict')
}

export type Tone = 'ok' | 'watch' | 'alert'
/** The twin's verdict on what changed (twin/trf/monitor.py in the transformer twin). */
export const verdicts: Record<number, { label: string; detail: string; tone: Tone }> = {
  0: { label: 'Değişiklik yok', tone: 'ok',
    detail: 'Ölçülen üst yağ, ikizin beklediği aralıkta. Soğutma ve sensör tasarımdaki gibi.' },
  1: { label: 'Bir şey değişiyor, kanıt birikiyor', tone: 'watch',
    detail: 'Üst yağ ikizin beklediğinden ayrılıyor; soğutma mı sensör mü, henüz ayırt edilemiyor.' },
  2: { label: 'Soğutma bozuluyor', tone: 'alert',
    detail: 'Trafo aynı yükte daha sıcak çalışıyor: ısıl direnç artıyor. Radyatörleri ve fanları kontrol edin.' },
  3: { label: 'Üst yağ sensörü kayıyor', tone: 'alert',
    detail: 'Sensör gerçek sıcaklıktan sapıyor; trafo değil ölçüm değişiyor. Sensörü kalibre edin.' },
}
export function verdict(value: number | null | undefined) {
  return value == null ? undefined : verdicts[Math.round(value)]
}

/** Signals for the chart and the tiles, in rows ordered by time. Samples are joined on their source time. */
export function rows(samples: Partial<Record<Channel, { at: number; value: number | null }[]>>): Row[] {
  const byTime = new Map<number, Values>()
  for (const channel of channels) {
    for (const { at, value } of samples[channel] ?? []) {
      if (!Number.isFinite(at)) continue
      const values = byTime.get(at) ?? (Object.fromEntries(channels.map(c => [c, null])) as Values)
      byTime.set(at, values)
      values[channel] = value != null && Number.isFinite(value) ? value : null
    }
  }
  return [...byTime.entries()].sort(([a], [b]) => a - b).map(([at, values]) => ({ at, values }))
}

/** The latest value of each channel at or before `at` (ms), with the time it was sent. */
export function latest(table: Row[], at = Infinity) {
  const out = Object.fromEntries(channels.map(c => [c, null])) as Values
  const when: Partial<Record<Channel, number>> = {}
  for (const row of table) {
    if (row.at > at) break
    for (const channel of channels) {
      const value = row.values[channel]
      if (value !== null) { out[channel] = value; when[channel] = row.at }
    }
  }
  return { values: out, when }
}

/** Ageing relative to the reference hot spot (98 °C, IEC 60076-7): 1 is the design rate. */
export function agingText(rate: number | null): string {
  if (rate === null) return '—'
  if (rate < 0.05) return 'Neredeyse yok'
  if (rate < 0.8) return 'Tasarımdan yavaş'
  if (rate <= 1.25) return 'Tasarım hızında'
  return 'Tasarımdan hızlı'
}

/** The twin flags the oil sensor as frozen: it repeats one value, and the twin leaves it out. */
export function frozen(values: Values) {
  return values.oil_sensor_stuck === 1
}

/** The twin's estimates; the plant's measurements and the twin's flags are the other channels. */
export const estimates: Channel[] = [
  'twin_top_oil_temperature', 'hot_spot_temperature', 'hot_spot_temperature_p05', 'hot_spot_temperature_p95',
  'relative_aging_rate', 'cooling_resistance_factor', 'oil_sensor_bias',
]

/** What to show now: while the sensor is frozen the twin gives no estimate, so none from before is shown as current. */
export function shown(values: Values): Values {
  if (!frozen(values)) return values
  return { ...values, ...Object.fromEntries(estimates.map(c => [c, null])) }
}

/** A scale that keeps every given value inside [top, bottom], with a margin of a tenth of the span. */
export function scale(values: (number | null)[], top: number, bottom: number) {
  const finite = values.filter((v): v is number => v !== null && Number.isFinite(v))
  let low = finite.length ? Math.min(...finite) : 0
  let high = finite.length ? Math.max(...finite) : 1
  if (high - low < 1) { low -= 0.5; high += 0.5 }
  const margin = (high - low) / 10
  low -= margin; high += margin
  return { low, high, y: (v: number) => bottom - (v - low) / (high - low) * (bottom - top) }
}

/**
 * The evidence runs from about zero to hundreds of times its threshold: it is drawn on a signed logarithmic axis,
 * on which 0, 1, 10 and 100 are evenly spaced and the threshold (1) stays readable.
 */
export function symlog(v: number) {
  return Math.sign(v) * Math.log10(1 + Math.abs(v))
}

/** An SVG path through the rows' values of `channel`; a missing value breaks the line. */
export function path(table: Row[], channel: Channel, x: (at: number) => number, y: (v: number) => number) {
  let d = ''
  let pen = false
  for (const row of table) {
    const v = row.values[channel]
    if (v === null) { pen = false; continue }
    d += `${pen ? 'L' : 'M'}${x(row.at).toFixed(1)},${y(v).toFixed(1)}`
    pen = true
  }
  return d
}

/** A closed band between two channels, one piece per stretch where both have values. */
export function band(table: Row[], low: Channel, high: Channel, x: (at: number) => number, y: (v: number) => number) {
  const pieces: Row[][] = []
  let piece: Row[] = []
  for (const row of table) {
    if (row.values[low] === null || row.values[high] === null) { if (piece.length) pieces.push(piece); piece = []; continue }
    piece.push(row)
  }
  if (piece.length) pieces.push(piece)
  return pieces.filter(p => p.length > 1).map(p => {
    const upper = p.map((r, i) => `${i ? 'L' : 'M'}${x(r.at).toFixed(1)},${y(r.values[high] ?? 0).toFixed(1)}`).join('')
    const lower = [...p].reverse().map(r => `L${x(r.at).toFixed(1)},${y(r.values[low] ?? 0).toFixed(1)}`).join('')
    return `${upper}${lower}Z`
  }).join('')
}
