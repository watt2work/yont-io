import { computed, onMounted, onScopeDispose, ref } from 'vue'
import { ApiError, request } from '../../api'
import { useLoad } from '../../context'
import { isTripEvidence, type FirstOutResult } from './first-out'
import { b, scoped, useModelAction, type Equipment, type Feature, type Partition } from './model'

type MonitorAccess = {
  site_id: string
  enabled: boolean
  equipment: Equipment[]
  grafana_enabled: boolean
  can_verify?: boolean
  grafana_url?: string | null
}

type Regime = { id: string; count: number; center: Record<string, number>; threshold: number }
export type ContinuousModel = {
  created_at?: string
  version: string
  algorithm: 'regime-kmeans-robust-distance' | 'first-out-rules' | 'data-quality-rules'
  features: Feature[]
  dataset: { kind: string; name: string; source: string; version: string; limitations: string }
  splits: Partition & { group_counts: Partition; positive_counts?: Partition }
  acceptance?: { minimum_precision: number; minimum_recall: number; minimum_class_support: number }
  metrics: {
    precision: number | null
    recall: number | null
    f1: number | null
    false_positive_rate: number | null
    silhouette: number | null
    positive_support: number
    negative_support: number
    confusion: { tp: number; tn: number; fp: number; fn: number }
  }
  regimes: Regime[]
  window: { samples: number; cadence_seconds: number }
  eligible: boolean
}
export type ContinuousResult = FirstOutResult & {
  status: 'ok' | 'insufficient_data' | 'not_applicable'
  score: number | null
  anomaly: boolean
  regime: string | null
  threshold: number | null
  reasons: string[]
  features?: Record<string, number>
  contributions?: { feature: string; distance: number }[]
  observed_at?: string | null
}
export type ContinuousScore = {
  case_id: string
  version: string
  window_start: string
  window_end: string
  evaluated_at: string
  result: ContinuousResult
}
type Signal = {
  tag: string
  signal: string
  sensor_id: string
  unit: string
  source: string
  tr: string
  en: string
  value: number | null
  observed_at: string | null
}
export type ContinuousCase = {
  site_id: string
  equipment_id: string
  case_id: string
  model: ContinuousModel | null
  latest: ContinuousScore | null
  latest_trip?: ContinuousScore | null
  signals: Signal[]
  cadence_seconds: number
  window_seconds: number
  indicators: {
    observations: number
    scored: number
    anomalies: number
    insufficient: number
    not_applicable: number
    anomaly_rate: number | null
    mean_score: number | null
    max_score: number | null
  }
  source: 'synthetic/fleet-demo'
}
type Verification = Pick<ContinuousModel, 'version' | 'metrics' | 'splits'> & { matched: boolean; verified_at: string }
type ContinuousEvents = { site_id: string; equipment_id: string; source: 'synthetic/fleet-demo'; items: ContinuousScore[] }

const dashboardPath = '/hydro-observe/d/yont-io-hydro-ml/hydro-model-monitoring'
const intervalMs = 10_000

async function readAuthorized<T>(path: string, site: string, signal: AbortSignal) {
  try {
    return await request<T>(path, 'GET', undefined, signal, site)
  } catch (cause) {
    if (cause instanceof ApiError && [403, 404].includes(cause.status)) return null
    throw cause
  }
}

export function useContinuousMonitor(site: string, equipment: string, caseId: string, includeEvents = false) {
  const access = useLoad(signal => readAuthorized<MonitorAccess>(scoped('/hydro-monitor', site), site, signal))
  const enabled = computed(() => access.data.value?.enabled === true &&
    access.data.value.equipment.some(asset => asset.id === equipment))
  const path = scoped('/hydro-monitor/cases/' + encodeURIComponent(caseId), site, equipment) + (includeEvents ? '&limit=12' : '&limit=1')
  const verifyPath = scoped('/hydro-monitor/cases/' + encodeURIComponent(caseId) + '/verify', site, equipment)
  const eventsPath = scoped('/events/hydro-monitor', site, equipment) + '&' + new URLSearchParams({ case_id: caseId, limit: '24' })
  const data = useLoad(signal => enabled.value ? readAuthorized<ContinuousCase>(path, site, signal) : Promise.resolve(null))
  const events = useLoad(signal => includeEvents && enabled.value
    ? readAuthorized<ContinuousEvents>(eventsPath, site, signal)
    : Promise.resolve(null))
  const visible = computed(() => enabled.value && (data.data.value !== null || data.error.value !== ''))
  const grafana = computed(() => {
    if (!visible.value || !access.data.value?.grafana_enabled) return ''
    const destination = access.data.value.grafana_url
    // Accept the proxy's same-origin dashboard URL, including supported dashboard variables.
    if (destination?.startsWith(dashboardPath + '?') || destination === dashboardPath) return destination
    return dashboardPath
  })
  const canVerify = computed(() => visible.value && access.data.value?.can_verify === true)
  const verification = ref<Verification>()
  const verify = useModelAction()
  function verifyModel() {
    if (!canVerify.value || verify.busy.value || !data.data.value?.model) return
    verification.value = undefined
    void verify.run(signal => request<Verification>(verifyPath, 'POST', undefined, signal, site),
      result => { verification.value = result })
  }
  const now = ref(Date.now())
  let lastAccess = now.value
  function refresh() {
    if (document.hidden) return
    now.value = Date.now()
    if (now.value - lastAccess >= 60_000 && !access.loading.value) {
      lastAccess = now.value
      access.refresh()
    }
    if (!enabled.value) return
    if (!data.loading.value) data.refresh()
    if (includeEvents && !events.loading.value) events.refresh()
  }
  let timer: number
  onMounted(() => {
    timer = window.setInterval(refresh, intervalMs)
    document.addEventListener('visibilitychange', refresh)
  })
  onScopeDispose(() => {
    window.clearInterval(timer)
    document.removeEventListener('visibilitychange', refresh)
  })
  return { data, events, grafana, now, visible, refresh, canVerify, verify, verification, verifyModel }
}

export function algorithmName(algorithm: ContinuousModel['algorithm']) {
  switch (algorithm) {
    case 'regime-kmeans-robust-distance': return b('K-means regimes and robust anomaly distance', 'K-ortalamalar rejimleri ve dayanıklı anomali uzaklığı')
    case 'first-out-rules': return b('First-out rules', 'İlk açma kuralları')
    case 'data-quality-rules': return b('Data quality rules', 'Veri kalitesi kuralları')
  }
}

export function latestTrip(snapshot: ContinuousCase) {
  if (snapshot.latest_trip !== undefined) return snapshot.latest_trip
  return snapshot.latest && isTripEvidence(snapshot.latest.result) ? snapshot.latest : null
}

export function continuousResultLabel(result: ContinuousResult) {
  if (result.trip_observed === false || (result.status === 'not_applicable' && result.reasons.includes('trip_evidence_unavailable'))) {
    return b('No trip in the current window', 'Güncel pencerede açma yok')
  }
  if (result.status === 'insufficient_data') return b('Insufficient data', 'Yetersiz veri')
  if (result.status === 'not_applicable') return b('Rule not applicable', 'Kural uygulanabilir değil')
  if (result.assessment === 'first_out_candidate') return b('First-out candidate', 'İlk açma adayı')
  if (result.assessment === 'unresolved') return b('Opening sequence unresolved', 'İlk açma sırası çözümlenemedi')
  return result.anomaly ? b('Anomaly', 'Anomali') : b('No anomaly detected', 'Anomali saptanmadı')
}
