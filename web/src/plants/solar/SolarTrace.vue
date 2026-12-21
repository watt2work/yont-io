<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount } from 'vue'
import { ChartNoAxesCombined } from 'lucide-vue-next'
import { chartSeries, number, utc } from '../../api'
import { useLoad } from '../../context'
import { t } from '../../i18n'
import { historyRuns, type TracePoint } from './history'
import type { SensorId, SolarFrame } from './model'
import { installed, owner, sensors, type Readings, type SolarScope } from './sensors'

const props = defineProps<{ scope: SolarScope; id: SensorId; at: number | null; simulation: boolean;
  frames: SolarFrame[]; minute: number; readings: Readings }>()
const minutes = ref(15)
const ids = computed<SensorId[]>(() => {
  if (props.id !== 'stringA' && props.id !== 'stringB') return [props.id]
  return (['stringA', 'stringB'] as const).filter(id => props.simulation || installed(props.scope, id))
})
const ready = computed(() => ids.value.every(id => props.readings[id] !== undefined))
const sources = computed(() => JSON.stringify(ids.value.map(id => props.readings[id]?.sample?.source ?? null)))
const history = useLoad(async signal => {
  if (props.simulation || props.id === 'net' || !ready.value) return
  const end = props.at ?? Date.now(), start = end - minutes.value * 60000
  const sourceList: (string | null)[] = JSON.parse(sources.value)
  const lines = await Promise.all(ids.value.map(async (id, index) => {
    const unit = owner(props.scope, id)!
    const source = sourceList[index] ?? undefined
    const result = await chartSeries({ site_id: unit.site, equipment_id: unit.asset.id, signal: sensors[id].signal,
      source, start: new Date(start).toISOString(), end: new Date(end + 1).toISOString(), order: 'desc', limit: 1200 }, signal)
    return { id, runs: historyRuns(result.samples, sensors[id].unit, start, end, source), truncated: !!result.truncated }
  }))
  return { start, end, lines }
})
let timer: number | undefined
onMounted(() => { timer = window.setInterval(() => {
  if (!props.simulation && props.at === null && !document.hidden && !history.loading.value) history.refresh()
}, 30000) })
onBeforeUnmount(() => window.clearInterval(timer))
const model = computed(() => props.simulation ? { start: 0, end: props.frames.at(-1)?.minute ?? 1,
  lines: ids.value.map(id => ({ id, runs: [props.frames.map(f => ({ x: f.minute, y: f[id] }))], truncated: false })) } : history.data.value)
const points = computed(() => model.value?.lines.flatMap(line => line.runs.flat()) ?? [])
const selectedValues = computed(() => model.value?.lines.find(line => line.id === props.id)?.runs.flat().map(p => p.y) ?? [])
const range = computed(() => {
  if (!points.value.length) return { low: 0, high: 1 }
  let low = Infinity, high = -Infinity
  for (const p of points.value) { low = Math.min(low, p.y); high = Math.max(high, p.y) }
  const pad = Math.max((high-low)*.12, Math.abs(high)*.006, .05)
  return { low: low-pad, high: high+pad }
})
const scaleX = (x: number) => 100 * (x-model.value!.start) / (model.value!.end-model.value!.start)
const scaleY = (y: number) => 100 - 100 * (y-range.value.low) / (range.value.high-range.value.low)
const coords = (run: TracePoint[]) => run.map(p => scaleX(p.x).toFixed(2) + ',' + scaleY(p.y).toFixed(2)).join(' ')
const axisTime = (value: number) => props.simulation ? number(value) + ' ' + t('dk') : utc(new Date(value).toISOString(), false)
</script>
<template>
  <section class="sensor-trace" :aria-label="t(simulation ? 'Senaryo eğrisi' : 'Sensör geçmişi')">
    <header><h4><ChartNoAxesCombined :size="15"/>{{ t(simulation ? 'Senaryo eğrisi' : 'Sensör geçmişi') }}</h4>
      <select v-if="!simulation && id !== 'net'" v-model.number="minutes" :aria-label="t('Geçmiş aralığı')">
        <option v-for="m in [15,30,60]" :key="m" :value="m">{{ m }} {{ t('dk') }}</option></select></header>
    <p v-if="!simulation && id === 'net'">{{ t('Net çıkışı incelemek için güç akışından AC çıkışını veya bağlı bataryanın gücünü seçin.') }}</p>
    <template v-else-if="model && points.length">
      <div class="trace-legend"><span v-for="(line,i) in model.lines" :key="line.id" :class="{ secondary:i===1 }"><i/>{{ sensors[line.id].tag }}</span><small>{{ sensors[id].unit }}</small></div>
      <div class="trace-chart" role="img" :aria-label="t(sensors[id].label) + ' · ' + sensors[id].unit">
        <div class="y-labels"><span>{{ number(range.high,1) }}</span><span>{{ number(range.low,1) }}</span></div>
        <div class="trace-paper"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <path d="M0 1H100 M0 50H100 M0 99H100" class="grid"/>
          <g v-for="(line,i) in model.lines" :key="line.id" :class="{ secondary:i===1 }" :data-trace="line.id">
            <template v-for="(run,k) in line.runs" :key="k">
              <polyline v-if="run.length>1" :points="coords(run)"/>
              <path v-else-if="run.length" :d="'M'+scaleX(run[0].x)+' '+scaleY(run[0].y)+'v0'" class="point"/>
            </template>
          </g>
          <path v-if="simulation" :d="'M'+scaleX(minute)+' 0V100'" class="cursor"/>
        </svg></div>
        <div class="x-labels"><span>{{ axisTime(model.start) }}</span><span v-if="!simulation">UTC</span><span>{{ axisTime(model.end) }}</span></div>
      </div>
      <div v-if="selectedValues.length" class="trace-stats"><span>{{ t('En düşük') }} <b>{{ number(Math.min(...selectedValues),2) }}</b></span><span>{{ t('En yüksek') }} <b>{{ number(Math.max(...selectedValues),2) }}</b></span></div>
      <p v-else>{{ t('Seçili etiketin bu aralıkta geçerli ölçümü yok.') }}</p>
      <p v-if="model.lines.some(line => line.truncated)">{{ t('Grafik son 1.200 kaydı gösterir.') }}</p>
    </template>
    <p v-else role="status">{{ history.error.value ? t(history.error.value) : t(!simulation && (!ready || history.loading.value) ? 'Yükleniyor…' : 'Bu aralıkta geçerli ölçüm yok.') }}</p>
  </section>
</template>
<style scoped>
.sensor-trace { padding:12px 13px; border-top:1px solid var(--line); }
.sensor-trace header,.sensor-trace h4,.trace-legend,.trace-legend span,.trace-stats { display:flex; gap:6px; align-items:center; }
.sensor-trace h4 { margin:0; font-size:var(--text-base); }.sensor-trace h4 svg { color:var(--accent); }
.sensor-trace select { min-height:26px; margin-left:auto; padding:2px 4px; font-size:var(--text-xs); }
.sensor-trace p { margin:8px 0 0; font-size:var(--text-sm); color:var(--dim); line-height:1.45; }
.trace-legend { margin-top:10px; flex-wrap:wrap; font:var(--text-sm) ui-monospace,monospace; color:var(--dim); gap:8px; }
.trace-legend small { margin-left:auto; font-size:var(--text-xs); }.trace-legend i { width:15px; border-top:2px solid var(--series-blue); }
.trace-legend .secondary i { border-top:2px dashed var(--series-green); }
.trace-chart { display:grid; grid-template-columns:auto minmax(0,1fr); gap:2px 6px; margin-top:7px; font:var(--text-sm) ui-monospace,monospace; color:var(--dim); }
.y-labels,.x-labels { display:flex; justify-content:space-between; }.y-labels { flex-direction:column; text-align:right; }.x-labels { grid-column:2; }
.trace-paper { height:76px; }.trace-paper svg { width:100%; height:100%; overflow:visible; }
.trace-paper path,.trace-paper polyline { vector-effect:non-scaling-stroke; fill:none; }.grid { stroke:var(--line); }
.trace-paper g { stroke:var(--series-blue); stroke-width:2px; }.trace-paper .secondary { stroke:var(--series-green); stroke-dasharray:5 3; }
.point { stroke-linecap:round; stroke-width:4px; stroke-dasharray:none; }.cursor { stroke:var(--text); stroke-dasharray:2 3; }
.trace-stats { justify-content:space-between; color:var(--dim); font-size:var(--text-xs); margin-top:9px; gap:8px; }.trace-stats b { color:var(--text); font-variant-numeric:tabular-nums; }
</style>
