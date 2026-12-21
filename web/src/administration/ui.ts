import { computed, ref } from 'vue'
import { describeError, number, request, utc } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { language } from '../preferences'
import { roleLabel, usageModuleLabel } from '../navigation'
import { toast } from '../ui'

export type Row = Record<string, unknown>
export type Range = { period: string; unit: string; start: string; end: string }
export const range = (period = 'weekly'): Range => ({ period, unit: 'day', start: '', end: '' })
export function query(r: Range, page?: number) {
  const q = new URLSearchParams({ period: r.period, unit: r.unit })
  if (r.start) q.set('start', r.start)
  if (r.end) q.set('end', r.end)
  if (page) q.set('page', String(page))
  return q.toString()
}
const titles: Record<string, string> = {
  subject: 'Kullanıcı',
  display_name: 'Kullanıcı',
  roles: 'Yetkiler',
  effective_roles: 'Etkin yetkiler',
  first_seen: 'İlk görülme',
  last_active: 'Son etkinlik',
  sessions: 'Oturumlar',
  attention: 'Dikkat süresi',
  online: 'Çevrimiçi süre',
  active_days: 'Etkin günler',
  top_module: 'En çok kullanılan modül',
  current_module: 'Şu anki modül',
  active_users: 'Etkin kullanıcılar',
  new_users: 'Yeni kullanıcılar',
  users: 'Kullanıcılar',
  active_now: 'Şu an etkin',
  online_now: 'Şu an çevrimiçi',
  days: 'Kullanım görülen gün',
  first_day: 'İlk gün',
  last_day: 'Son gün',
  peak: 'En yüksek eşzamanlı kullanıcı',
  busiest: 'En yoğun modül',
  ai_hours: 'YZ saatleri',
  covered: 'Aboneliğe ait token liste karşılığı',
  tokens: 'Tokenlar',
  cost: 'Token liste maliyeti',
  diff: 'Net kod satırı',
  added: 'Eklenen satır',
  removed: 'Silinen satır',
  prs: 'Birleştirilen PR',
  per_day: 'PR / gün',
  fdes: 'FDE sayısı',
  ai_seconds: 'YZ süresi',
  monthly: 'Abonelik / ay',
  savings: 'Klasik yönteme göre fark',
  subscription_difference: 'Abonelik ve token farkı',
  subscription: 'Dönem aboneliği',
  billed: 'API harcaması',
  classic: 'Klasik SDLC maliyeti',
  review: 'İnsan inceleme maliyeti',
  actual: 'YZ yöntemi toplamı',
  share: 'Maliyet payı',
  input_tokens: 'Giriş tokenları',
  output_tokens: 'Çıkış tokenları',
  key: 'Dönem',
  repo: 'Depo',
  owner: 'FDE',
  model: 'Model',
  module: 'Modül',
  fde: 'FDE',
  task: 'Görev',
  status: 'Durum',
  started_at: 'Başlangıç',
  finished_at: 'Bitiş',
  name: 'Ad',
  members: 'Üyeler',
  group_name: 'Grup',
  duty: 'Sorumluluk',
  provider: 'Sağlayıcı',
  plan: 'Plan',
  label: 'Koltuk',
  starts_on: 'Başlangıç tarihi',
  ends_on: 'Bitiş tarihi',
  monthly_usd: 'Aylık liste fiyatı',
  contract_usd: 'Sözleşme / ay',
  list_usd: 'Liste / ay',
  actor: 'İşlemi yapan',
  at: 'Değişim zamanı',
  until: 'Sonraki değişim',
  effective: 'Geçerlilik tarihi',
  verified: 'Doğrulama tarihi',
  source: 'Fiyat kaynağı',
  input_usd: 'Giriş USD / 1M',
  output_usd: 'Çıkış USD / 1M',
  filename: 'Dosya adı',
  media_type: 'İçerik türü',
  size: 'Boyut',
  sha256: 'SHA-256',
  created_at: 'Oluşturma',
  uploader: 'Yükleyen',
  scan: 'Tarama',
  job: 'Zamanlanmış iş',
  expression: 'Cron (UTC)',
  next_at: 'Sonraki çalışma',
  ended_at: 'Bitiş',
  state: 'Durum',
  detail: 'Ayrıntı',
  enabled: 'Etkin',
  recipient: 'Alıcı',
  mail_subject: 'Konu',
  queued_at: 'Kuyruğa alınma',
  delivered_at: 'Teslim zamanı',
  attempts: 'Denemeler',
  reason: 'Neden',
  event: 'Tetikleyici',
  title: 'Başlık',
  group: 'Grup',
  lines: 'Kod satırı',
  total_attention: 'Toplam dikkat süresi',
  total_online: 'Toplam çevrimiçi süre',
  api_spend: 'API harcaması',
  unpriced: 'Fiyatlandırılamayan kayıt',
}
export const heading = (key: string) => t(titles[key] || key)
export const duration = (n: unknown) =>
  n == null
    ? '—'
    : Number(n) >= 3600
      ? number(Number(n) / 3600, 2) + ' ' + t('sa')
      : Number(n) >= 60
        ? number(Number(n) / 60, 1) + ' ' + t('dk')
        : number(Number(n), 1) + ' ' + t('sn')
export const usd = (n: unknown) =>
  n == null
    ? '—'
    : new Intl.NumberFormat(language.value === 'tr' ? 'tr-TR' : 'en-US', {
        style: 'currency',
        currency: 'USD',
        minimumFractionDigits: 2,
        maximumFractionDigits: 6,
      }).format(Number(n))
const moneyKeys = new Set(
  'cost covered monthly subscription_difference savings subscription billed classic review actual monthly_usd contract_usd list_usd input_usd output_usd api_spend'.split(
    ' ',
  ),
)
const dates = new Set(
  'first_seen last_active started_at finished_at next_at ended_at queued_at delivered_at created_at at until'.split(
    ' ',
  ),
)
const states: Record<string, string> = {
  started: 'Başladı',
  failed: 'Başarısız',
  completed: 'Tamamlandı',
  delivered: 'Teslim edildi',
  queued: 'Sırada',
  sending: 'Gönderiliyor',
  review: 'İnceleme gerekli',
  clean: 'Temiz',
  pending: 'Bekliyor',
  rejected: 'Reddedildi',
  reachable: 'Erişilebilir',
  unreachable: 'Erişilemiyor',
  unconfigured: 'Yapılandırılmadı',
  'blob-cleanup': 'Süresi dolan geçici dosyalar',
  'storage-inventory': 'Depolama envanteri',
  'pricing-import': 'Tarife içe aktarımı',
  'alarm.opened': 'Alarm açıldığında',
  'alarm.returned_to_normal': 'Alarm normale döndüğünde',
  'feedback.created': 'Geri bildirim oluşturulduğunda',
}
export function cell(key: string, v: unknown): string {
  if (v == null || v === '') return '—'
  if (['roles', 'effective_roles'].includes(key) && Array.isArray(v))
    return v.map(roleLabel).join(', ') || '—'
  if (Array.isArray(v)) return v.join(', ') || '—'
  if (moneyKeys.has(key)) return usd(v)
  if (['attention', 'online', 'ai_seconds', 'total_attention', 'total_online'].includes(key))
    return duration(v)
  if (['current_module', 'module', 'top_module', 'busiest'].includes(key)) return usageModuleLabel(String(v))
  if (dates.has(key)) return utc(String(v)) + ' UTC'
  if (key === 'size')
    return Number(v) >= 1048576
      ? number(Number(v) / 1048576, 2) + ' MiB'
      : number(Number(v) / 1024, 1) + ' KiB'
  if (key === 'share') return number(Number(v) * 100, 1) + '%'
  if (typeof v === 'boolean') return t(v ? 'Etkin' : 'Devre dışı')
  if (
    typeof v === 'number' ||
    (/^-?\d+(\.\d+)?$/.test(String(v)) &&
      ['tokens', 'added', 'removed', 'diff', 'lines', 'input_tokens', 'output_tokens'].includes(key))
  )
    return number(Number(v), 2)
  return ['status', 'state', 'event', 'job', 'scan'].includes(key)
    ? t(states[String(v)] || String(v))
    : String(v)
}
export function useAdmin<T>(path: () => string, site: () => string | undefined) {
  const result = useLoad((signal) => request<T>(path(), 'GET', undefined, signal, site()))
  const busy = ref(false),
    error = ref(''),
    notice = ref('')
  async function save(endpoint: string, method: string, body?: unknown, after?: () => void) {
    if (busy.value) return
    const target = site()
    busy.value = true
    error.value = ''
    notice.value = ''
    try {
      await request(endpoint, method, body, undefined, target)
      if (site() === target) {
        after?.()
        toast(t('Kaydedildi.'), { variant: 'success' })
        result.refresh()
      }
    } catch (cause) {
      if (site() === target) toast(describeError(cause), { variant: 'danger' })
    } finally {
      busy.value = false
    }
  }
  return { result, busy, error, notice, save, problem: computed(() => error.value || result.error.value) }
}
