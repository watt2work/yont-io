<script setup lang="ts">
import { t } from '../i18n'
import { assetName, signalLabel } from '../navigation'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { Play, Search } from 'lucide-vue-next'
import { ApiError, describeError, request, utc } from '../api'
import { useScope } from '../context'

type Job = { id: string; state: string; result?: unknown; reason?: string; digest?: string; updated_at?: string }
const props = defineProps<{ id: string; digest: string; equipment: string[] }>()
const { assets } = useScope()
const equipment = ref(props.equipment[0] || '')
const signal = ref('')
const limit = ref(24)
const trackedId = ref('')
const job = ref<Job>()
const sending = ref(false)
const error = ref('')
const equipmentOptions = computed(() => assets.value.filter(asset => props.equipment.includes(asset.id)))
const signals = computed(() => equipmentOptions.value.find(asset => asset.id === equipment.value)?.signals?.filter((value): value is string => typeof value === 'string') || [])
const labels: Record<string,string> = { queued: 'Sırada', running: 'Çalışıyor', succeeded: 'Tamamlandı', failed: 'Başarısız', cancelled: 'İptal edildi' }
const active = (state?: string) => state === 'queued' || state === 'running'
let poll: number | undefined
let controller: AbortController | undefined
watch(signals, value => { if (!value.includes(signal.value)) signal.value = '' })
function stop() {
  controller?.abort()
  controller = undefined
  window.clearTimeout(poll)
}
onBeforeUnmount(stop)
async function load(id: string) {
  stop()
  const attempt = new AbortController()
  controller = attempt
  error.value = ''
  try {
    const current = await request<Job>('/artifact-jobs/' + encodeURIComponent(id),'GET',undefined,attempt.signal)
    if (attempt.signal.aborted) return
    if (current.digest && current.digest !== props.digest) {
      job.value = undefined
      error.value = 'İş kimliği bu yayın sürümüne ait değil.'
      return
    }
    job.value = current
    if (active(current.state)) poll = window.setTimeout(() => { void load(id) },1800)
  } catch (cause) {
    if (attempt.signal.aborted) return
    if (cause instanceof ApiError && cause.status === 410) {
      job.value = undefined
      error.value = 'İş bu yayın sürümüyle artık erişilebilir değil.'
    } else {
      error.value = describeError(cause)
    }
  } finally {
    if (controller === attempt) controller = undefined
  }
}
async function start() {
  if (!equipment.value || sending.value || active(job.value?.state)) return
  stop()
  sending.value = true
  error.value = ''
  const attempt = new AbortController()
  controller = attempt
  try {
    const current = await request<Job>('/artifacts/' + props.id + '/jobs','POST',{
      equipment_id: equipment.value, signal: signal.value || null, limit: limit.value,
    },attempt.signal)
    if (attempt.signal.aborted) return
    job.value = current
    trackedId.value = current.id
    poll = window.setTimeout(() => { void load(current.id) },1000)
  } catch (cause) {
    if (!attempt.signal.aborted) error.value = describeError(cause)
  } finally {
    if (controller === attempt) controller = undefined
    sending.value = false
  }
}
function track() {
  const id = trackedId.value.trim()
  if (id) {
    job.value = undefined
    void load(id)
  }
}
</script>
<template>
  <div class="stack">
    <form class="form-fields" @submit.prevent="start">
      <label>{{ t('Ekipman') }} <select v-model="equipment" required><option v-for="asset in equipmentOptions" :key="asset.id" :value="asset.id">{{ assetName(asset) }}</option></select></label>
      <label>{{ t('Ölçüm') }} <select v-model="signal"><option value="">{{ t('Tüm izinli ölçümler') }}</option><option v-for="value in signals" :key="value" :value="value">{{ signalLabel(value) }}</option></select></label>
      <label>{{ t('Kayıt sınırı') }} <input v-model.number="limit" type="number" min="1" max="900" required /></label>
      <button type="submit" class="primary" :disabled="sending || active(job?.state)"><Play :size="15" />{{ t('Python işini sıraya al') }}</button>
    </form>
    <form class="form-fields" @submit.prevent="track">
      <label>{{ t('İş kimliği') }} <input v-model="trackedId" required maxlength="36" pattern="[0-9a-fA-F-]{36}" /></label>
      <button type="submit"><Search :size="15" />{{ t('İşi izle') }}</button>
    </form>
    <p v-if="error" class="notice error" role="alert">{{ t(error) }}</p>
    <template v-if="job">
      <dl class="ledger" aria-live="polite">
        <dt>{{ t('İş durumu') }}</dt><dd><span class="tag" :class="{ warn: job.state === 'failed' }">{{ t(labels[job.state] || job.state) }}</span></dd>
        <dt>{{ t('Son güncelleme') }}</dt><dd>{{ utc(job.updated_at) }} UTC</dd>
        <template v-if="job.reason"><dt>{{ t('İş kaydı') }}</dt><dd>{{ job.reason }}</dd></template>
      </dl>
      <pre v-if="job.result !== undefined && job.result !== null" role="region" :aria-label="t('Python iş sonucu')">{{ JSON.stringify(job.result,null,2) }}</pre>
    </template>
  </div>
</template>
<style scoped>pre { max-height: 420px; overflow: auto; padding: 12px; border: 1px solid var(--line); background: var(--bg); border-radius: 7px; white-space: pre-wrap; overflow-wrap: anywhere; }</style>
