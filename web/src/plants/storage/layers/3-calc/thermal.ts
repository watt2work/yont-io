import { COOLING, type Plant, ZONE_COUNT, ZONE_TABLE, type ZoneCoefficients, zoneCoefficients } from '../1-equipment'
import { ENVELOPE_KWK, hvacCapacity, INTERNAL_KW, SHORTFALL_KKW, SOLAR_KW } from './bos'

// Layer 3 · Calculations. A zonal thermal model of a battery container: a reduced-order model (ROM), not a field
// (CFD) model. The container is split along its length into a few zones, from the cooling unit's end to the far end.
// Each zone gets its share of the cooling flow; with air, some of the heat from the zones upstream carries over into
// the next. A rack takes its coolant or air temperature from its zone.
//
// Why zones and not a field model: measured with tools/measure-cfd.mjs on V8 (the browser engine), only the heat
// transport part of a field model on a 10 cm grid takes about 28 s per simulated hour for one container, and real CFD
// adds the flow solution on top. The fastest playback needs four containers in about a second. So the browser runs
// zones; a CFD study run offline (outside this app) can supply the zone coefficients below, and the zones then
// reproduce it. The coefficients come from the equipment layer: a table by container type and cooling, or the plant's
// own study (see zones.ts there).

/** Zones along a container, cooling unit's end first. */
export const ZONES = ZONE_COUNT

/** Typical coefficients of a 20 ft container, kept for callers that name a cooling only. */
export const ZONE_DEFAULTS: Record<'air' | 'liquid', ZoneCoefficients> = ZONE_TABLE['20ft']

/** Design temperature rise across the loop at full cooling, K, and the fluid's specific heat, J/(kg·K). */
const LOOP = { air: { riseK: 10, cpJkgK: 1005 }, liquid: { riseK: 5, cpJkgK: 3500 } }

/** The zone a rack stands in: racks are spread evenly along the container. */
export const zoneOfRack = (rack: number, racks: number) => Math.min(ZONES - 1, Math.floor(((rack - 1) * ZONES) / Math.max(1, racks)))

/** Mass flow of the cooling loop of one block, kg/s, sized from the cooling unit's capacity. */
export function loopFlow(plant: Plant) {
  const loop = LOOP[plant.module.cooling]
  return (plant.hvac.coolingKW * 1000) / (loop.cpJkgK * loop.riseK)
}

/**
 * Temperatures of the zones of one block, and the one each rack sees: the supply, plus what the zones upstream carry
 * over, plus half the rise across the zone itself (the rack sits in the middle of it).
 */
export function zoneTemps(plant: Plant, supplyC: number, rackHeatW: ArrayLike<number>, coefficients: ZoneCoefficients = zoneCoefficients(plant)) {
  const racks = rackHeatW.length
  const flow = loopFlow(plant)
  const cp = LOOP[plant.module.cooling].cpJkgK
  const zoneHeat = new Array<number>(ZONES).fill(0)
  for (let r = 1; r <= racks; r++) zoneHeat[zoneOfRack(r, racks)] += Math.max(0, rackHeatW[r - 1])
  const zoneC: number[] = []
  let upstream = 0
  for (let z = 0; z < ZONES; z++) {
    const share = Math.max(0.01, coefficients.flowShare[z] ?? 1 / ZONES)
    const inlet = supplyC + (coefficients.carryOver * upstream) / (flow * cp)
    zoneC.push(inlet + zoneHeat[z] / (2 * flow * share * cp))
    upstream += zoneHeat[z]
  }
  const rackC = Float32Array.from({ length: racks }, (_, r) => zoneC[zoneOfRack(r + 1, racks)])
  return { zoneC, zoneHeat, rackC }
}

/**
 * Supply temperature the block's cooling unit holds: its set point while its capacity covers the heat of the cells,
 * the controls, the walls and the sun; above it by the shortfall otherwise.
 */
export function supplyTarget(plant: Plant, cellsW: number, ambientC: number, sun: number, capacityFactor = 1) {
  const setC = COOLING[plant.module.cooling].setC
  const loadKW = Math.max(0, cellsW / 1000 + INTERNAL_KW + ENVELOPE_KWK * (ambientC - setC) + SOLAR_KW * sun)
  const capacityKW = hvacCapacity(plant.hvac, ambientC) * capacityFactor
  return { supplyC: setC + Math.max(0, loadKW - capacityKW) * SHORTFALL_KKW, loadKW, capacityKW }
}

/** The air in a closed block with its cooling stopped, before the cells' own heat: the outdoor air plus what the
 * equipment inside and the sun on the shell give, held back only by the shell, °C. */
export const stillAirC = (ambientC: number, sun: number) => ambientC + (INTERNAL_KW + SOLAR_KW * sun) / ENVELOPE_KWK

/** Sun on the enclosures through the day, 0 at night to 1 at noon, from the time of day in hours. */
export const sunAt = (hour: number) => Math.max(0, Math.sin((Math.PI * (hour - 6)) / 12))
