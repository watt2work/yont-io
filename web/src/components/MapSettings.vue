<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import { Check } from 'lucide-vue-next'
import { ApiError, describeError } from '../api'
import { useLoad } from '../context'
import { generationUnits, readCatalog, technologies, technologyColor, technologyName } from '../fleetMap'
import { t } from '../i18n'
import { settingsKey } from '../landing'
import type { PlatformSite } from '../platform'

const props = defineProps<{ sites: PlatformSite[] }>()
const portal = inject(settingsKey)!
const available = useLoad(signal => Promise.all(props.sites.map(s => readCatalog(s.id,signal))))
const draft = ref<Record<string,string>>({}), version = ref(0), dirty = ref(false), saving = ref(false), notice = ref(''), conflict = ref(false)
const newTechnology = ref('')
function addTechnology() {
  const key = newTechnology.value.trim()
  if (!key || categories.value.includes(key)) return
  change(key,technologyColor(key,{})); newTechnology.value = ''
}
const categories = computed(() => [...new Set([...Object.keys(technologies),...Object.keys(draft.value),
  ...(available.data.value || []).flatMap(s => generationUnits(s.id,s.id,s.assets).map(u => u.technology))])])
function loadColors() {
  draft.value = { ...portal.mapColors.value }; version.value = portal.mapRevision.value
  dirty.value = false; notice.value = ''; conflict.value = false
}
watch(portal.mapRevision,() => { if (!dirty.value) loadColors() },{immediate:true})
function change(key: string, color: string) {
  draft.value = { ...draft.value,[key]:color }
  dirty.value = true; notice.value = ''
}
function reset(key: string) {
  const copy = { ...draft.value }; delete copy[key]; draft.value = copy
  dirty.value = true; notice.value = ''
}
async function save() {
  if (!version.value || saving.value) return
  saving.value = true
  try {
    version.value = await portal.saveColors(draft.value,version.value)
    dirty.value = false; conflict.value = false; notice.value = 'Harita renkleri kaydedildi.'
  } catch (error) {
    notice.value = describeError(error)
    if (error instanceof ApiError && error.status === 409) { conflict.value = true; await portal.refresh() }
  } finally { saving.value = false }
}
async function reload() { await portal.refresh(); loadColors() }
</script>

<template>
  <section class="panel map-palette">
    <form class="panel-pad" @submit.prevent="save">
      <div class="palette-list"><div v-for="key in categories" :key="key" class="palette-row">
        <label><input type="color" :value="technologyColor(key,draft)" :aria-label="technologyName(key)" @input="change(key,($event.target as HTMLInputElement).value)"/><span>{{ technologyName(key) }}</span></label>
        <code>{{ technologyColor(key,draft) }}</code>
        <button v-if="Object.hasOwn(draft,key)" type="button" class="subtle" @click="reset(key)">{{ t('Varsayılan') }}</button>
      </div></div>
      <div class="palette-add"><input v-model="newTechnology" :aria-label="t('Teknoloji anahtarı')" :placeholder="t('Teknoloji anahtarı')" maxlength="64" @keydown.enter.prevent="addTechnology"/><button type="button" :disabled="!newTechnology.trim() || categories.includes(newTechnology.trim())" @click="addTechnology">{{ t('Kategori ekle') }}</button></div>
      <p v-if="notice" role="status" class="notice">{{ t(notice) }}</p>
      <p v-if="available.data.value?.some(s => s.error)" class="notice">{{ t('Bazı tesislere şu anda erişilemiyor.') }}</p>
      <div class="palette-actions"><button type="submit" class="primary" :disabled="!dirty || !version || saving || conflict"><Check :size="15"/>{{ t('Kaydet') }}</button>
        <button v-if="conflict || !version" type="button" @click="reload">{{ t('Güncel renkleri yükle') }}</button></div>
    </form>
  </section>
</template>

<style scoped>
.map-palette { max-width: 780px; }
.palette-list { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,265px),1fr)); gap: 0 25px; }
.palette-row { display:flex; align-items:center; gap:9px; min-height:51px; border-bottom:1px solid var(--line); }
.palette-row label { display:flex; flex:1; align-items:center; gap:9px; font-size:var(--text-md); color:var(--text); }
.palette-row input { cursor:pointer; width:35px; height:30px; padding:2px; min-height:0; }
.palette-row code { color:var(--dim); font-size:var(--text-xs); }
.palette-row button { font-size:var(--text-xs); min-height:28px; padding:3px; }
.palette-add { display:flex; align-items:center; flex-wrap:wrap; gap:8px; margin-top:16px; }
.palette-actions { display:flex; gap:12px; margin-top:20px; }
</style>
