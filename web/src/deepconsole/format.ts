import { t } from '../i18n'
import { locale } from '../preferences'

export const dateTime = (iso?: string | null) =>
  iso ? new Intl.DateTimeFormat(locale.value, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso)) : '—'

const units: [Intl.RelativeTimeFormatUnit, number][] = [
  ['year', 31_536_000],
  ['month', 2_592_000],
  ['day', 86_400],
  ['hour', 3_600],
  ['minute', 60],
]
// "3 hours ago" style text; falls back to seconds for fresh timestamps.
export function ago(iso?: string | null) {
  if (!iso) return t('Hiç')
  const seconds = Math.round((Date.parse(iso) - Date.now()) / 1000)
  const format = new Intl.RelativeTimeFormat(locale.value, { numeric: 'auto' })
  for (const [unit, size] of units) if (Math.abs(seconds) >= size) return format.format(Math.round(seconds / size), unit)
  return format.format(Math.round(seconds / 10) * 10 || 0, 'second')
}

export function initials(name: string, email: string) {
  const words = (name || email).trim().split(/[\s@.]+/u).filter(Boolean)
  const letters = words.length > 1 ? (words[0]?.[0] ?? '') + (words[1]?.[0] ?? '') : (words[0] ?? '?').slice(0, 2)
  return letters.toLocaleUpperCase(locale.value)
}

const actions: Record<string, string> = {
  login_code_sent: 'Kod gönderildi',
  login_success: 'Giriş yapıldı',
  login_failed: 'Giriş başarısız',
  user_created: 'Kullanıcı oluşturuldu',
  platform_grant: 'Platform yöneticiliği tanımlandı',
  user_disabled: 'Hesap devre dışı bırakıldı',
  sessions_revoked: 'Oturumlar sonlandırıldı',
}
export const actionLabel = (action: string) => t(actions[action] ?? action)
export const actionTone = (action: string) =>
  action === 'login_failed' || action === 'user_disabled'
    ? 'danger'
    : action === 'login_success' || action === 'user_created'
      ? 'success'
      : action === 'sessions_revoked'
        ? 'warning'
        : 'default'

export const methodLabel = (method: string) => ({ email: t('E-posta'), google: 'Google' })[method] ?? method

// Short "Chrome · Windows" text from a user agent string.
export function agentLabel(userAgent: string) {
  if (!userAgent) return '—'
  const browser = /Edg\//.test(userAgent)
    ? 'Edge'
    : /Firefox\//.test(userAgent)
      ? 'Firefox'
      : /Chrome\//.test(userAgent)
        ? 'Chrome'
        : /Safari\//.test(userAgent)
          ? 'Safari'
          : ''
  const system = /Windows/.test(userAgent)
    ? 'Windows'
    : /Android/.test(userAgent)
      ? 'Android'
      : /iPhone|iPad/.test(userAgent)
        ? 'iOS'
        : /Mac OS/.test(userAgent)
          ? 'macOS'
          : /Linux/.test(userAgent)
            ? 'Linux'
            : ''
  return [browser, system].filter(Boolean).join(' · ') || userAgent.slice(0, 40)
}

export const assignableRoles =['operator', 'maintenance', 'analyst', 'author', 'editor', 'admin', 'fde']
