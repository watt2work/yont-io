import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { describeError, identity, request, utc, type Asset } from '../api'
import { useLoad } from '../context'
import { generationUnits, technologyName } from '../fleetMap'
import { t } from '../i18n'
import { language } from '../preferences'
import { assetName } from '../navigation'

export type Tab =
  | 'overview'
  | 'tags'
  | 'mapping'
  | 'alarms'
  | 'changelog'
  | 'health'
  | 'requests'
  | 'dictionary'
export type TableKind = 'tags' | 'mapping' | 'alarms' | 'health' | 'changelog'
export type Counts = {
  tags: number
  alarms: number
  tag_delta: number
  alarm_delta: number
  checked_at: string
  day_start: string
}
export type RecordRow = {
  id: string
  site_id: string
  equipment_id: string
  name: string
  active: boolean
  revision: number
  descriptor?: string
  source?: string
  tag_ids?: string[]
  managed?: boolean
  [key: string]: unknown
}
export type Catalog = {
  site_id: string
  database: string
  plant: string
  assets: Asset[]
  tags: RecordRow[]
  alarms: RecordRow[]
  counts: Counts
  roles: string[]
  sources: { source_id: string; equipment_ids: string[]; active: boolean }[]
}
export type Site = { id: string; name: string }
export type Row = RecordRow & {
  key: string
  technology: string
  plant: string
  unit: string
  database: string
}
export type Unit = {
  site: string
  equipment: string
  technology: string
  plant: string
  unit: string
  vendor: string
  capacity: number | null
  units: number
  tags: number
  alarms: number
}
export const overviewColumns = [
  'technology',
  'plant',
  'vendor',
  'capacity',
  'units',
  'unit',
  'alarms',
  'tags',
]
export const columns: Record<TableKind, string[]> = {
  tags: [
    'technology',
    'plant',
    'unit',
    'name',
    'descriptor',
    'condition',
    'eng_units',
    'current_value',
    'comment',
    'source',
    'instrument_tag',
    'quality',
    'source_time',
    'database',
    'health',
    'revision',
    'created_at',
    'last_change',
    'changed_at',
    'sample_unit',
    'sensor_id',
    'document',
    'normalized_unit',
    'scale',
    'offset_value',
    'valid_from',
    'valid_until',
    'calibration_revision',
    'sample_revision',
    'received_at',
    'assignment_id',
    'calibration_recorded_at',
    'calibration_author',
    'record_id',
    'epoch',
  ],
  mapping: [
    'technology',
    'plant',
    'unit',
    'name',
    'alarm_count',
    'eng_units',
    'descriptor',
    'instrument_tag',
    'alarm_names',
    'source',
    'database',
  ],
  alarms: [
    'technology',
    'plant',
    'unit',
    'name',
    'condition',
    'tag_names',
    'descriptor',
    'event_count',
    'open_count',
    'health',
    'last_event',
    'revision',
    'database',
    'operator',
    'threshold',
  ],
  health: [
    'type',
    'technology',
    'plant',
    'unit',
    'name',
    'health',
    'quality',
    'source_time',
    'current_value',
    'eng_units',
    'source',
    'open_count',
    'last_event',
  ],
  changelog: ['changed_at', 'plant', 'unit', 'name', 'action', 'actor', 'detail'],
}
export const defaultVisible = {
  tags: columns.tags.slice(0, 9),
  mapping: columns.mapping.slice(0, 8),
  alarms: columns.alarms.slice(0, 10),
  health: columns.health.slice(0, 10),
  changelog: columns.changelog.slice(0, 7),
}
export const labels: Record<string, string> = {
  technology: 'Teknoloji',
  plant: 'Tesis',
  vendor: 'Üretici',
  capacity: 'Kapasite (MW)',
  units: 'Ünite sayısı',
  unit: 'Ünite',
  alarms: 'Alarmlar',
  tags: 'Tagler',
  name: 'Ad',
  descriptor: 'Açıklayıcı',
  condition: 'Koşul',
  eng_units: 'Mühendislik birimi',
  current_value: 'Güncel değer',
  comment: 'Yorum',
  source: 'Kaynak',
  alarm_count: 'Alarm sayısı',
  instrument_tag: 'Enstrüman tagi',
  alarm_names: 'İlişkili alarmlar',
  tag_names: 'İlişkili tagler',
  database: 'Veritabanı',
  event_count: 'Olay sayısı',
  open_count: 'Açık olaylar',
  health: 'Veri sağlığı',
  quality: 'Kalite',
  source_time: 'Kaynak zamanı',
  last_event: 'Son olay',
  created_at: 'Oluşturma zamanı',
  changed_at: 'Değişiklik zamanı',
  last_change: 'Son değişiklik',
  revision: 'Revizyon',
  active: 'Etkin',
  type: 'Tür',
  actor: 'İşlemi yapan',
  action: 'İşlem',
  detail: 'Ayrıntılar',
  tag_ids: 'Tag kimlikleri',
  site_id: 'Tesis kimliği',
  equipment_id: 'Ekipman kimliği',
  id: 'Kayıt kimliği',
  operator: 'Karşılaştırma işleci',
  threshold: 'Eşik',
  managed: 'Sistem kuralı',
  document: 'Kalibrasyon belgesi',
  calibration_revision: 'Kalibrasyon revizyonu',
  normalized_unit: 'Ortak birim',
  offset_value: 'Ofset',
  scale: 'Ölçek',
  sample_revision: 'Ölçüm revizyonu',
  received_at: 'Alınma zamanı',
  assignment_id: 'Sensör atama kimliği',
  calibration_recorded_at: 'Kalibrasyon kayıt zamanı',
  calibration_author: 'Kalibrasyonu kaydeden',
  valid_from: 'Geçerlilik başlangıcı',
  valid_until: 'Geçerlilik bitişi',
  sample_unit: 'Ölçüm birimi',
  sensor_id: 'Sensör',
  sensor_unit: 'Sensör birimi',
  record_id: 'Ölçüm kimliği',
  epoch: 'Kaynak dönemi',
  input_signals: 'Girdi sinyalleri',
}
const headings: Record<string, string> = {
  technology: 'Technology',
  plant: 'Plant',
  unit: 'Unit',
  units: 'Units',
  name: 'Name',
  alarms: 'Alarms',
  tags: 'Tags',
  vendor: 'Vendor',
  capacity: 'Capacity (MW)',
  eng_units: 'Eng Units',
  current_value: 'Current Value',
  alarm_count: 'Alarm Count',
  instrument_tag: 'Instrument Tag',
}
export const label = (key: string) =>
  language.value === 'en' && headings[key] ? headings[key] : t(labels[key] || key)
export type OverviewCaptions = Record<string, { tr: string; en: string }>
export function overviewHeading(key: string, captions?: OverviewCaptions, lang = language.value) {
  return captions?.[key]?.[lang] || (lang === 'en' ? headings[key] : labels[key]) || label(key)
}
const statusNames: Record<string, string> = {
  disabled: 'Bağlantı kapalı',
  good: 'İyi',
  stale: 'Gecikmiş',
  missing: 'Eksik',
  bad: 'Hatalı',
  uncertain: 'Belirsiz',
  added: 'Eklendi',
  removed: 'Kaldırıldı',
  updated: 'Güncellendi',
  opened: 'Alarm açıldı',
  returned_to_normal: 'Normal duruma döndü',
  corrected: 'Alarm kanıtı düzeltildi',
  acknowledge: 'Alarm alındı',
  open_case: 'Vaka açıldı',
  close_case: 'Vaka kapatıldı',
  handover: 'Devir istendi',
  accept_handover: 'Devir kabul edildi',
  definition_changed: 'Tanım değişti',
  pending: 'Onay bekliyor',
  assigned: 'Atandı',
  completed: 'Tamamlandı',
  rejected: 'Reddedildi',
  requested: 'Talep edildi',
  queued: 'Kuyrukta',
  delivered: 'Teslim edildi',
  sending: 'Gönderiliyor',
  review: 'İnceleme gerekli',
}
export const statusName = (value: unknown) => t(statusNames[String(value)] || String(value ?? '—'))
export function display(key: string, value: unknown, preciseTime = false): string {
  if (value == null || value === '') return '—'
  if (key === 'technology') return technologyName(String(value))
  if (['health', 'quality', 'action', 'last_change'].includes(key)) return statusName(value)
  if (
    [
      'source_time',
      'received_at',
      'last_event',
      'changed_at',
      'created_at',
      'valid_from',
      'valid_until',
      'calibration_recorded_at',
    ].includes(key)
  )
    return preciseTime ? String(value) : utc(String(value))
  if (typeof value === 'boolean') return t(value ? 'Evet' : 'Hayır')
  if (Array.isArray(value)) return value.join(', ')
  return typeof value === 'object' ? JSON.stringify(value, null, 2) : String(value)
}
export const queryList = (v: unknown): string[] =>
  (Array.isArray(v) ? v : [v]).filter((s): s is string => typeof s === 'string' && s.length > 0)
export const rowKey = (site: string, id: string) => JSON.stringify([site, id])
export function inventory(catalogs: Catalog[]) {
  const tags: Row[] = [],
    alarms: Row[] = [],
    units: Unit[] = []
  for (const c of catalogs) {
    const site = c.site_id,
      plantAsset = c.assets.find((a) => a.kind === 'site'),
      plant = plantAsset?.name || c.plant
    const assets = new Map(c.assets.map((a) => [a.id, a]))
    const addContext = (r: RecordRow): Row => {
      const a = assets.get(r.equipment_id)
      return {
        ...r,
        key: rowKey(site, r.id),
        plant,
        unit: assetName(a) || r.equipment_id,
        database: c.database,
        technology: a?.technology || plantAsset?.technology || 'unknown',
      }
    }
    const siteTags = c.tags.map(addContext),
      byId = new Map(siteTags.map((tag) => [tag.id, tag]))
    const inactiveSources = new Set(c.sources.filter((s) => !s.active).map((s) => s.source_id))
    for (const tag of siteTags) if (tag.source && inactiveSources.has(tag.source)) tag.health = 'disabled'
    const linked = new Map<string, Row[]>()
    const activeTagCounts = new Map<string, number>(),
      activeRuleCounts = new Map<string, number>()
    for (const tag of siteTags)
      if (tag.active) activeTagCounts.set(tag.equipment_id, (activeTagCounts.get(tag.equipment_id) || 0) + 1)
    for (const raw of c.alarms) {
      const rule = addContext(raw),
        inputs = (rule.tag_ids || []).map((id) => byId.get(id))
      rule.type = 'Alarm'
      rule.tag_names = inputs.map((tag) => (tag ? tag.name + ' · ' + tag.source : '—'))
      rule.condition = rule.managed
        ? rule.descriptor
        : rule.operator === 'bad'
          ? 'quality ≠ good'
          : (rule.operator === 'gt' ? '> ' : '< ') + rule.threshold
      const health = inputs.map((tag) => (tag?.active ? String(tag.health) : 'missing'))
      rule.health = !health.length
        ? 'missing'
        : ['disabled', 'missing', 'bad', 'uncertain', 'stale'].find((s) => health.includes(s)) ||
          health.find((s) => s !== 'good') ||
          'good'
      if (rule.active) {
        activeRuleCounts.set(rule.equipment_id, (activeRuleCounts.get(rule.equipment_id) || 0) + 1)
        for (const tag of inputs) if (tag) linked.set(tag.id, [...(linked.get(tag.id) || []), rule])
      }
      alarms.push(rule)
    }
    for (const tag of siteTags) {
      const matches = linked.get(tag.id) || []
      tags.push({
        ...tag,
        type: 'Tag',
        alarm_names: matches.map((r) => r.name),
        alarm_count: matches.length,
        alarm_ids: matches.map((r) => r.key),
      })
    }
    const fleet = new Set(generationUnits(site, plant, c.assets).map((u) => u.asset.id))
    const equipment = new Set([...fleet, ...activeTagCounts.keys(), ...activeRuleCounts.keys()])
    for (const id of equipment) {
      const a = assets.get(id)
      units.push({
        site,
        equipment: id,
        plant,
        unit: assetName(a) || id,
        technology: a?.technology || plantAsset?.technology || 'unknown',
        vendor: String(
          a?.attributes?.vendor ||
            a?.attributes?.manufacturer ||
            plantAsset?.attributes?.vendor ||
            plantAsset?.attributes?.manufacturer ||
            '',
        ),
        capacity: a?.capacity_mw ?? null,
        units: fleet.has(id) ? 1 : 0,
        tags: activeTagCounts.get(id) || 0,
        alarms: activeRuleCounts.get(id) || 0,
      })
    }
    if (!equipment.size)
      units.push({
        site,
        equipment: '',
        plant,
        unit: '',
        technology: plantAsset?.technology || 'unknown',
        vendor: String(plantAsset?.attributes?.vendor || ''),
        capacity: plantAsset?.capacity_mw ?? null,
        units: 0,
        tags: 0,
        alarms: 0,
      })
  }
  return { tags, alarms, units }
}
export const refreshExplorer = () => window.dispatchEvent(new Event('yont-io-explorer-change'))
export function pollExplorer(refresh: () => void, busy: () => boolean) {
  let timer: number
  const tick = () => {
    if (!document.hidden && !busy()) refresh()
  }
  onMounted(() => {
    timer = window.setInterval(tick, 15000)
    document.addEventListener('visibilitychange', tick)
    window.addEventListener('yont-io-explorer-change', refresh)
  })
  onBeforeUnmount(() => {
    window.clearInterval(timer)
    document.removeEventListener('visibilitychange', tick)
    window.removeEventListener('yont-io-explorer-change', refresh)
  })
}
export const liveTable = ref<{
  databases: string[]
  subject: string
  label: string
  rows: number
  total: number
  counts: Counts[]
  status: 'checking' | 'online' | 'offline' | 'partial' | 'unselected'
}>()
export function useCatalogs(sites: () => Site[]) {
  const route = useRoute()
  const siteIds = computed(() => {
    const dbs = queryList(route.query.db)
    return sites()
      .map((s) => s.id)
      .filter((id) => !dbs.length || dbs.includes(id))
  })
  // Depend on scope values, so a periodic directory refresh does not discard selections or an open dialog.
  const scopeKey = computed(() => JSON.stringify([identity.value?.subject, siteIds.value]))
  const data = useLoad(async (signal) => {
    const [, ids] = JSON.parse(scopeKey.value) as [string, string[]]
    return Promise.all(
      ids.map(async (site) => {
        try {
          return {
            site,
            catalog: await request<Catalog>('/explorer/catalog', 'GET', undefined, signal, site),
            error: '',
          }
        } catch (error) {
          return { site, catalog: undefined, error: describeError(error) }
        }
      }),
    )
  })
  pollExplorer(data.refresh, () => data.loading.value)
  return { siteIds, data }
}
