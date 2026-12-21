<script setup lang="ts">
import { computed, ref } from 'vue'
import { number, power } from '../../format'
import { t } from '../../i18n'
import { type OutageMode, TARIFF } from '../2-grid'
import { EMS_PRESETS, type EmsFunction, type EmsLedger, type EmsPreset, type EmsSettings, emsPreset, emsResults, type LoadKind } from './ems'
import LineChart, { type LineSeries } from './LineChart.vue'

// The energy management system's operating modes: the functions stacked by priority with their settings, and what
// they did while the plant ran, against the same site without the battery.
const props = defineProps<{ ledger: EmsLedger | null; plantMW: number }>()
const settings = defineModel<EmsSettings>('settings', { required: true })

const INFO = computed<Record<EmsFunction, { name: string; text: string }>>(() => ({
  fcr: { name: t('FCR (primer frekans rezervi)'), text: t('Frekans 50 Hz’den saparsa droop ile anında güç verir ya da çeker; ayrılan MW iki yönde hazır tutulur.') },
  'volt-var': { name: t('Volt-VAR (reaktif güç ile gerilim)'), text: t('Fider gerilimi yükselince reaktif güç çeker, düşünce verir; aktif güce dokunmaz.') },
  'volt-watt': { name: t('Volt-Watt'), text: t('Reaktif güç yetmezse gerilim yüksekken şarj, düşükken deşarj eder.') },
  'ramp-smoothing': { name: t('Ramp-rate smoothing (yük dengeleme)'), text: t('Ani yük sıçramalarını batarya karşılar; şebekeden çekiş en fazla ramp limiti kadar hızlı değişir.') },
  backup: { name: t('Backup / UPS'), text: t('Kesinti için enerji ayırır; diğer fonksiyonlar bunun altına inmez. Şebeke gidince ada moduna geçer.') },
  'peak-shaving': { name: t('Peak shaving'), text: t('Sahanın şebekeden çektiği güç eşiği aşınca aşan kısım bataryadan gelir; şarj da yeni bir tepe yaratamaz.') },
  'self-consumption': { name: t('Self-consumption (öz tüketim)'), text: t('Sahanın kullanmadığı güneşi depolar; öğleden sonra ve akşam sahaya verir.') },
  tou: { name: t('ToU (zaman tarifesi)'), text: t('Gece tarifesinde şarj eder, puant tarifesinde deşarj eder.') },
  arbitrage: { name: t('Energy arbitrage'), text: t('Day-ahead fiyatın en ucuz saatlerinde şarj, en pahalı saatlerinde deşarj eder.') },
}))
const isOn = (id: EmsFunction) => settings.value.stack.some((item) => item.id === id && item.on)
const outage = computed(() => settings.value.outageMode !== 'none')
const voltOn = computed(() => isOn('volt-var') || isOn('volt-watt'))
const siteOn = computed(() => isOn('peak-shaving') || isOn('self-consumption') || isOn('tou') || isOn('ramp-smoothing') || isOn('backup') || outage.value)

function toggle(i: number) {
  settings.value = { ...settings.value, stack: settings.value.stack.map((item, j) => (j === i ? { ...item, on: !item.on } : item)) }
}
function move(i: number, by: -1 | 1) {
  const stack = [...settings.value.stack], j = i + by
  if (j < 0 || j >= stack.length) return
  ;[stack[i], stack[j]] = [stack[j], stack[i]]
  settings.value = { ...settings.value, stack }
}
type NumberField = 'socMin' | 'socMax' | 'peakLimitMW' | 'fcrMW' | 'loadPeakMW' | 'pvPeakMW' | 'rampMWPerMin' | 'backupSoc' | 'outageStartH' | 'outageHours'
  | 'criticalShare' | 'gensetMW' | 'gensetStartSoc' | 'gensetStopSoc' | 'feederKV' | 'feederROhm' | 'feederXOhm' | 'vvBand' | 'vvFull'
function set(field: NumberField, event: Event) {
  const value = Number((event.target as HTMLInputElement).value)
  if (Number.isFinite(value)) settings.value = { ...settings.value, [field]: value }
}
const choose = (patch: Partial<EmsSettings>) => { settings.value = { ...settings.value, ...patch } }
/** Input step for powers: a tenth of a megawatt, or a kilowatt for a small plant. */
const mwStep = computed(() => (props.plantMW >= 1 ? .1 : .001))
const preset = (kind: EmsPreset) => { settings.value = emsPreset(kind, props.plantMW) }
const PRESET_LABEL = computed<Record<EmsPreset, string>>(() => ({
  ci: t('C&I'), ev: t('EV şarj'), utility: t('Utility'), datacenter: t('Veri merkezi'), microgrid: t('Microgrid'), distribution: t('Dağıtım'),
}))
const PRESETS = computed(() => EMS_PRESETS.map((id) => ({ id, label: PRESET_LABEL.value[id] })))
const LOADS = computed<{ id: LoadKind; label: string }[]>(() => [{ id: 'factory', label: t('Fabrika / ticari') }, { id: 'datacenter', label: t('Veri merkezi (AI eğitimi)') },
  { id: 'feeder', label: t('Dağıtım fideri (konut + çatı GES)') }, { id: 'evhub', label: t('EV hızlı şarj istasyonu') }])
const OUTAGES = computed<{ id: OutageMode; label: string }[]>(() => [
  { id: 'none', label: t('Şebeke hep var') }, { id: 'daily', label: t('Her gün kesinti (deneme)') }, { id: 'island', label: t('Şebeke yok (off-grid)') },
])
// What the plant is doing now: following the grid, or forming the island's.
const last = computed(() => props.ledger?.history[props.ledger.history.length - 1] ?? null)

const results = computed(() => (props.ledger && props.ledger.seconds > 0 ? emsResults(props.ledger) : null))
const percent = (share: number | null) => (share === null ? '—' : `${number(share * 100, 0)} %`)
const kpis = computed(() => {
  const r = results.value
  if (!r) return []
  const list: { label: string; value: string; note?: string }[] = []
  const grid = settings.value.outageMode !== 'island'
  if (grid && isOn('peak-shaving')) {
    list.push({ label: t('Şebekeden en yüksek çekiş'), value: power(r.peakMW, 2), note: t('bataryasız {v}', { v: power(r.basePeakMW, 2) }) })
    list.push({ label: t('Demand charge tasarrufu'), value: `${number(r.demandSavingEurMonth, 0)} €/${t('ay')}` })
  }
  if (grid && (isOn('tou') || isOn('self-consumption') || isOn('peak-shaving'))) list.push({ label: t('Enerji faturası tasarrufu'), value: `${number(r.energySavingEurDay, 0)} €/${t('gün')}` })
  if (isOn('self-consumption')) list.push({ label: t('Öz tüketim oranı'), value: percent(r.selfConsumption), note: t('bataryasız {v}', { v: percent(r.baseSelfConsumption) }) })
  if (isOn('arbitrage')) list.push({ label: t('Arbitraj geliri'), value: `${number(r.marketEurDay, 0)} €/${t('gün')}`, note: t('day-ahead fiyatla') })
  if (isOn('fcr')) {
    list.push({ label: t('FCR kapasite geliri'), value: `${number(r.fcrEurDay, 0)} €/${t('gün')}` })
    list.push({ label: t('FCR hazır bulunma'), value: percent(r.fcrAvailability) })
  }
  if (isOn('ramp-smoothing'))
    list.push({ label: t('Ramp limiti içinde kalma'), value: percent(r.rampWithin), note: t('bataryasız {v}', { v: percent(r.baseRampWithin) }) })
  if (voltOn.value && r.voltWithin !== null) {
    list.push({ label: t('Gerilim ±%5 bandında'), value: percent(r.voltWithin), note: t('bataryasız {v}', { v: percent(r.baseVoltWithin) }) })
    list.push({ label: t('Gerilim aralığı'), value: `${number(r.vMin, 3)}–${number(r.vMax, 3)} pu`, note: t('bataryasız {a}–{b} pu', { a: number(r.baseVMin, 3), b: number(r.baseVMax, 3) }) })
    if (isOn('volt-var')) list.push({ label: t('Reaktif güç desteği'), value: `${number(r.mvarhDay, 1)} MVArh/${t('gün')}` })
  }
  if (r.islandHours > 0) {
    list.push({ label: t('Ada modunda kritik yük beslemesi'), value: percent(r.served), note: t('bataryasız {v}', { v: percent(r.baseServed) }) })
    list.push({ label: t('Ada modunda geçen süre'), value: `${number(r.islandHours, 1)} ${t('sa')}`, note: r.unservedMWh > .005 ? t('karşılanamayan {v} MWh', { v: number(r.unservedMWh, 2) }) : undefined })
    if (settings.value.gensetMW > 0) {
      list.push({ label: t('Jeneratör çalışması'), value: `${number(r.gensetHoursDay, 1)} ${t('sa')}/${t('gün')}`, note: t('bataryasız {v} sa/gün', { v: number(r.baseGensetHoursDay, 1) }) })
      list.push({ label: t('Yakıt tasarrufu'), value: `${number(r.fuelSavingEurDay, 0)} €/${t('gün')}`, note: t('{a} l/gün yerine {b} l/gün', { a: number(r.baseFuelLDay, 0), b: number(r.fuelLDay, 0) }) })
    }
    if (r.curtailedMWhDay > .005) list.push({ label: t('Kısılan güneş'), value: `${number(r.curtailedMWhDay, 2)} MWh/${t('gün')}` })
  }
  return list
})

// Charts of the last day: the site's power with and without the battery, and the price or the frequency it followed.
const history = computed(() => props.ledger?.history ?? [])
const xs = computed(() => history.value.map((s) => s.tS))
const xTicks = computed(() => {
  const first = xs.value[0] ?? 0, last = xs.value[xs.value.length - 1] ?? 0, list: number[] = []
  for (let tS = Math.ceil(first / 10800) * 10800; tS <= last; tS += 10800) list.push(tS)
  return list
})
const xLabel = (tS: number) => {
  const minutes = Math.floor(tS / 60)
  return `${String(Math.floor((minutes % 1440) / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
}
const hover = ref<number | null>(null)
const powerSeries = computed<LineSeries[]>(() => {
  const list: LineSeries[] = [{ label: t('Batarya'), values: history.value.map((s) => s.batteryMW), color: '#f47230' }]
  if (history.value.some((s) => s.gensetMW > 0)) list.push({ label: t('Jeneratör'), values: history.value.map((s) => s.gensetMW), color: '#2e9e6a' })
  if (history.value.some((s) => s.unservedMW > 0)) list.push({ label: t('Karşılanamayan'), values: history.value.map((s) => s.unservedMW), color: '#c0392b', dash: '2 2' })
  if (siteOn.value) list.unshift(
    { label: t('Saha yükü'), values: history.value.map((s) => s.loadMW), color: '#5f6b78' },
    { label: t('Güneş'), values: history.value.map((s) => s.pvMW), color: '#d9a400' },
    ...(settings.value.outageMode === 'island' ? [] : [
      { label: t('Şebeke, bataryalı'), values: history.value.map((s) => s.gridMW), color: '#257de0' },
      { label: t('Şebeke, bataryasız'), values: history.value.map((s) => s.baseGridMW), color: '#8b96a2', dash: '4 3' },
    ]),
  )
  return list
})
const powerRange = computed(() => {
  const all = powerSeries.value.flatMap((s) => s.values as number[])
  const top = Math.max(1, ...all), bottom = Math.min(0, ...all)
  const step = Math.max(.5, Math.ceil((top - bottom) / 4 / .5) * .5)
  return { min: Math.floor(bottom / step) * step, max: Math.ceil(top / step) * step, step }
})
const peakRef = computed(() => (isOn('peak-shaving') && settings.value.outageMode !== 'island' ? [{ value: settings.value.peakLimitMW, label: t('Tepe eşiği') }] : []))
const priceSeries = computed<LineSeries[]>(() => [{ label: t('Day-ahead fiyat'), values: history.value.map((s) => s.price), color: '#7c5cc4' }])
const freqSeries = computed<LineSeries[]>(() => [{ label: t('Frekans sapması'), values: history.value.map((s) => (s.hz - 50) * 1000), color: '#7c5cc4' }])
const voltSeries = computed<LineSeries[]>(() => [
  { label: t('Gerilim, bataryalı'), values: history.value.map((s) => s.v), color: '#257de0' },
  { label: t('Gerilim, bataryasız'), values: history.value.map((s) => s.baseV), color: '#8b96a2', dash: '4 3' },
])
const qSeries = computed<LineSeries[]>(() => [{ label: t('Reaktif güç'), values: history.value.map((s) => s.mvar), color: '#2e9e6a' }])
const qRange = computed(() => Math.max(1, Math.ceil(props.plantMW * 1.1)))
const showFreq = computed(() => isOn('fcr') || outage.value)
const freqMin = computed(() => (outage.value ? -500 : -200))
</script>

<template>
  <section class="ems panel" :aria-label="t('EMS çalışma modları')">
    <header>
      <div><strong>{{ t('EMS çalışma modları') }}</strong><span>{{ t('Fonksiyonlar öncelik sırasıyla çalışır: üstteki gücü ve enerjiyi önce kullanır.') }}</span></div>
      <fieldset class="presets" :aria-label="t('Hazır ayarlar')">
        <span>{{ t('Hazır ayar') }}</span>
        <button v-for="item in PRESETS" :key="item.id" type="button" @click="preset(item.id)">{{ item.label }}</button>
      </fieldset>
      <p v-if="last" class="mode" :data-island="last.islanded || undefined" role="status">
        <template v-if="last.islanded">{{ t('Ada modu · grid-forming: gerilimi ve frekansı batarya kuruyor') }}<template v-if="last.gensetMW > 0"> · {{ t('jeneratör çalışıyor') }}</template></template>
        <template v-else>{{ t('Şebekeye bağlı · grid-following') }}</template>
      </p>
    </header>

    <div class="setup">
      <ol class="stack">
        <li v-for="(item, i) in settings.stack" :key="item.id" :data-on="item.on || undefined">
          <span class="rank">{{ i + 1 }}</span>
          <label><input type="checkbox" :checked="item.on" @change="toggle(i)">
            <span><strong>{{ INFO[item.id].name }}</strong><small>{{ INFO[item.id].text }}</small></span></label>
          <span class="moves">
            <button type="button" :disabled="i === 0" :title="t('Önceliği yükselt')" :aria-label="t('Önceliği yükselt')" @click="move(i, -1)">▲</button>
            <button type="button" :disabled="i === settings.stack.length - 1" :title="t('Önceliği düşür')" :aria-label="t('Önceliği düşür')" @click="move(i, 1)">▼</button>
          </span>
        </li>
      </ol>
      <div class="fields">
        <label>{{ t('SoC alt sınırı') }} <span><input type="number" min="0" max="50" step="1" :value="settings.socMin" @change="set('socMin', $event)"> %</span></label>
        <label>{{ t('SoC üst sınırı') }} <span><input type="number" min="50" max="100" step="1" :value="settings.socMax" @change="set('socMax', $event)"> %</span></label>
        <label v-if="isOn('peak-shaving')">{{ t('Peak shaving eşiği') }} <span><input type="number" min="0" :step="mwStep" :value="settings.peakLimitMW" @change="set('peakLimitMW', $event)"> MW</span></label>
        <label v-if="isOn('fcr')">{{ t('FCR için ayrılan güç') }} <span><input type="number" min="0" :max="plantMW" :step="mwStep" :value="settings.fcrMW" @change="set('fcrMW', $event)"> MW</span></label>
        <label v-if="isOn('ramp-smoothing')">{{ t('Ramp limiti') }} <span><input type="number" min="0" :step="mwStep / 2" :value="settings.rampMWPerMin" @change="set('rampMWPerMin', $event)"> MW/{{ t('dk') }}</span></label>
        <label v-if="isOn('backup')">{{ t('Backup için ayrılan doluluk') }} <span><input type="number" min="0" max="90" step="5" :value="settings.backupSoc" @change="set('backupSoc', $event)"> %</span></label>
        <label v-if="siteOn">{{ t('Yük tipi') }} <select :value="settings.loadKind" @change="choose({ loadKind: ($event.target as HTMLSelectElement).value as LoadKind })">
          <option v-for="item in LOADS" :key="item.id" :value="item.id">{{ item.label }}</option></select></label>
        <label>{{ t('Şebeke') }} <select :value="settings.outageMode" @change="choose({ outageMode: ($event.target as HTMLSelectElement).value as OutageMode })">
          <option v-for="item in OUTAGES" :key="item.id" :value="item.id">{{ item.label }}</option></select></label>
        <label v-if="settings.outageMode === 'daily'">{{ t('Kesinti başlangıcı / süresi') }} <span class="pair">
          <input type="number" min="0" max="23" step="1" :value="settings.outageStartH" :aria-label="t('Kesinti başlangıcı')" @change="set('outageStartH', $event)"> :00 ·
          <input type="number" min="0.25" max="24" step="0.25" :value="settings.outageHours" :aria-label="t('Kesinti süresi')" @change="set('outageHours', $event)"> {{ t('sa') }}</span></label>
        <label v-if="outage">{{ t('Kritik yük payı') }} <span><input type="number" min="0" max="100" step="5" :value="settings.criticalShare" @change="set('criticalShare', $event)"> %</span></label>
        <label v-if="outage">{{ t('Jeneratör gücü') }} <span><input type="number" min="0" :step="mwStep" :value="settings.gensetMW" @change="set('gensetMW', $event)"> MW</span></label>
        <label v-if="outage && settings.gensetMW > 0">{{ t('Jeneratör başlat / durdur') }} <span class="pair">
          <input type="number" min="0" max="90" step="5" :value="settings.gensetStartSoc" :aria-label="t('Jeneratör başlatma doluluğu')" @change="set('gensetStartSoc', $event)"> /
          <input type="number" min="10" max="100" step="5" :value="settings.gensetStopSoc" :aria-label="t('Jeneratör durdurma doluluğu')" @change="set('gensetStopSoc', $event)"> %</span></label>
        <label v-if="voltOn">{{ t('Fider gerilimi') }} <span><input type="number" min="1" step="0.5" :value="settings.feederKV" @change="set('feederKV', $event)"> kV</span></label>
        <label v-if="voltOn">{{ t('Fider R / X') }} <span class="pair">
          <input type="number" min="0" step="0.5" :value="settings.feederROhm" :aria-label="t('Fider direnci')" @change="set('feederROhm', $event)"> /
          <input type="number" min="0" step="0.5" :value="settings.feederXOhm" :aria-label="t('Fider reaktansı')" @change="set('feederXOhm', $event)"> Ω</span></label>
        <label v-if="isOn('volt-var')">{{ t('Volt-VAR ölü bant / tam') }} <span class="pair">
          <input type="number" min="0" max="5" step="0.5" :value="settings.vvBand" :aria-label="t('Volt-VAR ölü bant')" @change="set('vvBand', $event)"> /
          <input type="number" min="1" max="10" step="0.5" :value="settings.vvFull" :aria-label="t('Volt-VAR tam tepki')" @change="set('vvFull', $event)"> %</span></label>
        <label v-if="siteOn">{{ t('Saha tepe yükü') }} <span><input type="number" min="0" :step="mwStep" :value="settings.loadPeakMW" @change="set('loadPeakMW', $event)"> MW</span></label>
        <label v-if="siteOn">{{ t('Güneş kurulu gücü') }} <span><input type="number" min="0" :step="mwStep" :value="settings.pvPeakMW" @change="set('pvPeakMW', $event)"> MW</span></label>
        <p class="note">{{ t('Yük, güneş, fiyat ve frekans eğrileri sentetik ve temsilidir. Tarife: gece {n}, gündüz {d}, puant {p} €/MWh; demand charge {c} €/MW·ay; FCR {f} €/MW·sa.', {
          n: TARIFF.energy.night, d: TARIFF.energy.day, p: TARIFF.energy.peak, c: number(TARIFF.demandPerMWMonth, 0), f: TARIFF.fcrPerMWh }) }}</p>
      </div>
    </div>

    <template v-if="results">
      <dl class="kpis">
        <div v-for="kpi in kpis" :key="kpi.label"><dt>{{ kpi.label }}</dt><dd>{{ kpi.value }}</dd><small v-if="kpi.note">{{ kpi.note }}</small></div>
      </dl>
      <div class="charts">
        <LineChart v-model:hover="hover" :title="t('Saha ve batarya gücü')" unit="MW" :xs="xs" :series="powerSeries" :min="powerRange.min" :max="powerRange.max"
          :y-step="powerRange.step" :x-ticks="xTicks" :x-label="xLabel" :digits="2" :refs="peakRef"/>
        <LineChart v-if="isOn('arbitrage')" v-model:hover="hover" :title="t('Day-ahead fiyat')" unit="€/MWh" :xs="xs" :series="priceSeries" :min="0" :max="200" :y-step="50"
          :x-ticks="xTicks" :x-label="xLabel" :digits="0"/>
        <LineChart v-if="voltOn" v-model:hover="hover" :title="t('Bağlantı noktası gerilimi')" unit="pu" :xs="xs" :series="voltSeries" :min="0.92" :max="1.08" :y-step="0.04" :tick-digits="2"
          :x-ticks="xTicks" :x-label="xLabel" :digits="3" :refs="[{ value: 0.95, label: '0,95' }, { value: 1.05, label: '1,05' }]"/>
        <LineChart v-if="isOn('volt-var')" v-model:hover="hover" :title="t('Reaktif güç')" unit="MVAr" :xs="xs" :series="qSeries" :min="-qRange" :max="qRange"
          :x-ticks="xTicks" :x-label="xLabel" :digits="2"/>
        <LineChart v-if="showFreq" v-model:hover="hover" :title="t('Frekans sapması')" unit="mHz" :xs="xs" :series="freqSeries" :min="freqMin" :max="200" :y-step="100"
          :x-ticks="xTicks" :x-label="xLabel" :digits="0" :refs="[{ value: -10, label: t('deadband') }, { value: 10, label: '' }]"/>
      </div>
    </template>
    <p v-else class="note">{{ t('Senaryo ayarlarında Oynat’a basınca sonuçlar burada birikir.') }}</p>
  </section>
</template>

<style scoped>
.ems { display:grid; gap:12px; padding:12px 14px; }
header { display:flex; flex-wrap:wrap; align-items:flex-start; justify-content:space-between; gap:8px 20px; }
header > div:first-child { display:grid; gap:2px; }
header span { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.presets { display:flex; flex-wrap:wrap; align-items:center; gap:6px; min-inline-size:0; margin:0; padding:0; border:0; }
.presets span { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.mode { flex-basis:100%; margin:0; padding:5px 9px; --tone:var(--accent); border:1px solid; border-color:color-mix(in srgb, var(--tone) 45%, var(--line, #e2e6ea)); background:color-mix(in srgb, var(--tone) 9%, var(--panel, #fff)); border-radius:6px; font-size:var(--text-sm, 12.5px); }
.mode[data-island] { --tone:var(--success); }
.fields label { white-space:nowrap; }
.fields select { max-width:170px; min-width:0; padding:3px 6px; border:1px solid var(--line, #e2e6ea); border-radius:5px; font:inherit; font-size:var(--text-sm, 12.5px); }
.fields .pair input { width:52px; }
.presets button { padding:4px 10px; border:1px solid var(--line, #e2e6ea); border-radius:6px; background:none; color:var(--text, #1f2933); font:inherit; font-size:var(--text-xs, 11.5px); cursor:pointer; }
.presets button:hover { background:var(--hover, #f2f4f6); }
.setup { display:grid; grid-template-columns:minmax(0, 1.4fr) minmax(0, 1fr); gap:12px 20px; }
@media (max-width: 900px) { .setup { grid-template-columns:1fr; } }
.stack { display:grid; gap:6px; margin:0; padding:0; list-style:none; }
.stack li { display:grid; grid-template-columns:auto 1fr auto; align-items:center; gap:10px; padding:7px 9px; border:1px solid var(--line, #e2e6ea); border-radius:6px; opacity:.62; }
.stack li[data-on] { border-color:#c9d9f5; background:var(--tint, #edf3fd); opacity:1; }
.rank { display:grid; place-items:center; width:20px; height:20px; border-radius:50%; background:var(--soft, #f2f5f7); color:var(--dim, #5f6b78); font-size:11px; font-weight:600; }
.stack label { display:flex; align-items:flex-start; gap:8px; cursor:pointer; }
.stack label input { flex:none; width:auto; height:auto; margin:3px 0 0; }
.stack label span { display:grid; gap:1px; }
.stack small { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.moves { display:flex; gap:2px; }
.moves button { width:24px; height:24px; padding:0; border:1px solid var(--line, #e2e6ea); border-radius:5px; background:var(--panel, #fff); color:var(--dim, #5f6b78); font-size:9px; cursor:pointer; }
.moves button:disabled { opacity:.35; cursor:default; }
.fields { display:grid; align-content:start; gap:7px; }
.fields label { display:flex; align-items:center; justify-content:space-between; gap:10px; font-size:var(--text-sm, 12.5px); }
.fields label span { display:inline-flex; align-items:center; gap:5px; color:var(--dim, #5f6b78); }
.fields input { width:76px; padding:3px 6px; border:1px solid var(--line, #e2e6ea); border-radius:5px; font:inherit; font-variant-numeric:tabular-nums; text-align:right; }
.note { margin:0; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.kpis { display:grid; grid-template-columns:repeat(auto-fill, minmax(170px, 1fr)); gap:8px; margin:0; }
.kpis div { display:grid; gap:1px; padding:8px 10px; border:1px solid var(--line, #e2e6ea); border-radius:6px; }
.kpis dt { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.kpis dd { margin:0; font-size:16px; font-weight:600; font-variant-numeric:tabular-nums; }
.kpis small { color:var(--faint, #8b96a2); font-size:var(--text-xs, 11.5px); }
.charts { display:grid; grid-template-columns:repeat(auto-fit, minmax(320px, 1fr)); gap:12px; }
</style>
