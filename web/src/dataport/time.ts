import { language } from '../preferences'

export const formats = ['YYYY-MM-DD', 'DD.MM.YYYY', 'DD/MM/YYYY', 'MM/DD/YYYY'] as const
export type DateFormat = 'locale' | typeof formats[number]
export const patternFor = (format: DateFormat) => format === 'locale' ? language.value === 'tr' ? 'DD.MM.YYYY' : 'DD/MM/YYYY' : format
const units = { s: 1000, m: 60000, h: 3600000, d: 86400000 }

export function compareTime(a: string, b: string) {
  return Date.parse(a) - Date.parse(b) || submillis(a) - submillis(b)
}
export const plotTime = (iso: string) => Date.parse(iso) + submillis(iso) / 1000
function submillis(iso: string) {
  const fraction = iso.match(/T\d\d:\d\d:\d\d\.(\d+)/)?.[1] || ''
  return Number(fraction.padEnd(6, '0').slice(3, 6))
}

export function formatTime(iso: string, format: DateFormat | 'iso') {
  const date = new Date(iso)
  if (!Number.isFinite(date.getTime())) return ''
  // Date retains milliseconds only. Preserve any extra historian precision in both exports.
  const stamp = date.toISOString()
  const fraction = (iso.match(/T\d\d:\d\d:\d\d\.(\d+)/)?.[1] || stamp.slice(20, 23)).replace(/0+$/, '')
  const clock = stamp.slice(11, 19) + (fraction ? '.' + fraction : '')
  if (format === 'iso') return stamp.slice(0, 10) + 'T' + clock + 'Z'
  return patternFor(format).replace('YYYY', stamp.slice(0, 4)).replace('MM', stamp.slice(5, 7)).replace('DD', stamp.slice(8, 10)) + ' ' + clock
}

export function parseAbsolute(text: string, format: DateFormat) {
  const [day, clock = '00:00:00', extra] = text.trim().split(/\s+/)
  const pattern = patternFor(format)
  const parts = day.split(/[-./]/)
  if (extra || parts.length !== 3 || !/^\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?$/.test(clock)) return ''
  const map = Object.fromEntries(pattern.split(/[-./]/).map((key, index) => [key, parts[index]]))
  const ymd = map.YYYY + '-' + map.MM + '-' + map.DD
  const stamp = ymd + 'T' + (clock.length === 5 ? clock + ':00' : clock) + 'Z'
  if (!/^\d{4}-\d\d-\d\d$/.test(ymd) || !Number.isFinite(Date.parse(stamp)) || new Date(stamp).toISOString().slice(0, 10) !== ymd) return ''
  return stamp
}

export function relativeTime(text: string, now: number) {
  const expression = text.trim().toLowerCase().replaceAll(' ', '')
  if (expression === 'now') return new Date(now).toISOString()
  const match = /^(?:now)?([+-])(\d{1,8})([smhd])$/.exec(expression)
  if (!match) return ''
  const time = new Date(now + (match[1] === '-' ? -1 : 1) * Number(match[2]) * units[match[3] as keyof typeof units])
  return Number.isFinite(time.getTime()) && time.getUTCFullYear() >= 1 && time.getUTCFullYear() <= 9999 ? time.toISOString() : ''
}
