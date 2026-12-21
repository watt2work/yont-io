import { defineAsyncComponent } from 'vue'
import type { PlantEntry } from '../registry'
import { isTransformerTwin } from './model'

/** A transformer that sends its twin's results (a station transformer at a plant) opens the transformer twin. */
export const transformerEntry: PlantEntry = {
  id: 'transformer',
  twin: defineAsyncComponent(() => import('./TransformerTwin.vue')),
  open: c => (isTransformerTwin(c.asset)
    ? { key: JSON.stringify([c.site, c.equipment, c.at]), props: { asset: c.asset, plant: c.plant, assets: c.assets, at: c.at } }
    : undefined),
}
