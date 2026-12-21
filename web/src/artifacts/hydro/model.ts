import { computed, onScopeDispose, ref } from 'vue'
import { ApiError, describeError, request } from '../../api'
import { useLoad } from '../../context'
import { language, locale } from '../../preferences'
import type { FirstOutResult } from './first-out'
import { algorithmTurkish, evidenceTurkish, featureTurkish, reasonTurkish } from './labels'

export type Facility = { id: string; name: string }
export type Equipment = { id: string; name: string; kind: string }
type Localized = { en: string; tr: string }
export type HydroCase = {
  id: string
  readiness: 'historian' | 'partial' | 'archive' | 'records'
  title: Localized
  summary: Localized
  signals: Localized
  gap: Localized
  value: Localized
}
export type Features = Record<string, number>
export type TrainingSource = 'synthetic' | 'bench' | 'site-history'
export type TrainingDataset = { csv: string; source_kind: TrainingSource }
export type Feature = { key: string; unit: string; min?: number; max?: number; choices?: number[] }
export type Partition = { train: number; calibration: number; test: number }
type Dataset = {
  name: string
  kind: string
  declared_source?: TrainingSource
  source: string
  label: string
  limitations: string
  attribution?: string
  license?: string
  raw_sha256?: string
  derived_sha256?: string
  evidence_sha256: string
  generator_version?: string
}
type Metrics = {
  confusion: { tp: number; tn: number; fp: number; fn: number }
  positive_support: number
  negative_support: number
  precision: number | null
  recall: number | null
  f1: number | null
  false_positive_rate: number | null
  unresolved_count?: number
}
type Acceptance = {
  minimum_precision: number
  minimum_recall: number
  minimum_class_support: number
  status: 'eligible' | 'below-threshold'
  scope: string
}
export type Run = {
  version: string
  model_version?: string
  kind: 'reference' | 'trained'
  created_at?: string
  algorithm: string
  dataset: Dataset
  split: Partition & { grouping: string; group_counts: Partition; positive_counts: Partition }
  metrics: Metrics
  acceptance: Acceptance
  features: Feature[]
  examples: { normal: Features; anomaly: Features }
  eligible: boolean
}
export type Shadow = { version: string | null; generation: number; changed_at: string }
export type Transition = Shadow & { operation: string; prior_version: string | null }
export type Lifecycle = { shadow: Shadow | null; history: Transition[] }
export type CaseDetail = Partial<Lifecycle> & { case: HydroCase; reference: Run; versions: Run[]; events_enabled: boolean; site_features: Feature[] }
export type Result = FirstOutResult & {
  score: number
  threshold?: number
  anomaly: boolean
  contributions?: { feature: string; log_odds: number }[]
}
export type Prediction = { case_id: string; equipment_id: string; version: string; kind: Run['kind']; result: Result }
export type Observation = {
  observation_id: string
  observed_at: string
  evaluated_at: string
  site_id: string
  equipment_id: string
  case_id: string
  version: string
  generation: number
  source: 'synthetic' | 'replay'
  result: Result
  input_sha256: string
}
type CaseIndex = { site_id: string; can_manage: boolean; events_enabled: boolean; equipment: Equipment[]; cases: HydroCase[] }
export type ModelFacility = CaseIndex & { facility: Facility }

export const b = (en: string, tr: string) => language.value === 'tr' ? tr : en
export function evidenceText(value: string) {
  if (language.value !== 'tr') return value
  return evidenceTurkish[value] ?? value
    .replace(/^Synthetic hydro windows \((C\d{2})\)$/, 'Sentetik HES pencereleri ($1)')
    .replace(/^Labeled hydro replay \((C\d{2})\)$/, 'Etiketli HES zaman pencereleri ($1)')
    .replace(/^Synthetic first-out trip sequences \(C16\)$/, 'Sentetik ilk olay dizileri (C16)')
}
export function caseText(item: HydroCase) {
  const lang = language.value
  const readiness = {
    historian: b('Historian signals identified', 'Arşivde tanımlanan sinyaller'),
    partial: b('Partial signal coverage', 'Kısmi sinyal kapsamı'),
    archive: b('Additional channels to archive', 'Arşive eklenecek kanallar'),
    records: b('Event records or reference documents required', 'Olay kaydı veya referans belge gerekli'),
  }[item.readiness]
  return { title: item.title[lang], summary: item.summary[lang], signals: item.signals[lang], gap: item.gap[lang], value: item.value[lang], readiness }
}
export const number = (value: number, maximumFractionDigits = 4) =>
  new Intl.NumberFormat(locale.value, { maximumFractionDigits }).format(value)
export const casePath = (id: string) => '/hydro-cases/' + encodeURIComponent(id)
export const shadowPath = (id: string) => '/events/hydro-models/' + encodeURIComponent(id)
export function scoped(path: string, site: string, equipment?: string) {
  return path + '?' + new URLSearchParams({
    site_id: site,
    ...(equipment ? { equipment_id: equipment } : {}),
  }).toString()
}

export function useCaseIndex(sites: () => Facility[]) {
  const siteIds = computed(() => JSON.stringify(sites().map(site => site.id)))
  const browse = useLoad(async (signal) => {
    const ids: string[] = JSON.parse(siteIds.value)
    const data = await Promise.allSettled(ids.map(id =>
      request<CaseIndex>(scoped('/hydro-cases', id), 'GET', undefined, signal, id)))
    return data.flatMap<{ id: string; value?: CaseIndex; error: string }>((result, index) => {
      const id = ids[index]
      if (result.status === 'fulfilled') return [{ id, value: result.value, error: '' }]
      if (result.reason instanceof ApiError && [403, 404].includes(result.reason.status)) return []
      return [{ id, value: undefined, error: describeError(result.reason) }]
    })
  })
  const available = computed<ModelFacility[]>(() => sites().flatMap(facility => {
    const value = browse.data.value?.find(part => part.id === facility.id)?.value
    return value?.cases.length ? [{ ...value, facility }] : []
  }))
  return { ...browse, available }
}

export function useModelAction() {
  const busy = ref(false)
  const error = ref('')
  let controller: AbortController | undefined
  onScopeDispose(() => controller?.abort())
  async function run<T>(action: (signal: AbortSignal) => Promise<T>, done: (result: T) => void) {
    if (busy.value) return
    const current = new AbortController()
    controller = current
    busy.value = true
    error.value = ''
    try {
      const result = await action(current.signal)
      if (!current.signal.aborted) done(result)
    } catch (cause) {
      if (!current.signal.aborted) error.value = describeError(cause)
    } finally {
      busy.value = false
      controller = undefined
    }
  }
  return { busy, error, run }
}

export function featureLabel(feature: Feature) {
  return featureName(feature.key) + (feature.unit ? ' · ' + feature.unit : '')
}

export function featureName(key: string) {
  return b(key.replaceAll('_', ' '), featureTurkish[key] ?? key.replaceAll('_', ' '))
}

export function reasonLabel(reason: string) {
  return b(reason.replaceAll('_', ' '), reasonTurkish[reason] ?? reason.replaceAll('_', ' '))
}

export function algorithmLabel(value: string) {
  return b(value, algorithmTurkish[value] ?? value)
}

export function resultLabel(result: Result) {
  if (result.assessment === 'unresolved') return b('Opening sequence unresolved', 'İlk açma sırası çözümlenemedi')
  if (result.assessment === 'first_out_candidate') return b('First-out candidate', 'İlk açma adayı')
  return result.anomaly ? b('Anomaly', 'Anomali') : b('Within threshold', 'Eşik içinde')
}

export function operationLabel(operation: string) {
  switch (operation) {
    case 'promote': return b('Shadow promotion', 'Gölge izlemeye alındı')
    case 'deactivate': return b('Shadow withdrawal', 'Gölge izlemeden çekildi')
    case 'rollback': return b('Shadow rollback', 'Önceki gölge sürümüne dönüldü')
    default: return operation
  }
}

export function sourceLabel(source: string) {
  switch (source) {
    case 'synthetic': return b('Synthetic', 'Sentetik')
    case 'replay': return b('Replay', 'Tekrar oynatma')
    case 'uploaded-replay': return b('Uploaded replay', 'Yüklenen tekrar verisi')
    case 'site-history': return b('Site history (uploader declaration)', 'Tesis geçmişi (yükleyen beyanı)')
    case 'bench': return b('Bench data (uploader declaration)', 'Deney düzeneği verisi (yükleyen beyanı)')
    case 'public-bench': return b('Public test bench', 'Kamuya açık deney düzeneği')
    case 'public-plant-injected': return b('Public plant data with injected scenarios', 'Senaryo eklenmiş kamuya açık tesis verisi')
    default: return source
  }
}

export const ratio = (value: number | null) => value === null ? '—' :
  new Intl.NumberFormat(locale.value, { style: 'percent', maximumFractionDigits: 2 }).format(value)

export function metrics(run: Run): [string, string][] {
  const m = run.metrics
  return [
    [b('Precision', 'Kesinlik'), ratio(m.precision)],
    [b('Recall', 'Duyarlılık'), ratio(m.recall)],
    [b('F1 score', 'F1 skoru'), ratio(m.f1)],
    [b('False positive rate', 'Yanlış pozitif oranı'), ratio(m.false_positive_rate)],
    [b('Positive samples', 'Pozitif örnek'), number(m.positive_support)],
    [b('Negative samples', 'Negatif örnek'), number(m.negative_support)],
    [b('True positives', 'Doğru pozitif'), number(m.confusion.tp)],
    [b('False positives', 'Yanlış pozitif'), number(m.confusion.fp)],
    [b('True negatives', 'Doğru negatif'), number(m.confusion.tn)],
    [b('False negatives', 'Yanlış negatif'), number(m.confusion.fn)],
    ...(m.unresolved_count === undefined ? [] : [[b('Unresolved', 'Çözümlenemeyen'), number(m.unresolved_count)] as [string, string]]),
  ]
}

export const partitionLabels = [
  ['train', 'Training', 'Eğitim'],
  ['calibration', 'Calibration', 'Kalibrasyon'],
  ['test', 'Held-out test', 'Ayrılmış test'],
] as const

export function datasetLabel(dataset: Dataset) {
  const kind = sourceLabel(dataset.kind)
  if (!dataset.declared_source) return kind
  const source = dataset.declared_source === 'synthetic' ? b('Synthetic (uploader declaration)', 'Sentetik (yükleyen beyanı)') : sourceLabel(dataset.declared_source)
  return kind + ' · ' + source
}

export function downloadText(name: string, type: string, content: string) {
  const url = URL.createObjectURL(new Blob([content], { type: type + ';charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
