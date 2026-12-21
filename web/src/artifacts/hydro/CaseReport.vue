<script setup lang="ts">
import { computed } from 'vue'
import { utc } from '../../api'
import { t } from '../../i18n'
import { siteSpeech } from '../../reports/speech'
import CaseReportVoice from '../../santralpilot/CaseReportVoice.vue'
import { firstOutLines } from './first-out'
import { algorithmName, continuousResultLabel, latestTrip, type ContinuousCase } from './continuous-monitor'
import { algorithmLabel, b, caseText, datasetLabel, downloadText, evidenceText, metrics, number, partitionLabels, ratio, type Equipment, type Facility, type HydroCase, type Prediction, type Run } from './model'

const props = defineProps<{ item: HydroCase; run: Run; site: Facility; equipment: Equipment; continuous?: ContinuousCase | null; manual?: Prediction }>()
const title = computed(() => props.item.id + ' · ' + caseText(props.item).title)
const sections = computed(() => {
  const { item, run, site, equipment, continuous, manual } = props
  const copy = caseText(item)
  return [
    { heading: b('Scope and provenance', 'Kapsam ve veri kökeni'), lines: [
      site.name + ' (' + site.id + ') · ' + equipment.name + ' (' + equipment.id + ')',
      algorithmLabel(run.algorithm) + ' · ' + run.version,
      datasetLabel(run.dataset) + ' · ' + evidenceText(run.dataset.name),
      evidenceText(run.dataset.source),
      evidenceText(run.dataset.label),
      evidenceText(run.dataset.limitations),
      run.dataset.attribution,
      run.dataset.license,
      run.dataset.raw_sha256 && b('Raw SHA-256', 'Ham veri SHA-256') + ' ' + run.dataset.raw_sha256,
      run.dataset.evidence_sha256 && b('Evaluation SHA-256', 'Değerlendirme SHA-256') + ' ' + run.dataset.evidence_sha256,
      run.dataset.generator_version,
      run.dataset.derived_sha256 && b('Derived SHA-256', 'Türetilen veri SHA-256') + ' ' + run.dataset.derived_sha256,
    ] },
    { heading: b('Evaluation', 'Değerlendirme'), lines: [
      ...partitionLabels.map(([key, en, tr]) => b(en, tr) + ' · ' + run.split[key] + ' ' + b('samples', 'örnek') + ' · ' +
        run.split.group_counts[key] + ' ' + b('groups', 'grup') + ' · ' + run.split.positive_counts[key] + ' ' + b('positive', 'pozitif')),
      evidenceText(run.split.grouping),
      ...metrics(run).map(([label, value]) => label + ' · ' + value),
      run.eligible ? b('Technical test acceptance passed.', 'Teknik test kabulü karşılandı.') : b('Below technical test acceptance.', 'Teknik test kabulünün altında.'),
    ] },
    ...(continuous ? [continuousEvidence(continuous)] : []),
    ...(item.id === 'C16' && continuous ? [tripEvidence(continuous)] : []),
    ...(item.id === 'C16' && manual ? [{
      heading: b('Manual prediction evidence', 'Elle tahmin kanıtı'),
      lines: [b('Model version', 'Model sürümü') + ' · ' + manual.version, ...firstOutLines(manual.result)],
    }] : []),
    { heading: b('Use in plant operations', 'İşletmede kullanım'), lines: [copy.readiness, copy.summary, copy.signals, copy.value, copy.gap,
      b('Field validation and expert acceptance are pending. Economic impact has yet to be measured.', 'Saha doğrulaması ve uzman kabulü bekleniyor. Ekonomik etki henüz ölçülmedi.')] },
  ].map(section => ({ ...section, lines: section.lines.filter((line): line is string => Boolean(line)) }))
})
const voiceText = computed(() => {
  const { site, equipment, run } = props
  const score = run.metrics.f1 === null ? '' : t('F1 skoru {score}.', { score: ratio(run.metrics.f1) })
  return [
    t('C01 vaka raporu. {site}, {equipment}.', { site: site.name, equipment: equipment.name }),
    t('Model sürümü {version}.', { version: run.version }),
    datasetLabel(run.dataset) + '.',
    t('Ayrılmış test kümesinde {count} örnek var.', { count: number(run.split.test) }),
    score,
    t('Saha doğrulaması ve uzman kabulü bekleniyor.'),
  ].filter(Boolean).join(' ')
})
function continuousEvidence(snapshot: ContinuousCase) {
  const { model, latest } = snapshot
  const lines = [
    b('Source', 'Kaynak') + ' · ' + snapshot.source,
    b('Synthetic demo equipment and held-out synthetic test windows.', 'Sentetik demo ekipmanı ve ayrılmış sentetik test pencereleri.'),
  ]
  if (model) {
    lines.push(
      b('Model family', 'Model ailesi') + ' · ' + algorithmName(model.algorithm),
      b('Model version', 'Model sürümü') + ' · ' + model.version,
      ...partitionLabels.map(([key, en, tr]) => b(en, tr) + ' · ' + number(model.splits[key], 0) + ' ' + b('windows', 'pencere')),
      b('Held-out F1 score', 'Ayrılmış test F1 skoru') + ' · ' + ratio(model.metrics.f1),
      b('False positive rate on held-out tests', 'Ayrılmış test yanlış alarm oranı') + ' · ' + ratio(model.metrics.false_positive_rate),
      b('Technical acceptance on synthetic tests', 'Sentetik testlerde teknik kabul') + ' · ' + (model.eligible
        ? b('Meets the test criteria', 'Test ölçütlerini karşılıyor')
        : b('Below test criteria', 'Test ölçütlerinin altında')),
    )
    if (model.acceptance) lines.push(
      b('Minimum precision', 'Asgari kesinlik') + ' · ' + ratio(model.acceptance.minimum_precision),
      b('Minimum recall', 'Asgari duyarlılık') + ' · ' + ratio(model.acceptance.minimum_recall),
      b('Minimum windows per class', 'Sınıf başına asgari pencere') + ' · ' + number(model.acceptance.minimum_class_support, 0),
    )
  } else lines.push(b('Continuous model metadata is pending.', 'Sürekli model bilgileri bekleniyor.'))
  if (latest) {
    lines.push(
      b('Latest model window end', 'Son model penceresi bitişi') + ' · ' + utc(latest.window_end) + ' UTC',
      b('Latest model result', 'Son model sonucu') + ' · ' + continuousResultLabel(latest.result),
      b('Latest score', 'Son skor') + ' · ' + (latest.result.score === null ? '—' : number(latest.result.score)),
      b('Operating regime', 'Çalışma rejimi') + ' · ' + (latest.result.regime ?? '—'),
    )
  } else lines.push(b('No evaluated model window.', 'Değerlendirilmiş model penceresi yok.'))
  return { heading: b('Continuous model evidence', 'Sürekli model kanıtı'), lines }
}
function tripEvidence(snapshot: ContinuousCase) {
  const trip = latestTrip(snapshot)
  return {
    heading: b('Latest trip evidence', 'Son açma kanıtı'),
    lines: trip ? [
      b('Trip window end', 'Açma penceresi bitişi') + ' · ' + utc(trip.window_end) + ' UTC',
      b('Model version', 'Model sürümü') + ' · ' + trip.version,
      ...firstOutLines(trip.result),
    ] : [b('No recorded trip evidence in the current monitoring history.', 'Güncel izleme geçmişinde kayıtlı açma kanıtı yok.')],
  }
}
function download() {
  const content = [
    '# ' + title.value,
    ...sections.value.flatMap(({ heading, lines }) => ['', '## ' + heading, '', ...lines.map(line => '- ' + line)]),
    '',
  ].join('\n')
  downloadText('hydro-' + props.item.id + '-' + props.run.version + '.md', 'text/markdown', content)
}
</script>
<template>
  <div class="hydro-actions">
    <h4>{{ title }}</h4>
    <button type="button" @click="download">{{ b('Download report', 'Raporu indir') }} <span aria-hidden="true">↓</span></button>
  </div>
  <CaseReportVoice v-if="item.id === 'C01'" :key="JSON.stringify([site.id, equipment.id, run.version])"
    :text="voiceText" :turkish-audio="signal => siteSpeech(site.id, voiceText, signal)"/>
  <section v-for="{ heading, lines } in sections" :key="heading">
    <h4>{{ heading }}</h4>
    <ul class="hydro-history"><li v-for="line in lines" :key="line">{{ line }}</li></ul>
  </section>
</template>
