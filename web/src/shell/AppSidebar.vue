<script setup lang="ts">
// The one persistent navigation: module groups from the portal catalogue, collapsible to an icon rail,
// a drawer below 1024px. The links keep their accessible names in the rail (aria-label).
import { Activity, Building2, ChevronsLeft, ChevronsRight, House, LayoutDashboard, ShieldCheck, X } from 'lucide-vue-next'
import { computed, type Directive, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { t } from '../i18n'
import { language } from '../preferences'
import { demoBuild } from '../distribution'
import { grouped } from '../landing'
import type { AppLink } from '../platform'
import YontBrand from '../components/YontBrand.vue'
import { adminGroups } from './adminSections'
import { useSidebar } from './sidebar'

const props = defineProps<{
  apps: AppLink[]
  platformAdmin: boolean
  siteCatalog: boolean
  overviewSite: string
  adminAccess?: boolean
  adminPortal?: boolean
  loading: boolean
  defaultRail: boolean
}>()
const route = useRoute()
const { rail, drawerMode, drawerOpen, toggle, close } = useSidebar(() => props.defaultRail)
const groups = computed(() => grouped(props.apps))
const modal = computed(() => drawerMode.value && drawerOpen.value)
const home = computed(() => route.name === 'dashboard' && !route.query.site)
const overview = computed(() => route.name === 'dashboard' && Boolean(route.query.site))
const current = (id: string) => route.name === id || (route.name === 'extension' && route.params.id === id)

// Administration: its sections nest under "Yönetim" (the rail shows them in a flyout instead).
const adminRoute = computed(() => route.name === 'admin')
const sections = computed(() => adminGroups(Boolean(props.adminAccess), Boolean(props.adminPortal)))
const adminTab = computed(() => String(route.params.tab ?? ''))
const adminNested = computed(() => adminRoute.value && !rail.value && sections.value.length > 0)
const sectionTo = (id: string) => ({ name: 'admin', params: { tab: id }, query: props.overviewSite ? { site: props.overviewSite } : {} })
// Beside the rail item, moved up as far as needed to fit the window.
const flyout = ref<{ left: number; top: number; max: number } | null>(null)
const flyoutOpen = computed(() => Boolean(flyout.value) && adminRoute.value && rail.value)
function closeFlyout(focus = false) {
  if (!flyout.value) return
  flyout.value = null
  if (focus) document.querySelector<HTMLElement>('#app-sidebar [data-app="admin"]')?.focus()
}
async function openFlyout(event: MouseEvent) {
  if (!rail.value || !adminRoute.value) return
  event.preventDefault()
  if (flyout.value) return closeFlyout()
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const left = box.right + 8
  flyout.value = { left, top: Math.max(8, box.top), max: innerHeight - 16 }
  await nextTick()
  const links = document.querySelector<HTMLElement>('#admin-flyout')
  // Slide up so the whole list fits; what still does not fit scrolls inside the flyout.
  if (links && flyout.value) flyout.value.top = Math.max(8, Math.min(box.top, innerHeight - links.offsetHeight - 8))
  ;(links?.querySelector<HTMLElement>('a[aria-current="page"]') ?? links?.querySelector<HTMLElement>('a'))?.focus()
}
function outside(event: Event) {
  const target = event.target as Element | null
  if (flyout.value && !target?.closest('#admin-flyout, #app-sidebar [data-app="admin"]')) closeFlyout()
}
function flyoutFocus(event: FocusEvent) {
  const next = event.relatedTarget as Element | null
  if (next && !next.closest('#admin-flyout, #app-sidebar [data-app="admin"]')) closeFlyout()
}
watch(flyoutOpen, open => {
  if (open) document.addEventListener('pointerdown', outside)
  else document.removeEventListener('pointerdown', outside)
})
onBeforeUnmount(() => document.removeEventListener('pointerdown', outside))
watch(() => route.fullPath, () => {
  closeFlyout()
  close()
})
// The nested administration list is long: bring the current section into view inside the scrolling sidebar.
const reveal = (el: HTMLElement) => requestAnimationFrame(() => el.scrollIntoView({ block: 'nearest' }))
const vCurrentSection: Directive<HTMLElement, boolean> = {
  mounted: (el, binding) => { if (binding.value) reveal(el) },
  updated: (el, binding) => { if (binding.value && !binding.oldValue) reveal(el) },
}
watch(modal, async open => {
  if (!open) return
  await nextTick()
  document.querySelector<HTMLElement>('#app-sidebar a[aria-current="page"], #app-sidebar a')?.focus()
})
</script>

<template>
  <div v-if="modal" class="sidebar-scrim" aria-hidden="true" @click="close"></div>
  <aside
    id="app-sidebar"
    class="app-sidebar"
    :class="{ 'is-rail': rail, 'is-drawer': drawerMode, 'is-open': drawerOpen }"
    :role="modal ? 'dialog' : undefined"
    :aria-modal="modal ? 'true' : undefined"
    :aria-label="t('Gezinme')"
    @keydown.esc="flyout ? closeFlyout(true) : close()"
  >
    <div class="sidebar-head">
      <RouterLink :to="{ name: 'dashboard' }" class="brand sidebar-brand" :aria-label="t('yont.io Genel bakış') + ' · by watt2work · Your Own Neural Toolkit for Industrial Operations'"><YontBrand /></RouterLink>
      <button v-if="drawerMode" type="button" class="icon-button sidebar-close" :aria-label="t('Kapat')" @click="close"><X :size="18" /></button>
    </div>
    <div class="sidebar-scroll scroll-quiet">
    <nav class="sidebar-nav" :aria-label="t('Genel')">
      <section class="sidebar-group">
        <RouterLink :to="{ name: 'dashboard' }" class="sidebar-link" data-app="dashboard" :aria-label="t('Ana sayfa')" :title="t('Ana sayfa')" :aria-current="home ? 'page' : undefined">
          <House :size="18" aria-hidden="true" /><span>{{ t('Ana sayfa') }}</span>
        </RouterLink>
        <RouterLink v-if="demoBuild" :to="{name:'santralpilot',query:{lang:language}}" class="sidebar-link sidebar-pilot" data-app="santralpilot"
          :aria-label="t('SantralPilot AI Denemesi')" :title="t('SantralPilot AI Denemesi')" :aria-current="current('santralpilot') ? 'page' : undefined">
          <Activity :size="18" aria-hidden="true" /><span>{{ t('SantralPilot AI Denemesi') }}</span>
        </RouterLink>
        <RouterLink v-if="siteCatalog" :to="{ name: 'facilities' }" class="sidebar-link" data-app="facilities" :aria-label="t('Tüm tesisler')" :title="t('Tüm tesisler')" :aria-current="route.name === 'facilities' ? 'page' : undefined">
          <Building2 :size="18" aria-hidden="true" /><span>{{ t('Tüm tesisler') }}</span>
        </RouterLink>
        <RouterLink v-else-if="overviewSite" :to="{ name: 'dashboard', query: { site: overviewSite } }" class="sidebar-link" data-app="overview" :aria-label="t('Operasyon özeti')" :title="t('Operasyon özeti')" :aria-current="overview ? 'page' : undefined">
          <LayoutDashboard :size="18" aria-hidden="true" /><span>{{ t('Operasyon özeti') }}</span>
        </RouterLink>
      </section>
    </nav>
    <nav class="sidebar-nav" :aria-label="t('Uygulamalar')">
      <section v-for="[group, items] in groups" :key="group" class="sidebar-group">
        <h3 v-if="!(items.length === 1 && items[0].label === group)" class="sidebar-label">{{ group }}</h3>
        <template v-for="item in items" :key="item.id">
          <RouterLink
            :to="item.to"
            class="sidebar-link"
            :data-app="item.id"
            :aria-label="item.label"
            :title="item.label"
            :aria-current="item.id === 'admin' && adminNested ? 'true' : current(item.id) ? 'page' : undefined"
            :aria-haspopup="item.id === 'admin' && rail && adminRoute ? 'true' : undefined"
            @click.capture="item.id === 'admin' ? openFlyout($event) : undefined"
          >
            <component :is="item.icon" :size="18" aria-hidden="true" /><span>{{ item.label }}</span>
          </RouterLink>
          <nav v-if="item.id === 'admin' && adminNested" class="sidebar-sub" :aria-label="t('Yönetim sekmeleri')">
            <div v-for="group in sections" :key="group.label" role="group" :aria-labelledby="'admin-group-' + group.label">
              <p :id="'admin-group-' + group.label" class="sidebar-sublabel">{{ t(group.label) }}</p>
              <RouterLink v-for="section in group.items" :key="section.id" :to="sectionTo(section.id)" class="sidebar-link sidebar-sublink" v-current-section="section.id === adminTab"
                :aria-current="section.id === adminTab ? 'page' : undefined">
                <component :is="section.icon" :size="16" aria-hidden="true" /><span>{{ t(section.label) }}</span>
              </RouterLink>
            </div>
          </nav>
        </template>
      </section>
      <p v-if="loading" class="sidebar-note" role="status">{{ t('Modüller yükleniyor…') }}</p>
    </nav>
    <nav v-if="platformAdmin" class="sidebar-nav" :aria-label="t('Platform')">
      <section class="sidebar-group">
        <h3 class="sidebar-label">{{ t('Platform') }}</h3>
        <RouterLink :to="{ name: 'deep-console-users' }" class="sidebar-link" data-deep-console-link aria-label="Deep Console" title="Deep Console" :aria-current="route.meta.deepConsole ? 'page' : undefined">
          <ShieldCheck :size="18" aria-hidden="true" /><span>Deep Console</span>
        </RouterLink>
      </section>
    </nav>
    </div>
    <nav v-if="flyoutOpen && flyout" id="admin-flyout" class="sidebar-flyout scroll-quiet" :aria-label="t('Yönetim sekmeleri')"
      :style="{ left: flyout.left + 'px', top: flyout.top + 'px', maxHeight: flyout.max + 'px' }" @focusout="flyoutFocus">
      <div v-for="group in sections" :key="group.label" role="group" :aria-labelledby="'flyout-group-' + group.label">
        <p :id="'flyout-group-' + group.label" class="sidebar-sublabel">{{ t(group.label) }}</p>
        <RouterLink v-for="section in group.items" :key="section.id" :to="sectionTo(section.id)" class="sidebar-link sidebar-sublink"
          :aria-current="section.id === adminTab ? 'page' : undefined">
          <component :is="section.icon" :size="16" aria-hidden="true" /><span>{{ t(section.label) }}</span>
        </RouterLink>
      </div>
    </nav>
    <button v-if="!drawerMode" type="button" class="sidebar-toggle" :aria-label="rail ? t('Kenar çubuğunu genişlet') : t('Kenar çubuğunu daralt')" :title="rail ? t('Kenar çubuğunu genişlet') : t('Kenar çubuğunu daralt')" @click="toggle">
      <component :is="rail ? ChevronsRight : ChevronsLeft" :size="18" aria-hidden="true" /><span>{{ t('Daralt') }}</span>
    </button>
  </aside>
</template>
