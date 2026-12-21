import { BatteryCharging, Droplets, Factory, FileBox, Flame, Sun, Wind, Zap } from 'lucide-vue-next'
import type { RouteLocationRaw } from 'vue-router'
import { request } from '../api'
import type { PlatformSite } from '../platform'

export type PlantEntry = {
  site: PlatformSite
  name: string
  technology: string
  color: string
  twin: RouteLocationRaw | null
}
export type StudyEntry = {
  site: Pick<PlatformSite, 'id'>; name: string; color: string; studyId: string; badge: string; filename: string; siteName: string
}
export type CardEntry = PlantEntry | StudyEntry
export const iconNames = {
  auto: 'Teknolojiye göre', factory: 'Fabrika', hydro: 'Hidroelektrik', wind: 'Rüzgâr',
  solar: 'Güneş', thermal: 'Termik', storage: 'Depolama', bolt: 'Elektrik',
}
const icons = { factory: Factory, hydro: Droplets, wind: Wind, solar: Sun, thermal: Flame, storage: BatteryCharging, bolt: Zap }
export type CardIcon = keyof typeof iconNames
export function cardIcon(icon: CardIcon, technology?: string) {
  if (icon !== 'auto') return icons[icon]
  if (!technology) return FileBox
  if (Object.hasOwn(icons, technology)) return icons[technology as keyof typeof icons]
  return ['gas', 'coal', 'oil', 'geothermal', 'thermal'].includes(technology) ? Flame : Factory
}
export type Person = { subject: string; display_name: string }
export type CardFields = {
  description: string; icon: CardIcon; labels: string[]; card_color: string | null; accent_color: string | null
}
export type PlantCard = CardFields & {
  site_id: string; contributors: Person[]; revision: number; active: boolean; created_at: string; updated_at: string
  liked: boolean; like_count: number; favorite: boolean
}
export type CardResult = { card: PlantCard | null }
export function cardRequest<T>(site: string, path: string, method: 'GET'|'PUT', data?: unknown, signal?: AbortSignal, studyId?: string) {
  const base = studyId ? '/artifact-cards/' + encodeURIComponent(studyId) : '/plant-card'
  return request<T>(base + path + '?' + new URLSearchParams({ site_id: site }), method, data, signal, site)
}
function contrastingInk(hex: string) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179 ? '#000000' : '#ffffff'
}
export function cardStyle(card: Pick<CardFields, 'card_color'|'accent_color'>, technologyColor: string) {
  const accent = card.accent_color || technologyColor
  return {
    '--card-surface': card.card_color || 'var(--surface)',
    '--card-ink': card.card_color ? contrastingInk(card.card_color) : 'var(--text)',
    '--card-accent': accent,
    '--badge-surface': contrastingInk(accent),
  }
}
