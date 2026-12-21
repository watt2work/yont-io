<script setup lang="ts">
import { ArrowRight } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { request, utc } from '../../api'
import { useLoad } from '../../context'
import { t } from '../../i18n'
import CasePerformance from './CasePerformance.vue'
import CaseReport from './CaseReport.vue'
import CaseThumbnail from '../CaseThumbnail.vue'
import ContinuousMonitor from './ContinuousMonitor.vue'
import { useContinuousMonitor } from './continuous-monitor'
import FeatureInputs from './FeatureInputs.vue'
import DatasetUpload from './DatasetUpload.vue'
import PredictionResult from './PredictionResult.vue'
import {
  algorithmLabel, b, casePath, caseText, datasetLabel, evidenceText, operationLabel, scoped, useModelAction,
  type CaseDetail, type Equipment, type Features, type HydroCase, type ModelFacility, type Prediction, type Run, type TrainingDataset,
} from './model'

const props = defineProps<{ item: HydroCase; facility: ModelFacility; equipment: Equipment; panelId: string }>()
const { run: perform, busy, error } = useModelAction()
const site = props.facility.facility.id
const equipment = props.equipment.id
const path = casePath(props.item.id)
const monitor = useContinuousMonitor(site, equipment, props.item.id)
const detail = useLoad(signal => request<CaseDetail>(scoped(path, site, equipment), 'GET', undefined, signal, site))
const tabs = [
  ['history', 'History', 'Geçmiş'],
  ['train', 'Train', 'Eğit'],
  ['performance', 'Performance', 'Performans'],
  ['predict', 'Predict', 'Tahmin'],
  ['value', 'Add Value', 'Değer Kat'],
  ['report', 'Report', 'Rapor'],
] as const
type Tab = (typeof tabs)[number][0]
const tab = ref<Tab>('history')
const monitorViews = { history: 'signals', train: 'train', performance: 'performance', predict: 'predict', value: null, report: null } as const
const monitorView = computed(() => monitorViews[tab.value])
const version = ref('')
const newest = ref<Run>()
const dataset = ref<TrainingDataset>()
const datasetValid = ref(true)
const siteFeatures = computed(() => detail.data.value?.site_features ?? [])
const inputs = ref<Partial<Features>>({})
const prediction = ref<Prediction>()
watch(inputs, () => { prediction.value = undefined })
watch(tab, active => {
  if (active !== 'train') {
    dataset.value = undefined
    datasetValid.value = true
  }
})
const copy = computed(() => caseText(props.item))
const runs = computed(() => {
  const { reference, versions } = detail.data.value ?? {}
  const latest = newest.value
  const trained = latest ? [latest, ...(versions ?? []).filter(item => item.version !== latest.version)] : versions ?? []
  return reference ? [reference, ...trained] : trained
})
const selected = computed(() => runs.value.find(item => item.version === version.value) ?? runs.value[0])
const bundled = computed(() => detail.data.value?.reference ?? selected.value)
const routeToEvents = { name: 'events', query: { tab: 'hydro-models', site, equipment, case: props.item.id } }

function chooseVersion(event: Event) {
  version.value = (event.target as HTMLSelectElement).value
  inputs.value = {}
  prediction.value = undefined
  error.value = ''
}

function tabKey(event: KeyboardEvent) {
  const index = tabs.findIndex(([key]) => key === tab.value)
  const matching = { ArrowRight: (index + 1) % tabs.length, ArrowLeft: (index + tabs.length - 1) % tabs.length, Home: 0, End: tabs.length - 1 }
  const position = matching[event.key as keyof typeof matching]
  if (position === undefined) return
  const next = tabs[position][0]
  event.preventDefault()
  tab.value = next
  document.getElementById(props.panelId + '-' + next)?.focus()
}

function train() {
  if (!props.facility.can_manage || !datasetValid.value) return
  const chosen = dataset.value
  void perform(
    signal => request<Run>(scoped(path + '/train', site), 'POST', {
      equipment_id: equipment, ...(chosen ? { dataset: chosen } : {}),
    }, signal, site),
    item => {
      newest.value = item
      version.value = item.version
      inputs.value = {}
      prediction.value = undefined
      detail.refresh()
    },
  )
}

function predict() {
  const active = selected.value
  if (!active) return
  const values = active.features.map(({ key }) => [key, inputs.value[key]] as const)
  if (values.some(([, value]) => !Number.isFinite(value))) return
  prediction.value = undefined
  void perform(
    signal => request<Prediction>(scoped(path + '/predict', site), 'POST', {
      equipment_id: equipment, version: active.version, features: Object.fromEntries(values),
    }, signal, site),
    response => { prediction.value = response },
  )
}
</script>

<template>
  <div class="hydro-tabs" role="tablist" :aria-label="copy.title" @keydown="tabKey">
    <button v-for="[key, en, tr] in tabs" :id="panelId + '-' + key" :key="key"
      type="button" role="tab" :aria-selected="key === tab" :aria-controls="panelId + '-content'"
      :tabindex="key === tab ? 0 : -1" @click="tab = key">{{ b(en, tr) }}</button>
  </div>
  <div :id="panelId + '-content'" role="tabpanel" :aria-labelledby="panelId + '-' + tab" class="hydro-panel" tabindex="0">
    <p v-if="detail.loading.value && !selected" role="status">{{ b('Loading model…', 'Model yükleniyor…') }}</p>
    <p v-if="detail.error.value || error" class="notice error" role="alert">
      {{ t(detail.error.value || error) }}
      <button v-if="detail.error.value" type="button" @click="detail.refresh">{{ b('Retry', 'Yeniden dene') }}</button>
    </p>
    <CaseThumbnail v-if="tab === 'history'" :case-id="item.id" detail />
    <ContinuousMonitor v-if="monitorView" :monitor="monitor" :view="monitorView" />
    <template v-if="selected">
      <div v-if="['performance','predict','report'].includes(tab)" class="hydro-actions">
        <label>{{ b('Model version', 'Model sürümü') }}
          <select :value="selected.version" :disabled="busy" @change="chooseVersion">
            <option v-for="run in runs" :key="run.version" :value="run.version">
              {{ run.kind === 'reference' ? b('Reference', 'Referans') : b('Trained', 'Eğitilmiş') }} · {{ run.version }}
            </option>
          </select>
        </label>
      </div>

      <template v-if="tab === 'history'">
        <dl class="hydro-meta">
          <div><dt>{{ b('Facility', 'Tesis') }}</dt><dd>{{ facility.facility.name }}</dd></div>
          <div><dt>{{ b('Equipment', 'Ekipman') }}</dt><dd>{{ props.equipment.name }}</dd></div>
          <div><dt>{{ b('Source case inventory', 'Kaynak vaka envanteri') }}</dt><dd>{{ copy.readiness }}</dd></div>
          <div><dt>{{ b('Evidence source', 'Kanıt kaynağı') }}</dt><dd>{{ datasetLabel(selected.dataset) }} · {{ evidenceText(selected.dataset.name) }}</dd></div>
        </dl>
        <p>{{ evidenceText(selected.dataset.limitations) }}</p>
        <p>{{ copy.gap }}</p>
        <h4>{{ b('Versions', 'Sürümler') }}</h4>
        <ul class="hydro-history">
          <li v-for="run in runs" :key="run.version">
            {{ run.kind === 'reference' ? b('Reference', 'Referans') : b('Trained', 'Eğitilmiş') }} · <code>{{ run.version }}</code>
            <time v-if="run.created_at" :datetime="run.created_at"> · {{ utc(run.created_at) }}</time>
          </li>
        </ul>
        <template v-if="detail.data.value?.history?.length">
          <h4>{{ b('Shadow history', 'Gölge izleme geçmişi') }}</h4>
          <ul class="hydro-history">
            <li v-for="transition in detail.data.value.history" :key="transition.generation">
              {{ operationLabel(transition.operation) }} · {{ transition.version || transition.prior_version }} · {{ utc(transition.changed_at) }}
            </li>
          </ul>
        </template>
        <div v-if="detail.data.value?.events_enabled" class="hydro-actions">
          <RouterLink class="button subtle" :to="routeToEvents">
            {{ b('Open shadow monitoring in Events', 'Events’te gölge izlemeyi aç') }} <ArrowRight :size="15" />
          </RouterLink>
        </div>
      </template>

      <template v-else-if="tab === 'train'">
        <p v-if="bundled"><strong>{{ algorithmLabel(bundled.algorithm) }}</strong> ·
          {{ dataset ? b('Uploaded replay', 'Yüklenen tekrar verisi') : datasetLabel(bundled.dataset) }}</p>
        <p>{{ bundled?.split.train
          ? b('Fit on the training groups, set the threshold on the calibration groups, and evaluate on separate held-out groups.', 'Modeli eğitim gruplarıyla kurun, eşiği kalibrasyon gruplarıyla belirleyin ve ayrı test gruplarıyla değerlendirin.')
          : b('Evaluate the fixed rules on held-out cases. These rules have no fitted parameters.', 'Sabit kuralları ayrılmış vakalarda değerlendirin. Kuralların uydurulmuş parametresi yoktur.') }}</p>
        <p v-if="!facility.can_manage">{{ b('Training requires a model manager.', 'Eğitim için model yönetim yetkisi gerekir.') }}</p>
        <template v-else>
          <DatasetUpload v-if="siteFeatures.length" v-model="dataset" :features="siteFeatures" :case-id="item.id"
            :disabled="busy" @validity="datasetValid = $event" @changed="error = ''" />
          <div class="hydro-actions"><button type="button" class="primary" :disabled="busy || !datasetValid" @click="train">
            {{ bundled?.split.train ? b('Train model', 'Modeli eğit') : b('Evaluate rules', 'Kuralları değerlendir') }}
          </button></div>
        </template>
        <p v-if="busy" role="status">{{ b('Evaluation in progress…', 'Değerlendirme sürüyor…') }}</p>
        <p v-else-if="newest" role="status">{{ b('Version saved', 'Sürüm kaydedildi') }} · <code>{{ newest.version }}</code></p>
      </template>

      <CasePerformance v-else-if="tab === 'performance'" :run="selected" />

      <template v-else-if="tab === 'predict'">
        <p>{{ b('Enter one observation window or load an example from the model dataset.', 'Bir gözlem penceresi girin veya model veri kümesinden örnek yükleyin.') }}</p>
        <form class="hydro-panel" @submit.prevent="predict">
          <FeatureInputs :run="selected" v-model="inputs" :disabled="busy" />
          <div class="hydro-actions"><button type="submit" class="primary" :disabled="busy">{{ b('Run prediction', 'Tahmini çalıştır') }}</button></div>
        </form>
        <p v-if="busy" role="status">{{ b('Scoring…', 'Skorlanıyor…') }}</p>
        <PredictionResult v-else-if="prediction" :result="prediction.result" :version="prediction.version" :first-out="item.id === 'C16'" />
      </template>

      <template v-else-if="tab === 'value'">
        <p>{{ copy.value }}</p>
        <h4>{{ b('Signals to check', 'Kontrol edilecek sinyaller') }}</h4>
        <p>{{ copy.signals }}</p>
        <p>{{ copy.gap }}</p>
      </template>

      <CaseReport v-else :item="item" :run="selected" :site="facility.facility" :equipment="props.equipment"
        :continuous="monitor.data.data.value" :manual="item.id === 'C16' ? prediction : undefined" />
    </template>
  </div>
</template>
