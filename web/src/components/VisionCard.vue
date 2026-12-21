<script setup lang="ts">
import { t } from '../i18n'
import { computed } from 'vue'
import { latest, series, type Scope } from '../api'
import { useLoad } from '../context'
import { sourceLabel } from '../navigation'
import SeriesChart from './SeriesChart.vue'

const props = defineProps<{ scope: Scope; signal: string; source?: string | null; title: string; interval: string }>()
const duration = computed(() => ({ '15m': 900000, '1h': 3600000, '24h': 86400000 }[props.interval] || 3600000))
const samples = useLoad(async abort => {
  const filter = { ...props.scope, signal: props.signal, source: props.source || undefined }
  const milliseconds = duration.value
  const initial = await series({ ...filter, order: 'desc', limit: 1000 },abort)
  const last = latest(initial.samples)
  if (!last) return initial.samples
  const end = Date.parse(last.source_time) + 1
  const start = new Date(end-milliseconds).toISOString()
  if (initial.samples.every(sample => Date.parse(sample.source_time) >= Date.parse(start))) return initial.samples
  return (await series({ ...filter, start, end: new Date(end).toISOString(), order: 'desc', limit: 1000 },abort)).samples
})
</script>
<template>
  <div class="panel-head"><div><h2>{{ title }}</h2><p>{{ scope.equipment_id }} · {{ source ? sourceLabel(source) : t('Tüm yetkili kaynaklar') }}</p></div><slot /></div>
  <p v-if="samples.error.value" class="notice error" role="alert">{{ t(samples.error.value) }}</p>
  <p v-else-if="samples.loading.value" class="empty" role="status">{{ t('Ölçümler yükleniyor…') }}</p>
  <SeriesChart v-else :samples="samples.data.value || []" :caption="title" />
</template>
