import { language } from '../preferences'
import { utc } from '../api'
import { signalLabel } from '../navigation'
import { queryList } from '../explorer/model'

export const tr = (en: string, turkish: string) => (language.value === 'tr' ? turkish : en)
export const base = '/events/console'
export const labels = {
  event: ['Event', 'Olay'],
  times_fired: ['Times fired', 'Tekrar sayısı'],
  opened_at: ['Start', 'Başlangıç'],
  closed_at: ['End', 'Bitiş'],
  state: ['Status', 'Durum'],
  duration: ['Duration', 'Süre'],
  severity: ['Severity', 'Önem'],
  plant: ['Plant', 'Tesis'],
  unit: ['Turbine/Unit', 'Türbin/Ünite'],
  acknowledged_by: ['Acknowledged by', 'Onaylayan'],
  ack_after: ['Ack after', 'Onaya kadar'],
  commented_by: ['Commented by', 'Yorumlayan'],
  comment_after: ['Comment after', 'Yoruma kadar'],
  annotation: ['Annotation-Reason', 'Açıklama-Gerekçe'],
  template: ['Template', 'Şablon'],
} as const
export type Column = keyof typeof labels
export const label = (id: Column) => tr(...(labels[id] as [string, string]))
export const columns = Object.keys(labels) as Column[]
// Columns shown until someone chooses their own (kept in the preferences): fits a 1456px window beside the sidebar.
export const defaultColumns: Column[] = ['event', 'opened_at', 'state', 'duration', 'severity', 'plant', 'unit']
export const categories = {
  all: ['All events', 'Tüm olaylar'],
  open: ['Open', 'Açık'],
  closed: ['Ended', 'Sona eren'],
  critical: ['Critical', 'Kritik'],
  attention: ['Need attention', 'Dikkat bekleyen'],
  acknowledged: ['Acknowledged', 'Onaylanan'],
  favorites: ['Favorites', 'Favoriler'],
  watched: ['Watched', 'İzlenen'],
} as const
export type Category = keyof typeof categories
export const categoryLabel = (k: Category) => tr(...(categories[k] as [string, string]))
export type Site = { id: string; name: string; roles: string[] }
export type Filters = {
  equipment: string
  search: string
  category: Category
  covers: 'started' | 'overlap'
  rules?: string[]
}
export type WindowFilter = Filters & { start: string; end: string }
export type Row = {
  alarm_id: string
  site_id: string
  equipment_id: string
  rule_id: string
  signal: string
  event: string
  template: string
  opened_at: string
  closed_at: string | null
  state: string
  acknowledged: boolean
  severity: string
  times_fired: number
  plant: string
  unit: string
  acknowledged_by: string | null
  ack_after: number | null
  commented_by: string | null
  comment_after: number | null
  annotation: string | null
  duration: number
  favorite: boolean
  watched: boolean
}
export type Cursor = Pick<Row, 'opened_at' | 'alarm_id' | 'site_id'>
export type Page = { items: Row[]; more: boolean; counts: Record<Category, number>; attention: number }
export type Checkpoints = Record<string, { generation: string; seq: number }>
export type Arrival = {
  alarm_id: string
  rule_id: string
  opened_at: string
  severity: string
  watched: boolean
  absence: number | null
}
export type AlarmTag = {
  id: string
  name: string
  source: string
  equipment_id: string
  unit: string
  descriptor: string
  active: boolean
}
export const duration = (n: number | null) => {
  if (n == null) return '—'
  const s = Math.max(0, Math.floor(n))
  const parts = [
    [Math.floor(s / 86400), tr('d', 'g')],
    [Math.floor((s % 86400) / 3600), tr('h', 'sa')],
    [Math.floor((s % 3600) / 60), tr('min', 'dk')],
    [s % 60, tr('s', 'sn')],
  ] as const
  return (
    parts
      .filter(([v]) => v)
      .slice(0, 2)
      .map(([v, u]) => v + ' ' + u)
      .join(' ') || '0 ' + tr('s', 'sn')
  )
}
export const stateName = (v: string) =>
  v === 'open'
    ? tr('Open', 'Açık')
    : v === 'normal'
      ? tr('Normal', 'Normal')
      : v === 'retired'
        ? tr('Retired', 'Devreden çıktı')
        : v
export const severityName = (v: string) =>
  ({
    critical: tr('Critical', 'Kritik'),
    warning: tr('Warning', 'Uyarı'),
    info: tr('Info', 'Bilgi'),
    unclassified: tr('Unclassified', 'Sınıflandırılmamış'),
  })[v] || v
export function format(key: Column, value: unknown): string {
  if (value == null || value === '') return '—'
  if (key === 'duration' || key === 'ack_after' || key === 'comment_after') return duration(Number(value))
  if (key === 'opened_at' || key === 'closed_at') return utc(String(value))
  if (key === 'state') return stateName(String(value))
  if (key === 'severity') return severityName(String(value))
  if (key === 'event') return signalLabel(String(value))
  return String(value)
}
export const rowKey = (a: Pick<Row, 'site_id' | 'alarm_id'>) => a.site_id + '/' + a.alarm_id
// Keep PostgreSQL's sub-millisecond precision when merging independently paged facilities.
const stamp = (s: string) =>
  s.replace(/(?:\.(\d+))?(?:Z|\+00:00)$/, (_, frac: string | undefined) => '.' + (frac || '').padEnd(6, '0'))
const cmp = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0)
export const byNewest = (a: Cursor, b: Cursor) =>
  cmp(stamp(b.opened_at), stamp(a.opened_at)) || cmp(b.alarm_id, a.alarm_id) || cmp(b.site_id, a.site_id)
export const localInput = (ms: number) => new Date(ms).toISOString().slice(0, 16)
export function datePreset(id: string, now = new Date()) {
  const day = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()),
    days = 86400000
  const end = id === 'yesterday' ? day : day + days
  const start = id === 'yesterday' ? day - days : day - (id === '7d' ? 6 : id === '30d' ? 29 : 0) * days
  return [localInput(start), localInput(end)]
}
export const idsFromQuery = (value: unknown) => [...new Set(queryList(value))].slice(0, 64)
export function readPref<T>(key: string, fallback: T): T {
  try {
    const value = localStorage.getItem(key)
    return value ? JSON.parse(value) : fallback
  } catch {
    return fallback
  }
}
export function writePref(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    /* In-memory controls remain available. */
  }
}
export const activityName = (v: string) =>
  ({
    opened: tr('Opened', 'Alarm açıldı'),
    returned_to_normal: tr('Returned to normal', 'Normale döndü'),
    corrected: tr('Evidence corrected', 'Kanıt düzeltildi'),
    definition_changed: tr('Definition changed', 'Tanım değişti'),
    acknowledge: tr('Acknowledged', 'Onaylandı'),
    comment: tr('Commented', 'Yorum eklendi'),
    open_case: tr('Case opened', 'Vaka açıldı'),
    close_case: tr('Case closed', 'Vaka kapatıldı'),
    handover: tr('Handover requested', 'Devir istendi'),
    accept_handover: tr('Handover accepted', 'Devir kabul edildi'),
    favorite_on: tr('Added to favorites', 'Favorilere eklendi'),
    favorite_off: tr('Removed from favorites', 'Favorilerden çıkarıldı'),
    watch_on: tr('Watch enabled', 'Tekrar izleme açıldı'),
    watch_off: tr('Watch disabled', 'Tekrar izleme kapandı'),
    analysis: tr('Viewed analysis', 'Analiz açıldı'),
    history: tr('Viewed history', 'Geçmiş açıldı'),
    export: tr('Exported CSV', 'CSV dışa aktarıldı'),
    report_created: tr('Report scheduled', 'Rapor planlandı'),
    report_paused: tr('Report paused', 'Rapor duraklatıldı'),
    report_resumed: tr('Report resumed', 'Rapor sürdürüldü'),
    report_delivered: tr('Report delivered', 'Rapor iletildi'),
    report_review: tr('Delivery needs review', 'Teslim inceleme bekliyor'),
    report_queued: tr('Delivery queued', 'Teslim sırada'),
    open_trend: 'Trend',
    open_explorer: 'Explorer',
    open_dataport: 'Dataport',
    filters: tr('Filters changed', 'Filtre değişti'),
    columns: tr('Columns changed', 'Kolonlar değişti'),
    group: tr('Grouping changed', 'Gruplama değişti'),
    sound: tr('Sound settings', 'Ses ayarları'),
    live: tr('Live mode', 'Canlı izleme'),
    categories: tr('Categories', 'Kategoriler'),
    tab: tr('Opened tab', 'Sekme açıldı'),
  })[v] || v
