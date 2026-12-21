<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch, watchEffect } from 'vue'
import { Activity, FlaskConical, Pause, Play, RotateCcw } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import { clamp, duration, reference, scenarios, signals, simulate, step, timecode, type Frame, type Scenario, type Signal } from './simulation'
import { scenarioEvents } from './milestones'
import WindChart from './WindChart.vue'

const props = defineProps<{ siteWind: number | null; unitName: string; capacity?: number }>()
const emit = defineEmits<{ frame: [value: Frame | null, playing: boolean, unitScale: boolean, baseline: Frame | null]; select: [id: Signal] }>()
const scenario = ref<Scenario>('gust'), wind = ref(9), severity = ref(100), channel = ref<Signal>('active_power')
const scale = ref<'turbine'|'unit'>('turbine')
const canScale = computed(() => typeof props.capacity === 'number' && Number.isFinite(props.capacity) && props.capacity>0 && props.capacity!==reference.ratedMW)
const unitScale = computed(() => canScale.value && scale.value==='unit')
const capacityMW = computed(() => unitScale.value ? props.capacity : reference.ratedMW)
const cursor = ref(0), active = ref(false), playing = ref(false)
const normal = computed(() => simulate({ scenario:'normal', wind:wind.value, severity:0, capacityMW:capacityMW.value }))
const trial = computed(() => simulate({ scenario:scenario.value, wind:wind.value, severity:severity.value, capacityMW:capacityMW.value }))
const events = computed(() => scenarioEvents(scenario.value,trial.value.frames,normal.value.frames))
const canUseReading = computed(() => props.siteWind !== null && props.siteWind >= 2 && props.siteWind <= 20)
function frameAt(frames: Frame[]) {
  const index = Math.floor(cursor.value/step), a=frames[index], b=frames[Math.min(index+1,duration/step)]
  const mix = (cursor.value-a.time)/step
  const frame = { ...a, time:cursor.value, angle:a.angle+(b.angle-a.angle)*mix }
  for (const signal of signals) frame[signal]=a[signal]+(b[signal]-a[signal])*mix
  return frame
}
const current = computed(() => frameAt(trial.value.frames))
watchEffect(() => emit('frame',active.value ? current.value : null,playing.value,unitScale.value,active.value ? frameAt(normal.value.frames) : null))
let timer: number | undefined, previous=0
function pause() { clearInterval(timer); timer=undefined; playing.value=false }
function leave() { pause(); active.value=false; cursor.value=0 }
function focusSignal(id: Signal) { channel.value=id }
function inspect(kind: Scenario, id: Signal) {
  scenario.value=kind
  focusSignal(id)
  const event=events.value.find(mark => mark.channel===id)
  seek(event?.time ?? 0)
}
function visitEvent(id: Signal, time: number) {
  focusSignal(id)
  emit('select',id)
  seek(time)
}
defineExpose({ leave, focusSignal, inspect })
watch([scenario,wind,severity,capacityMW], leave, { flush:'sync' })
function toggle() {
  if (playing.value) { pause(); return }
  if (cursor.value >= duration) cursor.value=0
  active.value=true; playing.value=true; previous=performance.now()
  timer = window.setInterval(() => {
    const now=performance.now()
    cursor.value=Math.min(duration,cursor.value+(now-previous)*20/1000)
    previous=now
    if (cursor.value>=duration) pause()
  },100)
}
function seek(value: number) { pause(); active.value=true; cursor.value=clamp(value,0,duration) }
function visibility() { if (document.hidden) pause() }
onMounted(()=>document.addEventListener('visibilitychange',visibility))
onBeforeUnmount(()=>{ pause(); document.removeEventListener('visibilitychange',visibility) })
const action = computed(()=>playing.value ? 'Duraklat' : !active.value ? 'Simülasyonu başlat' : cursor.value>=duration ? 'Yeniden oynat' : 'Sürdür')
</script>
<template>
  <section class="wind-lab panel" aria-labelledby="wind-lab-title">
    <header class="wind-panel-title">
      <h2 id="wind-lab-title"><FlaskConical :size="19"/>{{ t('Senaryo laboratuvarı') }}</h2>
      <span class="wind-source" :data-mode="active ? 'scenario' : 'preview'"><i/>{{ t(active ? current.state : 'Model önizlemesi') }}</span>
    </header>
    <div class="wind-experiment">
      <div class="wind-inputs">
        <label>{{ t('Senaryo') }}<select v-model="scenario" :aria-label="t('Senaryo')"><option v-for="(s,id) in scenarios" :key="id" :value="id">{{ t(s[0]) }}</option></select></label>
        <p class="wind-description">{{ t(scenarios[scenario][1]) }}</p>
        <label v-if="canScale">{{ t('Simülasyon kapsamı') }}<select v-model="scale" :aria-label="t('Simülasyon kapsamı')">
          <option value="turbine">{{ t('Referans türbin') }} · {{ reference.ratedMW }} MW</option>
          <option value="unit">{{ unitName }} · {{ number(capacity) }} MW</option>
        </select></label>
        <p v-if="unitScale" class="wind-description">{{ t('Güç ve enerji ünite kapasitesine ölçeklenir. Mekanik etiketler bir referans türbini gösterir.') }}</p>
        <label class="wind-range"><span>{{ t('Ortalama rüzgâr') }}<b>{{ number(wind) }} m/s</b></span>
          <input v-model.number="wind" type="range" min="2" max="20" step=".1" :aria-label="t('Ortalama rüzgâr')"/></label>
        <button v-if="canUseReading" class="wind-use-reading" type="button" @click="wind=Math.round(siteWind!*10)/10"><Activity :size="13"/>{{ t('Tesis ölçümünü kullan') }} · {{ number(siteWind) }} m/s</button>
        <label v-if="scenario!=='normal'" class="wind-range"><span>{{ t('Senaryo şiddeti') }}<b>{{ number(severity,0) }}%</b></span>
          <input v-model.number="severity" type="range" min="0" max="100" step="5" :aria-label="t('Senaryo şiddeti')"/></label>
        <div class="wind-run-actions">
          <button class="primary" type="button" @click="toggle"><component :is="playing ? Pause : Play" :size="15"/>{{ t(action) }}</button>
          <button v-if="active" type="button" :aria-label="t('Başa sar')" :title="t('Başa sar')" @click="seek(0)"><RotateCcw :size="15"/></button>
        </div>
      </div>
      <div class="wind-result">
        <div class="wind-chart-head">
          <label><select v-model="channel" :aria-label="t('Grafik sinyali')" @change="emit('select',channel)"><option v-for="id in signals" :key="id" :value="id">{{ t(reference.sensors[id].tr) }} ({{ reference.sensors[id].unit }})</option></select></label>
          <div class="wind-legend"><span><i/>{{ t('Senaryo') }}</span><span><i/>{{ t('Normal referans') }}</span></div>
        </div>
        <WindChart :normal="normal.frames" :trial="trial.frames" :channel="channel" :time="cursor" :active="active" />
        <div class="wind-playhead"><output>{{ timecode(cursor) }} / {{ timecode(duration) }}</output>
          <input type="range" min="0" :max="duration" :step="step" :value="cursor" :aria-label="t('Simülasyon zamanı')" :aria-valuetext="timecode(cursor)" @input="seek(Number(($event.target as HTMLInputElement).value))"/><span>20×</span>
        </div>
        <dl class="wind-results"><div><dt>{{ t('Senaryo enerjisi') }} · 10 {{ t('dk') }}</dt><dd>{{ number(trial.energy,3) }} <small>MWh</small></dd></div>
          <div><dt>{{ t('Referans enerjisi') }}</dt><dd>{{ number(normal.energy,3) }} <small>MWh</small></dd></div>
          <div><dt>{{ t('Enerji farkı') }}</dt><dd>{{ trial.energy>normal.energy ? '+' : '' }}{{ number(trial.energy-normal.energy,3) }} <small>MWh</small></dd></div></dl>
        <div v-if="events.length" class="wind-events" :aria-label="t('Senaryo anları')"><strong>{{ t('Senaryo anları') }}</strong>
          <button v-for="mark in events" :key="mark.label" type="button" :data-event-channel="mark.channel" @click="visitEvent(mark.channel,mark.time)">
            <time>{{ timecode(mark.time) }}</time><span>{{ t(mark.label) }}</span><b><template v-if="mark.delta!==undefined">Δ {{ mark.delta>0 ? '+' : '' }}</template>{{ number(mark.delta ?? mark.value,reference.sensors[mark.channel].digits) }} {{ reference.sensors[mark.channel].unit }}</b></button>
        </div>
      </div>
    </div>
    <details class="wind-assumptions"><summary>{{ t('Model varsayımları') }} · {{ reference.model }}</summary>
      <p>{{ t('Senaryo tek bir 5 MW referans türbin için hesaplanır. Rotor çapı 126 m, göbek yüksekliği 90 m’dir. Devreye giriş, nominal ve kesme hızları sırasıyla 3, 11,4 ve 25 m/s’dir.') }}</p>
      <p v-if="canScale">{{ t('Ünite ölçeğinde model, tüm kapasite için aynı rüzgârı ve aynı oransal üretimi varsayar.') }}</p>
      <p>{{ t('Modelde jeneratör devri, rotor devrinin 97 katıdır. Yağ basıncı, yatak sürtünmesi ve ısıl gecikmeler yont.io eğitim modeline aittir.') }}
        <a :href="reference.drivetrainSource" target="_blank" rel="noreferrer">{{ t('NREL aktarma organları, Tablo 5-1') }} ↗</a></p>
      <p>{{ t('yont.io güç eğrisini kübik yaklaştırır. Devir ve sıcaklık gecikmeli tepki verir. Titreşim, soğutma ve yeniden kalkış davranışları eğitim varsayımlarıdır. Enerji, beş saniyelik güç adımlarından hesaplanır. Her iki koşu aynı başlangıç rüzgârını kullanır.') }}
        <a :href="reference.source" target="_blank" rel="noreferrer">{{ t('NREL referans türbini, Tablo 1-1') }} ↗</a></p>
    </details>
  </section>
</template>
