<script setup lang="ts">
import { computed } from 'vue'
import { number, utc, type ChartSample } from '../../api'
import { t } from '../../i18n'
import { duration, sensors, stepSeconds, type Frame, type Signal } from './model'
import { historySeconds } from './telemetry'

const props = defineProps<{ signal: Signal; samples: ChartSample[]; at: number; frames?: Frame[]; comparison?: Frame[]; step: number }>()
const spec = computed(() => sensors[props.signal])
const plot = computed(() => {
  const frames = props.frames
  const end = frames ? duration : props.at/1000
  const from = frames ? 0 : end-historySeconds
  const points = frames ? frames.map((f,i) => ({ time: i*stepSeconds, value: f[props.signal] })) :
    props.samples.map(s => ({ time: Date.parse(s.source_time)/1000, value:
      s.quality.toLowerCase()==='good' && s.normalized_unit===spec.value.unit ? s.normalized_value : null }))
      .filter(p => p.time >= from && p.time <= end)
  const values = points.map(p => p.value).filter((v): v is number => v!==null && Number.isFinite(v))
  const alternative = props.comparison?.map(frame => frame[props.signal]) || []
  values.push(...alternative)
  if (!values.length) return null
  const min = Math.min(...values), max = Math.max(...values)
  const padding = Math.max((max-min)*.12, 10**-spec.value.digits)
  const low = min-padding, high = max+padding
  const x = (time: number) => 3 + 296*(time-from)/(end-from)
  const y = (value: number) => 64 - 60*(value-low)/(high-low)
  let path = '', runPath = '', previous = -Infinity, lastX = 0, lastY = 0
  points.forEach((p, i) => {
    if (p.value===null || !Number.isFinite(p.value)) { previous = -Infinity; return }
    const px = x(p.time), py = y(p.value)
    path += (p.time-previous > 60 ? ' M' : ' L') + px.toFixed(2) + ',' + py.toFixed(2)
    previous = p.time
    if (!frames || i <= props.step) { lastX=px; lastY=py; runPath=path }
  })
  const comparisonPath = alternative.map((v,i) => (i===0 ? 'M' : 'L') + x(i*stepSeconds).toFixed(2) + ',' + y(v).toFixed(2)).join(' ')
  return { low, high, comparisonPath, secondY: alternative.length ? y(alternative[props.step]) : undefined, path, runPath, lastX, lastY, baseline: frames ? y(frames[0][props.signal]) : null,
    from: frames ? '0:00' : utc(new Date(from*1000).toISOString(),false),
    end: frames ? '15:00' : utc(new Date(end*1000).toISOString(),false) }
})
</script>
<template>
  <div v-if="plot" class="thermal-chart" :aria-label="t(spec.name)+' · '+spec.unit">
    <div class="chart-axis"><span>{{ number(plot.high,spec.digits) }}</span><span>{{ number(plot.low,spec.digits) }}</span></div>
    <svg viewBox="0 0 302 68" preserveAspectRatio="none" role="img" :aria-label="t(frames ? 'Seçili sensörün senaryo eğrisi' : 'Seçili sensörün son iki dakikadaki ölçümleri')">
      <path d="M0 5H302 M0 34H302 M0 64H302" class="grid"/>
      <path v-if="plot.baseline!==null" :d="'M0 '+plot.baseline+'H302'" class="reference"/>
      <path v-if="frames" :d="plot.path" class="forecast"/>
      <path v-if="comparison" :d="plot.comparisonPath" class="alternative"/>
      <path :d="plot.runPath" class="trace"/>
      <circle v-if="comparison" :cx="plot.lastX" :cy="plot.secondY" r="3.3" class="alternative-cursor"/>
      <circle :cx="plot.lastX" :cy="plot.lastY" r="2.8" fill="var(--cyan)"/>
    </svg>
    <div class="chart-clock"><span>{{ plot.from }}</span><span>{{ frames ? t('Model zamanı') : 'UTC' }}</span><span>{{ plot.end }}</span></div>
    <div v-if="frames" class="chart-legend"><span><i/>{{ comparison ? 'A' : t('Senaryo') }}</span><span v-if="comparison" class="second"><i/>B</span><span class="baseline"><i/>{{ t('Başlangıç') }}</span></div>
  </div>
  <p v-else class="no-trace">{{ t('Bu zaman aralığında çizilebilecek ölçüm yok.') }}</p>
</template>
<style scoped>
.thermal-chart{display:grid;grid-template-columns:auto minmax(0,1fr);gap:0 7px;margin:12px 0 0;color:var(--dim);font:var(--text-sm)/1.3 ui-monospace,monospace}
.thermal-chart svg{width:100%;height:67px}.thermal-chart path{fill:none;vector-effect:non-scaling-stroke}
.chart-axis{display:flex;flex-direction:column;justify-content:space-between;padding:2px 0;text-align:right}.grid{stroke:var(--line);stroke-width:1}
.reference{stroke:var(--dim);stroke-dasharray:5 4}.forecast{stroke:var(--cyan);opacity:.42;stroke-dasharray:2 3}.trace{stroke:var(--cyan);stroke-width:2}
.chart-clock,.chart-legend{grid-column:2;display:flex;align-items:center;justify-content:space-between;margin-top:3px}
.chart-legend{justify-content:flex-start;gap:14px;margin-top:6px;font-family:inherit}.chart-legend span{display:flex;align-items:center;gap:4px}.chart-legend i{width:14px;border-top:2px solid var(--cyan)}.chart-legend .baseline i{border-top:1px dashed var(--dim)}
.alternative{stroke:var(--compare-color);stroke-dasharray:5 3;stroke-width:1.8}.alternative-cursor{fill:var(--panel);stroke:var(--compare-color);stroke-width:1.8}.chart-legend .second i{border-top:2px dashed var(--compare-color)}
.no-trace{font-size:var(--text-sm);color:var(--dim);margin:15px 0 3px}
</style>
