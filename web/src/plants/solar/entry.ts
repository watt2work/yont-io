import { defineAsyncComponent } from 'vue'
import type { PlantEntry } from '../registry'
import { type SolarScope, solarScope } from './sensors'
import { stationAssets } from '../transformer/scene'

/** GES: a PV plant (with its battery, if any) opens the solar twin. */
export const solarEntry: PlantEntry = {
  id: 'solar',
  twin: defineAsyncComponent(() => import('./SolarTwin.vue')),
  open(c, previous) {
    let scope = solarScope(c.site, c.plant?.name || c.site, c.assets, c.equipment)
    if (!scope) return undefined
    // Switching between meters on the same PV/battery pair keeps its measurement snapshot.
    const before = previous?.props.scope as SolarScope | undefined
    if (before && before.pv.asset === scope.pv.asset && before.battery?.asset === scope.battery?.asset && before.pv.siteName === scope.pv.siteName) scope = before
    return {
      key: JSON.stringify([scope.pv.key, scope.pv.capacity, scope.battery?.key, scope.battery?.capacity, scope.battery?.asset.capacity_mwh, c.at]),
      props: { scope, equipment: c.equipment, at: c.at, stations: stationAssets(c.assets.filter(a => a.site_id === c.site)) },
    }
  },
}
