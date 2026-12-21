import { onBeforeUnmount, onMounted, type Ref } from 'vue'
import { chartSeries, lastObservation, type Asset } from './api'
import { useLoad } from './context'

export function powerEquipment(assets: Asset[]) {
  const supported = assets.filter(asset => asset.signals?.some(point =>
    (typeof point === 'string' ? point : point.id ?? point.signal) === 'active_power'))
  return supported.find(asset => asset.kind === 'generator') || supported[0]
}

export function useFacilityPower(site: Ref<string>, equipment: Ref<string>) {
  const reading = useLoad(async signal => {
    if (!site.value || !equipment.value) return null
    return (await lastObservation(chartSeries, {
      site_id: site.value, equipment_id: equipment.value, signal: 'active_power',
    }, Date.now(), 4, signal)) ?? null
  })
  const refresh = () => { if (!document.hidden && !reading.loading.value) reading.refresh() }
  let timer: number
  onMounted(() => {
    timer = window.setInterval(refresh, 15000)
    document.addEventListener('visibilitychange', refresh)
  })
  onBeforeUnmount(() => { window.clearInterval(timer); document.removeEventListener('visibilitychange', refresh) })
  return reading
}
