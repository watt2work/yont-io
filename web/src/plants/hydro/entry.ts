import { defineAsyncComponent } from 'vue'
import type { PlantEntry } from '../registry'
import { isHydroUnit } from './model'

/** HES: a hydro generating unit opens the hydro twin. */
export const hydroEntry: PlantEntry = {
  id: 'hydro',
  twin: defineAsyncComponent(() => import('./HydroTwin.vue')),
  open: c => (c.asset && isHydroUnit(c.asset, c.plant) ? { key: JSON.stringify([c.site, c.equipment, c.at]), props: { asset: c.asset, plant: c.plant, at: c.at } } : undefined),
}
