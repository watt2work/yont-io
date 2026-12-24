<script setup lang="ts">
import { t } from '../i18n'
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowUpRight } from 'lucide-vue-next'
import { signals, signalLabel } from '../navigation'
import type { PlatformSite } from '../platform'
import PlatformMeasurements from './PlatformMeasurements.vue'
import { demoBuild } from '../distribution'
import ArtifactGallery from '../artifacts/ArtifactGallery.vue'
import PlatformRecords from './PlatformRecords.vue'

const TechnologyCases = demoBuild ? defineAsyncComponent(() => import('../artifacts/TechnologyCases.vue')) : null
const HydroExercises = demoBuild ? defineAsyncComponent(() => import('../artifacts/HydroExercises.vue')) : null
const props = defineProps<{ moduleId: string; sites: PlatformSite[] }>()
const route = useRoute()
const router = useRouter()
const seriesModule = computed(() => ['trend', 'dataport'].includes(props.moduleId) || route.name === 'extension')
const metrics = computed(() => route.name === 'extension'
  ? [...new Set(props.sites.flatMap(site => site.modules.find(item => item.id === props.moduleId)?.signals ?? []))]
  : signals.map(item => item.id))
const metric = computed(() => typeof route.query.signal === 'string' ? route.query.signal : metrics.value[0] || 'active_power')
const source = computed(() => typeof route.query.source === 'string' ? route.query.source : undefined)
const start = computed(() => typeof route.query.start === 'string' ? route.query.start : undefined)
const end = computed(() => typeof route.query.end === 'string' ? route.query.end : undefined)
const sourceInput = ref(''), metricInput = ref(''), from = ref(''), until = ref(''), error = ref('')
const inputTime = (s?: string) => s && Number.isFinite(Date.parse(s)) ? new Date(s).toISOString().slice(0,19) : ''
watch([metric, source, start, end], ([m, s, a, b]) => {
  metricInput.value = m || ''; sourceInput.value = s || ''; from.value = inputTime(a); until.value = inputTime(b); error.value = ''
}, { immediate: true })
function applyFilters() {
  if (from.value && until.value && from.value > until.value) { error.value = 'Başlangıç, bitiş zamanından sonra olamaz.'; return }
  error.value = ''
  const iso = (value: string) => value ? new Date(value + 'Z').toISOString() : undefined
  void router.replace({ path: route.path, query: {
    view: props.moduleId === 'dataport' ? 'live' : undefined,
    signal: metricInput.value, source: sourceInput.value.trim() || undefined, start: iso(from.value), end: iso(until.value),
  } })
}
</script>
<template>
  <TechnologyCases v-if="TechnologyCases && moduleId === 'artifacts'" />
  <HydroExercises v-if="HydroExercises && moduleId === 'artifacts'" />
  <ArtifactGallery v-if="moduleId==='artifacts'" :sites="sites" />
  <form v-if="seriesModule" class="module-filters" @submit.prevent="applyFilters">
    <label>{{ t('Sinyal') }} <select v-model="metricInput" :aria-label="t('Sinyal')"><option v-for="s in metrics" :key="s" :value="s">{{ signalLabel(s) }}</option></select></label>
    <label>{{ t('Kaynak') }} <input v-model="sourceInput" :aria-label="t('Kaynak')" list="platform-sources" :placeholder="t('Tüm kaynaklar')" /></label>
    <datalist id="platform-sources"><option value="pg-report">PostgreSQL</option><option value="opcua-report">OPC UA</option></datalist>
    <label>{{ t('Başlangıç (UTC)') }} <input v-model="from" type="datetime-local" step="1" /></label>
    <label>{{ t('Bitiş (UTC)') }} <input v-model="until" type="datetime-local" step="1" /></label>
    <button type="submit" class="subtle">{{ t('Sorgula') }}</button>
    <p v-if="error" role="alert" class="notice error">{{ t(error) }}</p>
  </form>
  <div class="module-sites">
    <section v-for="site in sites" :key="site.id" class="panel" :aria-label="site.name" :data-module-site="site.id">
      <div class="panel-head">
        <h2>{{ site.name }}</h2>
        <RouterLink class="button subtle" :to="{ path: route.path, query: { ...route.query, site: site.id } }" :aria-label="t('{name} ayrıntısını aç', { name: site.name })">
          {{ t('Tesiste aç') }} <ArrowUpRight :size="15" />
        </RouterLink>
      </div>
      <PlatformMeasurements v-if="seriesModule" :site="site" :module-id="moduleId" :metric="metric" :source="source" :start="start" :end="end" />
      <PlatformRecords v-else :site="site" :module-id="moduleId" />
    </section>
  </div>
</template>
<style scoped>
.module-filters { display: flex; gap: 12px; align-items: end; flex-wrap: wrap; margin-bottom: 18px; }
.module-filters input { max-width: 100%; }
.module-sites { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 390px), 1fr)); gap: 16px; align-items: start; }
.module-sites .panel-head h2 { color: var(--accent); }
</style>
