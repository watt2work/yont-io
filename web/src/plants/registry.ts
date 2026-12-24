import { demoBuild } from '../distribution'
import type { Component } from 'vue'
import type { Asset } from '../api'
import { geothermalEntry } from './geothermal/entry'
import { hydroEntry } from './hydro/entry'
import { solarEntry } from './solar/entry'
import { storageEntry } from './storage/entry'
import { thermalEntry } from './thermal/entry'
import { transformerEntry } from './transformer/entry'
import { windEntry } from './wind/entry'

/** What the Plants page knows when it chooses a twin: the site, the chosen equipment and the catalogue. */
export type PlantContext = {
  site: string
  equipment: string
  plant?: Asset
  asset?: Asset
  assets: Asset[]
  /** Atlas time, or null for live. */
  at: number | null
  simulation?: string
}
/** A twin opened for the context: its props, and the key that remounts it when they mean another plant or time. */
export type OpenTwin = { key: string; props: Record<string, unknown> }
/**
 * A kind of plant on the Plants page: whether its twin opens for the chosen equipment, and with what. Each plant
 * gives its entry from its own folder; `previous` is what the entry opened last, so it can keep it while nothing
 * that matters changed.
 */
export type PlantEntry = {
  id: string
  twin: Component
  open(context: PlantContext, previous?: OpenTwin): OpenTwin | undefined
}

/**
 * The plants of the Plants page, in the order they are asked (the first whose twin opens wins): a new plant adds
 * its entry here and nothing else in the page.
 */
export const plantEntries: PlantEntry[] = demoBuild ? [transformerEntry, hydroEntry, thermalEntry, solarEntry, windEntry, geothermalEntry, storageEntry] : []

/** The first plant whose twin opens for the context. */
export function openPlant(context: PlantContext, previous?: { entry: PlantEntry; open: OpenTwin }) {
  for (const entry of plantEntries) {
    const open = entry.open(context, previous?.entry === entry ? previous.open : undefined)
    if (open) return { entry, open }
  }
  return undefined
}
