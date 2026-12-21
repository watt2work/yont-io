<script setup lang="ts">
import { computed, useId } from 'vue'
import { ExternalLink } from 'lucide-vue-next'
import { utc } from '../../api'
import { language } from '../../preferences'
import { t } from '../../i18n'
import { sourceLabel } from '../../navigation'
import FirstOutEvidence from './FirstOutEvidence.vue'
import { b, featureName, number, partitionLabels, ratio, reasonLabel } from './model'
import { algorithmName, continuousResultLabel, latestTrip, type useContinuousMonitor } from './continuous-monitor'

const props = defineProps<{
  monitor: ReturnType<typeof useContinuousMonitor>
  view: 'signals' | 'train' | 'performance' | 'predict' | 'events'
}>()
const heading = useId()
const { data, events, grafana, now, visible, refresh, canVerify, verify, verification, verifyModel } = props.monitor
const snapshot = computed(() => data.data.value)
const model = computed(() => snapshot.value?.model)
const latest = computed(() => snapshot.value?.latest)
const firstOut = computed(() => snapshot.value?.case_id === 'C16')
const trip = computed(() => firstOut.value && snapshot.value ? latestTrip(snapshot.value) : null)
const observations = computed(() => events.data.value?.items ?? [])
const isRule = computed(() => model.value && model.value.algorithm !== 'regime-kmeans-robust-distance')
const latestSignal = computed(() => {
  let latestTime = -Infinity
  let latestAt: string | null = null
  for (const signal of snapshot.value?.signals ?? []) {
    if (signal.value === null || !signal.observed_at) continue
    const time = Date.parse(signal.observed_at)
    if (time > latestTime) {
      latestTime = time
      latestAt = signal.observed_at
    }
  }
  return latestAt
})
const freshnessRows = computed(() => [
  {
    key: 'raw',
    label: b('Raw channel freshness', 'Ham kanal tazeliği'),
    event: b('Latest usable channel reading', 'Son kullanılabilir kanal ölçümü'),
    empty: b('No usable channel reading', 'Kullanılabilir kanal ölçümü yok'),
    at: latestSignal.value,
  },
  {
    key: 'window',
    label: b('Model window freshness', 'Model penceresi tazeliği'),
    event: b('Model window end', 'Model penceresi bitişi'),
    empty: b('No evaluated model window', 'Değerlendirilmiş model penceresi yok'),
    at: latest.value?.window_end ?? null,
  },
].map(row => {
  const time = row.at ? Date.parse(row.at) : NaN
  if (!Number.isFinite(time)) return { ...row, at: null, age: row.empty }
  const seconds = Math.floor(Math.max(0, now.value - time) / 1000)
  const cadence = snapshot.value?.cadence_seconds ?? 15
  const age = seconds > Math.max(cadence * 4, 30)
    ? b('Stale · ' + number(seconds, 0) + ' s old', 'Gecikmiş · ' + number(seconds, 0) + ' sn önce')
    : b('Current · ' + number(seconds, 0) + ' s old', 'Güncel · ' + number(seconds, 0) + ' sn önce')
  return { ...row, age }
}))
const metrics = computed((): [string, string][] => {
  const score = model.value?.metrics
  if (!score) return []
  const entries: [string, string][] = [
    [b('Precision', 'Kesinlik'), ratio(score.precision)],
    [b('Recall', 'Duyarlılık'), ratio(score.recall)],
    [b('F1 score', 'F1 skoru'), ratio(score.f1)],
    [b('False positive rate', 'Yanlış pozitif oranı'), ratio(score.false_positive_rate)],
    [b('Positive windows', 'Pozitif pencere'), number(score.positive_support, 0)],
    [b('Negative windows', 'Negatif pencere'), number(score.negative_support, 0)],
    [b('True positives', 'Doğru pozitif'), number(score.confusion.tp, 0)],
    [b('False positives', 'Yanlış pozitif'), number(score.confusion.fp, 0)],
    [b('True negatives', 'Doğru negatif'), number(score.confusion.tn, 0)],
    [b('False negatives', 'Yanlış negatif'), number(score.confusion.fn, 0)],
  ]
  if (score.silhouette !== null && score.silhouette !== undefined) entries.push([b('Silhouette score', 'Silüet skoru'), number(score.silhouette)])
  return entries
})
function reading(value: number | null | undefined) {
  return typeof value === 'number' && Number.isFinite(value) ? number(value) : '—'
}
</script>

<template>
  <section v-if="visible" class="hydro-monitor" :aria-labelledby="heading">
    <header>
      <div>
        <component :is="view === 'events' ? 'h3' : 'h4'" :id="heading">{{ b('Continuous synthetic monitoring', 'Sürekli sentetik izleme') }}</component>
        <p class="muted">{{ b('Synthetic demo telemetry', 'Sentetik demo telemetrisi') }}</p>
      </div>
      <div class="hydro-actions">
        <a v-if="grafana" class="button subtle" :href="grafana" target="_blank" rel="noopener">
          {{ b('Open Grafana', 'Grafana’yı aç') }} <ExternalLink :size="14" aria-hidden="true" />
        </a>
        <button type="button" class="subtle" :disabled="data.loading.value || events.loading.value" @click="refresh">
          {{ b('Refresh monitoring', 'İzlemeyi yenile') }}
        </button>
      </div>
    </header>

    <p v-if="data.error.value || events.error.value" role="alert" class="notice error">{{ t(data.error.value || events.error.value) }}</p>
    <p v-if="data.loading.value && !snapshot" role="status">{{ b('Loading synthetic measurements…', 'Sentetik ölçümler yükleniyor…') }}</p>
    <template v-if="snapshot">
      <dl v-if="view === 'signals' || view === 'predict' || view === 'events'" class="hydro-monitor-state">
        <div v-for="row in freshnessRows" :key="row.key" role="group" :aria-label="row.label">
          <dt>{{ row.label }}</dt>
          <dd>
            <strong :class="{ muted: !row.at }">{{ row.age }}</strong>
            <span v-if="row.at">
              <span class="muted">{{ row.event }}</span> <time :datetime="row.at">{{ utc(row.at) }} UTC</time>
            </span>
          </dd>
        </div>
      </dl>

      <template v-if="view === 'signals'">
        <p v-if="!snapshot.signals.length">{{ b('No signal definitions are available for this case.', 'Bu vaka için sinyal tanımı bulunmuyor.') }}</p>
        <dl v-else class="hydro-indicators" :aria-label="b('Continuous signal readings', 'Sürekli sinyal ölçümleri')">
          <div v-for="indicator in snapshot.signals" :key="indicator.tag">
            <dt>{{ indicator[language] }}<br /><code :title="indicator.tag">{{ indicator.tag }}</code> · {{ indicator.sensor_id }}</dt>
            <dd>
              <strong v-if="indicator.value !== null">{{ reading(indicator.value) }} {{ indicator.unit }}</strong>
              <span v-else class="muted">{{ b('No usable reading', 'Kullanılabilir ölçüm yok') }}</span>
              <time v-if="indicator.observed_at" :datetime="indicator.observed_at">{{ utc(indicator.observed_at) }} UTC</time>
              <span class="muted" :title="indicator.source">{{ indicator.source === 'synthetic-hydro-extension'
                ? b('Synthetic extension', 'Sentetik ek kanallar') : sourceLabel(indicator.source) }}</span>
            </dd>
          </div>
        </dl>
      </template>

      <template v-if="view === 'train' || view === 'performance'">
        <p v-if="!model">{{ b('Continuous model metadata is pending.', 'Sürekli model bilgileri bekleniyor.') }}</p>
        <template v-else>
          <dl class="hydro-meta">
            <div><dt>{{ b('Continuous model', 'Sürekli model') }}</dt><dd>{{ algorithmName(model.algorithm) }}</dd></div>
            <div><dt>{{ b('Version', 'Sürüm') }}</dt><dd><code>{{ model.version }}</code></dd></div>
            <div v-if="model.created_at"><dt>{{ b('Model prepared', 'Modelin hazırlanma zamanı') }}</dt><dd><time :datetime="model.created_at">{{ utc(model.created_at) }} UTC</time></dd></div>
            <div><dt>{{ b('Input window', 'Girdi penceresi') }}</dt><dd>{{ number(model.window.samples, 0) }} {{ b('samples', 'örnek') }} · {{ number(model.window.cadence_seconds, 0) }} {{ b('s cadence', 'sn ölçüm aralığı') }}</dd></div>
          </dl>
          <p v-if="view === 'train'">{{ isRule
            ? b('This case applies fixed rules to the continuous stream. It has no fitted model or operating clusters.', 'Bu vaka sürekli akışa sabit kurallar uygular. Eğitilmiş model veya çalışma rejimi kümesi bulunmaz.')
            : b('Normal operating windows fit the clusters and anomaly model without fault labels. Separate calibration windows set thresholds. Held-out synthetic test labels measure detection quality.', 'Normal çalışma pencereleri, arıza etiketi kullanmadan kümeleri ve anomali modelini oluşturur. Ayrı kalibrasyon pencereleri eşikleri belirler. Algılama başarımı ayrılmış sentetik test etiketleriyle ölçülür.') }}</p>
          <template v-if="view === 'train' && canVerify">
            <div class="hydro-actions">
              <button type="button" class="subtle" :disabled="verify.busy.value" @click="verifyModel">
                {{ isRule ? b('Retest rule', 'Kuralı yeniden test et') : b('Retrain and test', 'Yeniden eğit ve test et') }}
              </button>
            </div>
            <p>{{ b('Reproduce the synthetic evaluation and compare its version with the monitored version.',
              'Sentetik değerlendirmeyi yeniden üretin ve sürümünü izlenen sürümle doğrulayın.') }}</p>
            <p v-if="verify.busy.value" role="status">{{ b('Reproducing the evaluation…', 'Değerlendirme yeniden üretiliyor…') }}</p>
            <p v-else-if="verify.error.value" role="alert" class="notice error">{{ t(verify.error.value) }}</p>
            <div v-else-if="verification" class="hydro-result" role="status">
              <strong>{{ verification.matched
                ? b('Reproduced version matches the monitored version', 'Yeniden üretilen sürüm izlenen sürümle eşleşiyor')
                : b('Reproduced version differs from the monitored version', 'Yeniden üretilen sürüm izlenen sürümden farklı') }}</strong>
              <p>{{ b('Monitored version', 'İzlenen sürüm') }} <code>{{ verification.version }}</code>
                · <time :datetime="verification.verified_at">{{ utc(verification.verified_at) }} UTC</time></p>
              <p v-for="[key, en, tr] in partitionLabels" :key="key">
                {{ b(en, tr) }} · {{ number(verification.splits[key], 0) }} {{ b('windows', 'pencere') }}
              </p>
              <p>{{ b('F1 score', 'F1 skoru') }} {{ ratio(verification.metrics.f1) }}
                · {{ b('False positive rate', 'Yanlış alarm oranı') }} {{ ratio(verification.metrics.false_positive_rate) }}</p>
            </div>
          </template>
          <div class="hydro-actions" v-if="view === 'train' && model.features.length">
            <details>
              <summary>{{ b('Model input features', 'Model girdi özellikleri') }}</summary>
              <ul class="hydro-history">
                <li v-for="feature in model.features" :key="feature.key">{{ featureName(feature.key) }}<template v-if="feature.unit"> · {{ feature.unit }}</template></li>
              </ul>
            </details>
          </div>
          <div class="table-wrap" tabindex="0" :aria-label="b('Continuous model data split', 'Sürekli model veri bölümleri')">
            <table>
              <thead><tr><th scope="col">{{ b('Partition', 'Bölüm') }}</th><th scope="col">{{ b('Windows', 'Pencere') }}</th><th scope="col">{{ b('Groups', 'Grup') }}</th>
                <th v-if="model.splits.positive_counts" scope="col">{{ b('Positive windows', 'Pozitif pencere') }}</th></tr></thead>
              <tbody>
                <tr v-for="[key, en, tr] in partitionLabels" :key="key">
                  <th scope="row">{{ b(en, tr) }}</th><td>{{ model.splits[key] }}</td><td>{{ model.splits.group_counts[key] }}</td>
                  <td v-if="model.splits.positive_counts">{{ model.splits.positive_counts[key] }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <details v-if="view === 'train' && model.regimes.length">
            <summary>{{ b('Learned operating regimes', 'Öğrenilen çalışma rejimleri') }} ({{ model.regimes.length }})</summary>
            <ul class="hydro-history">
              <li v-for="regime in model.regimes" :key="regime.id">
                {{ regime.id }} · {{ b('Training windows', 'Eğitim pencereleri') }} {{ regime.count }}
                · {{ b('Threshold', 'Eşik') }} {{ reading(regime.threshold) }}
                <ul>
                  <li v-for="(value, key) in regime.center" :key="key">{{ featureName(String(key)) }} · {{ reading(value) }}</li>
                </ul>
              </li>
            </ul>
          </details>
          <template v-if="view === 'performance'">
            <h4>{{ b('Continuous model held-out metrics', 'Sürekli model ayrılmış test ölçümleri') }}</h4>
            <dl v-if="metrics.length" class="hydro-meta">
              <div v-for="[label, value] in metrics" :key="label"><dt>{{ label }}</dt><dd>{{ value }}</dd></div>
            </dl>
            <p>{{ b('Acceptance in synthetic tests', 'Sentetik test kabulü') }} · <strong>{{ model.eligible
              ? b('Meets the test criteria', 'Test ölçütlerini karşılıyor')
              : b('Below test criteria', 'Test ölçütlerinin altında') }}</strong></p>
            <p v-if="model.acceptance">
              {{ b('Minimum precision', 'Asgari kesinlik') }} {{ ratio(model.acceptance.minimum_precision) }}
              · {{ b('Minimum recall', 'Asgari duyarlılık') }} {{ ratio(model.acceptance.minimum_recall) }}
              · {{ b('Minimum windows per class', 'Sınıf başına asgari pencere') }} {{ model.acceptance.minimum_class_support }}
            </p>
          </template>
        </template>
      </template>

      <template v-if="view === 'predict' || view === 'events'">
        <h4>{{ b('Latest continuous prediction', 'Son sürekli tahmin') }}</h4>
        <p v-if="!latest">{{ b('Insufficient data for a model window.', 'Model penceresi için veri yetersiz.') }}</p>
        <div v-else class="hydro-result">
          <strong>{{ continuousResultLabel(latest.result) }}</strong>
          <dl class="hydro-meta">
            <div><dt>{{ b('Score', 'Skor') }}</dt><dd>{{ reading(latest.result.score) }}</dd></div>
            <div><dt>{{ b('Regime', 'Çalışma rejimi') }}</dt><dd>{{ latest.result.regime ?? '—' }}</dd></div>
            <div v-if="latest.result.threshold !== null"><dt>{{ b('Threshold', 'Eşik') }}</dt><dd>{{ reading(latest.result.threshold) }}</dd></div>
            <div><dt>{{ b('Evaluated at', 'Değerlendirme zamanı') }}</dt><dd><time :datetime="latest.evaluated_at">{{ utc(latest.evaluated_at) }} UTC</time></dd></div>
            <div><dt>{{ b('Version', 'Sürüm') }}</dt><dd><code>{{ latest.version }}</code></dd></div>
          </dl>
          <ul v-if="latest.result.reasons?.length && (!trip || trip.window_end !== latest.window_end)" class="hydro-history">
            <li v-for="reason in latest.result.reasons" :key="reason">{{ reasonLabel(reason) }}</li>
          </ul>
          <details v-if="latest.result.features && model?.features.length">
            <summary>{{ b('Features from this window', 'Bu pencereden hesaplanan girdiler') }}</summary>
            <dl class="hydro-meta">
              <div v-for="feature in model.features" :key="feature.key">
                <dt>{{ featureName(feature.key) }}</dt>
                <dd>{{ reading(latest.result.features[feature.key]) }} {{ feature.unit }}</dd>
              </div>
            </dl>
          </details>
        </div>
        <FirstOutEvidence v-if="trip" :title="b('Latest trip evidence', 'Son açma kanıtı')" :result="trip.result"
          :version="trip.version" :window-end="trip.window_end" />
        <p v-else-if="firstOut">{{ b('No recorded trip evidence in the current monitoring history.',
          'Güncel izleme geçmişinde kayıtlı açma kanıtı yok.') }}</p>
      </template>

      <template v-if="view === 'events'">
        <h4>{{ b('Synthetic anomaly events', 'Sentetik anomali olayları') }}</h4>
        <p>{{ b('Advisory detections from the continuous synthetic model.', 'Sürekli sentetik modelin danışma niteliğindeki tespitleri.') }}</p>
        <dl v-if="snapshot.indicators.observations" class="hydro-meta">
          <div><dt>{{ b('Recent scored windows', 'Son skorlanan pencereler') }}</dt><dd>{{ snapshot.indicators.scored }}</dd></div>
          <div><dt>{{ b('Recent anomaly windows', 'Son anomali pencereleri') }}</dt><dd>{{ snapshot.indicators.anomalies }}</dd></div>
          <div><dt>{{ b('Insufficient windows', 'Yetersiz pencereler') }}</dt><dd>{{ snapshot.indicators.insufficient }}</dd></div>
        </dl>
        <p v-if="events.loading.value && !events.data.value">{{ b('Loading synthetic events…', 'Sentetik olaylar yükleniyor…') }}</p>
        <p v-else-if="!observations.length && !events.error.value">{{ b('No synthetic anomalies recorded for this case and equipment.', 'Bu vaka ve ekipman için sentetik anomali kaydı yok.') }}</p>
        <div v-else-if="observations.length" class="table-wrap" tabindex="0" :aria-label="b('Synthetic event records', 'Sentetik olay kayıtları')">
          <table :aria-label="b('Synthetic anomaly events', 'Sentetik anomali olayları')">
            <thead><tr>
              <th scope="col">{{ b('Window end', 'Pencere bitişi') }}</th>
              <th scope="col">{{ b('Score', 'Skor') }}</th>
              <th scope="col">{{ b('Regime', 'Çalışma rejimi') }}</th>
              <th scope="col">{{ b('Model version', 'Model sürümü') }}</th>
            </tr></thead>
            <tbody>
              <tr v-for="event in observations" :key="event.version + ':' + event.window_end">
                <td><time :datetime="event.window_end">{{ utc(event.window_end) }} UTC</time></td>
                <td>{{ reading(event.result.score) }}</td>
                <td>{{ event.result.regime ?? '—' }}</td>
                <td><code>{{ event.version }}</code></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </template>
  </section>
</template>
