import { computed, ref } from 'vue'
import { hasTranslation, t } from './i18n'
import { apiMessageKey } from './i18n/apiMessages'
import { locale } from './preferences'

export type Session = {
  subject: string
  display_name: string
  roles: string[]
  sites: string[]
  site_catalog?: Record<string, string>
  unavailable_site_count?: number
  site_id?: string
  enterprise: string
  equipment_ids: string[] | null
  auth_mode?: 'pilot' | 'oidc'
  email?: string
  platform_admin?: boolean
  preferences?: { display_name?: string; language?: string; timezone?: string }
  simulation?: string
  synthetic: boolean
}
export type Asset = {
  id: string
  name: string
  site_id: string
  kind: string
  capacity_mwh?: number | null
  connected_to?: string | null
  commissioned?: string | null
  attributes?: Record<string,string|number|boolean|null>
  technology?: string | null
  capacity_mw?: number
  longitude?: number
  latitude?: number
  signals?: (string | Record<string, unknown>)[]
  [key: string]: unknown
}
export type Sample = {
  source: string
  signal: string
  source_time: string
  epoch?: string
  quality: string
  value: number | null
  unit: string
  normalized_value: number | null
  normalized_unit: string
  record_id: string
  revision: number
  withdrawn?: boolean
}
export type ChartSample = Pick<Sample,
  'source' | 'source_time' | 'epoch' | 'record_id' | 'revision' | 'quality'
  | 'normalized_value' | 'normalized_unit' | 'withdrawn'
>
export type Alarm = {
  alarm_id: string
  site_id: string
  equipment_id: string
  signal: string
  state: string
  acknowledged: boolean
  opened_at: string
  revision: number
  case_id?: string
  [key: string]: unknown
}
export type Scope = { site_id: string; equipment_id: string }
export const identity = ref<Session | null>(null)
export const activeSite = ref('')
export const siteAccess = ref<Session | null>(null)
export const session = computed(() => {
  const user = identity.value
  if (!user?.site_catalog) return user
  const access = siteAccess.value?.site_id === activeSite.value ? siteAccess.value : null
  return { ...user, roles: access?.roles ?? [], equipment_ids: access ? access.equipment_ids : [] }
})
export const API_BASE = '/api/v1'

export function sitePath(path: string, site = activeSite.value) {
  if (!identity.value?.site_catalog) return path
  if (!site || !identity.value.sites.includes(site)) throw new ApiError(403, 'Bu tesis için erişim izni gerekli.')
  return '/sites/' + encodeURIComponent(site) + path
}

export type RequestFailure = { message: string; status?: number; requestId?: string }

export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly requestId?: string) {
    super(message)
  }
}

const statusMessages: Record<number, string> = {
  401: 'Oturum açılamadı veya süresi doldu.',
  403: 'Bu işlem için yetkiniz yok.',
  404: 'Kayıt bulunamadı.',
  409: 'Kayıt değişti veya işlem mevcut durumla uyuşmuyor.',
  422: 'Gönderilen alanları kontrol edin.',
  500: 'Beklenmeyen sunucu hatası.',
  502: 'Ağ geçidi hizmetten geçerli bir yanıt alamadı.',
  503: 'Hizmete şu anda erişilemiyor.',
  504: 'Hizmet zamanında yanıt vermedi.',
}

export async function request<T>(path: string, method = 'GET', data?: unknown, signal?: AbortSignal, site?: string): Promise<T> {
  const account = site === undefined && (path === '/session' || path.startsWith('/session/') || path === '/santralpilot' || path.startsWith('/santralpilot/'))
  const url = account ? API_BASE + path : sitePath(API_BASE + path, site)
  const module = window.location.pathname.split('/').filter(Boolean)
  const moduleId = module[0] === 'modules' ? module[1] : module[0]
  const headers:Record<string,string> = {}
  if (data !== undefined) headers['Content-Type']='application/json'
  if (!account && moduleId) headers['X-YONT-IO-Module']=moduleId
  const response = await fetch(url, {
    method, signal, credentials: 'same-origin',
    cache: path.startsWith('/assets?') ? 'no-store' : 'default',
    headers,
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  const requestId = response.headers.get('X-Request-ID')?.match(/^[A-Za-z0-9][A-Za-z0-9._:-]{7,63}$/)?.[0]
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    if (response.status === 401 && path !== '/session/login' && !signal?.aborted) identity.value = null
    const detailed = typeof body?.detail === 'string' && body.detail.length <= 400 ? apiMessageKey(body.detail) : ''
    const showDetail = response.status !== 401 && response.status !== 403 && (response.status < 500 || hasTranslation(detailed))
    const message = (showDetail && detailed) || statusMessages[response.status] || 'API isteği tamamlanamadı.'
    throw new ApiError(response.status, message, requestId)
  }
  if (response.status === 204) return undefined as T
  try {
    return await response.json()
  } catch (cause) {
    if (cause instanceof SyntaxError) throw new ApiError(response.status, 'Sunucu yanıtı okunamadı.', requestId)
    throw cause
  }
}

export const requestFailure = (cause: unknown): RequestFailure =>
  cause instanceof ApiError ? cause : { message: 'Sunucu ile bağlantı kurulamadı.' }

export function failureText(failure: RequestFailure) {
  if (!failure.status || failure.status < 500) return failure.message
  const parts = [t(failure.message), 'HTTP ' + failure.status]
  if (failure.requestId) parts.push(t('İstek kimliği {id}', {id:failure.requestId}))
  return parts.join(' · ')
}

export const describeError = (cause: unknown) => failureText(requestFailure(cause))
export const assetList = (siteId: string, signal?: AbortSignal) =>
  request<{ assets: Asset[] }>('/assets?' + new URLSearchParams({ site_id: siteId }), 'GET', undefined, signal, siteId)
export const assetDetail = (id: string, siteId: string, signal?: AbortSignal) =>
  request<Asset>('/assets/' + encodeURIComponent(id) + '?' + new URLSearchParams({ site_id: siteId }), 'GET', undefined, signal, siteId)
type SeriesSelector = Scope & { signal?: string; source?: string; start?: string; end?: string; limit?: number; history?: boolean; known_at?: string; order?: 'asc' | 'desc' }
export const series = (scope: SeriesSelector, signal?: AbortSignal) =>
  request<{ samples: Sample[]; truncated?: boolean }>('/series/query', 'POST', scope, signal, scope.site_id)
export const chartSeries = (scope: SeriesSelector, signal?: AbortSignal) =>
  request<{ samples: ChartSample[]; truncated?: boolean }>('/series/query', 'POST', { ...scope, projection: 'chart' }, signal, scope.site_id)
export async function lastObservation<T extends ChartSample>(
  fetchPage: (query: SeriesSelector, abort?: AbortSignal) => Promise<{samples:T[]}>,
  scope: Scope & {signal:string}, at: number, limit: number, abort: AbortSignal,
) {
  // The historian's end is exclusive. Bound the common read by source time.
  const query = { ...scope, end: new Date(at + 1).toISOString(), order: 'desc' as const, limit }
  let page = await fetchPage({ ...query, start: new Date(at - 15*60_000).toISOString() }, abort)
  // When an instrument stops reporting, retain its last timestamp and quality.
  if (!page.samples.length && !abort.aborted) page = await fetchPage(query, abort)
  return latest(page.samples.filter(s => !s.withdrawn && Date.parse(s.source_time) <= at))
}
export const alarmList = (scope: Scope, signal?: AbortSignal) =>
  request<{ events: Alarm[]; next_cursor?: string }>('/events?' + new URLSearchParams(scope), 'GET', undefined, signal)

const numberFormats = computed(() => {
  const tag = locale.value
  const formats = new Map<number, Intl.NumberFormat>()
  return (digits: number) => {
    if (!formats.has(digits)) formats.set(digits, new Intl.NumberFormat(tag, { maximumFractionDigits: digits }))
    return formats.get(digits)!
  }
})
export const number = (value: number | null | undefined, digits = 1) =>
  value == null ? '—' : numberFormats.value(digits).format(value)

const dates = computed(() => {
  const options = { timeStyle: 'medium', timeZone: 'UTC', hourCycle: 'h23' } as const
  return {
    date: new Intl.DateTimeFormat(locale.value, { ...options, dateStyle: 'short' }),
    time: new Intl.DateTimeFormat(locale.value, options),
  }
})
export function utc(value?: string, withDate = true) {
  if (!value) return '—'
  const date = new Date(value)
  if (!Number.isFinite(date.valueOf())) return value
  return (withDate ? dates.value.date : dates.value.time).format(date)
}
export function latest<T extends ChartSample>(samples: T[], source?: string) {
  return samples.filter(sample => !source || sample.source === source)
    .reduce<T | undefined>((current, sample) => !current
      || Date.parse(sample.source_time) > Date.parse(current.source_time)
      || (sample.source_time === current.source_time && sample.revision > current.revision)
      ? sample : current, undefined)
}
