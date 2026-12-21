<script setup lang="ts">
import { computed, inject, onBeforeUnmount, onMounted, ref, shallowRef, watch, type Component } from 'vue'
import { Activity, Droplets, Factory, Flame, Gauge, Pause, Play, RotateCcw, SlidersHorizontal, Zap } from 'lucide-vue-next'
import { latest, number, session, utc, type Asset, type ChartSample } from '../../api'
import { manifestKey, useLoad } from '../../context'
import { usable } from '../../fleetMap'
import { t } from '../../i18n'
import { assetName, qualityLabel, sourceLabel } from '../../navigation'
import { groups, type GroupId } from './layout'
import { duration, initialFrame, scenarios, sensors, signals, simulate, stepSeconds, type Frame, type Scenario, type Signal } from './model'
import { declaredSignals, observedBaseline, readThermal, type ThermalSamples } from './telemetry'
import ThermalBalance from './ThermalBalance.vue'
import ThermalStage from './ThermalStage.vue'
import ThermalTrend from './ThermalTrend.vue'
import PlantTwin from '../twin/PlantTwin.vue'
import type { TwinModel } from '../twin/types'
import './thermal.css'

const props = defineProps<{ site: string; name: string; asset: Asset; at: number | null }>()
const manifest = inject(manifestKey, ref(null))
const canOpen = (id: string) => manifest.value?.some(m => m.id === id && m.enabled !== false)
const selected = ref<Signal>('active_power'), scenario = ref<Scenario>('ramp')
const setting = computed(() => scenarios[scenario.value])
const magnitude = ref<number>(setting.value.initial), speed = ref(30)
watch(scenario, () => { magnitude.value = setting.value.initial }, { flush: 'sync' })
const comparing = ref(false), secondScenario = ref<Scenario>('auxiliary')
const secondSetting = computed(() => scenarios[secondScenario.value])
const secondMagnitude = ref<number>(secondSetting.value.initial)
watch(secondScenario, () => { secondMagnitude.value = secondSetting.value.initial }, { flush: 'sync' })
const declared = computed(() => declaredSignals(props.asset))
const rating = computed(() => {
  const mw = props.asset.capacity_mw
  return typeof mw === 'number' && Number.isFinite(mw) && mw > 0 ? mw : 0
})
const clock = ref(Date.now()), atTime = computed(() => props.at ?? clock.value)
const elapsed = ref(0), playing = ref(false)
type Trial = { frames: Frame[]; comparison?: Frame[]; sourceTime?: string; measured: number }
const trial = shallowRef<Trial>(), step = computed(() => Math.floor(elapsed.value/stepSeconds))
const readings = useLoad<ThermalSamples>(async abort => {
  if (trial.value) return {}
  return readThermal({ site_id: props.site, equipment_id: props.asset.id }, declared.value, props.at ?? Date.now(), abort)
})
const samples = computed(() => readings.error.value ? {} : readings.data.value || {})
const points = computed(() => Object.fromEntries(signals.map(id => [id, latest(samples.value[id] || [])])) as Partial<Record<Signal, ChartSample>>)
const measuredValues = computed(() => {
  const values: Partial<Frame> = {}
  for (const id of declared.value) {
    const p = points.value[id]
    if (p && usable(p, atTime.value, sensors[id].unit)) values[id] = p.normalized_value!
  }
  return values
})
const times = computed(() => Object.fromEntries(declared.value.map(key => [key, Date.parse(points.value[key]?.source_time || '')])))
const comparison = computed(() => trial.value?.comparison?.[step.value])
const values = computed(() => trial.value?.frames[step.value] || measuredValues.value)
const source = computed(() => {
  if (trial.value) return t('Tarayıcı simülasyonu')
  if (session.value?.simulation === 'fleet-demo') return t(props.at===null ? 'Sentetik tesis ölçümleri' : 'Geçmiş sentetik ölçümler')
  return t(props.at===null ? 'Tesis ölçümleri' : 'Geçmiş tesis ölçümleri')
})
const mode = computed(() => !trial.value ? 'observation' : playing.value ? 'running' : elapsed.value >= duration ? 'complete' : 'paused')
const summarySignals: Signal[] = ['active_power','fuel_gas_flow','main_steam_pressure','condenser_pressure']
const observed = computed(() => observedBaseline(samples.value, atTime.value))
const base = computed(() => initialFrame(rating.value, observed.value))
const initialSource = computed(() => trial.value ? trial.value.sourceTime : base.value.useMeter ? points.value.active_power?.source_time : undefined)
const baselinePower = computed(() => trial.value?.frames[0].active_power ?? base.value.frame.active_power)
const measuredCount = computed(() => trial.value?.measured ?? (base.value.useMeter ? Object.keys(observed.value).length : 0))
const progressLabel = computed(() => t(playing.value ? 'Çalışıyor' : elapsed.value>=duration ? 'Tamamlandı' : 'Duraklatıldı'))
const context = computed(() => ({site:props.site,equipment:props.asset.id}))
const atlasQuery = computed(() => ({ ...context.value, at: props.at===null ? undefined : new Date(props.at).toISOString() }))
const trendQuery = computed(() => ({ ...context.value, signal:selected.value, ...(props.at===null ? {} :
  { start:new Date(props.at-120000).toISOString(), end:new Date(props.at+1).toISOString() }) }))
const timecode = (s: number) => [Math.floor(s/60), Math.floor(s%60)].map(v=>String(v).padStart(2,'0')).join(':')
function delta(id: Signal) {
  if (!trial.value) return '—'
  const change = trial.value.frames[step.value][id] - trial.value.frames[0][id]
  const rounded = Number(change.toFixed(sensors[id].digits))
  return (rounded>0 ? '+' : '') + number(rounded, sensors[id].digits)
}
function pointStatus(id: Signal) {
  if (!declared.value.includes(id)) return t('Katalogda yok')
  const p = points.value[id]
  if (!p) return t(readings.loading.value ? 'Yükleniyor…' : 'Örnek yok')
  if (p.quality.toLowerCase()!=='good') return qualityLabel(p.quality)
  if (p.normalized_unit!==sensors[id].unit) return t('Birim uyuşmuyor')
  if (!Number.isFinite(p.normalized_value)) return t('Eksik')
  return t(measuredValues.value[id]===undefined ? 'Eski örnek' : 'İyi')
}
let poll: number | undefined, playback: number | undefined, lastTick = 0
function pause() { window.clearInterval(playback); playing.value = false }
function advance() {
  const now = performance.now()
  elapsed.value = Math.min(duration, elapsed.value+(now-lastTick)*speed.value/1000)
  lastTick = now
  if (elapsed.value>=duration) pause()
}
function play() {
  if (!trial.value || playing.value) return
  if (elapsed.value>=duration) elapsed.value = 0
  lastTick = performance.now()
  playing.value = true
  playback = window.setInterval(advance, 120)
}
function start() {
  if (!rating.value || trial.value) return
  // Re-evaluate freshness at the click, before freezing the source samples.
  clock.value = Date.now()
  const frozen = base.value.frame
  trial.value = { frames: simulate(rating.value,frozen,scenario.value,magnitude.value),
    comparison: comparing.value ? simulate(rating.value,frozen,secondScenario.value,secondMagnitude.value) : undefined,
    sourceTime: initialSource.value, measured: measuredCount.value }
  elapsed.value=0; play()
}
function reset() { pause(); elapsed.value=0; clock.value=Date.now(); trial.value=undefined; simMode.value=false }
function seek(event: Event) { pause(); elapsed.value=Number((event.target as HTMLInputElement).value) }
function refresh() {
  clock.value=Date.now()
  if (!document.hidden && !trial.value && props.at===null && !readings.loading.value) readings.refresh()
}
function visibility() { if (document.hidden && playing.value) { advance(); pause() } else if (!document.hidden) refresh() }
onMounted(() => { poll=window.setInterval(refresh,5000); document.addEventListener('visibilitychange',visibility) })
onBeforeUnmount(() => { pause(); window.clearInterval(poll); document.removeEventListener('visibilitychange',visibility) })
// The shared Plants frame: masthead with telemetry/simulation, readout strip, inspector and sensor panel;
// the scenario lab takes the sensor panel's place in simulation, as HES's simulation does.
const simMode = ref(false), sim = computed(() => simMode.value || !!trial.value)
function changeMode(next: 'telemetry' | 'simulation') { if (next==='telemetry') reset(); else simMode.value=true }
const shown = (id: Signal) => number(values.value[id],sensors[id].digits)
const metricIcons: Record<string, Component> = { active_power:Zap, fuel_gas_flow:Flame, main_steam_pressure:Gauge, condenser_pressure:Droplets }
const twin = computed<TwinModel>(() => ({
  icon: Factory, name: props.name,
  subtitle: [t('Termik dijital ikiz'), assetName(props.asset), t('Doğal gaz kombine çevrimi'), ...(rating.value ? [number(rating.value)+' MW'] : [])].join(' · '),
  simulation: sim.value, history: props.at!==null,
  atlas: canOpen('atlas') ? { name:'atlas', query:atlasQuery.value } : undefined,
  values: values.value, simulated: !!trial.value,
  metrics: summarySignals.map(id => ({ id, icon:metricIcons[id] ?? Gauge, name:t(sensors[id].name), value:shown(id), unit:sensors[id].unit })),
  metricsLabel: t(trial.value ? 'Senaryo sonuçları' : 'Ünite ölçümleri'),
  inspector: { selected: selected.value, tag: sensors[selected.value].tag, name: t(sensors[selected.value].name), value: shown(selected.value), unit: sensors[selected.value].unit,
    trend: !trial.value && canOpen('trend') ? { name:'trend', query:trendQuery.value } : undefined },
  sensors: sim.value ? undefined : { ready: signals.filter(id => measuredValues.value[id]!==undefined).length,
    rows: signals.map(id => ({ id, tag:sensors[id].tag, name:t(sensors[id].name), value:shown(id), unit:sensors[id].unit, ready:measuredValues.value[id]!==undefined, title:pointStatus(id) })),
    footer: source.value+' · '+(props.at===null ? t('5 sn yenileme') : utc(new Date(props.at).toISOString())+' UTC') },
}))
</script>
<template>
  <PlantTwin class="thermal-workspace" :data-mode="mode" :aria-label="t('Termik dijital ikiz')" :model="twin" @mode="changeMode" @select="selected=$event as Signal">
    <template #notice>
      <p v-if="readings.error.value && !trial" class="notice error" role="alert">{{ t(readings.error.value) }} <button type="button" @click="readings.refresh">{{ t('Yeniden dene') }}</button></p>
    </template>
    <template #scene>
      <ThermalStage :selected="selected" :values="values" :source="trial ? source+' · '+timecode(step*stepSeconds) : source"
        :motion="(trial ? playing : at===null) && rating ? Math.max(0,(values.active_power??0)/rating) : 0" @select="selected=$event"/>
    </template>
    <template #status> · {{ trial ? t('Senaryo')+' · T+'+timecode(step*stepSeconds) : pointStatus(selected) }}<template v-if="!trial && points[selected]"> · {{ sourceLabel(points[selected]!.source) }} · <time :datetime="points[selected]!.source_time">{{ utc(points[selected]!.source_time) }} UTC</time></template></template>
    <template v-if="sim" #side>
      <aside class="thermal-inspector">
      <section class="thermal-lab" :aria-label="t('Senaryo laboratuvarı')">
        <h3><SlidersHorizontal :size="17"/>{{ t('Senaryo laboratuvarı') }}</h3>
        <label>{{ t('Senaryo') }}<select v-model="scenario" :aria-label="t('Senaryo')" :disabled="!!trial"><option v-for="(s,id) in scenarios" :key="id" :value="id">{{ t(s.name) }}</option></select></label>
        <p class="scenario-detail">{{ t(setting.detail) }}</p>
        <label class="thermal-input"><span>{{ t(setting.parameter) }} <output>{{ ['turndown','circulation'].includes(scenario) ? '−' : scenario==='recovery' ? '' : '+' }}{{ number(magnitude) }} {{ setting.unit }}</output></span>
          <input type="range" :aria-label="t(setting.parameter)" v-model.number="magnitude" :min="setting.min" :max="setting.max" step="1" :disabled="!!trial"/></label>
        <label class="thermal-compare-toggle"><input type="checkbox" v-model="comparing" :disabled="!!trial"/>{{ t('İkinci senaryoyla karşılaştır') }}</label>
        <div v-if="comparing" class="compare-settings">
          <label>{{ t('Karşılaştırma senaryosu') }}<select v-model="secondScenario" :aria-label="t('Karşılaştırma senaryosu')" :disabled="!!trial"><option v-for="(s,id) in scenarios" :key="id" :value="id">{{ t(s.name) }}</option></select></label>
          <p class="scenario-detail">{{ t(secondSetting.detail) }}</p>
          <label class="thermal-input"><span>{{ t(secondSetting.parameter) }} <output>{{ number(secondMagnitude) }} {{ secondSetting.unit }}</output></span>
            <input type="range" :aria-label="t('Karşılaştırma büyüklüğü')" v-model.number="secondMagnitude" :min="secondSetting.min" :max="secondSetting.max" step="1" :disabled="!!trial"/></label>
        </div>
        <div class="thermal-timing"><label>{{ t('Oynatma hızı') }} <select v-model.number="speed" :aria-label="t('Oynatma hızı')"><option v-for="s in [1,15,30,60]" :key="s" :value="s">{{ s }}×</option></select></label>
          <span>{{ t('Süre') }} <b>15 {{ t('dk') }}</b></span></div>
        <p v-if="rating" class="thermal-base"><b>{{ t('Başlangıç yükü') }} · {{ number(baselinePower) }} MW</b>
          <span v-if="initialSource">{{ t('Ölçümden') }} · {{ utc(initialSource,false) }} UTC · {{ measuredCount }}/{{ signals.length }} {{ t('etiket') }}</span>
          <span v-else>{{ t('Model referansı · nominal gücün %80’i') }}</span>
          <span v-if="initialSource && measuredCount < signals.length">{{ signals.length - measuredCount }} {{ t('etiket modelden tamamlandı') }}</span></p>
        <p v-else class="thermal-base">{{ t('Simülasyon için katalogda nominal güç gereklidir.') }}</p>
        <div v-if="!trial" class="thermal-play"><button class="primary" type="button" :disabled="!rating" @click="start"><Play :size="15"/>{{ t('Simülasyonu başlat') }}</button></div>
        <div v-else class="thermal-playback">
          <div><span role="status">{{ progressLabel }}</span><output>{{ timecode(step*stepSeconds) }} / 15:00</output></div>
          <input type="range" :aria-label="t('Senaryo zamanı')" :value="step*stepSeconds" min="0" :max="duration" :step="stepSeconds" @input="seek"/>
          <div class="thermal-play">
            <button v-if="playing" type="button" class="primary" @click="pause"><Pause :size="15"/>{{ t('Duraklat') }}</button>
            <button v-else type="button" class="primary" @click="play"><Play :size="15"/>{{ t(elapsed>=duration?'Yeniden oynat':'Sürdür') }}</button>
            <button type="button" @click="reset"><RotateCcw :size="14"/>{{ t('İzlemeye dön') }}</button>
          </div>
        </div>
        <small class="thermal-local">{{ t('Senaryo sonuçları bu sekmede hesaplanır.') }}</small>
      </section>
      </aside>
    </template>
    <section class="thermal-sensor-detail" :aria-label="t('Seçili sensör')">
      <div class="thermal-detail-title"><code>{{ sensors[selected].tag }}</code><span>{{ trial ? t('Senaryo') : pointStatus(selected) }}</span></div>
      <h3>{{ t(sensors[selected].name) }}</h3>
      <p><strong>{{ number(values[selected],sensors[selected].digits) }}</strong> {{ sensors[selected].unit }}
        <small v-if="trial">Δ {{ delta(selected) }} {{ sensors[selected].unit }}</small></p>
      <div v-if="comparison" class="compare-values" :aria-label="t('Aynı başlangıç ve zaman')">
        <div><span>A · {{ t(setting.name) }}</span><b>{{ number(values[selected],sensors[selected].digits) }} {{ sensors[selected].unit }}</b></div>
        <div><span>B · {{ t(secondSetting.name) }}</span><b>{{ number(comparison[selected],sensors[selected].digits) }} {{ sensors[selected].unit }}</b></div>
        <div data-comparison-gap><span>{{ t('Fark (B − A)') }}</span><b>{{ number(comparison[selected] - trial!.frames[step][selected],sensors[selected].digits) }} {{ sensors[selected].unit }}</b></div>
      </div>
      <ThermalTrend :comparison="trial?.comparison" :signal="selected" :samples="samples[selected] || []" :at="atTime" :frames="trial?.frames" :step="step"/>
    </section>
    <ThermalBalance :values="values" :times="trial ? undefined : times" :source="trial && comparing ? source+' · A' : source" :selected="selected" @select="selected=$event"/>
    <section class="thermal-register">
      <header><h3><Activity :size="17"/>{{ t('Sensör etiketleri') }}</h3><span>{{ trial ? t('Senaryo')+' · '+timecode(step*stepSeconds) : source }}</span></header>
      <div class="thermal-table-scroll" tabindex="0" role="region" :aria-label="t('Sensör etiketleri')">
        <table><thead><tr><th>{{ t('Etiket') }}</th><th>{{ t('Ölçüm noktası') }}</th><th>{{ t('Ekipman') }}</th><th>{{ t(trial?'Senaryo değeri':'Ölçülen değer') }}</th>
          <th>{{ t(trial?'Başlangıç':'Kalite') }}</th><th>{{ t(trial?'Değişim':'Kaynak ve zaman') }}</th></tr></thead>
          <tbody><tr v-for="id in signals" :key="id" :data-signal="id" :class="{chosen:id===selected}">
            <td><button type="button" :aria-pressed="selected===id" @click="selected=id"><i :style="{background:groups[sensors[id].group as GroupId].color}"/>{{ sensors[id].tag }}</button></td>
            <td>{{ t(sensors[id].name) }}</td><td>{{ t(groups[sensors[id].group as GroupId].name) }}</td>
            <td class="reading-value">{{ number(values[id],sensors[id].digits) }} <small>{{ sensors[id].unit }}</small></td>
            <template v-if="trial"><td>{{ number(trial.frames[0][id],sensors[id].digits) }} {{ sensors[id].unit }}</td><td>{{ delta(id) }} {{ sensors[id].unit }}</td></template>
            <template v-else><td>{{ pointStatus(id) }}</td><td>{{ points[id] ? sourceLabel(points[id]!.source)+' · '+utc(points[id]!.source_time)+' UTC' : '—' }}</td></template>
          </tr></tbody>
        </table>
      </div>
    </section>
  </PlantTwin>
</template>
