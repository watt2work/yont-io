<script setup lang="ts">
import { computed } from 'vue'
import { energy, number, power } from '../../format'
import { t } from '../../i18n'
import { AUX_MODELS, DISTRIBUTION_MODELS, FIRE_MODELS, HVAC_MODELS, SCADA_MODELS } from './bos'
import { byId, CELLS, isStringPcs, MODULES, PCS_MODELS, RACKS, stringUnits, TRANSFORMERS } from './catalog'
import { type Check, checks, isLink, type Plant, type Role, ratings, transformersOf } from './plant'
import ProductionView from './ProductionView.vue'
import { type Enclosure, enclosureOf } from './rules'
import RulesView from './RulesView.vue'
import TemplatesView from './TemplatesView.vue'
import ZonesView from './ZonesView.vue'

// Layer 1 screen: one card per role. Pick a generic model, then overwrite its values from your own datasheet.
const plant = defineModel<Plant>({ required: true })
const r = computed(() => ratings(plant.value))
const results = computed(() => checks(plant.value))

type Field = { key: string; label: string; unit?: string; step?: number }
type Slot = 'cell' | 'module' | 'rack' | 'pcs' | 'transformer' | 'hvac' | 'fire' | 'scada' | 'aux' | 'distribution'
type Card = { role: Role; title: string; list: { id: string; label: string }[]; field: Slot; fields: Field[]; note?: string }
const cards = computed<Card[]>(() => [
  { role: 'cell', title: t('Hücre'), list: CELLS, field: 'cell', fields: [
    { key: 'capacityAh', label: t('Kapasite'), unit: 'Ah' }, { key: 'nominalV', label: t('Nominal gerilim'), unit: 'V', step: .01 },
    { key: 'useMinV', label: t('Kullanım alt sınırı'), unit: 'V', step: .01 }, { key: 'useMaxV', label: t('Kullanım üst sınırı'), unit: 'V', step: .01 },
    { key: 'cycles', label: t('Anma çevrim sayısı') }, { key: 'maxC', label: t('En yüksek C-oranı'), unit: 'C', step: .1 },
    { key: 'dcirMOhm', label: t('İç direnç (DC, 10 s)'), unit: 'mΩ', step: .01 },
  ] },
  { role: 'module', title: t('Modül'), list: MODULES, field: 'module', fields: [
    { key: 'series', label: t('Seri hücre') }, { key: 'parallel', label: t('Paralel hücre') },
  ] },
  { role: 'rack', title: t('Raf'), list: RACKS, field: 'rack', fields: [{ key: 'modules', label: t('Modül sayısı') }] },
  { role: 'pcs', title: t('PCS'), list: PCS_MODELS, field: 'pcs',
    note: isStringPcs(plant.value.pcs) ? t('String tip, blok başına {n} birim', { n: stringUnits(plant.value.pcs) }) : t('Merkezi tip'), fields: [
    { key: 'ratedKVA', label: t('Anma gücü'), unit: 'kVA' }, { key: 'dcMinV', label: t('DC alt sınır'), unit: 'V' },
    { key: 'dcMaxV', label: t('DC üst sınır'), unit: 'V' }, { key: 'acV', label: t('AC gerilim'), unit: 'V' },
    { key: 'peakEff', label: t('En yüksek verim'), unit: '%', step: .1 },
  ] },
  { role: 'transformer', title: t('Trafo'), list: TRANSFORMERS, field: 'transformer',
    note: plant.value.transformer.kind === 'dry' ? t('Kuru tip: beton köşkün trafo odasında') : t('Yağlı tip: açık sahada, yağ toplama havuzunun üstünde'), fields: [
    { key: 'ratedKVA', label: t('Anma gücü'), unit: 'kVA' }, { key: 'hvKV', label: t('OG gerilimi'), unit: 'kV', step: .1 },
    { key: 'lvKV', label: t('AG gerilimi'), unit: 'kV', step: .01 }, { key: 'impedance', label: t('Kısa devre empedansı'), unit: '%', step: .05 },
    { key: 'noLoadKW', label: t('Boşta kayıp'), unit: 'kW', step: .1 }, { key: 'loadLossKW', label: t('Yük kaybı'), unit: 'kW', step: .1 },
  ] },
])
// Balance of system: cooling, fire, controls, auxiliary power and distribution.
const bosCards = computed<Card[]>(() => [
  { role: 'hvac', title: t('Soğutma (HVAC / chiller)'), list: HVAC_MODELS, field: 'hvac', note: plant.value.hvac.kind === 'chiller' ? t('Sıvı soğutma ünitesi') : t('Hava soğutma'), fields: [
    { key: 'coolingKW', label: t('Soğutma kapasitesi (35 °C)'), unit: 'kW' }, { key: 'cop', label: t('Verim katsayısı (COP)'), step: .1 },
    { key: 'derateFromC', label: t('Kapasite düşüşü başlangıcı'), unit: '°C' }, { key: 'maxAmbientC', label: t('En yüksek dış sıcaklık'), unit: '°C' },
    { key: 'heatingKW', label: t('Isıtıcı'), unit: 'kW' },
  ] },
  { role: 'fire', title: t('Yangın algılama ve söndürme'), list: FIRE_MODELS, field: 'fire', note: `${agentName(plant.value.fire.agent)} · ${plant.value.fire.gasDetection ? t('gaz algılamalı') : t('gaz algılamasız')}`, fields: [
    { key: 'cylinders20', label: t('Söndürücü tüp (20 ft)') }, { key: 'cylinders40', label: t('Söndürücü tüp (40 ft)') },
    { key: 'ventPanels', label: t('Patlama tahliye paneli') },
  ] },
  { role: 'scada', title: t('SCADA ve haberleşme'), list: SCADA_MODELS, field: 'scada', note: `${plant.value.scada.protocol}${plant.value.scada.redundant ? ` · ${t('çift ağ')}` : ''}`, fields: [
    { key: 'pollS', label: t('Okuma aralığı'), unit: 's' }, { key: 'staleS', label: t('Veri eskime süresi'), unit: 's' },
  ] },
  { role: 'aux', title: t('Yardımcı güç ve UPS'), list: AUX_MODELS, field: 'aux', fields: [
    { key: 'transformerKVA', label: t('Yardımcı trafo'), unit: 'kVA' }, { key: 'upsKWh', label: t('UPS enerjisi'), unit: 'kWh', step: .5 },
    { key: 'upsKW', label: t('UPS gücü'), unit: 'kW', step: .5 },
  ] },
  { role: 'distribution', title: t('Güç dağıtım panosu'), list: DISTRIBUTION_MODELS, field: 'distribution', fields: [
    { key: 'ratedA', label: t('Anma akımı'), unit: 'A' }, { key: 'voltageV', label: t('Gerilim'), unit: 'V' }, { key: 'feeders', label: t('Çıkış sayısı') },
  ] },
])
const agentName = (agent: string) => ({ aerosol: t('Aerosol'), 'clean-agent': t('Temiz gaz'), 'water-mist': t('Su sisi') })[agent] ?? agent
const sections = computed(() => [{ title: t('Batarya ve dönüşüm'), cards: cards.value }, { title: t('Yardımcı sistemler (BOS)'), cards: bosCards.value }])
const lists = {
  cell: CELLS, module: MODULES, rack: RACKS, pcs: PCS_MODELS, transformer: TRANSFORMERS,
  hvac: HVAC_MODELS, fire: FIRE_MODELS, scada: SCADA_MODELS, aux: AUX_MODELS, distribution: DISTRIBUTION_MODELS,
} as const

function choose(field: Slot, id: string) {
  plant.value = { ...plant.value, [field]: byId(lists[field] as { id: string }[], id) }
}
function setValue(field: Slot, key: string, raw: string) {
  const value = Number(raw)
  if (!Number.isFinite(value) || value <= 0) return
  plant.value = { ...plant.value, [field]: { ...plant.value[field], [key]: value } }
}
function setLabel(field: Slot, label: string) {
  plant.value = { ...plant.value, [field]: { ...plant.value[field], label } }
}
function setLink(role: Role, link: string) {
  plant.value = { ...plant.value, datasheets: { ...plant.value.datasheets, [role]: link.trim() } }
}
function setCount(key: 'blocks' | 'racksPerBlock' | 'blocksPerTransformer', raw: string) {
  const value = Math.round(Number(raw))
  if (value >= 1 && value <= (key === 'blocks' ? 100 : 60)) plant.value = { ...plant.value, [key]: value }
}
const fieldValue = (field: Slot, key: string) => (plant.value[field] as unknown as Record<string, number>)[key]
const linkError = (role: Role) => { const link = plant.value.datasheets[role] ?? ''; return link !== '' && !isLink(link) }

function checkText(check: Check) {
  const d = check.detail
  if (check.key === 'dc-window') return t('Raf gerilimi {a}–{b} V, PCS DC aralığı {c}–{d} V', { a: number(d.rackMin, 0), b: number(d.rackMax, 0), c: number(d.pcsMin, 0), d: number(d.pcsMax, 0) })
  if (check.key === 'c-rate') return t('Sistem {a} C, hücre sınırı {b} C', { a: number(d.cRate, 2), b: number(d.maxC, 2) })
  if (check.key === 'transformer') return t('Trafo başına gereken {a} kVA, seçilen {b} kVA', { a: number(d.need, 0), b: number(d.have, 0) })
  if (check.key === 'lv-match') return t('Trafo AG {a} V, PCS AC {b} V', { a: number(d.trafoLV, 0), b: number(d.pcsAC, 0) })
  return t('OG gerilimi {a} kV', { a: number(d.hv, 1) })
}
const checkTitle = (check: Check) => ({
  'dc-window': t('DC gerilim penceresi'), 'c-rate': t('C-oranı'), transformer: t('Trafo gücü'), 'lv-match': t('AG gerilim uyumu'), 'hv-level': t('OG seviyesi'),
})[check.key]
</script>

<template>
  <section class="layer equipment">
    <header class="layer-head">
      <h2>{{ t('Ekipman') }}</h2>
      <p>{{ t('Her rol için genel bir model seçin; kendi datasheet’inizdeki değerleri üzerine yazın. Datasheet’in yalnız bağlantısı saklanır.') }}</p>
    </header>

    <h3 class="section-title">{{ t('Şablonlar') }}</h3>
    <TemplatesView v-model="plant"/>

    <div class="summary">
      <label>{{ t('Tesis adı') }}<input :value="t(plant.name)" @change="plant = { ...plant, name: ($event.target as HTMLInputElement).value }"></label>
      <label>{{ t('Blok sayısı') }}<input type="number" min="1" max="100" :value="plant.blocks" @change="setCount('blocks', ($event.target as HTMLInputElement).value)"></label>
      <label>{{ t('Blok başına raf') }}<input type="number" min="1" max="60" :value="plant.racksPerBlock" @change="setCount('racksPerBlock', ($event.target as HTMLInputElement).value)"></label>
      <label>{{ t('Trafo başına blok') }}<input type="number" min="1" max="60" :value="plant.blocksPerTransformer" @change="setCount('blocksPerTransformer', ($event.target as HTMLInputElement).value)"></label>
      <label>{{ t('Kabin') }}<select :value="enclosureOf(plant)" @change="plant = { ...plant, enclosure: ($event.target as HTMLSelectElement).value as Enclosure }">
        <option value="20ft">20 ft</option><option value="40ft">40 ft</option><option value="cabinet">{{ t('Dış mekân kabini') }}</option>
      </select></label>
    </div>

    <dl class="ratings">
      <div><dt>{{ t('Tesis') }}</dt><dd>{{ power(r.plantMW) }} / {{ energy(r.plantMWh) }}</dd></div>
      <div><dt>{{ t('Süre') }}</dt><dd>{{ number(r.durationH, 1) }} {{ t('saat') }}</dd></div>
      <div><dt>{{ t('Blok enerjisi') }}</dt><dd>{{ energy(r.blockMWh, 2) }}</dd></div>
      <div><dt>{{ t('Raf') }}</dt><dd>{{ number(r.rackKWh, 0) }} kWh · {{ number(r.rackV.nominal, 0) }} V</dd></div>
      <div><dt>{{ t('Modül') }}</dt><dd>{{ number(r.moduleKWh, 1) }} kWh · {{ number(r.moduleV, 1) }} V</dd></div>
      <div><dt>{{ t('Trafo sayısı') }}</dt><dd>{{ transformersOf(plant) }}</dd></div>
      <div><dt>{{ t('Toplam hücre') }}</dt><dd>{{ number(r.cells, 0) }}</dd></div>
    </dl>

    <ul class="checks">
      <li v-for="check in results" :key="check.key" :data-ok="check.ok">
        <strong>{{ check.ok ? '✓' : '!' }} {{ checkTitle(check) }}</strong><span>{{ checkText(check) }}</span>
      </li>
    </ul>

    <h3 class="section-title">{{ t('Yapılandırma kuralları') }}</h3>
    <RulesView v-model="plant"/>

    <h3 class="section-title">{{ t('Isıl bölge katsayıları') }}</h3>
    <ZonesView v-model="plant"/>

    <template v-for="(section, si) in sections" :key="section.title">
    <h3 class="section-title">{{ section.title }}</h3>
    <div class="cards">
      <article v-for="card in section.cards" :key="card.role" class="card">
        <h3>{{ card.title }}</h3>
        <p v-if="card.note" class="note">{{ card.note }}</p>
        <label>{{ t('Katalog modeli') }}
          <select :value="card.list.find((item) => item.label === plant[card.field].label)?.id ?? ''" @change="choose(card.field, ($event.target as HTMLSelectElement).value)">
            <option value="" disabled>{{ t('Kendi modeliniz') }}</option>
            <option v-for="item in card.list" :key="item.id" :value="item.id">{{ t(item.label) }}</option>
          </select>
        </label>
        <label>{{ t('Model adı') }}<input :value="t(plant[card.field].label)" @change="setLabel(card.field, ($event.target as HTMLInputElement).value)"></label>
        <div class="fields">
          <label v-for="field in card.fields" :key="field.key">{{ field.label }}<span class="unit">{{ field.unit }}</span>
            <input type="number" :step="field.step ?? 1" min="0" :value="fieldValue(card.field, field.key)" @change="setValue(card.field, field.key, ($event.target as HTMLInputElement).value)">
          </label>
        </div>
        <label>{{ t('Datasheet bağlantısı') }}
          <input type="url" placeholder="https://" :value="plant.datasheets[card.role] ?? ''" :aria-invalid="linkError(card.role)" @change="setLink(card.role, ($event.target as HTMLInputElement).value)">
        </label>
        <p v-if="linkError(card.role)" class="error">{{ t('Bağlantı http:// ya da https:// ile başlamalı.') }}</p>
        <a v-else-if="plant.datasheets[card.role]" :href="plant.datasheets[card.role]" target="_blank" rel="noopener noreferrer">{{ t('Datasheet’i aç') }}</a>
      </article>
      <article v-if="si === 0" class="card">
        <h3>{{ t('OG şalt') }}</h3>
        <p class="note">{{ t('OG gerilimi trafodan gelir: {kv} kV.', { kv: number(plant.transformer.hvKV, 1) }) }}</p>
        <label>{{ t('Datasheet bağlantısı') }}
          <input type="url" placeholder="https://" :value="plant.datasheets.switchgear ?? ''" :aria-invalid="linkError('switchgear')" @change="setLink('switchgear', ($event.target as HTMLInputElement).value)">
        </label>
        <p v-if="linkError('switchgear')" class="error">{{ t('Bağlantı http:// ya da https:// ile başlamalı.') }}</p>
      </article>
    </div>
    </template>
    <h3 class="section-title">{{ t('Üretim partileri ve revizyonlar') }}</h3>
    <ProductionView v-model="plant"/>
  </section>
</template>

<style scoped>
.section-title { margin:6px 0 -4px; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-weight:600; letter-spacing:.06em; text-transform:uppercase; }
.summary { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:12px; padding:14px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); box-shadow:var(--shadow, none); }
.ratings { display:grid; grid-template-columns:repeat(auto-fit, minmax(160px, 1fr)); gap:10px; margin:0; }
.ratings div { display:grid; gap:2px; padding:10px 12px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); box-shadow:var(--shadow, none); }
.ratings dt { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.ratings dd { margin:0; font-size:15px; font-weight:650; font-variant-numeric:tabular-nums; }
.checks { display:grid; grid-template-columns:repeat(auto-fit, minmax(300px, 1fr)); gap:8px; margin:0; padding:0; list-style:none; }
.checks li { display:grid; gap:2px; padding:8px 12px; --tone:var(--success); border:1px solid; border-color:color-mix(in srgb, var(--tone) 45%, var(--line, #e2e6ea)); background:color-mix(in srgb, var(--tone) 9%, var(--panel, #fff)); border-radius:6px;
  font-size:var(--text-sm, 12.5px); }
.checks li[data-ok=false] { --tone:var(--danger); }
.checks strong { font-weight:600; }
.checks span { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-variant-numeric:tabular-nums; }
.cards { display:grid; grid-template-columns:repeat(auto-fill, minmax(290px, 1fr)); gap:12px; }
.card { display:grid; gap:10px; align-content:start; padding:14px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); box-shadow:var(--shadow, none); }
.card h3 { margin:0 0 2px; padding-bottom:8px; border-bottom:1px solid var(--line, #e2e6ea); font-size:var(--text-md, 13.5px); font-weight:650; }
.fields { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
.unit { margin-left:4px; color:var(--faint, #8b96a2); }
.note { margin:0; color:var(--dim, #5f6b78); font-size:var(--text-sm, 12.5px); }
.error { margin:0; color:var(--danger, #dc2626); font-size:var(--text-xs, 11.5px); }
</style>
