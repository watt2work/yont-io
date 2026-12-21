import { expect, test } from '@playwright/test'
import {
  applyFilters,
  buildTraces,
  cadence,
  correlation,
  deviations,
  fingerprint,
  rawTraces,
  regression,
  search,
  similar,
  statistics,
  valueAt,
} from '../src/trend/analysis'
import { formula } from '../src/trend/formula'
import { newSearch, newTag, type Item, type Payload, type Trace } from '../src/trend/model'
const trace = (id: string, values: (number | null)[]): Trace => {
  const points = values.map((v, i) => ({ t: i * 1000, v }))
  return { id, name: id, source: 'historian', unit: 'MW', points, cadence: cadence(points) }
}
const item = <P extends Payload>(id: string, payload: P): Item<P> => ({
  id,
  name: id,
  owner: 'operator',
  revision: 1,
  shared: false,
  updated_at: '',
  payload,
})
test('arithmetic, time-weighted aggregation, gaps, regression and units', () => {
  const a = trace('a', [0, 1, 2, 3, 4, null, 6]),
    b = trace('b', [3, 5, 7, 9, 11, 13, 15]),
    p = { start: 0, end: 6000 }
  expect(formula('-2^2 + 2^3^2 + clamp(A,0,4)', 1)([9])).toBe(512)
  expect(() => formula('A + B', 1)).toThrow()
  expect(() => formula('A.something()', 1)).toThrow()
  expect(valueAt(a, 1500)).toBe(1.5)
  expect(valueAt(a, 4500)).toBeNull()
  const calc = buildTraces(
    [a, b],
    [
      item('sum', { ...newTag(), inputs: ['a', 'b'], formula: 'A+B' }),
      item('mean', { ...newTag(), mode: 'aggregation', inputs: ['a'], seconds: 2 }),
    ],
  )
  expect(calc.find((t) => t.id === 'sum')?.points[2].v).toBe(9)
  expect(calc.find((t) => t.id === 'mean')?.points.map((p) => p.v)).toEqual([null, null, 1, 2, 3, null, null])
  const coefs = regression(b, [a], p)!
  expect(coefs[0]).toBeCloseTo(3)
  expect(coefs[1]).toBeCloseTo(2)
  expect(regression(b, [a, a], p)).toBeNull()
  expect(correlation(a, b, p, 0).r).toBeCloseTo(1)
  const base = {
    source: 'z',
    record_id: 'x',
    source_time: '2026-01-01T00:00:00Z',
    quality: 'good',
    normalized_unit: 'MW',
    normalized_value: 4,
    revision: 1,
  }
  const rows = rawTraces('P', [
    base,
    { ...base, revision: 2, withdrawn: true },
    { ...base, source: 'y', normalized_unit: 'kW' },
  ])
  expect(rows).toHaveLength(2)
  expect(rows.find((r) => r.source === 'z')?.points[0].v).toBeNull()
})
test('searches, exclusion filters and envelope deviations use the same valid samples', () => {
  const a = trace('a', [0, 2, 3, null, 4, 0, 1, 1]),
    b = trace('b', [1, 1, 1, 1, 1, 1, 1, 1]),
    p = { start: 0, end: 7000 }
  const q = { ...newSearch(), tag: 'a', low: 1, duration: 1 }
  expect(
    search({ ...q, conditions: [{ tag: 'b', operator: 'gt', low: 10, high: 20 }], join: 'and' }, [a, b], [], p, p),
  ).toEqual([])
  expect(search(q, [a, b], [], p, p)).toEqual([{ start: 1000, end: 2000 }])
  const missing = trace('a', Array(8).fill(null))
  const offset = { ...b, points: b.points.map((v) => ({ ...v, t: v.t + 500 })) }
  const alternative = {
    ...q,
    join: 'or' as const,
    conditions: [{ tag: 'b', operator: 'gt' as const, low: 0, high: 2 }],
  }
  expect(search(alternative, [missing, offset], [], p, p)).toEqual([{ start: 500, end: 7000 }])
  expect(search(alternative, [offset], [], p, p)).toEqual([{ start: 500, end: 6500 }])
  expect(search({ ...q, mode: 'step', low: 0, high: 1 }, [a], [], p, p)).toEqual([{ start: 5000, end: 6000 }])
  expect(
    search({ ...q, mode: 'area', other: 'b', operator: 'inside', high: 3, yLow: 0, yHigh: 2 }, [a, b], [], p, p),
  ).toHaveLength(2)
  const filtered = applyFilters([a], [{ kind: 'filter', action: 'exclude', search: q, period: null }], [], p, p)
  expect(statistics(filtered[0], p).count).toBe(5)
  const bands = fingerprint(
    item('ref', { kind: 'fingerprint', tags: ['a'], periods: [{ start: 0, end: 2000 }], tolerance: 0 }),
    { start: 5000, end: 7000 },
    () => [a],
  )
  expect(deviations(bands[0], a)).toEqual({ checked: 3, outside: 2 })
})
test('historical analogues require a separate measured continuation before the focus period', () => {
  const a = trace(
    'cycle',
    Array.from({ length: 90 }, (_, i) => [1, 4, 8, 3, 1, 0, 2, 2, 2, 2][i % 10]),
  )
  const ref = { start: 70000, end: 74000 },
    ctx = { start: 0, end: 89000 }
  const matches = similar([a], ref, ctx, 99, 3, true, 1000)
  expect(matches).toHaveLength(3)
  for (const m of matches) {
    expect(m.end + 1000).toBeLessThan(ref.start)
    expect(m.score!).toBeCloseTo(100)
  }
  expect(similar([a], { start: 0, end: 4000 }, ctx, 5, 3, true, 1000)).toEqual([])
  expect(similar([trace('bad', Array(90).fill(null))], ref, ctx, 5, 3, true, 1000)).toEqual([])
})
