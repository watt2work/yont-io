import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { ref } from 'vue'
import { readOn } from '../src/plants/transformer/live'

// useLoad keeps its data on refresh() and drops it when only its inputs change (src/context.ts).
const loader = (loading = false) => {
  const calls = { refresh: 0 }
  return { calls, load: { loading: ref(loading), refresh: () => { calls.refresh++ } } }
}

test('moving on to the newest records refreshes the read, so the shown records stay until new ones come', () => {
  const clock = ref(0)
  const { calls, load } = loader()
  readOn(clock, load)
  expect(clock.value).toBeGreaterThan(0)
  expect(calls.refresh).toBe(1)
})

test('a read already under way is left to finish', () => {
  const clock = ref(0)
  const { calls, load } = loader(true)
  readOn(clock, load)
  expect(clock.value).toBe(0)
  expect(calls.refresh).toBe(0)
})

test('the transformer view moves on with readOn, not by moving its clock alone', () => {
  const source = readFileSync(new URL('../src/plants/transformer/TransformerTwin.vue', import.meta.url), 'utf8')
  const timer = source.slice(source.indexOf('function refresh()'), source.indexOf('onMounted('))
  expect(timer).toContain('readOn(clock, load)')
  expect(timer).not.toMatch(/clock\.value\s*=/)
})
