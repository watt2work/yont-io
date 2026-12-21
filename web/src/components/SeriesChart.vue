<script setup lang="ts">
import { t } from '../i18n'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { number, utc, type ChartSample } from '../api'
import { qualityLabel, sourceLabel } from '../navigation'

const props = defineProps<{ samples: ChartSample[]; caption: string; height?: number; showSamples?: boolean }>()
const palette = ['var(--series-blue)', 'var(--amber)', 'var(--series-green)', 'var(--violet)']
const frame = ref<HTMLElement>()
const width = ref(800)
let observer: ResizeObserver | undefined
onMounted(() => {
  observer = new ResizeObserver(entries => {
    const measured = entries[0]?.contentRect.width
    if (measured) width.value = Math.max(320, Math.floor(measured))
  })
  if (frame.value) observer.observe(frame.value)
})
onBeforeUnmount(() => observer?.disconnect())
const timeTicks = computed(() => width.value < 520 ? 4 : 5)
const height = computed(() => props.height ?? 264)
const plot = computed(() => ({ left: 52, right: 33, top: 20, bottom: height.value - 32 }))
const visibleTime = ref<number | null>(null)

const allPoints = computed(() => {
  const grouped = new Map<string, Map<number, ChartSample>>()
  for (const row of props.samples) {
    const ts = Date.parse(row.source_time)
    if (!Number.isFinite(ts)) continue
    const existing = grouped.get(row.source) || new Map<number, ChartSample>()
    const prior = existing.get(ts)
    if (!prior || row.revision >= prior.revision) existing.set(ts, row)
    grouped.set(row.source, existing)
  }
  return [...grouped.entries()].sort(([a], [b]) => b.localeCompare(a)).map(([source, rows], index) => ({
    source, color: palette[index % palette.length],
    rows: [...rows.entries()].sort(([a], [b]) => a - b),
  }))
})
const valid = (sample: ChartSample) => !sample.withdrawn && sample.normalized_value != null && Number.isFinite(sample.normalized_value) && !['bad','missing'].includes(sample.quality?.toLowerCase())
const times = computed(() => [...new Set(allPoints.value.flatMap(source => source.rows.map(([ts]) => ts)))].sort((a,b) => a-b))
watch(times, timestamps => {
  if (visibleTime.value !== null && !timestamps.includes(visibleTime.value)) visibleTime.value = null
})
const bounds = computed(() => {
  const samples = props.samples.filter(valid)
  const values = samples.map(row => row.normalized_value as number)
  if (!values.length) return { from: 0, to: 0, min: 0, max: 0, unit: '', hasData: false }
  const min = Math.min(...values)
  const max = Math.max(...values)
  const pad = Math.max((max-min)*.15, Math.abs(max)*.02, .25)
  return { from: times.value[0] || 0, to: times.value.at(-1) || 0, min: min-pad, max: max+pad, unit: samples[0]?.normalized_unit || '', hasData: values.length > 0 }
})
const x = (time: number) => plot.value.left + (bounds.value.to === bounds.value.from ? .5 : (time-bounds.value.from)/(bounds.value.to-bounds.value.from)) * (width.value-plot.value.left-plot.value.right)
const y = (value: number) => plot.value.bottom - ((value-bounds.value.min)/(bounds.value.max-bounds.value.min)) * (plot.value.bottom-plot.value.top)
const chart = computed(() => allPoints.value.map(source => {
  const periods = source.rows.slice(1).map(([ts], index) => ts - source.rows[index][0]).sort((a,b) => a-b)
  const typical = periods[Math.floor(periods.length / 2)] ?? 0
  let previous: number | null = null
  const points = source.rows.flatMap(([ts, row]) => {
    if (!valid(row)) {
      previous = null
      return []
    }
    const command = previous !== null && (!typical || ts - previous <= typical * 1.8) ? 'L' : 'M'
    previous = ts
    return [{ x: x(ts), y: y(row.normalized_value as number), command, sample: row }]
  })
  return { ...source, points, path: points.map(point => point.command + point.x.toFixed(1) + ' ' + point.y.toFixed(1)).join(' ') }
}))
const focused = computed(() => {
  if (visibleTime.value === null) return null
  const time = visibleTime.value
  return { time, rows: chart.value.map(series => ({ series, row: series.rows.find(([ts]) => ts === time)?.[1] })) }
})
function moveFocus(delta: number) {
  const index = visibleTime.value === null
    ? (delta < 0 ? times.value.length : -1)
    : times.value.indexOf(visibleTime.value)
  visibleTime.value = times.value[Math.max(0, Math.min(times.value.length - 1, index + delta))] ?? null
}
function pointer(event: PointerEvent) {
  const svg = event.currentTarget as SVGSVGElement
  const rect = svg.getBoundingClientRect()
  const proportion = Math.max(0, Math.min(1, ((event.clientX - rect.left) / rect.width * width.value - plot.value.left) / (width.value - plot.value.left - plot.value.right)))
  const target = bounds.value.from + proportion * (bounds.value.to - bounds.value.from)
  let index = 0
  let distance = Infinity
  times.value.forEach((time, candidate) => {
    const delta = Math.abs(time - target)
    if (delta < distance) { index = candidate; distance = delta }
  })
  visibleTime.value = times.value[index] ?? null
}
</script>
<template>
  <div ref="frame" class="chart" :class="{ 'chart-empty': !bounds.hasData }">
   <template v-if="bounds.hasData">
    <div role="group" :aria-label="t('{caption} — UTC. Ölçümler için sağ ve sol ok tuşlarını kullanın.', { caption })" tabindex="0" @keydown.left.prevent="moveFocus(-1)" @keydown.right.prevent="moveFocus(1)" @keydown.esc="visibleTime = null">
      <svg :viewBox="`0 0 ${width} ${height}`" aria-hidden="true" @pointermove="pointer" @pointerleave="visibleTime = null">
        <g v-for="i in 5" :key="`y-${i}`">
          <line :x1="plot.left" :x2="width-plot.right" :y1="plot.top + (plot.bottom-plot.top)*(i-1)/4" :y2="plot.top + (plot.bottom-plot.top)*(i-1)/4" />
          <text :x="plot.left-8" :y="plot.top + (plot.bottom-plot.top)*(i-1)/4 + 4" text-anchor="end">{{ number(bounds.max-(bounds.max-bounds.min)*(i-1)/4, 2) }}</text>
        </g>
        <g v-for="i in (bounds.from === bounds.to ? 1 : timeTicks)" :key="`x-${i}`">
          <line :x1="x(bounds.from+(bounds.to-bounds.from)*(i-1)/(timeTicks-1))" :x2="x(bounds.from+(bounds.to-bounds.from)*(i-1)/(timeTicks-1))" :y1="plot.top" :y2="plot.bottom" />
          <text :x="x(bounds.from+(bounds.to-bounds.from)*(i-1)/(timeTicks-1))" :y="plot.bottom+18" text-anchor="middle">{{ utc(new Date(bounds.from+(bounds.to-bounds.from)*(i-1)/(timeTicks-1)).toISOString(), false) }}</text>
        </g>
        <template v-for="line in [...chart].reverse()" :key="line.source">
          <path :d="line.path" :stroke="line.color" :stroke-dasharray="line.source === 'pg-report' ? '5 3' : undefined" fill="none" :stroke-width="line.source === 'pg-report' ? 1.6 : 2.4" stroke-linejoin="round" />
          <circle
            v-for="point in line.points.filter(point => showSamples || point.command === 'M')"
            :key="point.sample.source_time"
            :cx="point.x" :cy="point.y" :r="showSamples ? 2.3 : 2.2" :fill="line.color"
            :class="{ 'series-sample': showSamples }"
            :data-source="showSamples ? point.sample.source : undefined"
            :data-source-time="showSamples ? point.sample.source_time : undefined"
            :data-epoch="showSamples ? point.sample.epoch : undefined"
          >
            <title v-if="showSamples">{{ sourceLabel(point.sample.source) }} · {{ utc(point.sample.source_time, false) }} UTC · {{ number(point.sample.normalized_value, 3) }} {{ point.sample.normalized_unit }}</title>
          </circle>
        </template>
        <line v-if="focused" class="cursor" :x1="x(focused.time)" :x2="x(focused.time)" :y1="plot.top" :y2="plot.bottom" />
      </svg>
    </div>
    <div class="chart-meta">
      <div class="chart-legend" :aria-label="t('Kaynaklar')">
        <span v-for="line in chart" :key="line.source"><i aria-hidden="true" :class="{ dashed: line.source === 'pg-report' }" :style="{ borderColor: line.color }"></i> {{ sourceLabel(line.source) }}</span>
      </div>
      <span>{{ bounds.unit }} · UTC</span>
    </div>
    <p v-if="focused" class="chart-focus" role="status">
      {{ utc(new Date(focused.time).toISOString(), false) }} UTC
      <span v-for="{series,row} in focused.rows" :key="series.source">{{ sourceLabel(series.source) }} {{ row ? number(row.normalized_value) + ' ' + row.normalized_unit + ' · ' + qualityLabel(row.quality) : '—' }}</span>
    </p>
   </template>
   <p v-else class="empty">{{ t('Grafiğe çizilebilecek ölçüm yok.') }}</p>
  </div>
</template>
<style scoped>
.chart { padding: 10px 14px 14px; position: relative; }
.chart-empty { padding: 0; }
.chart svg { width: 100%; display: block; min-height: 135px; }
.chart svg line { stroke: var(--line); }
.chart svg line.cursor { stroke: var(--dim); stroke-dasharray: 4 3; }
.chart svg .series-sample { stroke: var(--panel); stroke-width: .75px; }
.chart svg text { fill: var(--dim); font-size: var(--text-sm); font-family: inherit; font-variant-numeric: tabular-nums; }
.chart-meta,.chart-legend { display: flex; gap: 13px; flex-wrap: wrap; align-items: center; }
.chart-meta { justify-content: space-between; font-size: var(--text-xs); color: var(--dim); }
.chart-legend i { display: inline-block; width: 18px; border-top: 3px solid; vertical-align: middle; margin-right: 4px; }
.chart-legend i.dashed { border-top: 2px dashed; }
.chart-focus { position: absolute; inset: 16px 16px auto auto; padding: 7px 10px; pointer-events: none; background: var(--panel); border: 1px solid var(--line); border-radius: 6px; font-size: var(--text-xs); }
.chart-focus span { display: block; }
</style>
