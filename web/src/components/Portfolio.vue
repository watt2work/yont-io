<script setup lang="ts">
import { t } from '../i18n'
import { assetName } from '../navigation'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Building2, Clock3 } from 'lucide-vue-next'
import { assetList, chartSeries, failureText, identity, lastObservation, number, requestFailure, utc,
  type Asset, type ChartSample, type RequestFailure } from '../api'
import { powerEquipment } from '../facilityPower'

type Facility = {
  id: string; name: string; busy: boolean; denied: boolean
  info?: { capacity?: number; count: number; meter?: Asset }
  sample?: ChartSample; error?: RequestFailure; retryAfter?: number
}
const catalog = computed(() => (identity.value?.sites ?? []).map(id => ({id, name: identity.value?.site_catalog?.[id] || id})))
const rows = ref<Facility[]>([])
const facilities = computed(() => rows.value.filter(row => !row.denied))
let scope: AbortController
async function refresh(row: Facility) {
  if (row.busy) return
  row.busy = true
  const lifecycle = scope.signal
  const deadline = new AbortController()
  const timeout = window.setTimeout(() => deadline.abort(), 30000)
  const signal = AbortSignal.any([lifecycle, deadline.signal])
  let inventoryLoaded = false
  try {
    const { assets } = await assetList(row.id, signal)
    signal.throwIfAborted()
    const plant = assets.find(asset => asset.kind === 'site')
    const machines = assets.filter(asset => asset.kind !== 'site')
    const meter = powerEquipment(machines) ?? machines.find(asset => asset.kind === 'generator' && !asset.signals?.length)
    if (row.info?.meter?.id !== meter?.id) row.sample = undefined
    row.info = { capacity: plant?.capacity_mw, count: machines.length, meter }
    inventoryLoaded = true
    const sample = meter && await lastObservation(chartSeries, {
      site_id: row.id, equipment_id: meter.id, signal: 'active_power',
    }, Date.now(), 4, signal)
    signal.throwIfAborted()
    row.sample = sample
    row.denied = false
    row.error = undefined
    row.retryAfter = undefined
  } catch (error) {
    if (lifecycle.aborted) return
    row.error = deadline.signal.aborted ? { message: 'Hizmet zamanında yanıt vermedi.' } : requestFailure(error)
    row.retryAfter = Date.now() + 15000
    row.sample = undefined
    if (row.error.status === 403) row.denied = true
    if (!inventoryLoaded || row.denied) row.info = undefined
  } finally {
    window.clearTimeout(timeout)
    row.busy = false
  }
}
watch(catalog, (entries, _, onCleanup) => {
  const controller = new AbortController()
  scope = controller
  onCleanup(() => controller.abort())
  rows.value = entries.map(entry => ({...entry, busy:false, denied:false}))
  rows.value.forEach(refresh)
}, {immediate:true})
function refreshVisible() {
  if (document.hidden) return
  for (const row of rows.value) {
    if (!row.retryAfter || Date.now() >= row.retryAfter) void refresh(row)
  }
}
let timer: number
onMounted(() => {
  timer = window.setInterval(refreshVisible, 15000)
  document.addEventListener('visibilitychange', refreshVisible)
})
onBeforeUnmount(() => {
  window.clearInterval(timer)
  document.removeEventListener('visibilitychange', refreshVisible)
})
</script>

<template>
  <p v-if="!facilities.length && !identity?.unavailable_site_count" role="status" class="notice">{{ t('Hesabınıza erişilebilir bir tesis atanmadı.') }}</p>
  <div class="facility-list" :aria-label="t('Tesisler')">
    <article v-for="site in facilities" :key="site.id" class="panel facility" :data-site="site.id">
      <header class="facility-heading"><Building2 :size="20"/><h2>{{ site.name }}</h2></header>
      <template v-if="site.info">
        <div v-if="site.info.meter" class="facility-reading">
          <p>{{ assetName(site.info.meter) }} · {{ t('Aktif güç') }}</p>
          <strong>{{ number(site.sample?.normalized_value) }}</strong>
          <span v-if="site.sample?.normalized_value != null">{{ site.sample.normalized_unit }}</span>
        </div>
        <dl class="facility-meta">
          <div><dt>{{ t('Kurulu güç') }}</dt><dd>{{ site.info.capacity == null ? '—' : number(site.info.capacity) + ' MW' }}</dd></div>
          <div><dt>{{ t('Erişilebilir ekipman') }}</dt><dd>{{ number(site.info.count) }}</dd></div>
        </dl>
        <div v-if="!site.error" class="facility-time">
          <Clock3 :size="14" aria-hidden="true" /><span>{{ t('Son ölçüm') }}</span>
          <template v-if="site.sample"><time :datetime="site.sample.source_time">{{ utc(site.sample.source_time) }} UTC</time><small v-if="Date.now() - Date.parse(site.sample.source_time) > 60000" class="tag warn">{{ t('1 dakikadan eski') }}</small></template>
          <span v-else-if="site.busy && site.info.meter" role="status">{{ t('Ölçüm yükleniyor…') }}</span>
          <span v-else>{{ t('Veri yok') }}</span>
        </div>
      </template>
      <p v-else-if="site.busy && !site.error" role="status" class="facility-status muted">{{ t('Tesis bilgileri yükleniyor…') }}</p>
      <div v-if="site.error" class="facility-status notice">
        <span role="status">{{ t(failureText(site.error)) }}</span>
        <button type="button" :disabled="site.busy" @click="refresh(site)">{{ t('Yeniden dene') }}</button>
      </div>
    </article>
  </div>
</template>

<style scoped>
.facility-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); gap: 16px; }
.facility { padding: 20px 22px 0; display: grid; grid-template-columns: minmax(0,1fr) minmax(0,1fr); gap: 18px; align-items: end; }
.facility-heading { grid-column: 1/-1; display: flex; align-items: center; gap: 9px; color: var(--accent); }
.facility-heading h2 { color: var(--text); font-size: var(--text-2xl); letter-spacing: -.025em; }
.facility-status { grid-column: 1/-1; margin-bottom: 20px; display:flex; align-items:center; flex-wrap:wrap; gap:8px; }
.facility-status button { min-height:44px; }
.facility-reading p, .facility-meta dt, .facility-time { color: var(--dim); font-size: var(--text-sm); }
.facility-reading strong { display: inline-block; margin-top: 5px; font-size: var(--text-2xl); letter-spacing: -.055em; line-height: 1.1; font-variant-numeric: tabular-nums; }
.facility-reading > span { font-size: var(--text-base); font-weight: 590; margin-left: 5px; }
.facility-meta { margin: 0; display: grid; gap: 8px; }
.facility-meta > div { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
.facility-meta dd { margin: 0; font-size: var(--text-base); font-weight: 630; white-space: nowrap; }
.facility-time { grid-column: 1/-1; display: flex; align-items: center; flex-wrap: wrap; gap: 5px 8px; padding: 12px 0; border-top: 1px solid var(--line); }
.facility-time time { color: var(--text); font-variant-numeric: tabular-nums; }
@media (max-width: 1080px) {
  .facility { grid-template-columns: minmax(0,1fr); gap: 14px; }
}
@media (max-width: 550px) {
  .facility { padding: 16px 16px 0; }
}
</style>
