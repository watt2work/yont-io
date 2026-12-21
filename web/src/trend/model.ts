export type Tool =
  | 'tags'
  | 'builder'
  | 'layers'
  | 'context'
  | 'views'
  | 'search'
  | 'filters'
  | 'fingerprints'
  | 'diagnose'
  | 'predict'
export type Period = { start: number; end: number }
export type Point = { t: number; v: number | null }
export type Trace = { id: string; name: string; source: string; unit: string; points: Point[]; cadence: number }
export type Selection = { id: string; color: string; visible: boolean; min: number | null; max: number | null }
export type Layer = Period & { id: string; name: string; visible: boolean }
export type Mode = 'trend' | 'stacked' | 'scatter'
export type Tag = {
  kind: 'tag'
  mode: 'formula' | 'aggregation' | 'prediction' | 'import' | 'custom'
  unit: string
  inputs: string[]
  formula: string
  op: 'mean' | 'min' | 'max' | 'range' | 'delta' | 'integral'
  direction: 'backward' | 'forward' | 'center'
  seconds: number
  coefficients: number[]
  points: [number, number][]
  training: Period | null
  job?: string | null
}
export type Note = Period & {
  kind: 'context'
  tag: string
  category: 'observation' | 'maintenance' | 'operation'
  note: string
}
export type Condition = { tag: string; operator: 'gt' | 'lt' | 'inside' | 'outside'; low: number; high: number }
export type Search = {
  kind: 'search'
  mode: 'value' | 'step' | 'area' | 'similarity' | 'context'
  tag: string
  other: string
  operator: 'gt' | 'lt' | 'inside' | 'outside'
  low: number
  high: number
  yLow: number
  yHigh: number
  duration: number
  score: number
  shape: boolean
  text: string
  reference: Period | null
  conditions?: Condition[]
  join?: 'and' | 'or'
}
export type Filter = {
  kind: 'filter'
  action: 'include' | 'exclude'
  period: Period | null
  search: Search | null
}
export type Fingerprint = { kind: 'fingerprint'; tags: string[]; periods: Period[]; tolerance: number }
export type Prediction = { enabled: boolean; tags: string[]; shape: boolean; score: number; count: number }
export type View = {
  kind: 'view'
  signals: string[]
  source?: string | null
  known?: string | null
  history?: boolean
  tags: Selection[]
  context: Period | null
  focus: Period | null
  mode: Mode
  grid: boolean
  live: boolean
  layers: Layer[]
  filters: string[]
  fingerprints: string[]
  markers: number[]
  collapse?: boolean
  showEvents: boolean
  prediction: Prediction
}
export type Payload = Tag | Note | Search | Filter | Fingerprint | View
export type Kind = Payload['kind']
export type Item<P extends Payload = Payload> = {
  id: string
  name: string
  owner: string
  shared: boolean
  payload: P
  revision: number
  updated_at: string
}
export function itemsOf<K extends Kind>(items: Item[], kind: K) {
  return items.filter((item): item is Item<Extract<Payload, { kind: K }>> => item.payload.kind === kind)
}
export type EventMark = Period & { id: string; title: string; detail: string; tag: string; category: string }
export type Match = Period & { score?: number; title?: string }
export type Overlay = {
  id: string
  tag: string
  name: string
  points: Point[]
  cadence: number
  predictive?: boolean
}
export type Band = {
  id: string
  tag: string
  name: string
  points: { t: number; low: number | null; high: number | null }[]
}
export const colors = ['#2387f5', '#11a39b', '#d88721', '#9974df', '#cf6385', '#71a347', '#609cbd', '#ad7959']
export const span = (p: Period) => p.end - p.start
export const iso = (t: number) => new Date(t).toISOString()
export const inputTime = (t: number) =>
  iso(t)
    .slice(0, 23)
    .replace(/\.000$/, '')
export const readTime = (s: string) => (s ? Date.parse(s + 'Z') : NaN)
export const periodKey = (p: Period) => p.start + '/' + p.end
export function duration(ms: number) {
  const [n, u] =
    ms >= 86400000 ? [86400000, 'd'] : ms >= 3600000 ? [3600000, 'h'] : ms >= 60000 ? [60000, 'min'] : [1000, 's']
  return Number((ms / Number(n)).toFixed(1)) + ' ' + u
}
export function newView(signals: string[]): View {
  return {
    kind: 'view',
    signals,
    source: null,
    known: null,
    history: false,
    tags: [],
    context: null,
    focus: null,
    mode: 'stacked',
    grid: true,
    live: false,
    layers: [],
    filters: [],
    fingerprints: [],
    markers: [],
    collapse: false,
    showEvents: true,
    prediction: { enabled: false, tags: [], shape: true, score: 70, count: 3 },
  }
}
export const newSearch = (): Search => ({
  kind: 'search',
  mode: 'value',
  tag: '',
  other: '',
  operator: 'gt',
  low: 0,
  high: 100,
  yLow: 0,
  yHigh: 100,
  duration: 0,
  score: 70,
  shape: true,
  text: '',
  reference: null,
  conditions: [],
  join: 'and',
})
export const newTag = (): Tag => ({
  kind: 'tag',
  mode: 'formula',
  unit: '',
  inputs: [],
  formula: 'A * 2',
  op: 'mean',
  direction: 'backward',
  seconds: 60,
  coefficients: [],
  points: [],
  training: null,
})
export const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value))
