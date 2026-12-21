<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { copy } from '../artifacts/case-library'
import Facts from '../artifacts/cfb/Facts.vue'
import { flowmeterFacts, numeric, read, reasons, resultState, utc } from '../artifacts/cfb/evidence'
import { cfbCaseIds, cfbCaseLink, cfbDashboard, isStale, useCfbEvents, type CfbScore, type CfbScope, type CfbStateFilter } from '../artifacts/cfb/monitor'

const props = defineProps<{ scope?: CfbScope }>()
const route = useRoute()
const router = useRouter()
const caseId = computed(() => typeof route.query.cfbCase === 'string' && cfbCaseIds.includes(route.query.cfbCase) ? route.query.cfbCase : '')
const state = computed<CfbStateFilter>(() => {
  const value = route.query.cfbState
  return value === 'normal' || value === 'alarm' || value === 'insufficient' ? value : ''
})
const view = useCfbEvents(() => props.scope, () => caseId.value, () => state.value)
const data = view.data
const latest = computed(() => new Map(data.value?.latest.map(row => [row.case_id, row])))
const active = computed(() => data.value?.models.filter(row => !caseId.value || row.case_id === caseId.value) ?? [])
const history = computed(() => data.value?.items.filter(row => !caseId.value || row.case_id === caseId.value) ?? [])
const summaries = computed(() => data.value ? [
  { label: read('alarm'), value: numeric(data.value.counts.alarm) },
  { label: read('normal'), value: numeric(data.value.counts.normal) },
  { label: copy('Insufficient or not applicable', 'Yetersiz veya uygulanamaz'), value: numeric(data.value.counts.insufficient) },
] : [])
function changeFilter(key: 'cfbCase' | 'cfbState', value: string) {
  if (!props.scope) return
  void router.replace({ query: {
    ...route.query, site: props.scope.site, equipment: props.scope.equipment, [key]: value || undefined,
  } })
}
function facts(row: CfbScore) {
  const stale = isStale(row.window_end, props.scope?.cadence ?? 15, view.now.value)
  return [
    { label: read('decision'), value: resultState(row) },
    ...flowmeterFacts(row),
    { label: read('window'), value: utc(row.window_end) },
    { label: read('freshness'), value: read(stale ? 'stale' : 'fresh') },
    { label: read('score'), value: numeric(row.result.score) },
    { label: read('regime'), value: row.result.regime ?? '—' },
  ]
}
</script>

<template>
  <section class="panel cfb-events" :aria-label="copy('CFB model monitoring', 'CFB model izleme')">
    <div class="panel-head cfb-events-header">
      <div>
        <h2>{{ copy('CFB model monitoring', 'CFB model izleme') }}</h2>
        <p v-if="scope"><strong>{{ read('scope') }}</strong> · <code>{{ scope.site }} / {{ scope.equipment }}</code> · <code>{{ scope.source }}</code></p>
      </div>
      <a v-if="scope?.grafana" class="button subtle" :href="cfbDashboard">{{ copy('Open Grafana dashboard', 'Grafana panosunu aç') }}</a>
    </div>
    <p v-if="!scope" role="status">{{ copy('This view requires access to the synthetic CFB equipment.', 'Bu görünüm için sentetik CFB ekipmanı yetkisi gerekir.') }}</p>
    <template v-else>
      <p>{{ read('boundary') }}</p>
      <div class="cfb-event-filters">
        <label>{{ copy('Case', 'Vaka') }}
          <select :value="caseId" @change="changeFilter('cfbCase', ($event.target as HTMLSelectElement).value)">
            <option value="">{{ copy('All cases', 'Tüm vakalar') }}</option>
            <option v-for="id in cfbCaseIds" :key="id" :value="id">{{ id }}</option>
          </select>
        </label>
        <label>{{ copy('Recent window assessment', 'Son pencere değerlendirmesi') }}
          <select :value="state" @change="changeFilter('cfbState', ($event.target as HTMLSelectElement).value)">
            <option value="">{{ copy('All assessments', 'Tüm değerlendirmeler') }}</option>
            <option value="alarm">{{ read('alarm') }}</option>
            <option value="normal">{{ read('normal') }}</option>
            <option value="insufficient">{{ copy('Insufficient or not applicable', 'Yetersiz veya uygulanamaz') }}</option>
          </select>
        </label>
      </div>
      <p v-if="view.error.value" class="notice error" role="alert">
        {{ copy('Synthetic events could not be refreshed.', 'Sentetik olaylar güncellenemedi.') }}
        <button type="button" @click="view.refresh">{{ copy('Retry', 'Yeniden dene') }}</button>
      </p>
      <p v-if="view.loading.value && !data" role="status">{{ copy('Loading synthetic model events…', 'Sentetik model olayları yükleniyor…') }}</p>
      <template v-if="data">
        <h3>{{ copy('Latest model results', 'Son model sonuçları') }}</h3>
        <p v-if="!active.length">{{ read('noModel') }}</p>
        <ul v-else class="cfb-event-list cfb-active">
          <li v-for="item in active" :key="item.case_id">
            <RouterLink :to="cfbCaseLink(scope, item.case_id)">{{ item.case_id }}</RouterLink>
            <p>{{ read(item.kind === 'archive_check' ? 'archiveRule' : 'anomalyModel') }} · <code>{{ item.version }}</code></p>
            <Facts v-if="latest.has(item.case_id)" :items="facts(latest.get(item.case_id)!)" />
            <p v-else>{{ read('waiting') }}</p>
          </li>
        </ul>
        <h3>{{ copy('Recent window evidence', 'Son pencerelerin kanıtı') }}</h3>
        <Facts :items="summaries" />
        <p v-if="!history.length">{{ state ? copy('No model windows match the selected assessment.', 'Seçili değerlendirmeyle eşleşen model penceresi yok.') : read('waiting') }}</p>
        <ul v-else class="cfb-event-list">
          <li v-for="row in history" :key="row.case_id + row.version + row.window_end">
            <RouterLink :to="cfbCaseLink(scope, row.case_id)">{{ row.case_id }}</RouterLink>
            <p><code>{{ row.version }}</code></p>
            <Facts :items="facts(row)" />
            <details v-if="row.input_sha256 || row.result.reasons.length">
              <summary>{{ copy('Window evidence', 'Pencere kanıtı') }}</summary>
              <p v-if="row.result.reasons.length">{{ reasons(row) }}</p>
              <p v-if="row.input_sha256">{{ read('digest') }} · <code>{{ row.input_sha256 }}</code></p>
              <p>{{ read('evaluated') }} · {{ utc(row.evaluated_at) }}</p>
            </details>
          </li>
        </ul>
      </template>
    </template>
  </section>
</template>

<style scoped>
.cfb-events { min-width: 0; overflow-wrap: anywhere; }
.cfb-events-header { flex-wrap: wrap; gap: 6px 10px; }
.cfb-events h3 { margin-block: 16px 8px; font-size: var(--text-base); }
.cfb-events p { margin-block: 5px; }
.cfb-event-filters { display: flex; flex-wrap: wrap; gap: 8px; margin-block: 10px; }
.cfb-event-filters > label { display: grid; gap: 4px; inline-size: min(100%,240px); }
.cfb-event-list { display: grid; gap: 8px; padding: 0; list-style: none; }
.cfb-event-list > li { border: 1px solid var(--line); border-radius: 6px; padding: 9px; min-width: 0; }
.cfb-event-list > li > a { font-weight: 650; color: var(--accent); }
.cfb-active { grid-template-columns: repeat(auto-fit,minmax(min(100%,275px),1fr)); }
</style>
