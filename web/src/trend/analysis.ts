import type { ChartSample } from '../api'
import { formula } from './formula'
import {
  span,
  type Band,
  type Condition,
  type EventMark,
  type Filter,
  type Fingerprint,
  type Item,
  type Match,
  type Period,
  type Point,
  type Search,
  type Tag,
  type Trace,
} from './model'

export function cadence(points: Point[]) {
  const steps = points
    .slice(1)
    .map((p, i) => p.t - points[i].t)
    .filter((v) => v > 0)
    .sort((a, b) => a - b)
  return steps[Math.floor((steps.length - 1) / 2)] || 0
}
export function rawTraces(name: string, samples: ChartSample[]): Trace[] {
  const groups = new Map<string, Map<number, ChartSample>>()
  for (const row of samples) {
    const t = Date.parse(row.source_time)
    if (!Number.isFinite(t)) continue
    const key = JSON.stringify([name, row.source, row.normalized_unit || ''])
    const times = groups.get(key) || new Map<number, ChartSample>()
    if (!times.has(t) || times.get(t)!.revision < row.revision) times.set(t, row)
    groups.set(key, times)
  }
  return [...groups].map(([id, rows]) => {
    const [, source, unit] = JSON.parse(id) as string[]
    const points = [...rows]
      .sort(([a], [b]) => a - b)
      .map(([t, r]) => ({
        t,
        v:
          !r.withdrawn && r.quality?.toLowerCase() === 'good' && Number.isFinite(r.normalized_value)
            ? r.normalized_value
            : null,
      }))
    return { id, name, source, unit, points, cadence: cadence(points) }
  })
}
export function lowerBound(points: Point[], t: number) {
  let a = 0,
    b = points.length
  while (a < b) {
    const m = (a + b) >>> 1
    if (points[m].t < t) a = m + 1
    else b = m
  }
  return a
}
export function valueAt(trace: Trace, t: number): number | null {
  const i = lowerBound(trace.points, t),
    b = trace.points[i],
    a = trace.points[i - 1]
  if (b?.t === t) return b.v
  if (!a || !b || a.v == null || b.v == null || b.t - a.t > trace.cadence * 1.8) return null
  return a.v + ((b.v - a.v) * (t - a.t)) / (b.t - a.t)
}
export const within = (t: number, p: Period) => t >= p.start && t <= p.end
export function inPeriod(trace: Trace, period: Period) {
  return trace.points.slice(lowerBound(trace.points, period.start), lowerBound(trace.points, period.end + 1))
}
export function statistics(trace: Trace, period: Period) {
  const points = inPeriod(trace, period),
    values = points.flatMap((p) => (p.v == null ? [] : [p.v]))
  const mean = values.length ? values.reduce((a, b) => a + b, 0) / values.length : null
  return {
    total: points.length,
    count: values.length,
    min: values.length ? Math.min(...values) : null,
    max: values.length ? Math.max(...values) : null,
    mean,
    sd: mean == null ? null : Math.sqrt(values.reduce((v, x) => v + (x - mean) ** 2, 0) / values.length),
  }
}

// Prefix integrals and sliding extrema keep long moving windows linear apart from boundary lookups.
function aggregateSeries(source: Trace, cfg: Tag): Point[] {
  const points = source.points,
    area = [0],
    breaks = [0]
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1],
      b = points[i],
      dt = b.t - a.t
    const bad = a.v == null || b.v == null || dt > source.cadence * 1.8
    breaks[i] = breaks[i - 1] + Number(bad)
    area[i] = area[i - 1] + (bad ? 0 : ((a.v! + b.v!) * 0.5 * dt) / 1000)
  }
  const minima: number[] = [],
    maxima: number[] = []
  let next = 0,
    minHead = 0,
    maxHead = 0
  function integralAt(t: number, i: number, v: number) {
    if (points[i].t === t) return area[i]
    const a = points[i - 1]
    return area[i - 1] + ((a.v! + v) * 0.5 * (t - a.t)) / 1000
  }
  return points.map((p) => {
    const width = cfg.seconds * 1000,
      left = p.t - (cfg.direction === 'forward' ? 0 : cfg.direction === 'center' ? width / 2 : width),
      right = left + width
    while (next < points.length && points[next].t <= right) {
      const value = points[next].v
      if (value != null) {
        while (minima.length > minHead && points[minima.at(-1)!].v! >= value) minima.pop()
        while (maxima.length > maxHead && points[maxima.at(-1)!].v! <= value) maxima.pop()
        minima.push(next)
        maxima.push(next)
      }
      next++
    }
    while (minHead < minima.length && points[minima[minHead]].t < left) minHead++
    while (maxHead < maxima.length && points[maxima[maxHead]].t < left) maxHead++
    const a = valueAt(source, left),
      b = valueAt(source, right)
    if (a == null || b == null) return { t: p.t, v: null }
    const i = lowerBound(points, left),
      j = lowerBound(points, right)
    if (breaks[j] !== breaks[points[i].t === left ? i : i - 1]) return { t: p.t, v: null }
    const min = Math.min(a, b, points[minima[minHead]]?.v ?? Infinity),
      max = Math.max(a, b, points[maxima[maxHead]]?.v ?? -Infinity)
    const integral = integralAt(right, j, b) - integralAt(left, i, a)
    return {
      t: p.t,
      v: { min, max, range: max - min, delta: b - a, integral, mean: integral / cfg.seconds }[cfg.op],
    }
  })
}
export function buildTraces(raw: Trace[], definitions: Item<Tag>[], period?: Period) {
  const result = new Map(raw.map((r) => [r.id, r]))
  const defs = new Map(definitions.map((d) => [d.id, d]))
  const visiting = new Set<string>()
  function resolve(id: string): Trace | undefined {
    if (result.has(id)) return result.get(id)
    const item = defs.get(id)
    if (!item || visiting.has(id) || visiting.size > 24) return
    visiting.add(id)
    const cfg = item.payload,
      sources = cfg.inputs.map(resolve)
    let points: Point[] = []
    if (cfg.mode === 'import' || cfg.mode === 'custom') {
      points = cfg.points
        .filter(([t]) => !period || within(t, period))
        .map(([t, v]) => ({ t, v }))
        .sort((a, b) => a.t - b.t)
    } else if (sources[0] && sources.every((r): r is Trace => !!r)) {
      const base = sources[0]
      let run: ((args: number[]) => number) | undefined
      if (cfg.mode === 'formula') {
        try {
          run = formula(cfg.formula, sources.length)
        } catch {
          /* invalid or unavailable definition */
        }
      }
      points =
        cfg.mode === 'aggregation'
          ? aggregateSeries(base, cfg)
          : base.points.map((p) => {
              if (p.v == null) return { t: p.t, v: null }
              const args = sources.map((s) => valueAt(s, p.t))
              if (!args.every((x): x is number => x != null)) return { t: p.t, v: null }
              const v =
                cfg.mode === 'prediction' && cfg.coefficients.length === args.length + 1
                  ? args.reduce((v, x, i) => v + x * cfg.coefficients[i + 1], cfg.coefficients[0])
                  : run?.(args)
              return { t: p.t, v: typeof v === 'number' && Number.isFinite(v) ? v : null }
            })
    }
    visiting.delete(id)
    const trace = { id, name: item.name, source: cfg.mode, unit: cfg.unit, points, cadence: cadence(points) }
    result.set(id, trace)
    return trace
  }
  for (const def of definitions) resolve(def.id)
  return [...result.values()]
}

// Centering avoids numerical instability when process variables have a large offset.
export function regression(target: Trace, inputs: Trace[], period: Period) {
  if (!inputs.length || inputs.length > 3) return null
  const rows = inPeriod(target, period).flatMap((p) => {
    const row = [...inputs.map((s) => valueAt(s, p.t)), p.v]
    return row.every((v): v is number => v != null) ? [row] : []
  })
  if (rows.length < inputs.length + 2) return null
  const n = inputs.length,
    means = rows[0].map((_, i) => rows.reduce((s, row) => s + row[i], 0) / rows.length)
  const scales = means
    .slice(0, n)
    .map((mu, i) => Math.sqrt(rows.reduce((s, row) => s + (row[i] - mu) ** 2, 0) / rows.length))
  if (scales.some((x) => !x)) return null
  const norm = rows.map((row) => row.map((x, i) => (x - means[i]) / (scales[i] || 1)))
  const matrix = inputs.map((_, i) =>
    Array.from({ length: n + 1 }, (_, j) => norm.reduce((s, row) => s + row[i] * row[j], 0)),
  )
  for (let i = 0; i < n; i++) {
    let pivot = i
    for (let j = i + 1; j < n; j++) if (Math.abs(matrix[j][i]) > Math.abs(matrix[pivot][i])) pivot = j
    ;[matrix[i], matrix[pivot]] = [matrix[pivot], matrix[i]]
    const divisor = matrix[i][i]
    if (Math.abs(divisor) < 1e-9) return null
    matrix[i] = matrix[i].map((v) => v / divisor)
    for (let j = 0; j < n; j++)
      if (j !== i) {
        const factor = matrix[j][i]
        matrix[j] = matrix[j].map((v, k) => v - factor * matrix[i][k])
      }
  }
  const coefs = matrix.map((row, i) => row[n] / scales[i])
  return [means[n] - coefs.reduce((s, c, i) => s + c * means[i], 0), ...coefs]
}
function pearson(xs: number[], ys: number[]) {
  if (xs.length < 3) return null
  const avg = (arr: number[]) => arr.reduce((a, b) => a + b, 0) / arr.length,
    a = avg(xs),
    b = avg(ys)
  let ab = 0,
    aa = 0,
    bb = 0
  for (let i = 0; i < xs.length; i++) {
    const x = xs[i] - a,
      y = ys[i] - b
    ab += x * y
    aa += x * x
    bb += y * y
  }
  return aa > 0 && bb > 0 ? Math.max(-1, Math.min(1, ab / Math.sqrt(aa * bb))) : null
}
export function correlation(a: Trace, b: Trace, p: Period, lag: number) {
  const x: number[] = [],
    y: number[] = []
  for (const v of inPeriod(a, p)) {
    if (!within(v.t + lag, p)) continue
    const w = valueAt(b, v.t + lag)
    if (v.v != null && w != null) {
      x.push(v.v)
      y.push(w)
    }
  }
  return { r: pearson(x, y), pairs: x.length }
}
const missingIntervals = new WeakMap<Point[], number[]>()
function vector(trace: Trace, p: Period) {
  let breaks = missingIntervals.get(trace.points)
  if (!breaks) {
    breaks = [0]
    for (let i = 1; i < trace.points.length; i++) {
      const a = trace.points[i - 1],
        b = trace.points[i]
      breaks.push(breaks[i - 1] + Number(a.v == null || b.v == null || b.t - a.t > trace.cadence * 1.8))
    }
    missingIntervals.set(trace.points, breaks)
  }
  const a = lowerBound(trace.points, p.start),
    b = lowerBound(trace.points, p.end)
  const from = trace.points[a]?.t === p.start ? a : a - 1
  if (from < 0 || b >= trace.points.length || breaks[from] !== breaks[b]) return null
  const v = Array.from({ length: 20 }, (_, i) => valueAt(trace, p.start + (span(p) * i) / 19))
  return v.every((x): x is number => x != null) ? v : null
}
export function similar(
  traces: Trace[],
  reference: Period,
  context: Period,
  threshold: number,
  count: number,
  shape: boolean,
  future = 0,
) {
  if (
    !traces.length ||
    span(reference) <= 0 ||
    traces.some((t) => inPeriod(t, reference).filter((p) => p.v != null).length < 3)
  )
    return []
  const wanted = traces.map((t) => vector(t, reference))
  if (wanted.some((v) => !v)) return []
  const candidates: Match[] = []
  for (const p of inPeriod(traces[0], context)) {
    const period = { start: p.t, end: p.t + span(reference) }
    if (
      period.end + future > context.end ||
      (future
        ? period.end + future >= reference.start
        : period.start <= reference.end && period.end >= reference.start)
    )
      continue
    let total = 0,
      valid = true
    for (const [i, trace] of traces.entries()) {
      const a = wanted[i]!,
        b = vector(trace, period)
      if (!b || (future && !vector(trace, { start: period.end, end: period.end + future }))) {
        valid = false
        break
      }
      const rms = Math.sqrt(a.reduce((sum, x, j) => sum + (x - b[j]) ** 2, 0) / a.length)
      const scale = Math.max(
        Math.max(...a) - Math.min(...a),
        Math.abs(a.reduce((x, y) => x + y, 0) / a.length) * 0.03,
        1e-9,
      )
      const r = shape ? pearson(a, b) : null
      total += r == null ? Math.max(0, 1 - rms / scale) : Math.max(0, r)
    }
    const score = (total / traces.length) * 100
    if (valid && score >= threshold) candidates.push({ ...period, score })
  }
  const matches: Match[] = []
  for (const m of candidates.sort((a, b) => b.score! - a.score!)) {
    if (matches.every((p) => m.end < p.start || m.start > p.end)) matches.push(m)
    if (matches.length >= count) break
  }
  return matches
}
export function search(cfg: Search, traces: Trace[], events: EventMark[], scope: Period, focus: Period): Match[] {
  if (cfg.mode === 'context') {
    const needle = cfg.text.trim().toLocaleLowerCase()
    const signal = traces.find((trace) => trace.id === cfg.tag)?.name
    return events
      .filter(
        (e) =>
          e.end >= scope.start &&
          e.start <= scope.end &&
          (!cfg.tag || e.tag === cfg.tag || e.tag === signal) &&
          [e.title, e.detail, e.category].some((x) => x.toLocaleLowerCase().includes(needle)),
      )
      .map((e) => ({ ...e, start: Math.max(scope.start, e.start), end: Math.min(scope.end, e.end) }))
  }
  const a = traces.find((t) => t.id === cfg.tag),
    b = traces.find((t) => t.id === cfg.other)
  if (cfg.mode === 'similarity')
    return a ? similar([a], cfg.reference || focus, scope, cfg.score, 100, cfg.shape) : []
  const matches: Match[] = []
  if (cfg.mode === 'step') {
    if (!a || cfg.low === cfg.high) return []
    const points = inPeriod(a, scope)
    for (let i = 1; i < points.length; i++) {
      const before = points[i - 1],
        after = points[i]
      if (before.v === cfg.low && after.v === cfg.high && after.t - before.t <= a.cadence * 1.8)
        matches.push({ start: before.t, end: after.t })
    }
    return matches
  }
  const compared = (v: number, c: Condition) =>
    c.operator === 'gt'
      ? v > c.low
      : c.operator === 'lt'
        ? v < c.low
        : c.operator === 'outside'
          ? v < c.low || v > c.high
          : v >= c.low && v <= c.high
  const conditions = [cfg, ...(cfg.conditions || [])].map((c) => ({
    c,
    trace: traces.find((t) => t.id === c.tag),
  }))
  const sources = cfg.mode === 'area' ? [a, b] : conditions.map(({ trace }) => trace)
  const times = new Set<number>()
  for (const trace of new Set(sources)) {
    if (trace) for (const p of inPeriod(trace, scope)) times.add(p.t)
  }
  function matchesAt(time: number) {
    if (cfg.mode === 'area') {
      const x = a ? valueAt(a, time) : null,
        y = b ? valueAt(b, time) : null
      if (x == null || y == null) return false
      const inside = x >= cfg.low && x <= cfg.high && y >= cfg.yLow && y <= cfg.yHigh
      return cfg.operator === 'outside' ? !inside : inside
    }
    const test = ({ c, trace }: (typeof conditions)[number]) => {
      const value = trace ? valueAt(trace, time) : null
      return value != null && compared(value, c)
    }
    return cfg.join === 'or' ? conditions.some(test) : conditions.every(test)
  }
  let open: Period | undefined
  function close() {
    if (open && span(open) >= cfg.duration * 1000) matches.push(open)
    open = undefined
  }
  for (const t of [...times].sort((x, y) => x - y)) {
    if (!matchesAt(t)) {
      close()
      continue
    }
    // Never join a match across an unobserved interval, including gaps between sources.
    if (open && !matchesAt((open.end + t) / 2)) close()
    if (open) open.end = t
    else open = { start: t, end: t }
  }
  close()
  return matches
}
export function intersectPeriods(a: Period[], b: Period[]): Period[] {
  const out: Period[] = []
  let i = 0,
    j = 0
  while (i < a.length && j < b.length) {
    const start = Math.max(a[i].start, b[j].start),
      end = Math.min(a[i].end, b[j].end)
    if (start <= end) out.push({ start, end })
    if (a[i].end < b[j].end) i++
    else j++
  }
  return out
}
export function complement(periods: Period[], bounds: Period) {
  const out: Period[] = []
  let cursor = bounds.start
  for (const p of periods) {
    if (p.start > cursor) out.push({ start: cursor, end: Math.min(bounds.end, p.start - 1) })
    cursor = Math.max(cursor, p.end + 1)
  }
  if (cursor <= bounds.end) out.push({ start: cursor, end: bounds.end })
  return out
}
export function filterPeriods(
  traces: Trace[],
  filters: Filter[],
  events: EventMark[],
  context: Period,
  focus: Period,
) {
  let allowed = [context]
  for (const f of filters) {
    const found = f.period ? [f.period] : f.search ? search(f.search, traces, events, context, focus) : []
    const merged: Period[] = []
    for (const p of found.slice().sort((a, b) => a.start - b.start)) {
      const start = Math.max(context.start, p.start),
        end = Math.min(context.end, p.end)
      if (start > end) continue
      const last = merged.at(-1)
      if (last && start <= last.end + 1) last.end = Math.max(last.end, end)
      else merged.push({ start, end })
    }
    allowed = intersectPeriods(allowed, f.action === 'include' ? merged : complement(merged, context))
  }
  return allowed
}
export function maskTraces(traces: Trace[], allowed: Period[]): Trace[] {
  return traces.map((trace) => {
    let i = 0,
      lastRegion = -1
    const points: Point[] = []
    for (const p of trace.points) {
      while (i < allowed.length && allowed[i].end < p.t) i++
      const inside = i < allowed.length && within(p.t, allowed[i])
      if (inside && lastRegion >= 0 && i !== lastRegion && points.at(-1)?.v != null) {
        const gap = allowed[lastRegion].end + 1
        if (gap < p.t) points.push({ t: gap, v: null })
      }
      points.push(inside ? p : { t: p.t, v: null })
      if (inside) lastRegion = i
    }
    return { ...trace, points }
  })
}
export function applyFilters(
  traces: Trace[],
  filters: Filter[],
  events: EventMark[],
  context: Period,
  focus: Period,
) {
  return filters.length ? maskTraces(traces, filterPeriods(traces, filters, events, context, focus)) : traces
}
export function fingerprint(item: Item<Fingerprint>, focus: Period, history: (period: Period) => Trace[]): Band[] {
  return item.payload.tags.map((tag) => {
    const series = item.payload.periods.map((p) => ({ p, s: history(p).find((t) => t.id === tag) }))
    const points = Array.from({ length: 81 }, (_, i) => {
      const fraction = i / 80,
        t = focus.start + fraction * span(focus)
      const values = series.flatMap(({ p, s }) => {
        const v = s && valueAt(s, p.start + fraction * span(p))
        return v != null ? [v] : []
      })
      if (!values.length) return { t, low: null, high: null }
      const lo = Math.min(...values),
        hi = Math.max(...values),
        pad = (Math.max(Math.abs(lo), Math.abs(hi)) * item.payload.tolerance) / 100
      return { t, low: lo - pad, high: hi + pad }
    })
    return { id: item.id, tag, name: item.name, points }
  })
}
export function deviations(band: Band, trace: Trace) {
  let checked = 0,
    outside = 0
  const low: Trace = {
    ...trace,
    points: band.points.map((p) => ({ t: p.t, v: p.low })),
    cadence: band.points[1].t - band.points[0].t,
  }
  const high = { ...low, points: band.points.map((p) => ({ t: p.t, v: p.high })) }
  for (const p of trace.points) {
    const lo = valueAt(low, p.t),
      hi = valueAt(high, p.t)
    if (p.v == null || lo == null || hi == null) continue
    checked++
    if (p.v < lo || p.v > hi) outside++
  }
  return { checked, outside }
}
