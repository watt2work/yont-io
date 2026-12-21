import { latest, series, type Sample } from '../api'
import type { Design, Widget } from './model'

export const bindingKey = (card: Widget) => JSON.stringify([card.equipment_id, card.signal, card.source || ''])
export async function readBinding(
  site: string,
  card: Pick<Widget, 'equipment_id' | 'signal' | 'source'>,
  range: Design['time_range'],
  trend: boolean,
  abort: AbortSignal,
): Promise<Sample[]> {
  const filter = {
    site_id: site,
    equipment_id: card.equipment_id,
    signal: card.signal,
    source: card.source || undefined,
  }
  const recent = await series({ ...filter, order: 'desc', limit: trend ? 1000 : 1 }, abort)
  if (!trend) return recent.samples
  const last = latest(recent.samples)
  if (!last) return []
  const span = { '15m': 900000, '1h': 3600000, '24h': 86400000 }[range]
  const end = Date.parse(last.source_time) + 1
  return recent.samples.filter((s) => Date.parse(s.source_time) >= end - span)
}
