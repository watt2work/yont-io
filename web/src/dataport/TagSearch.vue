<script setup lang="ts">
import { Button, RequestErrorNotice } from '../ui'
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { Bookmark, ChevronDown, ListFilter, Search, X } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import { queryList } from '../explorer/model'
import { request, requestFailure, session, type RequestFailure } from '../api'
import { t } from '../i18n'
import { fields, modes, tagContext, tagKey, type Field, type Filters, type MatchMode, type SavedSearch, type SelectedTag, type Site, type Tag } from './model'

const props = defineProps<{ sites: Site[]; searches: SavedSearch[]; libraryReady: boolean }>()
const chosen = defineModel<SelectedTag[]>({ required: true })
const emit = defineEmits<{ reload: [] }>()
const route = useRoute()
const keys = Object.keys(fields) as Field[]
function filterForm(values: Filters = {}) {
  return Object.fromEntries(keys.map(key => [key, { text: '', mode: 'contains', ...values[key] }])) as Record<Field,{ text: string; mode: MatchMode }>
}
const form = ref(filterForm())
for (const [field, param] of [['name','signal'], ['equipment','equipment'], ['source','source']] as const) {
  const text = route.query[param]
  if (typeof text === 'string' && text) form.value[field] = { text, mode: 'exact' }
}
const advanced = ref(keys.slice(1).some(k => form.value[k].text))
const linkedSite = typeof route.query.site === 'string' ? route.query.site : ''
const database = ref(session.value?.sites.includes(linkedSite) ? linkedSite : '')
const dbNames = ref<Record<string,string>>({})
const filters = computed<Filters>(() => Object.fromEntries(keys.filter(k => form.value[k].text)
  .map(k => [k, { ...form.value[k] }])))
const visibleFields = computed(() => advanced.value ? keys : keys.slice(0, 1))
// Explorer links identify an exact permitted tag in this site's search results.
let linkedTagId = typeof route.query.tag === 'string' ? route.query.tag : ''
const linkedIds = queryList(route.query.tags).slice(0,64)
let selectLinkedIds = linkedIds.length>0
const hits = shallowRef<SelectedTag[]>([])
const selectedKeys = computed(() => new Set(chosen.value.map(tagKey)))
const next = shallowRef<Site[]>([])
let selectLinkedTag = Boolean(route.query.site && route.query.equipment && route.query.signal && route.query.source)
const positions = new Map<string,Pick<Tag, 'name'|'equipment_id'|'source'|'id'>>()
const failures = shallowRef<{site: Site; error: RequestFailure}[]>([])
const busy = ref(false)
let controller: AbortController | undefined
async function load(sites: Site[], signal: AbortSignal) {
  busy.value = true
  const batches = await Promise.all(sites.map(async site => {
    try {
      const r = await request<{ database: string; tags: Tag[]; more: boolean }>('/dataport/tags', 'POST',
        { filters: filters.value, after:positions.get(site.id), ...(linkedIds.length ? {ids:linkedIds,limit:64} : {}) }, signal, site.id)
      return { site, ...r }
    } catch (error) {
      return { site, error: requestFailure(error) }
    }
  }))
  if (signal.aborted) return
  const attempted = new Set(sites.map(site => site.id))
  const more = next.value.filter(site => !attempted.has(site.id))
  const failed = failures.value.filter(item => !attempted.has(item.site.id))
  const added: SelectedTag[] = []
  for (const batch of batches) {
    if ('tags' in batch && batch.tags) {
      dbNames.value[batch.site.id] = batch.database
      added.push(...batch.tags.map(tag => ({ ...tag, site: batch.site.id, plant: batch.site.name, database: batch.database })))
      const last = batch.tags.at(-1)
      if (batch.more && last) {
        const { name, equipment_id, source, id } = last
        positions.set(batch.site.id, { name, equipment_id, source, id })
        more.push(batch.site)
      }
    } else failed.push({ site:batch.site, error:batch.error! })
  }
  failures.value = failed
  next.value = more
  hits.value = [...hits.value, ...added]
  if (selectLinkedIds && batches.some(batch => batch.site.id === linkedSite && 'tags' in batch)) {
    chosen.value = added.filter(tag => tag.site === linkedSite && linkedIds.includes(tag.id))
    selectLinkedIds = false
  }
  if (selectLinkedTag && batches.some(batch => batch.site.id === linkedSite && 'tags' in batch)) {
    selectLinkedTag = false
    const linked = added.find(tag => tag.site === route.query.site && tag.equipment_id === route.query.equipment &&
      tag.name === route.query.signal && tag.source === route.query.source)
    if (linked) chosen.value = [linked]
  }
  if (linkedTagId) {
    const match = added.find(tag => tag.id === linkedTagId && tag.site === route.query.site)
    if (match) {
      if (!chosen.value.some(tag => tagKey(tag) === tagKey(match))) chosen.value = [...chosen.value, match]
      linkedTagId = ''
    }
  }
  busy.value = false
}
watch(() => JSON.stringify([props.sites.map(s => s.id), database.value, filters.value]), (_, __, cleanup) => {
  const abort = new AbortController()
  controller = abort
  positions.clear()
  hits.value = []; next.value = []; failures.value = []; busy.value = true
  const timer = window.setTimeout(() => void load(props.sites.filter(s => !database.value || s.id === database.value), abort.signal), 160)
  cleanup(() => { clearTimeout(timer); abort.abort() })
}, { immediate: true, flush: 'sync' })
function loadPages(sites: Site[]) {
  if (controller && !busy.value) void load(sites, controller.signal)
}
function toggle(tag: SelectedTag) {
  if (selectedKeys.value.has(tagKey(tag))) chosen.value = chosen.value.filter(item => tagKey(item) !== tagKey(tag))
  else if (chosen.value.length < 64) chosen.value = [...chosen.value, tag]
}
const title = ref(''), visibility = ref<'personal'|'shared'>('personal'), savedId = ref('')
const saving = ref(false), message = ref('')
const saveError = shallowRef<{ title: string; failure: RequestFailure }>()
const available = computed(() => props.searches.filter(item => !item.site || props.sites.some(s => s.id === item.site)))
const saved = computed(() => available.value.find(item => item.id === savedId.value))
const saveAbort = new AbortController()
onBeforeUnmount(() => saveAbort.abort())
function applySaved() {
  if (!saved.value) return
  form.value = filterForm(saved.value.filters)
  database.value = saved.value.site || ''
  advanced.value = keys.slice(1).some(k => form.value[k].text)
  chosen.value = []
  message.value = 'Kayıtlı arama uygulandı.'
  saveError.value = undefined
}
async function save() {
  const name = title.value.trim()
  if (!name || saving.value) return
  saving.value = true; message.value = ''; saveError.value = undefined
  try {
    const item = await request<{ id: string }>('/session/dataport/searches', 'POST',
      { name, visibility: visibility.value, site: database.value || null, filters: filters.value }, saveAbort.signal)
    savedId.value = item.id; title.value = ''; message.value = 'Arama kaydedildi.'
    emit('reload')
  } catch (cause) { saveError.value = { title: 'Arama kaydedilemedi.', failure: requestFailure(cause) } }
  finally { saving.value = false }
}
async function remove() {
  if (!saved.value?.mine || saving.value) return
  saving.value = true; message.value = ''; saveError.value = undefined
  try {
    await request('/session/dataport/searches/' + saved.value.id, 'DELETE', undefined, saveAbort.signal)
    savedId.value = ''; message.value = 'Arama silindi.'; emit('reload')
  } catch (cause) { saveError.value = { title: 'Kayıtlı arama silinemedi.', failure: requestFailure(cause) } }
  finally { saving.value = false }
}
</script>
<template>
  <section class="panel dp-pane dp-search">
    <header class="dp-heading"><Search :size="19"/><h2>{{ t('Tag ara') }}</h2></header>
    <label class="dp-field">{{ t('Veritabanı') }}
      <select v-model="database" :aria-label="t('Veritabanı')">
        <option value="">{{ t('Tüm veritabanları') }}</option>
        <option v-for="site in sites" :key="site.id" :value="site.id">{{ dbNames[site.id] ? dbNames[site.id] + ' · ' : '' }}{{ site.name }}</option>
      </select>
    </label>
    <div class="dp-filters">
      <div v-for="key in visibleFields" :key="key" class="dp-match">
        <label :for="'dp-filter-' + key">{{ t(fields[key]) }}</label>
        <div>
          <input :id="'dp-filter-' + key" v-model="form[key].text" type="search" maxlength="240" :placeholder="key === 'name' ? 'active_*' : undefined" />
          <select v-model="form[key].mode" :aria-label="t('{field} eşleşmesi', {field:t(fields[key])})">
            <option v-for="(name, id) in modes" :key="id" :value="id">{{ t(name) }}</option>
          </select>
        </div>
      </div>
      <div class="dp-filter-tools">
        <button class="dp-link" type="button" :aria-expanded="advanced" @click="advanced = !advanced"><ListFilter :size="15"/>{{ t('Diğer filtreler') }}</button>
        <span class="dp-help">{{ t('* birden çok karakter, ? tek karakter') }}</span>
      </div>
    </div>
    <div class="dp-hits">
      <div class="dp-list-title"><h3>{{ t('Eşleşen tagler') }}</h3><span class="dp-help" role="status">{{ busy ? t('Aranıyor…') : t('{n} sonuç', {n:hits.length + (next.length ? '+' : '')}) }}</span></div>
      <div v-if="hits.length" class="dp-tag-list scroll-stable" role="group" :aria-label="t('Eşleşen tagler')">
        <label v-for="tag in hits" :key="tagKey(tag)" :title="tag.descriptor || tagContext(tag)" class="dp-tag-option" :class="{ checked: selectedKeys.has(tagKey(tag)) }">
          <input type="checkbox" :checked="selectedKeys.has(tagKey(tag))" :disabled="!selectedKeys.has(tagKey(tag)) && chosen.length >= 64" @change="toggle(tag)" />
          <span><strong>{{ tag.name }}</strong><small>{{ tagContext(tag) }}</small></span>
          <span class="dp-unit">{{ tag.unit }}</span>
        </label>
      </div>
      <p v-else-if="!busy && !failures.length" class="dp-help">{{ t('Bu koşullarla eşleşen tag yok.') }}</p>
      <p v-if="chosen.length === 64" class="dp-help" role="status">{{ t('Bir sorguda en fazla 64 tag seçilebilir.') }}</p>
      <button v-if="next.length" type="button" class="dp-link" :disabled="busy" @click="loadPages(next)">{{ t('Daha fazla göster') }}<ChevronDown :size="14"/></button>
      <RequestErrorNotice v-for="failure in failures" :key="failure.site.id" :title="t('{site} için tagler yüklenemedi.', {site:failure.site.name})" :failure="failure.error">
        <Button :disabled="busy" @click="loadPages([failure.site])">{{ t('Yeniden dene') }}</Button>
      </RequestErrorNotice>
    </div>
    <div v-if="chosen.length" class="dp-chosen" :aria-label="t('Seçili tagler')">
      <button v-for="tag in chosen" :key="tagKey(tag)" type="button" :title="tagContext(tag)" :aria-label="t('{name} seçimini kaldır', {name:tag.name + ' · ' + tagContext(tag)})" @click="toggle(tag)">
        {{ tag.name }} · {{ tag.equipment_id }} · {{ tag.source }} · {{ tag.plant }} <X :size="12"/>
      </button>
    </div>
    <details class="dp-saved">
      <summary><Bookmark :size="15"/>{{ t('Kayıtlı aramalar') }}<ChevronDown :size="15"/></summary>
      <p class="dp-help">{{ t('Veritabanı ve filtreleri kaydeder. Paylaşımlı aramalar her kullanıcının kendi erişimiyle çalışır.') }}</p>
      <div v-if="available.length" class="dp-saved-row">
        <label>{{ t('Kayıtlı aramayı seç') }}<select v-model="savedId"><option value="">—</option>
          <option v-for="item in available" :key="item.id" :value="item.id">{{ item.name }} · {{ t(item.visibility === 'shared' ? 'Paylaşımlı' : 'Kişisel') }}{{ item.mine ? '' : ' · ' + item.owner }}</option>
        </select></label>
        <Button :disabled="!saved" @click="applySaved">{{ t('Uygula') }}</Button>
        <Button v-if="saved?.mine" :disabled="saving" @click="remove">{{ t('Sil') }}</Button>
      </div>
      <form class="dp-saved-row" @submit.prevent="save">
        <label>{{ t('Arama adı') }}<input v-model="title" maxlength="120" required/></label>
        <label>{{ t('Görünürlük') }}<select v-model="visibility"><option value="personal">{{ t('Kişisel') }}</option><option value="shared">{{ t('Paylaşımlı') }}</option></select></label>
        <Button type="submit" :disabled="saving || !title.trim() || !libraryReady">{{ t('Kaydet') }}</Button>
      </form>
      <p v-if="message" class="dp-help" role="status">{{ t(message) }}</p>
      <RequestErrorNotice v-if="saveError" :title="t(saveError.title)" :failure="saveError.failure"/>
    </details>
  </section>
</template>
