<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { number } from '../../format'
import { t } from '../../i18n'
import type { Plant } from './plant'
import { ZONE_COUNT, ZONE_TABLE, type ZoneProblem, zoneCoefficients, zoneStudyProblems } from './zones'

// Layer 1 screen: the zone coefficients the thermal model runs on for this plant's container, the typical table for
// every container type, and a form to enter a CFD study's coefficients in their place.
const plant = defineModel<Plant>({ required: true })
const used = computed(() => zoneCoefficients(plant.value))
const coolingName = (cooling: 'air' | 'liquid') => (cooling === 'air' ? t('Hava') : t('Sıvı'))
const percent = (share: number) => `${number(share * 100, 0)} %`

const draft = ref({ shares: [] as number[], carryOver: 0, source: '' })
function fill() {
  const study = plant.value.zoneStudy
  const from = study && study.enclosure === used.value.enclosure && study.cooling === used.value.cooling ? study : used.value
  draft.value = { shares: from.flowShare.map((share) => Math.round(share * 1000) / 10), carryOver: from.carryOver, source: study?.source ?? '' }
}
fill()
watch(() => [used.value.enclosure, used.value.cooling, plant.value.zoneStudy], fill)
const study = computed(() => ({ flowShare: draft.value.shares.map((share) => Number(share) / 100), carryOver: Number(draft.value.carryOver), source: draft.value.source }))
const problems = computed(() => zoneStudyProblems(study.value))
const problemText = (problem: ZoneProblem) => ({
  count: t('{n} bölge girilmeli.', { n: ZONE_COUNT }), share: t('Paylar sıfır ya da pozitif olmalı.'), sum: t('Payların toplamı sıfırdan büyük olmalı.'),
  'carry-over': t('Taşınım payı 0 ile 1 arasında olmalı.'), source: t('Çalışmanın kaynağını yazın (rapor adı, numarası ya da bağlantısı).'),
})[problem]
const shareSum = computed(() => draft.value.shares.reduce((sum, share) => sum + (Number(share) || 0), 0))
function saveStudy() {
  if (problems.value.length) return
  plant.value = { ...plant.value, zoneStudy: { ...study.value, source: study.value.source.trim(), enclosure: used.value.enclosure, cooling: used.value.cooling } }
}
function dropStudy() {
  plant.value = Object.fromEntries(Object.entries(plant.value).filter(([key]) => key !== 'zoneStudy')) as Plant
}
</script>

<template>
  <section class="zones" :aria-label="t('Isıl bölge katsayıları')">
    <p class="note">{{ t('Isıl model konteyneri soğutucu ucundan uzak uca dört bölgeye ayırır. Her bölge soğutma akışından bir pay alır; havada önceki bölgelerin ısısının bir kısmı sonrakine taşınır. Değerler kabin tipine ve soğutmaya göre tablodan gelir; konteyner bir CFD çalışmasıyla incelendiyse onun katsayıları girilir.') }}</p>
    <div class="used">
      <strong>{{ t('Bu tesiste kullanılan') }}</strong>
      <span class="chip" :data-study="used.origin === 'study' || undefined">{{ used.origin === 'study' ? t('CFD çalışması') : t('Tipik tablo') }}</span>
      <span class="dim">{{ used.enclosure === '20ft' ? '20 ft' : '40 ft' }} · {{ coolingName(used.cooling) }}</span>
      <span v-if="used.origin === 'study' && plant.zoneStudy" class="dim">{{ plant.zoneStudy.source }}</span>
    </div>
    <p v-if="used.unused === 'other-container'" class="warn">{{ t('Kayıtlı CFD çalışması başka bir kabin ya da soğutma içindi ({e} · {c}); tipik tablo kullanılıyor.', { e: plant.zoneStudy?.enclosure === '20ft' ? '20 ft' : '40 ft', c: coolingName(plant.zoneStudy?.cooling ?? 'air') }) }}</p>
    <p v-else-if="used.unused === 'invalid'" class="warn">{{ t('Kayıtlı CFD çalışmasının değerleri geçersiz; tipik tablo kullanılıyor.') }}</p>
    <ol class="bars" :aria-label="t('Bölgelerin soğutma payı')">
      <li v-for="(share, z) in used.flowShare" :key="z"><span>{{ t('Bölge {n}', { n: z + 1 }) }}</span><i :style="{ width: `${share * 100 * 2.5}%` }"/><b>{{ percent(share) }}</b></li>
    </ol>
    <p class="dim">{{ t('Taşınım payı: {p}', { p: percent(used.carryOver) }) }}</p>

    <details>
      <summary>{{ t('Tipik tablo (bütün kabinler)') }}</summary>
      <table>
        <thead><tr><th>{{ t('Kabin') }}</th><th>{{ t('Soğutma') }}</th><th v-for="z in ZONE_COUNT" :key="z" class="num">{{ t('Bölge {n}', { n: z }) }}</th><th class="num">{{ t('Taşınım') }}</th></tr></thead>
        <tbody>
          <template v-for="(row, enclosure) in ZONE_TABLE" :key="enclosure">
            <tr v-for="(c, cooling) in row" :key="cooling" :data-current="(enclosure === used.enclosure && cooling === used.cooling) || undefined">
              <td>{{ enclosure === '20ft' ? '20 ft' : '40 ft' }}</td><td>{{ coolingName(cooling) }}</td>
              <td v-for="(share, z) in c.flowShare" :key="z" class="num">{{ percent(share) }}</td><td class="num">{{ percent(c.carryOver) }}</td>
            </tr>
          </template>
        </tbody>
      </table>
    </details>

    <details>
      <summary>{{ t('CFD çalışmasının katsayılarını gir') }}</summary>
      <p class="note">{{ t('Çalışma bu tesisin kabini ve soğutması için kaydedilir ({e} · {c}). Kabin ya da soğutma değişirse tipik tabloya dönülür.', { e: used.enclosure === '20ft' ? '20 ft' : '40 ft', c: coolingName(used.cooling) }) }}</p>
      <div class="form">
        <label v-for="z in ZONE_COUNT" :key="z">{{ t('Bölge {n} payı', { n: z }) }}<span class="unit">%</span>
          <input v-model.number="draft.shares[z - 1]" type="number" min="0" step="0.1"></label>
        <label>{{ t('Taşınım payı') }}<span class="unit">0–1</span><input v-model.number="draft.carryOver" type="number" min="0" max="1" step="0.01"></label>
        <label class="wide">{{ t('Kaynak') }}<input v-model="draft.source" :placeholder="t('ör. CFD raporu R-12, rev. 2')"></label>
      </div>
      <p class="dim">{{ t('Payların toplamı: {s} %. Toplam 100 değilse paylar oranlanır.', { s: number(shareSum, 1) }) }}</p>
      <ul v-if="problems.length" class="problems"><li v-for="problem in problems" :key="problem">{{ problemText(problem) }}</li></ul>
      <div class="actions">
        <button type="button" class="primary" :disabled="problems.length > 0" @click="saveStudy">{{ t('Çalışmayı kullan') }}</button>
        <button v-if="plant.zoneStudy" type="button" class="ghost" @click="dropStudy">{{ t('Tipik tabloya dön') }}</button>
      </div>
    </details>
  </section>
</template>

<style scoped>
.zones { display:grid; gap:10px; padding:14px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); box-shadow:var(--shadow, none); }
.note { margin:0; color:var(--dim, #5f6b78); font-size:var(--text-sm, 12.5px); }
.dim { margin:0; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.used { display:flex; flex-wrap:wrap; gap:8px; align-items:center; font-size:var(--text-sm, 12.5px); }
.chip[data-study] { border-color:var(--accent, #257de0); color:var(--accent, #257de0); }
.warn { margin:0; color:var(--warning, #b45309); font-size:var(--text-sm, 12.5px); }
.bars { display:grid; gap:4px; max-width:520px; margin:0; padding:0; list-style:none; }
.bars li { display:grid; grid-template-columns:70px 1fr 48px; gap:8px; align-items:center; font-size:var(--text-xs, 11.5px); }
.bars i { display:block; height:8px; border-radius:4px; background:var(--accent, #257de0); opacity:.75; }
.bars b { font-weight:600; font-variant-numeric:tabular-nums; text-align:right; }
details summary { cursor:pointer; font-size:var(--text-sm, 12.5px); font-weight:600; }
details[open] { display:grid; gap:8px; }
table { border-collapse:collapse; font-size:var(--text-sm, 12.5px); }
th, td { padding:3px 14px 3px 0; border-bottom:1px solid var(--line, #e2e6ea); text-align:left; }
th { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-weight:600; }
.num { font-variant-numeric:tabular-nums; text-align:right; }
tr[data-current] td { font-weight:650; }
.form { display:grid; grid-template-columns:repeat(auto-fill, minmax(130px, 1fr)); gap:10px; }
.form .wide { grid-column:span 2; }
.unit { margin-left:4px; color:var(--faint, #8a96a3); font-size:var(--text-xs, 11.5px); }
.problems { margin:0; padding-left:18px; color:var(--danger, #dc2626); font-size:var(--text-xs, 11.5px); }
.actions { display:flex; gap:8px; }
.primary:disabled { opacity:.45; cursor:default; }
</style>
