import { language, type Language } from '../../preferences'
import type { CfbCase, CfbMetrics, CfbModel, CfbScore, CfbSignal, CfbSplit } from './monitor'
import { isStale } from './monitor'

type Localized = Record<Language, string>
export const labels = {
  scope: { en: 'Synthetic equipment', tr: 'Sentetik ekipman' },
  boundary: {
    en: 'The simulator supplies this evidence for advisory use and test evaluation.',
    tr: 'Bu kanıt, danışma ve sınama amacıyla simülatörden alınır.',
  },
  family: { en: 'Model family', tr: 'Model ailesi' },
  version: { en: 'Version', tr: 'Sürüm' },
  source: { en: 'Source', tr: 'Kaynak' },
  dataset: { en: 'Test dataset', tr: 'Test veri kümesi' },
  datasetVersion: { en: 'Dataset version', tr: 'Veri kümesi sürümü' },
  acceptance: { en: 'Synthetic evaluation criteria', tr: 'Sentetik değerlendirme ölçütleri' },
  accepted: { en: 'Criteria met', tr: 'Ölçütleri karşılıyor' },
  belowCriteria: { en: 'Below criteria', tr: 'Ölçütlerin altında' },
  minimumPrecision: { en: 'Minimum precision', tr: 'En düşük kesinlik' },
  minimumRecall: { en: 'Minimum recall across all positives', tr: 'Tüm pozitiflerde en düşük duyarlılık' },
  minimumSupport: { en: 'Minimum test windows per class', tr: 'Sınıf başına en az test penceresi' },
  modelEvidence: { en: 'Synthetic model evidence', tr: 'Sentetik model kanıtı' },
  window: { en: 'Model window end (UTC)', tr: 'Model pencere sonu (UTC)' },
  windowStart: { en: 'Model window start (UTC)', tr: 'Model pencere başı (UTC)' },
  evaluated: { en: 'Evaluated at (UTC)', tr: 'Değerlendirme zamanı (UTC)' },
  observed: { en: 'Measurement time (UTC)', tr: 'Ölçüm zamanı (UTC)' },
  digest: { en: 'Input digest (SHA-256)', tr: 'Girdi özeti (SHA-256)' },
  dataDigest: { en: 'Dataset digest (SHA-256)', tr: 'Veri kümesi özeti (SHA-256)' },
  splitDigest: { en: 'Split digest (SHA-256)', tr: 'Bölümleme özeti (SHA-256)' },
  train: { en: 'Train windows', tr: 'Eğitim pencereleri' },
  calibration: { en: 'Calibration windows', tr: 'Kalibrasyon pencereleri' },
  test: { en: 'Independent test windows', tr: 'Bağımsız test pencereleri' },
  groups: { en: 'Episode counts (train / calibration / test)', tr: 'Bölüm adetleri (eğitim / kalibrasyon / test)' },
  classes: { en: 'Positive windows (train / calibration / test)', tr: 'Pozitif pencereler (eğitim / kalibrasyon / test)' },
  f1: { en: 'Test F1', tr: 'Test F1' },
  precision: { en: 'Precision', tr: 'Kesinlik' },
  recall: { en: 'Recall on evaluated windows', tr: 'Değerlendirilen pencerelerde duyarlılık' },
  recallAll: { en: 'Recall on all positive test windows', tr: 'Tüm pozitif test pencerelerinde duyarlılık' },
  fpr: { en: 'False-positive rate', tr: 'Yanlış alarm oranı' },
  silhouette: { en: 'Silhouette', tr: 'Silüet puanı' },
  positives: { en: 'Positive test windows', tr: 'Pozitif test pencereleri' },
  negatives: { en: 'Negative test windows', tr: 'Negatif test pencereleri' },
  counts: { en: 'TP / TN / FP / FN (scored windows)', tr: 'DP / DN / YP / YN (skorlanan pencereler)' },
  statusCounts: { en: 'Evaluated / insufficient / not applicable', tr: 'Değerlendirildi / yetersiz / uygulanamaz' },
  coverage: { en: 'Test coverage', tr: 'Test kapsamı' },
  score: { en: 'Score', tr: 'Skor' },
  regime: { en: 'Regime', tr: 'Rejim' },
  threshold: { en: 'Threshold', tr: 'Eşik' },
  quality: { en: 'Quality', tr: 'Kalite' },
  measurement: { en: 'Measurement', tr: 'Ölçüm' },
  scoreInput: { en: 'Scoring input', tr: 'Skor girdisi' },
  supportingMeasurement: { en: 'Supporting measurement', tr: 'Destekleyici ölçüm' },
  signalGroups: { en: 'Signal groups from the case', tr: 'Vakada belirtilen sinyal grupları' },
  decision: { en: 'Assessment', tr: 'Değerlendirme' },
  flowmeter: { en: 'Flowmeter assessment', tr: 'Debimetre değerlendirmesi' },
  clipping: { en: 'Flowmeter clipping', tr: 'Debimetre ölçüm kırpılması' },
  efficiency: { en: 'Pump efficiency assessment', tr: 'Pompa verimi değerlendirmesi' },
  efficiencyUnavailable: { en: 'Insufficient data to assess pump efficiency', tr: 'Pompa verimini değerlendirmek için veri yetersiz' },
  freshness: { en: 'Model freshness', tr: 'Model veri tazeliği' },
  stale: { en: 'Stale model window', tr: 'Model penceresi güncel değil' },
  fresh: { en: 'Current model window', tr: 'Model penceresi güncel' },
  waiting: { en: 'Waiting for the first model window.', tr: 'İlk model penceresi bekleniyor.' },
  alarm: { en: 'Synthetic advisory', tr: 'Sentetik inceleme bildirimi' },
  normal: { en: 'Within criteria', tr: 'Ölçütler içinde' },
  insufficient: { en: 'Insufficient data', tr: 'Yetersiz veri' },
  notApplicable: { en: 'Not applicable to this window', tr: 'Bu pencereye uygulanamaz' },
  anomalyModel: { en: 'K-means regimes with robust anomaly distance', tr: 'K-ortalamalar rejimleri ve dayanıklı anomali uzaklığı' },
  archiveRule: { en: 'Deterministic archive check', tr: 'Deterministik arşiv kuralı' },
  noReadings: { en: 'Waiting for measurements.', tr: 'Ölçümler bekleniyor.' },
  noEvent: { en: 'No event recorded', tr: 'Olay kaydı yok' },
  noObservation: { en: 'No source sample', tr: 'Kaynak örneği yok' },
  noModel: { en: 'Waiting for the published synthetic model or rule.', tr: 'Yayımlanmış sentetik model veya kural bekleniyor.' },
  reason: { en: 'Reasons', tr: 'Gerekçeler' },
} satisfies Record<string, Localized>

const reasonLabels: Record<string, Localized> = {
  above_regime_threshold: { en: 'Score exceeded the regime threshold', tr: 'Skor rejim eşiğini aştı' },
  window_samples_missing: { en: 'Window samples are missing', tr: 'Pencere örnekleri eksik' },
  window_cadence_gap: { en: 'Gap in the sampling interval', tr: 'Örnek aralığında boşluk var' },
  synthetic_episode_boundary: { en: 'Window crosses a synthetic episode boundary', tr: 'Pencere sentetik senaryo sınırını aşıyor' },
  required_channel_missing: { en: 'A required channel is missing', tr: 'Gerekli bir kanal eksik' },
  invalid_archive_state: { en: 'Archive state is invalid', tr: 'Arşiv durumu geçersiz' },
  unit_stopped_or_transition: { en: 'Unit stopped or transitioning', tr: 'Ünite durdu veya geçiş durumunda' },
  outside_steady_load_envelope: { en: 'Outside steady-load conditions', tr: 'Kararlı yük koşullarının dışında' },
  fgd_motor_not_under_load: { en: 'Flue gas desulfurization motor is not under load', tr: 'Baca gazı kükürt giderme motoru yükte değil' },
  outside_dry_cooling_louver_envelope: { en: 'Outside dry-cooling louver conditions', tr: 'Kuru soğutma panjuru koşullarının dışında' },
  invalid_cooling_process_context: { en: 'Invalid cooling process conditions', tr: 'Soğutma prosesi koşulları geçersiz' },
  invalid_feed_measurement_boundary: { en: 'Invalid feedwater measurement boundary', tr: 'Besleme suyu ölçüm sınırı geçersiz' },
  feed_flowmeter_range_reached: { en: 'Feedwater flowmeter reached its range limit', tr: 'Besleme suyu debimetresi ölçüm sınırına ulaştı' },
  invalid_pump_efficiency_range: { en: 'Pump efficiency outside its valid range', tr: 'Pompa verimi geçerli aralığın dışında' },
  invalid_fgd_process_context: { en: 'Invalid flue gas desulfurization conditions', tr: 'Baca gazı kükürt giderme koşulları geçersiz' },
  invalid_archive_counter: { en: 'Archive counter is invalid', tr: 'Arşiv sayacı geçersiz' },
  rapid_archive_transitions: { en: 'Rapid archive state transitions', tr: 'Arşiv durumları hızla değişiyor' },
  bearing_ends_diverge: { en: 'Bearing-end readings diverge', tr: 'Yatak uçlarındaki ölçümler ayrışıyor' },
  no_pump_trip_record: { en: 'No pump trip record in this window', tr: 'Bu pencerede pompa açma kaydı yok' },
  instrument_deviation_candidate: { en: 'Possible instrument deviation', tr: 'Olası ölçüm cihazı sapması' },
  archive_context_unavailable: { en: 'Archive context is unavailable', tr: 'Arşiv bağlamı eksik' },
  invalid_archive_binding: { en: 'Archive binding is invalid', tr: 'Arşiv bağlantısı geçersiz' },
  archive_binding_mismatch: { en: 'Archive binding does not match', tr: 'Arşiv bağlantısı uyuşmuyor' },
  archive_replay_disagrees: { en: 'Archive replay disagrees with the expected state', tr: 'Arşiv tekrarı beklenen durumla uyuşmuyor' },
  planned_stop_scope: { en: 'Window contains a planned stop', tr: 'Pencere planlı duruş içeriyor' },
  no_observed_stop_transition: { en: 'No recorded stop transition in the window', tr: 'Pencerede kayıtlı duruş geçişi yok' },
  historian_trip_alert_missing: { en: 'Historian trip alert is missing', tr: 'Arşivde açma bildirimi eksik' },
  fan_measurement_stale: { en: 'Fan measurement is stale', tr: 'Fan ölçümü güncel değil' },
  fan_archive_alert_missing: { en: 'Fan alert is missing from the archive', tr: 'Arşivde fan bildirimi eksik' },
  fan_not_running: { en: 'Fan is not running', tr: 'Fan çalışmıyor' },
  archive_unit_mismatch: { en: 'Archive engineering units disagree', tr: 'Arşivdeki mühendislik birimleri uyuşmuyor' },
  archive_scale_mismatch: { en: 'Archive scaling does not match', tr: 'Arşiv ölçeği uyuşmuyor' },
  pressure_samples_missing: { en: 'Pressure samples are missing', tr: 'Basınç örnekleri eksik' },
  pressure_peer_offset: { en: 'Pressure differs from its peer measurement', tr: 'Basınç eş ölçümden sapıyor' },
  pressure_value_frozen: { en: 'Pressure value stayed fixed', tr: 'Basınç değeri sabit kaldı' },
}

type Fact = { label: string; value: string }
const missing = '—'
export function read(key: keyof typeof labels, lang = language.value) {
  return labels[key][lang]
}
function fact(key: keyof typeof labels, value: string, lang: Language): Fact {
  return { label: read(key, lang), value }
}
export function numeric(value: number | null | undefined, lang = language.value, format: 'decimal' | 'percent' = 'decimal') {
  return value != null && Number.isFinite(value)
    ? new Intl.NumberFormat(lang === 'tr' ? 'tr-TR' : 'en-US', { style: format, maximumFractionDigits: 4 }).format(value)
    : missing
}
export function utc(value?: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return missing
  return new Date(value).toISOString().slice(0, 19).replace('T', ' ') + ' UTC'
}
export function resultState(result: CfbScore, lang = language.value) {
  if (result.result.status === 'not_applicable') return read('notApplicable', lang)
  if (result.result.status !== 'ok') return read('insufficient', lang)
  return read(result.result.anomaly ? 'alarm' : 'normal', lang)
}
export function qualityLabel(value: CfbSignal['quality'], lang = language.value) {
  const qualities = {
    good: { en: 'Good', tr: 'İyi' },
    uncertain: { en: 'Uncertain', tr: 'Belirsiz' },
    bad: { en: 'Bad', tr: 'Kötü' },
  }
  return value ? qualities[value]?.[lang] ?? value : missing
}
export function flowmeterFacts(score: CfbScore, lang = language.value) {
  const facts: Fact[] = []
  if (score.result.assessment === 'flowmeter_clipping') facts.push(fact('flowmeter', read('clipping', lang), lang))
  if (score.result.efficiency_status === 'insufficient_data') facts.push(fact('efficiency', read('efficiencyUnavailable', lang), lang))
  return facts
}
export function reasons(score: CfbScore, lang = language.value) {
  return score.result.reasons.map(reason => reasonLabels[reason]?.[lang] ?? reason).join(' · ')
}
export function measure(signal: CfbSignal, lang = language.value) {
  if (signal.value == null && signal.absence === 'no_event') return read('noEvent', lang)
  if (signal.value == null && signal.absence === 'no_observation') return read('noObservation', lang)
  const reported = [numeric(signal.value, lang), signal.unit].filter(Boolean).join(' ')
  const meaning = signal.value == null ? undefined : signal.codes?.[String(signal.value)]?.[lang]
  return meaning ? meaning + ' (' + reported + ')' : reported
}
export function signalRoleLabel(role: CfbSignal['role'], lang = language.value) {
  if (role === 'scoring') return read('scoreInput', lang)
  if (role === 'context') return read('supportingMeasurement', lang)
  return undefined
}
export function caseSignalGroups(data: CfbCase, lang = language.value) {
  const roles = new Map(data.signals.map(signal => [signal.tag, signal.role]))
  return (data.signal_groups ?? []).map(group => ({
    label: group[lang],
    tags: group.tags.map(tag => ({ tag, role: signalRoleLabel(roles.get(tag), lang) })),
  }))
}
export function splitFacts(split: CfbSplit, lang = language.value) {
  const facts = [
    fact('train', numeric(split.train, lang), lang), fact('calibration', numeric(split.calibration, lang), lang),
    fact('test', numeric(split.test, lang), lang),
  ]
  const order = (counts: { train: number; calibration: number; test: number }) =>
    [counts.train, counts.calibration, counts.test].map(count => numeric(count, lang)).join(' / ')
  if (split.group_counts) facts.push(fact('groups', order(split.group_counts), lang))
  if (split.positive_counts) facts.push(fact('classes', order(split.positive_counts), lang))
  return facts
}
export function modelFacts(model: CfbModel, lang = language.value) {
  return [
    fact('family', read(model.kind === 'archive_check' ? 'archiveRule' : 'anomalyModel', lang), lang),
    fact('version', model.version, lang), fact('dataset', model.dataset.name, lang),
    fact('datasetVersion', model.dataset.version, lang),
    ...splitFacts(model.split, lang),
  ]
}
export function acceptanceFacts(model: CfbModel, lang = language.value) {
  if (!model.acceptance) return []
  const acceptance = model.acceptance
  return [
    fact('acceptance', model.eligible == null ? missing : read(model.eligible ? 'accepted' : 'belowCriteria', lang), lang),
    fact('minimumPrecision', numeric(acceptance.minimum_precision, lang, 'percent'), lang),
    fact('minimumRecall', numeric(acceptance.minimum_recall_all, lang, 'percent'), lang),
    fact('minimumSupport', numeric(acceptance.minimum_test_support_per_class, lang), lang),
  ]
}
export function metricFacts(metrics: CfbMetrics, lang = language.value) {
  return [
    fact('precision', numeric(metrics.precision, lang, 'percent'), lang),
    fact('recall', numeric(metrics.recall, lang, 'percent'), lang),
    fact('recallAll', numeric(metrics.recall_all, lang, 'percent'), lang),
    fact('f1', numeric(metrics.f1, lang, 'percent'), lang),
    fact('fpr', numeric(metrics.false_positive_rate, lang, 'percent'), lang),
    fact('coverage', numeric(metrics.coverage, lang, 'percent'), lang),
    fact('silhouette', numeric(metrics.silhouette, lang), lang),
    fact('positives', numeric(metrics.positive_support, lang), lang),
    fact('negatives', numeric(metrics.negative_support, lang), lang),
    fact('counts', [metrics.confusion.tp, metrics.confusion.tn, metrics.confusion.fp, metrics.confusion.fn].join(' / '), lang),
    fact('statusCounts', [metrics.status_counts.ok, metrics.status_counts.insufficient_data, metrics.status_counts.not_applicable].join(' / '), lang),
  ]
}
export function scoreFacts(score: CfbScore, cadence: number, now: number, lang = language.value) {
  const stale = isStale(score.window_end, cadence, now)
  return [
    fact('freshness', read(stale ? 'stale' : 'fresh', lang), lang),
    fact('decision', resultState(score, lang), lang),
    ...flowmeterFacts(score, lang),
    fact('windowStart', utc(score.window_start), lang), fact('window', utc(score.window_end), lang),
    fact('evaluated', utc(score.evaluated_at), lang), fact('version', score.version, lang),
    fact('score', numeric(score.result.score, lang), lang), fact('threshold', numeric(score.result.threshold, lang), lang),
    fact('regime', score.result.regime ?? missing, lang),
    ...(reasons(score, lang) ? [fact('reason', reasons(score, lang), lang)] : []),
    ...(score.input_sha256 ? [fact('digest', score.input_sha256, lang)] : []),
  ]
}
export function windowFeatures(score: CfbScore, model: CfbModel, lang = language.value) {
  const values = score.result.features
  if (!values) return []
  return [...model.features, ...(model.diagnostic_features ?? [])].flatMap(feature => {
    const value = values[feature.key]
    if (!Number.isFinite(value)) return []
    return [{ label: feature[lang] || feature.key, value: [numeric(value, lang), feature.unit].filter(Boolean).join(' ') }]
  })
}

export function cfbMarkdown(data: CfbCase, now: number, lang: Language) {
  const model = data.model
  const groups = caseSignalGroups(data, lang)
  const row = (label: string, value: string) => '- **' + label + '** · ' + value
  return [
    '', '## ' + read('modelEvidence', lang), '', read('boundary', lang), '',
    row(read('scope', lang), data.site_id + ' / ' + data.equipment_id),
    row(read('source', lang), data.source),
    ...(model ? [
      ...modelFacts(model, lang).map(item => row(item.label, item.value)),
      ...metricFacts(model.metrics, lang).map(item => row(item.label, item.value)),
      ...acceptanceFacts(model, lang).map(item => row(item.label, item.value)),
      ...(model.dataset.evidence_sha256 ? [row(read('dataDigest', lang), model.dataset.evidence_sha256)] : []),
      ...(model.dataset.split_sha256 ? [row(read('splitDigest', lang), model.dataset.split_sha256)] : []),
    ] : ['', read('noModel', lang)]),
    '',
    ...(data.latest ? [
      ...scoreFacts(data.latest, data.cadence_seconds, now, lang).map(item => row(item.label, item.value)),
      ...(model ? windowFeatures(data.latest, model, lang).map(item => row(item.label, item.value)) : []),
    ] : [read('waiting', lang)]),
    ...(data.signals.length ? [
      '', '### ' + read('measurement', lang), '',
      ...data.signals.map(signal => row(signal[lang] + ' (' + signal.tag + ')', [
        signalRoleLabel(signal.role, lang),
        measure(signal, lang), read('quality', lang) + ' ' + qualityLabel(signal.quality, lang), utc(signal.observed_at), signal.source,
      ].filter(Boolean).join(' · '))),
    ] : []),
    ...(groups.length ? [
      '', '### ' + read('signalGroups', lang), '',
      ...groups.map(group => row(group.label, group.tags.map(({ tag, role }) => role ? tag + ' (' + role + ')' : tag).join(', '))),
    ] : []), '',
  ].join('\n')
}
