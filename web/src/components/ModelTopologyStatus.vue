<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import { ApiError, request, utc } from '../api'
import { useLoad } from '../context'
import type { PlatformSite } from '../platform'
import { label } from '../topology/graph'

const props = defineProps<{ sites: PlatformSite[]; monitor: 'hydro' | 'cfb' }>()
type Scope = { grafana_enabled: boolean; equipment: { id: string; name: string }[] }
type Health = {
  status: string; source_time?: number; cases?: number; channels?: number; clustered_models?: number;
  source_signal_groups?: number; rule_checks?: number; extension_channels?: number; first_out_schema?: number; first_out_version?: string
}

const scopes = useLoad(async signal => {
  const entries = await Promise.all(props.sites.map(async site => {
    try {
      const access = await request<Scope>('/' + props.monitor + '-monitor?site_id=' + encodeURIComponent(site.id), 'GET', undefined, signal, site.id)
      return access.grafana_enabled ? access.equipment.map(unit => site.name + ' · ' + unit.name) : []
    } catch (error) {
      if (error instanceof ApiError && [403, 404].includes(error.status)) return []
      throw error
    }
  }))
  return entries.flat()
})
const current = useLoad(async signal => {
  if (!scopes.data.value?.length) return null
  const response = await fetch('/health/' + props.monitor + '-monitor', { signal, cache: 'no-store', credentials: 'same-origin' })
  if (!response.ok) return null
  return await response.json() as Health
})
function refresh() {
  if (!document.hidden) scopes.refresh()
}
let timer: number
onMounted(() => { timer = window.setInterval(refresh, 15_000) })
onBeforeUnmount(() => window.clearInterval(timer))
</script>

<template>
  <p v-if="scopes.data.value?.length" class="model-status">
    <strong>{{ scopes.data.value.join(', ') }}</strong>
    <span>Prometheus · Grafana</span>
    <template v-if="current.data.value?.status === 'ready' && current.data.value.source_time">
      <span>{{ current.data.value.cases }} {{ label({ tr: 'güncel vaka', en: 'current cases' }) }}</span>
      <span>{{ current.data.value.channels }} {{ label({ tr: 'kanal', en: 'channels' }) }} <template v-if="current.data.value.extension_channels !== undefined">({{ current.data.value.extension_channels }} {{ label({ tr: 'ek tag', en: 'added tags' }) }})</template></span>
      <span v-if="current.data.value.source_signal_groups">{{ current.data.value.source_signal_groups }} {{ label({ tr: 'ölçüm grubu', en: 'measurement groups' }) }}</span>
      <span v-if="current.data.value.rule_checks !== undefined">{{ current.data.value.clustered_models }} {{ label({ tr: 'model', en: 'models' }) }} · {{ current.data.value.rule_checks }} {{ label({ tr: 'kural', en: 'rules' }) }}</span>
      <span v-if="current.data.value.first_out_schema" :title="current.data.value.first_out_version">{{ label({ tr: 'C16 kuralı', en: 'C16 rule' }) }} v{{ current.data.value.first_out_schema }}</span>
      <time :datetime="new Date(current.data.value.source_time * 1000).toISOString()">{{ utc(new Date(current.data.value.source_time * 1000).toISOString()) }} UTC</time>
    </template>
    <span v-else>{{ label({ tr: 'Güncel model ölçümü bekleniyor', en: 'Waiting for current model measurements' }) }}</span>
  </p>
</template>

<style scoped>
.model-status { display:flex; align-items:center; flex-wrap:wrap; gap:.5rem 1rem; margin:0; padding:.75rem 1rem; border:1px solid var(--line); border-radius:8px; font-size:.85rem }
</style>
