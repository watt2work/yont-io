<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { House, Pencil } from 'lucide-vue-next'
import { ApiError, describeError } from '../api'
import { t } from '../i18n'
import { boardName } from '../navigation'
import { visionApi, type Display, type Library } from './model'
import DisplayCanvas from './DisplayCanvas.vue'
import KioskFrame from './KioskFrame.vue'
const props = defineProps<{ site: string; id: string }>()
const emit = defineEmits<{ close: []; edit: [] }>()
const display = ref<Display>(),
  start = ref(false),
  loading = ref(true),
  error = ref(''),
  prefError = ref(''),
  busy = ref(false),
  tick = ref(0)
let controller: AbortController | undefined,
  timer: number | undefined,
  visited = false
async function refresh() {
  controller?.abort()
  window.clearTimeout(timer)
  const current = new AbortController()
  controller = current
  try {
    const d = await visionApi<Display>(props.site, '/displays/' + props.id, 'GET', undefined, current.signal)
    if (current.signal.aborted) return
    const currentDisplay = display.value
    if (
      !currentDisplay ||
      currentDisplay.revision !== d.revision ||
      currentDisplay.editable !== d.editable ||
      currentDisplay.cards.length !== d.cards.length ||
      currentDisplay.cards.some((c, i) => c.id !== d.cards[i]?.id)
    )
      display.value = d
    error.value = ''
    tick.value++
    if (!visited) {
      await visionApi(props.site, '/displays/' + props.id + '/visit', 'POST', undefined, current.signal)
      const l = await visionApi<Library>(props.site, '/displays', 'GET', undefined, current.signal)
      if (current.signal.aborted) return
      start.value = l.start_id === d.id
      visited = true
    }
  } catch (cause) {
    if (!current.signal.aborted) {
      error.value = cause instanceof ApiError && cause.status === 404 ? 'Bu ekrana erişilemiyor.' : describeError(cause)
      display.value = undefined
    }
  } finally {
    if (!current.signal.aborted) {
      loading.value = false
      if (!document.hidden) timer = window.setTimeout(refresh, (display.value?.refresh_seconds || 30) * 1000)
    }
  }
}
async function toggleStart() {
  busy.value = true
  prefError.value = ''
  try {
    await visionApi(props.site, '/start', 'PUT', { display_id: start.value ? null : props.id })
    start.value = !start.value
  } catch (e) {
    prefError.value = describeError(e)
  } finally {
    busy.value = false
  }
}
function visibility() {
  if (document.hidden) {
    window.clearTimeout(timer)
    controller?.abort()
  } else void refresh()
}
onMounted(() => {
  void refresh()
  document.addEventListener('visibilitychange', visibility)
})
onBeforeUnmount(() => {
  controller?.abort()
  window.clearTimeout(timer)
  document.removeEventListener('visibilitychange', visibility)
})
</script>
<template>
  <KioskFrame
    :title="display ? boardName(display.title) : t('Kiosk')"
    :context="display ? props.site + ' · ' + display.owner : 'Vision'"
    @close="emit('close')"
  >
    <template #tools
      ><template v-if="display"
        ><button type="button"
          :aria-pressed="start"
          :disabled="busy"
          :title="t(start ? 'Başlangıç ekranından kaldır' : 'Başlangıç ekranım yap')"
          :aria-label="t(start ? 'Başlangıç ekranından kaldır' : 'Başlangıç ekranım yap')"
          @click="toggleStart"
        >
          <House />
        </button>
        <button type="button" v-if="display.editable" :title="t('Düzenle')" :aria-label="t('Düzenle')" @click="emit('edit')">
          <Pencil /></button></template
    ></template>
    <p v-if="error || prefError" class="notice error" role="alert">
      {{ t(error || prefError) }} <button type="button" v-if="error" @click="refresh">{{ t('Yeniden dene') }}</button>
    </p>
    <p v-if="loading" class="notice" role="status">{{ t('Pano yükleniyor…') }}</p>
    <DisplayCanvas v-if="display" :site="site" :design="display" :tick="tick" />
  </KioskFrame>
</template>
