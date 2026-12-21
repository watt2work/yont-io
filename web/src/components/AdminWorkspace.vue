<script setup lang="ts">
import { StateNotice } from '../ui'
import { t } from '../i18n'
import { computed, defineAsyncComponent, inject, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { identity, session } from '../api'
import { useScope } from '../context'
import { adminTabs } from '../navigation'
import { hasModule, scopeSitesKey, type PlatformSite } from '../platform'
import AdminOverview from './AdminOverview.vue'
import '../administration/admin.css'
import '../administration/shell.css'
import PageHeader from '../adminshell/PageHeader.vue'
import PlatformModule from './PlatformModule.vue'
import ScopeSelectors from './ScopeSelectors.vue'

const Analytics = defineAsyncComponent(()=>import('../administration/Analytics.vue'))
const Costs = defineAsyncComponent(()=>import('../administration/Costs.vue'))
const Subscriptions = defineAsyncComponent(()=>import('../administration/Subscriptions.vue'))
const Pricing = defineAsyncComponent(()=>import('../administration/Pricing.vue'))
const Operations = defineAsyncComponent(()=>import('../administration/Operations.vue'))
const Mail = defineAsyncComponent(()=>import('../administration/Mail.vue'))
const Directory = defineAsyncComponent(()=>import('../administration/Access.vue'))
const Board = defineAsyncComponent(()=>import('../administration/Development.vue'))
const FeedbackDevelopment = defineAsyncComponent(() => import('../feedback/Development.vue'))
const SiteSettings = defineAsyncComponent(() => import('./Admin.vue'))
const LandingSettings = defineAsyncComponent(() => import('./LandingSettings.vue'))
const FleetColumnSettings = defineAsyncComponent(() => import('./FleetColumnSettings.vue'))
const MapSettings = defineAsyncComponent(() => import('./MapSettings.vue'))
const canEditPortal = computed(() => identity.value?.roles.includes('admin'))
const ExplorerSettings = defineAsyncComponent(() => import('../explorer/Settings.vue'))
const Topology = defineAsyncComponent(() => import('./AdminTopology.vue'))
const props = defineProps<{ sites?: PlatformSite[] }>()
const route = useRoute()
const router = useRouter()
const scopeSites = inject(scopeSitesKey, ref<PlatformSite[]>([]))
const { siteId, siteAsset } = useScope()
const facilities = computed(() => {
  if (props.sites) return props.sites
  if (!siteId.value || !session.value) return []
  const site = { id: siteId.value, name: session.value.site_catalog?.[siteId.value] || siteAsset.value?.name || siteId.value,
    roles: session.value.roles, equipmentIds: session.value.equipment_ids, modules: [] }
  return hasModule(site, 'admin') ? [site] : []
})
const canViewAccess = computed(() => facilities.value.some(site => site.roles.includes('admin')))
const adminOnly = ['access','analytics','growth','storage','cron','connections','mail']
const facilityTools = ['subscriptions','costs','pricing','storage','cron','connections','mail']
const selected = computed(() => adminTabs.find(tab => tab.id === route.params.tab))
const tabAllows = (s: PlatformSite) => (!adminOnly.includes(selected.value?.id||'')||s.roles.includes('admin'))
  && (!facilityTools.includes(selected.value?.id||'')||s.equipmentIds==null)
const visibleSites = computed(() => facilities.value.filter(tabAllows))
const chosen=ref('')
const target=computed(()=>visibleSites.value.find(s=>s.id===chosen.value)||visibleSites.value[0])
const full=computed(()=>target.value?.equipmentIds==null)
const grant=computed(()=>Boolean(target.value?.roles.includes('admin')))
const summaryTools=computed(()=>['access','development'].includes(selected.value?.id||'')&&!siteId.value)
// One site picker for the whole administration, in the page header: "Tüm tesisler" is offered unless the section
// works on one site at a time and none is chosen (then the picker names the managed site).
const needsTarget = computed(() => !siteId.value && Boolean(selected.value) && (facilityTools.includes(selected.value?.id || '') || summaryTools.value))
const pickerSites = computed(() => (scopeSites.value.length ? scopeSites.value : facilities.value).filter(tabAllows))
const showPicker = computed(() => Boolean(identity.value?.site_catalog) && !['landing', 'map', 'fleet'].includes(selected.value?.id || '') && pickerSites.value.length > 0)
const pickerValue = computed(() => siteId.value || (needsTarget.value ? target.value?.id || '' : ''))
function pick(site: string) {
  if (needsTarget.value) { chosen.value = site; return }
  const query: Record<string, string> = site ? { site } : {}
  if (selected.value?.id === 'topology' && typeof route.query.view === 'string') query.view = route.query.view
  void router.push({ path: route.path, query })
}
</script>

<template>
  <StateNotice v-if="!facilities.length && !canEditPortal">{{ t('Yönetim paneline erişim yetkiniz yok.') }}</StateNotice>
  <div v-else class="admin-shell admin-main grid min-w-0 content-start gap-5">
    <Teleport v-if="showPicker" defer to="#admin-context">
      <ScopeSelectors :label="t('Yönetilen tesis')" :site="pickerValue" :sites="pickerSites" :all="!needsTarget" :busy="false" equipment="" :equipment-options="[]"
        class="module-scope" @site="pick" />
    </Teleport>
    <LandingSettings v-if="selected?.id === 'landing' && canEditPortal" />
    <ExplorerSettings v-else-if="selected?.id==='explorer' && (canViewAccess || canEditPortal)" :sites="facilities.filter(s=>s.roles.includes('admin'))"/>
    <FleetColumnSettings v-else-if="selected?.id === 'fleet' && canEditPortal" />
    <MapSettings v-else-if="selected?.id === 'map' && canEditPortal" :sites="facilities" />
    <StateNotice v-else-if="['landing','map','fleet','explorer'].includes(selected?.id || '') || !visibleSites.length">{{ t('Bu bölüm için yönetici yetkisi gerekli.') }}</StateNotice>
    <AdminOverview v-else-if="!selected" :sites="facilities" />
    <Topology v-else-if="selected.id === 'topology'" :sites="visibleSites" />
    <Analytics v-else-if="selected.id==='analytics'||selected.id==='growth'" :key="selected.id+siteId" :growth="selected.id==='growth'" :site="siteId"/>
    <Costs v-else-if="selected.id==='costs'" :key="target.id" :site="target.id" :admin="grant"/>
    <Pricing v-else-if="selected.id==='pricing'" :key="target.id" :site="target.id" :admin="grant"/>
    <Subscriptions v-else-if="selected.id==='subscriptions'" :key="target.id" :site="target.id" :admin="grant"/>
    <Mail v-else-if="selected.id==='mail'" :key="target.id" :site="target.id"/>
    <Operations v-else-if="selected.id==='connections'||selected.id==='cron'||selected.id==='storage'" :key="target.id+selected.id" :site="target.id" :tab="selected.id"/>
    <template v-else>
      <PageHeader v-if="!(selected.id === 'access' && full && grant)" :tab="selected.id" :site="siteId ? facilities[0]?.name : undefined" />
      <Directory v-if="selected.id==='access' && full && grant" :key="'directory/'+target.id" :site="target.id"/>
      <div v-if="selected.id === 'development'" class="stack feedback-settings">
        <FeedbackDevelopment :key="'feedback/' + target.id" :site="target.id" :admin="grant" />
      </div>
      <Board v-if="selected.id==='development' && full" :key="'board/'+target.id" :site="target.id" :admin="grant"/>
      <SiteSettings v-if="siteId" :key="siteId + '/' + selected.id" />
      <PlatformModule v-else module-id="admin" :sites="visibleSites" />
    </template>
  </div>
</template>

<style scoped>
.feedback-settings { margin-bottom: 0; }
</style>
