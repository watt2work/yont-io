import { chartSeries, latest, series, type Asset, type ChartSample, type Scope } from '../../api'
import { usable } from '../../fleetMap'
import { sensors, signals, stepSeconds, type Frame, type Signal } from './model'

export type ThermalSamples = Partial<Record<Signal, ChartSample[]>>
export const historySeconds = 120

export function declaredSignals(asset: Asset) {
  const names = new Set(asset.signals?.map(s => typeof s === 'string' ? s : s.id ?? s.signal))
  return signals.filter(key => names.has(key))
}

export async function readThermal(scope: Scope, allowed: Signal[], at: number, abort: AbortSignal) {
  const samples: ThermalSamples = {}
  if (!allowed.length) return samples
  const query = { ...scope, start: new Date(at - historySeconds * 1000).toISOString(),
    end: new Date(at + 1).toISOString(), order: 'desc' as const }
  const limit = Math.max(512, allowed.length * (historySeconds / stepSeconds + 2))
  const result = await series({ ...query, limit }, abort)
  if (result.truncated) {
    // A high-frequency channel can occupy the whole page. Fetch the declared points independently.
    await Promise.all(allowed.map(async key => {
      samples[key] = (await chartSeries({ ...query, signal: key, limit: 120 }, abort)).samples
    }))
  } else {
    for (const key of allowed) samples[key] = result.samples.filter(s => s.signal === key)
  }
  for (const key of allowed) {
    samples[key] = samples[key]?.filter(s => !s.withdrawn && Date.parse(s.source_time) <= at)
      .sort((a, b) => Date.parse(a.source_time) - Date.parse(b.source_time) || a.revision - b.revision)
  }
  return samples
}

export function observedBaseline(samples: ThermalSamples, at: number) {
  const result: Partial<Frame> = {}
  const net = latest(samples.active_power || [])
  if (!net || !usable(net, at, 'MW')) return result
  for (const key of signals) {
    const sample = latest(samples[key] || [])
    if (sample && usable(sample, at, sensors[key].unit)
      && Math.abs(Date.parse(sample.source_time) - Date.parse(net.source_time)) <= 5000) {
      result[key] = sample.normalized_value!
    }
  }
  return result
}
