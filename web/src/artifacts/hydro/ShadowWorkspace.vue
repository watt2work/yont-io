<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { request, utc } from '../../api'
import { useLoad } from '../../context'
import { t } from '../../i18n'
import FeatureInputs from './FeatureInputs.vue'
import ContinuousMonitor from './ContinuousMonitor.vue'
import FirstOutEvidence from './FirstOutEvidence.vue'
import { useContinuousMonitor } from './continuous-monitor'
import {
  b, casePath, number, operationLabel, reasonLabel, resultLabel, scoped, shadowPath, sourceLabel, useModelAction,
  datasetLabel, type CaseDetail, type Equipment, type Features, type HydroCase, type Lifecycle, type ModelFacility, type Observation,
} from './model'

const props = defineProps<{ facility: ModelFacility; equipment: Equipment; item: HydroCase }>()
const site = props.facility.site_id
const equipment = props.equipment.id
const caseId = props.item.id
const monitor = useContinuousMonitor(site, equipment, caseId, true)
const { busy, error, run } = useModelAction()
const path = shadowPath(caseId)
const evidencePath = path + '/observations'
const detail = useLoad(signal => request<CaseDetail>(scoped(casePath(caseId), site, equipment), 'GET', undefined, signal, site))
const evidence = useLoad(signal => request<{ items: Observation[] }>(scoped(evidencePath, site, equipment), 'GET', undefined, signal, site))
const lifecycle = ref<Lifecycle>()
const selected = ref('')
const shadow = computed(() => (lifecycle.value ?? detail.data.value)?.shadow)
const history = computed(() => (lifecycle.value ?? detail.data.value)?.history ?? [])
const active = computed(() => detail.data.value?.versions.find(model => model.version === shadow.value?.version))
const eligible = computed(() => detail.data.value?.versions.filter(model => model.eligible) ?? [])
const staged = computed(() => eligible.value.find(model => model.version === selected.value) ?? eligible.value[0])
const rollback = computed(() => history.value.find(entry =>
  entry.prior_version && entry.prior_version !== shadow.value?.version &&
  eligible.value.some(model => model.version === entry.prior_version))?.prior_version)
const draft = ref<Partial<Features>>({})
const source = ref<'synthetic' | 'replay'>('replay')
const time = ref('')
const lastRecord = ref<Observation>()
let attempt: { id: string; key: string } | undefined
const observations = computed(() => {
  const last = lastRecord.value
  const rows = evidence.data.value?.items ?? []
  return last && !rows.some(item => item.observation_id === last.observation_id) ? [last, ...rows] : rows
})
const artifactLink = { name: 'artifacts', query: { site, equipment, hydroCase: caseId } }

watch(() => active.value?.version, () => {
  draft.value = {}
  source.value = 'replay'
  time.value = ''
  attempt = undefined
})
function refresh() {
  error.value = ''
  lifecycle.value = undefined
  detail.refresh()
  evidence.refresh()
}
function deploy(version: string | null, operation: 'promote' | 'rollback' = 'promote') {
  void run(
    signal => request<Lifecycle>(scoped(path, site), 'PUT', {
      equipment_id: equipment, version, expected_generation: shadow.value?.generation ?? 0, operation,
    }, signal, site),
    result => { lifecycle.value = result; detail.refresh() },
  )
}
function example() {
  source.value = 'synthetic'
  time.value = new Date().toISOString().slice(0, 19)
}
function observe() {
  const model = active.value
  const generation = shadow.value?.generation
  const observed = new Date(time.value + 'Z')
  if (!model || generation === undefined || !Number.isFinite(observed.getTime())) return
  const values = model.features.map(({ key }) => [key, draft.value[key]] as const)
  if (values.some(([, value]) => !Number.isFinite(value))) return
  const body = {
    equipment_id: equipment, expected_generation: generation, source: source.value, observed_at: observed.toISOString(), features: Object.fromEntries(values),
  }
  const key = JSON.stringify(body)
  if (!attempt || attempt.key !== key) attempt = { key, id: crypto.randomUUID() }
  const id = attempt.id
  void run(
    signal => request<Observation>(scoped(evidencePath, site), 'POST', { ...body, observation_id: id }, signal, site),
    item => { lastRecord.value = item; attempt = undefined; evidence.refresh() },
  )
}
</script>
<template>
  <div class="hydro-panel">
    <ContinuousMonitor :monitor="monitor" view="events" />
    <p v-if="detail.loading.value && !detail.data.value" role="status">{{ b('Loading model…', 'Model yükleniyor…') }}</p>
    <p v-if="detail.error.value || evidence.error.value || error" class="notice error" role="alert">
      {{ t(detail.error.value || evidence.error.value || error) }}
      <button type="button" @click="refresh">{{ b('Refresh evidence', 'Kanıtı yenile') }}</button>
    </p>
    <template v-if="detail.data.value">
      <div class="hydro-actions">
        <p>
          <strong>{{ shadow?.version ? b('Shadow active', 'Gölge izleme etkin') : b('Shadow inactive', 'Gölge izleme kapalı') }}</strong>
          <template v-if="shadow?.version"> · <code>{{ shadow.version }}</code> · {{ b('Generation', 'Nesil') }} {{ shadow.generation }}</template>
        </p>
        <button type="button" class="subtle" :disabled="busy" @click="refresh">{{ b('Refresh', 'Yenile') }}</button>
        <RouterLink class="button subtle" :to="artifactLink">{{ b('Open model card', 'Model kartını aç') }}</RouterLink>
      </div>
      <p v-if="!facility.can_manage">{{ b('Promotion and replay require a model manager.', 'Gölge izlemeye alma ve tekrar oynatma için model yönetim yetkisi gerekir.') }}</p>
      <div v-if="facility.can_manage && eligible.length" class="hydro-actions">
        <label>{{ b('Eligible trained version', 'Teknik eşikleri karşılayan eğitilmiş sürüm') }}
          <select v-model="selected" :disabled="busy">
            <option value="">{{ b('Latest eligible version', 'En son uygun sürüm') }}</option>
            <option v-for="model in eligible" :key="model.version" :value="model.version">{{ model.version }}</option>
          </select>
        </label>
        <button type="button" class="primary" :disabled="busy || !staged || staged.version === shadow?.version"
          @click="staged && deploy(staged.version)">{{ b('Promote to shadow', 'Gölge izlemeye al') }}</button>
        <button v-if="shadow?.version" type="button" :disabled="busy" @click="deploy(null)">{{ b('Withdraw from shadow', 'Gölge izlemeden çek') }}</button>
        <button v-if="rollback" type="button" :disabled="busy" @click="deploy(rollback, 'rollback')">{{ b('Restore previous shadow version', 'Önceki gölge sürümüne dön') }}</button>
      </div>
      <p v-else-if="facility.can_manage">{{ b('Train or evaluate this case in Artifacts to obtain a version that meets the technical thresholds.', 'Teknik eşikleri karşılayan bir sürüm için vakayı Artifacts’te eğitin veya değerlendirin.') }}</p>
      <form v-if="active && facility.can_manage" class="hydro-panel" @submit.prevent="observe">
        <h3>{{ b('Replay one observation', 'Bir gözlemi tekrar oynat') }}</h3>
        <p>{{ datasetLabel(active.dataset) }} · {{ active.dataset.name }}</p>
        <p>{{ b('Enter a historical feature window with its original UTC time. Synthetic examples use the time of the test.', 'Tarihsel girdi penceresi için özgün UTC zamanını girin. Sentetik örnekler denemenin zamanını kullanır.') }}</p>
        <div class="hydro-actions">
          <label>{{ b('Observation source', 'Gözlem kaynağı') }}
            <select v-model="source" :disabled="busy"><option value="replay">{{ sourceLabel('replay') }}</option><option value="synthetic">{{ sourceLabel('synthetic') }}</option></select>
          </label>
          <label>{{ b('Observed at (UTC)', 'Gözlem zamanı (UTC)') }}
            <input v-model="time" type="datetime-local" step="1" required :disabled="busy" />
          </label>
        </div>
        <FeatureInputs v-model="draft" :run="active" :disabled="busy" @example="example" />
        <div class="hydro-actions"><button type="submit" class="primary" :disabled="busy">{{ b('Record test observation', 'Deneme gözlemini kaydet') }}</button></div>
      </form>
      <p v-if="busy" role="status">{{ b('Waiting for server…', 'Sunucu bekleniyor…') }}</p>
      <template v-if="history.length">
        <h3>{{ b('Shadow history', 'Gölge izleme geçmişi') }}</h3>
        <ol class="hydro-history">
          <li v-for="entry in history" :key="entry.generation">
            {{ operationLabel(entry.operation) }} · {{ b('Generation', 'Nesil') }} {{ entry.generation }} ·
            <code>{{ entry.version ?? entry.prior_version }}</code> · <time :datetime="entry.changed_at">{{ utc(entry.changed_at) }}</time>
          </li>
        </ol>
      </template>
      <h3>{{ b('Shadow observations', 'Gölge gözlemleri') }}</h3>
      <p>{{ b('The latest 50 test and replay observations are listed with their model version and input fingerprint.', 'Son 50 deneme ve tekrar gözlemi model sürümü ve girdi özetiyle listelenir.') }}</p>
      <p v-if="!observations.length" role="status">{{ evidence.loading.value ? b('Loading observations…', 'Gözlemler yükleniyor…') : b('No observations recorded for this scope.', 'Bu kapsamda kayıtlı gözlem yok.') }}</p>
      <div v-else class="table-wrap" tabindex="0" :aria-label="b('Shadow observation records', 'Gölge gözlem kayıtları')">
        <table :aria-label="b('Shadow observations', 'Gölge gözlemleri')">
          <thead><tr>
            <th scope="col">{{ b('Observed / source', 'Gözlem / kaynak') }}</th>
            <th scope="col">{{ b('Result / score', 'Sonuç / skor') }}</th>
            <th scope="col">{{ b('Version / generation', 'Sürüm / nesil') }}</th>
            <th scope="col">{{ b('Evidence record', 'Kanıt kaydı') }}</th>
          </tr></thead>
          <tbody>
            <tr v-for="item in observations" :key="item.observation_id">
              <td><time :datetime="item.observed_at">{{ utc(item.observed_at) }}</time><br />{{ sourceLabel(item.source) }}</td>
              <td>{{ resultLabel(item.result) }} · {{ number(item.result.score) }}</td>
              <td><code>{{ item.version }}</code> · {{ item.generation }}</td>
              <td>
                <details>
                  <summary>{{ b('Evidence details', 'Kanıt ayrıntıları') }}</summary>
                  <p>{{ b('Observation ID', 'Gözlem kimliği') }} <code>{{ item.observation_id }}</code></p>
                  <p>{{ b('Input SHA-256', 'Girdi SHA-256') }} <code>{{ item.input_sha256 }}</code></p>
                  <p>{{ b('Evaluated at', 'Değerlendirme zamanı') }} <time :datetime="item.evaluated_at">{{ utc(item.evaluated_at) }}</time></p>
                  <p v-if="item.result.threshold !== undefined">{{ b('Threshold', 'Eşik') }} {{ number(item.result.threshold) }}</p>
                  <FirstOutEvidence v-if="caseId === 'C16'" :title="b('Replay first-out evidence', 'Tekrar oynatma ilk açma kanıtı')"
                    :result="item.result" />
                  <p v-else-if="item.result.reasons?.length">{{ item.result.reasons.map(reasonLabel).join(', ') }}</p>
                  <p v-if="caseId !== 'C16' && item.result.event_sequence?.length">
                    {{ b('Sequence relative to trip', 'Açmaya göre olay sırası') }}
                    <span v-for="event in item.result.event_sequence" :key="event.event">
                      · {{ event.event === 'trip' ? b('Trip', 'Açma') : b('First-out candidate', 'İlk açma adayı') }} {{ number(event.relative_to_trip_ms) }} ms
                    </span>
                  </p>
                </details>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
