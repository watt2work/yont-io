import { defineAsyncComponent } from 'vue'
import type { PlantEntry } from '../registry'
import { stationAssets } from '../transformer/scene'

/** BESS: a battery storage plant (no generators) opens the storage twin, with its block transformers pinned on site. */
export const storageEntry: PlantEntry = {
  id: 'storage',
  twin: defineAsyncComponent(() => import('./StorageTwin.vue')),
  open: c => {
    if (c.plant?.technology !== 'storage') return undefined
    const here = c.assets.filter(a => a.site_id === c.site)
    const batteries = here.filter(a => a.kind === 'battery').sort((a, b) => a.id.localeCompare(b.id, undefined, { numeric: true }))
    const stations = stationAssets(here)
    // A block transformer serves the battery it is connected to: its block number is that battery's place.
    const blocks = Object.fromEntries(stations.flatMap(s => {
      const block = batteries.findIndex(b => b.id === s.connected_to) + 1
      return block ? [[s.id, block]] : []
    }))
    return { key: 'storage', props: { stations, blocks, at: c.at } }
  },
}
