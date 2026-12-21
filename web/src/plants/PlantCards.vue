<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ApiError, describeError } from '../api'
import { message, t, type Message } from '../i18n'
import type { PlatformSite } from '../platform'
import { cardRequest, type CardResult, type PlantCard, type PlantEntry } from './cards'
import PlantCardTile from './PlantCardTile.vue'
import PlantCardEditor from './PlantCardEditor.vue'

const props = defineProps<{ sites: PlatformSite[]; entries: PlantEntry[] }>()
type Slot = { admin: boolean; loaded: boolean; busy: boolean; card: PlantCard | null; error: string }
const slots = reactive(new Map<string, Slot>())
const pending = new Map<string, AbortController>()
const editing = ref('')
const status = ref<Message>()
const listed = computed(() => props.entries.flatMap(entry => {
  const state = slots.get(entry.site.id)
  return state ? [{ entry, state }] : []
}))
const cards = computed(() => listed.value.flatMap(row => row.state.card ? [{ ...row, card: row.state.card }] : []))
const active = computed(() => cards.value.filter(row => row.card.active))
const inactive = computed(() => cards.value.filter(row => row.state.admin && !row.card.active))
const failures = computed(() => listed.value.filter(row => row.state.error))
const loading = computed(() => listed.value.some(row => !row.state.loaded && !row.state.error))
const editor = computed(() => active.value.find(row => row.state.admin && row.entry.site.id === editing.value))

async function update(site: string, path = '', data?: unknown) {
  const slot = slots.get(site)
  if (!slot || slot.busy) return false
  const controller = new AbortController()
  pending.set(site, controller)
  slot.busy = true
  slot.error = ''
  try {
    const result = await cardRequest<CardResult>(site, path, data === undefined ? 'GET' : 'PUT', data, controller.signal)
    if (controller.signal.aborted) return false
    slot.card = result.card
    slot.loaded = true
    return true
  } catch (cause) {
    if (!controller.signal.aborted) {
      slot.error = describeError(cause)
      if (cause instanceof ApiError && [403, 404].includes(cause.status)) slot.card = null
    }
    return false
  } finally {
    if (pending.get(site) === controller) {
      pending.delete(site)
      slot.busy = false
    }
  }
}
watch(() => props.sites.map(site => [site.id, site.roles.includes('admin')] as const), sites => {
  const permitted = new Map(sites)
  for (const [id, slot] of slots) {
    if (permitted.get(id) === slot.admin) continue
    pending.get(id)?.abort()
    pending.delete(id)
    slots.delete(id)
    if (editing.value === id) editing.value = ''
  }
  for (const [id, admin] of sites) {
    if (slots.has(id)) continue
    slots.set(id, { admin, loaded: false, busy: false, card: null, error: '' })
    void update(id)
  }
}, { immediate: true })
function refreshVisible() {
  if (document.hidden) return
  for (const id of slots.keys()) if (id !== editing.value) void update(id)
}
let timer: number
onMounted(() => {
  timer = window.setInterval(refreshVisible, 60000)
  document.addEventListener('visibilitychange', refreshVisible)
})
onBeforeUnmount(() => {
  window.clearInterval(timer)
  document.removeEventListener('visibilitychange', refreshVisible)
  pending.forEach(controller => { controller.abort() })
})

async function visibility(entry: PlantEntry, card: PlantCard, visible: boolean) {
  const saved = await update(entry.site.id, '/visibility', { active: visible, revision: card.revision })
  if (saved) status.value = message(visible ? '{name} kartı etkinleştirildi.' : '{name} kartı kaldırıldı.', { name: entry.name })
}
function receive(card: PlantCard | null) {
  const slot = slots.get(editing.value)
  if (slot) slot.card = card
  if (!card?.active) editing.value = ''
}
</script>
<template>
  <section v-if="entries.length" class="plant-gallery" aria-labelledby="plant-card-heading">
    <h2 id="plant-card-heading">{{ t('Tesis kartları') }}</h2>
    <p v-if="loading" role="status" class="muted">{{ t('Kartlar yükleniyor…') }}</p>
    <div v-if="active.length" class="plant-card-grid">
      <PlantCardTile v-for="{ entry, state, card } in active" :key="entry.site.id" :entry="entry" :card="card"
        :admin="state.admin" :busy="state.busy" @edit="editing = entry.site.id"
        @remove="visibility(entry, card, false)"
        @react="(kind, selected) => update(entry.site.id, '/reactions/' + kind, { selected })"/>
    </div>
    <p v-else-if="!loading && !failures.length" class="muted">{{ t('Etkin tesis kartı yok.') }}</p>
    <div v-for="{ entry, state } in failures" :key="entry.site.id" class="notice error" role="alert">
      {{ entry.name }} · {{ t(state.error) }}
      <button type="button" :disabled="state.busy" @click="update(entry.site.id)">{{ t('Kartı yenile') }}</button>
    </div>
    <details v-if="inactive.length" class="inactive-cards">
      <summary>{{ t('Devre dışı kartlar') }} ({{ inactive.length }})</summary>
      <div v-for="{ entry, state, card } in inactive" :key="entry.site.id">
        <span>{{ entry.name }}</span>
        <button type="button" :disabled="state.busy" @click="visibility(entry, card, true)">{{ t('Yeniden etkinleştir') }}</button>
      </div>
    </details>
    <p v-if="status" class="card-status" role="status">{{ t(status) }}</p>
    <PlantCardEditor v-if="editor" :key="editor.entry.site.id" :entry="editor.entry" :card="editor.card"
      @change="receive" @close="editing = ''"/>
  </section>
</template>
<style scoped>
.plant-gallery {margin-top:24px}
.plant-gallery > h2 {margin-bottom:12px;font-size:var(--text-lg);letter-spacing:-.025em}
.plant-card-grid {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:12px}
.inactive-cards {margin-top:16px;border-top:1px solid var(--line);padding-top:12px;color:var(--dim);font-size:var(--text-base)}
.inactive-cards summary {cursor:pointer}
.inactive-cards div {display:flex;align-items:center;justify-content:space-between;gap:12px;padding:7px 0}
.inactive-cards button,.notice button {font-size:var(--text-sm);min-height:32px}
.card-status {margin-top:8px;color:var(--dim);font-size:var(--text-base)}
@media(max-width:730px){.plant-card-grid {grid-template-columns:minmax(0,1fr)}}
</style>
