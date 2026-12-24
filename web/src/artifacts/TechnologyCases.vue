<script setup lang="ts">
import { computed, ref, shallowRef, useId, watch } from 'vue'
import { ChevronDown, ChevronLeft, ChevronRight, Factory, Flame, Search, Shuffle, Sun, Waves, Wind } from 'lucide-vue-next'
import { t } from '../i18n'
import { language, locale } from '../preferences'
import { cases, findCases, mixCases, technologies, type Technology } from './scenarios/catalog'

const heading = useId()
const icons = { HYD: Waves, PV: Sun, WIND: Wind, CCGT: Factory, CFB: Flame }
const technology = ref<Technology | ''>('')
const query = ref('')
const deck = shallowRef(mixCases(cases))
const index = ref(0)
const current = computed(() => deck.value[index.value])
const pageSize = 5
const start = computed(() => Math.floor(index.value / pageSize) * pageSize)
const page = computed(() => deck.value.slice(start.value, start.value + pageSize))
const format = computed(() => new Intl.NumberFormat(locale.value, { maximumFractionDigits: 2 }))
function difference(reference: number, sample: number, unit: string) {
  const value = (sample > reference ? '+' : '') + format.value.format(sample - reference)
  return unit === '%' ? t('{value} puan', { value }) : value
}
watch([technology, query], () => {
  deck.value = mixCases(findCases(technology.value, query.value))
  index.value = 0
})
function reshuffle() {
  deck.value = mixCases(deck.value, current.value.id)
  index.value = 0
}
</script>

<template>
  <section class="case-lab" data-testid="technology-cases" :aria-labelledby="heading">
    <header>
      <h2 :id="heading">{{ t('Teknoloji vakaları') }}</h2>
      <p>{{ t('Ölçümler sentetiktir. Her vaka iki durumu karşılaştırır. Sahada karar vermek için yerel doğrulama gerekir.') }}</p>
    </header>
    <div class="filters">
      <label class="search">
        <span class="sr-only">{{ t('Vaka ara') }}</span>
        <Search :size="16" aria-hidden="true" />
        <input v-model="query" type="search" :placeholder="t('Vaka adı, kod veya ölçüm')" />
      </label>
      <select v-model="technology" :aria-label="t('Vaka teknolojisi')">
        <option value="">{{ t('Tüm teknolojiler') }} ({{ cases.length }})</option>
        <option v-for="tech in technologies" :key="tech.id" :value="tech.id">
          {{ tech.name[language] }} ({{ tech.items.length }})
        </option>
      </select>
      <button type="button" :disabled="deck.length < 2" :aria-label="t('Karıştır')" :title="t('Karıştır')" @click="reshuffle">
        <Shuffle :size="15" aria-hidden="true" /><span>{{ t('Karıştır') }}</span>
      </button>
    </div>
    <div v-if="current" class="case-body">
      <div class="choices" role="group" :aria-label="t('Vaka seç')">
        <button v-for="(item, i) in page" :key="item.id" type="button" class="choice"
          :data-tech="item.technology" :aria-pressed="item === current" @click="index = start + i">
          <component :is="icons[item.technology]" :size="18" aria-hidden="true" />
          {{ item.label[language] }}
        </button>
        <div class="pager">
          <button type="button" :aria-label="t('Önceki vakalar')" :disabled="start === 0" @click="index = start - pageSize">
            <ChevronLeft :size="16" aria-hidden="true" />
          </button>
          <span role="status">{{ start + 1 }}–{{ start + page.length }} / {{ deck.length }}</span>
          <button type="button" :aria-label="t('Sonraki vakalar')" :disabled="start + pageSize >= deck.length" @click="index = start + pageSize">
            <ChevronRight :size="16" aria-hidden="true" />
          </button>
        </div>
      </div>
      <div class="compact">
        <button type="button" :aria-label="t('Önceki vaka')" :disabled="index === 0" @click="index--"><ChevronLeft :size="16" aria-hidden="true" /></button>
        <label class="jump">
          <span aria-hidden="true">{{ t('Vaka {number} / {total}', { number:index+1, total:deck.length }) }}</span>
          <ChevronDown :size="15" aria-hidden="true" />
          <select v-model.number="index" :aria-label="t('Vaka seç')">
            <option v-for="(item, i) in deck" :key="item.id" :value="i">{{ i+1 }} · {{ item.label[language] }}</option>
          </select>
        </label>
        <button type="button" :aria-label="t('Sonraki vaka')" :disabled="index === deck.length - 1" @click="index++"><ChevronRight :size="16" aria-hidden="true" /></button>
      </div>
      <div class="detail" :data-case="current.id">
        <div class="case-title" aria-live="polite" aria-atomic="true">
          <h3>{{ current.label[language] }}</h3>
          <code>{{ current.id }}</code>
        </div>
        <p>{{ current.question[language] }}</p>
        <table :aria-label="t('Örnek ölçümler')">
          <thead>
            <tr>
              <th scope="col">{{ t('Sinyal') }}</th>
              <th scope="col" :aria-label="t('Referans')"><span>{{ t('Referans') }}</span><abbr aria-hidden="true">Ref.</abbr></th>
              <th scope="col">{{ t('Örnek') }}</th>
              <th scope="col" :aria-label="t('Fark')"><span>{{ t('Fark') }}</span><abbr aria-hidden="true">Δ</abbr></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in current.readings" :key="row.label.en">
              <th scope="row">{{ row.label[language] }} <span v-if="row.unit">{{ row.unit }}</span></th>
              <td>{{ format.format(row.reference) }}</td>
              <td>{{ format.format(row.sample) }}</td>
              <td :class="{ changed: row.reference !== row.sample }">{{ difference(row.reference, row.sample, row.unit) }}</td>
            </tr>
          </tbody>
        </table>
        <h4>{{ t('Karşılaştırma yöntemi') }}</h4>
        <p>{{ current.check[language] }}</p>
      </div>
    </div>
    <div v-else class="no-cases">
      <p role="status">{{ t('Bu filtrelerle eşleşen vaka yok.') }}</p>
      <button type="button" @click="query = ''; technology = ''">{{ t('Filtreleri temizle') }}</button>
    </div>
  </section>
</template>

<style scoped>
.case-lab {
  container-type:inline-size; min-width:0; padding:clamp(14px,2vw,24px); margin:0 0 14px;
  background:var(--panel); border:1px solid var(--line); border-radius:10px;
}
h2,h3 { font:650 var(--text-2xl)/1.3 var(--heading-font); letter-spacing:-.02em }
p { margin-top:5px; font-size:var(--text-md) }
header p,.no-cases p,.detail h4 + p { color:var(--dim) }
.filters,.compact { display:grid; gap:10px; align-items:center; margin-top:18px }
.filters { grid-template-columns:minmax(0,1fr) minmax(200px,auto) auto }
.search { position:relative }
.search svg { position:absolute; left:11px; top:50%; transform:translateY(-50%); pointer-events:none }
.search input { width:100%; padding-left:35px }
.filters select { text-overflow:ellipsis }
button:disabled { cursor:default }
.case-body { display:grid; grid-template-columns:minmax(255px,34%) minmax(0,1fr); gap:clamp(16px,2vw,30px); margin-top:20px }
.choices { display:grid; align-content:start; gap:6px }
.choice {
  text-align:start; justify-content:start; min-height:45px; gap:10px; font-weight:540; line-height:1.35;
  padding:10px 12px; border-radius:6px; background:transparent; border:1px solid var(--line)
}
.choice svg { flex:none; color:var(--accent) }
.choice[data-tech=PV] svg { color:var(--amber) }
.choice[data-tech=WIND] svg { color:var(--series-green) }
.choice[data-tech=CCGT] svg { color:var(--violet) }
.choice[data-tech=CFB] svg { color:var(--rose) }
.choice[aria-pressed=true] { border-color:var(--accent); background:var(--tint); font-weight:680 }
.pager,.case-title { display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap }
.pager { margin-top:4px; color:var(--dim); font-size:var(--text-base); font-variant-numeric:tabular-nums }
.pager button,.compact button { width:var(--control-md); padding:0 }
.compact { display:none; margin:0; grid-template-columns:auto minmax(0,1fr) auto }
.jump {
  display:flex; position:relative; align-items:center; justify-content:center; min-height:var(--control-md);
  border:1px solid var(--control-line); border-radius:4px; background:var(--surface); color:var(--text)
}
.jump:focus-within { outline:3px solid var(--focus); outline-offset:3px }
.jump select { position:absolute; inset:0; width:100%; opacity:0 }
.detail { min-width:0; border-inline-start:1px solid var(--line); padding:2px 0 0 clamp(16px,2vw,30px) }
.case-title code { color:var(--dim); font-size:var(--text-sm) }
table { margin:18px 0; border-block:1px solid var(--line) }
th,td { padding:10px; text-align:end }
th:first-child { text-align:start }
th abbr { display:none }
tbody th { font-weight:500; background:transparent; color:var(--text); font-size:var(--text-base); white-space:normal; overflow-wrap:anywhere }
tbody th span { color:var(--dim); margin-inline-start:3px; font-size:var(--text-sm); white-space:nowrap }
td { white-space:nowrap; font-size:var(--text-md) }
.changed { font-weight:680; color:var(--accent) }
h4 { margin:0; font-size:var(--text-md) }
.no-cases { text-align:center; padding:24px 0 6px }
.no-cases button { margin-top:12px }
@container (max-width:760px) {
  .case-body { grid-template-columns:minmax(0,1fr); margin-top:10px }
  .choices { display:none }
  .compact { display:grid }
  .detail { padding:15px 0 0; border-inline:0; border-top:1px solid var(--line) }
}
@container (max-width:555px) {
  .filters { grid-template-columns:minmax(0,1fr) auto }
  .search { grid-column:1/-1 }
  .filters,.compact { gap:8px }
  th,td { padding:9px 5px }
  td,tbody th { font-size:var(--text-sm) }
  .case-title h3 { font-size:var(--text-lg) }
  tbody th span { display:block; margin:2px 0 0 }
}
@container (max-width:380px) {
  thead span { display:none }
  th abbr { display:inline }
  th,td { padding-inline:3px }
  td:last-child { white-space:normal; max-width:62px }
}
@container (max-width:310px) {
  .filters button span { display:none }
  .filters button { width:var(--control-md); padding:0 }
}
</style>
