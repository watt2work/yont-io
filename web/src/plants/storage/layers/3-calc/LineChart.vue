<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { number } from '../../format'

// A small line chart on one y-axis: thin lines, a recessive grid, optional reference lines, and a crosshair whose
// position is shared through v-model so charts side by side read the same x together.
export type LineSeries = { label: string; values: readonly number[]; color: string; dash?: string }
const props = withDefaults(defineProps<{
  title: string; unit: string; xs: readonly number[]; series: LineSeries[]; min: number; max: number
  xTicks: readonly number[]; xLabel: (x: number) => string; digits?: number
  /** Gap between y gridlines; four even gaps when missing. */
  yStep?: number
  /** Decimals of the y axis labels. */
  tickDigits?: number
  refs?: { value: number; label: string }[]
}>(), { digits: 1, tickDigits: 0, refs: () => [] })
const hover = defineModel<number | null>('hover', { default: null })

const H = 150
const PAD = { left: 38, right: 12, top: 10, bottom: 20 }
const box = ref<HTMLElement>()
const width = ref(320)
let observer: ResizeObserver | undefined
onMounted(() => {
  observer = new ResizeObserver(([entry]) => { width.value = Math.max(220, Math.floor(entry.contentRect.width)) })
  if (box.value) observer.observe(box.value)
})
onBeforeUnmount(() => observer?.disconnect())

const x0 = computed(() => props.xs[0] ?? 0)
const x1 = computed(() => props.xs[props.xs.length - 1] ?? 1)
const x = (v: number) => PAD.left + ((v - x0.value) / Math.max(1e-9, x1.value - x0.value)) * (width.value - PAD.left - PAD.right)
const y = (v: number) => PAD.top + (1 - (v - props.min) / (props.max - props.min)) * (H - PAD.top - PAD.bottom)
const yTicks = computed(() => {
  const step = props.yStep ?? (props.max - props.min) / 4
  const count = Math.round((props.max - props.min) / step)
  return Array.from({ length: count + 1 }, (_, i) => props.min + i * step)
})
const path = (values: readonly number[]) => values.map((v, i) => `${i ? 'L' : 'M'}${x(props.xs[i]).toFixed(1)},${y(v).toFixed(1)}`).join('')
function move(event: PointerEvent) {
  const px = event.clientX - (event.currentTarget as SVGElement).getBoundingClientRect().left
  let best = 0
  let gap = Number.POSITIVE_INFINITY
  props.xs.forEach((v, i) => { const d = Math.abs(x(v) - px); if (d < gap) { gap = d; best = i } })
  hover.value = best
}
const tipLeft = computed(() => (hover.value === null ? 0 : Math.min(width.value - 160, Math.max(0, x(props.xs[hover.value]) + 10))))
</script>

<template>
  <figure ref="box" class="line-chart">
    <figcaption>
      <span class="title">{{ title }} <small>{{ unit }}</small></span>
      <span v-if="series.length > 1" class="legend">
        <span v-for="s in series" :key="s.label"><svg width="16" height="6" aria-hidden="true"><line x1="0" y1="3" x2="16" y2="3" :stroke="s.color" stroke-width="2" :stroke-dasharray="s.dash"/></svg>{{ s.label }}</span>
      </span>
    </figcaption>
    <svg :width="width" :height="H" role="img" @pointermove="move" @pointerleave="hover = null">
      <title>{{ title }}, {{ unit }}</title>
      <g class="axis">
        <template v-for="v in yTicks" :key="v">
          <line :x1="PAD.left" :x2="width - PAD.right" :y1="y(v)" :y2="y(v)"/>
          <text :x="PAD.left - 6" :y="y(v) + 3.5" text-anchor="end">{{ number(v, tickDigits) }}</text>
        </template>
        <text v-for="v in xTicks" :key="v" :x="x(v)" :y="H - 5" text-anchor="middle">{{ xLabel(v) }}</text>
      </g>
      <g v-for="r in refs" :key="r.label" class="ref">
        <line :x1="PAD.left" :x2="width - PAD.right" :y1="y(r.value)" :y2="y(r.value)"/>
        <text :x="width - PAD.right - 2" :y="y(r.value) - 4" text-anchor="end">{{ r.label }}</text>
      </g>
      <path v-for="s in series" :key="s.label" :d="path(s.values)" fill="none" :stroke="s.color" stroke-width="2" :stroke-dasharray="s.dash"
        stroke-linejoin="round" stroke-linecap="round"/>
      <template v-if="hover !== null && xs[hover] !== undefined">
        <line class="cross" :x1="x(xs[hover])" :x2="x(xs[hover])" :y1="PAD.top" :y2="H - PAD.bottom"/>
        <circle v-for="s in series" :key="s.label" :cx="x(xs[hover])" :cy="y(s.values[hover])" r="4" :fill="s.color" class="dot"/>
      </template>
    </svg>
    <div v-if="hover !== null && xs[hover] !== undefined" class="tip" :style="{ left: `${tipLeft}px` }">
      <small>{{ xLabel(xs[hover]) }}</small>
      <div v-for="s in series" :key="s.label"><svg width="12" height="6" aria-hidden="true"><line x1="0" y1="3" x2="12" y2="3" :stroke="s.color" stroke-width="2" :stroke-dasharray="s.dash"/></svg>
        <strong>{{ number(s.values[hover], digits) }} {{ unit }}</strong><span>{{ s.label }}</span></div>
    </div>
  </figure>
</template>

<style scoped>
.line-chart { position: relative; min-width: 0; margin: 0; }
figcaption { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 10px; margin-bottom: 2px; font-size: var(--text-xs); }
.title { color: var(--ink); font-weight: 600; }
.title small { color: var(--faint); font-weight: 500; }
.legend { display: flex; flex-wrap: wrap; gap: 2px 10px; color: var(--dim); }
.legend > span { display: inline-flex; align-items: center; gap: 4px; }
svg { display: block; touch-action: none; }
.axis line { stroke: var(--line); }
.axis text, .ref text { fill: var(--faint); font-size: 10.5px; font-variant-numeric: tabular-nums; }
.ref line { stroke: var(--line-strong); stroke-dasharray: 3 3; }
.cross { stroke: var(--dim); }
.dot { stroke: var(--panel); stroke-width: 2; }
.tip { position: absolute; top: 22px; z-index: 2; display: grid; gap: 2px; min-width: 150px; padding: 6px 8px; border: 1px solid var(--line); border-radius: 6px;
  background: var(--panel); box-shadow: var(--shadow); font-size: var(--text-xs); pointer-events: none; }
.tip small { color: var(--faint); }
.tip div { display: flex; align-items: center; gap: 6px; }
.tip strong { color: var(--ink); font-variant-numeric: tabular-nums; }
.tip span { color: var(--dim); }
</style>
