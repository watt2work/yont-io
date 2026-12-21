<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { FilePlus2, Search, Star } from 'lucide-vue-next'
import { describeError, request } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { locale } from '../preferences'
import { cardRequest, type CardResult, type PlantCard, type StudyEntry } from '../plants/cards'
import PlantCardTile from '../plants/PlantCardTile.vue'
import PlantCardEditor from '../plants/PlantCardEditor.vue'
import StudyWorkspace from './StudyWorkspace.vue'

type Site = { id: string; name: string; roles: string[]; equipmentIds?: string[] | null }
type Study = PlantCard & { id: string; title: string; filename: string; author: string; category: string }
const props = defineProps<{sites: Site[]}>()
const route = useRoute(), router = useRouter()
const query = ref(''), category = ref(''), sort = ref('recent'), favorites = ref(false)
const editing = ref(''), mutationError = ref('')
const busy = ref(new Set<string>())
const grants = computed(() => JSON.stringify(props.sites.map(s => [s.id, s.roles, s.equipmentIds])))
const listing = useLoad(async signal => {
  const sites: [string, string[], string[] | null][] = JSON.parse(grants.value)
  return Promise.all(sites.map(async ([site]) => {
    try {
      const data = await request<{cards: Study[]}>('/artifact-cards?' + new URLSearchParams({site_id:site}), 'GET', undefined, signal, site)
      return {site, cards:data.cards, error:''}
    } catch (cause) { return {site, cards:[] as Study[], error:describeError(cause)} }
  }))
})
const errors = computed(() => listing.data.value?.filter(group => group.error) ?? [])
const rows = computed(() => (listing.data.value ?? []).flatMap(group => {
  const site = props.sites.find(s => s.id === group.site)
  if (!site) return []
  return group.cards.map(card => {
    const entry: StudyEntry = { site, studyId: card.id, name: card.title, badge: card.category,
      filename: card.filename, siteName: site.name, color: '#337aa1' }
    return {card, entry, admin:site.roles.includes('admin')}
  })
}))
const active = computed(() => rows.value.filter(row => row.card.active))
const inactive = computed(() => rows.value.filter(row => !row.card.active && row.admin))
const categories = computed(() => [...new Set(active.value.map(row => row.card.category).filter(Boolean))].sort((a,b)=>a.localeCompare(b,locale.value)))
const visible = computed(() => {
  const term = query.value.trim().toLocaleLowerCase(locale.value)
  const filtered = active.value.filter(({card,entry}) => (!favorites.value || card.favorite)
    && (!category.value || (category.value === '__none' ? !card.category : card.category === category.value.slice(1)))
    && [card.title,card.filename,card.description,card.category,entry.siteName,card.author,...card.labels,
      ...card.contributors.map(c => c.display_name)].some(value => value.toLocaleLowerCase(locale.value).includes(term)))
  return filtered.sort(({card:a},{card:b}) => {
    if (sort.value === 'name') return a.title.localeCompare(b.title,locale.value) || a.filename.localeCompare(b.filename,locale.value) || a.id.localeCompare(b.id)
    if (sort.value === 'likes' && a.like_count !== b.like_count) return b.like_count-a.like_count
    const field = sort.value === 'updated' ? 'updated_at' : 'created_at'
    const time = Date.parse(b[field]) - Date.parse(a[field])
    return (sort.value === 'oldest' ? -time : time) || a.id.localeCompare(b.id)
  })
})
const editor = computed(() => active.value.find(row => row.card.id === editing.value && row.admin))
const preview = computed(() => active.value.find(row => row.card.id === route.query.study))
const filtered = computed(() => Boolean(query.value || favorites.value || category.value))
function clear() { query.value=''; category.value=''; favorites.value=false }
function open(id?: string) { void router.replace({path:route.path, query:{...route.query, study:id}}) }
async function change(card: Study, path: string, data: unknown) {
  if (busy.value.has(card.id)) return
  busy.value.add(card.id)
  mutationError.value=''
  try {
    await cardRequest<CardResult>(card.site_id,path,'PUT',data,undefined,card.id)
    listing.refresh()
  } catch(cause) { mutationError.value=describeError(cause); listing.refresh() }
  finally { busy.value.delete(card.id) }
}
function refreshVisible() {
  if (!document.hidden && !editing.value && !busy.value.size) listing.refresh()
}
let timer: number
onMounted(() => {
  timer=window.setInterval(refreshVisible,10000)
  document.addEventListener('visibilitychange',refreshVisible)
})
onBeforeUnmount(() => { window.clearInterval(timer); document.removeEventListener('visibilitychange',refreshVisible) })
</script>
<template>
  <section class="study-gallery" aria-labelledby="study-heading">
    <h2 id="study-heading" class="sr-only">{{ t('Ön çalışmalar') }}</h2>
    <Teleport defer to="#page-actions">
      <RouterLink class="button subtle" :to="{name:'feedback',query:{site:route.query.site,compose:'1',from:'artifacts',kind:'artifacts'}}"><FilePlus2 :size="16"/>{{ t('Çalışma gönder') }}</RouterLink>
    </Teleport>
    <p class="muted study-intro">{{ t('Feedback üzerinden paylaşılan ve ZIP taramasını geçen çalışmalar.') }}</p>
    <div class="study-filters">
      <label class="study-search"><span>{{ t('Çalışma ara') }}</span><span><Search :size="16" aria-hidden="true"/><input v-model="query" type="search" :placeholder="t('Başlık, dosya veya etiket')"/></span></label>
      <label>{{ t('Kategori') }}<select v-model="category" :aria-label="t('Kategori')"><option value="">{{ t('Tüm kategoriler') }}</option>
        <option v-for="name in categories" :key="name" :value="'='+name">{{ name }}</option><option value="__none">{{ t('Kategorisiz') }}</option></select></label>
      <label>{{ t('Sıralama') }}<select v-model="sort" :aria-label="t('Sıralama')"><option value="recent">{{ t('En yeni') }}</option><option value="oldest">{{ t('En eski') }}</option><option value="name">{{ t('Ada göre (A–Z)') }}</option><option value="updated">{{ t('Son güncellenen') }}</option><option value="likes">{{ t('En çok beğenilen') }}</option></select></label>
      <button type="button" :aria-pressed="favorites" @click="favorites=!favorites"><Star :size="16"/>{{ t('Favorilerim') }}</button>
    </div>
    <p v-for="group in errors" :key="group.site" class="notice error" role="alert">{{ sites.find(s=>s.id===group.site)?.name }} · {{ t(group.error) }} <button type="button" @click="listing.refresh">{{ t('Yeniden dene') }}</button></p>
    <p v-if="mutationError" class="notice error" role="alert">{{ t(mutationError) }}</p>
    <p v-if="!listing.data.value" class="empty" role="status">{{ t('Kartlar yükleniyor…') }}</p>
    <div v-else-if="visible.length" class="study-grid">
      <PlantCardTile v-for="{card,entry,admin} in visible" :key="card.id" :card="card" :entry="entry" :admin="admin" :busy="busy.has(card.id)"
        @edit="editing=card.id" @open="open(card.id)" @remove="change(card,'/visibility',{active:false,revision:card.revision})"
        @react="(kind,selected)=>change(card,'/reactions/'+kind,{selected})"/>
    </div>
    <div v-else-if="!errors.length || filtered" class="study-empty">
      <p>{{ t(filtered ? 'Bu filtrelerle eşleşen çalışma yok.' : 'Henüz taramayı geçen bir ön çalışma yok.') }}</p>
      <button v-if="filtered" type="button" @click="clear">{{ t('Filtreleri temizle') }}</button>
    </div>
    <details v-if="inactive.length" class="hidden-studies"><summary>{{ t('Devre dışı kartlar') }} ({{ inactive.length }})</summary>
      <div v-for="{card} in inactive" :key="card.id"><span>{{ card.title }} · {{ card.filename }}</span><button type="button" :disabled="busy.has(card.id)" @click="change(card,'/visibility',{active:true,revision:card.revision})">{{ t('Yeniden etkinleştir') }}</button></div>
    </details>
    <PlantCardEditor v-if="editor" :key="editor.card.id" :entry="editor.entry" :card="editor.card" :categories="categories" @close="editing=''" @change="listing.refresh"/>
    <StudyWorkspace v-if="preview" :key="preview.card.id" :id="preview.card.id" :site="preview.card.site_id" :title="preview.card.title" :filename="preview.card.filename" @close="open()"/>
    <p v-else-if="route.query.study && listing.data.value && !errors.length" class="notice" role="status">{{ t('Bu çalışma artık erişilebilir değil.') }} <button type="button" @click="open()">{{ t('Kapat') }}</button></p>
  </section>
</template>
<style scoped>
.study-gallery {margin:0 0 26px}.study-intro {margin:0 0 4px}.study-filters,.hidden-studies div {display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}
header h2 {margin:0;font-size:var(--text-2xl)}header p {margin:4px 0 0;font-size:var(--text-base)}
.study-filters {align-items:end;justify-content:start;margin:18px 0 14px}.study-filters label {min-width:0}.study-filters select {width:100%}
.study-search {flex:1 1 230px}.study-search>span:last-child {position:relative;display:block}.study-search svg {position:absolute;left:10px;top:50%;transform:translateY(-50%);color:var(--dim)}
.study-search input {width:100%;padding-left:34px}.study-filters button[aria-pressed=true] {color:var(--accent);border-color:var(--accent)}.study-filters button[aria-pressed=true] svg {fill:currentColor}
.study-grid {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.study-empty {padding:26px;text-align:center;border:1px dashed var(--line);border-radius:8px;color:var(--dim)}.study-empty button {margin-top:8px}
.hidden-studies {margin-top:14px}.hidden-studies summary {cursor:pointer}.hidden-studies div {padding:7px 0}
@media(max-width:730px){.study-grid{grid-template-columns:minmax(0,1fr)}}
@media(max-width:560px){.study-search{flex-basis:100%}.study-filters{gap:8px}.study-filters label:not(.study-search){flex:1 1 42%}}
</style>
