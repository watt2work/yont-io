<script setup lang="ts">
import { language, theme } from './preferences'
import { t } from './i18n'
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { activeSite, ApiError, API_BASE, assetList, describeError, identity, request, session, siteAccess, type Asset, type Session } from './api'
import { assetKey, manifestKey, useScope, type ModuleManifest } from './context'
import { adminTabs, modules } from './navigation'
import { adminDescription } from './shell/adminSections'
import { hasThermalTwin } from './plants/thermal/model'
import { appLinks, hasModule, scopeSitesKey, usePlatformSites } from './platform'
import ExplorerCounters from './explorer/Counters.vue'
import { isHydroUnit } from './plants/hydro/model'
import PortalHeader from './components/PortalHeader.vue'
import AppSidebar from './shell/AppSidebar.vue'
import PageHeader from './ui/PageHeader.vue'
import PlantsFleet from './plants/PlantsFleet.vue'
import HomeLanding from './components/HomeLanding.vue'
import SiteAccess from './components/SiteAccess.vue'
import { demoBuild } from './distribution'
import { availableAppsKey, decorate, defaultLayout, settingsKey, usePortalSettings, type Appearance } from './landing'
import './portal.css'
import './shell/shell.css'
import YontBrand from './components/YontBrand.vue'
import LoginPanel from './login/LoginPanel.vue'
import ProjectIntro from './login/ProjectIntro.vue'
import { Toaster } from './ui'
import ScopeSelectors from './components/ScopeSelectors.vue'
import Notifications from './components/Notifications.vue'
import { usePortalHeartbeat } from './presence'


const films = import.meta.glob<{ default: import('vue').Component }>('./login/SantralPilotFilm.vue')
const film = films['./login/SantralPilotFilm.vue']
const SantralPilotFilm = demoBuild && film ? defineAsyncComponent(film) : null
const PilotEntry = demoBuild ? defineAsyncComponent(() => import('./santralpilot/PilotEntry.vue')) : null
const PlantsDirectory = defineAsyncComponent(() => import('./components/PlantsDirectory.vue'))
const Atlas = defineAsyncComponent(() => import('./components/Geography.vue'))
// Module pages carry the artifact galleries and measurement panels; the shell does not need them up front.
const PlatformModule = defineAsyncComponent(() => import('./components/PlatformModule.vue'))
const route = useRoute()
const router = useRouter()
watch(language, value => {
  const linkedLanguage = route.query.lang
  if ((linkedLanguage === 'en' || linkedLanguage === 'tr') && linkedLanguage !== value) {
    void router.replace({ path: route.path, query: { ...route.query, lang: value }, hash: route.hash })
  }
})
const pendingPath = ref('')
const stopBefore = router.beforeEach(to => { pendingPath.value = to.fullPath })
const stopAfter = router.afterEach(to => { if (pendingPath.value === to.fullPath) pendingPath.value = '' })
const stopError = router.onError(() => { pendingPath.value = '' })
onBeforeUnmount(() => { stopBefore(); stopAfter(); stopError() })
const assets = ref<Asset[]>([])
provide(assetKey, assets)
const { siteId, equipment, contextQuery, currentAsset, siteAsset } = useScope(assets)
const initializing = ref(true)
const browserColor = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')
watch([theme, initializing, () => Boolean(session.value)], ([, loading, signedIn]) => {
  const token = loading ? '--action' : signedIn ? '--bg' : '--login-bg'
  if (browserColor) browserColor.content = getComputedStyle(document.documentElement).getPropertyValue(token).trim()
}, { immediate: true, flush: 'post' })
type Provider = { mode?: 'pilot'|'oidc'; login_url?: string; methods?: string[]; synthetic?: boolean; module_appearance?: Record<string, Appearance> }
const provider = ref<Provider>()
const portal = usePortalSettings()
provide(settingsKey, portal)
const header = ref<InstanceType<typeof PortalHeader>>()
const authError = ref('')
const manifest = ref<ModuleManifest[] | null>(null)
provide(manifestKey, manifest)
const enabled = computed(() => manifest.value?.filter(module => module.enabled !== false).map(module => module.id) ?? null)
const platform = computed(() => Boolean(identity.value?.site_catalog))
const directory = usePlatformSites()
const sites = computed(() => directory.data.value ?? [])
const managedSites = computed(() => sites.value.filter(site => hasModule(site, 'admin')))
const explorerSites = computed(() => platform.value ? sites.value.filter(s => hasModule(s,'explorer')) :
  siteId.value && enabled.value?.includes('explorer') ? [{id:siteId.value,name:siteName.value}] : [])
const counterSites = computed(() => explorerSites.value.filter(s => !siteId.value || s.id===siteId.value).map(s=>s.id))
const routeModuleId = computed(() => String(route.name === 'extension' ? route.params.id : route.name || 'dashboard'))
usePortalHeartbeat(computed(() => route.query.fleet === 'plants' ? 'plants' : routeModuleId.value), siteId)
const eligible = computed(() => sites.value.filter(site => hasModule(site, routeModuleId.value)
  && (route.name !== 'admin' || route.params.tab !== 'access' || site.roles.includes('admin') || site.id === siteId.value)))
provide(scopeSitesKey, eligible)
const directoryIncomplete = computed(() => Boolean(identity.value?.unavailable_site_count || sites.value.some(site => site.error)))
const invalidSite = computed(() => platform.value && route.query.site != null && route.query.site !== '' && !siteId.value)
const presenting = computed(() => route.name === 'decision-case')
const home = computed(() => route.name === 'dashboard' && !route.query.site && !route.query.equipment)
const adminAccess = computed(() => platform.value ? managedSites.value.some(site => site.roles.includes('admin')) : Boolean(session.value?.roles.includes('admin')))
const adminPortal = computed(() => Boolean(identity.value?.roles.includes('admin')))
const isAdmin = computed(() => Boolean(identity.value?.roles.includes('admin') || managedSites.value.some(site => site.roles.includes('admin'))))
const allManifest = computed(() => {
  const combined = new Map<string, ModuleManifest>()
  for (const site of sites.value) for (const module of site.modules) {
    if (!combined.has(module.id)) combined.set(module.id, module)
  }
  return [...combined.values()]
})
const installedApps = computed(() => platform.value
  ? appLinks(allManifest.value, managedSites.value.length > 0 || Boolean(identity.value?.roles.includes('admin')))
  : appLinks(manifest.value?.filter(item => item.enabled !== false) || [], Boolean(session.value?.roles.some(role => ['admin','fde'].includes(role)))))
provide(availableAppsKey, installedApps)
const appMenu = computed(() => decorate(installedApps.value, portal.layout.value))
const emptySite = computed(() => Boolean(session.value && !session.value.synthetic && !platform.value && !siteId.value))
const modulesLoading = computed(() => platform.value ? directory.loading.value : Boolean(session.value && siteId.value && !manifest.value))
const headerApps = computed(() => {
  if (!identity.value) {
    const catalog = modules.filter(m => m.id !== 'dashboard').map(m => ({ id: m.id, name: m.label, route: '/' + m.id }))
    return decorate(appLinks(catalog, false), { ...defaultLayout, modules: provider.value?.module_appearance || {} })
  }
  return appMenu.value.map(app => {
    if (app.id === 'plants') return { ...app,to:{name:'plants'} }
    return platform.value ? app : { ...app,to:{path:router.resolve(app.to).path,query:app.id === 'events' ? {site:siteId.value} : contextQuery.value} }
  })
})
const atlasSites = computed(() => platform.value ? sites.value.filter(site => hasModule(site, 'atlas'))
  : siteId.value && enabled.value?.includes('atlas') ? [{ id: siteId.value, name: siteName.value, modules: manifest.value?.filter(m=>m.enabled!==false) || [],
    roles: session.value?.roles || [], synthetic:session.value?.synthetic, equipmentIds:session.value?.equipment_ids }] : [])
const atlasAvailable = computed(() => Boolean(atlasSites.value.length && !invalidSite.value &&
  (route.query.site == null || route.query.site === '' || atlasSites.value.some(site=>site.id===route.query.site))))
const fleetSites = computed(() => platform.value ? sites.value : siteId.value && session.value ? [{
  id:siteId.value,name:siteName.value,modules:manifest.value || [],roles:session.value.roles,equipmentIds:session.value.equipment_ids,synthetic:session.value.synthetic,
}] : [])
function closeFleet() {
  const {fleet,...query} = route.query
  void router.replace({path:route.path,query})
}
const activeApp = computed(() => appMenu.value.find(app => app.id === routeModuleId.value))
const directoryError = ref('')
const equipmentError = ref('')
const assetError = computed(() => directoryError.value || equipmentError.value)
const siteName = computed((): string => assets.value.find(asset => asset.id === siteId.value || asset.kind === 'site')?.name || siteId.value)
const equipmentOptions = computed(() => assets.value.filter(asset => asset.kind !== 'site' && asset.id !== siteId.value))
const artifactsFacility = computed(() => {
  const asset = siteAsset.value
  const grants = session.value?.equipment_ids
  if (route.name !== 'artifacts' || asset?.kind !== 'site' || asset.id !== siteId.value ||
      (grants && !grants.includes(asset.id))) return undefined
  return { ...asset, name: t('Tesis geneli') }
})
const scopeSites = computed(() => platform.value ? eligible.value : (session.value?.sites ?? []).map(id => ({ id, name: id === siteId.value ? siteName.value : id })))
const scopeControls = computed(() => {
  const facility = artifactsFacility.value
  const options = facility ? [facility, ...equipmentOptions.value] : equipmentOptions.value
  return {
    site: siteId.value, sites: scopeSites.value, all: platform.value, busy: Boolean(pendingPath.value),
    equipment: route.query.equipment ? equipment.value : facility?.id ?? equipment.value,
    equipmentOptions: siteId.value && !['admin','explorer','vision'].includes(String(route.name)) ? options : [],
  }
})
const activitySites = computed(() => {
  const id = routeModuleId.value
  if (!identity.value || invalidSite.value || ['dashboard','admin','facilities'].includes(id)) return []
  if (siteId.value) return enabled.value?.includes(id) ? [siteId.value] : []
  return platform.value ? eligible.value.map(site => site.id) : []
})
const activityContext = computed(() => JSON.stringify([identity.value?.subject, routeModuleId.value, siteId.value]))
let lastContext = ''
const reportedSites = new Set<string>()
watch([activityContext, activitySites], ([context, ids]) => {
  if (context !== lastContext) { reportedSites.clear(); lastContext = context }
  for (const site of ids) {
    if (reportedSites.has(site)) continue
    reportedSites.add(site)
    void request('/activity/' + routeModuleId.value + '?site_id=' + encodeURIComponent(site), 'POST', undefined, undefined, site).catch(() => {})
  }
})
const page = computed(() => modules.find(module => module.id === route.name))
// Plants without a site is the fleet directory page; with a site it is that plant's digital twin.
const fleetPage = computed(() => route.name === 'plants' && !route.query.site)
const bleed = computed(() => route.name === 'map' || route.name === 'atlas')
const crumbGroup = computed(() => route.meta.deepConsole ? t('Platform') : home.value ? '' : activeApp.value?.group || '')
const crumbLabel = computed(() => route.meta.deepConsole ? 'Deep Console' : home.value ? t('Ana sayfa') : route.name === 'admin' ? (route.params.tab ? pageTitle.value : t('Genel bakış')) : moduleLabel.value)
const plantHasHeading = computed(() => route.name === 'plants' && (isHydroUnit(currentAsset.value, siteAsset.value)
  || hasThermalTwin(currentAsset.value, siteAsset.value, session.value?.simulation)))
const moduleLabel = computed(() => {
  if (route.name === 'dashboard') return t('Operasyon özeti')
  if (route.name === 'decision-case') return t('Etkileşimli vakalar')
  if (route.name === 'battery-showcase') return t('İrem’in batarya dijital ikizleri')
  if (route.name === 'santralpilot') return t('SantralPilot AI Denemesi')
  if (route.name === 'facilities') return t('Tüm tesisler')
  return activeApp.value?.label || t(page.value?.label ?? (route.name === 'admin' ? 'Yönetim' : 'Modül'))
})
// Administration pages are titled by their section; the overview keeps the module name.
const pageTitle = computed(() => {
  const tab = route.name === 'admin' ? adminTabs.find(item => item.id === route.params.tab) : undefined
  return tab ? t(tab.label) : moduleLabel.value
})
const pageDescription = computed(() => route.name === 'admin' ? adminDescription(String(route.params.tab ?? '')) : undefined)
const showScope = computed(() => {
  const name = String(route.name)
  if (['atlas', 'events', 'explorer'].includes(name) || (name === 'dataport' && route.query.view !== 'live')) return false
  if (fleetPage.value && !platform.value) return false
  if (!platform.value) return true
  if (invalidSite.value || name === 'facilities') return false
  // The administration owns the one site picker of its header (AdminWorkspace: "Yönetilen tesis").
  if (name === 'admin') return false
  if (eligible.value.length) return true
  return Boolean(siteId.value && !plantHasHeading.value && !['admin', 'map', 'trend'].includes(name))
})
const scopedRoutes = new Set(['dashboard','plants','trend'])
const needsEquipment = computed(() => scopedRoutes.has(String(route.name)) && !equipment.value)
const routeDisabled = computed(() => page.value && page.value.id !== 'dashboard' && enabled.value && !enabled.value.includes(page.value.id))

const loginQueryFields = ['site', 'equipment', 'assembly', 'inspect', 'fleet', 'display', 'mode', 'owner', 'library', 'folder', 'at', 'compose', 'from', 'item', 'study', 'kind'] as const
const trendQueryFields = ['trendView', 'signal', 'source', 'start', 'end', 'known', 'history', 'series'] as const
function rememberModule() {
  try {
    const id = route.name === 'santralpilot' ? 'santralpilot' : modules.find(module => module.id === route.name)?.id || 'dashboard'
    const scope = new URLSearchParams()
    for (const field of id === 'trend' ? [...loginQueryFields, ...trendQueryFields] : loginQueryFields) {
      const value = route.query[field]
      if (typeof value === 'string' && value) scope.set(field, value)
      else if (field === 'series' && Array.isArray(value)) {
        for (const series of value.slice(0, 64)) if (series) scope.append(field, series)
      }
    }
    if (route.name==='explorer' && route.query.tab==='requests' && typeof route.query.request==='string') {
      sessionStorage.setItem('yont-io.login-alarm-request', route.fullPath)
    } else sessionStorage.removeItem('yont-io.login-alarm-request')
    sessionStorage.setItem('yont-io.login-module', id)
    sessionStorage.setItem('yont-io.login-scope', scope.toString())
  } catch { /* Sign-in also works with session storage disabled. */ }
}
async function restore() {
  initializing.value = true
  try {
    const [configuration, signedIn] = await Promise.allSettled([
      request<Provider>('/session/providers'),
      request<Session>('/session'),
    ])
    // Deep links can still be loading their scene when the session API returns.
    // Resolve that route before showing sign-in or restoring the OIDC return.
    await router.isReady()
    if (configuration.status === 'fulfilled') provider.value = configuration.value
    else if (configuration.reason instanceof ApiError && configuration.reason.status === 404
      && ['127.0.0.1','localhost','[::1]'].includes(location.hostname)) {
      // Compatibility with an isolated pilot listener running the earlier provider contract.
      provider.value = { mode: 'pilot', login_url: API_BASE + '/session/login' }
    } else authError.value = describeError(configuration.reason)
    if (signedIn.status === 'fulfilled') {
      identity.value = signedIn.value
      {
        let pending: string | null = null
        let alarmRequest: string | null = null
        const query: Record<string, string | string[]> = {}
        try {
          pending = sessionStorage.getItem('yont-io.login-module')
          alarmRequest = sessionStorage.getItem('yont-io.login-alarm-request')
          sessionStorage.removeItem('yont-io.login-alarm-request')
          const scope = new URLSearchParams(sessionStorage.getItem('yont-io.login-scope') || '')
          for (const field of pending === 'trend' ? [...loginQueryFields, ...trendQueryFields] : loginQueryFields) {
            const value = scope.get(field)
            if (value) query[field] = field === 'series' ? scope.getAll(field).slice(0, 64) : value
          }
          sessionStorage.removeItem('yont-io.login-module')
          sessionStorage.removeItem('yont-io.login-scope')
        } catch { /* No stored module in this browser. */ }
        if (route.fullPath === '/' && pending && ((demoBuild && pending === 'santralpilot') || modules.some(module => module.id === pending))) {
          if (pending === 'explorer' && alarmRequest?.startsWith('/explorer?')) await router.replace(alarmRequest)
          else await router.replace({ name: pending, query })
        }
      }
    } else if (!(signedIn.reason instanceof ApiError && signedIn.reason.status === 401)) authError.value = describeError(signedIn.reason)
  } finally {
    initializing.value = false
  }
}
onMounted(restore)

watch([siteId, identity], async ([site, user], _, onCleanup) => {
  activeSite.value = site
  siteAccess.value = null
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  directoryError.value = ''
  manifest.value = null
  if (!user || !site) return
  try {
    const [catalogManifest, access] = await Promise.all([
      request<{ modules: ModuleManifest[] }>('/modules?site_id=' + encodeURIComponent(site), 'GET', undefined, controller.signal, site),
      user.site_catalog ? request<Session>('/session', 'GET', undefined, controller.signal, site) : Promise.resolve(null),
    ])
    if (controller.signal.aborted) return
    manifest.value = catalogManifest.modules
    siteAccess.value = access
  } catch (error) {
    if (!controller.signal.aborted) directoryError.value = describeError(error)
  }
}, { flush: 'sync' })

// The shell stays navigable when the current module's equipment connection is closed.
watch([siteId, identity, () => route.name], async ([site, user], previous, onCleanup) => {
  if (site === previous?.[0] && user === previous?.[1] && assets.value.length && !equipmentError.value) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  assets.value = []
  equipmentError.value = ''
  if (!site || !user) return
  try {
    const catalog = await assetList(site, controller.signal)
    if (!controller.signal.aborted) assets.value = catalog.assets
  } catch (error) {
    if (!controller.signal.aborted) equipmentError.value = describeError(error)
  }
}, { flush: 'sync' })

window.addEventListener('yont-io-module-preferences', event => {
  if (identity.value && !identity.value.site_catalog && event instanceof CustomEvent && event.detail) identity.value.preferences = event.detail
  if (platform.value) directory.refresh()
  const site = siteId.value
  if (!session.value || !site) return
  void request<{ modules: ModuleManifest[] }>('/modules?site_id=' + encodeURIComponent(site), 'GET', undefined, undefined, site)
    .then(result => { if (siteId.value === site) manifest.value = result.modules })
    .catch(error => { if (siteId.value === site) directoryError.value = describeError(error) })
})

watch(() => route.fullPath, () => { authError.value = '' })
watch(() => route.name, async (name, previous) => {
  if (!session.value || !name || !previous) return
  await nextTick()
  document.getElementById('workspace')?.focus({ preventScroll: true })
})
const afterLoginKey = 'yont-io.after-login'
// A signed-out visit to a protected path (Deep Console) is resumed once sign-in completes.
async function signedIn() {
  authError.value = ''
  let target: string | null = null
  try {
    target = sessionStorage.getItem(afterLoginKey)
    sessionStorage.removeItem(afterLoginKey)
  } catch { /* Sign-in works without session storage. */ }
  if (target?.startsWith('/deep-console')) await router.replace(target)
}
async function signOut() {
  try {
    await request('/session/logout', 'POST')
    identity.value = null
    manifest.value = null
    await router.replace({ name: 'dashboard' })
  } catch (error) {
    authError.value = describeError(error)
  }
}
function changeSite(site: string) {
  const query: Record<string, string> = site ? { site } : {}
  if (route.name === 'admin' && route.params.tab === 'topology' && typeof route.query.view === 'string') {
    query.view = route.query.view
  }
  if (['trend','dataport'].includes(String(route.name)) || route.name === 'extension') {
    for (const key of ['signal','source','start','end','known','history','view']) {
      if (typeof route.query[key] === 'string') query[key] = route.query[key]
    }
  }
  void router.push({ path: route.path, query })
}
function changeEquipment(equipment: string) {
  void router.replace({ path: route.path, query: {
    ...route.query, equipment: equipment === artifactsFacility.value?.id ? undefined : equipment, alarm: undefined,
  } })
}
</script>

<template>
  <div v-if="initializing" class="login-page startup">
    <div class="startup-content">
      <div class="brand"><YontBrand /></div>
      <p role="status">{{ t('Oturum denetleniyor…') }}</p>
    </div>
  </div>
  <div v-else class="app-layout" :class="{ 'has-sidebar': session && !presenting && !emptySite }">
    <AppSidebar v-if="session && !presenting && !emptySite" :apps="headerApps" :platform-admin="Boolean(identity?.platform_admin)" :site-catalog="platform"
      :overview-site="siteId" :admin-access="adminAccess" :admin-portal="adminPortal" :loading="modulesLoading" :default-rail="home || bleed" />
    <div class="portal-frame" :class="{ 'home-frame': session && home, 'guest-frame': !session && !route.meta.publicDemo, 'generation-frame': session && route.name === 'map', 'atlas-frame': session && route.name === 'atlas' }">
    <a href="#workspace" class="skip-link">{{ t('Ana içeriğe geç') }}</a>
    <PortalHeader ref="header" :presenting="presenting" :empty-site="emptySite" :is-admin="isAdmin && !emptySite" :apps="headerApps" :loading="modulesLoading" :crumb-group="crumbGroup" :crumb-label="crumbLabel" :default-rail="home || bleed" @signout="signOut">
      <template #status>
        <ExplorerCounters v-if="identity" :sites="counterSites" :incomplete="platform && !siteId && directoryIncomplete" />
        <span v-if="session?.synthetic" class="status-badge status-mode">{{ t(session.simulation === 'fleet-demo' ? 'Sentetik demo' : 'Sentetik tekrar') }}</span>
        <Notifications v-if="siteId && enabled?.includes('events')" :key="siteId" />
      </template>
    </PortalHeader>
    <main v-if="route.meta.publicDemo" id="workspace" class="workspace" tabindex="-1"><RouterView/></main>
    <main v-else-if="!session" id="workspace" class="guest-main" :class="{'project-home': home}" tabindex="-1">
      <ProjectIntro v-if="home" :has-film="Boolean(SantralPilotFilm)" />
      <div class="guest-access">
      <PilotEntry v-if="home && PilotEntry" overview />
      <SiteAccess v-else-if="home" />
      <LoginPanel :compact="home" :provider="provider" :auth-error="authError" :show-hydro="home || route.name==='santralpilot'" @retry="restore" @before-redirect="rememberModule" @signed-in="signedIn">
        <template #pilot><PilotEntry v-if="PilotEntry && route.name==='santralpilot'" :current="route.name==='santralpilot'" /></template>
      </LoginPanel>
      </div>
      <SantralPilotFilm v-if="home && SantralPilotFilm" />
    </main>
    <main v-else-if="route.meta.deepConsole || route.name === 'santralpilot'" id="workspace" class="workspace" tabindex="-1">
      <RouterView v-if="route.name==='santralpilot'" :sites="fleetSites"/>
      <RouterView v-else/>
    </main>
    <main v-else-if="emptySite" id="workspace" class="empty-workspace" tabindex="-1">
      <SiteAccess empty />
    </main>
    <main v-else-if="home" class="landing-workspace" id="workspace" tabindex="-1">
      <div v-if="assetError || authError || directoryIncomplete" class="home-notice" role="status">
        {{ t(assetError || authError || 'Bazı tesislere şu anda erişilemiyor.') }} <button type="button" @click="restore">{{ t('Yeniden dene') }}</button>
      </div>
      <HomeLanding :apps="headerApps" @browse="header?.browse()" />
    </main>
    <div v-else class="app-shell module-shell">
      <main class="workspace" :class="{ bleed, 'tw-page': route.name === 'trend' }" id="workspace" tabindex="-1">
        <PageHeader :title="pageTitle" :description="pageDescription" :compact="bleed" actions-id="page-actions">
          <template v-if="showScope || route.name === 'admin'" #context>
            <ScopeSelectors v-if="showScope" v-bind="scopeControls" class="module-scope" role="group"
              :aria-label="t('Modül kapsamı')" @site="changeSite" @equipment="changeEquipment" />
            <div v-if="route.name === 'admin'" id="admin-context" class="admin-context"></div>
          </template>
        </PageHeader>
        <p v-if="assetError || authError" class="notice error" role="alert">{{ t(assetError || authError) }}</p>
        <p v-if="platform && directoryIncomplete" role="status" class="notice">{{ t('Bazı tesislere şu anda erişilemiyor.') }} <button type="button" class="subtle" @click="restore">{{ t('Yeniden dene') }}</button></p>
        <RouterView v-if="route.name === 'facilities'" />
        <PlantsFleet v-else-if="fleetPage && !invalidSite" page :key="session.subject" :sites="fleetSites" :loading="platform ? directory.loading.value : !manifest" />
        <template v-else>
          <p v-if="invalidSite" role="alert" class="notice">{{ t('Seçilen tesise erişiminiz yok.') }}</p>
          <RouterView v-else-if="route.name==='atlas' && atlasAvailable" />
          <p v-else-if="route.name==='atlas'" role="status" class="notice">{{ t((platform ? directory.loading.value : !manifest) ? 'Tesisler yükleniyor…' : 'Atlas için erişilebilir tesis yok.') }}</p>
          <template v-else-if="platform && !siteId">
            <p v-if="directory.loading.value && !directory.data.value" class="notice" role="status">{{ t('Modüller yükleniyor…') }}</p>
            <RouterView v-else-if="route.name === 'admin'" :sites="managedSites" />
            <p v-else-if="!eligible.length" class="notice" role="status">{{ t('Bu modül için erişilebilir tesis yok.') }}</p>
            <RouterView v-else-if="route.name === 'explorer'" :sites="explorerSites" :incomplete="directoryIncomplete" />
            <RouterView v-else-if="route.name === 'events'" :sites="eligible" :incomplete="directoryIncomplete" />
            <RouterView v-else-if="route.name === 'dataport' || route.name === 'reports' || route.name === 'trend'" :sites="eligible" />
            <RouterView v-else-if="route.name === 'vision'" :sites="eligible" />
            <RouterView v-else-if="route.name === 'map'" :facility-ids="eligible.map(site => site.id)" />
            <RouterView v-else-if="route.name === 'feedback'" :sites="eligible" :incomplete="directoryIncomplete" />
            <PlatformModule v-else :key="routeModuleId" :module-id="routeModuleId" :sites="eligible" />
          </template>
          <p v-else-if="!siteId" role="status" class="notice">{{ t('Hesabınıza bir tesis kapsamı atanmadı.') }}</p>
          <p v-else-if="platform && !siteAccess" role="status" class="notice">{{ assetError ? t('Tesis bilgilerine erişilemiyor.') : t('Tesis bilgileri yükleniyor…') }}</p>
          <p v-else-if="!platform && !manifest" role="status" class="notice">{{ t(assetError ? 'Tesis bilgilerine erişilemiyor.' : 'Modüller yükleniyor…') }}</p>
          <p v-else-if="routeDisabled" role="alert" class="notice">{{ t('Bu modül seçili tesiste etkin değil.') }}</p>
          <RouterView v-else-if="route.name === 'explorer'" :sites="explorerSites" />
          <RouterView v-else-if="route.name === 'dataport'" :key="'dataport:' + siteId" :sites="scopeSites" />
          <RouterView v-else-if="route.name === 'reports'" :key="'reports:' + siteId" :sites="scopeSites" />
          <RouterView v-else-if="route.name === 'events'" :sites="platform ? eligible : [{id:siteId,name:siteName,roles:session.roles}]" />
          <p v-else-if="needsEquipment" role="status" class="notice">{{ t('Bu görünüm için hesabınıza bir ekipman kapsamı atanmalı.') }}</p>
          <RouterView v-else :key="siteId" />
        </template>
      </main>
    </div>
    <Teleport v-if="session && !emptySite && (home || (route.name === 'atlas' && atlasAvailable))" defer :to="home ? '#atlas-preview' : '#atlas-workspace'">
      <Atlas :key="session.subject" :sites="atlasSites" :preview="home" :loading="platform ? directory.loading.value : !manifest"/>
    </Teleport>
    <PlantsDirectory v-if="session && !emptySite && !presenting && route.query.fleet === 'plants' && !(route.name==='atlas' && atlasAvailable)" :key="session.subject" :sites="fleetSites" :loading="platform ? directory.loading.value : !manifest" @close="closeFleet"/>
    </div>
  </div>
  <Toaster />
</template>
