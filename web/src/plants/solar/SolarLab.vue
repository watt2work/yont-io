<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ChevronDown, FlaskConical, Pause, Play, RotateCcw } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import { hasStorage, scenarios, simulate, type Conditions, type Experiment, type Ratings, type Scenario, type SensorId, type SolarFrame } from './model'
import reference from './reference.json'

const props = defineProps<{ ratings: Ratings; measured: Partial<Record<keyof Conditions, number | null>> }>()
const emit = defineEmits<{ frame: [frame: SolarFrame]; trajectory: [frames: SolarFrame[]]; inspect: [id: SensorId] }>()
const draft = reactive<Experiment>({ scenario: 'cloud', intensity: scenarios.cloud.initial, minutes: 60, poa: 900, ambient: 25, soc: 50 })
const applied = ref<Experiment>({ ...draft })
const result = shallowRef(simulate(props.ratings, applied.value))
const cursor = ref(30)
const playing = ref(false)
const choices = computed(() => (Object.keys(scenarios) as Scenario[]).filter(id =>
  hasStorage(props.ratings) || (id !== 'charge' && id !== 'discharge')))
const parameter = computed(() => scenarios[draft.scenario])
const dirty = computed(() => (Object.keys(draft) as (keyof Experiment)[]).some(key => draft[key] !== applied.value[key]))
const canCopy = computed(() => props.measured.poa != null && props.measured.ambient != null &&
  (!hasStorage(props.ratings) || props.measured.soc != null))
const frame = computed(() => result.value.frames[cursor.value])
watch(result, run => emit('trajectory', run.frames), { immediate: true })
watch(frame, f => emit('frame', f), { immediate: true })
const last = computed(() => result.value.frames.length - 1)
const ceiling = computed(() => Math.max(1, Math.ceil(Math.max(result.value.referenceMW, ...result.value.frames.map(f => f.net)) / 4) * 4))
const y = (value: number) => 100 - 100 * value / ceiling.value
const line = computed(() => result.value.frames.map(f => (100 * f.minute / last.value).toFixed(3) + ',' + y(f.net).toFixed(3)).join(' '))
let timer: number | undefined
function stop() { window.clearInterval(timer); timer = undefined; playing.value = false }
function play() {
  if (playing.value) { stop(); return }
  if (cursor.value >= last.value) cursor.value = 0
  playing.value = true
  timer = window.setInterval(() => {
    if (document.hidden) { stop(); return }
    cursor.value++
    if (cursor.value >= last.value) stop()
  }, 250)
}
function run() {
  stop()
  applied.value = { ...draft }
  result.value = simulate(props.ratings, applied.value)
  cursor.value = 0
  play()
}
function changeScenario(event: Event) {
  draft.scenario = (event.target as HTMLSelectElement).value as Scenario
  draft.intensity = scenarios[draft.scenario].initial
}
function copyMeasurements() {
  if (!canCopy.value) return
  draft.poa = Math.min(1200, Math.max(0, props.measured.poa!))
  draft.ambient = Math.min(55, Math.max(-30, props.measured.ambient!))
  if (props.measured.soc != null) draft.soc = Math.min(100, Math.max(0, props.measured.soc))
}
onBeforeUnmount(stop)
</script>
<template>
  <section class="solar-lab" aria-labelledby="solar-lab-title">
    <header><FlaskConical :size="18"/><h3 id="solar-lab-title">{{ t('Simülasyon çalışma alanı') }}</h3></header>
    <div class="lab-grid">
      <form class="lab-form" @submit.prevent="run">
        <label>{{ t('Senaryo') }}<select :value="draft.scenario" @change="changeScenario">
          <option v-for="id in choices" :key="id" :value="id">{{ t(scenarios[id].name) }}</option></select></label>
        <label v-if="parameter.max">{{ t(parameter.parameter) }} <span class="range-row">
          <input v-model.number="draft.intensity" type="range" min="0" :max="parameter.max" step="1"/><output>{{ number(draft.intensity) }} {{ parameter.unit }}</output></span></label>
        <label>{{ t('Senaryo süresi') }}<select v-model.number="draft.minutes"><option v-for="n in [30,60,120,240]" :key="n" :value="n">{{ n }} {{ t('dk') }}</option></select></label>
        <details><summary>{{ t('Başlangıç koşulları') }} <ChevronDown :size="14"/></summary><div class="initial-conditions">
          <label>{{ t('Panel düzlemi ışınımı') }} (W/m²)<input v-model.number="draft.poa" type="number" required min="0" max="1200" step="any"/></label>
          <label>{{ t('Ortam sıcaklığı') }} (°C)<input v-model.number="draft.ambient" type="number" required min="-30" max="55" step="any"/></label>
          <label v-if="hasStorage(ratings)">{{ t('Başlangıç doluluğu') }} (%)<input v-model.number="draft.soc" type="number" required min="0" max="100" step="any"/></label>
          <button type="button" :disabled="!canCopy" @click="copyMeasurements">{{ t('Ölçümleri kullan') }}</button>
          <small>{{ t('DC/AC oranı') }} {{ number(reference.dcAcRatio, 2) }} · {{ t('İnvertör verimi') }} {{ number(reference.inverterEfficiency * 100) }}% ·
            {{ t('Sıcaklık katsayısı') }} {{ number(reference.temperatureCoefficient * 100, 2) }}%/°C<span v-if="hasStorage(ratings)"> · {{ t('Tek yön batarya verimi') }} {{ number(reference.batteryEfficiency * 100) }}%</span></small>
        </div></details>
        <button type="submit" class="primary"><Play :size="14"/>{{ t('Simülasyonu çalıştır') }}</button>
        <small v-if="dirty" role="status">{{ t('Yeni ayarlar çalıştırıldığında uygulanır.') }}</small>
      </form>
      <div class="results">
        <div class="result-title"><div><h4>{{ t('Net çıkış gücü') }}</h4><p>{{ t(scenarios[applied.scenario].name) }} · {{ last }} {{ t('dk') }} · MW</p></div>
          <div class="legend"><span><i/>{{ t('Senaryo') }}</span><span><i/>{{ t('Referans') }}</span></div></div>
        <div class="plot" role="img" :aria-label="t('Senaryo ve referans net güç eğrileri')">
          <div class="axis-y"><span v-for="level in [1,.75,.5,.25,0]" :key="level" :style="{top: (100 - level * 100) + '%'}">{{ number(ceiling * level) }}</span></div>
          <div class="plot-lines"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            <path v-for="level in [0,25,50,75,100]" :key="level" :d="'M0 '+level+' H100'" class="grid-rule"/>
            <polygon :points="'0,100 '+line+' 100,100'" class="plot-fill"/>
            <polyline :points="line" class="scenario-line"/>
            <path :d="'M0 '+y(result.referenceMW)+' H100'" class="reference-line"/>
            <path :d="'M'+(100*cursor/last)+' 0 V100'" class="cursor-line"/>
          </svg><span class="plot-dot" :style="{left: (100*cursor/last)+'%', top:y(frame.net)+'%'}"/></div>
          <div class="axis-x"><span v-for="part in [0,.25,.5,.75,1]" :key="part">{{ number(last * part) }}</span></div>
        </div>
        <div class="playback">
          <button type="button" :aria-label="t(playing ? 'Oynatmayı duraklat' : 'Zaman çizelgesini oynat')" @click="play"><component :is="playing ? Pause : Play" :size="15"/></button>
          <button type="button" :aria-label="t('Başlangıca dön')" @click="stop(); cursor = 0"><RotateCcw :size="14"/></button>
          <input v-model.number="cursor" :aria-label="t('Simülasyon dakikası')" type="range" min="0" :max="last" @input="stop"/>
          <output>{{ cursor }} / {{ last }} {{ t('dk') }}</output>
        </div>
        <dl class="energy"><div><dt>{{ t('Senaryo enerjisi') }}</dt><dd>{{ number(result.energy, 2) }} <small>MWh</small></dd></div>
          <div><dt>{{ t('Referans enerji') }}</dt><dd>{{ number(result.referenceMWh, 2) }} <small>MWh</small></dd></div>
          <div><dt>{{ t('Enerji farkı') }}</dt><dd>{{ number(result.energy - result.referenceMWh, 2) }} <small>MWh</small></dd></div></dl>
        <button v-if="applied.scenario === 'shade' || applied.scenario === 'cooling'" type="button" class="inspect-result" @click="emit('inspect',applied.scenario === 'shade' ? 'stringB' : 'sink')">{{ t(applied.scenario === 'shade' ? 'Dizi akımlarını karşılaştır' : 'İnvertör sıcaklığını incele') }}</button>
        <p class="reference-conditions">{{ t('Referans koşulları') }} · {{ number(applied.poa) }} W/m² · {{ number(applied.ambient) }} °C<template v-if="hasStorage(ratings)"> · {{ t('Başlangıç doluluğu') }} {{ number(applied.soc) }}%</template></p>
      </div>
    </div>
  </section>
</template>
<style scoped>
.solar-lab { border:1px solid var(--line); border-radius:9px; background:var(--panel); }
.solar-lab>header,.result-title,.legend,.legend span,.playback,.range-row { display:flex; align-items:center; gap:8px; }
.solar-lab>header { padding:11px 16px; border-bottom:1px solid var(--line); color:var(--accent); }
h3,h4,.result-title p { margin:0; }h3 { font-size:var(--text-lg); color:var(--text); }
.lab-grid { display:grid; grid-template-columns:minmax(195px,24%) minmax(0,1fr); }
.lab-form { display:grid; gap:10px; padding:15px; align-content:start; border-right:1px solid var(--line); }
.lab-form label { display:grid; gap:3px; font-size:var(--text-sm); color:var(--dim); }
.lab-form select,.lab-form input[type=number] { width:100%; min-width:0; min-height:32px; font-size:var(--text-base); }
.lab-form summary { display:flex; align-items:center; justify-content:space-between; cursor:pointer; color:var(--accent); font-size:var(--text-sm); }
.initial-conditions { display:grid; gap:8px; padding:9px 0 2px; }
.lab-form small,.initial-conditions small,.result-title p { color:var(--dim); font-size:var(--text-xs); line-height:1.45; }
.range-row input,.playback input { flex:1; min-width:0; width:100%; accent-color:var(--action); min-height:20px; padding:0; }
.range-row output,.playback output { white-space:nowrap; font-variant-numeric:tabular-nums; color:var(--text); font-size:var(--text-sm); }
.results { padding:14px 18px; min-width:0; }
.result-title { justify-content:space-between; flex-wrap:wrap; }.result-title h4 { font-size:var(--text-md); }
.legend { color:var(--dim); gap:13px; font-size:var(--text-xs); }.legend span { gap:4px; }
.legend i { width:16px; border-top:2px solid var(--series-blue); }.legend span+span i { border-color:var(--dim); border-top-style:dashed; }
.plot { margin:14px 4px 4px 0; position:relative; height:116px; padding:0 0 15px 30px; }
.plot-lines { position:relative; height:100%; }.plot-lines svg { width:100%; height:100%; overflow:visible; }
svg path,svg polyline { vector-effect:non-scaling-stroke; fill:none; }
.grid-rule { stroke:var(--line); }.plot-fill { fill:var(--series-blue); opacity:.09; }.scenario-line { stroke:var(--series-blue); stroke-width:2.6; }
.reference-line { stroke:var(--dim); stroke-dasharray:5 5; stroke-width:1.5; }.cursor-line { stroke:var(--accent); stroke-dasharray:2 4; }
.plot-dot { position:absolute; background:var(--action); width:7px; height:7px; border-radius:50%; transform:translate(-50%,-50%); }
.axis-y { position:absolute; left:0; top:0; bottom:15px; width:24px; }.axis-y span { position:absolute; right:0; transform:translateY(-50%); }
.axis-x { display:flex; justify-content:space-between; margin-top:1px; }.axis-x,.axis-y { font:var(--text-sm) ui-monospace,monospace; color:var(--dim); }
.playback { gap:5px; }.playback button { min-height:28px; padding:4px 6px; }.playback output { min-width:78px; text-align:right; }
.energy { display:flex; gap:clamp(12px,4vw,56px); flex-wrap:wrap; margin:12px 0 0; padding-top:9px; border-top:1px solid var(--line); }
.energy dt { color:var(--dim); font-size:var(--text-xs); }.energy dd { margin:2px 0 0; font-size:var(--text-lg); font-weight:650; font-variant-numeric:tabular-nums; }.energy dd small { font-size:var(--text-xs); font-weight:450; }
.inspect-result { margin-top:10px; font-size:var(--text-sm); color:var(--accent); }.reference-conditions { margin:8px 0 0; color:var(--dim); font-size:var(--text-xs); }
@media(max-width:730px){.lab-grid{grid-template-columns:minmax(0,1fr)}.lab-form{border-right:0;border-bottom:1px solid var(--line)}.results{padding:14px}.energy{gap:16px}}
</style>
