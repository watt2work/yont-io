import { Activity, ChartNoAxesCombined, Gauge, NotebookPen, ScanLine } from 'lucide-vue-next'
import { request, type Asset } from '../api'
import { t } from '../i18n'
import { signalLabel } from '../navigation'

export const kinds = {
  trend: { label: 'Trend', icon: ChartNoAxesCombined },
  value: { label: 'Sayısal değer', icon: ScanLine },
  gauge: { label: 'Gösterge', icon: Gauge },
  quality: { label: 'Veri kalitesi', icon: Activity },
  note: { label: 'Vardiya notu', icon: NotebookPen },
}
export type Kind = keyof typeof kinds
export type Colour = 'blue' | 'teal' | 'amber' | 'violet'
export type Widget = {
  id: string
  kind: Kind
  title: string
  x: number
  y: number
  w: number
  h: number
  color: Colour
  equipment_id: string
  signal: string
  source: string | null
  text: string
  minimum: number
  maximum: number
}
export type Design = {
  title: string
  cards: Widget[]
  shared: boolean
  folder: string
  labels: string[]
  time_range: '15m' | '1h' | '24h'
  palette: 'slate' | 'ocean' | 'forest'
  refresh_seconds: 15 | 30 | 60
}
export type Display = Design & {
  id: string
  owner: string
  owner_name: string
  editable: boolean
  revision: number
  site_id: string
  favourite: boolean
  last_opened: string | null
  updated_at: string
  legacy: boolean
}
export type Library = { displays: Display[]; folders: string[]; can_create: boolean; start_id: string | null }
export type Site = { id: string; name: string }
export type Shelf = Library & { site: Site }
export const maxWidgets = 48
export const clamp = (n: number, min: number, max: number) => Math.max(min, Math.min(max, Math.round(n)))
export const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value))
export const signalIds = (asset?: Asset) =>
  (asset?.signals ?? []).filter((s): s is string => typeof s === 'string')
export const dataAssets = (assets: Asset[]) => assets.filter((a) => a.kind !== 'site' && signalIds(a).length)
export const blank = (folder = ''): Design => ({
  title: t('Adsız ekran'),
  folder,
  labels: [],
  cards: [],
  time_range: '1h',
  shared: false,
  palette: 'slate',
  refresh_seconds: 30,
})
export function designOf(display: Design): Design {
  const { title, folder, labels, cards, time_range, shared, palette, refresh_seconds } = display
  return copy({ title, folder, labels, cards, time_range, shared, palette, refresh_seconds })
}
export function widget(kind: Kind, asset?: Asset): Widget {
  const signal = kind === 'note' ? '' : signalIds(asset)[0] || ''
  return {
    id: crypto.randomUUID(),
    kind,
    title: signal && kind !== 'quality' ? signalLabel(signal) : t(kinds[kind].label),
    x: 0,
    y: 0,
    w: kind === 'trend' ? 8 : 4,
    h: kind === 'trend' ? 5 : 3,
    equipment_id: kind === 'note' ? '' : asset?.id || '',
    signal,
    source: null,
    text: '',
    minimum: 0,
    maximum: 100,
    color: kind === 'quality' ? 'teal' : kind === 'note' ? 'amber' : 'blue',
  }
}
export function place(item: Widget, cards: Widget[]) {
  for (let y = 0; y <= 250; y++) {
    for (let x = 0; x <= 12 - item.w; x++) {
      if (cards.every((c) => x + item.w <= c.x || x >= c.x + c.w || y + item.h <= c.y || y >= c.y + c.h)) {
        item.x = x
        item.y = y
        return
      }
    }
  }
}
export function layoutTemplate(type: 'equipment' | 'shift', asset: Asset) {
  const types: Kind[] = type === 'shift' ? ['trend', 'value', 'quality', 'note'] : ['trend', 'value', 'gauge']
  const cards: Widget[] = []
  for (const kind of types) {
    const card = widget(kind, asset)
    if (kind === 'note') card.w = 12
    if (kind === 'trend') card.h = 6
    place(card, cards)
    cards.push(card)
  }
  return cards
}
export function folderPaths(paths: string[]) {
  const folders = new Set<string>()
  for (const path of paths.filter(Boolean)) {
    const parts = path.split('/')
    parts.forEach((_, i) => { folders.add(parts.slice(0, i + 1).join('/')) })
  }
  return [...folders].sort((a, b) => a.localeCompare(b))
}
export function visionApi<T>(site: string, path: string, method = 'GET', data?: unknown, signal?: AbortSignal) {
  const separator = path.includes('?') ? '&' : '?'
  return request<T>(
    '/vision' + path + separator + new URLSearchParams({ site_id: site }),
    method,
    data,
    signal,
    site,
  )
}
