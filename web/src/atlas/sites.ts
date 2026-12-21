import type { Asset } from '../api'
import { hasThermalTwin } from '../plants/thermal/model'
import { generationUnits, isStorage, usable, type Coordinates, type UnitReading } from '../fleetMap'
import type { PlatformSite } from '../platform'
import { isWindUnit } from '../plants/wind/asset'

function coordinates(asset?: Asset): Coordinates | undefined {
  const lon = asset?.longitude, lat = asset?.latitude
  if (typeof lon === 'number' && Math.abs(lon) <= 180 && typeof lat === 'number' && Math.abs(lat) <= 90) return [lon, lat]
}
export function atlasSite(site: PlatformSite, assets: Asset[], error = '', simulation?: string) {
  const plant = assets.find(a => a.kind === 'site' || a.id === site.id)
  const equipment = assets.filter(a => a !== plant)
  const name = plant?.name || site.name
  const units = generationUnits(site.id, name, assets)
  const generators = units.filter(u => !isStorage(u))
  const point = coordinates(plant)
  const knownCapacity = generators.length && generators.every(u => u.capacity !== null)
  const rated = site.equipmentIds == null && plant?.capacity_mw
  const capacity = typeof rated === 'number' && Number.isFinite(rated) && rated > 0 ? rated :
    knownCapacity ? generators.reduce((sum, u) => sum + u.capacity!, 0) : null
  const model = plant?.attributes?.atlas_model
  const bearing = plant?.attributes?.atlas_bearing
  const exterior = plant?.attributes?.atlas_exterior
  const thermal = generators.some(unit => hasThermalTwin(unit.asset, plant, simulation))
  const solarUnits = generators.filter(unit => unit.technology === 'solar')
  const solarStorage = units.some(unit => isStorage(unit) && solarUnits.some(pv => pv.asset.id === unit.asset.connected_to))
  const wind = equipment.some(asset => isWindUnit(asset,plant))
  const technology = plant?.technology || generators[0]?.technology || (wind ? 'wind' : 'unknown')
  return { id:site.id, site, name, point, equipment, units, generators, capacity, error, technology, thermal, solarStorage,
    model:typeof model === 'string' && model ? 'package' as const :
      (site.synthetic || thermal || solarUnits.length > 0 || (technology === 'wind' && wind)) && point ? 'illustrative' as const : undefined,
    modelFile:typeof model === 'string' ? model : '', exterior:typeof exterior === 'string' ? exterior : '', bearing:typeof bearing === 'number' && Number.isFinite(bearing) ? bearing : 0 }
}
export type AtlasSite = ReturnType<typeof atlasSite>

export function sitePower(site: AtlasSite, readings: Record<string, UnitReading> | undefined, at: number) {
  function sum(units: AtlasSite['units']) {
    if (!units.length || !readings) return null
    let mw = 0
    for (const unit of units) {
      const sample = readings[unit.key]?.sample
      if (!usable(sample, at, 'MW')) return null
      mw += sample!.normalized_value!
    }
    return mw
  }
  const generation = sum(site.generators)
  return { generation, net:sum(site.units),
    percent:generation !== null && site.capacity ? 100*generation/site.capacity : null }
}
export function pastTime(value: unknown) {
  if (typeof value !== 'string') return null
  const time = Date.parse(value)
  return Number.isFinite(time) && time <= Date.now() ? time : null
}
