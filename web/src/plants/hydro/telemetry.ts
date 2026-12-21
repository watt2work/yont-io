import { computed, onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import { describeError, lastObservation, series, type Asset, type Sample } from '../../api'
import { useLoad } from '../../context'
import { usable } from '../../fleetMap'
import { qualityLabel } from '../../navigation'
import { channels, reference, type Channel, type Values } from './model'

type Reading = { sample?: Sample & { sensor_id?: string }; error?: string }

export function useHydroTelemetry(asset: Ref<Asset>, at: Ref<number | null>, observing: Ref<boolean>) {
  const declared = computed(() => new Set(asset.value.signals?.map(s => typeof s === 'string' ? s : s.id ?? s.signal)))
  const clock = ref(Date.now())
  const load = useLoad(async abort => {
    const instant = at.value ?? Date.now()
    if (!observing.value) return {}
    const { id: equipment_id, site_id } = asset.value
    const ids = channels.filter(id => declared.value.has(id))
    const result: Partial<Record<Channel, Reading>> = {}
    async function read(id: Channel) {
      try {
        result[id] = { sample: await lastObservation(series, {site_id, equipment_id, signal:id}, instant, 4, abort) }
      } catch (error) {
        result[id] = { error: describeError(error) }
      }
    }
    // Bound simultaneous historian reads even when all nine channels are installed.
    for (let i = 0; i < ids.length && !abort.aborted; i += 3) {
      await Promise.all(ids.slice(i, i + 3).map(read))
    }
    return result
  })
  const readings = computed<Partial<Record<Channel, Reading>>>(() => load.data.value ?? {})
  const values = computed(() => Object.fromEntries(channels.map(id => {
    const sample = readings.value[id]?.sample
    return [id, usable(sample, at.value ?? clock.value, reference.sensors[id].unit) ? sample!.normalized_value : null]
  })) as Values)
  function status(id: Channel) {
    const reading = readings.value[id]
    const sample = reading?.sample
    if (!declared.value.has(id)) return 'Tesiste tanımlı değil'
    if (reading?.error) return reading.error
    if (!sample) return load.loading.value ? 'Yükleniyor…' : 'Örnek yok'
    if (sample.quality?.toLowerCase() !== 'good') return qualityLabel(sample.quality)
    if (sample.normalized_unit !== reference.sensors[id].unit) return 'Birim uyuşmuyor'
    if (!Number.isFinite(sample.normalized_value)) return 'Eksik'
    return values.value[id] === null ? 'Güncel örnek yok' : 'İyi'
  }
  function refresh() {
    clock.value = Date.now()
    if (observing.value && at.value === null && !document.hidden && !load.loading.value) load.refresh()
  }
  let timer: number
  onMounted(() => { timer = window.setInterval(refresh, 5000); document.addEventListener('visibilitychange', refresh) })
  onBeforeUnmount(() => { clearInterval(timer); document.removeEventListener('visibilitychange', refresh) })
  return { readings, values, status, declared, clock }
}
