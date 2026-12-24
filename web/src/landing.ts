import { computed, onBeforeUnmount, onMounted, ref, watch, type ComputedRef, type InjectionKey } from 'vue'
import { Activity, AppWindow, Bolt, Box, ChartNoAxesCombined, Compass, Database, Factory, FileText, Gauge, Globe2,
  HardHat, Layers3, LayoutGrid, MessageSquareText, Network, Package, Settings2 } from 'lucide-vue-next'
import { identity, request } from './api'
import { language, type Language } from './preferences'
import type { AppLink } from './platform'
import { defaultColumns, type FleetColumn } from './fleetColumns'
import { version } from '../package.json'

export const portalVersion = version
export const icons = { globe: Globe2, layers: Layers3, 'hard-hat': HardHat, network: Network, database: Database,
  chart: ChartNoAxesCombined, activity: Activity, window: AppWindow, box: Box, message: MessageSquareText,
  package: Package, settings: Settings2, gauge: Gauge, factory: Factory, bolt: Bolt, compass: Compass, grid: LayoutGrid }
export type IconName = keyof typeof icons
export type Labels = Record<Language, string>
export type Appearance = { icon: IconName; category: Labels }
type TextField = 'title' | 'overline' | 'plants_label' | 'browse_label' | 'atlas_label'
export type Layout = Record<TextField, Labels> & {
  show_plants: boolean; animation: boolean; quick_links: string[]; quick_style: 'chips' | 'rows'
  quick_align: 'start' | 'center'; modules: Record<string, Appearance>
}
export const labels = (en: string, tr = en): Labels => ({ en, tr })
export const local = (text: Labels) => text[language.value]
export const iconLabels: Record<IconName, Labels> = {
  globe: labels('Globe','Küre'), layers: labels('Layers','Katmanlar'), 'hard-hat': labels('Hard hat','Baret'),
  network: labels('Network','Ağ'), database: labels('Database','Veritabanı'), chart: labels('Chart','Grafik'),
  activity: labels('Pulse','Nabız'), window: labels('Window','Pencere'), box: labels('Box','Kutu'),
  message: labels('Message','Mesaj'), package: labels('Package','Paket'), settings: labels('Settings','Ayarlar'),
  gauge: labels('Gauge','Gösterge'), factory: labels('Factory','Fabrika'), bolt: labels('Bolt','Şimşek'),
  compass: labels('Compass','Pusula'), grid: labels('Grid','Izgara'),
}
export const defaultLayout: Layout = {
  title: labels('yont.io'), overline: labels('Shape your own AI', 'Kendi yapay zekânı şekillendir.'), plants_label: labels('Plants'),
  browse_label: labels('Browse modules', 'Modüllere göz at'), atlas_label: labels('yont.io Atlas'),
  show_plants: true, animation: true, quick_links: ['trend', 'events', 'dataport'], quick_style: 'chips',
  quick_align: 'start', modules: {},
}
const groups = { field: labels('Field operations', 'Saha'), monitoring: labels('Monitoring', 'İzleme'),
  workspace: labels('Workspace', 'Çalışma alanı'), extensions: labels('Extensions', 'Uzantılar'),
  admin: labels('Administration', 'Yönetim') }
export const categories = Object.values(groups)
const bundled: Record<string, [IconName, Labels]> = {
  map: ['globe', groups.field], atlas: ['layers', groups.field], plants: ['hard-hat', groups.field],
  explorer: ['network', groups.monitoring], dataport: ['database', groups.monitoring], reports: ['chart', groups.monitoring], trend: ['chart', groups.monitoring],
  events: ['activity', groups.monitoring], vision: ['window', groups.workspace], artifacts: ['box', groups.workspace],
  feedback: ['message', groups.workspace], admin: ['settings', groups.admin],
}
export function appearance(layout: Layout, id: string): Appearance {
  if (Object.hasOwn(layout.modules, id)) return layout.modules[id]
  const [icon, category] = Object.hasOwn(bundled, id) ? bundled[id] : ['package' as const, groups.extensions]
  return { icon, category }
}
export function decorate(apps: AppLink[], layout: Layout) {
  const trendIcon = appearance(layout, 'trend').icon
  return apps.map(app => {
    const style = appearance(layout, app.id)
    // Older saved layouts often give both links the same chart. Keep distinct custom icons intact.
    const icon = app.id === 'reports' && style.icon === trendIcon ? FileText : icons[style.icon]
    return { ...app, icon, group: local(style.category) }
  })
}
export function grouped(apps: AppLink[]) {
  const groups = new Map<string, AppLink[]>()
  for (const app of apps) {
    if (!groups.has(app.group)) groups.set(app.group, [])
    groups.get(app.group)!.push(app)
  }
  return [...groups]
}

type FleetSettings = { fleet_columns:FleetColumn[]; fleet_revision:number }
type MapPalette = { map_colors: Record<string, string>; map_revision: number }
type PortalState = { database: string; revision: number; layout: Partial<Layout> } & Partial<MapPalette & FleetSettings>
export function usePortalSettings() {
  const layout = ref<Layout>(defaultLayout)
  const revision = ref(0)
  const mapColors = ref<Record<string, string>>({})
  const mapRevision = ref(0)
  const fleetColumns = ref<FleetColumn[]>(defaultColumns), fleetRevision = ref(0)
  const database = ref('')
  const status = ref<'checking' | 'online' | 'offline'>('checking')
  const owner = computed(() => identity.value?.subject)
  let reader: AbortController | undefined
  let timer: number
  function applyColors(state: Partial<MapPalette>) {
    if (state.map_revision && state.map_revision > mapRevision.value && state.map_colors) {
      mapColors.value = state.map_colors
      mapRevision.value = state.map_revision
    }
  }
  function applyFleet(state: Partial<FleetSettings>) {
    if (state.fleet_revision && state.fleet_revision > fleetRevision.value) {
      fleetColumns.value = state.fleet_columns?.length ? state.fleet_columns : defaultColumns
      fleetRevision.value = state.fleet_revision
    }
  }
  async function saveColumns(columns: FleetColumn[], expected: number) {
    const subject = owner.value
    const state = await request<FleetSettings>('/session/fleet-columns','PUT',{ columns,revision:expected })
    if (owner.value === subject) applyFleet(state)
    return state.fleet_revision
  }
  function apply(state: PortalState) {
    applyFleet(state)
    applyColors(state)
    if (state.revision < revision.value) return
    if (state.revision !== revision.value) layout.value = { ...defaultLayout, ...state.layout }
    revision.value = state.revision
    database.value = state.database
    status.value = 'online'
  }
  async function refresh() {
    if (!owner.value || reader || document.hidden) return
    const controller = new AbortController()
    reader = controller
    const timeout = window.setTimeout(() => controller.abort(), 6000)
    try {
      const state = await request<PortalState>('/session/portal', 'GET', undefined, controller.signal)
      if (reader === controller) apply(state)
    } catch {
      if (reader === controller) status.value = 'offline'
    } finally {
      clearTimeout(timeout)
      if (reader === controller) reader = undefined
    }
  }
  async function save(value: Layout, expected: number) {
    const subject = owner.value
    const state = await request<PortalState>('/session/portal', 'PUT', { layout: value, revision: expected })
    if (owner.value === subject) apply(state)
    return state.revision
  }
  function offline() { reader?.abort(); status.value = 'offline' }
  async function saveColors(colors: Record<string, string>, expected: number) {
    const subject = owner.value
    const state = await request<MapPalette>('/session/map-colors','PUT',{ colors, revision: expected })
    if (owner.value === subject) applyColors(state)
    return state.map_revision
  }
  watch(owner, () => {
    reader?.abort(); reader = undefined
    layout.value = defaultLayout; revision.value = 0; database.value = ''; status.value = 'checking'
    mapColors.value = {}; mapRevision.value = 0; fleetColumns.value = defaultColumns; fleetRevision.value = 0
    void refresh()
  }, { immediate: true })
  onMounted(() => {
    timer = window.setInterval(refresh, 30000)
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('online', refresh)
    window.addEventListener('offline', offline)
  })
  onBeforeUnmount(() => {
    window.clearInterval(timer); reader?.abort(); reader = undefined
    document.removeEventListener('visibilitychange', refresh)
    window.removeEventListener('online', refresh)
    window.removeEventListener('offline', offline)
  })
  return { layout, database, status, revision, refresh, save, mapColors, mapRevision, saveColors, fleetColumns, fleetRevision, saveColumns }
}
export const settingsKey: InjectionKey<ReturnType<typeof usePortalSettings>> = Symbol('portal settings')
export const availableAppsKey: InjectionKey<ComputedRef<AppLink[]>> = Symbol('installed portal apps')

export const releases = [
  { version: portalVersion, entries: [
    labels('The self-hosted site starts empty. The Watt2Work demo uses synthetic data. Open the source from GitHub in the navigation bar.', 'Yerel kurulum boş başlar. Watt2Work demosu sentetik verilerle çalışır. Kaynak koda üst menüdeki GitHub bağlantısından ulaşabilirsiniz.'),
  ] },
  { version: '0.6.0', entries: [
    labels('Open Plants from Menu to see the fleet, live power and links to each facility. Administrators can configure inventory columns.', 'Menü üzerinden Plants ile filo, anlık güç ve tesis bağlantıları açılır. Yöneticiler filo kolonlarını düzenleyebilir.'),
    labels('The facility map shows generating units, capacity by technology, historical readings and timed facility presentations.', 'Tesis haritası üniteleri, teknolojiye göre kurulu kapasiteyi, geçmiş ölçümleri ve süreli tesis sunumunu gösterir.'),
  ] },
  { version: '0.5.0', entries: [
    labels('The home screen opens a facility in Atlas with its latest power reading.', 'Ana sayfa, seçilen tesisi son güç ölçümüyle Atlas’ta açar.'),
    labels('Administrators can edit the home screen, module categories, icons and quick links.', 'Yöneticiler ana sayfayı, modül kategorilerini, ikonları ve hızlı bağlantıları düzenleyebilir.'),
  ] },
  { version: '0.4.0', entries: [
    labels('The shared portal brings facility modules together and adds installation topology to Administration.', 'Ortak portal tesis modüllerini bir araya getirir. Yönetim paneli kurulum topolojisini gösterir.'),
  ] },
]
