<script setup lang="ts">
import { computed } from 'vue'
import { ChartNoAxesCombined, FlaskConical, Pause, Play, RotateCcw } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import { disturbance, duration, presets, ratedFlow, reference, secondsPerStep, timeLabel, type Frame, type Scenario } from './model'

const props = defineProps<{
  scenario: Scenario; inflow: number; gate: number; capacity: number; referenceCapacity: boolean
  frames: Frame[]; comparison?: Frame[]; magnitude: number; index: number; running: boolean; baseline: number | null
}>()
const emit = defineEmits<{
  choose: [Scenario]; inflow: [number]; gate: [number]; magnitude:[number]; seek: [number]; play: []; reset: []
}>()
const frame = computed(() => props.frames[props.index])
const x = (seconds: number) => 2 + 296 * seconds / duration
const y = (mw: number) => 74 - 70 * mw / props.capacity
const points = computed(() => props.frames.map(f => x(f.seconds).toFixed(1) + ',' + y(f.active_power).toFixed(1)).join(' '))
const played = computed(() => props.frames.slice(0,props.index+1).map(f => x(f.seconds).toFixed(1) + ',' + y(f.active_power).toFixed(1)).join(' '))
const referencePoints = computed(() => props.comparison?.map(f => x(f.seconds).toFixed(1)+','+y(f.active_power).toFixed(1)).join(' '))
const effect = computed(() => disturbance(props.scenario))
const inputNumber = (event: Event) => (event.target as HTMLInputElement).valueAsNumber
</script>
<template>
  <aside class="hy-lab" :aria-label="t('Senaryo laboratuvarı')">
    <h3><FlaskConical :size="17"/>{{ t('Senaryo laboratuvarı') }}</h3>
    <label class="hy-field">{{ t('İşletme senaryosu') }}
      <select :value="scenario" @change="emit('choose',($event.target as HTMLSelectElement).value as Scenario)">
        <option v-for="(preset, key) in presets" :key="key" :value="key">{{ t(preset.title) }}</option>
      </select>
    </label>
    <p class="hy-explain">{{ t(presets[scenario].text) }}</p>
    <label class="hy-slider"><span>{{ t('Gelen su debisi') }} <b>{{ number(ratedFlow(capacity)*inflow/100) }} m³/s</b></span>
      <input type="range" min="0" max="180" step="1" :value="inflow" :aria-label="t('Gelen su debisi')" :aria-valuetext="number(ratedFlow(capacity)*inflow/100)+' m³/s'" @input="emit('inflow',inputNumber($event))"/>
    </label>
    <label class="hy-slider"><span>{{ t('Hedef kanat açıklığı') }} <b>{{ number(gate,0) }}%</b></span>
      <input type="range" min="0" max="100" step="1" :value="gate" :disabled="scenario==='stop'" :aria-label="t('Hedef kanat açıklığı')" @input="emit('gate',inputNumber($event))"/>
    </label>
    <label v-if="effect" class="hy-slider"><span>{{ t(effect.label) }} <b>{{ number(magnitude,1) }} m</b></span>
      <input type="range" min="0" :max="effect.max" step="0.1" :value="magnitude" :aria-label="t(effect.label)" :aria-valuetext="number(magnitude,1)+' m'" @input="emit('magnitude',inputNumber($event))"/>
    </label>
    <div class="hy-playback">
      <div><button type="button" class="hy-run" @click="emit('play')"><component :is="running ? Pause : Play" :size="15" fill="currentColor"/>{{ t(running ? 'Duraklat' : frame.seconds===duration ? 'Tekrar oynat' : 'Oynat') }}</button>
        <button class="hy-rewind" type="button" :title="t('Başa al')" :aria-label="t('Başa al')" @click="emit('reset')"><RotateCcw :size="16"/></button>
        <code class="hy-clock">{{ timeLabel(frame.seconds) }} / {{ timeLabel(duration) }}</code></div>
      <label class="hy-slider"><span>{{ t('Senaryo zamanı') }}<small>30×</small></span>
        <input type="range" min="0" :max="duration" :step="secondsPerStep" :value="frame.seconds" :aria-label="t('Senaryo zamanı')" :aria-valuetext="timeLabel(frame.seconds)" @input="emit('seek',inputNumber($event)/secondsPerStep)"/>
      </label>
    </div>
    <figure class="hy-chart"><figcaption><ChartNoAxesCombined :size="15"/>{{ t('Üretim eğrisi') }} <strong>{{ number(frame.active_power,1) }} MW</strong></figcaption>
      <svg viewBox="0 0 300 80" preserveAspectRatio="none" role="img" :aria-label="t('Otuz dakikalık senaryo gücü')">
        <path d="M2 4H298 M2 39H298 M2 74H298" class="grid"/>
        <polyline class="projection" :points="points"/>
        <polyline class="result" :points="played"/>
        <polyline v-if="referencePoints" class="hy-reference-line" :points="referencePoints"/>
        <line :x1="x(frame.seconds)" :x2="x(frame.seconds)" y1="4" y2="74" class="cursor"/>
        <circle :cx="x(frame.seconds)" :cy="y(frame.active_power)" r="3.4"/>
      </svg><div class="hy-axis"><span>0 {{ t('dk') }}</span><span>15 {{ t('dk') }}</span><span>30 {{ t('dk') }}</span></div>
      <p v-if="comparison" class="hy-comparison-key"><i/>{{ t('İlave etki olmadan') }} · {{ number(comparison[index].active_power,2) }} MW</p>
      <dl><div><dt>{{ t('Üretilen enerji') }}</dt><dd>{{ number(frame.energy,2) }} MWh</dd></div>
        <div v-if="baseline!==null"><dt>{{ t('Başlangıçtaki telemetri') }}</dt><dd>{{ number(baseline,2) }} MW</dd></div></dl>
    </figure>
    <details><summary>{{ t('Model varsayımları') }}</summary><p>{{ t('Geometri ve kotlar Francis tipi referans üniteye aittir. Su dengesi beş saniyelik adımlarla hesaplanır.') }}</p>
      <p>{{ t('Cebri boru basıncı net düşüden hesaplanır. 3B kesitteki çarkın dönüş hızı, debi değişimini görselleştirir.') }}</p>
      <p>{{ t(referenceCapacity ? 'Referans kapasitesi' : 'Ünite anma gücü') }} {{ number(capacity) }} MW · {{ t('Tasarım düşüsü') }} {{ reference.designHead }} m · η {{ reference.efficiency*100 }}%</p>
      <p v-if="scenario==='rack'">{{ t('Izgaradaki birikinti hesaplanan ek düşü kaybını görselleştirir.') }}</p>
      <p>{{ t('Boru hızı temsili iç çap ve debiden hesaplanır. Çarkın görsel hızı anma debisine göre ölçeklenir.') }} Ø {{ number(reference.penstockDiameter,1) }} m · v = Q/A</p>
      <p><code>P = ρgQHη</code> · <a href="https://www.usbr.gov/research/publications/download_product.cfm?id=3093" target="_blank" rel="noopener">{{ t('Güç bağıntısı') }}</a></p>
      <p v-if="effect">{{ t('Ek kayıplar temsili değerlerdir. Izgara kaybı debinin karesiyle ölçeklenir. Mansap kabarması çıkış kotuna eklenir.') }}
        <a href="https://www.usbr.gov/tsc/techreferences/env/Fish%20Protection%20at%20Water%20Diversions.pdf#page=160" target="_blank" rel="noopener">{{ t('Izgara kaybı bağıntısı') }}</a></p>
    </details>
  </aside>
</template>
<style scoped>
.hy-reference-line{fill:none;stroke:#c99d61;stroke-width:1.6;stroke-dasharray:6 4}.hy-comparison-key{display:flex;align-items:center;gap:6px;color:var(--dim);font-size:var(--text-xs);margin-top:5px}.hy-comparison-key i{width:16px;border-top:2px dashed #c99d61}
.hy-lab {min-width:0;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;align-self:start}
h3,figcaption,.hy-playback>div,.hy-slider span,.hy-chart dl>div,.hy-axis{display:flex;align-items:center}
h3{gap:8px;font-size:var(--text-lg);margin-bottom:15px}h3 svg,figcaption svg{color:var(--hy-accent)}
.hy-field,.hy-slider{font-size:var(--text-sm);gap:5px}.hy-field select{font-size:var(--text-md);font-weight:600;width:100%;min-height:34px;padding:6px 9px;border-color:var(--line)}
.hy-explain,.hy-lab details p{font-size:var(--text-sm);color:var(--dim);line-height:1.45;margin-top:7px}
.hy-slider{margin-top:12px}.hy-slider span,.hy-chart dl>div,.hy-axis{justify-content:space-between;gap:6px}
.hy-slider b,.hy-clock,.hy-chart dd,figcaption strong{font-variant-numeric:tabular-nums}
.hy-slider b{color:var(--text);font-weight:620}.hy-slider input{width:100%;margin:0;min-height:18px;padding:0;accent-color:var(--hy-accent);cursor:pointer}
.hy-playback{margin-top:15px;border-top:1px solid var(--line);padding-top:14px}.hy-playback>div{gap:5px}
.hy-run,.hy-rewind{border:1px solid var(--hy-border);border-radius:5px;min-height:32px;padding:4px 10px;font-size:var(--text-sm)}
.hy-run,.hy-run:hover:not(:disabled){background:var(--hy-accent);color:var(--hy-ink)}.hy-rewind{background:transparent;color:var(--dim);padding:4px 7px}
.hy-clock{margin-left:auto;font-size:var(--text-xs);white-space:nowrap;color:var(--dim)}
.hy-chart{margin:12px 0 0;padding-top:14px;border-top:1px solid var(--line)}
figcaption{gap:6px;font-size:var(--text-base);font-weight:650}figcaption strong{margin-left:auto;font-size:var(--text-md);color:var(--hy-accent)}
.hy-chart svg[role=img]{width:100%;height:73px;overflow:visible;margin-top:6px}.hy-chart svg *{vector-effect:non-scaling-stroke}
.grid,.projection,.result,.cursor{fill:none;stroke:var(--line);stroke-width:1}.projection{stroke:var(--hy-accent);stroke-width:1.8;stroke-dasharray:3 3;opacity:.7}.result{stroke:var(--hy-accent);stroke-width:2.5}.cursor{stroke:var(--dim);stroke-dasharray:2 3}.hy-chart circle{fill:var(--hy-accent);stroke:var(--panel)}
.hy-axis,.hy-chart dt{color:var(--dim);font-size:var(--text-xs)}.hy-chart dl{margin:10px 0 0;display:grid;gap:4px}.hy-chart dd{margin:0;font-size:var(--text-sm)}
details{margin-top:13px;border-top:1px solid var(--line);padding-top:10px}summary{font-size:var(--text-sm);color:var(--dim);cursor:pointer}
</style>
