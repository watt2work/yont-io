<script setup lang="ts">
import { t } from '../i18n'
import { assetName, signalLabel } from '../navigation'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, Bell, ClipboardList, RefreshCw } from 'lucide-vue-next'
import { ApiError, describeError, request, session, utc, type Alarm } from '../api'
import { useLoad, useScope } from '../context'
import Condition from './Condition.vue'
import Evidence from './Evidence.vue'

type Checkpoint = { generation: string; seq: number }
type MaintenanceCase = { case_id: string; alarm_id: string; owner_name: string; pending_owner?: string; state: string; details: Record<string,unknown> }
type Transition = { seq: number; event_type?: string; kind?: string; transition?: string; alarm_id?: string; changed_at?: string; body?: Record<string,unknown>; payload?: Record<string,unknown> }
const { scope, contextQuery, currentAsset } = useScope()
const route = useRoute()
const router = useRouter()
const streamUrl = computed(() => '/events/streams/' + encodeURIComponent(scope.value.equipment_id))
const query = computed(() => new URLSearchParams({ site_id: scope.value.site_id }))
const data = useLoad(async abort => {
  const result = await request<{ checkpoint: Checkpoint; events: Alarm[]; cases: MaintenanceCase[] }>(streamUrl.value + '/snapshot?' + query.value, 'GET', undefined, abort)
  return result
})
const checkpoint = ref<Checkpoint>()
const transitions = ref<Transition[]>([])
const liveError = ref('')
const liveMessage = ref('')
const action = ref('')
const to = ref('')
const note = ref('')
const outcome = ref('')
const resultMessage = ref('')
const resultError = ref('')
const submitting = ref(false)
let actionAttempt: { key: string; id: string } | undefined
let controller: AbortController | undefined
let timer: number | undefined
const events = computed(() => [...(data.data.value?.events || [])].sort((a,b) => Date.parse(b.opened_at)-Date.parse(a.opened_at)))
const selected = computed(() => events.value.find(event => event.alarm_id === route.query.alarm) || events.value[0])
const selectedCase = computed(() => data.data.value?.cases.find(item => item.case_id === selected.value?.case_id))
const roles = computed(() => session.value?.roles || [])
const mayAct = computed(() => roles.value.some(role => ['operator','maintenance','admin'].includes(role)))
const mayClose = computed(() => roles.value.some(role => ['maintenance','admin'].includes(role)))
const allowed = computed(() => {
  const result: Array<{ value: string; label: string }> = []
  if (!selected.value || !mayAct.value) return result
  if (!selected.value.acknowledged) result.push({ value: 'acknowledge', label: 'Alarmı aldım' })
  if (!selected.value.case_id) result.push({ value: 'open_case', label: 'Bakım vakası aç' })
  if (selectedCase.value?.state === 'open') {
    if (selectedCase.value?.owner_name === session.value?.subject) {
      result.push({ value: 'handover', label: 'Vardiyaya devret' })
      if (mayClose.value) result.push({ value: 'close_case', label: 'Bakım vakasını kapat' })
    }
    if (selectedCase.value?.pending_owner === session.value?.subject) result.push({ value: 'accept_handover', label: 'Devri kabul et' })
  }
  return result
})
watch(selected, (current, previous) => {
  if (current?.alarm_id === previous?.alarm_id) return
  action.value = ''
  note.value = ''
  to.value = ''
  outcome.value = ''
  resultMessage.value = ''
  resultError.value = ''
  actionAttempt = undefined
})
function choose(id: string) { void router.replace({ name: 'events', query: { ...contextQuery.value, alarm: id } }) }
watch(() => scope.value, () => {
  controller?.abort()
  controller = undefined
  checkpoint.value = undefined
  transitions.value = []
  liveError.value = ''
  liveMessage.value = ''
})
watch(() => data.data.value?.checkpoint, value => {
  if (value && !checkpoint.value) void update(true)
})
async function update(initial = false) {
  if (controller || !data.data.value?.checkpoint || document.visibilityState === 'hidden') return
  const requestController = new AbortController()
  controller = requestController
  const url = streamUrl.value
  const baseQuery = query.value
  const signal = requestController.signal
  try {
    const latest = await request<Checkpoint>(url + '/checkpoint?' + baseQuery, 'GET', undefined, signal)
    const old = checkpoint.value
    if (old && old.generation !== latest.generation) {
      transitions.value = []
      liveMessage.value = 'Akış nesli değişti. Kalıcı anlık görüntüden yeniden eşitlendi.'
      checkpoint.value = latest
      data.refresh()
      return
    }
    const after = initial ? Math.max(0, latest.seq - 40) : old?.seq ?? latest.seq
    if (latest.seq > after) {
      let cursor = after
      const additions: Transition[] = []
      while (cursor < latest.seq) {
        const params = new URLSearchParams(baseQuery)
        params.set('generation',latest.generation)
        params.set('after',String(cursor))
        params.set('through',String(latest.seq))
        const result = await request<{ changes: Transition[]; next_after: number }>(url + '/changes?' + params, 'GET', undefined, signal)
        if (result.next_after <= cursor) break
        additions.push(...result.changes)
        cursor = result.next_after
      }
      if (signal.aborted) return
      transitions.value = [...additions.reverse(), ...transitions.value].slice(0,100)
      if (!initial) data.refresh()
    }
    checkpoint.value = latest
    liveError.value = ''
  } catch (error) {
    if (signal.aborted) return
    if (error instanceof ApiError && [409,410].includes(error.status)) {
      transitions.value = []
      checkpoint.value = data.data.value?.checkpoint
      liveMessage.value = 'Geçiş geçmişinde boşluk var. Kalıcı anlık görüntü yeniden alındı.'
      data.refresh()
    } else {
      liveError.value = describeError(error)
    }
  } finally {
    if (controller === requestController) controller = undefined
  }
}
onMounted(() => { timer = window.setInterval(() => { void update() }, 4000) })
onBeforeUnmount(() => { if (timer) window.clearInterval(timer); controller?.abort() })

async function sendAction() {
  const alarmId = selected.value?.alarm_id
  const kind = action.value
  if (!alarmId || !kind) return
  const details = { ...(to.value.trim() && kind === 'handover' ? { to: to.value.trim() } : {}),
    ...(outcome.value.trim() && kind === 'close_case' ? { outcome: outcome.value.trim() } : {}),
    ...(note.value.trim() ? { note: note.value.trim() } : {}) }
  if ((kind === 'handover' && !details.to) || (kind === 'close_case' && !details.outcome)) {
    resultError.value = 'Zorunlu işlem alanını doldurun.'
    return
  }
  const key = JSON.stringify([alarmId,kind,details])
  if (key !== actionAttempt?.key) actionAttempt = { key, id: crypto.randomUUID() }
  const site = scope.value.site_id
  submitting.value = true
  resultError.value = ''
  resultMessage.value = ''
  try {
    const result = await request<{ status: string; action_id: string }>('/events/' + alarmId + '/actions', 'POST', {
      site_id: site, action_id: actionAttempt.id, action: kind, details,
    })
    if (scope.value.site_id !== site) return
    resultMessage.value = result.status === 'confirmed' ? 'İşlem kaydedildi.' : 'İşlem kalıcı onay bekliyor. Aynı işlem yeniden güvenle gönderilebilir.'
    if (result.status === 'confirmed') {
      actionAttempt = undefined
      action.value = ''
      note.value = ''
      to.value = ''
      outcome.value = ''
    }
    void update()
    data.refresh()
  } catch (error) {
    resultError.value = describeError(error)
  } finally {
    submitting.value = false
  }
}
const eventLabel = (id?: string) => ({
  definition_changed: 'Tanım değişti', opened: 'Alarm açıldı', corrected: 'Alarm kanıtı düzeltildi', returned_to_normal: 'Normal duruma döndü',
  acknowledge: 'Alarm alındı', open_case: 'Vaka açıldı', handover: 'Devir istendi', accept_handover: 'Devir kabul edildi', close_case: 'Vaka kapatıldı',
}[id || ''] || id || 'Durum geçişi')
const alarmName = (alarm: Alarm) => {
  const evidence = alarm.evidence as { explorer_rule_id?: string; rule?: string } | undefined
  return evidence?.explorer_rule_id && evidence.rule ? evidence.rule : signalLabel(alarm.signal)
}
const trendQuery = computed(() => {
  const alarm = selected.value
  if (!alarm) return contextQuery.value
  const start = Date.parse(alarm.opened_at)
  return {
    ...contextQuery.value, signal: alarm.signal, start: Number.isFinite(start) ? new Date(start-300000).toISOString() : undefined,
    end: Number.isFinite(start) ? new Date(start+300000).toISOString() : undefined,
  }
})
</script>
<template>
  <p class="subtitle">{{ assetName(currentAsset) || scope.equipment_id }} {{ t('· Alarm kanıtı ve operatör işlemleri') }}</p>
  <div class="stack">
    <p v-if="data.loading.value && !selected" class="notice" role="status">{{ t('Kalıcı alarm durumu okunuyor…') }}</p>
    <p v-if="data.error.value || liveError" class="notice error" role="alert">{{ t(data.error.value || liveError) }}</p>
    <p v-if="liveMessage" class="notice" role="status">{{ t(liveMessage) }}</p>
    <div class="columns">
      <section class="panel">
        <div class="panel-head"><div><h2>{{ t('Alarm geçmişi') }}</h2><p>{{ events.length }} {{ t('alarm · son durum') }}</p></div><button type="button" class="subtle" @click="data.refresh(); update()"><RefreshCw :size="14" />{{ t('Yenile') }}</button></div>
        <div v-if="events.length" class="table-wrap" tabindex="0" :aria-label="t('Alarm geçmişi')">
          <table>
            <thead><tr><th scope="col">Alarm</th><th scope="col">{{ t('Açılış (UTC)') }}</th><th scope="col">{{ t('Durum') }}</th><th scope="col">{{ t('Revizyon') }}</th></tr></thead>
            <tbody><tr v-for="alarm in events" :key="alarm.alarm_id" :class="{ 'selected-row': alarm.alarm_id === selected?.alarm_id }">
              <td><button type="button" class="row-select" @click="choose(alarm.alarm_id)">{{ alarmName(alarm) }} <ArrowRight :size="14" /></button></td>
              <td>{{ utc(alarm.opened_at) }}</td><td><span class="tag" :class="{ warn: alarm.state === 'open' }">{{ alarm.state === 'open' ? t('Açık') : alarm.state === 'retired' ? t('Tanım değişti') : 'Normal' }}</span><span v-if="alarm.acknowledged" class="small receive">{{ t('Alındı') }}</span></td><td>{{ alarm.revision }}</td>
            </tr></tbody>
          </table>
        </div>
        <p v-else-if="!data.loading.value" class="empty">{{ t('Bu ekipman için kayıtlı alarm yok.') }}</p>
      </section>
      <section v-if="selected" class="panel">
        <div class="panel-head"><div><h2>{{ alarmName(selected) }}</h2><p>{{ t('Alarm ayrıntısı') }}</p></div><Bell :size="18" class="muted" /></div>
        <div class="panel-pad stack">
          <dl class="ledger">
            <dt>{{ t('Alarm kimliği') }}</dt><dd><code>{{ selected.alarm_id }}</code></dd>
            <dt>{{ t('Açılış') }}</dt><dd>{{ utc(selected.opened_at) }} UTC</dd>
            <dt>{{ t('Kanıt revizyonu') }}</dt><dd>{{ selected.revision }}</dd>
            <dt>{{ t('Alındı') }}</dt><dd>{{ selected.acknowledged ? t('Evet') : t('Bekliyor') }}</dd>
            <dt>{{ t('Bakım vakası') }}</dt><dd><code>{{ selected.case_id || '—' }}</code></dd>
            <template v-if="selectedCase">
              <dt>{{ t('Sorumlu') }}</dt><dd>{{ selectedCase.owner_name }}</dd>
              <dt>{{ t('Bekleyen devir') }}</dt><dd>{{ selectedCase.pending_owner || '—' }}</dd>
              <dt>{{ t('Vaka durumu') }}</dt><dd>{{ selectedCase.state === 'closed' ? t('Kapalı') : t('Açık') }}</dd>
              <template v-if="selectedCase.details?.outcome"><dt>{{ t('Sonuç') }}</dt><dd>{{ selectedCase.details.outcome }}</dd></template>
            </template>
          </dl>
          <details v-if="selected.evidence"><summary>{{ t('Kaynak kanıtını göster') }}</summary><pre>{{ JSON.stringify(selected.evidence,null,2) }}</pre></details>
          <RouterLink class="button" :to="{ name: 'trend', query: trendQuery }">{{ t('Alarm aralığını Trend’de aç') }} <ArrowRight :size="14" /></RouterLink>
        </div>
        <form v-if="allowed.length" class="panel-footer action-form" @submit.prevent="sendAction">
          <label>{{ t('Operatör işlemi') }} <select v-model="action" required><option value="" disabled>{{ t('İşlem seçin') }}</option><option v-for="item in allowed" :key="item.value" :value="item.value">{{ t(item.label) }}</option></select></label>
          <label v-if="action === 'handover'">{{ t('Devralacak kullanıcı') }} <input v-model="to" required /></label>
          <label v-if="action === 'close_case'">{{ t('Bakım sonucu') }} <textarea v-model="outcome" required /></label>
          <label v-if="action">{{ t('İşlem notu') }} <input v-model="note" /></label>
          <button v-if="action" type="submit" class="primary" :disabled="submitting">{{ t(allowed.find(item => item.value === action)?.label || 'İşlemi kaydet') }}</button>
        </form>
        <p v-if="resultError" class="notice error" role="alert">{{ t(resultError) }}</p>
        <p v-if="resultMessage" class="notice" role="status">{{ t(resultMessage) }}</p>
      </section>
    </div>
    <section class="panel">
      <div class="panel-head"><div><h2>{{ t('Geçiş günlüğü') }}</h2><p>{{ checkpoint ? t('Akış sıra numarası {seq}', { seq: checkpoint.seq }) : t('Akış denetleniyor') }} {{ t('· 4 saniyede bir yenilenir') }}</p></div><ClipboardList :size="17" class="muted" /></div>
      <div v-if="transitions.length" class="table-wrap" tabindex="0" :aria-label="t('Geçiş günlüğü')">
        <table><thead><tr><th scope="col">{{ t('Sıra') }}</th><th scope="col">{{ t('Geçiş') }}</th><th scope="col">{{ t('Alarm kimliği') }}</th><th scope="col">{{ t('Zaman (UTC)') }}</th></tr></thead><tbody>
          <tr v-for="entry in transitions" :key="entry.seq"><td>{{ entry.seq }}</td><td>{{ t(eventLabel(entry.event_type || entry.kind || entry.transition)) }}</td><td><code>{{ entry.alarm_id || entry.payload?.alarm_id || entry.body?.alarm_id || '—' }}</code></td><td>{{ utc(entry.changed_at) }}</td></tr>
        </tbody></table>
      </div>
      <p v-else class="empty">{{ t('Görüntülenecek geçiş yok.') }}</p>
    </section>
    <Condition :scope="scope" />
    <Evidence :scope="scope" :alarm-id="selected?.alarm_id" />
  </div>
</template>
<style scoped>
.action-form { display: grid; gap: 12px; }
.row-select { background: none; border: 0; min-height: 30px; padding: 4px; color: var(--accent); justify-content: start; text-align: left; }
.selected-row { background: var(--tint); }
.receive { display: block; margin-top: 4px; color: var(--dim); }
pre { max-height: 260px; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; color: var(--dim); font-size: var(--text-xs); }
summary { cursor: pointer; font-size: var(--text-base); }
</style>
