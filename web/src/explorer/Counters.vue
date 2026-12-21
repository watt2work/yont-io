<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { Activity, BellRing, Tags } from 'lucide-vue-next'
import { useLoad } from '../context'
import { identity, number, request, utc } from '../api'
import { t } from '../i18n'
import { liveTable, pollExplorer, type Counts } from './model'
const props = defineProps<{ sites: string[]; incomplete: boolean }>()
const route = useRoute()
const inExplorer = computed(() => route.name === 'explorer')
const scope = computed(() => JSON.stringify([identity.value?.subject, inExplorer.value ? [] : props.sites]))
const data = useLoad(async (signal) => {
  const [, ids] = JSON.parse(scope.value) as [string, string[]]
  return Promise.all(ids.map((id) => request<Counts>('/explorer/counts', 'GET', undefined, signal, id)))
})
pollExplorer(data.refresh, () => data.loading.value)
const table = computed(() =>
  inExplorer.value && liveTable.value?.subject === identity.value?.subject ? liveTable.value : undefined,
)
const items = computed(() => (inExplorer.value ? table.value?.counts : data.data.value))
const rowCount = computed(() => {
  const current = table.value
  return current && current.rows !== current.total ? current.rows + ' / ' + current.total : current?.rows
})
const valid = computed(
  () =>
    (inExplorer.value ? table.value?.status === 'online' : !props.incomplete && !data.error.value) &&
    items.value?.length &&
    items.value.every((c) => Number.isFinite(c.tags) && Number.isFinite(c.alarms)),
)
function total(k: 'tags' | 'alarms' | 'tag_delta' | 'alarm_delta') {
  return valid.value ? items.value!.reduce((n, c) => n + c[k], 0) : null
}
const stats = computed(() => [
  { short: t('Tagler'), name: t('Toplam tag'), icon: Tags, n: total('tags'), delta: total('tag_delta') },
  {
    short: t('Alarmlar'),
    name: t('Toplam alarm'),
    icon: BellRing,
    n: total('alarms'),
    delta: total('alarm_delta'),
  },
])
const title = computed(() =>
  valid.value
    ? t('Son okuma') + ' · ' + utc(items.value!.map((c) => c.checked_at).sort()[0]) + ' UTC'
    : t('Tam envanter bekleniyor'),
)
</script>
<template>
  <div v-if="sites.length" class="exp-live" :title="title" :aria-label="t('Canlı envanter')">
    <span
      v-for="s in stats"
      :key="s.name"
      :aria-label="s.name + ' ' + number(s.n, 0)"
      :title="s.name + ' · ' + t('Bugünkü fark') + ' ' + (s.delta ?? '—') + ' · ' + title"
      ><component :is="s.icon" :size="13" /><em>{{ s.short }}</em
      ><b>{{ number(s.n, 0) }}</b
      ><small v-if="s.delta != null" :class="{ up: s.delta > 0, down: s.delta < 0 }"
        >{{ s.delta > 0 ? '+' : '' }}{{ s.delta }}</small
      ></span
    >
    <span
      v-if="table"
      :title="table.label + ' · ' + t('Tablo satırları')"
      :aria-label="table.label + ' ' + rowCount"
      ><Activity :size="13" /><em>{{ t('Satırlar') }}</em
      >{{ valid ? rowCount : '—' }}</span
    >
  </div>
</template>
