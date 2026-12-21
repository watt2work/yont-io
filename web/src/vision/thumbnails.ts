import { onBeforeUnmount } from 'vue'
import { chartSeries, type ChartSample } from '../api'
import { bindingKey } from './readings'
import type { Widget } from './model'

export type PreviewReader = (site: string, card: Widget) => Promise<ChartSample[]>

// Thumbnails request only visible bindings. The library shares a short chart window
// across displays that reference the same equipment, signal and source.
export function usePreviewReader(): PreviewReader {
  const cache = new Map<string, Promise<ChartSample[]>>()
  const controller = new AbortController()
  const waiting: (() => void)[] = []
  let active = 0
  onBeforeUnmount(() => controller.abort())
  return (site, card) => {
    const key = JSON.stringify([site, bindingKey(card)])
    const found = cache.get(key)
    if (found) return found
    const filter = {
      site_id: site,
      equipment_id: card.equipment_id,
      signal: card.signal,
      source: card.source || undefined,
    }
    const load = async () => {
      if (active >= 4) await new Promise<void>((resolve) => waiting.push(resolve))
      active++
      try {
        if (controller.signal.aborted) return []
        return (await chartSeries({ ...filter, order: 'desc', limit: 64 }, controller.signal)).samples
      } catch {
        cache.delete(key)
        return []
      } finally {
        active--
        waiting.shift()?.()
      }
    }
    const pending = load()
    cache.set(key, pending)
    return pending
  }
}
