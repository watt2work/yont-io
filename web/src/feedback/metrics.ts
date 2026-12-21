import type { Entry } from './model'
import { states } from './lifecycle'

const DAY = 86400000
export type Period = 7 | 30 | 90 | 'all'
type Duration = 'lead' | 'cycle' | 'response' | 'deploy'
const durations: Duration[] = ['lead', 'cycle', 'response', 'deploy']
function bucket(start: number) {
  return {
    start,
    arrivals: 0,
    delivered: 0,
    within: 0,
    reopened: 0,
    eligible: new Set<string>(),
    reopenedIds: new Set<string>(),
    sums: { lead: 0, cycle: 0, response: 0, deploy: 0 },
    counts: { lead: 0, cycle: 0, response: 0, deploy: 0 },
    flow: states.map(() => 0),
  }
}
export type Bucket = ReturnType<typeof bucket>
export const average = (b: Bucket, key: Duration) => (b.counts[key] ? b.sums[key] / b.counts[key] : null)
export const percent = (n: number, total: number) => (total ? (n / total) * 100 : null)

// Windows use UTC calendar days. State at the first boundary includes older, still-open work.
export function fulfillment(items: Entry[], period: Period, now = Date.now()) {
  const today = Math.floor(now / DAY) * DAY
  const first = items.reduce((a, r) => Math.min(a, Math.floor(Date.parse(r.created_at) / DAY) * DAY), today)
  const start = period === 'all' ? first : today - (period - 1) * DAY
  const days = Math.max(1, Math.round((today - start) / DAY) + 1),
    step = Math.ceil(days / 90) * DAY
  const bins = Array.from({ length: Math.ceil((days * DAY) / step) }, (_, i) => bucket(start + i * step))
  const total = bucket(start)
  function collect(at: number, visit: (b: Bucket) => void) {
    if (at < start || at > now) return
    visit(total)
    visit(bins[Math.floor((at - start) / step)])
  }
  function timed(at: number, key: Duration, from: number | null) {
    if (from === null || at < from) return
    collect(at, (b) => {
      b.sums[key] += (at - from) / 3600000
      b.counts[key]++
    })
  }
  for (const row of items) {
    const id = row.site_id + '/' + row.id,
      created = Date.parse(row.created_at)
    collect(created, (b) => b.arrivals++)
    let state = '',
      stateAt = created,
      worked: number | null = null,
      tested: number | null = null,
      responded = false,
      delivered = false
    let eligibleFrom: number | null = null
    function interval(end: number) {
      const index = states.indexOf(state)
      if (index < 0 || end < start) return
      for (const b of bins) {
        const boundary = Math.min(now, b.start + step - 1)
        if (stateAt <= boundary && boundary < end) b.flow[index]++
      }
    }
    function eligible(end: number) {
      if (eligibleFrom === null || end < start) return
      for (const b of bins) if (eligibleFrom < b.start + step && end >= b.start) b.eligible.add(id)
      if (eligibleFrom <= now) total.eligible.add(id)
    }
    for (const e of row.events ?? []) {
      const at = Date.parse(e.at)
      if (at > now) continue
      const next = e.status
      if (
        !responded &&
        e.kind !== 'snapshot' &&
        (['question', 'response', 'route'].includes(e.kind) || (next && next !== 'open'))
      ) {
        timed(at, 'response', created)
        responded = true
      }
      if (!next) continue
      interval(at)
      stateAt = at
      state = next
      if (e.kind === 'snapshot') {
        // The historical timestamp for entering this state is unknown.
        worked = null
        tested = null
        delivered = ['released', 'closed'].includes(next)
        eligibleFrom = delivered ? at : null
        continue
      }
      if ((next === 'in_progress' || next === 'rolled_back') && delivered) {
        eligible(at)
        eligibleFrom = null
        delivered = false
        worked = null
        tested = null
        collect(at, (b) => {
          b.reopenedIds.add(id)
          b.reopened++
        })
      }
      if (next === 'in_progress') {
        worked ??= at
        tested = null
      }
      if (next === 'tested') tested = at
      if (next === 'released') timed(at, 'deploy', tested)
      if ((next === 'released' || next === 'closed') && !delivered) {
        timed(at, 'lead', created)
        timed(at, 'cycle', worked)
        collect(at, (b) => {
          b.delivered++
          if (at - created <= row.target_hours * 3600000) b.within++
        })
        delivered = true
        eligibleFrom = at
      }
    }
    interval(Infinity)
    eligible(now)
  }
  total.flow = [...bins[bins.length - 1].flow]
  return { bins, total }
}
export function hours(
  v: number | null,
  format: (n: number) => string,
  day: string,
  hour: string,
  minute: string,
) {
  if (v === null) return '—'
  if (v < 1) return format(v * 60) + ' ' + minute
  return v < 48 ? format(v) + ' ' + hour : format(v / 24) + ' ' + day
}
export { durations }
