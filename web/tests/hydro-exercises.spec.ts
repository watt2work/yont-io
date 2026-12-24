import { expect, test } from '@playwright/test'
import { exercises } from '../src/artifacts/hydro-exercises'

test('new hydro examples are sourced and reproduce their stated baseline and boundaries', () => {
  expect(new Set(exercises.map(item => item.id)).size).toBe(4)
  for (const item of exercises) {
    expect(new URL(item.url).protocol).toBe('https:')
    for (const lang of ['tr','en'] as const) expect(item.assumption[lang].length).toBeGreaterThan(30)
  }
  expect(exercises.map(item => Number(item.solve(item.fields.map(field => field.start)).toFixed(2))))
    .toEqual([60,-64800,1000.62,37.5])
  expect(exercises[1].solve([4,4])).toBe(0)
  expect(exercises[2].solve([0,90])).toBe(0)
  expect(exercises[3].solve([7200])).toBe(100)
})
