import type { Plant } from '../1-equipment'

// Layer 2 · Grid and site. Where the plant stands: the weather it lives in and what the location asks of it.
// The climate types are generic, typical of their class; a project replaces them with the site's own design data
// (a weather file or the local design temperatures).

export type ClimateKind = 'temperate' | 'hot-dry' | 'hot-humid' | 'cold' | 'continental'
export const CLIMATE_KINDS: ClimateKind[] = ['temperate', 'hot-dry', 'hot-humid', 'cold', 'continental']

/** Atmospheric corrosivity of the site, by the ISO 9223 classes: rural (C2) to coastal or industrial (C5). */
export type Corrosion = 'C2' | 'C3' | 'C4' | 'C5'

export type SiteProfile = {
  climate: ClimateKind
  /** Mean outdoor temperature of each month, January to December, °C. */
  monthlyC: number[]
  /** Difference between the afternoon high and the night low on a typical day, K. */
  dailySwingK: number
  /** Design extremes: the hottest and coldest hours the plant should ride through in a typical year, °C. */
  designHotC: number
  designColdC: number
  /** Height above sea level, m. Thinner air cools and insulates less. */
  altitudeM: number
  corrosion: Corrosion
  /** Clear distance from the enclosures to the nearest building or site boundary, m. */
  setbackM: number
  /** The site lies in a mapped flood zone. */
  floodZone: boolean
}

type ClimatePreset = Pick<SiteProfile, 'monthlyC' | 'dailySwingK' | 'designHotC' | 'designColdC'>
export const CLIMATES: Record<ClimateKind, ClimatePreset> = {
  temperate: { monthlyC: [5, 6, 9, 12, 16, 20, 23, 23, 19, 14, 9, 6], dailySwingK: 9, designHotC: 34, designColdC: -6 },
  'hot-dry': { monthlyC: [12, 14, 18, 23, 28, 33, 36, 35, 31, 25, 18, 13], dailySwingK: 15, designHotC: 47, designColdC: 0 },
  'hot-humid': { monthlyC: [24, 25, 27, 28, 29, 29, 29, 29, 28, 28, 26, 25], dailySwingK: 7, designHotC: 37, designColdC: 16 },
  cold: { monthlyC: [-12, -10, -4, 4, 11, 16, 19, 17, 11, 4, -4, -10], dailySwingK: 9, designHotC: 30, designColdC: -32 },
  continental: { monthlyC: [-3, -1, 5, 12, 17, 22, 25, 25, 19, 12, 5, -1], dailySwingK: 13, designHotC: 38, designColdC: -20 },
}

export function representativeSite(): SiteProfile {
  return { climate: 'continental', ...CLIMATES.continental, altitudeM: 850, corrosion: 'C3', setbackM: 6, floodZone: false }
}

/** First day of each season in the year (0 = 1 January): winter, spring, summer, autumn. */
export const SEASON_START = { winter: 15, spring: 105, summer: 196, autumn: 288 } as const
export type Season = keyof typeof SEASON_START

/**
 * Outdoor temperature at a moment: the month means joined smoothly through the year, with a daily swing that peaks at
 * 15:00 and bottoms out before dawn. `day` counts from 1 January (fractions are the time of day).
 */
export function ambientAt(site: SiteProfile, day: number) {
  const year = ((day % 365) + 365) % 365
  // Month means sit at the middle of each month; join them linearly through the year.
  const pos = (year / 365) * 12 - 0.5
  const i = Math.floor(pos)
  const f = pos - i
  const at = (k: number) => site.monthlyC[((k % 12) + 12) % 12]
  const mean = at(i) * (1 - f) + at(i + 1) * f
  const hour = (year % 1) * 24
  return mean + (site.dailySwingK / 2) * Math.cos((2 * Math.PI * (hour - 15)) / 24)
}

/** Hottest and coldest hour of a typical (not a design) day in each month. */
export const monthRange = (site: SiteProfile, month: number) => {
  const mean = site.monthlyC[month]
  return { high: mean + site.dailySwingK / 2, low: mean - site.dailySwingK / 2 }
}

export type SiteCheckLevel = 'ok' | 'note' | 'warning' | 'critical'
export type SiteCheck = { id: string; level: SiteCheckLevel; values: Record<string, number | string> }

/** Illustrative thresholds; local rules, the fire authority and the makers' manuals decide the real ones. */
export const SITE_LIMITS = { altitudeM: 1000, minSetbackM: 3, coldC: -20 }

/**
 * What the location asks of the chosen equipment: cooling at the hottest hour, heating at the coldest, altitude,
 * corrosion, clearances and flooding. Each check names its finding; the screen words it.
 */
export function siteChecks(site: SiteProfile, plant: Plant): SiteCheck[] {
  const checks: SiteCheck[] = []
  const { hvac } = plant
  if (site.designHotC >= hvac.maxAmbientC)
    checks.push({ id: 'hvac-max', level: 'critical', values: { hot: site.designHotC, max: hvac.maxAmbientC } })
  else if (site.designHotC > hvac.derateFromC)
    checks.push({ id: 'hvac-derate', level: 'warning', values: { hot: site.designHotC, from: hvac.derateFromC } })
  else checks.push({ id: 'hvac-ok', level: 'ok', values: { hot: site.designHotC, from: hvac.derateFromC } })
  if (site.designColdC < SITE_LIMITS.coldC)
    checks.push({ id: 'cold', level: 'warning', values: { cold: site.designColdC, heater: hvac.heatingKW } })
  else if (site.designColdC < 0) checks.push({ id: 'frost', level: 'note', values: { cold: site.designColdC, heater: hvac.heatingKW } })
  if (site.altitudeM > SITE_LIMITS.altitudeM)
    checks.push({ id: 'altitude', level: 'warning', values: { altitude: site.altitudeM, limit: SITE_LIMITS.altitudeM } })
  if (site.corrosion === 'C4' || site.corrosion === 'C5') checks.push({ id: 'corrosion', level: 'warning', values: { cls: site.corrosion } })
  if (site.setbackM < SITE_LIMITS.minSetbackM)
    checks.push({ id: 'setback', level: 'warning', values: { setback: site.setbackM, min: SITE_LIMITS.minSetbackM } })
  if (site.floodZone) checks.push({ id: 'flood', level: 'warning', values: {} })
  return checks
}

/**
 * Altitude derating of air-cooled equipment above 1000 m: about 1 % of capacity per 100 m (a common rule for
 * converters and coolers; the datasheet curve replaces it).
 */
export const altitudeFactor = (altitudeM: number) => Math.max(0.6, 1 - Math.max(0, altitudeM - 1000) / 10000)
