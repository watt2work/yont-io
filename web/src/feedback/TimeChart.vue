<script setup lang="ts">
import { computed, ref } from 'vue'
import { number } from '../api'
import { locale } from '../preferences'
import { t } from '../i18n'
const props = defineProps<{
  title: string
  dates: number[]
  series: { label: string; values: (number | null)[] }[]
  stacked?: boolean
  percent?: boolean
  unit?: string
}>()
const active = ref<number | null>(null)
const left = 42,
  right = 514,
  top = 12,
  bottom = 130
const peak = computed(() =>
  props.percent
    ? 100
    : Math.max(
        1,
        ...props.dates.map((_, i) =>
          props.stacked
            ? props.series.reduce((sum, s) => sum + (s.values[i] || 0), 0)
            : Math.max(...props.series.map((s) => s.values[i] || 0)),
        ),
      ),
)
const x = (i: number) => left + (props.dates.length > 1 ? i / (props.dates.length - 1) : 0.5) * (right - left)
const y = (v: number) => bottom - (v / peak.value) * (bottom - top)
const date = (v: number) =>
  new Intl.DateTimeFormat(locale.value, { month: 'short', day: 'numeric', timeZone: 'UTC' }).format(v)
const paths = computed(() => {
  const sums = props.dates.map(() => 0)
  return props.series.map((s) => {
    const base = [...sums],
      points: { x: number; y: number; i: number }[] = []
    let path = '',
      prev = -2
    s.values.forEach((v, i) => {
      if (v === null) return
      sums[i] += v
      const px = x(i),
        py = y(props.stacked ? sums[i] : v)
      points.push({ x: px, y: py, i })
      path += (prev === i - 1 ? 'L' : 'M') + px + ' ' + py + ' '
      prev = i
    })
    if (props.stacked && points.length === 1) {
      const point = points[0],
        baseline = y(base[point.i])
      path = 'M' + left + ' ' + point.y + ' H' + right + ' V' + baseline + ' H' + left + ' Z'
    } else if (props.stacked && points.length)
      path +=
        points
          .slice()
          .reverse()
          .map((p) => 'L' + p.x + ' ' + y(base[p.i]))
          .join(' ') + ' Z'
    return { path, points }
  })
})
function move(e: PointerEvent) {
  const rect = (e.currentTarget as SVGElement).getBoundingClientRect()
  const vx = ((e.clientX - rect.left) / rect.width) * 530
  active.value = Math.min(
    props.dates.length - 1,
    Math.max(0, Math.round(((vx - left) / (right - left)) * (props.dates.length - 1))),
  )
}
</script>
<template>
  <section class="panel fb-times">
    <h3>{{ title }}</h3>
    <svg
      viewBox="0 0 530 155"
      role="img"
      :aria-label="title"
      @pointermove="move"
      @pointerleave="active = null"
    >
      <g v-for="j in [0, 0.5, 1]" :key="j">
        <line :x1="left" :x2="right" :y1="y(j * peak)" :y2="y(j * peak)" class="fb-gridline" />
        <text :x="left - 6" :y="y(j * peak) + 4" text-anchor="end">{{ number(j * peak) }}</text>
      </g>
      <g v-for="(s, i) in paths" :key="i" :style="{ color: 'var(--fb-c' + i + ')' }">
        <path
          :d="s.path"
          :fill="stacked ? 'currentColor' : 'none'"
          :fill-opacity="stacked ? 0.6 : 0"
          stroke="currentColor"
          stroke-width="2"
        />
        <circle
          v-for="p in s.points.filter(
            (point, j) =>
              (!stacked && (s.points.length < 9 || j === s.points.length - 1 ||
                (s.points[j - 1]?.i !== point.i - 1 && s.points[j + 1]?.i !== point.i + 1))) || active === point.i,
          )"
          :key="p.i"
          :cx="p.x"
          :cy="p.y"
          r="2.7"
          fill="currentColor"
        />
      </g>
      <line
        v-if="active !== null"
        :x1="x(active)"
        :x2="x(active)"
        :y1="top"
        :y2="bottom"
        stroke="var(--dim)"
        stroke-dasharray="2 3"
      />
      <text :x="left" y="150">{{ date(dates[0]) }}</text>
      <text :x="right" y="150" text-anchor="end">{{ date(dates[dates.length - 1]) }}</text>
    </svg>
    <ul class="fb-chart-key">
      <li v-for="(s, i) in series" :key="s.label">
        <i :style="{ background: 'var(--fb-c' + i + ')' }" />{{ s.label }}
        <b v-if="active !== null">{{ number(s.values[active]) }}{{ unit }}</b>
      </li>
    </ul>
    <details>
      <summary>{{ t('Grafik verileri') }}</summary>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>UTC</th>
              <th v-for="s in series" :key="s.label">{{ s.label }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(d, i) in dates" :key="d">
              <td>{{ date(d) }}</td>
              <td v-for="s in series" :key="s.label">{{ number(s.values[i]) }}{{ unit }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </details>
  </section>
</template>
