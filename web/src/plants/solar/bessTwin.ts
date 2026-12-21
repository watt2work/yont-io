import type { TwinFeed } from '../storage/app/feed'
import type { SensorId } from './model'

// The battery twin (plants/storage) represents a 10 MW / 20 MWh plant: four 2.5 MW / 5 MWh blocks.
export function hasBessTwin(capacityMW: number | null | undefined, capacityMWh: number | null | undefined) {
  return capacityMW === 10 && capacityMWh === 20
}

/** What the solar screen feeds the twin: its battery power, charge and rack temperature, as monitored or simulated. */
export function bessTwinFeed(values: Partial<Record<SensorId, number | null>>, basis: 'monitor' | 'simulate'): TwinFeed {
  return { basis, powerMW: values.battery ?? null, soc: values.soc ?? null, rackTemp: values.rack ?? null }
}
