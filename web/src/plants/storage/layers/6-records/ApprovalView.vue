<script setup lang="ts">
import { computed, ref } from 'vue'
import { language, t } from '../../i18n'
import type { Plant } from '../1-equipment'
import { approve, type DecisionProblem, editableFields, propose, proposalOrder, reject, setField, staleChanges } from './approvals'
import type { RecordBook } from './records'

// Layer 6 screen: change proposals. One person proposes field changes with a reason; another approves (the change is
// applied and logged with both names) or rejects. Whoever is named at the top of the records signs.
const props = defineProps<{ who: string }>()
const plant = defineModel<Plant>('plant', { required: true })
const book = defineModel<RecordBook>('book', { required: true })
const when = (iso: string) => new Date(iso).toLocaleString(language.value === 'en' ? 'en-GB' : 'tr-TR', { dateStyle: 'short', timeStyle: 'short' })
const now = () => new Date().toISOString()

const fields = computed(() => editableFields(plant.value))
const fieldNames = computed(() => Object.keys(fields.value).filter((key) => !key.startsWith('datasheets.')))
const draft = ref({ title: '', why: '', what: '', to: '' })
const draftChanges = ref<{ what: string; to: string }[]>([])
const fieldKnown = computed(() => draft.value.what in fields.value)
const valueFits = computed(() => fieldKnown.value && setField(plant.value, draft.value.what, draft.value.to) !== null)
function addChange() {
  if (!valueFits.value) return
  draftChanges.value = [...draftChanges.value.filter((change) => change.what !== draft.value.what), { what: draft.value.what, to: draft.value.to.trim() }]
  draft.value = { ...draft.value, what: '', to: '' }
}
const canPropose = computed(() => draftChanges.value.length > 0 && draft.value.title.trim().length > 0 && draft.value.why.trim().length > 0)
function send() {
  if (!canPropose.value) return
  const result = propose(book.value, plant.value, { at: now(), who: props.who, title: draft.value.title, why: draft.value.why, changes: draftChanges.value })
  book.value = result.book
  draftChanges.value = []
  draft.value = { title: '', why: '', what: '', to: '' }
}

const showDecided = ref(false)
const proposals = computed(() => proposalOrder(book.value.proposals ?? []).filter((item) => showDecided.value || item.status === 'open'))
const openCount = computed(() => (book.value.proposals ?? []).filter((item) => item.status === 'open').length)
const decisionNote = ref<Record<string, string>>({})
const problems = ref<Record<string, DecisionProblem>>({})
const problemText = (problem: DecisionProblem) => ({
  own: t('Öneriyi yapan kendi önerisini onaylayamaz; başka biri onaylamalı.'), stale: t('Önerilen alanlardan biri öneriden sonra değişti; reddedip yeniden önerin.'),
  invalid: t('Önerilen değer artık alana uymuyor.'), closed: t('Öneri zaten karara bağlanmış.'),
})[problem]
function decide(id: string, ok: boolean) {
  const note = decisionNote.value[id]?.trim() || undefined
  if (!ok) { book.value = reject(book.value, id, props.who, now(), note); return }
  const result = approve(book.value, plant.value, id, props.who, now(), note)
  if (result.problem) { problems.value = { ...problems.value, [id]: result.problem }; return }
  problems.value = Object.fromEntries(Object.entries(problems.value).filter(([key]) => key !== id))
  book.value = result.book
  plant.value = result.plant
}
const isOwn = (who: string) => who.trim().toLocaleLowerCase('tr') === props.who.trim().toLocaleLowerCase('tr')
const statusName = (status: string) => ({ open: t('Onay bekliyor'), approved: t('Onaylandı'), rejected: t('Reddedildi') })[status] ?? status
</script>

<template>
  <section class="panel block approvals" :aria-label="t('Değişiklik önerileri')">
    <header><h3>{{ t('Değişiklik önerileri') }}</h3>
      <span class="chip" :class="{ hot: openCount }">{{ t('{n} onay bekliyor', { n: openCount }) }}</span>
      <label class="check"><input v-model="showDecided" type="checkbox">{{ t('Karara bağlananları da göster') }}</label></header>
    <p class="note">{{ t('İkinci bir gözün bakması gereken değişiklikler için: biri alan değişikliklerini nedeniyle önerir, başka biri onaylar ya da reddeder. Onaylanan değişiklik tesise uygulanır ve değişiklik kaydına iki adla yazılır. Ekipman sayfasındaki doğrudan değişiklikler bu akışa girmez.') }}</p>

    <div class="form">
      <label class="wide">{{ t('Başlık') }}<input v-model="draft.title" :placeholder="t('ör. Soğutma kapasitesi artışı')"></label>
      <label class="wide">{{ t('Neden') }}<input v-model="draft.why" :placeholder="t('ör. yaz yükünde soğutma yetmiyor')"></label>
      <label class="wide">{{ t('Alan') }}<input v-model="draft.what" list="proposal-fields" :placeholder="t('ör. hvac.coolingKW')" :aria-invalid="!!draft.what && !fieldKnown"></label>
      <label>{{ t('Yeni değer') }}<input v-model="draft.to" :aria-invalid="fieldKnown && !!draft.to && !valueFits" @keydown.enter="addChange"></label>
      <div class="add"><button type="button" class="ghost" :disabled="!valueFits" @click="addChange">{{ t('Değişikliği ekle') }}</button></div>
      <datalist id="proposal-fields"><option v-for="name in fieldNames" :key="name" :value="name"/></datalist>
    </div>
    <p v-if="fieldKnown" class="note">{{ t('Şimdiki değer: {v}', { v: fields[draft.what] }) }}<template v-if="draft.to && !valueFits"> · <span class="error">{{ t('Bu değer alana uymuyor.') }}</span></template></p>
    <p v-else-if="draft.what" class="error">{{ t('Tesiste böyle bir alan yok.') }}</p>
    <ul v-if="draftChanges.length" class="draft">
      <li v-for="change in draftChanges" :key="change.what"><span class="mono">{{ change.what }}</span> {{ fields[change.what] }} → <strong>{{ change.to }}</strong>
        <button type="button" class="ghost" :aria-label="t('Çıkar')" @click="draftChanges = draftChanges.filter((c) => c.what !== change.what)">×</button></li>
    </ul>
    <div><button type="button" class="primary" :disabled="!canPropose" @click="send">{{ t('Öneri olarak gönder') }}</button></div>

    <p v-if="!proposals.length" class="note">{{ t('Bekleyen öneri yok.') }}</p>
    <ul v-else class="list">
      <li v-for="item in proposals" :key="item.id" :data-status="item.status">
        <div class="head"><strong>{{ item.title }}</strong><span class="status">{{ statusName(item.status) }}</span>
          <small>{{ t(item.who) }} · {{ when(item.at) }} · {{ item.why }}</small></div>
        <table>
          <thead><tr><th>{{ t('Alan') }}</th><th>{{ t('Önce') }}</th><th>{{ t('Önerilen') }}</th></tr></thead>
          <tbody><tr v-for="change in item.changes" :key="change.what" :data-stale="(item.status === 'open' && staleChanges(plant, item).includes(change.what)) || undefined">
            <td class="mono">{{ change.what }}</td><td>{{ change.from }}<small v-if="item.status === 'open' && fields[change.what] !== change.from">{{ t('şimdi {v}', { v: fields[change.what] ?? '—' }) }}</small></td><td>{{ change.to }}</td></tr></tbody>
        </table>
        <p v-if="item.decided" class="note">{{ statusName(item.status) }}: {{ t(item.decided.by) }} · {{ when(item.decided.at) }}<template v-if="item.decided.note"> · {{ item.decided.note }}</template></p>
        <p v-if="problems[item.id]" class="error">{{ problemText(problems[item.id]) }}</p>
        <div v-if="item.status === 'open'" class="decide">
          <input v-model="decisionNote[item.id]" :placeholder="t('Not (isteğe bağlı)')" :aria-label="t('Karar notu')">
          <button type="button" class="primary" :disabled="isOwn(item.who)" :title="isOwn(item.who) ? t('Öneriyi yapan kendi önerisini onaylayamaz; başka biri onaylamalı.') : undefined" @click="decide(item.id, true)">{{ t('Onayla ve uygula') }}</button>
          <button type="button" class="ghost" @click="decide(item.id, false)">{{ t('Reddet') }}</button>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.block { display:grid; gap:10px; padding:14px; }
.block header { display:flex; flex-wrap:wrap; align-items:center; gap:10px; }
.block h3 { margin:0; font-size:var(--text-md); }
.note { margin:0; color:var(--dim); font-size:var(--text-sm); }
.error { margin:0; color:var(--danger, #dc2626); font-size:var(--text-sm); }
.chip.hot { border-color:var(--warning, #d97706); color:var(--warning, #b45309); }
.check { display:flex; flex-direction:row; align-items:center; gap:6px; margin-left:auto; font-size:var(--text-sm); }
.check input { width:auto; height:auto; margin:0; }
.form { display:grid; grid-template-columns:repeat(auto-fill, minmax(150px, 1fr)); gap:10px; align-items:end; }
.form .wide { grid-column:span 2; }
.draft { display:grid; gap:4px; margin:0; padding:0; list-style:none; font-size:var(--text-sm); }
.draft li { display:flex; gap:8px; align-items:center; }
.draft button { padding:0 6px; }
.list { display:grid; gap:8px; margin:0; padding:0; list-style:none; }
.list > li { display:grid; gap:6px; padding:8px 10px; --tone:var(--amber); border:1px solid; border-color:color-mix(in srgb, var(--tone) 45%, var(--line)); background:color-mix(in srgb, var(--tone) 9%, var(--panel, #fff)); border-radius:6px; }
.list > li[data-status=approved] { --tone:var(--success); opacity:.8; }
.list > li[data-status=rejected] { --tone:var(--dim); opacity:.7; }
.head { display:flex; flex-wrap:wrap; gap:4px 10px; align-items:baseline; font-size:var(--text-sm); }
.head small { flex-basis:100%; color:var(--dim); font-size:var(--text-xs); }
.status { color:var(--dim); font-size:var(--text-xs); font-weight:600; }
table { width:100%; border-collapse:collapse; font-size:var(--text-sm); }
th { padding:2px 10px 4px 0; color:var(--dim); font-size:var(--text-xs); font-weight:600; text-align:left; }
td { padding:3px 10px 3px 0; border-top:1px solid var(--line); vertical-align:top; }
td small { display:block; color:var(--warning, #b45309); font-size:var(--text-xs); }
tr[data-stale] td { background:#fffbeb; }
.mono { font-family:ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size:var(--text-xs); }
.decide { display:flex; flex-wrap:wrap; gap:6px; align-items:center; }
.decide input { width:200px; }
.primary:disabled, .ghost:disabled { opacity:.45; cursor:default; }
</style>
