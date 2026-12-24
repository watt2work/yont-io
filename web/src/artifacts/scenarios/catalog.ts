import { combinedCycle } from './combined-cycle'
import { both } from './definition'
import { fluidizedBed } from './fluidized-bed'
import { hydro } from './hydro'
import { solar } from './solar'
import { wind } from './wind'

export const technologies = [
  { id: 'HYD', name: both('Hidroelektrik', 'Hydropower'), short: both('HES', 'Hydro'), items: hydro },
  { id: 'PV', name: both('Güneş PV', 'Solar PV'), short: both('GES', 'Solar PV'), items: solar },
  { id: 'WIND', name: both('Rüzgâr', 'Wind'), short: both('RES', 'Wind'), items: wind },
  { id: 'CCGT', name: both('CCGT · Kombine çevrim', 'CCGT · Combined cycle'), short: both('CCGT', 'CCGT'), items: combinedCycle },
  { id: 'CFB', name: both('CFB · Akışkan yatak', 'CFB · Fluidized bed'), short: both('CFB', 'CFB'), items: fluidizedBed },
] as const

export type Technology = typeof technologies[number]['id']

const normalize = (value: string) => value.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replaceAll('ı', 'i')
// Match short codes as a whole so e.g. "RES" does not match "pressure".
const codes = new Map(technologies.flatMap(tech =>
  [tech.id, tech.short.tr].map(code => [normalize(code), tech.id] as const)
))

export const cases = technologies.flatMap(({ id: technology, short, name, items }) =>
  items.map(({ key, title, readings, question, check }) => {
    const id = technology + '-' + key
    const label = both(short.tr + ' · ' + title.tr, short.en + ' · ' + title.en)
    const terms = [name, label, ...readings.map(row => row.label)]
    const search = normalize([id, ...terms.flatMap(term => [term.tr, term.en])].join(' '))
    return { id, technology, label, readings, question, check, search }
  })
)

export type TechnologyCase = typeof cases[number]

export function findCases(technology: Technology | '', query: string) {
  const words = normalize(query).trim().split(/\s+/)
  return cases.filter(item => (!technology || item.technology === technology)
    && words.every(word => codes.has(word) ? codes.get(word) === item.technology : item.search.includes(word)))
}

function shuffle<T>(items: T[]) {
  for (let i = items.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    const other = items[j]
    items[j] = items[i]
    items[i] = other
  }
}

// Spread each technology over the whole list, even when the groups differ in size.
// Only an explicit shuffle changes the initial order. Never shuffle the source arrays.
export function mixCases(items: TechnologyCase[], previousId?: string) {
  const groups = technologies.map(tech => items.filter(item => item.technology === tech.id))
  if (previousId) {
    shuffle(groups)
    for (const group of groups) shuffle(group)
  }
  const mixed = groups.flatMap(group => group.map((item, index) => ({ item, rank: index / group.length })))
    .sort((a, b) => a.rank - b.rank)
    .map(entry => entry.item)
  if (mixed.length > 1 && mixed[0].id === previousId) return [...mixed.slice(1), mixed[0]]
  return mixed
}
