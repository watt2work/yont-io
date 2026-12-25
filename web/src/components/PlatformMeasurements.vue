<script setup lang="ts">
import { t } from '../i18n'
import { assetName, qualityLabel, signalLabel, sourceLabel } from '../navigation'
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { assetList, chartSeries, latest, number, utc } from '../api'
import { useLoad } from '../context'
import type { PlatformSite } from '../platform'
import SeriesChart from './SeriesChart.vue'

const props = defineProps<{ site: PlatformSite; moduleId: string; metric: string; source?: string; start?: string; end?: string }>()
const table = computed(() => props.moduleId === 'dataport')
const catalog = useLoad(abort => assetList(props.site.id, abort))
const groups = useLoad(async abort => {
  const { site, metric, source, start, end, moduleId } = props
  const declared = site.modules.find(item => item.id === moduleId)?.signals
  const assets = catalog.data.value?.assets ?? []
  const matches = !declared || declared.includes(metric) ? assets.filter(asset => asset.signals?.includes(metric)) : []
  const limit = table.value ? 8 : 80
  return Promise.all(matches.map(async asset => {
    const rows = await chartSeries({ site_id: site.id, equipment_id: asset.id, signal: metric, source, start, end, limit, order: 'desc' }, abort)
    return { asset, samples: rows.samples, last: latest(rows.samples), truncated: rows.truncated }
  }))
})
function refresh() { if (catalog.error.value) catalog.refresh(); else groups.refresh() }
let poll: number
onMounted(() => { poll = window.setInterval(() => { if (!document.hidden) groups.refresh() }, 15000) })
onBeforeUnmount(() => window.clearInterval(poll))
</script>
<template>
  <p v-if="catalog.error.value || groups.error.value" class="notice error" role="alert">
    {{ t(catalog.error.value || groups.error.value) }} <button type="button" class="subtle" @click="refresh">{{ t('Yeniden dene') }}</button>
  </p>
  <p v-else-if="!catalog.data.value || !groups.data.value" class="empty" role="status">{{ t('Ölçümler yükleniyor…') }}</p>
  <p v-else-if="!groups.data.value.length" class="empty">{{ t('Seçilen sinyal için erişilebilir ekipman yok.') }}</p>
  <template v-else>
  <div v-for="group in groups.data.value" :key="group.asset.id" class="equipment-readings">
    <h3>{{ assetName(group.asset) }} · {{ signalLabel(metric) }}</h3>
    <p v-if="!group.samples.length" class="empty">{{ t('Bu sorguda ölçüm bulunamadı.') }}</p>
    <template v-else>
      <p v-if="group.last" class="last-reading"><strong>{{ number(group.last.normalized_value) }} {{ group.last.normalized_unit }}</strong>
        <time :datetime="group.last.source_time">{{ utc(group.last.source_time) }} UTC</time>
        <small v-if="Date.now() - Date.parse(group.last.source_time) > 60000" class="muted">{{ t('1 dakikadan eski') }}</small></p>
      <p v-if="group.truncated" class="sample-limit">{{ t('Sorguyla eşleşen en yeni {count} kayıt gösteriliyor.', { count: number(group.samples.length) }) }}</p>
      <div v-if="table" class="table-wrap">
        <table :aria-label="t('{name} ölçümleri', { name: site.name })">
          <thead><tr><th scope="col">{{ t('Zaman (UTC)') }}</th><th scope="col">{{ t('Kaynak') }}</th><th scope="col">{{ t('Ölçüm') }}</th><th scope="col">{{ t('Kalite') }}</th></tr></thead>
          <tbody><tr v-for="row in group.samples" :key="row.source + '/' + row.record_id + '/' + row.revision">
            <td>{{ utc(row.source_time) }}</td><td>{{ sourceLabel(row.source) }}</td><td>{{ number(row.normalized_value) }} {{ row.normalized_unit }}</td><td>{{ qualityLabel(row.quality) }}</td>
          </tr></tbody>
        </table>
      </div>
      <SeriesChart v-else :samples="group.samples" :caption="site.name + ' · ' + assetName(group.asset) + ' · ' + signalLabel(metric)" :height="190" />
    </template>
  </div>
  </template>
</template>
<style scoped>
.equipment-readings { padding-top: 14px; }
.equipment-readings h3, .last-reading { margin: 0 16px 8px; }
.last-reading { display: flex; align-items: baseline; gap: 8px 14px; flex-wrap: wrap; }
.last-reading strong { font-size: var(--text-2xl); font-variant-numeric: tabular-nums; }
.sample-limit { margin: 0 16px 10px; font-size: var(--text-sm); color: var(--dim); }
.last-reading time { font-size: var(--text-sm); color: var(--dim); }
</style>
