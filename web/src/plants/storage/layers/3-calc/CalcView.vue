<script setup lang="ts">
import { computed, ref } from 'vue'
import { number } from '../../format'
import { t } from '../../i18n'
import { blocksFor, COOLING, type Plant, ratings } from '../1-equipment'
import type { SiteProfile } from '../2-grid'
import { agingProjection, type Duty } from './aging'
import { cRate, dod, hoursAt, rte, soe, soh } from './basics'
import { climateEnvelope, hvacCheck } from './climate'
import { compareWithModel, exampleField, type FieldComparison, fieldCsv, parseFieldCsv } from './fieldcheck'
import LineChart from './LineChart.vue'

// Layer 3 screen: the operator's everyday sums on the chosen plant. Every result names its formula.
const props = defineProps<{
  plant: Plant; site: SiteProfile
  /** A duty read back from the time simulation, when it has run long enough. */ simDuty?: Duty | null
}>()
/** How the plant is used, for the ageing projection; shared with the scenario's age slider. */
const duty = defineModel<Duty>('duty', { required: true })
const r = computed(() => ratings(props.plant))
const socNow = ref(60), sohNow = ref(96), power = ref(5)
const charged = ref(21.5), discharged = ref(18.6), measured = ref(19.2)
const socFrom = ref(95), socTo = ref(5)

const results = computed(() => {
  const energy = soe(socNow.value, sohNow.value, r.value.plantMWh)
  return [
    { label: t('Şu an çekilebilir enerji (SOE)'), value: `${number(energy, 2)} MWh`, formula: 'E × SOH × SOC' },
    { label: t('Bu güçte süre'), value: `${number(hoursAt(energy, power.value), 1)} ${t('saat')}`, formula: 'SOE / P' },
    { label: t('C-oranı'), value: `${number(cRate(power.value, r.value.plantMWh), 2)} C`, formula: 'P / E' },
    { label: t('Çevrim verimi (RTE)'), value: `${number(rte(discharged.value, charged.value), 1)} %`, formula: t('E_deşarj / E_şarj') },
    { label: t('Sağlık durumu (SOH)'), value: `${number(soh(measured.value, r.value.plantMWh), 1)} %`, formula: t('E_ölçülen / E_nominal') },
    { label: t('Deşarj derinliği (DoD)'), value: `${number(dod(socFrom.value, socTo.value), 0)} %`, formula: 'SOC₁ − SOC₂' },
    { label: t('Yıllık eşdeğer çevrim'), value: number(duty.value.cyclesPerDay * 365, 0), formula: t('EFC/gün × 365') },
  ]
})
const fields = computed(() => [
  { label: t('Doluluk (SOC) %'), model: socNow, step: 1 }, { label: t('Sağlık (SOH) %'), model: sohNow, step: .5 },
  { label: t('Güç (MW)'), model: power, step: .5 }, { label: t('Şarj edilen (MWh)'), model: charged, step: .1 },
  { label: t('Deşarj edilen (MWh)'), model: discharged, step: .1 }, { label: t('Testte ölçülen kapasite (MWh)'), model: measured, step: .1 },
  { label: t('Çevrim başı SOC %'), model: socFrom, step: 1 }, { label: t('Çevrim sonu SOC %'), model: socTo, step: 1 },
])

// Ageing: the same duty month by month for twenty years.
const projection = computed(() => agingProjection(props.plant.cell, duty.value, 20))
const dutyFields = computed<{ key: keyof Duty; label: string; step: number; unit: string }[]>(() => [
  { key: 'cyclesPerDay', label: t('Günde eşdeğer çevrim'), step: .1, unit: '' }, { key: 'dod', label: t('Çevrim derinliği (DoD)'), step: 5, unit: '%' },
  { key: 'meanSoc', label: t('Ortalama doluluk'), step: 5, unit: '%' }, { key: 'cellTempC', label: t('Ortalama hücre sıcaklığı'), step: 1, unit: '°C' },
  { key: 'cRate', label: t('Çalışırken C-oranı'), step: .05, unit: 'C' },
])
function setDuty(key: keyof Duty, raw: string) {
  const value = Number(raw)
  if (Number.isFinite(value) && value >= (key === 'cellTempC' ? -20 : 0)) duty.value = { ...duty.value, [key]: value }
}
function takeMeasured() {
  const m = props.simDuty
  if (m) duty.value = { cyclesPerDay: +m.cyclesPerDay.toFixed(2), dod: Math.round(m.dod), meanSoc: Math.round(m.meanSoc), cellTempC: +m.cellTempC.toFixed(1), cRate: +m.cRate.toFixed(2) }
}
const years = (y: number | null) => (y === null ? t('20 yıldan fazla') : `${number(y, 1)} ${t('yıl')}`)
const lifeKpis = computed(() => {
  const p = projection.value
  const ten = p.at(10)
  return [
    { label: t('%80 sağlığa'), value: years(p.to80) },
    { label: t('%70 sağlığa (ömür sonu)'), value: years(p.to70) },
    { label: t('10 yıl sonra sağlık'), value: `${number(ten.soh, 1)} %` },
    { label: t('10 yıl sonra iç direnç'), value: `${number(ten.resistancePct, 0)} %` },
    { label: t('10 yılda eşdeğer çevrim'), value: number(ten.cycles, 0) },
  ]
})
const hover = ref<number | null>(null)
const xs = computed(() => projection.value.points.map((point) => point.year))
const xTicks = [0, 4, 8, 12, 16, 20]
const xLabel = (year: number) => (Number.isInteger(year) ? `${year}. ${t('yıl')}` : `${number(year, 1)} ${t('yıl')}`)
const sohSeries = computed(() => [{ label: t('Sağlık (SOH)'), values: projection.value.points.map((p) => p.soh), color: 'var(--series-1)' }])
const lossSeries = computed(() => [
  { label: t('Takvim yaşlanması'), values: projection.value.points.map((p) => p.calendarLoss), color: 'var(--series-1)' },
  { label: t('Çevrim yaşlanması'), values: projection.value.points.map((p) => p.cycleLoss), color: 'var(--series-2)' },
])
const sohMin = computed(() => Math.min(60, Math.floor(Math.min(...projection.value.points.map((p) => p.soh)) / 10) * 10))
const lossMax = computed(() => Math.max(20, Math.ceil(Math.max(...lossSeries.value.flatMap((s) => s.values)) / 20) * 20))

// Climate: the plant across outdoor temperatures, and the cooling and heating against the site's design hours.
const envelope = computed(() => climateEnvelope(props.plant, props.site))
const check = computed(() => hvacCheck(props.plant, props.site))
const climateHover = ref<number | null>(null)
const cXs = computed(() => envelope.value.map((p) => p.ambientC))
const cTicks = [-40, -20, 0, 20, 40]
const cLabel = (v: number) => `${number(v, v % 1 ? 1 : 0)} °C`
const shareSeries = computed(() => [
  { label: t('Deşarj gücü'), values: envelope.value.map((p) => p.dischargePct), color: 'var(--series-1)' },
  { label: t('Şarj gücü'), values: envelope.value.map((p) => p.chargePct), color: 'var(--series-2)' },
  { label: t('Deşarj enerjisi'), values: envelope.value.map((p) => p.energyPct), color: 'var(--series-3)' },
])
const tempSeries = computed(() => [
  { label: t('Anma gücünde'), values: envelope.value.map((p) => p.cellC), color: 'var(--series-1)' },
  { label: t('Beklemede'), values: envelope.value.map((p) => p.idleC), color: 'var(--series-2)' },
])
const hvacSeries = computed(() => [
  { label: t('Anma gücünde'), values: envelope.value.map((p) => p.hvacKW), color: 'var(--series-1)' },
  { label: t('Beklemede'), values: envelope.value.map((p) => p.idleKW), color: 'var(--series-2)' },
])
const tempRange = computed(() => {
  const all = tempSeries.value.flatMap((s) => s.values)
  return { min: Math.floor(Math.min(0, ...all) / 10) * 10, max: Math.ceil(Math.max(40, ...all) / 10) * 10 }
})
const hvacMax = computed(() => Math.max(10, Math.ceil(Math.max(...hvacSeries.value.flatMap((s) => s.values)) / 10) * 10))
const climateKpis = computed(() => {
  const c = check.value
  return [
    { label: t('En sıcak tasarım saati'), value: `${number(props.site.designHotC, 0)} °C` },
    { label: t('Isı yükü (blok, anma gücü)'), value: `${number(c.hot.loadKW, 1)} kW` },
    { label: t('Soğutma kapasitesi o sıcaklıkta'), value: `${number(c.hot.capacityKW, 1)} kW` },
    { label: t('Pay'), value: `${number(c.marginPct, 0)} %` },
    { label: t('Soğutmanın yettiği en yüksek dış sıcaklık'), value: c.limitC === null ? '—' : `${number(c.limitC, 1)} °C` },
    { label: t('Isıtma ihtiyacı / ısıtıcı'), value: `${number(c.heatNeedKW, 1)} / ${number(props.plant.hvac.heatingKW, 1)} kW` },
  ]
})
const verdict = computed(() => {
  const c = check.value
  if (!c.coolingOk) return { level: 'critical', text: t('Soğutma en sıcak tasarım saatinde anma gücünü taşımıyor: hücreler ısınır ve BMS gücü kısar. Daha büyük ünite seçin ya da sıcak saatlerde gücü sınırlayın.') }
  if (!c.heatingOk) return { level: 'warning', text: t('Isıtıcı en soğuk tasarım saatinde kabini ayar sıcaklığında tutamıyor: şarj sabah gecikebilir.') }
  if (c.marginPct < 10) return { level: 'warning', text: t('Soğutma yetiyor ama pay az (%10 altı): kirli serpantin ya da sıcak hava dalgası payı tüketir.') }
  return { level: 'ok', text: t('Soğutma ve ısıtma, sahanın tasarım sıcaklıklarında anma gücünü taşıyor.') }
})
const setC = computed(() => COOLING[props.plant.module.cooling].setC)

// Field data: measured power replayed through the model, measured charge and temperature against the model's.
const csv = ref('')
const assumedSoh = ref(100)
const comparison = ref<FieldComparison | null>(null)
const parseErrors = ref<number[]>([])
const fieldBlocks = computed(() => blocksFor(props.plant, r.value.plantMWh))
function makeExample() { csv.value = fieldCsv(exampleField(props.plant, fieldBlocks.value, r.value.plantMW)); compare() }
function compare() {
  const parsed = parseFieldCsv(csv.value)
  parseErrors.value = parsed.errors
  comparison.value = compareWithModel(props.plant, fieldBlocks.value, parsed.samples, Math.min(100, Math.max(40, assumedSoh.value)))
}
const fieldHover = ref<number | null>(null)
const fXs = computed(() => comparison.value?.rows.map((row) => row.tS) ?? [])
const fTicks = computed(() => {
  const last = fXs.value.at(-1) ?? 0
  const step = Math.max(3600, Math.ceil(last / 6 / 3600) * 3600)
  return Array.from({ length: Math.floor(last / step) + 1 }, (_, i) => i * step)
})
const fLabel = (tS: number) => `${String(Math.floor(tS / 3600)).padStart(2, '0')}:${String(Math.floor((tS % 3600) / 60)).padStart(2, '0')}`
const fSocSeries = computed(() => [
  { label: t('Saha'), values: comparison.value?.rows.map((row) => row.soc) ?? [], color: 'var(--series-1)' },
  { label: t('Model'), values: comparison.value?.rows.map((row) => row.modelSoc) ?? [], color: 'var(--series-2)', dash: '5 3' },
])
const fTempSeries = computed(() => [
  { label: t('Saha'), values: comparison.value?.rows.map((row) => row.rackTemp) ?? [], color: 'var(--series-1)' },
  { label: t('Model'), values: comparison.value?.rows.map((row) => row.modelTemp) ?? [], color: 'var(--series-2)', dash: '5 3' },
])
const fTempRange = computed(() => {
  const all = fTempSeries.value.flatMap((s) => s.values)
  return all.length ? { min: Math.floor(Math.min(...all) / 5) * 5, max: Math.ceil(Math.max(...all) / 5) * 5 + 5 } : { min: 0, max: 50 }
})
const findingText = computed(() => {
  const c = comparison.value
  if (!c) return []
  return c.findings.map((finding) => ({
    capacity: t('Doluluk sahada modelden hızlı değişiyor: kapasite modelin varsaydığından az. Tahmini sağlık %{soh}.', { soh: number(c.sohEstimate ?? 0, 1) }),
    temperature: c.shiftAt !== null
      ? t('Raf sıcaklığı {at} itibarıyla modelden kalıcı olarak ayrılıyor: sensör sapması ya da soğutmada değişiklik. Sahada ölçümle doğrulayın.', { at: fLabel(c.shiftAt) })
      : t('Raf sıcaklığı modelden sürekli farklı (ortalama {v} K): soğutma modeli ya da sensör kalibrasyonu gözden geçirilmeli.', { v: number(c.temp.bias, 1) }),
    outliers: t('{n} ölçüm tek başına sıçrıyor (aykırı değer): o anlara olay kaydından bakın; hesaplara katılmadı.', { n: c.outliers }),
    match: t('Saha verisi modelle uyumlu.'),
  })[finding])
})
const fieldKpis = computed(() => {
  const c = comparison.value
  if (!c) return []
  return [
    { label: t('Doluluk farkı, ortalama / RMS'), value: `${number(c.soc.bias, 2)} / ${number(c.soc.rmse, 2)} %` },
    { label: t('Sıcaklık farkı, ortalama / RMS'), value: `${number(c.temp.bias, 2)} / ${number(c.temp.rmse, 2)} K` },
    { label: t('Tahmini sağlık'), value: c.sohEstimate === null ? '—' : `${number(c.sohEstimate, 1)} %` },
    { label: t('Aykırı ölçüm'), value: String(c.outliers) },
  ]
})
</script>

<template>
  <section class="layer calc">
    <header class="layer-head">
      <h2>{{ t('Hesap') }}</h2>
      <p>{{ t('Seçili tesisin ({mw} MW / {mwh} MWh) günlük hesapları. Değerleri değiştirin; sonuçlar formülleriyle birlikte güncellenir.', { mw: number(r.plantMW, 1), mwh: number(r.plantMWh, 1) }) }}</p>
    </header>
    <div class="inputs">
      <label v-for="field in fields" :key="field.label">{{ field.label }}
        <input v-model.number="field.model.value" type="number" :step="field.step" min="0">
      </label>
    </div>
    <dl class="results">
      <div v-for="item in results" :key="item.label"><dt>{{ item.label }}</dt><dd>{{ item.value }}</dd><code>{{ item.formula }}</code></div>
    </dl>

    <section class="life panel" :aria-label="t('Ömür projeksiyonu')">
      <header>
        <div><h3>{{ t('Ömür projeksiyonu') }}</h3>
          <p>{{ t('Takvim yaşlanması (zaman, sıcaklık, ortalama doluluk) ve çevrim yaşlanması (çevrim sayısı, derinlik, C-oranı, sıcaklık). Çevrim kısmı hücrenin anma çevrim sayısına göre ölçeklenir; değerler kimya için geneldir.') }}</p></div>
        <button type="button" class="ghost" :disabled="!simDuty" :title="simDuty ? undefined : t('Önce 3B sahada en az 6 saat oynatın')" @click="takeMeasured">{{ t('Son simülasyondan al') }}</button>
      </header>
      <div class="duty">
        <label v-for="field in dutyFields" :key="field.key">{{ field.label }}<span class="unit">{{ field.unit }}</span>
          <input type="number" :step="field.step" :value="duty[field.key]" @change="setDuty(field.key, ($event.target as HTMLInputElement).value)"></label>
      </div>
      <dl class="kpis"><div v-for="kpi in lifeKpis" :key="kpi.label"><dt>{{ kpi.label }}</dt><dd>{{ kpi.value }}</dd></div></dl>
      <div class="charts">
        <LineChart v-model:hover="hover" :title="t('Sağlık (SOH)')" unit="%" :xs="xs" :series="sohSeries" :min="sohMin" :max="100" :y-step="10" :x-ticks="xTicks" :x-label="xLabel"
          :refs="[{ value: 80, label: '80 %' }, { value: 70, label: t('ömür sonu 70 %') }]"/>
        <LineChart v-model:hover="hover" :title="t('Kapasite kaybı')" unit="%" :xs="xs" :series="lossSeries" :min="0" :max="lossMax" :y-step="lossMax / 4" :x-ticks="xTicks" :x-label="xLabel"/>
      </div>
    </section>

    <section class="life panel" :aria-label="t('İklim senaryosu')">
      <header>
        <div><h3>{{ t('İklim senaryosu') }}</h3>
          <p>{{ t('Dış sıcaklığa göre hücrelerin oturduğu sıcaklık ve kalan güç ve enerji, sürekli durumda: beklerken ve anma gücünde çalışırken. Soğutma ünitesi kapasitesi yettiği sürece ayar sıcaklığını ({set} °C) tutar; ısıtıcı soğukta kabini ısıtır. Güç payını ikisinden dar olanı belirler. Şebeke ve saha sayfasındaki saha profili ve rakım kullanılır.', { set: setC }) }}</p></div>
      </header>
      <p class="verdict" :class="`lvl-${verdict.level}`">{{ verdict.text }}</p>
      <dl class="kpis"><div v-for="kpi in climateKpis" :key="kpi.label"><dt>{{ kpi.label }}</dt><dd>{{ kpi.value }}</dd></div></dl>
      <div class="charts">
        <LineChart v-model:hover="climateHover" :title="t('Kullanılabilir güç ve enerji')" unit="%" :xs="cXs" :series="shareSeries" :min="0" :max="100" :y-step="25"
          :x-ticks="cTicks" :x-label="cLabel" :digits="0"/>
        <LineChart v-model:hover="climateHover" :title="t('Hücre sıcaklığı')" unit="°C" :xs="cXs" :series="tempSeries" :min="tempRange.min" :max="tempRange.max"
          :y-step="10" :x-ticks="cTicks" :x-label="cLabel"/>
        <LineChart v-model:hover="climateHover" :title="t('Soğutma ve ısıtma tüketimi (blok)')" unit="kW" :xs="cXs" :series="hvacSeries" :min="0" :max="hvacMax"
          :y-step="hvacMax / 4" :x-ticks="cTicks" :x-label="cLabel"/>
      </div>
      <details>
        <summary>{{ t('Tablo olarak göster') }}</summary>
        <table>
          <thead><tr><th>{{ t('Dış sıcaklık') }} (°C)</th><th>{{ t('Hücre, beklemede') }} (°C)</th><th>{{ t('Hücre, anma gücünde') }} (°C)</th><th>{{ t('Soğutma beslemesi') }} (°C)</th><th>{{ t('Isı yükü') }} (kW)</th>
            <th>{{ t('Kapasite') }} (kW)</th><th>{{ t('Deşarj gücü') }} (%)</th><th>{{ t('Şarj gücü') }} (%)</th><th>{{ t('Deşarj enerjisi') }} (%)</th><th>{{ t('Tüketim, beklemede') }} (kW)</th><th>{{ t('Tüketim, anma gücünde') }} (kW)</th></tr></thead>
          <tbody><tr v-for="p in envelope" :key="p.ambientC"><td>{{ number(p.ambientC, 1) }}</td><td>{{ number(p.idleC, 1) }}</td><td>{{ number(p.cellC, 1) }}</td><td>{{ number(p.supplyC, 1) }}</td>
            <td>{{ number(p.loadKW, 1) }}</td><td>{{ number(p.capacityKW, 1) }}</td><td>{{ number(p.dischargePct, 0) }}</td><td>{{ number(p.chargePct, 0) }}</td>
            <td>{{ number(p.energyPct, 1) }}</td><td>{{ number(p.idleKW, 1) }}{{ p.heating ? ` (${t('ısıtma')})` : '' }}</td><td>{{ number(p.hvacKW, 1) }}</td></tr></tbody>
        </table>
      </details>
    </section>

    <section class="life panel" :aria-label="t('Saha verisi ve model')">
      <header>
        <div><h3>{{ t('Saha verisi ve model') }}</h3>
          <p>{{ t('Sahada ölçülen güç, ölçülen başlangıçtan tesis modeline verilir; ölçülen doluluk ve raf sıcaklığı modelinkiyle karşılaştırılır. Sürekli fark tesis hakkında (kapasite, soğutma, sensör), tek bir sıçrama o an hakkında bilgi verir. Veri yalnız bu tarayıcıda işlenir.') }}</p></div>
      </header>
      <label class="csv">{{ t('Saha verisi (CSV: zaman s ya da ss:dd, güç MW deşarj +, doluluk %, raf °C)') }}
        <textarea v-model="csv" rows="5" spellcheck="false" placeholder="0,2.5,60,28&#10;600,2.5,58.6,28.4"/></label>
      <div class="field-actions">
        <label>{{ t('Modelin varsaydığı sağlık') }}<span class="unit">%</span><input v-model.number="assumedSoh" type="number" min="40" max="100" step="1"></label>
        <button type="button" class="ghost" @click="makeExample">{{ t('Örnek saha verisi üret') }}</button>
        <button type="button" class="ghost" :disabled="!csv.trim()" @click="compare">{{ t('Karşılaştır') }}</button>
      </div>
      <p v-if="parseErrors.length" class="verdict lvl-warning">{{ t('Okunamayan satırlar: {rows}', { rows: parseErrors.slice(0, 10).join(', ') }) }}</p>
      <template v-if="comparison">
        <p v-for="text in findingText" :key="text" class="verdict" :class="comparison.findings.includes('match') ? 'lvl-ok' : 'lvl-warning'">{{ text }}</p>
        <dl class="kpis"><div v-for="kpi in fieldKpis" :key="kpi.label"><dt>{{ kpi.label }}</dt><dd>{{ kpi.value }}</dd></div></dl>
        <div class="charts">
          <LineChart v-model:hover="fieldHover" :title="t('Doluluk')" unit="%" :xs="fXs" :series="fSocSeries" :min="0" :max="100" :y-step="25" :x-ticks="fTicks" :x-label="fLabel"/>
          <LineChart v-model:hover="fieldHover" :title="t('Raf sıcaklığı')" unit="°C" :xs="fXs" :series="fTempSeries" :min="fTempRange.min" :max="fTempRange.max"
            :y-step="5" :x-ticks="fTicks" :x-label="fLabel"/>
        </div>
      </template>
      <p v-else-if="csv.trim() && !parseErrors.length" class="note">{{ t('Karşılaştırmak için en az iki satır gerekir.') }}</p>
    </section>
  </section>
</template>

<style scoped>
.inputs { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:12px; padding:14px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); box-shadow:var(--shadow, none); }
.results { display:grid; grid-template-columns:repeat(auto-fit, minmax(230px, 1fr)); gap:10px; margin:0; }
.results div { display:grid; gap:3px; padding:11px 13px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); box-shadow:var(--shadow, none); }
.results dt { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.results dd { margin:0; font-size:19px; font-weight:650; letter-spacing:-.01em; font-variant-numeric:tabular-nums; }
.results code { justify-self:start; padding:1px 6px; border-radius:4px; background:var(--hover, #f2f4f6); color:var(--dim, #5f6b78); font-size:11px; }
.life { --series-1: #257de0; --series-2: #f47230; --series-3: #00b894; display: grid; gap: 12px; padding: 14px; }
.life header { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 10px; }
.life h3 { margin: 0 0 3px; font-size: var(--text-md); }
.life header p { max-width: 90ch; margin: 0; color: var(--dim); font-size: var(--text-sm); }
.life .ghost:disabled { opacity: .45; cursor: default; }
.duty { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }
.duty .unit { margin-left: 4px; color: var(--faint); }
.kpis { display: flex; flex-wrap: wrap; gap: 6px 28px; margin: 0; }
.kpis div { display: grid; }
.kpis dt { color: var(--faint); font-size: var(--text-xs); }
.kpis dd { margin: 0; font-size: 17px; font-weight: 650; font-variant-numeric: tabular-nums; }
.charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 16px; }
.csv { display: grid; gap: 4px; }
.csv textarea { width: 100%; font: 12px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; resize: vertical; }
.field-actions { display: flex; flex-wrap: wrap; align-items: end; gap: 10px; }
.field-actions label { max-width: 220px; }
.field-actions .unit { margin-left: 4px; color: var(--faint); }
.note { margin: 0; color: var(--dim); font-size: var(--text-sm); }
.verdict { margin: 0; padding: 8px 12px; border: 1px solid; border-color:color-mix(in srgb, var(--tone) 45%, var(--line)); background:color-mix(in srgb, var(--tone) 9%, var(--panel)); border-radius: var(--radius); font-size: var(--text-sm); }
.verdict.lvl-ok { --tone: var(--success); }
.verdict.lvl-warning { --tone: var(--amber); }
.verdict.lvl-critical { --tone: var(--danger); }
details summary { color: var(--accent); font-size: var(--text-sm); cursor: pointer; }
details table { margin-top: 8px; border-collapse: collapse; font-size: var(--text-xs); font-variant-numeric: tabular-nums; }
details th, details td { padding: 3px 12px 3px 0; text-align: right; }
details th { color: var(--dim); font-weight: 600; }
</style>
