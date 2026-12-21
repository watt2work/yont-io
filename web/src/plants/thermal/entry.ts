import { defineAsyncComponent } from 'vue'
import type { PlantEntry } from '../registry'
import { hasThermalTwin } from './model'

/** Thermal: a combined-cycle unit (or the thermal demonstration) opens the thermal twin. */
export const thermalEntry: PlantEntry = {
  id: 'thermal',
  twin: defineAsyncComponent(() => import('./ThermalTwin.vue')),
  open: c => (c.asset && hasThermalTwin(c.asset, c.plant, c.simulation)
    ? { key: JSON.stringify([c.site, c.equipment, c.at]), props: { site: c.site, name: c.plant?.name || c.site, asset: c.asset, at: c.at } }
    : undefined),
}
