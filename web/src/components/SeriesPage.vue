<script setup lang="ts">
import { t } from '../i18n'
import { assetName, qualityLabel, signalLabel, sourceLabel, signals } from '../navigation'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Download, RefreshCw, Search } from 'lucide-vue-next'
import { number, request, series, utc, type Sample } from '../api'
import { useLoad, useScope } from '../context'
import SeriesChart from './SeriesChart.vue'
import Condition from './Condition.vue'

const route = useRoute()
const router = useRouter()
const { scope, currentAsset } = useScope()
const trend = computed(() => route.name === 'trend')
function inputTime(value: unknown) {
  return typeof value === 'string' && Number.isFinite(Date.parse(value)) ? new Date(value).toISOString().slice(0,16) : ''
}
const signal = ref('active_power')
const source = ref('')
const from = ref('')
const until = ref('')
const known = ref('')
const history = ref(false)
const page = ref(0)
const filterError = ref('')
const submitted = computed(() => {
  return {
    signal: typeof route.query.signal === 'string' ? route.query.signal : 'active_power',
    source: typeof route.query.source === 'string' ? route.query.source : undefined,
    start: typeof route.query.start === 'string' ? route.query.start : undefined,
    end: typeof route.query.end === 'string' ? route.query.end : undefined,
    known_at: typeof route.query.known === 'string' ? route.query.known : undefined,
    history: route.query.history === 'true',
  }
})
watch(submitted, filters => {
  signal.value = filters.signal
  source.value = filters.source || ''
  from.value = inputTime(filters.start)
  until.value = inputTime(filters.end)
  known.value = inputTime(filters.known_at)
  history.value = filters.history
  page.value = 0
}, { immediate: true })
const signalOptions = computed(() => [...new Set([...signals.map(s=>s.id), ...(currentAsset.value?.signals || []).flatMap(s=>typeof s==='string'?[s]:[]), submitted.value.signal])])
const sourceOptions = computed(() => [...new Set(['pg-report','opcua-report',submitted.value.source].filter((s):s is string=>!!s))])
const truncated = ref(false)
type Kpi = { coverage: number; missing_seconds: number; valid_seconds: number; generated_energy: { value: number | null; unit: string; revision: number }; capacity_ratio: { value: number | null; unit: string; revision: number } }
const kpis = useLoad(async abort => {
  const filters = submitted.value
  if (filters.signal !== 'active_power' || !filters.source || !filters.start || !filters.end) return undefined
  return await request<Kpi>('/kpis/query', 'POST', { ...scope.value, source: filters.source, start: filters.start, end: filters.end, known_at: filters.known_at },abort)
})
const rows = useLoad(async abort => {
  const result = await series({ ...scope.value, ...submitted.value, limit: 1000, order: 'desc' }, abort)
  if (!abort.aborted) truncated.value = Boolean(result.truncated)
  return [...result.samples].sort((a,b) => Date.parse(b.source_time)-Date.parse(a.source_time) || a.source.localeCompare(b.source) || b.revision-a.revision)
})
watch(() => rows.data.value, () => { page.value = 0 })
function search() {
  filterError.value = ''
  if (from.value && until.value && from.value > until.value) {
    filterError.value = 'Başlangıç zamanı bitiş zamanından önce olmalıdır.'
    return
  }
  const iso = (value: string) => value ? new Date(value + 'Z').toISOString() : undefined
  const query = { ...route.query, signal: signal.value, source: source.value || undefined, start: iso(from.value), end: iso(until.value), known: iso(known.value), history: history.value ? 'true' : undefined }
  if (router.resolve({ query }).fullPath === route.fullPath) rows.refresh()
  else void router.replace({ name: String(route.name), query })
}
const pages = computed(() => Math.ceil((rows.data.value?.length || 0) / 35))
const pageRows = computed(() => rows.data.value?.slice(page.value * 35, (page.value + 1) * 35) || [])
const summary = computed(() => {
  if (!rows.data.value) return null
  const sourceIds = [...new Set(rows.data.value.map(row => row.source))]
  if (sourceIds.length !== 2) return null
  const toSeries = (source: string) => {
    const points = new Map<string, Sample>()
    for (const row of rows.data.value || []) {
      if (row.source === source && !points.has(row.source_time)) points.set(row.source_time, row)
    }
    return points
  }
  const a = toSeries(sourceIds[0]), b = toSeries(sourceIds[1])
  const pairs: [number,number][] = []
  for (const [time, row] of a) {
    const other = b.get(time)
    if (row.quality?.toLowerCase() === 'good' && other?.quality?.toLowerCase() === 'good' && row.normalized_value != null && other.normalized_value != null) {
      pairs.push([row.normalized_value, other.normalized_value])
    }
  }
  const average = (index: number) => pairs.reduce((sum, row) => sum + row[index], 0) / pairs.length
  const aMean = average(0), bMean = average(1)
  let ab = 0, aa = 0, bb = 0
  for (const [x,y] of pairs) {
    ab += (x-aMean)*(y-bMean)
    aa += (x-aMean)**2
    bb += (y-bMean)**2
  }
  const correlation = aa > 0 && bb > 0 && pairs.length > 1 ? ab / Math.sqrt(aa * bb) : null
  return { count: pairs.length, correlation }
})
function download() {
  if (!rows.data.value?.length) return
  const csvCell = (value: unknown) => {
    if (value == null) return ''
    let text = String(value)
    if (typeof value === 'string' && /^[=+\-@\t\r]/u.test(text)) text = "'" + text
    return '"' + text.replaceAll('"','""') + '"'
  }
  const header = ['source_time_utc','source','signal','value','unit','normalized_value','normalized_unit','quality','revision','record_id']
  const csv = [header.join(','), ...rows.data.value.map(row => [row.source_time,row.source,row.signal,row.value,row.unit,row.normalized_value,row.normalized_unit,row.quality,row.revision,row.record_id].map(csvCell).join(','))].join('\r\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'yont-io-series.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
</script>

<template>
  <p class="subtitle">{{ assetName(currentAsset) || scope.equipment_id }} {{ t('· PostgreSQL ve OPC UA') }}</p>
  <div class="stack">
    <form class="panel panel-pad form-fields" @submit.prevent="search">
      <label>{{ t('Ölçüm') }} <select v-model="signal"><option v-for="id in signalOptions" :key="id" :value="id">{{ signalLabel(id) }}</option></select></label>
      <label>{{ t('Kaynak') }} <select v-model="source"><option value="">{{ t('Tüm yetkili kaynaklar') }}</option><option v-for="id in sourceOptions" :key="id" :value="id">{{ sourceLabel(id) }}</option></select></label>
      <label>{{ t('Başlangıç (UTC)') }} <input v-model="from" type="datetime-local" /></label>
      <label>{{ t('Bitiş (UTC)') }} <input v-model="until" type="datetime-local" /></label>
      <label>{{ t('Bilindiği an (UTC)') }} <input v-model="known" type="datetime-local" /></label>
      <label class="history-selector"><input v-model="history" type="checkbox" />{{ t('Tüm kayıt revizyonları') }}</label>
      <div class="panel-actions"><button type="submit" class="primary" :disabled="rows.loading.value"><Search :size="15" />{{ t('Sorgula') }}</button></div>
      <p v-if="filterError" class="wide notice error" role="alert">{{ t(filterError) }}</p>
    </form>
    <p v-if="rows.loading.value" class="notice" role="status">{{ t('Historian sorgusu çalışıyor…') }}</p>
    <p v-if="rows.error.value" class="notice error" role="alert">{{ t(rows.error.value) }}</p>
    <template v-if="rows.data.value">
      <section class="panel">
        <div class="panel-head">
          <div><h2>{{ signalLabel(submitted.signal) }}</h2><p>{{ t('Ortak birim · örnek boşlukları kesik gösterilir') }}</p></div>
          <div v-if="trend && summary" class="panel-actions small muted">
            <span>{{ summary.count }} {{ t('eşzamanlı, iyi kaliteli çift') }}</span><span>Pearson r: {{ summary.correlation == null ? t('hesaplanamadı') : number(summary.correlation, 3) }}</span>
          </div>
        </div>
        <SeriesChart :samples="rows.data.value" :caption="signalLabel(submitted.signal)" :height="305" />
      </section>
      <section class="panel">
        <div class="panel-head">
          <div><h2>{{ t('Ölçüm kayıtları') }}</h2><p>{{ rows.data.value.length }} {{ t('kayıt') }}<span v-if="truncated"> {{ t('· En yeni 1.000 kayıt, tüm sonuçlar için zaman aralığını daraltın.') }}</span></p></div>
          <div class="panel-actions">
            <button type="button" class="subtle" @click="rows.refresh"><RefreshCw :size="14" />{{ t('Yenile') }}</button>
            <button type="button" :disabled="!rows.data.value.length" @click="download"><Download :size="14" />{{ t('CSV indir') }}</button>
          </div>
        </div>
        <div v-if="pageRows.length" class="table-wrap" tabindex="0" :aria-label="t('Ölçüm kayıtları tablosu')">
          <table>
            <thead><tr><th scope="col">{{ t('Örnek zamanı (UTC)') }}</th><th scope="col">{{ t('Kaynak') }}</th><th scope="col">{{ t('Ham değer') }}</th><th scope="col">{{ t('Ortak birim') }}</th><th scope="col">{{ t('Kalite') }}</th><th scope="col">{{ t('Revizyon') }}</th></tr></thead>
            <tbody><tr v-for="row in pageRows" :key="[row.source,row.epoch,row.record_id,row.revision].join(':')">
              <td>{{ utc(row.source_time) }}</td><td>{{ sourceLabel(row.source) }}</td><td>{{ number(row.value,4) }} {{ row.unit }}</td><td>{{ number(row.normalized_value,4) }} {{ row.normalized_unit }}</td><td>{{ qualityLabel(row.quality) }}</td><td>{{ row.revision }}</td>
            </tr></tbody>
          </table>
        </div>
        <p v-else class="empty">{{ t('Seçilen filtrelerle eşleşen ölçüm yok.') }}</p>
        <div v-if="pages > 1" class="panel-footer"><button type="button" :disabled="page === 0" @click="page--">{{ t('Önceki') }}</button><button type="button" :disabled="page + 1 >= pages" @click="page++">{{ t('Sonraki') }}</button><span class="small muted pagination">{{ t('Sayfa') }} {{ page + 1 }} / {{ pages }}</span></div>
      </section>
    </template>
    <section v-if="kpis.data.value || kpis.error.value" class="panel">
      <div class="panel-head"><div><h2>{{ t('KPI hesapları') }}</h2><p>{{ t('Seçili kaynak ve UTC aralığı') }}</p></div></div>
      <p v-if="kpis.error.value" class="empty">{{ t(kpis.error.value) }}</p>
      <dl v-if="kpis.data.value" class="ledger panel-pad">
        <dt>{{ t('Üretilen enerji') }}</dt><dd>{{ number(kpis.data.value.generated_energy.value,4) }} {{ kpis.data.value.generated_energy.unit }} {{ t('· Revizyon') }} {{ kpis.data.value.generated_energy.revision }}</dd>
        <dt>{{ t('Son kapasite oranı') }}</dt><dd>{{ number(kpis.data.value.capacity_ratio.value,2) }} {{ kpis.data.value.capacity_ratio.unit }} {{ t('· Revizyon') }} {{ kpis.data.value.capacity_ratio.revision }}</dd>
        <dt>{{ t('Kapsama') }}</dt><dd>{{ number(kpis.data.value.coverage * 100,1) }} % · {{ number(kpis.data.value.missing_seconds,2) }} {{ t('saniye eksik') }}</dd>
      </dl>
    </section>
    <Condition v-if="trend" :scope="scope" read-only />
  </div>
</template>
<style scoped>
.history-selector { display: flex; align-items: center; min-height: 39px; }
.history-selector input { min-height: 17px; accent-color: var(--accent); }
.pagination { align-self: center; }
</style>
