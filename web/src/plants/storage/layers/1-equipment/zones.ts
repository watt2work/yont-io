import type { Plant } from './plant'
import { type Enclosure, enclosureOf } from './rules'

// Layer 1 · Equipment. How the cooling flow spreads along a container, by container type and cooling: the zone
// coefficients the thermal model (layer 3) runs on. The table holds typical values; a plant whose container was
// studied with a CFD tool (outside this app) enters that study's coefficients, and they take the table's place while
// the plant keeps the container and cooling they were worked out for.

/** Zones along a container, cooling unit's end first. */
export const ZONE_COUNT = 4

export type Cooling = Plant['module']['cooling']
export type ZoneCoefficients = {
  /** Share of the cooling flow each zone receives, cooling unit's end first; the shares add up to 1. */
  flowShare: number[]
  /** Share of the heat from the zones upstream that reaches a zone, by mixing and recirculation (air), 0–1. */
  carryOver: number
}

/** Coefficients from a CFD study of one container type and cooling. */
export type ZoneStudy = ZoneCoefficients & {
  enclosure: Enclosure
  cooling: Cooling
  /** Where the numbers come from: the study's name, report number or link. */
  source: string
}

/**
 * Typical coefficients. Air reaches the far end weaker and warmer, more so along a 40 ft container; a liquid manifold
 * feeds racks nearly evenly in either. Representative values, not from a study of any product.
 */
export const ZONE_TABLE: Record<Enclosure, Record<Cooling, ZoneCoefficients>> = {
  '20ft': {
    air: { flowShare: [0.31, 0.27, 0.23, 0.19], carryOver: 0.35 },
    liquid: { flowShare: [0.26, 0.25, 0.25, 0.24], carryOver: 0 },
  },
  '40ft': {
    air: { flowShare: [0.34, 0.27, 0.22, 0.17], carryOver: 0.45 },
    liquid: { flowShare: [0.27, 0.25, 0.25, 0.23], carryOver: 0 },
  },
  cabinet: {
    air: { flowShare: [0.28, 0.26, 0.24, 0.22], carryOver: 0.25 },
    liquid: { flowShare: [0.25, 0.25, 0.25, 0.25], carryOver: 0 },
  },
}

export type ZoneProblem = 'count' | 'share' | 'sum' | 'carry-over' | 'source'

/** What keeps study coefficients from being used: wrong number of zones, a negative share, no flow, carry-over outside
 * 0–1, no source. */
export function zoneStudyProblems(study: Pick<ZoneStudy, 'flowShare' | 'carryOver' | 'source'>): ZoneProblem[] {
  const problems: ZoneProblem[] = []
  if (study.flowShare.length !== ZONE_COUNT) problems.push('count')
  if (study.flowShare.some((share) => !Number.isFinite(share) || share < 0)) problems.push('share')
  else if (study.flowShare.reduce((sum, share) => sum + share, 0) <= 0) problems.push('sum')
  if (!Number.isFinite(study.carryOver) || study.carryOver < 0 || study.carryOver > 1) problems.push('carry-over')
  if (!study.source.trim()) problems.push('source')
  return problems
}

export type ZoneChoice = ZoneCoefficients & {
  /** study: the plant's own CFD study; typical: the table. */
  origin: 'study' | 'typical'
  enclosure: Enclosure
  cooling: Cooling
  /** Set when the plant has a study that does not apply: made for another container or cooling, or not valid. */
  unused?: 'other-container' | 'invalid'
}

/** The coefficients the thermal model runs on for a plant: its study when it fits, else the table. Shares are scaled
 * to add up to 1. */
export function zoneCoefficients(plant: Plant): ZoneChoice {
  const enclosure = enclosureOf(plant)
  const cooling = plant.module.cooling
  const typical = ZONE_TABLE[enclosure][cooling]
  const study = plant.zoneStudy
  const base = { enclosure, cooling }
  if (!study) return { ...base, ...typical, origin: 'typical' }
  if (study.enclosure !== enclosure || study.cooling !== cooling) return { ...base, ...typical, origin: 'typical', unused: 'other-container' }
  if (zoneStudyProblems(study).length) return { ...base, ...typical, origin: 'typical', unused: 'invalid' }
  const total = study.flowShare.reduce((sum, share) => sum + share, 0)
  return { ...base, flowShare: study.flowShare.map((share) => share / total), carryOver: study.carryOver, origin: 'study' }
}
