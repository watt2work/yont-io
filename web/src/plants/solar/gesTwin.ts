import type { GesFeed } from './twin/feed'
import type { SensorId } from './model'

// The solar plant twin (plants/solar/twin) builds a representative plant of the host's AC rating, from 1 to 200 MW.
export function hasGesTwin(capacityMW: number | null | undefined) {
  return typeof capacityMW === 'number' && Number.isFinite(capacityMW) && capacityMW >= 1 && capacityMW <= 200
}

/** What the solar screen feeds the twin: the time and place of its readings, and the plant's irradiance, temperatures
 *  and inverter output, as monitored or simulated. */
export function gesTwinFeed(values: Partial<Record<SensorId, number | null>>, basis: 'monitor' | 'simulate', at: number,
  longitude: number | null): GesFeed {
  return { basis, at, longitude, poa: values.poa ?? null, ambient: values.ambient ?? null, module: values.module ?? null,
    powerMW: values.pv ?? null }
}
