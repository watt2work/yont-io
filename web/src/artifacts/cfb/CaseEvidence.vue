<script setup lang="ts">
import { computed } from 'vue'
import { language } from '../../preferences'
import { copy } from '../case-library'
import Facts from './Facts.vue'
import { acceptanceFacts, caseSignalGroups, measure, metricFacts, modelFacts, numeric, qualityLabel, read, scoreFacts, signalRoleLabel, splitFacts, utc, windowFeatures } from './evidence'
import { cfbDashboard, cfbEventsLink, isStale, type CfbCase, type CfbScope, type CfbVerification } from './monitor'

const props = defineProps<{
  tab: 'history' | 'train' | 'performance' | 'predict' | 'report'
  scope: CfbScope
  caseId: string
  direct: boolean
  data?: CfbCase
  now: number
  loading: boolean
  error: string
  verification?: CfbVerification
  verifyBusy: boolean
  verifyError: string
}>()
const emit = defineEmits<{ retry: []; verify: [] }>()
const model = computed(() => props.data?.model)
const archive = computed(() => model.value?.kind === 'archive_check')
const windowLabel = computed(() => model.value ? copy(
  model.value.window.samples + ' samples per window, every ' + model.value.window.cadence_seconds + ' s.',
  'Pencere başına ' + model.value.window.samples + ' örnek, ' + model.value.window.cadence_seconds + ' saniye aralıkla.',
) : '')
const heading = computed(() => ({
  history: copy('Latest synthetic measurements', 'Son sentetik ölçümler'),
  train: copy('Synthetic model and test setup', 'Sentetik model ve sınama düzeni'),
  performance: copy('Independent synthetic test results', 'Bağımsız sentetik test sonuçları'),
  predict: copy('Latest synthetic model result', 'Son sentetik model sonucu'),
  report: read('modelEvidence'),
}[props.tab]))
const inputs = computed(() => props.data?.latest && model.value ? windowFeatures(props.data.latest, model.value) : [])
const signalGroups = computed(() => props.data ? caseSignalGroups(props.data) : [])
</script>

<template>
  <section class="cfb-evidence" :aria-label="heading">
    <h4>{{ heading }}</h4>
    <p v-if="error" class="notice error" role="alert">
      {{ copy('Synthetic evidence could not be refreshed.', 'Sentetik kanıt güncellenemedi.') }}
      <button type="button" @click="emit('retry')">{{ copy('Retry', 'Yeniden dene') }}</button>
    </p>
    <p v-if="loading && !data" role="status">{{ copy('Loading synthetic evidence…', 'Sentetik kanıt yükleniyor…') }}</p>
    <template v-if="data">
      <template v-if="tab === 'history'">
        <p v-if="!data.signals.length">{{ read('noReadings') }}</p>
        <ul v-else class="cfb-signals">
          <li v-for="signal in data.signals" :key="signal.tag">
            <strong>{{ signal[language] }}</strong>
            <p class="cfb-signal-meta">
              <span><code>{{ signal.tag }}</code><span v-if="signal.sensor_id && signal.sensor_id !== signal.tag"> · {{ signal.sensor_id }}</span></span>
              <span v-if="signalRoleLabel(signal.role)" class="cfb-signal-role">{{ signalRoleLabel(signal.role) }}</span>
            </p>
            <Facts :items="[
              { label: read('measurement'), value: measure(signal) },
              { label: read('quality'), value: qualityLabel(signal.quality) },
              { label: read('observed'), value: utc(signal.observed_at) },
              { label: read('source'), value: signal.source },
            ]" />
            <p v-if="!signal.observed_at" class="cfb-muted">{{ read('noReadings') }}</p>
            <p v-else-if="isStale(signal.observed_at, data.cadence_seconds, now)" class="cfb-muted">
              {{ copy('Measurement is stale.', 'Ölçüm güncel değil.') }}
            </p>
          </li>
        </ul>
        <details v-if="signalGroups.length" class="cfb-signal-groups">
          <summary>{{ read('signalGroups') }}</summary>
          <ul>
            <li v-for="group in signalGroups" :key="group.label">
              <strong>{{ group.label }}</strong>
              <ul>
                <li v-for="entry in group.tags" :key="entry.tag">
                  <code>{{ entry.tag }}</code><span v-if="entry.role"> · {{ entry.role }}</span>
                </li>
              </ul>
            </li>
          </ul>
        </details>
      </template>
      <template v-else-if="tab === 'train'">
        <p v-if="!model">{{ read('noModel') }}</p>
        <template v-else>
          <p v-if="archive">{{ copy('Fixed archive checks use the independent test partition.', 'Sabit arşiv kuralları bağımsız test bölümünde sınanır.') }}</p>
          <p v-else>{{ copy('Training fits regimes on normal synthetic episodes. Calibration sets the threshold. Independent episodes measure detection performance.', 'Normal sentetik bölümlerle rejimler öğrenilir. Eşik kalibrasyonda belirlenir. Algılama başarımı bağımsız bölümlerde ölçülür.') }}</p>
          <Facts :items="modelFacts(model)" />
          <p>{{ windowLabel }}</p>
          <ul v-if="model.features.length" class="cfb-features" :aria-label="copy('Model inputs', 'Model girdileri')">
            <li v-for="feature in model.features" :key="feature.key">{{ feature[language] || feature.key }}<span v-if="feature.unit"> · {{ feature.unit }}</span></li>
          </ul>
          <button v-if="direct && scope.canVerify" type="button" :disabled="verifyBusy" @click="emit('verify')">
            {{ verifyBusy ? copy('Checking…', 'Sınanıyor…') : archive ? copy('Recheck rule', 'Kuralı yeniden test et') : copy('Retrain and test', 'Yeniden eğit ve test et') }}
          </button>
          <p v-if="verifyError" class="notice error" role="alert">{{ verifyError }}</p>
          <template v-if="verification">
            <p role="status">{{ verification.matched ? copy('Rebuild matched the active version.', 'Yeniden sınama etkin sürümle eşleşti.') : copy('Rebuild differs from the active version.', 'Yeniden sınama etkin sürümden farklı sonuç verdi.') }}</p>
            <p><code>{{ verification.version }}</code> · {{ utc(verification.verified_at) }}</p>
            <Facts :items="[...splitFacts(verification.splits), ...metricFacts(verification.metrics)]" />
          </template>
        </template>
      </template>
      <template v-else-if="tab === 'performance'">
        <p v-if="!model">{{ read('noModel') }}</p>
        <template v-else>
          <Facts :items="metricFacts(model.metrics)" />
          <Facts v-if="model.acceptance" :items="acceptanceFacts(model)" />
          <p v-if="archive">{{ copy('Archive checks use fixed criteria without fitted clusters.', 'Arşiv kuralları sabit ölçütlerle değerlendirilir.') }}</p>
          <template v-else-if="model.clusters.length">
            <h5>{{ copy('Learned regimes', 'Öğrenilen rejimler') }}</h5>
            <ul class="cfb-list">
              <li v-for="cluster in model.clusters" :key="cluster.id">
                <strong>{{ cluster.id }}</strong>
                <Facts :items="[
                  { label: read('train'), value: numeric(cluster.count) },
                  { label: read('calibration'), value: numeric(cluster.calibration_count) },
                  { label: read('threshold'), value: numeric(cluster.threshold) },
                ]" />
              </li>
            </ul>
          </template>
          <p>{{ read('boundary') }}</p>
        </template>
      </template>
      <template v-else-if="tab === 'predict'">
        <p v-if="!data.latest" role="status">{{ read('waiting') }}</p>
        <Facts v-else :items="scoreFacts(data.latest, data.cadence_seconds, now)" />
        <template v-if="inputs.length">
          <h5>{{ copy('Model inputs in this window', 'Bu penceredeki model girdileri') }}</h5>
          <Facts :items="inputs" />
        </template>
        <RouterLink class="button subtle" :to="cfbEventsLink(scope, caseId)">{{ copy('Open CFB model events', 'CFB model olaylarını aç') }}</RouterLink>
      </template>
      <template v-else>
        <p v-if="!model">{{ read('noModel') }}</p>
        <Facts v-else :items="modelFacts(model)" />
        <p v-if="!data.latest">{{ read('waiting') }}</p>
        <Facts v-else :items="scoreFacts(data.latest, data.cadence_seconds, now)" />
      </template>
    </template>
    <a v-if="scope.grafana && ['performance', 'predict'].includes(tab)" class="button subtle" :href="cfbDashboard">
      {{ copy('Open Grafana dashboard', 'Grafana panosunu aç') }}
    </a>
  </section>
</template>

<style scoped>
.cfb-evidence { border-block-start: 1px solid var(--line); margin-block: 16px; padding-block-start: 11px; }
.cfb-evidence h4 { margin: 0 0 6px; font-size: var(--text-base); }
.cfb-evidence h5 { margin: 8px 0; font-size: var(--text-sm); }
.cfb-evidence p { margin-block: 6px; }
.cfb-evidence .button { margin-inline-end: 8px; margin-block: 6px 0; }
.cfb-signals, .cfb-list, .cfb-features { list-style: none; padding: 0; margin: 8px 0; }
.cfb-signals { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,270px),1fr)); gap: 8px; }
.cfb-signals > li, .cfb-list > li { border: 1px solid var(--line); border-radius: 6px; padding: 9px; min-width: 0; }
.cfb-signals .cfb-facts { grid-template-columns: repeat(auto-fit,minmax(min(100%,105px),1fr)); }
.cfb-signal-meta { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 8px; }
.cfb-signal-role { font-size: var(--text-sm); color: var(--muted); }
.cfb-signal-groups { margin-block: 10px; font-size: var(--text-sm); }
.cfb-signal-groups summary { cursor: pointer; }
.cfb-signal-groups ul { padding-inline-start: 18px; margin-block: 4px; }
.cfb-signal-groups li { margin-block: 3px; }
.cfb-list, .cfb-features { display: flex; flex-wrap: wrap; gap: 8px; }
.cfb-list > li { flex: 1 1 215px; }
.cfb-features > li { border: 1px solid var(--line); border-radius: 5px; padding: 3px 6px; font-size: var(--text-sm); }
.cfb-muted { color: var(--muted); font-size: var(--text-sm); }
</style>
