<script setup lang="ts">
import { t } from '../i18n'
import { assetName, modules, qualityLabel, signalLabel, sourceLabel } from '../navigation'
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { ArrowRight, Bell, Gauge, Thermometer, Zap } from 'lucide-vue-next'
import { alarmList, chartSeries, latest, number, series, utc } from '../api'
import { useLoad, useScope } from '../context'
import SeriesChart from './SeriesChart.vue'

const { siteAsset, currentAsset, scope, contextQuery } = useScope()
const powerWindowMs = 120_000
let lastPowerScope = ''
let powerWindowStart: string | undefined
const powerSeries = useLoad(async signal => {
  const selected = scope.value
  const key = `${selected.site_id}/${selected.equipment_id}`
  if (key !== lastPowerScope) {
    lastPowerScope = key
    powerWindowStart = undefined
  }
  const { samples } = await chartSeries({
    ...selected, signal: 'active_power', start: powerWindowStart, limit: 90, order: 'desc',
  }, AbortSignal.any([signal, AbortSignal.timeout(2000)]))
  if (!signal.aborted) {
    const newest = latest(samples)
    const time = newest ? Date.parse(newest.source_time) : Number.NaN
    powerWindowStart = Number.isFinite(time) ? new Date(time - powerWindowMs).toISOString() : undefined
  }
  return samples
})
const temperatureSeries = useLoad(async signal => (await series({
  ...scope.value, signal: 'bearing_temperature', limit: 6, order: 'desc',
}, signal)).samples)
const alarms = useLoad(async signal => (await alarmList(scope.value, signal)).events)
let timer: number | undefined
let auxiliaryPoll = 0
function refresh() {
  for (const query of [powerSeries,temperatureSeries,alarms]) if (!query.loading.value) query.refresh()
}
onMounted(() => { timer = window.setInterval(() => {
  if (document.visibilityState !== 'visible') return
  if (!powerSeries.loading.value) powerSeries.refresh()
  auxiliaryPoll++
  if (auxiliaryPoll % 8 === 0) {
    if (!temperatureSeries.loading.value) temperatureSeries.refresh()
    if (!alarms.loading.value) alarms.refresh()
  }
}, 450) })
onBeforeUnmount(() => window.clearInterval(timer))
const error = computed(() => powerSeries.error.value || temperatureSeries.error.value || alarms.error.value)
const power = computed(() => latest(powerSeries.data.value ?? []))
const recentPower = computed(() => {
  const end = power.value ? Date.parse(power.value.source_time) : Number.NaN
  // Keep the recent view readable when a restarted source has a large history gap.
  return (powerSeries.data.value ?? []).filter(sample => Date.parse(sample.source_time) >= end - powerWindowMs)
})
const temperature = computed(() => latest(temperatureSeries.data.value ?? []))
const capacity = computed(() => currentAsset.value?.capacity_mw ?? siteAsset.value?.capacity_mw)
const utilization = computed(() => capacity.value && power.value?.normalized_value != null ? power.value.normalized_value / capacity.value * 100 : null)
const openAlarms = computed(() => alarms.data.value?.filter(alarm => alarm.state === 'open') || [])
const quickLinks = modules.filter(module => ['trend','events','explorer','dataport'].includes(module.id))
function display(value?: number | null, unit?: string) {
  return value == null ? '—' : number(value) + (unit ? ' ' + unit : '')
}
</script>

<template>
  <p class="subtitle">{{ siteAsset?.name || scope.site_id }} <span class="context-divider">/</span> {{ assetName(currentAsset) || scope.equipment_id }}</p>
  <div class="stack">
    <p v-if="error" class="notice error" role="alert">{{ t(error) }} <button type="button" class="subtle" @click="refresh">{{ t('Yenile') }}</button></p>
    <p v-if="powerSeries.loading.value && !powerSeries.data.value" class="notice" role="status">{{ t('İşletme ölçümleri yükleniyor…') }}</p>
    <section class="metric-grid" :aria-label="t('Operasyon göstergeleri')">
      <div class="panel metric">
        <div class="metric-label"><Zap :size="16" />{{ t('Aktif güç') }}</div>
        <div class="metric-value">{{ display(power?.normalized_value, power?.normalized_unit) }}</div>
        <small v-if="power">{{ sourceLabel(power.source) }} · <time data-testid="power-source-time" :data-epoch="power.epoch" :datetime="power.source_time">{{ utc(power.source_time, false) }} UTC</time></small>
      </div>
      <div class="panel metric">
        <div class="metric-label"><Gauge :size="16" />{{ t('Kapasite kullanımı') }}</div>
        <div class="metric-value">{{ display(utilization, '%') }}</div>
        <small v-if="capacity">{{ number(capacity) }} {{ t('MW kurulu kapasite') }}</small>
      </div>
      <div class="panel metric">
        <div class="metric-label"><Thermometer :size="16" />{{ t('Yatak sıcaklığı') }}</div>
        <div class="metric-value">{{ display(temperature?.normalized_value, temperature?.normalized_unit) }}</div>
        <small v-if="temperature">{{ sourceLabel(temperature.source) }} · {{ qualityLabel(temperature.quality) }}</small>
      </div>
      <div class="panel metric" :class="{ 'metric-warn': openAlarms.length }">
        <div class="metric-label"><Bell :size="16" />{{ t('Açık alarm') }}</div>
        <div class="metric-value">{{ alarms.data.value ? openAlarms.length : '—' }}</div>
        <small v-if="openAlarms.length">{{ openAlarms.filter(alarm => !alarm.acknowledged).length }} {{ t('alındı bekliyor') }}</small>
      </div>
    </section>
    <div class="columns">
      <section class="panel">
        <div class="panel-head"><div><h2>{{ t('Aktif güç trendi') }}</h2><p>{{ t('Historian · son ölçümler, ortak birim ve UTC zaman ekseni') }}</p></div><RouterLink class="button subtle" :to="{ name: 'trend', query: { ...contextQuery, signal: 'active_power' } }">{{ t('Trendi aç') }} <ArrowRight :size="14" /></RouterLink></div>
        <SeriesChart :samples="recentPower" :caption="t('Aktif güç trendi')" show-samples />
      </section>
      <section class="panel alarm-summary">
        <div class="panel-head"><div><h2>{{ t('Alarm kuyruğu') }}</h2><p>{{ t('Seçili ekipmanın açık alarmları') }}</p></div><Bell :size="17" class="muted" /></div>
        <ul v-if="openAlarms.length" class="recent-alarms">
          <li v-for="alarm in openAlarms.slice(0, 5)" :key="alarm.alarm_id">
            <RouterLink :to="{ name: 'events', query: { ...contextQuery, alarm: alarm.alarm_id } }"><span><strong>{{ signalLabel(alarm.signal) }}</strong><small>{{ utc(alarm.opened_at) }} UTC</small></span><span class="tag warn">{{ alarm.acknowledged ? t('Alındı') : t('Açık') }}</span></RouterLink>
          </li>
        </ul>
        <p v-else class="empty">{{ alarms.data.value ? t('Açık alarm yok.') : t('Alarm durumu bekleniyor.') }}</p>
        <div class="panel-footer"><RouterLink :to="{ name: 'events', query: contextQuery }">{{ t('Tüm alarmlar') }} <ArrowRight :size="15" /></RouterLink></div>
      </section>
    </div>
    <section class="panel">
      <div class="panel-head"><h2>{{ t('Doğrudan erişim') }}</h2></div>
      <div class="quick-grid">
        <RouterLink v-for="module in quickLinks" :key="module.id" :to="{ name: module.id, query: contextQuery }">
          <component :is="module.icon" :size="19" /><span><strong>{{ t(module.label) }}</strong><small>{{ t(module.title) }}</small></span><ArrowRight :size="15" />
        </RouterLink>
      </div>
    </section>
  </div>
</template>

<style scoped>
.metric-grid,.quick-grid { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 14px; }
.context-divider { padding: 0 4px; color: var(--dim); }
.stack .panel { border-radius: 10px; }
.metric { display: grid; align-content: space-between; gap: 6px; padding: 18px 20px; min-height: 128px; }
.metric:first-child { background: var(--tint); border-color: var(--tint-border); }
.metric-label svg { padding: 5px; width: 28px; height: 28px; box-sizing: border-box; border-radius: 7px; background: var(--surface); border: 1px solid var(--line); }
.metric:first-child .metric-label svg { background: var(--panel); border-color: var(--tint-border); }
.metric-warn { border-color: var(--amber); }
.metric-label { display: flex; align-items: center; gap: 8px; color: var(--dim); font-size: var(--text-base); }
.metric-label svg,.quick-grid a > svg:first-child { color: var(--accent); }
.metric-warn .metric-label svg { color: var(--amber); }
.metric-value { font-size: var(--text-2xl); font-weight: 650; letter-spacing: -.04em; margin: 4px 0 0; line-height: 1.05; font-variant-numeric: tabular-nums; }
.metric small,.quick-grid small { color: var(--dim); }
.alarm-summary { display: flex; flex-direction: column; }
.recent-alarms { list-style: none; margin: 0; padding: 0; }
.recent-alarms a { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 15px 17px; border-bottom: 1px solid var(--line); color: var(--text); font-size: var(--text-base); }
.recent-alarms a:hover { background: var(--hover); }
.recent-alarms small { display: block; color: var(--dim); margin-top: 5px; }
.panel-footer a { display: inline-flex; align-items: center; gap: 8px; font-size: var(--text-base); }
.quick-grid { padding: 14px; }
.quick-grid a { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 10px; padding: 13px 14px; border-radius: 9px; border: 1px solid var(--line); background: var(--surface); color: var(--text); font-size: var(--text-base); }
.quick-grid a:hover { background: var(--hover); border-color: var(--tint-border); }
.quick-grid small { display: block; margin-top: 4px; }
@media (max-width: 1080px) { .quick-grid { grid-template-columns: repeat(2,minmax(0,1fr)); } }
@media (max-width: 540px) { .metric-grid { grid-template-columns: repeat(2,minmax(0,1fr)); gap: 9px; } .metric { min-height: 100px; padding: 13px 11px; } }
</style>
