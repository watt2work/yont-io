import { computed, onMounted, onScopeDispose, ref, watch } from 'vue'
import { ApiError, identity, request } from '../../api'
import { useLoad } from '../../context'
import { scoped, useModelAction } from '../hydro/model'

export const cfbSite = 'demo-termik'
export const cfbEquipment = 'cfb-sim-1'
export const cfbCaseIds = Array.from({ length: 12 }, (_, index) => 'TC-' + String(index + 1).padStart(2, '0'))
export const cfbDashboard = '/cfb-observe/d/yont-io-cfb-ml/cfb-model-monitoring'
const monitorPath = '/cfb-monitor'
const eventsPath = '/events/cfb-monitor'
const pollMs = 10_000

type SiteGrant = { id: string; roles: string[]; equipmentIds?: string[] | null; error?: string }
type CfbAccess = {
  site_id: string
  enabled: boolean
  equipment: { id: string }[]
  source: 'synthetic/cfb'
  cadence_seconds: number
  can_verify?: boolean
  grafana_enabled?: boolean
}

export type CfbScope = {
  site: string
  equipment: string
  source: 'synthetic/cfb'
  cadence: number
  canVerify: boolean
  grafana: boolean
}
export type Partition = { train: number; calibration: number; test: number }
export type CfbSplit = Partition & {
  group_counts?: Partition
  positive_counts?: Partition
  grouping?: string
}
type CheckStatus = 'ok' | 'insufficient_data' | 'not_applicable'
export type CfbMetrics = {
  confusion: { tp: number; tn: number; fp: number; fn: number }
  precision: number | null
  recall: number | null
  recall_all: number | null
  f1: number | null
  false_positive_rate: number | null
  silhouette: number | null
  positive_support: number
  negative_support: number
  coverage: number | null
  status_counts: Record<CheckStatus, number>
}
type CfbFeature = { key: string; unit: string; tr: string; en: string }
export type CfbModel = {
  kind: 'anomaly_model' | 'archive_check'
  algorithm: 'regime-kmeans-robust-distance' | 'deterministic-archive-check'
  version: string
  dataset: {
    kind: string
    name: string
    version: string
    source: string
    limitations: string
    evidence_sha256?: string
    split_sha256?: string
  }
  split: CfbSplit
  metrics: CfbMetrics
  eligible?: boolean
  acceptance?: { minimum_precision: number; minimum_recall_all: number; minimum_test_support_per_class: number }
  clusters: { id: string; count: number; calibration_count: number; center: Record<string, number>; threshold: number }[]
  features: CfbFeature[]
  diagnostic_features?: CfbFeature[]
  window: { samples: number; cadence_seconds: number }
}
export type CfbSignal = {
  tag: string
  signal: string
  sensor_id: string
  unit: string
  source: string
  tr: string
  en: string
  value: number | null
  observed_at: string | null
  quality: 'good' | 'uncertain' | 'bad' | null
  role?: 'scoring' | 'context'
  absence?: 'no_event' | 'no_observation'
  codes?: Record<string, { tr: string; en: string }>
}
export type CfbScore = {
  case_id: string
  version: string
  window_start: string
  window_end: string
  evaluated_at: string
  state: 'normal' | 'alarm' | 'insufficient'
  input_sha256?: string
  result: {
    status: CheckStatus
    score: number | null
    anomaly: boolean
    regime: string | null
    threshold: number | null
    reasons: string[]
    features?: Record<string, number>
    assessment?: string
    efficiency_status?: CheckStatus
  }
}
export type CfbStateFilter = CfbScore['state'] | ''
export type CfbCase = {
  site_id: string
  equipment_id: string
  case_id: string
  source: 'synthetic/cfb'
  model: CfbModel | null
  latest: CfbScore | null
  items: CfbScore[]
  signals: CfbSignal[]
  signal_groups?: { tr: string; en: string; tags: string[] }[]
  cadence_seconds: number
  window_seconds: number
}
export type CfbVerification = { version: string; matched: boolean; verified_at: string; metrics: CfbMetrics; splits: CfbSplit }
type CfbEvents = {
  site_id: string
  equipment_id: string
  source: 'synthetic/cfb'
  models: { case_id: string; version: string; kind: CfbModel['kind'] }[]
  latest: CfbScore[]
  items: CfbScore[]
  counts: { normal: number; alarm: number; insufficient: number }
}

export function allowsCfbView(site: string, equipment?: string) {
  return (!site || site === cfbSite) && (!equipment || [cfbSite, cfbEquipment].includes(equipment))
}
export function cfbCaseLink(scope: CfbScope, caseId: string) {
  return { path: '/artifacts', query: { site: scope.site, equipment: scope.equipment, anomalyCase: caseId } }
}
export function cfbEventsLink(scope: CfbScope, caseId: string) {
  return { path: '/events', query: { site: scope.site, equipment: scope.equipment, tab: 'cfb-models', cfbCase: caseId } }
}

export function useCfbAccess(sites: () => SiteGrant[], withinScope: () => boolean) {
  const subject = computed(() => identity.value?.subject)
  const allowed = computed(() => withinScope() && Boolean(subject.value && identity.value?.sites.includes(cfbSite) &&
    sites().some(site => site.id === cfbSite && !site.error && site.roles.length &&
      (!site.equipmentIds || site.equipmentIds.includes(cfbEquipment)))))
  const access = useLoad(async signal => {
    if (!allowed.value) return undefined
    const forSubject = subject.value
    try {
      const value = await request<CfbAccess>(scoped(monitorPath, cfbSite), 'GET', undefined, signal, cfbSite)
      return value.enabled && value.site_id === cfbSite && value.source === 'synthetic/cfb' &&
        value.equipment.some(item => item.id === cfbEquipment) ? { value, forSubject } : undefined
    } catch (cause) {
      // Older installations and equipment-scoped sessions may have no monitor.
      if (cause instanceof ApiError && [403, 404].includes(cause.status)) return undefined
      throw cause
    }
  })
  usePoll(() => {
    if (allowed.value && !access.loading.value) access.refresh()
  }, 60_000)
  return computed<CfbScope | undefined>(() => {
    const allowedAccess = access.data.value
    if (!allowed.value || access.error.value || !allowedAccess || allowedAccess.forSubject !== subject.value) return undefined
    return {
      site: cfbSite, equipment: cfbEquipment, source: allowedAccess.value.source, cadence: allowedAccess.value.cadence_seconds,
      canVerify: allowedAccess.value.can_verify === true, grafana: allowedAccess.value.grafana_enabled === true,
    }
  })
}

function usePoll(refresh: () => void, interval = pollMs) {
  const now = ref(Date.now())
  let timer: number
  function update() {
    if (document.hidden) return
    now.value = Date.now()
    refresh()
  }
  onMounted(() => {
    timer = window.setInterval(update, interval)
    document.addEventListener('visibilitychange', update)
  })
  onScopeDispose(() => {
    window.clearInterval(timer)
    document.removeEventListener('visibilitychange', update)
  })
  return now
}

function matchingScope(payload: { site_id: string; equipment_id: string; source: string }, scope: CfbScope) {
  return payload.site_id === scope.site && payload.equipment_id === scope.equipment && payload.source === scope.source
}

export function useCfbCase(scope: () => CfbScope | undefined, caseId: () => string) {
  const endpoint = computed(() => monitorPath + '/cases/' + encodeURIComponent(caseId()))
  const data = useLoad(async signal => {
    const target = scope()
    const id = caseId()
    if (!target) return undefined
    const value = await request<CfbCase>(scoped(endpoint.value, target.site, target.equipment) + '&limit=1', 'GET', undefined, signal, target.site)
    return matchingScope(value, target) && value.case_id === id ? value : undefined
  })
  const now = usePoll(() => {
    if (scope() && !data.loading.value) data.refresh()
  })
  const verification = ref<CfbVerification>()
  const action = useModelAction()
  const caseData = computed(() => {
    const target = scope()
    const stored = data.data.value
    return target && stored && matchingScope(stored, target) && stored.case_id === caseId() ? stored : undefined
  })
  watch([() => scope()?.equipment, caseId, () => caseData.value?.model?.version], () => { verification.value = undefined })
  function verify() {
    const target = scope()
    const id = caseId()
    const version = caseData.value?.model?.version
    if (!target?.canVerify || !version || action.busy.value) return
    verification.value = undefined
    const path = scoped(endpoint.value + '/verify', target.site, target.equipment)
    void action.run(signal => request<CfbVerification>(path, 'POST', undefined, signal, target.site), result => {
      const current = scope()
      if (current?.site === target.site && current.equipment === target.equipment &&
          caseId() === id && result.version === version && caseData.value?.model?.version === version) {
        verification.value = result
      }
    })
  }
  return { caseData, now, loading: data.loading, error: data.error, refresh: data.refresh, verification, action, verify }
}

export function useCfbEvents(scope: () => CfbScope | undefined, caseId: () => string, state: () => CfbStateFilter) {
  const data = useLoad(async signal => {
    const target = scope()
    if (!target) return undefined
    const id = caseId()
    const filter = state()
    const path = scoped(eventsPath, target.site, target.equipment) + '&' + new URLSearchParams({
      limit: '36', ...(id && { case_id: id }), ...(filter && { state: filter }),
    })
    const value = await request<CfbEvents>(path, 'GET', undefined, signal, target.site)
    return matchingScope(value, target) ? value : undefined
  })
  const now = usePoll(() => {
    if (scope() && !data.loading.value) data.refresh()
  })
  return { ...data, now }
}

export function isStale(timestamp: string | null, cadence: number, now: number) {
  const observed = timestamp ? Date.parse(timestamp) : NaN
  return !Number.isFinite(observed) || now - observed > Math.max(30, 3 * cadence) * 1000
}
