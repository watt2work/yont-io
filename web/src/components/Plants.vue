<script setup lang="ts">
import { demoBuild } from '../distribution'
import FacilityTwin from './FacilityTwin.vue'
import { locale } from '../preferences'
import { t } from '../i18n'
import { assetName, qualityLabel, signalLabel, sourceLabel } from '../navigation'
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Activity, ArrowRight, Box, Compass } from 'lucide-vue-next'
import { assetDetail, latest, number, series, session, utc } from '../api'
import { useLoad, useScope } from '../context'
import { pastTime } from '../atlas/sites'
import { openPlant } from '../plants/registry'

const PlantScene = demoBuild ? defineAsyncComponent(() => import('./PlantScene.vue')) : null
const hasScene = computed(() => Boolean(PlantScene && session.value?.synthetic))
const { scope, equipment, assets, contextQuery, siteId, siteAsset, currentAsset } = useScope()
const storageOnly = computed(() => siteAsset.value?.technology === 'solar' &&
  (currentAsset.value?.technology === 'storage' || ['battery', 'storage'].includes(currentAsset.value?.kind || '')))
const router = useRouter()
const route = useRoute()
const historyAt = computed(() => pastTime(route.query.at))
// The plant's twin (plants/registry.ts): every plant opens in the shared frame, this page only asks which one.
const plant = computed<ReturnType<typeof openPlant>>(previous => openPlant({ site: siteId.value, equipment: equipment.value, plant: siteAsset.value,
  asset: currentAsset.value, assets: assets.value, at: historyAt.value, simulation: session.value?.simulation }, previous))
/** Nothing to show here but the generic page: no twin, no facility view, not the fleet demonstration. */
const generic = computed(() => !plant.value && !storageOnly.value && session.value?.simulation !== 'fleet-demo')
const viewpoints = [
  { id: 'approach', name: 'Avlu' }, { id: 'hall', name: 'Makine salonu' },
  { id: 'generator', name: 'Jeneratör önü' }, { id: 'overview', name: 'Genel görünüm' },
]
const viewpoint = ref('hall')
const failure = ref('')
const graphics = ref(window.matchMedia('(max-width: 760px)').matches ? 'low' : 'standard')
const search = ref('')
const items = computed(() => assets.value.filter(asset => asset.kind !== 'site' && asset.id !== siteId.value))
const matching = computed(() => {
  const term = search.value.trim().toLocaleLowerCase(locale.value)
  return items.value.filter(asset => (asset.id + ' ' + assetName(asset)).toLocaleLowerCase(locale.value).includes(term))
})
const measurements = useLoad(async signal => {
  if (!generic.value || !currentAsset.value) return undefined
  const current = scope.value
  const at = historyAt.value
  const end = at === null ? undefined : new Date(at + 1).toISOString()
  const asset = await assetDetail(current.equipment_id, current.site_id, signal)
  const ids = asset.signals?.map(item => typeof item === 'string' ? item : item.id ?? item.signal).filter((item): item is string => typeof item === 'string') || []
  const supported = ['active_power','bearing_temperature'].filter(item => ids.includes(item))
  const samples = await Promise.all(supported.map(point => series({ ...current, signal: point, end, limit: 8, order: 'desc' }, signal)))
  return { asset, samples: samples.flatMap(result => latest(result.samples.filter(s => !s.withdrawn &&
    (at === null || (Date.parse(s.source_time) <= at && Date.parse(s.source_time) >= at - 60000)))) || []) }
})
const clock = ref(Date.now())
let timer: number | undefined
function age(timestamp: string) {
  const seconds = ((historyAt.value ?? clock.value) - Date.parse(timestamp)) / 1000
  if (!Number.isFinite(seconds) || seconds < 0) return '—'
  if (seconds < 60) return t('{n} sn', { n: number(seconds, 0) })
  if (seconds < 3600) return t('{n} dk', { n: number(Math.floor(seconds / 60), 0) })
  return t('{n} sa', { n: number(seconds / 3600, 1) })
}
onMounted(() => { if (session.value?.simulation === 'fleet-demo') return; timer = window.setInterval(() => {
  clock.value = Date.now()
  if (generic.value && historyAt.value === null && document.visibilityState === 'visible' && !measurements.loading.value) measurements.refresh()
}, 5000) })
onBeforeUnmount(() => window.clearInterval(timer))
function choose(id: string) {
  void router.replace({ name: 'plants', query: { ...route.query, ...contextQuery.value, equipment: id } })
}
</script>

<template>
  <div v-if="historyAt!==null" class="panel-footer small" role="status"><span>{{ t('Atlas zamanı') }} · {{ utc(new Date(historyAt).toISOString()) }} UTC</span>
    <button type="button" @click="router.replace({name:'plants',query:{...route.query,at:undefined}})">{{ t('Canlı izlemeye dön') }}</button></div>
  <component :is="plant.entry.twin" v-if="plant" :key="plant.entry.id + plant.open.key" v-bind="plant.open.props"/>
  <FacilityTwin v-else-if="storageOnly || session?.simulation === 'fleet-demo'" />
  <template v-if="generic">
  <p class="subtitle">{{ siteAsset?.name || siteId }} {{ t('· Ekipman seçimi ve saha gezintisi') }}</p>
  <div class="columns">
    <section class="panel">
      <div class="panel-head">
        <div><h2>{{ t('Makine salonu') }}</h2><p v-if="hasScene">{{ t('Sentetik saha modeli · metre ölçeği') }}</p></div>
        <div v-if="hasScene" class="panel-actions" :aria-label="t('Bakış noktaları')">
          <button v-for="stop in viewpoints" :key="stop.id" type="button" :aria-pressed="viewpoint === stop.id" @click="viewpoint = stop.id"><Compass :size="14" />{{ t(stop.name) }}</button>
        </div>
      </div>
      <PlantScene v-if="hasScene && !failure" :viewpoint="viewpoint" :equipment="equipment" :allowed="items.map(asset => asset.id)" :graphics="graphics" @select="choose" @failure="failure = $event" />
      <p v-if="failure" class="empty" role="status">{{ t(failure) }}</p>
      <p v-else-if="!hasScene" class="empty">{{ t('Bu tesis için bir 3B sahne paketi tanımlı değil.') }}</p>
      <div v-else class="panel-footer scene-footer small muted">
        <span>{{ t('3B sahneyi odaklayıp W A S D ile yürüyün. Bakış için ok tuşlarını kullanın veya sahneyi sürükleyin.') }}</span>
        <label>{{ t('Grafik ayrıntısı') }} <select v-model="graphics"><option value="standard">{{ t('Standart') }}</option><option value="low">{{ t('Düşük') }}</option></select></label>
      </div>
    </section>
    <div class="stack details">
      <section class="panel">
        <div class="panel-head"><h2>{{ t('Ekipman listesi') }}</h2><Box :size="17" class="muted" /></div>
        <div class="panel-pad stack">
          <label>{{ t('Ekipman ara') }} <input v-model="search" type="search" :placeholder="t('Ad veya ekipman kimliği')" /></label>
          <div class="equipment-list">
            <button v-for="asset in matching" :key="asset.id" type="button" :aria-pressed="equipment === asset.id" @click="choose(asset.id)">{{ assetName(asset) }} <ArrowRight :size="14" /></button>
            <p v-if="!matching.length" class="small muted">{{ t('Eşleşen ekipman yok.') }}</p>
          </div>
        </div>
      </section>
      <section class="panel">
        <div class="panel-head"><div><h2>{{ assetName(measurements.data.value?.asset) || t('Ekipman ölçümleri') }}</h2><p><code>{{ equipment }}</code></p></div><Activity :size="17" class="muted" /></div>
        <p v-if="measurements.loading.value && !measurements.data.value" class="empty" role="status">{{ t('Ekipman ayrıntıları yükleniyor…') }}</p>
        <p v-else-if="measurements.error.value" class="notice error" role="alert">{{ t(measurements.error.value) }}</p>
        <div v-else class="panel-pad">
          <div v-for="sample in measurements.data.value?.samples || []" :key="sample.signal" class="reading">
            <span>{{ signalLabel(sample.signal) }}</span><strong>{{ number(sample.normalized_value) }} {{ sample.normalized_unit }}</strong>
            <small>{{ sourceLabel(sample.source) }} · {{ utc(sample.source_time) }} UTC · {{ qualityLabel(sample.quality) }} · {{ age(sample.source_time) }} {{ t('önce') }}</small>
          </div>
          <p v-if="!measurements.data.value?.samples.length" class="small muted">{{ t('Bu ekipman için sorgulanabilir ölçüm bulunamadı.') }}</p>
        </div>
        <div class="panel-footer">
          <RouterLink class="button" :to="{ name: 'trend', query: contextQuery }">Trend <ArrowRight :size="14" /></RouterLink>
          <RouterLink class="button" :to="{ name: 'events', query: contextQuery }">Events <ArrowRight :size="14" /></RouterLink>
        </div>
      </section>
    </div>
  </div>
  </template>
</template>

<style scoped>
.scene-footer { align-items: center; justify-content: space-between; }
.scene-footer > label { display: flex; align-items: center; }
.scene-footer select { min-height: 32px; padding-block: 3px; }
.details { align-content: start; }
.equipment-list { display: grid; gap: 7px; }
.equipment-list button { justify-content: space-between; text-align: left; }
button[aria-pressed="true"] { color: var(--accent); border-color: var(--tint-border); background: var(--tint); }
.reading { display: grid; grid-template-columns: 1fr auto; gap: 6px; padding: 7px 0 12px; font-size: var(--text-base); }
.reading strong { color: var(--accent); }
.reading small { grid-column: 1/-1; color: var(--dim); }
</style>
