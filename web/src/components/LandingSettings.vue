<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import { ChevronDown, ChevronUp, Plus, X } from 'lucide-vue-next'
import { ApiError, describeError } from '../api'
import { t } from '../i18n'
import { appearance, availableAppsKey, categories, iconLabels, icons, local, settingsKey, type Layout } from '../landing'
import { modules } from '../navigation'
import { language, type Language } from '../preferences'

const portal = inject(settingsKey)!
const available = inject(availableAppsKey)!
const draft = ref<Layout>()
const revision = ref(0)
const saving = ref(false)
const conflict = ref(false)
const notice = ref('')
const error = ref('')
const tab = ref<'content' | 'links' | 'modules'>('content')
const textLanguage = ref<Language>(language.value)
const addId = ref('')
const fields = [
  { id: 'overline', label: 'Üst başlık' }, { id: 'title', label: 'Ana başlık' }, { id: 'plants_label', label: 'Plants düğmesi' },
  { id: 'browse_label', label: 'Katalog düğmesi' }, { id: 'atlas_label', label: 'Atlas kartı başlığı' },
] as const
const known = computed(() => {
  const items = new Map(modules.filter(m => m.id !== 'dashboard').map(m => [String(m.id), t(m.label)]))
  items.set('admin', t('Yönetim'))
  for (const app of available.value) items.set(app.id, app.label)
  for (const id of [...Object.keys(draft.value?.modules || {}), ...(draft.value?.quick_links || [])]) {
    if (!items.has(id)) items.set(id, id)
  }
  return [...items].map(([id, name]) => ({ id, name }))
})
const candidates = computed(() => known.value.filter(app => !draft.value?.quick_links.includes(app.id)))
function reset() {
  if (!portal.revision.value) return
  draft.value = JSON.parse(JSON.stringify(portal.layout.value))
  revision.value = portal.revision.value
  conflict.value = false; error.value = ''; notice.value = ''
}
watch(portal.revision, () => { if (!draft.value) reset() }, { immediate: true })
function setIcon(id: string, event: Event) {
  if (!draft.value) return
  const icon = (event.target as HTMLSelectElement).value as keyof typeof icons
  draft.value.modules[id] = { ...appearance(draft.value, id), icon }
}
function setCategory(id: string, event: Event) {
  if (!draft.value) return
  const old = appearance(draft.value, id)
  draft.value.modules[id] = { ...old, category: { ...old.category, [textLanguage.value]: (event.target as HTMLInputElement).value } }
}
function move(index: number, by: number) {
  const links = draft.value!.quick_links
  const [item] = links.splice(index, 1)
  links.splice(index + by, 0, item)
}
function add() {
  if (draft.value && candidates.value.some(item => item.id === addId.value)) draft.value.quick_links.push(addId.value)
  addId.value = ''
}
async function reload() { await portal.refresh(); if (portal.status.value === 'online') reset() }
async function save() {
  if (!draft.value || saving.value) return
  saving.value = true; notice.value = ''; error.value = ''
  try {
    revision.value = await portal.save(draft.value, revision.value)
    notice.value = 'Ana sayfa ayarları kaydedildi.'
  } catch (e) {
    conflict.value = e instanceof ApiError && e.status === 409
    error.value = conflict.value ? 'Ayarlar başka bir oturumda değişti. Güncel ayarları yükleyin.' : describeError(e)
  } finally { saving.value = false }
}
</script>
<template>
  <section class="panel landing-settings">
    <div v-if="!draft" class="panel-pad" role="status">{{ t(portal.status.value === 'offline' ? 'Sunucu ile bağlantı kurulamadı.' : 'Denetleniyor…') }}
      <button type="button" @click="portal.refresh">{{ t('Yeniden dene') }}</button>
    </div>
    <form v-else class="panel-pad" @submit.prevent="save">
      <div class="editor-switches">
        <div class="editor-tabs" role="group" :aria-label="t('Düzenlenecek bölüm')">
          <button v-for="section in (['content','links','modules'] as const)" :key="section" type="button" :aria-pressed="tab === section" @click="tab=section">
            {{ t({content:'Orta alan',links:'Hızlı bağlantılar',modules:'Modüller'}[section]) }}
          </button>
        </div>
        <label v-if="tab !== 'links'">{{ t('İçerik dili') }}
          <select v-model="textLanguage" :aria-label="t('İçerik dili')"><option value="en">English</option><option value="tr">Türkçe</option></select>
        </label>
      </div>
      <div v-if="tab === 'content'" class="editor-fields">
        <label v-for="field in fields" :key="field.id">{{ t(field.label) }}
          <input v-model.trim="draft[field.id][textLanguage]" required maxlength="48" />
        </label>
        <div class="editor-checks">
          <label><input v-model="draft.show_plants" type="checkbox" />{{ t('Plants düğmesini göster') }}</label>
          <label><input v-model="draft.animation" type="checkbox" />{{ t('Ağ ve karakter animasyonu') }}</label>
        </div>
      </div>
      <div v-else-if="tab === 'links'" class="editor-links">
        <div class="editor-options">
          <label>{{ t('Görünüm') }}<select v-model="draft.quick_style" :aria-label="t('Görünüm')"><option value="chips">{{ t('Düğmeler') }}</option><option value="rows">{{ t('Liste') }}</option></select></label>
          <label>{{ t('Hizalama') }}<select v-model="draft.quick_align" :aria-label="t('Hizalama')"><option value="start">{{ t('Sol') }}</option><option value="center">{{ t('Orta') }}</option></select></label>
        </div>
        <ol><li v-for="(id,i) in draft.quick_links" :key="id"><span>{{ known.find(item => item.id === id)?.name }}</span>
          <button type="button" :aria-label="t('Yukarı taşı') + ' · ' + id" :disabled="!i" @click="move(i,-1)"><ChevronUp :size="15"/></button>
          <button type="button" :aria-label="t('Aşağı taşı') + ' · ' + id" :disabled="i === draft.quick_links.length-1" @click="move(i,1)"><ChevronDown :size="15"/></button>
          <button type="button" :aria-label="t('Kaldır') + ' · ' + id" @click="draft.quick_links.splice(i,1)"><X :size="15"/></button>
        </li></ol>
        <div v-if="candidates.length" class="editor-options">
          <label>{{ t('Hızlı bağlantı ekle') }}<select v-model="addId" :aria-label="t('Hızlı bağlantı ekle')"><option disabled value="">{{ t('Modül seçin') }}</option><option v-for="app in candidates" :key="app.id" :value="app.id">{{ app.name }}</option></select></label>
          <button type="button" :disabled="!addId" @click="add"><Plus :size="15"/>{{ t('Ekle') }}</button>
        </div>
      </div>
      <div v-else class="editor-modules">
        <datalist id="portal-categories"><option v-for="name in new Set([...categories, ...Object.values(draft.modules).map(style=>style.category)].map(cat=>cat[textLanguage]))" :key="name" :value="name"/></datalist>
        <div v-for="app in known" :key="app.id" class="editor-module">
          <strong><component :is="icons[appearance(draft,app.id).icon]" :size="19"/>{{ app.name }}</strong>
          <label>{{ t('İkon') }}<select :value="appearance(draft,app.id).icon" :aria-label="app.name + ' · ' + t('İkon')" @change="setIcon(app.id,$event)">
            <option v-for="(_,key) in icons" :key="key" :value="key">{{ local(iconLabels[key]) }}</option>
          </select></label>
          <label>{{ t('Kategori') }}<input :aria-label="app.name + ' · ' + t('Kategori')" :value="appearance(draft,app.id).category[textLanguage]" list="portal-categories" required maxlength="48" @input="setCategory(app.id,$event)"/></label>
        </div>
      </div>
      <footer>
        <button class="primary" type="submit" :disabled="saving || conflict">{{ t('Kaydet') }}</button>
        <button v-if="conflict" type="button" @click="reload">{{ t('Güncel ayarları yükle') }}</button>
        <span v-if="notice" role="status">{{ t(notice) }}</span><span v-if="error" role="alert">{{ t(error) }}</span>
      </footer>
    </form>
  </section>
</template>
<style scoped>
.landing-settings { max-width:980px; }
.editor-switches,.editor-tabs,.editor-options,.editor-checks,.landing-settings footer { display:flex; gap:12px; flex-wrap:wrap; align-items:center; }
.editor-switches { justify-content:space-between; margin-bottom:22px; }
.editor-switches > label { display:flex; align-items:center; gap:8px; }
.editor-tabs { gap:4px; }
.editor-tabs button[aria-pressed=true] { border-color:var(--accent); background:var(--tint); }
.editor-fields { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,245px),1fr)); gap:16px; }
.editor-checks { align-items:flex-start; flex-direction:column; justify-content:center; }
.editor-checks label { display:flex; align-items:center; gap:9px; }
.editor-checks input { min-height:0; width:18px; height:18px; }
.editor-links { max-width:650px; }
.editor-options { align-items:end; }
.editor-links ol { padding:0; list-style:none; }
.editor-links li,.editor-module { border-bottom:1px solid var(--line); padding:8px 0; display:flex; gap:5px; align-items:center; }
.editor-links li span { flex:1; }
.editor-links li button { padding:5px; min-height:32px; }
.editor-module { display:grid; grid-template-columns:minmax(110px,1fr) repeat(2,minmax(0,1fr)); gap:14px; }
.editor-module strong { display:flex; align-items:center; gap:8px; }
.editor-module strong svg { color:var(--accent); flex:none; }
.landing-settings footer { padding-top:20px; margin-top:18px; border-top:1px solid var(--line); }
@media(max-width:560px){.editor-module {grid-template-columns:repeat(2,minmax(0,1fr));}.editor-module strong{grid-column:1/-1}}
</style>
