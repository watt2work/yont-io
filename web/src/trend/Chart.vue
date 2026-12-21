<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  AreaChart,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Clock3,
  Crosshair,
  Filter,
  Focus,
  Grid2X2,
  Maximize,
  MessageSquarePlus,
  Minus,
  Plus,
  Undo2,
  X,
} from 'lucide-vue-next'
import { number } from '../api'
import { sourceLabel } from '../navigation'
import { complement, intersectPeriods, inPeriod, valueAt, within } from './analysis'
import { duration, inputTime, readTime, span, type Point } from './model'
import { timeLabel, tr } from './format'
import { useWorkspace } from './workspace'

const emit = defineEmits<{ annotate: []; filter: [] }>()
const w = useWorkspace(),
  frame = ref<HTMLElement>(),
  plot = ref<SVGSVGElement>(),
  width = ref(800)
let observer: ResizeObserver | undefined
onMounted(() => {
  observer = new ResizeObserver(([entry]) => {
    width.value = Math.max(160, entry.contentRect.width)
  })
  if (frame.value) observer.observe(frame.value)
})
onBeforeUnmount(() => observer?.disconnect())
const height = computed(() => (w.view.mode === 'stacked' ? Math.max(290, w.visible.length * 110) : 310))
const left = computed(() => (width.value < 440 ? 36 : 54)),
  right = computed(() => width.value - 16),
  top = 19
const bottom = computed(() => height.value - 32),
  bandsHeight = computed(
    () => (bottom.value - top) / (w.view.mode === 'stacked' ? Math.max(w.visible.length, 1) : 1),
  )
const displayPeriod = computed(() => ({
  ...w.focus,
  end: w.focus.end + (w.view.prediction.enabled ? Math.max(1, span(w.focus) / 4) : 0),
}))
const included = computed(() => intersectPeriods(w.allowed, [w.focus]))
const excluded = computed(() => (w.filters.length ? complement(included.value, w.focus) : []))
const compressed = computed(
  () =>
    !!w.view.collapse &&
    !!w.filters.length &&
    !w.view.prediction.enabled &&
    included.value.some((p) => span(p) > 0),
)
const fullDuration = computed(() =>
  Math.max(
    1,
    included.value.reduce((total, p) => total + span(p), 0),
  ),
)
function fractionAt(t: number) {
  if (!compressed.value) return (t - displayPeriod.value.start) / Math.max(1, span(displayPeriod.value))
  let elapsed = 0
  for (const p of included.value) {
    if (t < p.start) break
    elapsed += Math.min(t, p.end) - p.start
    if (t <= p.end) break
  }
  return elapsed / fullDuration.value
}
function atFraction(f: number) {
  if (!compressed.value) return displayPeriod.value.start + f * span(displayPeriod.value)
  let delta = f * fullDuration.value
  for (const p of included.value) {
    if (delta <= span(p)) return p.start + delta
    delta -= span(p)
  }
  return included.value.at(-1)?.end ?? w.focus.end
}
const x = (t: number) => left.value + fractionAt(t) * (right.value - left.value)
const overviewX = (t: number) => ((t - w.context.start) / Math.max(1, span(w.context))) * width.value
function extent(values: number[]) {
  if (!values.length) return []
  let low = values[0],
    high = low
  for (const value of values) {
    if (value < low) low = value
    if (value > high) high = value
  }
  return [low, high]
}
function range(values: number[], min?: number | null, max?: number | null) {
  const a = values.length ? Math.min(...values) : 0,
    b = values.length ? Math.max(...values) : 1,
    pad = Math.max((b - a) * 0.09, Math.abs(a) * 0.001, 0.001)
  const low = min ?? a - pad,
    high = max ?? b + pad
  return high > low ? { low, high } : { low: a - pad, high: b + pad }
}
const rows = computed(() => {
  const raws = w.visible.map((trace, i) => {
    const tag = w.view.tags.find((s) => s.id === trace.id)!
    const values = [
      ...inPeriod(trace, w.focus).flatMap((p) => (p.v == null ? [] : [p.v])),
      ...w.overlays
        .filter((o) => o.tag === trace.id)
        .flatMap((o) => o.points.flatMap((p) => (p.v != null && within(p.t, displayPeriod.value) ? [p.v] : []))),
      ...w.bands
        .filter((b) => b.tag === trace.id)
        .flatMap((b) => b.points.flatMap((p) => (p.low == null || p.high == null ? [] : [p.low, p.high]))),
    ]
    return { trace, tag, i, values: extent(values) }
  })
  const units = new Map<string, number[]>()
  for (const s of raws) {
    const values = units.get(s.trace.unit) || []
    values.push(...s.values)
    units.set(s.trace.unit, values)
  }
  return raws.map((s) => {
    const bounds = range(
      w.view.mode === 'stacked' ? s.values : units.get(s.trace.unit) || [],
      s.tag.min,
      s.tag.max,
    )
    const inset = w.view.mode === 'stacked' && raws.length > 1 ? 7 : 0
    const y0 = top + (w.view.mode === 'stacked' ? s.i * bandsHeight.value : 0) + inset
    const plotHeight = bandsHeight.value - 2 * inset
    const y = (v: number) => y0 + plotHeight * (1 - (v - bounds.low) / (bounds.high - bounds.low))
    return { ...s, bounds, y, y0, plotHeight }
  })
})
function path(points: Point[], cadence: number, xx: (t: number) => number, yy: (v: number) => number) {
  const commands: string[] = []
  let prev: number | undefined
  for (const p of points) {
    if (p.v == null) {
      prev = undefined
      continue
    }
    commands.push(
      (prev === undefined || p.t - prev > cadence * 1.8 ? 'M' : 'L') +
        xx(p.t).toFixed(2) +
        ' ' +
        yy(p.v).toFixed(2),
    )
    prev = p.t
  }
  return commands.join(' ')
}
const lines = computed(() =>
  rows.value.map((row) => {
    const points = inPeriod(row.trace, w.focus)
    return {
      ...row,
      points,
      line: path(points, row.trace.cadence, (t) => x(t), row.y),
      dots: points.filter(
        (p, i) =>
          p.v != null && (i === 0 || points[i - 1].v == null || p.t - points[i - 1].t > row.trace.cadence * 1.8),
      ),
      overlays: w.overlays
        .filter((o) => o.tag === row.trace.id)
        .map((o) => ({ ...o, d: path(o.points, o.cadence, (t) => x(t), row.y) })),
      areas: w.bands
        .filter((b) => b.tag === row.trace.id)
        .map((b) => {
          const areas: string[] = []
          let upper: string[] = [],
            lower: string[] = []
          function close() {
            if (upper.length) areas.push('M' + upper.join(' L') + ' L' + lower.reverse().join(' L') + ' Z')
            upper = []
            lower = []
          }
          for (const p of b.points) {
            if (p.low == null || p.high == null) {
              close()
              continue
            }
            upper.push(x(p.t) + ',' + row.y(p.high))
            lower.push(x(p.t) + ',' + row.y(p.low))
          }
          close()
          return { id: b.id, d: areas.join(' ') }
        }),
    }
  }),
)
const scatter = computed(() => {
  const [a, b] = rows.value
  if (!a || !b) return []
  return inPeriod(a.trace, w.focus).flatMap((p) => {
    const v = valueAt(b.trace, p.t)
    return v == null || p.v == null
      ? []
      : [
          {
            t: p.t,
            v: p.v,
            w: v,
            x: left.value + ((p.v - a.bounds.low) / (a.bounds.high - a.bounds.low)) * (right.value - left.value),
            y: b.y(v),
          },
        ]
  })
})
const overview = computed(() =>
  w.visible.map((trace) => {
    const r = range(trace.points.flatMap((p) => (p.v == null ? [] : [p.v])))
    return {
      id: trace.id,
      color: w.view.tags.find((t) => t.id === trace.id)?.color,
      d: path(trace.points, trace.cadence, overviewX, (v) => 46 - (38 * (v - r.low)) / (r.high - r.low)),
    }
  }),
)
const ticks = computed(() =>
  Array.from({ length: width.value < 550 ? 4 : 7 }, (_, i) => i / (width.value < 550 ? 3 : 6)),
)
const axisTag = ref('')
const axis = computed(() =>
  w.view.mode === 'scatter'
    ? rows.value[1]
    : rows.value.find((r) => r.trace.id === axisTag.value) || rows.value[0],
)
const units = computed(() => [...new Set(w.visible.map((t) => t.unit).filter(Boolean))].join(' / '))
const cursor = ref<number | null>(null),
  drag = ref<{ start: number; end: number; kind: 'chart' | 'context' } | null>(null)
const pointsTime = computed(() =>
  [...new Set(rows.value.flatMap((s) => inPeriod(s.trace, w.focus).map((p) => p.t)))].sort((a, b) => a - b),
)
const highlight = computed(() =>
  drag.value?.kind === 'chart'
    ? { start: Math.min(drag.value.start, drag.value.end), end: Math.max(drag.value.start, drag.value.end) }
    : w.selection,
)
const brush = computed(() =>
  drag.value?.kind === 'context'
    ? { start: Math.min(drag.value.start, drag.value.end), end: Math.max(drag.value.start, drag.value.end) }
    : w.focus,
)
function position(event: PointerEvent | MouseEvent, kind: 'chart' | 'context') {
  const rect = (event.currentTarget as SVGElement).getBoundingClientRect()
  const where = ((event.clientX - rect.left) / rect.width) * width.value,
    p = kind === 'chart' ? displayPeriod.value : w.context
  const f = kind === 'chart' ? (where - left.value) / (right.value - left.value) : where / width.value
  return Math.round(
    kind === 'chart' ? atFraction(Math.max(0, Math.min(1, f))) : p.start + Math.max(0, Math.min(1, f)) * span(p),
  )
}
let lastWheel = 0
function wheelZoom(event: WheelEvent) {
  if (!w.hasTimeline || w.view.mode === 'scatter' || !event.deltaY) return
  const container = plot.value?.parentElement
  if (container && container.scrollHeight > container.clientHeight + 1 && !event.ctrlKey) return
  event.preventDefault()
  const now = performance.now()
  if (now - lastWheel < 80) return
  lastWheel = now
  const size = span(w.focus)
  const next = Math.max(1, Math.min(span(w.context), Math.round(size * (event.deltaY < 0 ? 0.8 : 1.25))))
  if (!size || next === size) return
  const anchor = Math.max(w.focus.start, Math.min(w.focus.end, position(event, 'chart')))
  const start = Math.max(
    w.context.start,
    Math.min(w.context.end - next, Math.round(anchor - ((anchor - w.focus.start) * next) / size)),
  )
  w.setFocus({ start, end: start + next })
}
function down(e: PointerEvent, kind: 'chart' | 'context') {
  if (e.button !== 0 || !w.hasTimeline || (kind === 'chart' && w.view.mode === 'scatter')) return
  ;(e.currentTarget as SVGElement).setPointerCapture(e.pointerId)
  const start = position(e, kind)
  drag.value = { start, end: start, kind }
}
function nearest(time: number) {
  const t = pointsTime.value
  if (!t.length) return null
  let a = 0,
    b = t.length
  while (a < b) {
    const m = (a + b) >>> 1
    if (t[m] < time) a = m + 1
    else b = m
  }
  return a > 0 && (a === t.length || time - t[a - 1] < t[a] - time) ? t[a - 1] : t[a]
}
function move(e: PointerEvent, kind: 'chart' | 'context') {
  const t = position(e, kind)
  if (drag.value?.kind === kind) drag.value.end = t
  else if (kind === 'chart') cursor.value = nearest(t)
}
function up(e: PointerEvent, kind: 'chart' | 'context') {
  const d = drag.value
  if (!d || d.kind !== kind) return
  drag.value = null
  const t = position(e, kind),
    p = { start: Math.min(d.start, t), end: Math.max(d.start, t) }
  if (span(p) > (span(kind === 'context' ? w.context : displayPeriod.value) * 4) / Math.max(1, width.value)) {
    if (kind === 'context') w.setFocus(p)
    else {
      w.selection = { start: Math.min(p.start, w.focus.end), end: Math.min(p.end, w.focus.end) }
      cursor.value = null
    }
  } else if (kind === 'context') {
    const size = span(w.focus),
      start = Math.max(w.context.start, Math.min(w.context.end - size, t - size / 2))
    w.setFocus({ start: Math.round(start), end: Math.round(start + size) })
  } else cursor.value = nearest(t)
}
function advance(step: number) {
  const times = pointsTime.value,
    i = cursor.value == null ? (step < 0 ? times.length : -1) : times.indexOf(cursor.value)
  cursor.value = times[Math.max(0, Math.min(times.length - 1, i + step))] ?? null
}
watch(
  () => [w.focus.start, w.focus.end, w.view.mode],
  () => {
    cursor.value = null
  },
)
const showRange = ref(false),
  from = ref(''),
  until = ref(''),
  error = ref('')
function editRange() {
  from.value = w.hasTimeline ? inputTime(w.context.start) : ''
  until.value = w.hasTimeline ? inputTime(w.context.end) : ''
  error.value = ''
  showRange.value = !showRange.value
}
function apply() {
  const start = readTime(from.value),
    end = readTime(until.value)
  if (!(end > start)) {
    error.value = tr('End must follow start.', 'Bitiş başlangıçtan sonra olmalı.')
    return
  }
  w.setContext({ start, end })
  showRange.value = false
}
function pickPeriod(ms: number) {
  const end = w.hasTimeline ? w.context.end : Date.now()
  w.setContext({ start: end - ms, end })
}
const activeContextEvents = computed(() =>
  w.view.showEvents
    ? w.maskedEvents
        .filter((e) => !e.tag || w.visible.some((t) => t.id === e.tag || t.name === e.tag))
        .slice(0, 120)
    : [],
)
async function exportPng() {
  if (!plot.value) return
  const src = plot.value,
    dest = src.cloneNode(true) as SVGSVGElement
  const nodes = [src, ...src.querySelectorAll('*')],
    copies = [dest, ...dest.querySelectorAll('*')]
  const attrs = [
    'stroke',
    'stroke-width',
    'stroke-dasharray',
    'fill',
    'fill-opacity',
    'opacity',
    'font-size',
    'font-family',
    'font-weight',
    'color',
  ]
  nodes.forEach((node, i) => {
    const style = getComputedStyle(node)
    for (const a of attrs) copies[i].setAttribute(a, style.getPropertyValue(a))
  })
  dest.setAttribute('xmlns', 'http://www.w3.org/2000/svg')
  dest.setAttribute('width', String(width.value))
  dest.setAttribute('height', String(height.value))
  const url = URL.createObjectURL(
    new Blob([new XMLSerializer().serializeToString(dest)], { type: 'image/svg+xml' }),
  )
  try {
    const img = new Image()
    img.src = url
    await img.decode()
    const canvas = document.createElement('canvas')
    canvas.width = width.value * 2
    canvas.height = height.value * 2
    const ctx = canvas.getContext('2d')!
    ctx.fillStyle = getComputedStyle(frame.value!).getPropertyValue('--tw-paper').trim()
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
    const a = document.createElement('a')
    a.href = canvas.toDataURL('image/png')
    a.download = 'yont-io-trend.png'
    a.click()
  } finally {
    URL.revokeObjectURL(url)
  }
}
defineExpose({ exportPng })
function clearCursor() {
  cursor.value = null
  w.selection = null
}
function browseTags() {
  w.selectTool('tags')
  w.browse = true
}
</script>
<template>
  <div ref="frame" class="tw-chart">
    <div class="tw-chart-head">
      <span><AreaChart :size="16" />{{ tr('Focus chart', 'Odak grafiği') }}</span
      ><small>{{
        w.view.mode === 'scatter' && rows.length >= 2
          ? 'X · ' + rows[0].trace.name + ' / Y · ' + rows[1].trace.name
          : (w.view.mode === 'stacked' ? units : axis?.trace.unit || '') + ' · UTC'
      }}</small>
    </div>
    <div v-if="w.visible.length" class="tw-legend">
      <button type="button"
        v-for="r in rows"
        :key="r.trace.id"
        :aria-label="
          tr('Show scale for', 'Ölçeğini göster') + ' ' + r.trace.name + ' ' + sourceLabel(r.trace.source)
        "
        :aria-pressed="axis?.trace.id === r.trace.id"
        @click="axisTag = r.trace.id"
      >
        <i :style="{ background: r.tag.color }" />{{ r.trace.name }}
        <small>{{ sourceLabel(r.trace.source) }} · {{ r.trace.unit }}</small>
      </button>
    </div>
    <div
      class="tw-plot-wrap"
      :class="{ 'tw-stacked-plot': w.view.mode === 'stacked' }"
      role="group"
      :aria-label="tr('Focus chart · UTC', 'Odak grafiği · UTC')"
      tabindex="0"
      @keydown.left.prevent="advance(-1)"
      @keydown.right.prevent="advance(1)"
      @keydown.enter.prevent="cursor !== null && w.pin(cursor)"
      @keydown.esc="clearCursor"
    >
      <svg
        ref="plot"
        class="tw-plot"
        :viewBox="`0 0 ${width} ${height}`"
        :style="{ height: height + 'px' }"
        @pointerdown="down($event, 'chart')"
        @pointermove="move($event, 'chart')"
        @pointerup="up($event, 'chart')"
        @pointercancel="drag = null"
        @wheel="wheelZoom"
        @pointerleave="!drag && (cursor = null)"
        @dblclick="cursor !== null && w.pin(cursor)"
      >
        <defs>
          <clipPath id="tw-plot-clip">
            <rect :x="left" :y="top - 4" :width="right - left" :height="bottom - top + 8" />
          </clipPath>
        </defs>
        <template v-for="r in w.view.mode === 'stacked' ? rows : [axis].filter(Boolean)" :key="r.trace.id">
          <g v-for="f in w.view.mode === 'stacked' ? [0, 0.5, 1] : [0, 0.25, 0.5, 0.75, 1]" :key="f">
            <line
              v-if="w.view.grid"
              class="tw-gridline"
              :x1="left"
              :x2="right"
              :y1="r.y0 + f * r.plotHeight"
              :y2="r.y0 + f * r.plotHeight"
            />
            <text :x="left - 7" :y="r.y0 + f * r.plotHeight + 3" text-anchor="end">
              {{ number(r.bounds.high - f * (r.bounds.high - r.bounds.low), 2) }}
            </text>
          </g>
        </template>
        <g v-for="f in ticks" :key="f">
          <line
            v-if="w.view.grid"
            class="tw-vgrid"
            :x1="left + f * (right - left)"
            :x2="left + f * (right - left)"
            :y1="top"
            :y2="bottom"
          />
          <text
            v-if="w.hasTimeline"
            :x="left + f * (right - left)"
            :y="bottom + 20"
            :text-anchor="f === 0 ? 'start' : f === 1 ? 'end' : 'middle'"
          >
            {{
              w.view.mode === 'scatter' && rows[0]
                ? number(rows[0].bounds.low + f * (rows[0].bounds.high - rows[0].bounds.low), 2)
                : timeLabel(atFraction(f), span(displayPeriod) > 86400000)
            }}
          </text>
        </g>
        <g clip-path="url(#tw-plot-clip)">
          <template v-if="w.view.mode !== 'scatter'">
            <rect
              v-for="period in compressed ? [] : excluded"
              :key="'mask' + period.start"
              class="tw-excluded"
              :x="x(period.start)"
              :y="top"
              :width="Math.max(1, x(period.end) - x(period.start))"
              :height="bottom - top"
            >
              <title>{{ tr('Filtered period', 'Filtrelenmiş dönem') }}</title>
            </rect>
            <rect
              v-if="w.view.prediction.enabled"
              class="tw-future"
              :x="x(w.focus.end)"
              :y="top"
              :width="right - x(w.focus.end)"
              :height="bottom - top"
            />
            <g v-for="r in lines" :key="r.trace.id">
              <path
                v-for="band in r.areas"
                :key="band.id"
                :d="band.d"
                :fill="r.tag.color"
                fill-opacity=".18"
                :stroke="r.tag.color"
                stroke-width=".65"
              />
              <path
                class="tw-trace"
                :d="r.line"
                :stroke-dasharray="r.trace.source === 'pg-report' ? '6 3' : undefined"
                :stroke="r.tag.color"
                fill="none"
                stroke-width="2"
              />
              <circle v-for="p in r.dots" :key="p.t" :cx="x(p.t)" :cy="r.y(p.v!)" r="2.2" :fill="r.tag.color" />
              <path
                v-for="(o, i) in r.overlays"
                :key="o.id"
                :d="o.d"
                fill="none"
                :stroke="r.tag.color"
                :opacity="Math.max(0.45, 0.92 - i * 0.1)"
                :stroke-dasharray="o.predictive ? '2 4' : '7 4'"
                stroke-width="1.8"
              >
                <title>{{ o.name }}</title>
              </path>
            </g>
            <line
              v-for="m in w.view.markers"
              :key="m"
              class="tw-marker"
              :x1="x(m)"
              :x2="x(m)"
              :y1="top"
              :y2="bottom"
            >
              <title>{{ timeLabel(m) }} UTC</title>
            </line>
            <path
              v-for="e in activeContextEvents"
              :key="e.id"
              class="tw-event"
              :d="`M ${x(Math.max(w.focus.start, e.start)) - 4} ${top - 3} h 8 l -4 7 z`"
            >
              <title>{{ e.title }} · {{ timeLabel(e.start) }}</title>
            </path>
            <rect
              v-if="highlight"
              class="tw-select"
              :x="x(highlight.start)"
              :width="Math.max(1, x(highlight.end) - x(highlight.start))"
              :y="top"
              :height="bottom - top"
            />
            <line
              v-if="cursor !== null"
              class="tw-cursor"
              :x1="x(cursor)"
              :x2="x(cursor)"
              :y1="top"
              :y2="bottom"
            />
          </template>
          <circle
            v-for="p in w.view.mode === 'scatter' ? scatter : []"
            :key="p.t"
            :cx="p.x"
            :cy="p.y"
            r="3"
            :fill="rows[1]?.tag.color"
            opacity=".8"
          >
            <title>{{ timeLabel(p.t) }} · {{ number(p.v) }} / {{ number(p.w) }}</title>
          </circle>
        </g>
      </svg>
      <div
        v-if="!rows.some((r) => r.values.length) || (w.view.mode === 'scatter' && !scatter.length)"
        class="tw-chart-empty"
      >
        <AreaChart :size="28" /><strong>{{
          w.loading
            ? tr('Reading historian…', 'Ölçümler okunuyor…')
            : w.view.mode === 'scatter'
              ? tr('Two overlapping tags required', 'Örtüşen iki tag gerekli')
              : tr('No measurements in focus', 'Odakta ölçüm yok')
        }}</strong
        ><button type="button" v-if="!w.loading" class="tw-link" @click="browseTags">
          {{ tr('Browse tags', 'Taglere göz at') }}
        </button>
      </div>
      <div v-if="cursor !== null && w.view.mode !== 'scatter' && !drag" class="tw-tooltip" role="status">
        <b>{{ timeLabel(cursor) }} UTC</b
        ><span v-for="r in rows" :key="r.trace.id"
          ><i :style="{ background: r.tag.color }" />{{ r.trace.name }} · {{ sourceLabel(r.trace.source) }}
          <strong>{{ number(valueAt(r.trace, cursor), 3) }} {{ r.trace.unit }}</strong></span
        >
      </div>
    </div>
    <div v-if="w.view.markers.length" class="tw-pins">
      <div v-for="m in w.view.markers" :key="m">
        <Crosshair /><b>{{ timeLabel(m, false) }} UTC</b
        ><span
          v-for="r in rows"
          :key="r.trace.id"
          :style="{ '--series': r.tag.color }"
          :title="r.trace.name + ' · ' + r.trace.source"
          >{{ number(valueAt(r.trace, m), 3) }} {{ r.trace.unit }}</span
        ><button type="button" class="tw-icon" :aria-label="tr('Remove cursor', 'İmleci kaldır')" @click="w.pin(m)">
          <X />
        </button>
      </div>
    </div>
    <div v-if="w.selection" class="tw-selectionbar">
      <b>{{ duration(span(w.selection)) }}</b
      ><button type="button" @click="w.setFocus(w.selection!)"><Focus />{{ tr('Zoom', 'Yakınlaştır') }}</button
      ><button type="button" @click="emit('annotate')"><MessageSquarePlus />{{ tr('Annotate', 'Not ekle') }}</button
      ><button type="button" @click="emit('filter')"><Filter />{{ tr('Filter', 'Filtrele') }}</button
      ><button type="button" class="tw-icon" :aria-label="tr('Clear selection', 'Seçimi temizle')" @click="w.selection = null">
        <X />
      </button>
    </div>
    <div class="tw-timebar">
      <div class="tw-toolrow">
        <button type="button" class="tw-icon" :aria-label="tr('Pan left', 'Sola kaydır')" @click="w.zoom(1, -0.5)">
          <ChevronLeft /></button
        ><button type="button" class="tw-icon" :aria-label="tr('Zoom out', 'Uzaklaştır')" @click="w.zoom(2)"><Minus /></button
        ><b>{{ w.hasTimeline ? duration(span(w.focus)) : '—' }}</b
        ><button type="button" class="tw-icon" :aria-label="tr('Zoom in', 'Yakınlaştır')" @click="w.zoom(0.5)"><Plus /></button
        ><button type="button" class="tw-icon" :aria-label="tr('Pan right', 'Sağa kaydır')" @click="w.zoom(1, 0.5)">
          <ChevronRight /></button
        ><button type="button"
          class="tw-icon"
          :disabled="!w.undoAvailable"
          :aria-label="tr('Undo time navigation', 'Zaman seçimini geri al')"
          @click="w.previous"
        >
          <Undo2 />
        </button>
      </div>
      <div class="tw-toolrow">
        <select v-model="w.view.mode" :aria-label="tr('Chart mode', 'Grafik türü')">
          <option value="trend">Trend</option>
          <option value="stacked">{{ tr('Stacked trend', 'Yığılmış trend') }}</option>
          <option value="scatter">{{ tr('Scatter plot', 'Saçılım grafiği') }}</option></select
        ><button type="button"
          class="tw-icon"
          :aria-pressed="w.view.grid"
          :aria-label="tr('Grid lines', 'Kılavuz çizgileri')"
          @click="w.view.grid = !w.view.grid"
        >
          <Grid2X2 /></button
        ><button type="button"
          class="tw-icon"
          :aria-label="tr('Fit context', 'Tüm dönemi göster')"
          @click="w.setFocus(w.context)"
        >
          <Maximize />
        </button>
      </div>
    </div>
    <div class="tw-context-chart">
      <div class="tw-chart-head">
        <span><Clock3 :size="14" />{{ tr('Context chart', 'Bağlam grafiği') }}</span
        ><small v-if="w.hasTimeline">{{ timeLabel(w.context.start) }} — {{ timeLabel(w.context.end) }} UTC</small>
      </div>
      <svg
        class="tw-overview"
        :viewBox="`0 0 ${width} 52`"
        role="img"
        :aria-label="
          tr(
            'Context timeline. Drag to select the focus period.',
            'Zaman şeridi. Odak dönemini sürükleyerek seçin.',
          )
        "
        @pointerdown="down($event, 'context')"
        @pointermove="move($event, 'context')"
        @pointerup="up($event, 'context')"
        @pointercancel="drag = null"
      >
        <path
          v-for="o in overview"
          :key="o.id"
          :d="o.d"
          :stroke="o.color"
          fill="none"
          stroke-width="1.1"
          opacity=".78"
        />
        <g v-if="w.hasTimeline">
          <rect
            class="tw-select"
            :x="overviewX(brush.start)"
            y="1"
            :width="Math.max(2, overviewX(brush.end) - overviewX(brush.start))"
            height="50"
          />
          <rect
            v-for="v in [brush.start, brush.end]"
            :key="v"
            class="tw-handle"
            :x="Math.min(width - 5, Math.max(0, overviewX(v) - 2.5))"
            y="15"
            width="5"
            height="22"
            rx="2"
          />
        </g>
      </svg>
    </div>
    <div class="tw-context-controls">
      <div class="tw-toolrow">
        <button type="button" @click="w.setContext(null)">{{ tr('Latest data', 'Son veriler') }}</button
        ><button type="button"
          v-for="[label, ms] in [
            ['1 h', 3600000],
            ['8 h', 28800000],
            ['1 d', 86400000],
            ['7 d', 604800000],
            ['30 d', 2592000000],
          ] as const"
          :key="label"
          :aria-pressed="!!w.view.context && span(w.view.context) === ms"
          @click="pickPeriod(ms)"
        >
          {{ label }}
        </button>
      </div>
      <button type="button" :aria-expanded="showRange" @click="editRange">
        <CalendarDays />{{ tr('Time range', 'Zaman aralığı') }}
      </button>
    </div>
    <form v-if="showRange" class="tw-rangeform" @submit.prevent="apply">
      <label
        >{{ tr('Context start (UTC)', 'Bağlam başlangıcı (UTC)')
        }}<input v-model="from" required type="datetime-local" step="any" /></label
      ><label
        >{{ tr('Context end (UTC)', 'Bağlam bitişi (UTC)')
        }}<input v-model="until" required type="datetime-local" step="any" /></label
      ><button type="submit" class="tw-primary">{{ tr('Apply', 'Uygula') }}</button
      ><small v-if="error" role="alert">{{ error }}</small>
    </form>
  </div>
</template>
