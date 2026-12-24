import { onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { assetList, chartSeries, describeError, lastObservation, requestFailure, type Asset, type ChartSample } from './api'
import { t } from './i18n'
import { isWindUnit } from './plants/wind/asset'

export const technologies: Record<string, [string, string]> = {
  hydro: ['Hidroelektrik', '#41d6c3'], wind: ['Rüzgâr', '#86adff'], solar: ['Güneş', '#ffca61'],
  geothermal: ['Jeotermal', '#ed8b68'], biomass: ['Biyokütle', '#9bd474'], gas: ['Doğal gaz', '#b99af2'],
  coal: ['Kömür', '#b7a693'], nuclear: ['Nükleer', '#f892ba'], oil: ['Petrol', '#cd9b74'],
  storage: ['Depolama', '#7ed1ef'], unknown: ['Sınıflandırılmamış', '#acb9c9'],
}
export const technologyName = (key: string) => Object.hasOwn(technologies,key) ? t(technologies[key][0]) : key
export function technologyColor(key: string, palette: Record<string, string>) {
  if (Object.hasOwn(palette,key)) return palette[key]
  return Object.hasOwn(technologies,key) ? technologies[key][1] : technologies.unknown[1]
}
export type Coordinates = [number, number]
export type MapUnit = {
  key: string; site: string; siteName: string; asset: Asset; capacity: number | null
  technology: string; coordinates?: Coordinates; reportsPower: boolean
}
export type UnitReading = { sample?: ChartSample; charge?: ChartSample; error?: string }
export const states = { running: 'Üretimde', stopped: 'Üretim yok', unknown: 'Durum bilinmiyor', charging: 'Şarj oluyor', discharging: 'Deşarj oluyor', idle: 'Beklemede' } as const
export type UnitState = keyof typeof states
export const isStorage = (u: MapUnit) => ['battery','storage'].includes(u.asset.kind) || u.technology === 'storage'
export const isOperating = (state: UnitState) => ['running','charging','discharging'].includes(state)
export function usable(sample: ChartSample | undefined, at: number, unit: string) {
  const age = sample ? at - Date.parse(sample.source_time) : NaN
  return Boolean(sample && sample.quality?.toLowerCase() === 'good' && !sample.withdrawn && sample.normalized_unit === unit
    && Number.isFinite(sample.normalized_value) && age >= 0 && age <= 60000)
}
export function unitState(sample: ChartSample | undefined, at: number, storage = false): UnitState {
  if (!usable(sample,at,'MW')) return 'unknown'
  const mw = sample!.normalized_value!
  if (storage) return mw > 0 ? 'discharging' : mw < 0 ? 'charging' : 'idle'
  return mw > 0 ? 'running' : 'stopped'
}
function position(a?: Asset): Coordinates | undefined {
  const x = a?.longitude, y = a?.latitude
  if (typeof x === 'number' && typeof y === 'number' && Math.abs(x) <= 180 && Math.abs(y) <= 85) return [x,y]
}
function hasSignal(a: Asset, id: string) {
  return Boolean(a.signals?.some(s => (typeof s === 'string' ? s : s.id ?? s.signal) === id))
}
type Catalog = { id: string; assets: Asset[]; error: string }

export async function readCatalog(id: string, signal: AbortSignal, prior?: Catalog): Promise<Catalog> {
  try {
    const { assets } = await assetList(id, signal)
    return { id, assets, error: '' }
  } catch (cause) {
    const status = requestFailure(cause).status
    // Keep a known rating through a transient outage, never through revoked access.
    const retry = !status || status >= 500 || status === 408 || status === 429
    return { id, assets: retry && prior ? prior.assets : [], error: describeError(cause) }
  }
}

// Inventory changes independently of telemetry, including while reading a historical time.
export function useFleetCatalog(ids: () => string[]) {
  const data = shallowRef<Catalog[]>()
  const loading = ref(true)
  const checkedAt = ref<number>()
  let pending: AbortController | undefined
  async function refresh() {
    if (pending || document.hidden) return
    const controller = new AbortController()
    pending = controller
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(12000)])
    try {
      const previous = data.value
      const rows = await Promise.all(ids().map(id =>
        readCatalog(id, signal, previous?.find(row => row.id === id))))
      if (controller.signal.aborted) return
      // Preserve the current series request, selection and map when the inventory is identical.
      if (JSON.stringify(previous) !== JSON.stringify(rows)) data.value = rows
      if (!rows.some(row => row.error)) checkedAt.value = Date.now()
      loading.value = false
    } finally {
      if (pending === controller) pending = undefined
    }
  }
  watch(() => JSON.stringify(ids()), () => {
    pending?.abort()
    pending = undefined
    data.value = undefined
    checkedAt.value = undefined
    loading.value = true
    void refresh()
  }, { immediate:true })
  let timer: number
  onMounted(() => {
    timer = window.setInterval(refresh, 15000)
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('pageshow', refresh)
    window.addEventListener('online', refresh)
  })
  onBeforeUnmount(() => {
    pending?.abort()
    clearInterval(timer)
    document.removeEventListener('visibilitychange', refresh)
    window.removeEventListener('pageshow', refresh)
    window.removeEventListener('online', refresh)
  })
  return { data, loading, checkedAt }
}
export function generationUnits(id: string, name: string, assets: Asset[]): MapUnit[] {
  const site = assets.find(a => a.kind === 'site' || a.id === id)
  const unitKinds = ['generator', 'unit', 'generating_unit', 'battery', 'storage']
  const units = assets.filter(asset => asset !== site && (unitKinds.includes(asset.kind) || asset.attributes?.fleet_unit === true || isWindUnit(asset,site)))
  return units.map(asset => ({
    key: JSON.stringify([id,asset.id]), site: id, siteName: site?.name || name, asset,
    capacity: Number.isFinite(asset.capacity_mw) && asset.capacity_mw! > 0 ? asset.capacity_mw! : null,
    technology: isWindUnit(asset,site) ? 'wind' : asset.technology?.trim() || site?.technology?.trim() || 'unknown',
    coordinates: position(asset) || position(site), reportsPower: hasSignal(asset,'active_power'),
  }))
}
export async function readUnitPower(units: MapUnit[], at: number, signal: AbortSignal, includeCharge = true) {
  const readings: Record<string, UnitReading> = {}
  function lastSample(unit: MapUnit, name: string) {
    return lastObservation(chartSeries,{site_id:unit.site,equipment_id:unit.asset.id,signal:name},at,8,signal)
  }
  let next = 0
  async function worker() {
    while (!signal.aborted && next < units.length) {
      const unit = units[next++]
      if (!unit.reportsPower) continue
      try {
        readings[unit.key] = { sample:await lastSample(unit,'active_power') }
        if (includeCharge && isStorage(unit) && hasSignal(unit.asset,'state_of_charge') && !signal.aborted) {
          readings[unit.key].charge = await lastSample(unit,'state_of_charge')
        }
      } catch (error) { readings[unit.key] = { ...readings[unit.key],error:describeError(error) } }
    }
  }
  await Promise.all(Array.from({length: Math.min(6,units.length)},worker))
  return readings
}
export function capacityByTechnology(units: MapUnit[]) {
  const byTech = new Map<string, number>()
  let total = 0, missing = 0, storageMW = 0
  const storageCount = units.filter(isStorage).length
  for (const unit of units) {
    const mw = unit.capacity || 0
    byTech.set(unit.technology,(byTech.get(unit.technology) || 0) + mw)
    total += mw
    if (isStorage(unit)) storageMW += mw
    if (unit.capacity === null) missing++
  }
  return { total, missing, storageCount, storageMW, generationMW:total-storageMW, groups: [...byTech].sort((a,b) => b[1] - a[1] || a[0].localeCompare(b[0])) }
}
