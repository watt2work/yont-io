<script setup lang="ts">
import { computed, ref } from 'vue'
import { clock, number, percent } from '../format'
import { t } from '../i18n'
import { inverterId, locate } from '../layers/1-equipment'
import { affectsSimulation, findingsCsv, HEAT_CLASSES, RULE_CASE, STEP_HOURS, stringsOf } from '../layers/3-calc'
import { activeAlarms, date, day, expected, focusFinding, heatOn, hour, loss, plant, ranking, rankedFindings, type Scope, scope, selectUnit, selection, summary, totals } from './state'
import { pvCaseOf } from '../pvCases'
import { causeName, conditionText, cssColor, HEAT_COLOR, heatName, lossText, ruleAdvice, ruleName, scopeName, standingName, URGENCY_COLOR, urgencyName } from './units'

// Performance of the plant on the chosen day: the numbers an operator opens first, where the energy went, which
// inverters trail their peers, and the strings of the inverter that is selected. All of it is read off one DaySeries.
const SCOPES: Scope[] = ['day', 'sofar', 'recent']
const showAll = ref(false)
// The findings as a CSV file, the way the energy of each stop is kept: one row per finding.
function download() {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([findingsCsv(rankedFindings.value)], { type: 'text/csv' }))
  link.download = `findings-${date.value}.csv`
  link.click()
  URL.revokeObjectURL(link.href)
}
const rows = computed(() => (showAll.value ? ranking.value : ranking.value.slice(0, 8)))
const mwh = (kwh: number) => `${number(kwh / 1000, 1)} MWh`
const signed = (share: number | null) => (share === null ? '—' : `${share > 0 ? '+' : ''}${number(share * 100, 1)} %`)
const ignored = computed(() => activeAlarms.value.some((a) => !affectsSimulation(a.kind)))

// ---- the day curve ----
const W = 320, H = 124, LEFT = 30, RIGHT = 6, TOP = 6, BOTTOM = 16
const x = (h: number) => LEFT + ((h - 4) / 16) * (W - LEFT - RIGHT)
const top = computed(() => Math.max(1, ...expected.value.plantKw, ...day.value.plantKw))
const y = (kw: number) => TOP + (1 - kw / top.value) * (H - TOP - BOTTOM)
const path = (values: ArrayLike<number>, scale: (v: number) => number) => {
  let d = ''
  for (let i = 0; i < values.length; i++) d += `${i ? 'L' : 'M'}${x(day.value.hours[i]).toFixed(1)} ${scale(values[i]).toFixed(1)}`
  return d
}
const floor = H - BOTTOM
const sunY = (poa: number) => TOP + (1 - poa / 1200) * (H - TOP - BOTTOM)
// An area closes down to the axis at its own first and last step, so a part of the day does not draw a wedge.
const closing = computed(() => `L${x(day.value.hours[day.value.hours.length - 1]).toFixed(1)} ${floor}L${x(day.value.hours[0]).toFixed(1)} ${floor}Z`)
const sunArea = computed(() => `${path(day.value.poa, sunY)}${closing.value}`)
const actualArea = computed(() => `${path(day.value.plantKw, y)}${closing.value}`)
const expectedLine = computed(() => path(expected.value.plantKw, y))
const hourMark = computed(() => x(Math.min(20, Math.max(4, hour.value))))
const markShown = computed(() => hour.value >= day.value.hours[0] && hour.value <= day.value.hours[day.value.hours.length - 1] + STEP_HOURS)

// ---- where the energy went ----
const losses = computed(() => loss.value.steps.filter((step) => Math.abs(step.kwh) >= 0.5))
const biggest = computed(() => Math.max(1, ...losses.value.map((step) => Math.abs(step.kwh))))

// ---- strings of the selected inverter ----
const inverterOfSelection = computed(() => {
  const unit = locate(plant.value, selection.value)
  return unit && 'local' in unit ? inverterId(unit.station, unit.local) : null
})
const strings = computed(() => (inverterOfSelection.value ? stringsOf(plant.value, day.value, activeAlarms.value, inverterOfSelection.value) : []))
const stringTop = computed(() => Math.max(1, ...strings.value.map((row) => Math.max(row.kwh, row.expectedKwh))))
</script>

<template>
  <div class="perf">
    <p class="note">{{ t('Simülasyon: veri akışının yerini tutar. Sayılar bu projenin varsayımlarıdır, ölçüm değildir.') }}</p>

    <fieldset class="scope">
      <legend>{{ t('Zaman kapsamı') }}</legend>
      <button v-for="item in SCOPES" :key="item" type="button" :class="{ on: scope === item }" @click="scope = item">{{ scopeName(item) }}</button>
      <button v-if="scope === 'finding'" type="button" class="on">{{ scopeName('finding') }}</button>
    </fieldset>
    <p v-if="scope !== 'day'" class="note">{{ clock(day.hours[0]) }}–{{ clock(day.hours[day.hours.length - 1] + STEP_HOURS) }} · {{ t('Sayılar yalnız bu saatleri kapsıyor; bulgular tüm günden çıkar.') }}</p>

    <div class="tiles">
      <div><small>{{ t('Üretim') }}</small><b>{{ mwh(summary.energyKwh) }}</b><span>{{ t('Beklenen') }} {{ mwh(summary.expectedKwh) }}</span></div>
      <div><small>{{ t('Performans oranı (PR)') }}</small><b>{{ percent(summary.pr) }}</b><span>{{ t('Işınım') }} {{ number(summary.poaKwhM2, 1) }} kWh/m²</span></div>
      <div><small>{{ t('Özgül üretim') }}</small><b>{{ number(summary.yieldKwhKwp, 2) }}</b><span>kWh/kWp</span></div>
      <div><small>{{ t('Kullanılabilirlik') }}</small><b>{{ percent(summary.availability) }}</b><span>{{ t('Tepe güç') }} {{ number(summary.peakKw / 1000, 1) }} MW</span></div>
    </div>
    <p class="note" :title="t('Işınım yeterli, kısıtlanmamış, kırpılmamış aralıklar.')">
      {{ t('PR (filtreli)') }} {{ summary.prFiltered === null ? '—' : percent(summary.prFiltered) }} · {{ t('sıcaklık düzeltmeli') }} {{ summary.prTemperature === null ? '—' : percent(summary.prTemperature) }}
      · {{ t('Arıza') }} {{ number(summary.faultHours, 1) }} {{ t('inverter-saat') }} · {{ t('durma') }} {{ number(summary.stopHours, 1) }} {{ t('inverter-saat') }}
    </p>
    <p v-if="summary.blindShare > 0" class="note">{{ t('Verisi gelmeyen inverter payı') }}: {{ percent(summary.blindShare) }}. {{ t('Santral toplamı sayaçtan gelir; sıralamada bu inverterler yer almaz.') }}</p>

    <h3>{{ t('Gün eğrisi') }}</h3>
    <svg class="chart" :viewBox="`0 0 ${W} ${H}`" role="img" :aria-label="t('Beklenen ve gerçekleşen santral gücü')">
      <title>{{ t('Beklenen ve gerçekleşen santral gücü') }}</title>
      <path :d="sunArea" class="sun" />
      <path :d="actualArea" class="actual" />
      <path :d="expectedLine" class="expected" />
      <line v-if="markShown" :x1="hourMark" :x2="hourMark" :y1="TOP" :y2="floor" class="now" />
      <line :x1="LEFT" :x2="W - RIGHT" :y1="floor" :y2="floor" class="axis" />
      <text v-for="h in [6, 9, 12, 15, 18]" :key="h" :x="x(h)" :y="H - 3" class="tick" text-anchor="middle">{{ h }}</text>
      <text :x="LEFT - 4" :y="TOP + 8" class="tick" text-anchor="end">{{ number(top / 1000, 0) }}</text>
      <text :x="LEFT - 4" :y="floor" class="tick" text-anchor="end">0</text>
    </svg>
    <p class="legend"><i class="k actual" />{{ t('Gerçekleşen (MW)') }} <i class="k expected" />{{ t('Beklenen') }} <i class="k sun" />{{ t('Işınım') }}</p>

    <h3>{{ t('Enerji nereye gitti') }}</h3>
    <ul class="losses">
      <li class="total"><span>{{ t('Beklenen') }}</span><b>{{ mwh(loss.expectedKwh) }}</b></li>
      <li v-for="step in losses" :key="step.cause">
        <span>{{ causeName(step.cause) }}</span>
        <i class="bar"><u :style="{ width: `${(Math.abs(step.kwh) / biggest) * 100}%` }" /></i>
        <b>−{{ mwh(Math.abs(step.kwh)) }}</b>
      </li>
      <li class="total"><span>{{ t('Gerçekleşen') }}</span><b>{{ mwh(loss.actualKwh) }}</b></li>
    </ul>
    <p v-if="!activeAlarms.length" class="note">{{ t('Alarm yok: aradaki küçük fark inverterler arasındaki doğal ayrışmadır.') }}</p>
    <p v-if="ignored" class="note">{{ t('Tracker alarmları, hava istasyonu sensörü ve beklenti altı alarmı henüz üretim hesabına katılmıyor.') }}</p>

    <h3>{{ t('Verinin gösterdikleri') }}</h3>
    <p class="note">{{ t('Kurallar yalnız sinyallere bakar, alarmlara bakmaz: eşleriyle ve sağlıklı santral modeliyle karşılaştırır.') }}</p>
    <ul class="found">
      <li v-for="finding in rankedFindings" :key="`${finding.rule}-${finding.unitId}-${finding.from}`" :class="{ over: finding.standing === 'ended' }">
        <button type="button" class="window" :title="t('Bu bulgunun penceresine bak')" :aria-label="t('Bu bulgunun penceresine bak')" @click="focusFinding(finding.from, finding.to)">⏱</button>
        <button type="button" :title="ruleAdvice(finding.rule)" @click="selectUnit(finding.unitId, true)">
          <b><i class="dot" :style="{ background: URGENCY_COLOR[finding.urgency] }" :title="urgencyName(finding.urgency)" />{{ ruleName(finding) }}</b>
          <small>
            {{ finding.unitId }} · {{ clock(finding.from) }}–{{ clock(finding.to) }} · {{ standingName(finding.standing) }}<template v-if="finding.lossKwh > 0"> · {{ lossText(finding.lossKwh) }}</template><template v-if="finding.value !== undefined"> · {{ conditionText(finding) }} · {{ t('bakım uyarısı') }}</template><template v-else-if="finding.ratio !== null"> · {{ percent(finding.ratio, 0) }}</template> · <span :title="pvCaseOf(finding.rule) ? t('Portalın vaka kütüphanesindeki karşılığı') : t('Kütüphanede karşılığı yok; ikizin vaka kodu')">{{ pvCaseOf(finding.rule) ?? RULE_CASE[finding.rule] }}</span>
          </small>
          <small v-if="finding.urgency === 'urgent' || finding.urgency === 'high' || finding.value !== undefined" class="do">{{ ruleAdvice(finding.rule) }}</small>
        </button>
      </li>
    </ul>
    <p v-if="rankedFindings.length" class="note totals">
      {{ t('Santralin kendi kaybı (üst sınır)') }} {{ lossText(totals.ownKwh) }} · {{ t('Şebeke kısıtlaması') }} {{ lossText(totals.gridKwh) }} · {{ totals.dataIssues }} {{ t('veri sorunu') }}
      <button type="button" class="link" @click="download">{{ t('CSV indir') }}</button>
    </p>
    <p v-if="!rankedFindings.length" class="note">{{ t('Sinyallerde dikkat çeken bir şey yok.') }}</p>
    <p v-else class="note">{{ t('Sıra: önce acil ve yüksek (kaybedilen enerjiye göre), sonra izle, veri sorunu ve şebeke. Eşikler bu projenin varsayımıdır.') }}</p>

    <h3>{{ t('İnverter sıralaması') }}</h3>
    <label class="check"><input v-model="heatOn" type="checkbox" /> {{ t('Sahnede renklendir') }}</label>
    <p class="legend"><span v-for="heat in HEAT_CLASSES" :key="heat"><i class="k" :style="{ background: cssColor(HEAT_COLOR[heat]) }" />{{ heatName(heat) }}</span></p>
    <ul class="rank">
      <li v-for="row in rows" :key="row.id" :class="{ on: row.id === inverterOfSelection }">
        <button type="button" @click="selectUnit(row.id, true)">
          <i class="k" :style="{ background: cssColor(HEAT_COLOR[row.heat]) }" />
          <code>{{ row.id }}</code>
          <span>{{ row.pr === null ? t('veri yok') : percent(row.pr) }}</span>
          <small>{{ signed(row.vsPeers) }}</small>
        </button>
      </li>
    </ul>
    <button v-if="ranking.length > 8" type="button" class="mini" @click="showAll = !showAll">{{ showAll ? t('Yalnız en düşük 8') : t('Tümü ({n})', { n: ranking.length }) }}</button>

    <template v-if="inverterOfSelection">
      <h3>{{ t('Stringler') }} · {{ inverterOfSelection }}</h3>
      <div class="strings" :aria-label="t('Seçili inverterin stringleri')">
        <span v-for="row in strings" :key="row.index" class="s" :title="`S${String(row.index).padStart(2, '0')}: ${number(row.kwh, 0)} kWh · ${signed(row.vsPeers)}`">
          <u :class="{ zero: row.kwh === 0, low: row.vsPeers < -0.1 && row.kwh > 0 }" :style="{ height: `${(row.kwh / stringTop) * 100}%` }" />
        </span>
      </div>
      <p class="note">{{ t('DC enerji, inverter kırpmadan önce. Her çubuk bir string; ipucu için üzerine gel.') }}</p>
    </template>
    <p v-else class="note">{{ t('Stringlerini görmek için bir inverter ya da string seç.') }}</p>
  </div>
</template>
