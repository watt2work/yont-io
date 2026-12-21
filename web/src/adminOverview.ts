import { locale } from './preferences'
import { ApiError, describeError, request } from './api'
import type { PlatformSite } from './platform'

export type AdminUsage = {
  site_id: string
  daily_active: number
  weekly_active: number
  items: { module: string; actions: number; users: number }[]
}
type Reading = { target: string; status: string; reading: number | null; observed_at: string | null }
export type AdminSystem = {
  site_id: string
  items: { source_id: string; active: boolean }[]
  topology?: Reading[]
}
export type SiteOverview = {
  site: PlatformSite
  system?: AdminSystem
  usage?: AdminUsage
  errors: string[]
}

async function readSiteAdmin<T extends { site_id: string }>(site: PlatformSite, area: string, signal: AbortSignal) {
  const data = await request<T>('/admin/' + area + '?' + new URLSearchParams({ site_id: site.id }), 'GET', undefined, signal, site.id)
  if (data.site_id !== site.id) throw new ApiError(502, 'Yanıtın tesis kimliği eşleşmedi.')
  return data
}

export const readSiteSystem = (site: PlatformSite, signal: AbortSignal) => readSiteAdmin<AdminSystem>(site, 'system', signal)

export async function readSiteOverview(site: PlatformSite, signal: AbortSignal): Promise<SiteOverview> {
  const [system, usage] = await Promise.allSettled([readSiteSystem(site, signal), readSiteAdmin<AdminUsage>(site, 'usage', signal)])
  const overview: SiteOverview = { site, errors: [] }
  if (system.status === 'fulfilled') overview.system = system.value
  else overview.errors.push('Sistem verileri alınamadı.', describeError(system.reason))
  if (usage.status === 'fulfilled') overview.usage = usage.value
  else overview.errors.push('Kullanım verileri alınamadı.', describeError(usage.reason))
  return overview
}

export function systemStatus(system?: AdminSystem, now?: number) {
  const readings = (system?.topology ?? []).filter(item => {
    if (now === undefined) return true
    const age = now - Date.parse(item.observed_at ?? '')
    return age >= -1000 && age <= 30000
  })
  const broker = readings.find(item => item.target === 'MQTT bağlantısı')
  let connection: 'Erişilebilir' | 'Erişilemiyor' | 'İzlenemiyor' = 'İzlenemiyor'
  if (broker?.observed_at && broker.reading === 1 && broker.status === 'Güncel') connection = 'Erişilebilir'
  if (broker?.observed_at && broker.reading === 0 && broker.status === 'Erişilemiyor') connection = 'Erişilemiyor'
  const counts = system?.items.map(source => {
    const queue = readings.find(item => item.target === 'Bekleyen ölçümler · ' + source.source_id)
    return queue?.status === 'Güncel' && queue.observed_at ? queue.reading : null
  }) ?? []
  const pending = counts.length && counts.every((count): count is number => count !== null && Number.isFinite(count) && count >= 0)
    ? counts.reduce((total, count) => total + count, 0) : null
  return { connection, pending, active: system?.items.filter(item => item.active).length }
}

export function rankedModules(sites: SiteOverview[]) {
  const byModule = new Map<string, { module: string; total: number; counts: Map<string, number> }>()
  for (const { site, usage } of sites) {
    for (const item of usage?.items ?? []) {
      const row = byModule.get(item.module) ?? { module: item.module, total: 0, counts: new Map<string, number>() }
      row.counts.set(site.id, item.actions)
      row.total += item.actions
      byModule.set(item.module, row)
    }
  }
  return [...byModule.values()].sort((a, b) => b.total - a.total || a.module.localeCompare(b.module, locale.value))
}
