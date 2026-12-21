import { defineAsyncComponent } from 'vue'
import type { PlantEntry } from '../registry'
import { isGeothermalUnit } from './model'

/** JES: a geothermal generating unit opens the geothermal twin. */
export const geothermalEntry: PlantEntry = {
  id: 'geothermal',
  twin: defineAsyncComponent(() => import('./GeothermalTwin.vue')),
  open: c => (c.asset && isGeothermalUnit(c.asset, c.plant) ? { key: JSON.stringify([c.site, c.equipment, c.at]), props: { asset: c.asset, plant: c.plant, at: c.at } } : undefined),
}
