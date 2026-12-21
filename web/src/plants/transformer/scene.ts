import type { Asset } from '../../api'
import { isTransformerTwin, type Tone, type Values, verdict } from './model'

/** The 3D model's parts (as in the transformer twin's own page), in the order their labels are listed. */
export const parts = {
  tank: 'Tank', fins: 'Soğutma dilimleri', cover: 'Kapak', core: 'Çekirdek', lv: 'AG sargısı', hv: 'YG sargısı',
  hvb: 'YG buşingleri', lvb: 'AG buşingleri', tap: 'Kademe değiştirici', thermo: 'Üst yağ termometresi',
  prv: 'Basınç tahliye valfi', relay: 'Koruma rölesi', plate: 'Etiket', valve: 'Boşaltma vanası', base: 'Şase', oil: 'Yağ',
} as const
export type Part = keyof typeof parts

/** The part the twin's verdict points to: the fins when cooling worsens, the thermometer when the sensor drifts or freezes. */
export function partFor(values: Pick<Values, 'change_verdict' | 'oil_sensor_stuck'>): Part | null {
  if (values.oil_sensor_stuck === 1) return 'thermo'
  const v = values.change_verdict == null ? null : Math.round(values.change_verdict)
  return v === 2 ? 'fins' : v === 3 ? 'thermo' : null
}

const ramp: [number, [number, number, number]][] = [[30, [47, 107, 216]], [55, [56, 163, 165]], [80, [224, 177, 58]], [105, [232, 112, 26]], [130, [232, 37, 26]]]
/** Temperature (°C) as a colour: blue at 30 °C and below, red at 130 °C and above. */
export function heatColor(celsius: number): string {
  const t = Math.min(130, Math.max(30, celsius))
  let i = 1
  while (i < ramp.length - 1 && t > ramp[i][0]) i++
  const [a, ca] = ramp[i - 1], [b, cb] = ramp[i], u = (t - a) / (b - a)
  return `#${ca.map((c, j) => Math.round(c + (cb[j] - c) * u).toString(16).padStart(2, '0')).join('')}`
}

export type StationTone = Tone | 'none'
/** A station's state in the plant scene, from its twin's latest verdict and frozen-sensor flag. */
export function stationState(change: number | null, stuck: number | null): { tone: StationTone; label: string } {
  if (stuck === 1) return { tone: 'watch', label: 'Üst yağ sensörü donmuş' }
  const state = verdict(change)
  return state ? { tone: state.tone, label: state.label } : { tone: 'none', label: 'Karar yok' }
}
export const toneColor: Record<StationTone, string> = { ok: '#2e9e5b', watch: '#e0a63a', alert: '#e8251a', none: '#8b949a' }
/** A station transformer as the plant scene shows it. */
export type StationPin = { id: string; name: string; tone: StationTone; label: string; color: string; block?: number }
/** A short tag for a station in the yard: TR-1 for transformer-1. */
export const stationTag = (id: string) => `TR-${id.split('-').pop()}`

/** The plant's station transformers that send their twin's results, in natural order (transformer-2 before -10). */
export function stationAssets(assets: Asset[]) {
  return assets.filter(isTransformerTwin).sort((a, b) => a.id.localeCompare(b.id, undefined, { numeric: true }))
}

/** Where the station transformers stand in the solar plant's 3D yard (x, z, metres): a row south of the inverter station. */
export function stationSpots(count: number): [number, number][] {
  return Array.from({ length: count }, (_, i) => [12 + (i - (count - 1) / 2) * 12, 38])
}
