import { t } from './i18n'
import { Package, Settings2 } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted, type Component, type InjectionKey, type Ref } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { ApiError, describeError, identity, request, type Session } from './api'
import { useLoad, type ModuleManifest } from './context'
import { modules } from './navigation'

export type PlatformSite = {
  id: string
  name: string
  modules: ModuleManifest[]
  roles: string[]
  synthetic?: boolean
  equipmentIds?: string[] | null
  error?: string
}
// The sites the signed-in user can pick in the page header (App.vue), for pages that own their own site picker.
export const scopeSitesKey: InjectionKey<Readonly<Ref<PlatformSite[]>>> = Symbol('scope-sites')
export type AppLink = {
  id: string
  label: string
  title: string
  group: string
  icon: Component
  to: RouteLocationRaw
}

export function usePlatformSites() {
  let current: PlatformSite[] = []
  const directory = useLoad(async signal => {
    const catalog = identity.value?.site_catalog ?? {}
    const sites = await Promise.all(Object.entries(catalog).map(async ([id, name]): Promise<PlatformSite | undefined> => {
      try {
        const [listing, access] = await Promise.all([
          request<{ modules: ModuleManifest[] }>('/modules', 'GET', undefined, signal, id),
          request<Session>('/session', 'GET', undefined, signal, id),
        ])
        return { id, name, modules: listing.modules.filter(item => item.enabled !== false), roles: access.roles,
          synthetic: access.synthetic, equipmentIds: access.equipment_ids }
      } catch (error) {
        if (error instanceof ApiError && error.status === 403) return undefined
        return { id, name, modules: [], roles: [], error: describeError(error) }
      }
    }))
    const next = sites.filter((site): site is PlatformSite => Boolean(site))
    // An unchanged directory keeps its identity: a new array makes every page that reads it load again.
    if (JSON.stringify(next) !== JSON.stringify(current)) current = next
    return current
  })
  // A grant or a module installation can change in a different browser session.
  const recheck = () => { if (identity.value?.site_catalog && !document.hidden) directory.refresh() }
  let timer: number
  onMounted(() => {
    document.addEventListener('visibilitychange', recheck)
    timer = window.setInterval(recheck, 60000)
  })
  onBeforeUnmount(() => { document.removeEventListener('visibilitychange', recheck); window.clearInterval(timer) })
  return directory
}

export function hasModule(site: PlatformSite, id: string) {
  if (id === 'dashboard') return !site.error
  if (id === 'admin') return site.roles.some(role => role === 'admin' || role === 'fde')
  return site.modules.some(module => module.id === id)
}

// Display the bundled module's translation while preserving its signed metadata.
export function moduleText(module: ModuleManifest, field: 'name' | 'description') {
  const value = module[field] || module.name
  const bundled = field === 'name' ? 'Üretim Sürekliliği' : 'Seçili ekipmanın güç ve yatak sıcaklığı ölçümlerini aynı üretim görünümünde karşılaştırın.'
  return module.id === 'custom-uretim-surekliligi' && value === bundled ? t(value) : value
}

export function appLinks(manifest: ModuleManifest[], admin: boolean): AppLink[] {
  const links: AppLink[] = []
  for (const item of manifest) {
    const builtin = modules.find(module => module.id === item.id)
    if (builtin) links.push({ ...builtin, label: t(builtin.label), title: t(builtin.id === 'feedback' ? 'Hatalar ve öneriler' : builtin.title), group: t(builtin.group), to: { name: builtin.id } })
    else if (item.view === 'series_board') links.push({
      id: item.id, label: moduleText(item, 'name'), title: moduleText(item, 'description'),
      group: t('Uzantılar'), icon: Package, to: { name: 'extension', params: { id: item.id } },
    })
  }
  if (admin) links.push({ id: 'admin', label: t('Yönetim'), title: t('Tesis kullanımı ve ayarları'),
    group: t('Yönetim'), icon: Settings2, to: { name: 'admin', params: { tab: '' } } })
  return links
}
