<script setup lang="ts">
import { computed, defineAsyncComponent, inject, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowUpRight, ChevronLeft, ChevronRight, LayoutGrid } from 'lucide-vue-next'
import AtlasMount from '../atlas/AtlasMount.vue'
import { t } from '../i18n'
import { local, settingsKey } from '../landing'
import type { AppLink } from '../platform'
import NetworkBackdrop from './NetworkBackdrop.vue'
import SiteAccess from './SiteAccess.vue'
import { demoBuild } from '../distribution'
const PilotEntry = demoBuild ? defineAsyncComponent(() => import('../santralpilot/PilotEntry.vue')) : null

const props = defineProps<{ apps: AppLink[] }>()
defineEmits<{ browse: [] }>()
const { layout } = inject(settingsKey)!
const plants = computed(() => props.apps.find(app => app.id === 'plants'))
const links = computed(() => layout.value.quick_links.flatMap(id => props.apps.filter(app => app.id === id)))
const page = ref(0)
const narrow = window.matchMedia('(max-width: 335px), (max-height: 360px)')
const compact = ref(narrow.matches)
const perPage = computed(() => compact.value ? 2 : 3)
const pages = computed(() => Math.ceil(links.value.length / perPage.value))
const shown = computed(() => links.value.slice(page.value * perPage.value, (page.value + 1) * perPage.value))
function resize() { compact.value = narrow.matches }
onMounted(() => narrow.addEventListener('change', resize))
onBeforeUnmount(() => narrow.removeEventListener('change', resize))
watch([() => links.value.map(link => link.id).join(','), perPage], () => { page.value = 0 })
</script>

<template>
  <NetworkBackdrop v-if="layout.animation"/>
  <div class="landing-grid">
    <section class="landing-copy">
      <p class="landing-overline">{{ local(layout.overline) }}</p>
      <div class="landing-title-row">
        <h1 :class="{ 'custom-title': local(layout.title).length > 6 }" :title="local(layout.title)">{{ local(layout.title) }}<span v-if="local(layout.title) === 'yont.io'" class="brand-credit" lang="en">by watt2work</span></h1>
      </div>
      <div class="landing-actions">
        <PilotEntry v-if="PilotEntry" class="home-pilot-entry" />
        <SiteAccess v-else class="home-pilot-entry" />
        <button class="browse-cta" type="button" aria-haspopup="dialog" @click="$emit('browse')"><LayoutGrid :size="18"/><span>{{ local(layout.browse_label) }}</span></button>
        <RouterLink v-if="layout.show_plants && plants" class="plants-cta" :to="plants.to"><span>{{ local(layout.plants_label) }}</span><ArrowUpRight :size="16"/></RouterLink>
      </div>
      <nav v-if="links.length" class="quick-links" :data-style="layout.quick_style" :data-align="layout.quick_align" :aria-label="t('Hızlı bağlantılar')">
        <div class="quick-heading"><h2>{{ t('Hızlı bağlantılar') }}</h2>
          <div v-if="pages > 1" class="quick-pager">
            <button type="button" :aria-label="t('Önceki bağlantılar')" :disabled="page === 0" @click="page--"><ChevronLeft :size="15"/></button>
            <small>{{ page + 1 }}/{{ pages }}</small>
            <button type="button" :aria-label="t('Sonraki bağlantılar')" :disabled="page >= pages-1" @click="page++"><ChevronRight :size="15"/></button>
          </div>
        </div>
        <div class="quick-items"><RouterLink v-for="app in shown" :key="app.id" :to="app.to" :title="app.label"><component :is="app.icon" :size="15"/><span>{{ app.label }}</span></RouterLink></div>
      </nav>
    </section>
    <AtlasMount preview/>
  </div>
</template>

<style scoped>
.home-pilot-entry{flex:1 0 100%;max-width:100%}
@media(max-height:390px){.landing-actions{gap:4px 8px}.home-pilot-entry{flex-basis:auto}}
@media(max-height:330px) and (max-width:560px){
  .landing-actions{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,.85fr);gap:4px}
  .home-pilot-entry{grid-column:1/-1}
  .landing-actions :is(.browse-cta,.plants-cta){min-width:0;max-width:100%;padding-inline:2px}
}
@media(max-height:390px) and (min-aspect-ratio:1/1), (max-height:480px) and (max-width:335px) and (orientation:portrait){
  .landing-grid{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,.85fr) minmax(0,2fr);
    grid-template-areas:"trial trial trial" "title title atlas" "browse plants atlas" "quick quick atlas";
    gap:3px 6px;align-items:center;max-height:none;padding-inline:clamp(8px,2vw,16px)}
  .landing-copy,.landing-actions{display:contents}
  .landing-overline{display:none}
  .home-pilot-entry{grid-area:trial}
  .landing-title-row{grid-area:title;margin:0}
  .landing-title-row h1{font-size:clamp(18px,5vw,32px)}
  .browse-cta{grid-area:browse}.plants-cta{grid-area:plants}
  .landing-actions :is(.browse-cta,.plants-cta){justify-self:stretch;min-width:0;max-width:100%;padding-inline:2px}
  .quick-links{grid-area:quick;margin:0}
  .landing-grid :deep(.atlas-portal){grid-area:atlas;height:clamp(65px,30dvh,115px)}
}
@media(max-height:480px) and (max-width:335px) and (orientation:portrait){
  .landing-grid{grid-template-columns:minmax(0,1.12fr) minmax(0,.88fr);
    grid-template-areas:"title title" "trial trial" "browse plants" "quick quick" "atlas atlas"}
  .landing-grid :deep(.atlas-portal){height:clamp(72px,21dvh,94px)}
}
</style>
