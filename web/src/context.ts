import { computed, inject, watch, ref, shallowRef, type InjectionKey, type Ref } from 'vue'
import { useRoute } from 'vue-router'
import { failureText, requestFailure, session, type Asset, type RequestFailure } from './api'

export type ModuleManifest = {
  id: string; name: string; route: string; enabled?: boolean; description?: string;
  version?: string; release_digest?: string; view?: string; signals?: string[]
}
export const manifestKey: InjectionKey<Ref<ModuleManifest[] | null>> = Symbol('module-manifest')
export const assetKey: InjectionKey<Ref<Asset[]>> = Symbol('assets')

export function useScope(catalog?: Ref<Asset[]>) {
  const route = useRoute()
  const assets = catalog ?? inject(assetKey, ref([]))
  const siteId = computed(() => {
    const id = route.query.site
    return typeof id === 'string' && session.value?.sites.includes(id)
      ? id : session.value?.site_catalog ? '' : session.value?.site_id || session.value?.sites[0] || ''
  })
  const equipment = computed(() => {
    const id = route.query.equipment
    if (typeof id === 'string' && id) return id
    const granted = session.value?.equipment_ids
    if (granted && !granted.length) return ''
    return assets.value.find(asset => asset.id === 'generator-1')?.id
      || assets.value.find(asset => asset.kind !== 'site')?.id
      || granted?.find(id => id === 'generator-1') || granted?.[0] || (session.value?.synthetic ? 'generator-1' : '')
  })
  const scope = computed(() => ({ site_id: siteId.value, equipment_id: equipment.value }))
  const contextQuery = computed(() => ({ site: siteId.value, equipment: equipment.value }))
  const currentAsset = computed(() => assets.value.find(asset => asset.id === equipment.value))
  const siteAsset = computed(() => assets.value.find(asset => asset.id === siteId.value || asset.kind === 'site'))
  return { siteId, equipment, assets, currentAsset, siteAsset, scope, contextQuery }
}

export function useLoad<T>(load: (signal: AbortSignal) => Promise<T>) {
  const data = ref<T>()
  const loading = ref(true)
  const failure = shallowRef<RequestFailure>()
  const error = computed(() => failure.value ? failureText(failure.value) : '')
  const sequence = ref(0)
  const refresh = () => { sequence.value++ }
  const stop = watch(() => {
    const controller = new AbortController()
    const pending = load(controller.signal)
    return { sequence: sequence.value, controller, pending }
  }, async ({ controller, pending, sequence: key }, prior, cleanup) => {
    cleanup(() => controller.abort())
    if (!prior || prior.sequence === key) data.value = undefined
    failure.value = undefined
    loading.value = true
    try {
      const result = await pending
      if (!controller.signal.aborted) data.value = result
    } catch (cause) {
      if (!controller.signal.aborted) failure.value = requestFailure(cause)
    } finally {
      if (!controller.signal.aborted) loading.value = false
    }
  }, { immediate: true })
  return { data, loading, error, failure, refresh, stop }
}
