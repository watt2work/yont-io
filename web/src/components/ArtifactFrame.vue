<script setup lang="ts">
import { language, theme } from '../preferences'
import { t } from '../i18n'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { API_BASE, sitePath, describeError, request, session, type Sample } from '../api'

const props = defineProps<{ id: string; title: string; status: string; digest: string; equipment: string[] }>()
const frame = ref<HTMLIFrameElement>()
const paired = ref(false)
const error = ref('')
const preview = computed(() => sitePath(API_BASE) + '/artifacts/' + encodeURIComponent(props.id) + '/preview')
let channel: MessageChannel | undefined
let loadCount = 0
let pending = 0
let requests: number[] = []
const abort = new AbortController()
function sendPreferences() {
  if (loadCount === 1) frame.value?.contentWindow?.postMessage({
    type: 'yont-io:preferences', language: language.value, theme: theme.value,
  }, '*')
}
watch([language, theme], sendPreferences)
function loaded() {
  loadCount++
  if (loadCount !== 1) {
    abort.abort()
    channel?.port1.close()
    paired.value = false
    return
  }
  if (props.status !== 'published' || !session.value || !frame.value?.contentWindow) { sendPreferences(); return }
  const subject = session.value.subject
  const port = new MessageChannel()
  const nonce = crypto.randomUUID()
  channel = port
  port.port1.onmessage = async (event: MessageEvent<unknown>) => {
    if (session.value?.subject !== subject || abort.signal.aborted) return
    const value = event.data
    if (!value || typeof value !== 'object') return
    const { type, nonce: claimedNonce, id, equipment_id, signal, limit } = value as Record<string,unknown>
    if (type !== 'yont-io:series:query' || claimedNonce !== nonce || typeof id !== 'string' || id.length < 1 || id.length > 80) return
    const fail = (error: string) => port.port1.postMessage({ type: 'yont-io:series:result', id, error: t(error) })
    if (typeof equipment_id !== 'string' || !props.equipment.includes(equipment_id)
      || (signal !== undefined && (typeof signal !== 'string' || !signal || signal.length > 100))
      || (limit !== undefined && (typeof limit !== 'number' || !Number.isInteger(limit) || limit < 1 || limit > 100))) {
      fail('İstenen ölçüm kapsamı bu sürümde izinli değil.')
      return
    }
    const now = performance.now()
    requests = requests.filter(at => now-at < 60000)
    if (pending >= 3 || requests.length >= 45) {
      fail('Ölçüm sorgusu kotası doldu.')
      return
    }
    pending++
    requests.push(now)
    try {
      const result = await request<{ digest: string; samples: Sample[] }>('/artifacts/' + encodeURIComponent(props.id) + '/data','POST',
        { equipment_id, ...(signal === undefined ? {} : { signal }), limit: limit ?? 24 },abort.signal)
      if (!abort.signal.aborted && session.value?.subject === subject) {
        if (result.digest !== props.digest) {
          fail('Yayımlanan paket özeti değişti.')
          return
        }
        paired.value = true
        port.port1.postMessage({ type: 'yont-io:series:result', id, samples: result.samples })
      }
    } catch (cause) {
      if (!abort.signal.aborted && session.value?.subject === subject) {
        error.value = describeError(cause)
        fail(error.value)
      }
    } finally { pending-- }
  }
  port.port1.start()
  // The frame's sandbox makes its origin opaque. This single window receives a private port;
  // the normal API still rechecks publication, installation, asset and current user's session.
  frame.value.contentWindow.postMessage({ type: 'yont-io:ready', language: language.value, theme: theme.value, nonce, equipment_ids: [...props.equipment] }, '*', [port.port2])
  sendPreferences()
}
onBeforeUnmount(() => { abort.abort(); channel?.port1.close() })
</script>
<template>
  <p v-if="status === 'published'" class="small muted frame-caption">{{ paired ? t('Veri köprüsü bağlı') : t('Paketin sorgusu için veri köprüsü hazır') }}</p>
  <p v-if="error" class="notice error" role="alert">{{ t(error) }}</p>
  <iframe ref="frame" :src="preview" :title="t('{title} önizlemesi', { title })" sandbox="allow-scripts" referrerpolicy="no-referrer" @load="loaded"></iframe>
</template>
<style scoped>
.frame-caption { margin: 0 0 10px; }
iframe { width: 100%; min-height: 480px; border-radius: 8px; border: 1px solid var(--line); background: var(--surface); }
</style>
