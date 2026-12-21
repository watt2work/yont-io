<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { number } from '../../format'
import { language, t } from '../../i18n'
import type { Plant } from '../1-equipment'
import {
  exampleGenealogyCsv, type GenealogyStep, genealogyMatch, genealogySteps, MAX_GENEALOGY_ROWS, type ParseProblem, parseGenealogyCsv,
} from './genealogy'
import type { RecordBook } from './records'

// Layer 6 screen: import the units' manufacturing genealogy from a CSV file (an MES export). The file is read in the
// browser and kept with the records; nothing is uploaded.
const props = defineProps<{ plant: Plant; who: string }>()
const book = defineModel<RecordBook>('book', { required: true })
const when = (iso: string) => new Date(iso).toLocaleString(language.value === 'en' ? 'en-GB' : 'tr-TR', { dateStyle: 'short', timeStyle: 'short' })

type Pending = { file: string; steps: GenealogyStep[]; problems: ParseProblem[]; missingColumns: string[]; cut: boolean }
const pending = shallowRef<Pending | null>(null)
const pendingMatch = computed(() => (pending.value ? genealogyMatch(props.plant, pending.value.steps) : null))
const reading = ref(false)
function read(file: File) {
  reading.value = true
  file.text().then((text) => { pending.value = { file: file.name, ...parseGenealogyCsv(text) } }).finally(() => { reading.value = false })
}
function picked(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) read(file)
  input.value = ''
}
function apply() {
  if (!pending.value?.steps.length) return
  book.value = { ...book.value, genealogy: { importedAt: new Date().toISOString(), who: props.who, file: pending.value.file, steps: pending.value.steps } }
  pending.value = null
}
function remove() {
  book.value = Object.fromEntries(Object.entries(book.value).filter(([key]) => key !== 'genealogy')) as RecordBook
}
function downloadExample() {
  const url = URL.createObjectURL(new Blob([`﻿${exampleGenealogyCsv(props.plant)}`], { type: 'text/csv' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'ornek-soy-agaci.csv'
  link.click()
  URL.revokeObjectURL(url)
}
const reasonText = (reason: ParseProblem['reason']) => ({
  columns: t('sütun sayısı başlıkla uyuşmuyor'), missing: t('seri no, işlem ya da istasyon boş'), result: t('sonuç okunamadı (geçti / kaldı, OK / NOK)'),
})[reason]
const columnName = (column: string) => ({ serial: t('seri no'), step: t('işlem'), station: t('istasyon') })[column] ?? column

const current = computed(() => book.value.genealogy)
const currentMatch = computed(() => (current.value ? genealogyMatch(props.plant, current.value.steps) : null))
const stepSummary = computed(() => {
  const g = current.value
  if (!g) return []
  return genealogySteps(g).map((step) => {
    const rows = g.steps.filter((row) => row.step === step)
    return { step, stations: [...new Set(rows.map((row) => row.station))], fails: rows.filter((row) => row.result === 'fail').length, rows: rows.length }
  })
})
</script>

<template>
  <section class="panel block genealogy" :aria-label="t('Soy ağacı (üretim kaydı)')">
    <header><h3>{{ t('Soy ağacı (üretim kaydı)') }}</h3>
      <span v-if="current" class="chip">{{ t('{n} satır', { n: number(current.steps.length, 0) }) }}</span></header>
    <p class="note">{{ t('Her birimin üretimde geçtiği işlemler, istasyonlar, ölçülen değerler ve sonuçlar bir CSV dosyasından (MES dışa aktarımı) yüklenir ve seri numarasıyla tesisteki birimlerle eşleşir. Kök neden yardımcısı arızalı birimlerin ortak istasyonunu ya da değer aralığını bununla arar. Dosya tarayıcıda okunur, hiçbir yere gönderilmez.') }}</p>
    <p class="note small">{{ t('Gerekli sütunlar: seri no, işlem, istasyon. İsteğe bağlı: tarih, sonuç. Diğer sütunlar ölçülen değer sayılır. Ayraç virgül, noktalı virgül ya da sekme olabilir.') }}</p>
    <div class="actions">
      <label class="file"><input type="file" accept=".csv,.txt,text/csv" @change="picked"><span>{{ reading ? t('Okunuyor…') : t('CSV dosyası seç') }}</span></label>
      <button type="button" class="ghost" @click="downloadExample">{{ t('Örnek dosyayı indir') }}</button>
    </div>

    <div v-if="pending" class="pending">
      <strong>{{ pending.file }}</strong>
      <p v-if="pending.missingColumns.length" class="error">{{ t('Eksik sütun: {c}', { c: pending.missingColumns.map(columnName).join(', ') }) }}</p>
      <template v-else>
        <p class="note">{{ t('{n} satır okundu', { n: number(pending.steps.length, 0) }) }}<template v-if="pendingMatch"> · {{ t('{u} birim tesisle eşleşti', { u: pendingMatch.units }) }}<template v-if="pendingMatch.unknown.length"> · {{ t('{n} seri no tesiste yok', { n: pendingMatch.unknown.length }) }}</template></template></p>
        <p v-if="pending.cut" class="warn">{{ t('Dosya {n} satırda kesildi; kayıtlar tarayıcıda tutulduğu için daha fazlası alınmaz.', { n: number(MAX_GENEALOGY_ROWS, 0) }) }}</p>
        <details v-if="pending.problems.length"><summary class="warn">{{ t('{n} satır alınmadı', { n: pending.problems.length }) }}</summary>
          <ul class="problems"><li v-for="problem in pending.problems.slice(0, 50)" :key="problem.line">{{ t('Satır {n}', { n: problem.line }) }}: {{ reasonText(problem.reason) }}</li></ul></details>
        <details v-if="pendingMatch?.unknown.length"><summary>{{ t('Tesiste olmayan seri numaraları') }}</summary><p class="units">{{ pendingMatch.unknown.slice(0, 200).join(', ') }}</p></details>
      </template>
      <div class="actions">
        <button type="button" class="primary" :disabled="!pending.steps.length" @click="apply">{{ current ? t('Mevcut soy ağacının yerine koy') : t('İçe aktar') }}</button>
        <button type="button" class="ghost" @click="pending = null">{{ t('Vazgeç') }}</button>
      </div>
    </div>

    <template v-if="current">
      <p class="note">{{ current.file ?? '—' }} · {{ t(current.who) }} · {{ when(current.importedAt) }}<template v-if="currentMatch"> · {{ t('{u} birim eşleşti', { u: currentMatch.units }) }}<template v-if="currentMatch.unknown.length"> · {{ t('{n} seri no tesiste yok', { n: currentMatch.unknown.length }) }}</template></template></p>
      <table>
        <thead><tr><th>{{ t('İşlem') }}</th><th>{{ t('İstasyonlar') }}</th><th class="num">{{ t('Satır') }}</th><th class="num">{{ t('Kalan') }}</th></tr></thead>
        <tbody><tr v-for="row in stepSummary" :key="row.step"><td>{{ row.step }}</td><td class="mono">{{ row.stations.join(', ') }}</td><td class="num">{{ row.rows }}</td><td class="num" :class="{ hot: row.fails }">{{ row.fails || '—' }}</td></tr></tbody>
      </table>
      <div><button type="button" class="ghost" @click="remove">{{ t('Soy ağacını sil') }}</button></div>
    </template>
    <p v-else-if="!pending" class="note">{{ t('Yüklü soy ağacı yok. Örnek dosyayı indirip biçimine bakabilir ya da kök neden yardımcısında örnek kayıtlarla deneyebilirsiniz.') }}</p>
  </section>
</template>

<style scoped>
.block { display:grid; gap:10px; padding:14px; }
.block header { display:flex; flex-wrap:wrap; align-items:center; gap:10px; }
.block h3 { margin:0; font-size:var(--text-md); }
.note { margin:0; color:var(--dim); font-size:var(--text-sm); }
.small { font-size:var(--text-xs); }
.error { margin:0; color:var(--danger, #dc2626); font-size:var(--text-sm); }
.warn { margin:0; color:var(--warning, #b45309); font-size:var(--text-sm); }
.actions { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
.file { position:relative; display:inline-flex; }
.file input { position:absolute; inset:0; opacity:0; cursor:pointer; }
.file span { padding:6px 12px; border:1px solid var(--accent, #257de0); border-radius:6px; color:var(--accent, #257de0); font-size:var(--text-sm); font-weight:600; }
.file:focus-within span { outline:2px solid var(--accent, #257de0); outline-offset:2px; }
.pending { display:grid; gap:6px; padding:10px; border:1px dashed var(--line-strong, #cfd6dd); border-radius:6px; }
.problems { margin:4px 0 0; padding-left:18px; font-size:var(--text-xs); }
.units { margin:4px 0 0; font-size:var(--text-xs); word-break:break-word; }
table { width:100%; border-collapse:collapse; font-size:var(--text-sm); }
th { padding:4px 10px 6px 0; color:var(--dim); font-size:var(--text-xs); font-weight:600; text-align:left; }
td { padding:5px 10px 5px 0; border-top:1px solid var(--line); }
.num { font-variant-numeric:tabular-nums; text-align:right; }
.mono { font-family:ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size:var(--text-xs); }
.hot { color:var(--danger, #dc2626); font-weight:600; }
.primary:disabled { opacity:.45; cursor:default; }
</style>
