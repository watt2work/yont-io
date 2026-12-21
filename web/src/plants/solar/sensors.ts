import { chartSeries, describeError, lastObservation, number, type Asset, type ChartSample } from '../../api'
import { generationUnits, isStorage, usable, type MapUnit } from '../../fleetMap'
import fieldImage from './media/field.webp'
import pvOnlyImage from './media/field-pv.webp'
import reference from './reference.json'
import type { SensorId } from './model'

export function solarScope(site: string, name: string, assets: Asset[], equipment: string) {
  const units = generationUnits(site, name, assets)
  const selected = units.find(unit => unit.asset.id === equipment)
  if (!selected) return
  const pv = isStorage(selected) ? units.find(unit => unit.asset.id === selected.asset.connected_to) : selected
  if (!pv || pv.technology !== 'solar' || isStorage(pv)) return
  const linked = units.filter(unit => isStorage(unit) && unit.asset.connected_to === pv.asset.id)
  const battery: MapUnit | undefined = isStorage(selected) ? selected : linked[0]
  return { pv, battery }
}
export type SolarScope = NonNullable<ReturnType<typeof solarScope>>
export const sensorIds = Object.keys(reference.sensors) as SensorId[]
export const overviewIds: SensorId[] = ['poa', 'module', 'pv', 'soc', 'net', 'ambient', 'dc', 'battery']
export const sensors = reference.sensors
export function formatReading(id: SensorId, value: number | null | undefined) {
  return number(value, sensors[id].unit === 'MW' ? 2 : 1)
}
export const solarImage = (storage: boolean) => storage ? fieldImage : pvOnlyImage
export const zones = {
  weather: 'Meteoroloji istasyonu', array: 'Panel dizileri', inverter: 'İnvertör istasyonu',
  storage: 'Batarya sahası', grid: 'Trafo merkezi',
} as const
export type Zone = keyof typeof zones
export const zoneOf = (id: SensorId) => sensors[id].zone as Zone
export const siteAnchors: Record<Zone, [number, number]> = {
  weather: [28, 65], array: [20, 38], inverter: [54, 46], storage: [76, 70], grid: [81, 24],
}
export const primaryTags: SensorId[] = ['poa', 'module', 'pv', 'soc', 'net']
export function owner(scope: SolarScope, id: SensorId): MapUnit | undefined {
  return sensors[id].equipment === 'battery' ? scope.battery : scope.pv
}
export function installed(scope: SolarScope, id: SensorId) {
  if (id === 'net') return false
  return owner(scope, id)?.asset.signals?.some(s => (typeof s === 'string' ? s : s.id ?? s.signal) === sensors[id].signal) ?? false
}
type Read = { sample?: ChartSample; error?: string }
export type Readings = Partial<Record<SensorId, Read>>
export async function readSensors(scope: SolarScope, at: number, signal: AbortSignal, ids: SensorId[] = overviewIds) {
  const readings: Readings = {}
  const declared = ids.filter(id => installed(scope, id))
  async function read(id: SensorId) {
    const unit = owner(scope, id)!
    try {
      readings[id] = { sample: await lastObservation(chartSeries, { site_id: unit.site, equipment_id: unit.asset.id,
        signal: sensors[id].signal }, at, 8, signal) }
    } catch (error) { if (!signal.aborted) readings[id] = { error: describeError(error) } }
  }
  for (let i = 0; i < declared.length && !signal.aborted; i += 2) {
    await Promise.all(declared.slice(i, i + 2).map(read))
  }
  return readings
}
export function meterValue(readings: Readings | undefined, id: SensorId, at: number) {
  const sample = readings?.[id]?.sample
  return usable(sample, at, sensors[id].unit) ? sample!.normalized_value : null
}
export function netValue(scope: SolarScope, readings: Readings | undefined, at: number) {
  const pv = meterValue(readings, 'pv', at)
  if (pv === null || !scope.battery) return pv
  const battery = meterValue(readings, 'battery', at)
  const skew = Math.abs(Date.parse(readings!.pv!.sample!.source_time) - Date.parse(readings?.battery?.sample?.source_time || ''))
  return battery !== null && skew <= 5000 ? pv + battery : null
}
