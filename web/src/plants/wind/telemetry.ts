import { computed, onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import { describeError, lastObservation, series, type Asset, type Sample } from '../../api'
import { useLoad } from '../../context'
import { usable } from '../../fleetMap'
import { qualityLabel } from '../../navigation'
import { reference, signals, type Signal } from './simulation'

type Reading = { sample?: Sample; error?: string }

export function useWindTelemetry(asset: Ref<Asset>, at: Ref<number | null>, observing: Ref<boolean>) {
  const declared = computed(() => new Set((asset.value.signals ?? []).map(s => typeof s === 'string' ? s : s.id ?? s.signal)))
  const clock = ref(Date.now())
  const load = useLoad(async abort => {
    if (!observing.value) return {}
    const { id: equipment_id, site_id } = asset.value
    const instant = at.value ?? Date.now()
    clock.value = instant
    const channels = signals.filter(id => declared.value.has(id))
    const result: Partial<Record<Signal, Reading>> = {}
    async function read(id: Signal) {
      try {
        const sample = await lastObservation(series, { site_id, equipment_id, signal:id }, instant, 4, abort)
        result[id] = { sample }
      } catch (error) {
        result[id] = { error: describeError(error) }
      }
    }
    for (let i = 0; i < channels.length && !abort.aborted; i += 3) {
      await Promise.all(channels.slice(i, i + 3).map(read))
    }
    return result
  })
  const readings = computed<Partial<Record<Signal, Reading>>>(() => load.data.value ?? {})
  const asOf = computed(() => at.value ?? clock.value)
  function value(id: Signal) {
    const sample = readings.value[id]?.sample
    return usable(sample, asOf.value, reference.sensors[id].unit) ? sample!.normalized_value : null
  }
  function status(id: Signal) {
    const reading = readings.value[id], sample = reading?.sample
    if (!declared.value.has(id)) return 'Katalogda yok'
    if (reading?.error) return reading.error
    if (!sample) return load.loading.value ? 'Yükleniyor…' : 'Örnek yok'
    if (sample.quality?.toLowerCase() !== 'good') return qualityLabel(sample.quality)
    if (sample.normalized_unit !== reference.sensors[id].unit) return 'Birim uyuşmuyor'
    if (!Number.isFinite(sample.normalized_value)) return 'Eksik'
    return value(id) === null ? 'Eski örnek' : 'İyi'
  }
  function refresh() {
    clock.value = Date.now()
    if (!document.hidden && observing.value && at.value === null && !load.loading.value) load.refresh()
  }
  let timer: number
  onMounted(() => { timer = window.setInterval(refresh, 5000); document.addEventListener('visibilitychange', refresh) })
  onBeforeUnmount(() => { clearInterval(timer); document.removeEventListener('visibilitychange', refresh) })
  return { readings, declared, loading:load.loading, value, status }
}
