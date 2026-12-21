<script setup lang="ts">
import { computed, ref } from 'vue'
import { language, t } from '../../i18n'
import { BOS_ROLES, isLink, type Plant, representativeProduction, type UnitPlace } from '../1-equipment'
import type { RecordBook } from './records'
import { addRisk, closeRisk, RISK_KINDS, RISK_LEVELS, type RiskKind, type RiskLevel, riskImpact, riskOrder, type SupplyRisk } from './supply'

// Layer 6 screen: supply risks entered by hand, each with the units of the plant it covers and the faults those units
// already had. Whoever is named at the top of the records signs what is entered here.
const props = defineProps<{ plant: Plant; who: string }>()
const book = defineModel<RecordBook>('book', { required: true })

type Family = UnitPlace['kind']
const families: Family[] = ['module', 'rack', ...BOS_ROLES]
const familyName = (family: Family) => ({
  module: t('Modül'), rack: t('Raf'), pcs: t('PCS'), hvac: t('Soğutma ünitesi'), fire: t('Yangın sistemi'), scada: t('SCADA'), aux: t('Yardımcı güç'),
  distribution: t('Dağıtım panosu'),
})[family]
const kindName = (kind: RiskKind) => ({
  quality: t('Kalite bildirimi'), delivery: t('Teslimat gecikmesi'), obsolescence: t('Üretimden kalkıyor'), regulation: t('Mevzuat değişikliği'), other: t('Diğer'),
})[kind]
const levelName = (level: RiskLevel) => ({ low: t('Düşük'), medium: t('Orta'), high: t('Yüksek') })[level]
const when = (iso: string) => new Date(iso).toLocaleDateString(language.value === 'en' ? 'en-GB' : 'tr-TR')

// Batches and revisions the plant has for the chosen kind, offered as suggestions; any other text is allowed too.
const production = computed(() => props.plant.production ?? representativeProduction())
const draft = ref({ supplier: '', kind: 'quality' as RiskKind, level: 'medium' as RiskLevel, family: 'module' as Family, batch: '', revision: '', note: '', source: '' })
const batchOptions = computed(() => {
  const family = draft.value.family
  return family === 'module' ? production.value.moduleBatches : family === 'rack' ? production.value.rackBatches : []
})
const revisionOptions = computed(() => {
  const family = draft.value.family
  if (family === 'module' || family === 'rack') return [...new Set(batchOptions.value.map((batch) => batch.revision))]
  return [production.value.bos[family]?.revision].filter(Boolean) as string[]
})
const scope = computed(() => ({ family: draft.value.family, batch: draft.value.batch.trim() || null, revision: draft.value.revision.trim() || null }))
const preview = computed(() => riskImpact(props.plant, book.value, scope.value))
const sourceBad = computed(() => /^https?:/i.test(draft.value.source.trim()) && !isLink(draft.value.source))
const canSave = computed(() => draft.value.supplier.trim().length > 0 && draft.value.note.trim().length > 0 && !sourceBad.value)
function save() {
  if (!canSave.value) return
  const source = draft.value.source.trim()
  book.value = addRisk(book.value, {
    at: new Date().toISOString(), who: props.who, supplier: draft.value.supplier.trim(), kind: draft.value.kind, level: draft.value.level,
    ...scope.value, note: draft.value.note.trim(), ...(source ? { source } : {}),
  })
  draft.value = { ...draft.value, note: '', source: '' }
}

const showClosed = ref(false)
const risks = computed(() => riskOrder(book.value.risks ?? []).filter((risk) => showClosed.value || !risk.closed)
  .map((risk) => ({ risk, impact: riskImpact(props.plant, book.value, risk) })))
const openCount = computed(() => (book.value.risks ?? []).filter((risk) => !risk.closed).length)
const closeNote = ref<Record<string, string>>({})
function close(id: string) { book.value = closeRisk(book.value, id, props.who, new Date().toISOString(), closeNote.value[id]?.trim() || undefined) }
const scopeText = (risk: Pick<SupplyRisk, 'family' | 'batch' | 'revision'>) =>
  [familyName(risk.family), risk.batch ?? t('bütün partiler'), risk.revision ? t('rev. {r}', { r: risk.revision }) : t('bütün revizyonlar')].join(' · ')
</script>

<template>
  <section class="panel block supply" :aria-label="t('Tedarik riski')">
    <header><h3>{{ t('Tedarik riski') }}</h3>
      <span class="chip" :class="{ hot: openCount }">{{ t('{n} açık', { n: openCount }) }}</span>
      <label class="check"><input v-model="showClosed" type="checkbox">{{ t('Kapananları da göster') }}</label></header>
    <p class="note">{{ t('Tedarikçiyle ilgili bir bulgu (kalite bildirimi, gecikme, üretimden kalkma, mevzuat) elle girilir; bir birim türüne ve gerekirse partiye, revizyona bağlanır. Kayıt tesiste kapsadığı birimleri ve bu birimlerin şimdiye kadarki arızalarını gösterir.') }}</p>

    <div class="form">
      <label>{{ t('Tedarikçi') }}<input v-model="draft.supplier" :placeholder="t('ör. Modül tedarikçisi A')"></label>
      <label>{{ t('Tür') }}<select v-model="draft.kind"><option v-for="kind in RISK_KINDS" :key="kind" :value="kind">{{ kindName(kind) }}</option></select></label>
      <label>{{ t('Seviye') }}<select v-model="draft.level"><option v-for="level in RISK_LEVELS" :key="level" :value="level">{{ levelName(level) }}</option></select></label>
      <label>{{ t('Birim türü') }}<select v-model="draft.family" @change="draft.batch = ''; draft.revision = ''"><option v-for="family in families" :key="family" :value="family">{{ familyName(family) }}</option></select></label>
      <label v-if="draft.family === 'module' || draft.family === 'rack'">{{ t('Parti') }}<input v-model="draft.batch" list="risk-batches" :placeholder="t('Boş: bütün partiler')"></label>
      <label>{{ t('Revizyon') }}<input v-model="draft.revision" list="risk-revisions" :placeholder="t('Boş: bütün revizyonlar')"></label>
      <label class="wide">{{ t('Bulgu') }}<input v-model="draft.note" :placeholder="t('ör. tedarikçi kaynak hatası bildirdi, etkilenen seri aralığı ...')"></label>
      <label class="wide">{{ t('Kaynak') }}<input v-model="draft.source" :placeholder="t('Bildirim numarası ya da https:// bağlantısı')" :aria-invalid="sourceBad"></label>
      <datalist id="risk-batches"><option v-for="batch in batchOptions" :key="batch.id" :value="batch.id"/></datalist>
      <datalist id="risk-revisions"><option v-for="revision in revisionOptions" :key="revision" :value="revision"/></datalist>
    </div>
    <p v-if="sourceBad" class="error">{{ t('Bağlantı http:// ya da https:// ile başlamalı.') }}</p>
    <p class="note">{{ t('Kapsam: {s} — tesiste {n} birim', { s: scopeText(scope), n: preview.units.length }) }}<template v-if="preview.faults"> · {{ t('{n} arıza kaydı', { n: preview.faults }) }}</template></p>
    <div><button type="button" class="primary" :disabled="!canSave" @click="save">{{ t('Riski kaydet') }}</button></div>

    <p v-if="!risks.length" class="note">{{ t('Kayıtlı tedarik riski yok.') }}</p>
    <ul v-else class="risks">
      <li v-for="{ risk, impact } in risks" :key="risk.id" :data-level="risk.level" :data-closed="!!risk.closed || undefined">
        <div>
          <strong>{{ risk.supplier }} · {{ kindName(risk.kind) }}</strong>
          <span class="level">{{ levelName(risk.level) }}</span>
          <small>{{ scopeText(risk) }}</small>
          <small>{{ risk.note }}<template v-if="risk.source"> · <a v-if="isLink(risk.source)" :href="risk.source" target="_blank" rel="noopener noreferrer">{{ t('kaynak') }}</a><template v-else>{{ risk.source }}</template></template></small>
          <small>{{ t('Tesiste {n} birim', { n: impact.units.length }) }}<template v-if="impact.blocks.length"> · {{ t('Bloklar') }} {{ impact.blocks.join(', ') }}</template> ·
            <span :class="{ hot: impact.faults }">{{ t('{n} arıza kaydı', { n: impact.faults }) }}<template v-if="impact.critical"> ({{ t('{n} kritik', { n: impact.critical }) }})</template></span>
            · {{ t(risk.who) }} · {{ when(risk.at) }}</small>
          <small v-if="risk.closed">{{ t('Kapatıldı: {by}, {at}', { by: risk.closed.by, at: when(risk.closed.at) }) }}<template v-if="risk.closed.note"> · {{ risk.closed.note }}</template></small>
          <details v-if="impact.units.length"><summary>{{ t('Birimler') }}</summary><p class="units">{{ impact.units.join(', ') }}</p></details>
        </div>
        <div v-if="!risk.closed" class="close">
          <input v-model="closeNote[risk.id]" :placeholder="t('Sonuç')" :aria-label="t('Sonuç')">
          <button type="button" @click="close(risk.id)">{{ t('Kapat') }}</button>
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
.error { margin:0; color:var(--danger, #dc2626); font-size:var(--text-xs); }
.chip.hot { border-color:var(--warning, #d97706); color:var(--warning, #b45309); }
.check { display:flex; flex-direction:row; align-items:center; gap:6px; margin-left:auto; font-size:var(--text-sm); }
.check input { width:auto; height:auto; margin:0; }
.form { display:grid; grid-template-columns:repeat(auto-fill, minmax(150px, 1fr)); gap:10px; }
.form .wide { grid-column:span 2; }
.risks { display:grid; gap:6px; margin:0; padding:0; list-style:none; }
.risks li { display:flex; gap:10px; align-items:center; justify-content:space-between; padding:6px 10px; --tone:var(--dim); border:1px solid; border-color:color-mix(in srgb, var(--tone) 45%, var(--line)); background:color-mix(in srgb, var(--tone) 9%, var(--panel, #fff)); border-radius:6px; font-size:var(--text-sm); }
.risks li[data-level=high] { --tone:var(--danger); }
.risks li[data-level=medium] { --tone:var(--amber); }
.risks li[data-closed] { opacity:.7; }
.risks li > div:first-child { display:grid; gap:2px; }
.risks small { color:var(--dim); font-size:var(--text-xs); }
.level { color:var(--dim); font-size:var(--text-xs); font-weight:600; }
.hot { color:var(--warning, #b45309); font-weight:600; }
.units { margin:4px 0 0; font-size:var(--text-xs); word-break:break-word; }
.close { display:flex; gap:6px; align-items:center; }
.close input { width:140px; }
.primary:disabled { opacity:.45; cursor:default; }
</style>
