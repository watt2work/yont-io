import { expect, test } from '@playwright/test'
import { cases, findCases, mixCases, technologies } from '../src/artifacts/scenarios/catalog'
import { exercises } from '../src/artifacts/hydro-exercises'

test('Artifacts cases have independent bilingual content and technology-based names', () => {
  expect(technologies.map(tech => [tech.id, tech.items.length])).toEqual([
    ['HYD',17], ['PV',15], ['WIND',17], ['CCGT',18], ['CFB',12],
  ])
  expect(new Set([...cases, ...exercises].map(item => item.id)).size).toBe(83)
  for (const item of cases) {
    expect(item.id).toMatch(new RegExp('^' + item.technology + '-[A-Z]+$'))
    expect(item.readings).toHaveLength(2)
    expect(item.readings.some(row => row.reference !== row.sample)).toBe(true)
    for (const row of item.readings) {
      expect([row.reference, row.sample].every(Number.isFinite)).toBe(true)
      expect(row.label.tr && row.label.en).toBeTruthy()
    }
  }
  for (const lang of ['tr','en'] as const) {
    const names = [...cases.map(item => item.label[lang]), ...exercises.map(item => item.title[lang])]
    expect(new Set(names).size).toBe(83)
    expect(names.every(name => name.includes(' · '))).toBe(true)
    for (const field of ['question','check'] as const) {
      const texts = cases.map(item => item[field][lang])
      expect(new Set(texts).size).toBe(79)
      expect(texts.every(text => text.length > 30)).toBe(true)
    }
    const text = cases.flatMap(item => [item.label[lang], item.question[lang], item.check[lang]]).join(' ')
    expect(text).not.toMatch(/sunum|slayt|presentation|slide deck|field.reported|sahadan bildirilen|\b(?:C\d\d|(?:WT|PV|CCGT|TC)-\d\d)\b/i)
  }
})

test('Artifacts interleaves technologies and shuffles only the matches without changing identities', () => {
  const initial = mixCases(cases)
  expect(new Set(initial.slice(0,5).map(item => item.technology)).size).toBe(5)
  expect(initial).toHaveLength(79)
  expect(new Set(initial)).toEqual(new Set(cases))
  for (const items of [initial, ...technologies.map(tech => findCases(tech.id, '')), initial.slice(0, 2)]) {
    const snapshot = items.slice()
    const mixed = mixCases(items, items[0].id)
    expect(mixed[0]).not.toBe(items[0])
    expect(mixed).toHaveLength(items.length)
    expect(new Set(mixed)).toEqual(new Set(items))
    expect(items).toEqual(snapshot)
  }
  expect(mixCases([])).toEqual([])
  expect(mixCases([initial[0]], initial[0].id)).toEqual([initial[0]])
  expect(mixCases(cases)).toEqual(initial)
})

test('Artifacts search accepts either language, technology codes, readings and unaccented Turkish', () => {
  const ids = (term: string) => findCases('',term).map(item => item.id)
  expect(ids('  hes  IZGARADA ')).toEqual(['HYD-RACK'])
  expect(ids('GÜNEŞ DİZİ akimi')).toEqual(['PV-STRING'])
  expect(ids('screen level')).toContain('HYD-RACK')
  expect(ids('ruzgar')).toEqual(ids('rüzgâr'))
  for (const tech of technologies) {
    expect(ids(tech.short.tr)).toEqual(findCases(tech.id,'').map(item => item.id))
  }
  expect(ids('cfb-bed')).toEqual(['CFB-BED'])
  expect(findCases('PV','hyd-rack')).toEqual([])
  expect(ids('    ')).toHaveLength(79)
})
