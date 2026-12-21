import { request } from '../api'

export type Site = { id: string; name: string }
export const fields = {
  name: 'Tag adı', descriptor: 'Açıklama', instrument_tag: 'Enstrüman tagi', equipment: 'Ekipman',
  source: 'Kaynak', unit: 'Mühendislik birimi', comment: 'Yorum', condition: 'Koşul',
}
export const modes = { contains: 'İçerir', exact: 'Tam eşleşme', starts: 'İle başlar', ends: 'İle biter' }
export const retrieval = { interpolated: 'Enterpolasyon', time_weighted: 'Zaman ağırlıklı', raw: 'Kayıtlı (ham)' }
export type Field = keyof typeof fields
export type MatchMode = keyof typeof modes
export type Filters = Partial<Record<Field, { text: string; mode: MatchMode }>>
export type Mode = keyof typeof retrieval
export type Tag = {
  id: string; name: string; equipment_id: string; equipment_name: string; source: string; unit: string
  descriptor: string; instrument_tag: string; active: boolean
}
export type SelectedTag = Tag & { site: string; plant: string; database: string }
export type SavedSearch = { id: string; name: string; site: string | null; visibility: 'personal'|'shared'; filters: Filters; owner: string; mine: boolean }
export type Reading = { time: string; value: number | null; unit: string; quality: string; record_id?: string; epoch?: string; revision?: number }
export type TagSeries = { tag: SelectedTag; rows: Reading[] }
export type Query = { start: string; end: string; mode: Mode; interval: string }
export type Result = Query & { series: TagSeries[] }
export const tagKey = (tag: SelectedTag) => tag.site + '/' + tag.id
export const validValue = (r: Reading) => r.quality.toLowerCase() === 'good' && r.value != null && Number.isFinite(r.value)
export const tagContext = (tag: SelectedTag) => [tag.plant, tag.database, tag.equipment_id, tag.source].join(' · ')

export async function fetchTags(tags: SelectedTag[], query: Query, signal: AbortSignal): Promise<Result> {
  const groups = new Map<string, SelectedTag[]>()
  for (const tag of tags) {
    if (!groups.has(tag.site)) groups.set(tag.site, [])
    groups.get(tag.site)!.push(tag)
  }
  const responses = await Promise.all([...groups].map(async ([site, entries]) => {
    const response = await request<{series: {id: string; rows: Reading[]}[]}>('/dataport/query', 'POST',
      { ...query, tags: entries.map(tag => tag.id) }, signal, site)
    const rows = new Map(response.series.map(s => [s.id, s.rows]))
    return entries.map(tag => {
      const found = rows.get(tag.id)
      if (!found) throw new Error('Incomplete historian response')
      return { tag, rows: found }
    })
  }))
  const order = new Map(tags.map((tag, i) => [tagKey(tag), i]))
  return { ...query, series: responses.flat().sort((a, b) => order.get(tagKey(a.tag))! - order.get(tagKey(b.tag))!) }
}

export type Statistic = { tag: SelectedTag; unit: string; count: number; valid: number; min: number | null; max: number | null; mean: number | null; deviation: number | null }
export function statistics(series: TagSeries[]): Statistic[] {
  return series.flatMap(({tag, rows}) => {
    const units = new Map<string, Statistic & { m2: number }>()
    function group(unit: string) {
      if (!units.has(unit)) units.set(unit, { tag, unit, count: 0, valid: 0, min: null, max: null, mean: null, deviation: null, m2: 0 })
      return units.get(unit)!
    }
    if (!rows.length) group(tag.unit)
    for (const row of rows) {
      const s = group(row.unit)
      s.count++
      if (!validValue(row)) continue
      const v = row.value!
      s.valid++
      s.min = Math.min(s.min ?? v, v)
      s.max = Math.max(s.max ?? v, v)
      const delta = v - (s.mean ?? 0)
      s.mean = (s.mean ?? 0) + delta / s.valid
      s.m2 += delta * (v - s.mean)
    }
    return [...units.values()].map(s => ({ ...s, deviation: s.valid ? Math.sqrt(Math.max(0, s.m2 / s.valid)) : null }))
  })
}
