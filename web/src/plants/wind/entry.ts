import { defineAsyncComponent } from 'vue'
import type { PlantEntry } from '../registry'
import { isWindUnit } from './asset'

/** RES: a wind turbine opens the wind twin. */
export const windEntry: PlantEntry = {
  id: 'wind',
  twin: defineAsyncComponent(() => import('./WindTwin.vue')),
  open: c => (c.asset && isWindUnit(c.asset, c.plant) ? { key: JSON.stringify([c.site, c.equipment, c.at]), props: { asset: c.asset, plant: c.plant, at: c.at } } : undefined),
}
