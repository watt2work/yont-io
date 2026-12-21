import { b, number, ratio, reasonLabel } from './model'
import { firstOutReasonEnglish } from './labels'

type Candidate = 'A' | 'B'
type CriticalGroup = 'protection_soe' | 'unit_permissives' | 'trip_feedback'
type SequenceEvent = {
  event: 'first_out_candidate' | 'competing_candidate' | 'candidate' | 'trip'
  source?: Candidate | 'trip_feedback'
  relative_to_trip_ms: number
  lower_ms?: number
  upper_ms?: number
}
export type FirstOutResult = {
  assessment?: 'first_out_candidate' | 'unresolved'
  trip_observed?: boolean | null
  candidate_source?: Candidate | null
  candidate_offsets_ms?: Record<Candidate, number | null>
  critical_mask?: number | null
  critical_groups_missing?: CriticalGroup[] | null
  candidate_margin_ms?: number | null
  clock_uncertainty_ms?: number | null
  pretrip_lower_bound_ms?: number | null
  archive_coverage_ratio?: number | null
  event_sequence?: SequenceEvent[]
  reasons?: string[]
}

const groups = [
  ['protection_soe', 1, 'Protection SOE', 'Koruma olay dizisi (SOE)'],
  ['unit_permissives', 2, 'Unit/permissive records', 'Ünite/izin kayıtları'],
  ['trip_feedback', 4, 'Trip feedback', 'Açma geri bildirimi'],
] as const
const sources = ['A', 'B'] as const

function valid(value: number | null | undefined): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

function milliseconds(value: number, signed = false) {
  return (signed && value > 0 ? '+' : '') + number(value) + ' ms'
}

function candidate(source: Candidate) {
  return b('Candidate', 'Aday') + ' ' + source
}

function firstOutLabel(result: FirstOutResult) {
  if (result.trip_observed === false) return b('No trip in this window', 'Bu pencerede açma yok')
  if (result.assessment === 'first_out_candidate') {
    return b('First-out candidate', 'İlk açma adayı') + (result.candidate_source ? ' ' + result.candidate_source : '')
  }
  return result.assessment === 'unresolved' ? b('Opening sequence unresolved', 'İlk açma sırası çözümlenemedi') :
    b('No first-out assessment', 'İlk açma değerlendirmesi yok')
}

export function isTripEvidence(result: FirstOutResult) {
  return result.trip_observed === true || (result.trip_observed === undefined &&
    Boolean(result.assessment || result.event_sequence?.some(row => row.event === 'trip')))
}

export function presentFirstOut(result: FirstOutResult) {
  const legacy = result.trip_observed === undefined && result.candidate_offsets_ms === undefined && result.critical_mask === undefined
  const hasMask = valid(result.critical_mask) && Number.isInteger(result.critical_mask) && result.critical_mask >= 0 && result.critical_mask <= 7
  const mask = hasMask ? result.critical_mask ?? null : null
  const groupRows = result.trip_observed === false ? [] : groups.map(([key, bit, en, tr]) => ({
    key,
    label: b(en, tr),
    status: mask === null ? b('Unknown', 'Bilinmiyor') :
      mask & bit ? b('Available', 'Mevcut') : b('Missing', 'Eksik'),
  }))
  const offsets = result.candidate_offsets_ms
  const first = valid(offsets?.A) && valid(offsets?.B)
    ? offsets.A < offsets.B ? candidate('A') : offsets.B < offsets.A ? candidate('B') :
      b('Both candidates recorded at the same time', 'İki aday aynı zamanda kaydedildi')
    : ''
  const bounds = (event?: SequenceEvent) => valid(event?.lower_ms) && valid(event?.upper_ms)
    ? milliseconds(event.lower_ms, true) + ' … ' + milliseconds(event.upper_ms, true)
    : b('Unavailable', 'Yok')
  const events = result.event_sequence ?? []
  const timingRows = result.trip_observed === false ? [] : legacy
    ? events.map(event => ({
      key: event.event,
      label: event.event === 'trip' ? b('Trip timestamp', 'Açma zamanı') : b('Candidate, source unknown', 'Aday, kaynağı bilinmiyor'),
      offset: milliseconds(event.relative_to_trip_ms, true),
      interval: bounds(event),
    }))
    : sources.map(source => {
      const value = offsets?.[source]
      return {
        key: String(source),
        label: candidate(source),
        offset: valid(value) ? milliseconds(value, true) : b('Unavailable', 'Yok'),
        interval: bounds(events.find(event => event.source === source)),
      }
    })
  if (!legacy && result.trip_observed === true) {
    timingRows.push({
      key: 'trip',
      label: b('Trip marker (time reference)', 'Açma işareti (zaman referansı)'),
      offset: milliseconds(0),
      interval: bounds(events.find(event => event.event === 'trip')),
    })
  }
  const details = [
    [b('Earliest recorded timestamp', 'En erken kayıt zamanı'), first],
    [b('Clock uncertainty', 'Saat belirsizliği'), valid(result.clock_uncertainty_ms) ? milliseconds(result.clock_uncertainty_ms) : ''],
    [b('Time between candidates', 'Adaylar arasındaki süre'), valid(result.candidate_margin_ms) ? milliseconds(result.candidate_margin_ms) : ''],
    [b('Minimum lead before trip', 'Açma öncesi asgari süre'), valid(result.pretrip_lower_bound_ms) ? milliseconds(result.pretrip_lower_bound_ms) : ''],
    [b('Critical evidence mask', 'Kritik kanıt maskesi'), mask === null ? '' : number(mask, 0) + ' / 7'],
    [b('Archive coverage', 'Arşiv kapsamı'), valid(result.archive_coverage_ratio) ? ratio(result.archive_coverage_ratio) : ''],
  ].filter(([, value]) => value)
  const legacyNote = legacy ? b('Legacy result. Candidate identities and critical evidence groups were not recorded.',
    'Eski sürüm sonucu. Aday kimlikleri ve kritik kanıt grupları kaydedilmemiş.') : ''
  const reasons = result.reasons?.map(reason => b(firstOutReasonEnglish[reason] ?? reasonLabel(reason), reasonLabel(reason))) ?? []
  return {
    outcome: firstOutLabel(result),
    details,
    timingRows,
    groupRows,
    legacyNote,
    reasons,
  }
}

export function firstOutLines(result: FirstOutResult) {
  const evidence = presentFirstOut(result)
  return [
    evidence.outcome,
    evidence.legacyNote,
    ...evidence.details.map(([label, value]) => label + ' · ' + value),
    ...evidence.timingRows.map(({ label, offset, interval }) => label + ' · ' + offset + ' · ' +
      b('uncertainty interval', 'belirsizlik aralığı') + ' ' + interval),
    ...evidence.groupRows.map(({ label, status }) => label + ' · ' + status),
    ...evidence.reasons,
  ].filter(Boolean)
}
