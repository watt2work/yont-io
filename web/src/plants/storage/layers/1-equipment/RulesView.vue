<script setup lang="ts">
import { computed } from 'vue'
import { number } from '../../format'
import { t } from '../../i18n'
import type { Plant } from './plant'
import { configRules, derivedQuantities, ENCLOSURE_LABEL, type Enclosure, type Rule } from './rules'

// Layer 1 screen: the configuration rules, what they derive, and a one-click fix where the remedy is clear.
const plant = defineModel<Plant>({ required: true })
const rules = computed(() => configRules(plant.value).sort((a, b) => Number(a.ok) - Number(b.ok) || (a.level === 'error' ? -1 : 1)))
const q = computed(() => derivedQuantities(plant.value))
const broken = computed(() => rules.value.filter((rule) => !rule.ok).length)

const size = (value: number | string) => t(ENCLOSURE_LABEL[value as Enclosure] ?? String(value))
const agent = (value: number | string) => ({ aerosol: t('aerosol'), 'clean-agent': t('temiz gaz'), 'water-mist': t('su sisi') })[String(value)] ?? String(value)
const title = (rule: Rule) => ({
  'racks-fit': t('Raflar kabine sığıyor'), 'fire-cylinders': t('Söndürücü tüp sayısı kabin boyuna göre'), 'vent-panels': t('Patlama tahliye paneli'),
  'gas-detection': t('Gaz algılama'), 'cooling-match': t('Modül soğutması ile soğutma ünitesi uyumu'), 'aux-capacity': t('Yardımcı trafo gücü'),
  'ups-power': t('UPS gücü'), 'ups-autonomy': t('UPS süresi'), feeders: t('Pano çıkış sayısı'), 'board-current': t('Pano akımı'),
  'scada-redundancy': t('Haberleşme yedekliliği'),
})[rule.id]
function text(rule: Rule) {
  const d = rule.detail
  switch (rule.id) {
    case 'racks-fit': return t('Blok başına {a} raf; {b} kabine en çok {c} sığar.', { a: d.racks, b: size(d.enclosure), c: d.max })
    case 'fire-cylinders': return t('{b} kabinde {g} için en az {c} tüp; seçilen modelde {a}.', { a: d.have, b: size(d.enclosure), c: d.need, g: agent(d.agent) })
    case 'vent-panels': return t('{b} kabinde en az {c} panel; seçilen {a}.', { a: d.have, b: size(d.enclosure), c: d.need })
    case 'gas-detection': return t('{c} hücrelerde gaz (H₂, CO) algılama, duman ve ısıdan önce uyarır.', { c: d.chemistry })
    case 'cooling-match': return t('Modül: {a} soğutmalı; ünite: {b}.', { a: d.module === 'liquid' ? t('sıvı') : t('hava'), b: d.hvac === 'chiller' ? t('chiller') : t('klima') })
    case 'aux-capacity': return t('Blokların kendi tüketimi {a} kVA; trafo {b} kVA.', { a: number(Number(d.need), 0), b: d.have })
    case 'ups-power': return t('Kontrol, koruma, yangın ve haberleşme {a} kW; UPS {b} kW.', { a: number(Number(d.need), 1), b: d.have })
    case 'ups-autonomy': return t('UPS bu yükü {a} saat taşır; en az {b} saat beklenir.', { a: number(Number(d.hours), 1), b: d.need })
    case 'feeders': return t('Blok başına en az {b} çıkış; panoda {a}.', { a: d.have, b: d.need })
    case 'board-current': return t('Blok yükü {a} A; pano {b} A.', { a: number(Number(d.need), 0), b: d.have })
    default: return t('{a} MW tesis; {b} MW üstünde çift ağ beklenir.', { a: number(Number(d.mw), 1), b: d.from })
  }
}
const apply = (rule: Rule) => { if (rule.fix) plant.value = rule.fix() }
</script>

<template>
  <div class="rules">
    <dl class="derived">
      <div><dt>{{ t('Kabin') }}</dt><dd>{{ size(q.enclosure) }}</dd></div>
      <div><dt>{{ t('Söndürücü tüp') }}</dt><dd>{{ q.cylindersPerBlock }} × {{ plant.blocks }} = {{ q.cylinders }}</dd></div>
      <div><dt>{{ t('Tahliye paneli') }}</dt><dd>{{ q.ventPanels }}</dd></div>
      <div><dt>{{ t('Yardımcı yük') }}</dt><dd>{{ number(q.auxKVA, 0) }} kVA</dd></div>
      <div><dt>{{ t('UPS yükü') }}</dt><dd>{{ number(q.upsKW, 1) }} kW</dd></div>
    </dl>
    <p class="count">{{ broken ? t('{n} kural karşılanmıyor', { n: broken }) : t('Bütün kurallar karşılanıyor') }}</p>
    <ul>
      <li v-for="rule in rules" :key="rule.id" :class="rule.ok ? 'lvl-ok' : `lvl-${rule.level}`">
        <div>
          <strong>{{ rule.ok ? '✓' : rule.level === 'error' ? '!' : '△' }} {{ title(rule) }}</strong>
          <span>{{ text(rule) }}</span>
        </div>
        <button v-if="!rule.ok && rule.fix" type="button" @click="apply(rule)">{{ t('Düzelt') }}</button>
      </li>
    </ul>
    <p class="note">{{ t('Değerler sınıfın tipik tasarım uygulamasıdır, standart metni değildir; projenin yangın, elektrik ve kontrol tasarımı karar verir.') }}</p>
  </div>
</template>

<style scoped>
.rules { display:grid; gap:8px; }
.derived { display:grid; grid-template-columns:repeat(auto-fit, minmax(140px, 1fr)); gap:8px; margin:0; }
.derived div { display:grid; gap:2px; padding:8px 12px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); }
.derived dt { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.derived dd { margin:0; font-weight:650; font-variant-numeric:tabular-nums; }
.count { margin:0; font-size:var(--text-sm, 12.5px); font-weight:600; }
ul { display:grid; grid-template-columns:repeat(auto-fit, minmax(320px, 1fr)); gap:8px; margin:0; padding:0; list-style:none; }
li { display:flex; gap:10px; align-items:center; justify-content:space-between; padding:8px 12px; border:1px solid; border-color:color-mix(in srgb, var(--tone) 45%, var(--line, #e2e6ea)); background:color-mix(in srgb, var(--tone) 9%, var(--panel, #fff)); border-radius:var(--radius, 6px); font-size:var(--text-sm, 12.5px); }
li div { display:grid; gap:2px; }
li span { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-variant-numeric:tabular-nums; }
li strong { font-weight:600; }
.lvl-ok { --tone:var(--success); }
.lvl-warning { --tone:var(--amber); }
.lvl-error { --tone:var(--danger); }
li button { flex:none; }
.note { margin:0; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
</style>
