import { openingView } from './layers/2-site'
import { FIRST_HOUR, LAST_HOUR } from './layers/3-calc'

// What a host screen gives the twin: the time of its readings, where the plant stands, and the plant's irradiance,
// temperatures and power as monitored or simulated. Everything below the plant (inverters, strings, stations) stays
// the twin's own simulation. A missing reading is null.
export type GesFeed = {
  basis: 'monitor' | 'simulate'
  /** Time of the readings, ms since the epoch. */
  at: number
  /** The site's longitude in degrees east, to turn the time into local solar time; null when the site has none. */
  longitude: number | null
  poa: number | null
  ambient: number | null
  module: number | null
  powerMW: number | null
}

const pad = (n: number) => String(n).padStart(2, '0')

/** Local solar date and hour for a time at a longitude: noon is when the sun stands highest. Without a longitude, the
 *  reader's own clock stands in for it. */
export function solarClock(at: number, longitude: number | null) {
  const offsetHours = longitude === null ? -new Date(at).getTimezoneOffset() / 60 : longitude / 15
  const local = new Date(at + offsetHours * 3600000)
  const hour = local.getUTCHours() + local.getUTCMinutes() / 60 + local.getUTCSeconds() / 3600
  return { date: `${local.getUTCFullYear()}-${pad(local.getUTCMonth() + 1)}-${pad(local.getUTCDate())}`, hour: Math.round(hour * 100) / 100 }
}

/** The twin's time bar runs from first light to dusk, in tenths of an hour: night hours stop at its ends. */
export const twinHour = (hour: number) => Math.min(LAST_HOUR, Math.max(FIRST_HOUR, Math.round(hour * 10) / 10))

/** Solar hour the twin opens at when the screen's time is night: a morning with the rows in sun. */
export const MORNING_HOUR = 10

/** Where the twin's time bar starts. In daylight it follows the screen; at night it opens on the morning of the same
 *  day and leaves the screen's clock, which the reader can return to with a button. */
export function openingClock(at: number, longitude: number | null) {
  const now = solarClock(at, longitude)
  const hour = twinHour(now.hour)
  return openingView(now.date, hour) === 'field' ? { date: now.date, hour, follow: true } : { date: now.date, hour: MORNING_HOUR, follow: false }
}

/** The plant's power the host shows, MW, or null. */
export const fedPlantMW = (feed: GesFeed) => (feed.powerMW !== null && Number.isFinite(feed.powerMW) ? feed.powerMW : null)
