<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { number } from '../../format'
import { t } from '../../i18n'
import type { SimSample } from './sim'

// The last day of a running plant: three small charts on one time axis (power, charge, temperature), a crosshair
// that reads all of them at once, and the same numbers as a table.
const props = defineProps<{ history: readonly SimSample[]; tS: number; capacityMW: number; totals: { chargedMWh: number; dischargedMWh: number; heatMWh: number; limitedH: number; cycles: number } }>()

const DAY = 24 * 3600
const H = 132
const PAD = { left: 38, right: 10, top: 8, bottom: 20 }
const host = ref<HTMLElement>()
const width = ref(320)
let observer: ResizeObserver | undefined
onMounted(() => {
  observer = new ResizeObserver(([entry]) => { width.value = Math.max(220, Math.floor(entry.contentRect.width)) })
  if (host.value) observer.observe(host.value.querySelector('.chart') as Element)
})
onBeforeUnmount(() => observer?.disconnect())

const from = computed(() => Math.max(0, props.tS - DAY))
const to = computed(() => from.value + DAY)
const x = (tS: number) => PAD.left + ((tS - from.value) / (to.value - from.value)) * (width.value - PAD.left - PAD.right)
const clock = (tS: number) => {
  const minutes = Math.floor(tS / 60)
  const day = Math.floor(minutes / 1440) + 1
  const hh = String(Math.floor((minutes % 1440) / 60)).padStart(2, '0')
  const mm = String(minutes % 60).padStart(2, '0')
  return { day, text: `${hh}:${mm}` }
}
const ticks = computed(() => {
  const list: { x: number; label: string }[] = []
  const first = Math.ceil(from.value / (3 * 3600)) * 3 * 3600
  for (let tS = first; tS <= to.value; tS += 3 * 3600) list.push({ x: x(tS), label: clock(tS).text })
  return list
})

type Series = { key: keyof SimSample; label: string; color: string; dash?: string }
type Chart = { id: string; title: string; unit: string; digits: number; min: number; max: number; series: Series[]; zero?: boolean }
const charts = computed<Chart[]>(() => {
  const temps = props.history.flatMap((s) => [s.maxCellTemp, s.rackTemp, s.ambientC])
  const tMin = Math.floor(Math.min(20, ...temps) / 5) * 5
  const tMax = Math.ceil(Math.max(40, ...temps) / 5) * 5
  const cap = Math.max(1, Math.ceil(props.capacityMW))
  return [
    { id: 'power', title: t('Güç'), unit: 'MW', digits: 2, min: -cap, max: cap, zero: true, series: [
      { key: 'requestMW', label: t('İstenen'), color: 'var(--chart-muted)', dash: '4 3' },
      { key: 'actualMW', label: t('Gerçekleşen'), color: 'var(--series-1)' },
    ] },
    { id: 'soc', title: t('Doluluk'), unit: '%', digits: 1, min: 0, max: 100, series: [{ key: 'soc', label: t('Doluluk'), color: 'var(--series-1)' }] },
    { id: 'temp', title: t('Sıcaklık'), unit: '°C', digits: 1, min: tMin, max: tMax, series: [
      { key: 'maxCellTemp', label: t('En sıcak hücre'), color: 'var(--series-2)' },
      { key: 'rackTemp', label: t('Raf ortancası'), color: 'var(--series-1)' },
      { key: 'ambientC', label: t('Dış sıcaklık'), color: 'var(--chart-muted)', dash: '4 3' },
    ] },
  ]
})
const y = (chart: Chart, value: number) => PAD.top + (1 - (value - chart.min) / (chart.max - chart.min)) * (H - PAD.top - PAD.bottom)
const yTicks = (chart: Chart) => {
  const step = (chart.max - chart.min) / 4
  return Array.from({ length: 5 }, (_, i) => chart.min + i * step)
}
function path(chart: Chart, key: keyof SimSample) {
  return props.history.map((s, i) => `${i ? 'L' : 'M'}${x(s.tS).toFixed(1)},${y(chart, s[key] as number).toFixed(1)}`).join('')
}
// Stretches of time when a rack's management system held it back.
const limitedBands = computed(() => {
  const bands: { x: number; w: number }[] = []
  const h = props.history
  for (let i = 1; i < h.length; i++)
    if (h[i].limitedRacks > 0) bands.push({ x: x(h[i - 1].tS), w: Math.max(1, x(h[i].tS) - x(h[i - 1].tS)) })
  return bands
})

// Crosshair: the pointer picks the nearest sample, every chart reads it.
const hover = ref<number | null>(null)
function move(event: PointerEvent) {
  const box = (event.currentTarget as SVGElement).getBoundingClientRect()
  const px = event.clientX - box.left
  let best = -1
  let gap = Number.POSITIVE_INFINITY
  props.history.forEach((s, i) => { const d = Math.abs(x(s.tS) - px); if (d < gap) { gap = d; best = i } })
  hover.value = best >= 0 ? best : null
}
const picked = computed(() => (hover.value === null ? null : props.history[hover.value] ?? null))
const tipLeft = computed(() => (picked.value ? Math.min(width.value - 150, Math.max(0, x(picked.value.tS) + 10)) : 0))

const hourly = computed(() => props.history.filter((s, i, all) => i === 0 || i === all.length - 1 || Math.floor(s.tS / 3600) > Math.floor(all[i - 1].tS / 3600)))
const kpis = computed(() => [
  { label: t('Şarj edilen'), value: `${number(props.totals.chargedMWh, 2)} MWh` },
  { label: t('Deşarj edilen'), value: `${number(props.totals.dischargedMWh, 2)} MWh` },
  { label: t('Hücre kayıpları'), value: `${number(props.totals.heatMWh * 1000, 0)} kWh` },
  { label: t('BMS kısıtlı süre'), value: `${number(props.totals.limitedH, 1)} ${t('saat')}` },
  { label: t('Eşdeğer çevrim'), value: number(props.totals.cycles, 2) },
])
</script>

<template>
  <section ref="host" class="sim-charts panel" :aria-label="t('Son 24 saat')">
    <header>
      <div><strong>{{ t('Son 24 saat') }}</strong><span>{{ t('Model çıktısı, 5 dakikada bir örnek') }}</span></div>
      <dl><div v-for="kpi in kpis" :key="kpi.label"><dt>{{ kpi.label }}</dt><dd>{{ kpi.value }}</dd></div></dl>
    </header>
    <div class="grid">
      <figure v-for="chart in charts" :key="chart.id" class="chart">
        <figcaption>
          <span class="title">{{ chart.title }} <small>{{ chart.unit }}</small></span>
          <span v-if="chart.series.length > 1" class="legend">
            <span v-for="s in chart.series" :key="s.key"><svg width="16" height="6" aria-hidden="true"><line x1="0" y1="3" x2="16" y2="3" :stroke="s.color" stroke-width="2" :stroke-dasharray="s.dash"/></svg>{{ s.label }}</span>
            <span v-if="chart.id === 'power'"><i class="band-key"/>{{ t('BMS kısıtlı') }}</span>
          </span>
        </figcaption>
        <svg :width="width" :height="H" role="img" @pointermove="move" @pointerleave="hover = null">
          <title>{{ chart.title }}, {{ chart.unit }}</title>
          <template v-if="chart.id === 'power'">
            <rect v-for="(band, i) in limitedBands" :key="i" :x="band.x" :y="PAD.top" :width="band.w" :height="H - PAD.top - PAD.bottom" class="band"/>
          </template>
          <g class="axis">
            <template v-for="v in yTicks(chart)" :key="v">
              <line :x1="PAD.left" :x2="width - PAD.right" :y1="y(chart, v)" :y2="y(chart, v)" :class="{ zero: chart.zero && Math.abs(v) < 1e-9 }"/>
              <text :x="PAD.left - 6" :y="y(chart, v) + 3.5" text-anchor="end">{{ number(v, 0) }}</text>
            </template>
            <text v-for="tick in ticks" :key="tick.label + tick.x" :x="tick.x" :y="H - 5" text-anchor="middle">{{ tick.label }}</text>
          </g>
          <path v-for="s in chart.series" :key="s.key" :d="path(chart, s.key)" fill="none" :stroke="s.color" stroke-width="2"
            :stroke-dasharray="s.dash" stroke-linejoin="round" stroke-linecap="round"/>
          <template v-if="picked">
            <line class="cross" :x1="x(picked.tS)" :x2="x(picked.tS)" :y1="PAD.top" :y2="H - PAD.bottom"/>
            <circle v-for="s in chart.series" :key="s.key" :cx="x(picked.tS)" :cy="y(chart, picked[s.key] as number)" r="4" :fill="s.color" class="dot"/>
          </template>
        </svg>
        <div v-if="picked" class="tip" :style="{ left: `${tipLeft}px` }">
          <small>{{ t('Gün') }} {{ clock(picked.tS).day }} · {{ clock(picked.tS).text }}</small>
          <div v-for="s in chart.series" :key="s.key"><svg width="12" height="6" aria-hidden="true"><line x1="0" y1="3" x2="12" y2="3" :stroke="s.color" stroke-width="2" :stroke-dasharray="s.dash"/></svg>
            <strong>{{ number(picked[s.key] as number, chart.digits) }} {{ chart.unit }}</strong><span>{{ s.label }}</span></div>
          <div v-if="chart.id === 'power' && picked.limitedRacks"><span>{{ t('{n} raf BMS sınırında', { n: picked.limitedRacks }) }}</span></div>
        </div>
      </figure>
    </div>
    <details>
      <summary>{{ t('Tablo olarak göster') }}</summary>
      <table>
        <thead><tr><th>{{ t('Zaman') }}</th><th>{{ t('İstenen') }} (MW)</th><th>{{ t('Gerçekleşen') }} (MW)</th><th>{{ t('Doluluk') }} (%)</th>
          <th>{{ t('Raf ortancası') }} (°C)</th><th>{{ t('En sıcak hücre') }} (°C)</th><th>{{ t('Dış sıcaklık') }} (°C)</th><th>{{ t('Soğutma beslemesi') }} (°C)</th><th>{{ t('Hücre gerilimi aralığı') }} (V)</th></tr></thead>
        <tbody><tr v-for="s in hourly" :key="s.tS"><td>{{ t('Gün') }} {{ clock(s.tS).day }} · {{ clock(s.tS).text }}</td><td>{{ number(s.requestMW, 2) }}</td>
          <td>{{ number(s.actualMW, 2) }}</td><td>{{ number(s.soc, 1) }}</td><td>{{ number(s.rackTemp, 1) }}</td><td>{{ number(s.maxCellTemp, 1) }}</td>
          <td>{{ number(s.ambientC, 1) }}</td><td>{{ number(s.supplyC, 1) }}</td>
          <td>{{ number(s.minCellV, 3) }}–{{ number(s.maxCellV, 3) }}</td></tr></tbody>
      </table>
    </details>
  </section>
</template>

<style scoped>
.sim-charts { --series-1: #257de0; --series-2: #f47230; --chart-muted: #8b96a2; display: grid; gap: 10px; padding: 12px 14px; }
header { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 10px 24px; }
header > div { display: grid; gap: 1px; }
header strong { font-size: var(--text-md); }
header span { color: var(--faint); font-size: var(--text-xs); }
dl { display: flex; flex-wrap: wrap; gap: 4px 20px; margin: 0; }
dl div { display: grid; }
dt { color: var(--faint); font-size: var(--text-xs); }
dd { margin: 0; font-size: var(--text-md); font-weight: 650; font-variant-numeric: tabular-nums; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }
.chart { position: relative; margin: 0; min-width: 0; }
figcaption { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 10px; margin-bottom: 2px; font-size: var(--text-xs); }
.title { color: var(--ink); font-weight: 600; }
.title small { color: var(--faint); font-weight: 500; }
.legend { display: flex; flex-wrap: wrap; gap: 2px 10px; color: var(--dim); }
.legend > span { display: inline-flex; align-items: center; gap: 4px; }
.band-key { display: inline-block; width: 10px; height: 8px; border-radius: 2px; background: rgba(217, 119, 6, .16); }
svg { display: block; touch-action: none; }
.axis line { stroke: var(--line); stroke-width: 1; }
.axis line.zero { stroke: var(--line-strong); }
.axis text { fill: var(--faint); font-size: 10.5px; font-variant-numeric: tabular-nums; }
.band { fill: rgba(217, 119, 6, .12); }
.cross { stroke: var(--dim); stroke-width: 1; }
.dot { stroke: var(--panel); stroke-width: 2; }
.tip { position: absolute; top: 22px; z-index: 2; display: grid; gap: 2px; min-width: 140px; padding: 6px 8px; border: 1px solid var(--line); border-radius: 6px;
  background: var(--panel); box-shadow: var(--shadow); font-size: var(--text-xs); pointer-events: none; }
.tip small { color: var(--faint); }
.tip div { display: flex; align-items: center; gap: 6px; }
.tip strong { color: var(--ink); font-variant-numeric: tabular-nums; }
.tip span { color: var(--dim); }
details summary { color: var(--accent); font-size: var(--text-sm); cursor: pointer; }
table { width: 100%; margin-top: 6px; border-collapse: collapse; font-size: var(--text-xs); font-variant-numeric: tabular-nums; }
th, td { padding: 4px 6px; border-bottom: 1px solid var(--line); text-align: right; }
th:first-child, td:first-child { text-align: left; }
th { color: var(--dim); font-weight: 600; }
</style>
