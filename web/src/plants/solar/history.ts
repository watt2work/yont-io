import type { ChartSample } from '../../api'

export interface TracePoint { x: number; y: number }

// A quality break or a gap longer than the twin's meter freshness window splits the trace.
export function historyRuns(samples: ChartSample[], unit: string, start: number, end: number, source?: string) {
  const records = new Map<string, ChartSample>()
  for (const sample of samples) {
    const time = Date.parse(sample.source_time)
    if (!Number.isFinite(time) || time < start || time > end || source && sample.source !== source) continue
    const key = JSON.stringify([sample.source, sample.epoch, sample.record_id])
    if (!records.has(key) || records.get(key)!.revision < sample.revision) records.set(key, sample)
  }
  const ordered = [...records.values()].sort((a,b) => Date.parse(a.source_time) - Date.parse(b.source_time))
  const selectedSource = source ?? ordered.at(-1)?.source
  const runs: TracePoint[][] = []
  let previous = -Infinity
  for (const sample of ordered) {
    if (sample.source !== selectedSource) continue
    if (sample.withdrawn || sample.quality?.toLowerCase() !== 'good' ||
        sample.normalized_unit !== unit || !Number.isFinite(sample.normalized_value)) {
      previous = -Infinity
      continue
    }
    const x = Date.parse(sample.source_time)
    if (x - previous > 60000) runs.push([])
    runs[runs.length - 1].push({ x, y: sample.normalized_value! })
    previous = x
  }
  return runs
}
