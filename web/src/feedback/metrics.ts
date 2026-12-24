import type { Entry } from './model'

export type Lens = 'all' | 'unassigned' | 'quiet' | 'returned'
const day = 86400000
export function reviewQueue(items:Entry[], now:number) {
  const active=items.filter(row => row.status !== 'closed' && row.status !== 'released')
    .map(row => {
      const time=Date.parse(row.updated_at)
      const days=Number.isFinite(time) ? Math.max(0,Math.floor((now-time)/day)) : null
      return {row,days,unassigned:!row.fde?.trim(),quiet:days!=null && days>=7,returned:row.status==='rolled_back'}
    }).sort((a,b)=>(b.days ?? -1)-(a.days ?? -1) || a.row.title.localeCompare(b.row.title))
  return {
    all:active,
    unassigned:active.filter(item => item.unassigned),
    quiet:active.filter(item => item.quiet),
    returned:active.filter(item => item.returned),
  }
}
