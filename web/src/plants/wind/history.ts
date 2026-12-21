import type { ChartSample } from '../../api'

export type HistoryPoint = { time: number; value: number }

export function historyWindow(samples: ChartSample[], start: number, end: number, unit: string, requestedSource?: string) {
  const inWindow = samples.filter(s => !s.withdrawn && Date.parse(s.source_time) >= start && Date.parse(s.source_time) <= end)
    .sort((a,b) => Date.parse(a.source_time) - Date.parse(b.source_time) || a.revision - b.revision)
  const source = requestedSource || inWindow.at(-1)?.source
  const rows = inWindow.filter(s => s.source === source)
  const segments: HistoryPoint[][] = []
  const points: HistoryPoint[] = []
  let previous: ChartSample | undefined
  for (const sample of rows) {
    const value = sample.normalized_value
    if (sample.quality?.toLowerCase() !== 'good' || sample.normalized_unit !== unit || !Number.isFinite(value)) {
      previous = undefined
      continue
    }
    const time = Date.parse(sample.source_time)
    if (!previous || sample.epoch !== previous.epoch || time - Date.parse(previous.source_time) > 60000) segments.push([])
    const point = { time, value: value! }
    segments[segments.length - 1].push(point)
    points.push(point)
    previous = sample
  }
  return { source, total: rows.length, points, segments }
}
