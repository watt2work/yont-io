<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { describeError, identity, request, session } from '../api'
import { language } from '../preferences'
import { tr, type Row } from './model'

const props = defineProps<{ row: Row }>()
type Queue = 'routine' | 'engineering' | 'instrumentation' | 'shift_lead'
type Basis = 'critical' | 'expert' | 'shadow' | 'awaiting_review'
type ContextItem = 'pad_trend' | 'peer_c' | 'load_mw'
type Check = { kind: 'calibration' | 'quality' | 'context' | 'no_readings'; sources: string[]; missing?: ContextItem[] }
type Snapshot = { ref: string; revision: number; packet: { severity: string; readings: { id: string; signal: string; value: number; unit: string }[] };
  handoff: { queue: Queue | null; basis: Basis; measurement_checks: Check[] };
  proposal: { queue: Queue; mode: string; model_queue?: Queue | null } | null; review: { queue: Queue; reason: string; outcome: string; outcome_status?: 'unknown'|'confirmed'; outcome_reference?: string; hypothesis?: string } | null;
  common_use: boolean; cachyos_transfer: boolean }
const labels: Record<Queue, [string, string]> = {
  routine: ['Routine review', 'Rutin inceleme'], engineering: ['Engineering', 'Mühendislik'],
  instrumentation: ['Instrumentation', 'Ölçü ve kontrol'], shift_lead: ['Shift lead', 'Vardiya sorumlusu'],
}
const basisLabels: Record<Basis, [string, string]> = {
  critical: ['Critical escalation', 'Kritik alarm devri'], expert: ['Expert decision', 'Uzman kararı'],
  shadow: ['Shadow recommendation', 'Gölge öneri'], awaiting_review: ['Awaiting review', 'İnceleme bekliyor'],
}
const checkLabels: Record<Check['kind'], [string, string]> = {
  calibration: ['Verify calibration records', 'Kalibrasyon kayıtlarını doğrula'],
  quality: ['Verify reading quality', 'Ölçüm kalitesini doğrula'],
  context: ['Complete the measurement context', 'Eksik ölçüm bilgilerini tamamla'],
  no_readings: ['Obtain the missing readings', 'Eksik ölçümleri temin et'],
}
const contextLabels: Record<ContextItem, [string, string]> = {
  pad_trend: ['pad readings at two distinct times', 'iki farklı zamandaki pad ölçümleri'],
  peer_c: ['neighbouring pad temperature', 'komşu pad sıcaklığı'], load_mw: ['unit load', 'ünite yükü'],
}
const snapshot = ref<Snapshot>(), busy = ref(false), error = ref(''), reason = ref(''), outcome = ref('')
const queue = ref<Queue>('routine'), common = ref(false), transfer = ref(false)
const queueEdited = ref(false)
const outcomeStatus = ref<'unknown'|'confirmed'>('unknown'), outcomeRef = ref(''), hypothesis = ref('')
const siteRoles = ref<string[]>([])
const hosted = computed(() => Boolean(identity.value?.site_catalog || identity.value?.simulation === 'fleet-demo'))
const roles = computed(() => hosted.value ? siteRoles.value : session.value?.roles ?? [])
const permitted = computed(() => !hosted.value || roles.value.includes('admin'))
onMounted(async () => {
  if (!hosted.value) return
  try { const me = await request<{roles:string[]}>('/session','GET',undefined,abort.signal,props.row.site_id); siteRoles.value=me.roles }
  catch { siteRoles.value=[] }
})
const path = '/hydro-cases/C01/alarms/' + props.row.alarm_id
const abort = new AbortController()
const field = ref<{ id:string; fact:string; source:{title:string; url:string; locator:string} }[]>()
async function loadField() {
  const lang = language.value
  try {
    const response = await request<{facts:NonNullable<typeof field.value>}>(path + '/references?language=' + lang,'GET',undefined,abort.signal,props.row.site_id)
    if (!abort.signal.aborted && lang === language.value) field.value = response.facts
  } catch (e) { if (!abort.signal.aborted) error.value = describeError(e) }
}
watch(language, () => { if (field.value) void loadField() })
onBeforeUnmount(() => abort.abort())
async function downloadExport() {
  if (!snapshot.value || busy.value) return
  busy.value=true
  try {
    const record=await request<{sha256:string;data:unknown}>(path+'/export','POST',{revision:snapshot.value.revision},abort.signal,props.row.site_id)
    const url=URL.createObjectURL(new Blob([JSON.stringify(record)+'\n'],{type:'application/json'}))
    const link=document.createElement('a');link.href=url;link.download='C01-'+record.sha256+'.json';link.click()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  } catch(e) { if(!abort.signal.aborted) error.value=describeError(e) }
  finally {busy.value=false}
}
async function update(suffix = '', method = 'POST', data?: unknown) {
  busy.value = true
  error.value = ''
  try {
    const next = await request<Snapshot>(path + suffix, method, data, abort.signal, props.row.site_id)
    if (abort.signal.aborted) return
    const opening = !snapshot.value
    snapshot.value = next
    if (opening || suffix === '/review') {
      queueEdited.value = false
      reason.value = next.review?.reason ?? ''
      outcome.value = next.review?.outcome ?? ''
      outcomeStatus.value = next.review?.outcome_status ?? 'unknown'
      outcomeRef.value = next.review?.outcome_reference ?? ''
      hypothesis.value = next.review?.hypothesis ?? ''
    }
    if (!queueEdited.value) queue.value = next.handoff.queue ?? 'instrumentation'
    if (opening || suffix === '/rights') {
      common.value = next.common_use
      transfer.value = next.cachyos_transfer
    }
  } catch (e) {
    if (!abort.signal.aborted) error.value = describeError(e)
  } finally { busy.value = false }
}
</script>

<template>
  <section v-if="permitted && (row.signal === 'bearing_temperature' || row.signal.startsWith('hm_pad_') || row.signal === 'hm_bearing_coolant_flow')">
    <button v-if="!snapshot" type="button" :disabled="busy" @click="update()">{{ tr('Open C01 bearing review', 'C01 yatak incelemesini aç') }}</button>
    <template v-else>
      <h3>{{ tr('C01 bearing review', 'C01 yatak incelemesi') }}</h3>
      <p>{{ tr('Readings available at decision time', 'Karar anında erişilebilir ölçümler') }} · {{ snapshot.packet.readings.length }}</p>
      <ul v-if="snapshot.packet.readings.length">
        <li v-for="r in snapshot.packet.readings" :key="r.id">{{ r.id }} · {{ r.signal }} · {{ r.value }} {{ r.unit }}</li>
      </ul>
      <button type="button" :disabled="busy" @click="update('/advisory?language=' + language)">{{ tr('Request shadow recommendation', 'Gölge değerlendirme iste') }}</button>
      <button type="button" @click="loadField">{{ tr('Read field references', 'Saha kaynaklarını oku') }}</button>
      <ul v-if="field"><li v-for="f in field" :key="f.id">{{ f.fact }} <a :href="f.source.url" target="_blank" rel="noopener noreferrer">{{ f.source.title }}</a> · {{ f.source.locator }}</li></ul>
      <section :aria-label="tr('Case handoff', 'Vaka devri')" aria-live="polite">
        <p><strong>{{ tr('Primary review queue', 'Birincil inceleme kuyruğu') }}</strong>
          <template v-if="snapshot.handoff.queue"> · {{ tr(...labels[snapshot.handoff.queue]) }}</template>
          · {{ tr(...basisLabels[snapshot.handoff.basis]) }}</p>
        <p v-if="snapshot.proposal?.model_queue">{{ tr('Model recommendation', 'Model önerisi') }} · {{ tr(...labels[snapshot.proposal.model_queue]) }}</p>
        <p v-if="snapshot.proposal && (snapshot.proposal.queue !== snapshot.handoff.queue || (snapshot.proposal.model_queue && snapshot.proposal.queue !== snapshot.proposal.model_queue))">
          {{ tr('Site shadow recommendation', 'Tesisin gölge önerisi') }} · {{ tr(...labels[snapshot.proposal.queue]) }}</p>
        <p v-if="snapshot.proposal && !('model_queue' in snapshot.proposal)">{{ tr('The earlier record contains only the site recommendation.', 'Önceki kayıtta yalnızca tesis önerisi saklandı.') }}</p>
        <template v-if="snapshot.handoff.measurement_checks.length">
          <strong>{{ tr('Measurement checks at decision time', 'Karar anındaki ölçüm kontrolleri') }}</strong>
          <ul><li v-for="check in snapshot.handoff.measurement_checks" :key="check.kind">
            {{ tr(...checkLabels[check.kind]) }}<template v-if="check.sources.length"> · {{ check.sources.join(', ') }}</template><template v-if="check.missing?.length"> · {{ check.missing.map(key => tr(...contextLabels[key])).join(', ') }}</template>
          </li></ul>
        </template>
      </section>
      <form v-if="roles.includes('maintenance') || roles.includes('admin')" @submit.prevent="update('/review', 'PUT', { revision: snapshot.revision, queue, reason, outcome, outcome_status:outcomeStatus, outcome_reference:outcomeRef, hypothesis })">
        <label>{{ tr('Reviewed queue', 'Uzmanın seçtiği kuyruk') }}
          <select v-model="queue" @change="queueEdited = true"><option v-for="(names, id) in labels" :key="id" :value="id" :disabled="snapshot.packet.severity === 'critical' && id !== 'shift_lead'">{{ tr(...names) }}</option></select>
        </label>
        <label>{{ tr('Reason for the decision', 'Kararın gerekçesi') }}<textarea v-model.trim="reason" required minlength="3" maxlength="1200" /></label>
        <label>{{ tr('Possible cause', 'Olası neden') }}<textarea v-model.trim="hypothesis" maxlength="800" /></label>
        <label>{{ tr('Maintenance outcome status', 'Bakım sonucu durumu') }}<select v-model="outcomeStatus"><option value="unknown">{{ tr('Unknown', 'Bilinmiyor') }}</option><option value="confirmed">{{ tr('Confirmed', 'Doğrulandı') }}</option></select></label>
        <label v-if="outcomeStatus === 'confirmed'">{{ tr('Maintenance record reference', 'Bakım kaydı referansı') }}<input v-model.trim="outcomeRef" required maxlength="240" /></label>
        <label>{{ tr('Maintenance outcome or outstanding check', 'Bakım sonucu veya beklenen kontrol') }}<textarea v-model.trim="outcome" required minlength="3" maxlength="1200" /></label>
        <button type="submit" :disabled="busy">{{ tr('Save expert review', 'Uzman incelemesini kaydet') }}</button>
      </form>
      <form v-if="roles.includes('admin')" @submit.prevent="update('/rights', 'PUT', { revision: snapshot.revision, common_use: common, cachyos_transfer: transfer })">
        <label><input v-model="common" type="checkbox" />{{ tr('Permit shared model training', 'Ortak model eğitimine izin ver') }}</label>
        <label><input v-model="transfer" type="checkbox" />{{ tr('Permit transfer to CachyOS', 'CachyOS’a aktarıma izin ver') }}</label>
        <button type="submit" :disabled="busy">{{ tr('Save training permissions', 'Eğitim izinlerini kaydet') }}</button>
      </form>
      <button type="button" v-if="roles.includes('admin') && snapshot.review && snapshot.common_use && snapshot.cachyos_transfer" :disabled="busy" @click="downloadExport">{{ tr('Download reviewed training case', 'Onaylı eğitim vakasını indir') }}</button>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
button, select, textarea { min-height: 44px; }
label { display: flex; align-items: center; flex-wrap: wrap; gap: .5rem; min-height: 44px; }
textarea, select { max-width: 100%; }
</style>
