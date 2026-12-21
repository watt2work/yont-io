import { API_BASE, ApiError, number, sitePath } from '../api'
import { t } from '../i18n'
import { modules, feedbackStatus } from '../navigation'

export type Site = { id: string; name: string; roles?: string[]; modules?: { id: string; name: string }[] }
export type Attachment = {
  id: string
  filename: string
  media_type: string
  size: number
  sha256: string
  scan_state?: 'pending' | 'rejected' | 'clean' | null
  scan_reason?: string | null
  card_available?: boolean
}
export type History = { at: string; kind: string; status: string | null }
export type Entry = {
  id: string
  site_id: string
  equipment_id: string | null
  title: string
  description: string
  module: string
  kind: string
  status: string
  owner: string
  submitted_by: string
  fde: string | null
  costs: { currency: string; total: string }[]
  cost_pending: boolean
  target_hours: number
  created_at: string
  updated_at: string
  content_revision: number
  events: History[]
  attachment_count: number
  alarm_id: string | null
  alarm_equipment: string | null
  change_ref: string | null
  test_ref: string | null
  release_ref: string | null
  resolution: string | null
}
export type Detail = Entry & {
  blobs: Attachment[]
  messages: { kind: string; actor: string; body: string; at: string }[]
}
export type Run = {
  id: string
  owner: string
  status: string
  started_at: string
  model_id: string
  prompt: string
  plan: string | null
  code: string | null
  error: string | null
  cost: string | null
  currency: string | null
  input_price: string | null
  output_price: string | null
  usage: { stage: string; input_tokens: number | null; output_tokens: number | null }[]
}
export const categories: Record<string, string> = {
  bug: 'Hata',
  suggestion: 'Öneri',
  question: 'Soru',
  feature: 'Özellik talebi',
  artifacts: 'Artifacts',
}
export { states, transitions } from './lifecycle'
export function moduleName(id: string, sites: Site[] = []) {
  return t(
    modules.find((m) => m.id === id)?.label ??
      ({ general: 'Genel', admin: 'Yönetim', facilities: 'Tesisler' } as Record<string, string>)[id] ??
      sites.flatMap((s) => s.modules ?? []).find((m) => m.id === id)?.name ??
      id,
  )
}
export function label(field: 'module' | 'kind' | 'status', value: string, sites: Site[]) {
  if (field === 'status') return feedbackStatus(value)
  if (field === 'kind') return t(categories[value] ?? value)
  return moduleName(value, sites)
}
export const money = (value: string, currency: string) => number(Number(value), 12) + ' ' + currency
export const blobUrl = (site: string, id: string, blob: string, preview = false) =>
  sitePath(API_BASE + '/feedback/' + id + '/blobs/' + blob + (preview ? '?preview=true' : ''), site)
export type LocalFile = { id: string; file: File }
export async function upload(site: string, item: LocalFile) {
  const query = new URLSearchParams({ site_id: site, filename: item.file.name })
  const response = await fetch(sitePath(API_BASE + '/feedback/blobs/' + item.id + '?' + query, site), {
    method: 'PUT',
    credentials: 'same-origin',
    body: item.file,
    headers: { 'Content-Type': 'application/octet-stream' },
  })
  if (!response.ok) {
    const detail = await response.json().catch(() => null)
    throw new ApiError(
      response.status,
      typeof detail?.detail === 'string' ? detail.detail : 'Dosya yüklenemedi.',
    )
  }
}
