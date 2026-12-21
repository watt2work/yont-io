import { Activity, BarChart3, CalendarClock, Code, Columns3, Compass, CreditCard, Database, HardDrive, KeyRound, LayoutDashboard, Mail as MailIcon,
  Map as MapIcon, Network, PanelTop, Server, Settings2, Tags, TrendingUp, Wallet } from 'lucide-vue-next'
import type { Component } from 'vue'
import { t } from '../i18n'
import { adminTabs } from '../navigation'

// The administration sections, grouped for the sidebar's nested list (and its collapsed-rail flyout).
// Which ones a person sees depends on their role, exactly as the former inner administration sidebar did.
export type AdminSection = { id: string; label: string; icon: Component }
export type AdminGroup = { label: string; items: AdminSection[] }

const adminOnly = ['access', 'analytics', 'growth', 'storage', 'cron', 'connections', 'mail']
const portalOnly = ['explorer', 'landing', 'map', 'fleet']
const grouped = [
  { label: 'Genel', ids: ['', 'analytics', 'growth', 'usage', 'topology'] },
  { label: 'Ekip', ids: ['access', 'development', 'subscriptions', 'costs', 'pricing'] },
  { label: 'İşletim', ids: ['system', 'storage', 'cron', 'connections', 'mail'] },
  { label: 'Portal', ids: ['portal', 'landing', 'map', 'fleet', 'explorer'] },
]
const icons: Record<string, Component> = { '': LayoutDashboard, analytics: BarChart3, growth: TrendingUp, usage: Activity, topology: Network, access: KeyRound,
  development: Code, subscriptions: CreditCard, costs: Wallet, pricing: Tags, system: Server, storage: HardDrive, cron: CalendarClock, connections: Database,
  mail: MailIcon, portal: Settings2, landing: PanelTop, map: MapIcon, fleet: Columns3, explorer: Compass }

/** `access`: administrator of at least one managed facility; `portal`: platform-level portal editor. */
export function adminGroups(access: boolean, portal: boolean): AdminGroup[] {
  const tabs = [{ id: '', label: 'Genel bakış' }, ...adminTabs.filter(tab =>
    (!adminOnly.includes(tab.id) || access) &&
    (!portalOnly.includes(tab.id) || portal || (tab.id === 'explorer' && access)))]
  return grouped.map(group => ({
    label: group.label,
    items: group.ids.flatMap(id => {
      const tab = tabs.find(item => item.id === id)
      return tab ? [{ id, label: tab.label, icon: icons[id] }] : []
    }),
  })).filter(group => group.items.length)
}

// Description under the page title. Overview and Topology introduce themselves inside their own content.
const written: Record<string, string> = {
  landing: 'Bu ayarlar bu kurulumdaki tüm kullanıcıların ana sayfasına uygulanır.',
  fleet: 'Plants tablosunun sırasını, görünürlüğünü ve iki dildeki başlıklarını düzenleyin.',
  map: 'Ünite işaretleri ve kapasite lejantı bu teknoloji renklerini kullanır.',
}
export function adminDescription(id: string): string | undefined {
  const tab = adminTabs.find(item => item.id === id)
  if (!tab || id === 'topology') return undefined
  return t(written[id] ?? tab.description)
}
