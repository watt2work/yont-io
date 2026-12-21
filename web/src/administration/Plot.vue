<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { number } from '../api'
import { t } from '../i18n'
import { cell, type Row } from './ui'
const props = defineProps<{ rows: Row[]; fields: string[]; labels: string[]; title: string; bar?: boolean }>()
const selected = ref<number | null>(null)
watch(
  () => props.rows,
  () => {
    selected.value = null
  },
)
const width = 720,
  height = 180,
  x0 = 58,
  y0 = 14,
  bottom = 151,
  right = 700
const colors = ['var(--series-blue)', 'var(--series-green)', 'var(--amber)']
const numeric = (row: Row, field: string) => (row[field] == null ? null : Number(row[field]))
const values = computed(() =>
  props.rows
    .flatMap((r) => props.fields.map((f) => numeric(r, f)))
    .filter((v): v is number => v !== null && Number.isFinite(v)),
)
const axis = computed(() => {
  const min = values.value.reduce((a, n) => Math.min(a, n), 0)
  const max = values.value.reduce((a, n) => Math.max(a, n), 0)
  const raw = (max - min || 1) / 4
  const magnitude = 10 ** Math.floor(Math.log10(raw))
  const step = ([1, 2, 5, 10].find(n => n * magnitude >= raw) ?? 10) * magnitude
  const countAxis = props.fields.every(f => ['users', 'sessions', 'peak', 'tokens', 'diff'].includes(f))
  const unit = countAxis ? Math.max(1, step) : step
  const low = Math.floor(min / unit) * unit
  const high = Math.max(low + unit, Math.ceil(max / unit) * unit)
  return { low, high, unit, ticks: Array.from({ length: Math.round((high - low) / unit) + 1 }, (_, i) => low + i * unit) }
})
const xTicks = computed(() => {
  const last = props.rows.length - 1
  if (last < 1) return last === 0 ? [0] : []
  const gaps = Math.min(4, last)
  return Array.from({length:gaps + 1}, (_, i) => Math.round(i * last / gaps))
})
const x = (i: number) => x0 + ((right - x0) * (i + 0.5)) / Math.max(props.rows.length, 1)
const y = (n: number) => bottom - ((bottom - y0) * (n - axis.value.low)) / (axis.value.high - axis.value.low)
const label = (r: Row) => String(r.key)
function path(f: string) {
  let move = true,
    d = ''
  props.rows.forEach((r, i) => {
    const v = numeric(r, f)
    if (v == null) {
      move = true
      return
    }
    d += (move ? 'M' : ' L') + x(i) + ' ' + y(v)
    move = false
  })
  return d
}
function hover(event: PointerEvent) {
  const rect = (event.currentTarget as SVGElement).getBoundingClientRect()
  selected.value = Math.min(
    props.rows.length - 1,
    Math.max(
      0,
      Math.floor(
        ((((event.clientX - rect.left) * width) / rect.width - x0) / (right - x0)) * props.rows.length,
      ),
    ),
  )
}
function step(d: number) {
  selected.value = Math.max(0, Math.min(props.rows.length - 1, (selected.value ?? -1) + d))
}
</script>
<template>
  <section class="panel adm-plot">
    <header>
      <h3>{{ title }}</h3>
      <div>
        <span v-for="(label, i) in labels" :key="label"
          ><i :style="{ background: colors[i] }" />{{ label }}</span
        >
      </div>
    </header>
    <p v-if="!values.length" class="adm-empty">{{ t('Bu aralıkta ölçüm yok.') }}</p>
    <template v-else
      ><svg
        :viewBox="'0 0 ' + width + ' ' + height"
        role="img"
        tabindex="0"
        :aria-label="title"
        @pointermove="hover"
        @pointerleave="selected = null"
        @focus="selected = 0"
        @blur="selected = null"
        @keydown.left.prevent="step(-1)"
        @keydown.right.prevent="step(1)"
      >
        <g v-for="(v, i) in axis.ticks" :key="i">
          <line :x1="x0" :x2="right" :y1="y(v)" :y2="y(v)" class="grid" />
          <text :x="x0 - 7" :y="y(v) + 4" text-anchor="end">{{ number(v, Math.max(0, Math.min(12, -Math.floor(Math.log10(axis.unit))))) }}</text>
        </g>
        <g v-for="(f, j) in fields" :key="f">
          <template v-if="bar">
            <rect
              v-for="(r, i) in rows"
              :key="i"
              :x="x(i) - Math.min(26, ((right - x0) / rows.length) * 0.7) / 2"
              :y="Math.min(y(0), y(Number(r[f] || 0)))"
              :width="Math.min(26, ((right - x0) / rows.length) * 0.7)"
              :height="Math.abs(y(0) - y(Number(r[f] || 0)))"
              :fill="colors[j]"
              rx="2"
            />
          </template>
          <template v-else>
            <path :d="path(f)" fill="none" :stroke="colors[j]" stroke-width="2.6" />
            <template v-for="(r, i) in rows" :key="i">
              <circle
                v-if="r[f] != null && (rows.length <= 32 || selected === i)"
                :cx="x(i)"
                :cy="y(Number(r[f]))"
                r="3"
                :fill="colors[j]"
              />
            </template>
          </template>
        </g>
        <line
          v-if="selected != null"
          :x1="x(selected)"
          :x2="x(selected)"
          :y1="y0"
          :y2="bottom"
          class="cursor"
        />
        <text v-for="index in xTicks" :key="index" :x="x(index)" y="173"
          :text-anchor="index === 0 ? 'start' : index === rows.length - 1 ? 'end' : 'middle'">
          {{ label(rows[index]) }}
        </text>
      </svg>
      <p class="plot-detail" v-if="selected != null && rows[selected]">
        <strong>{{ label(rows[selected]) }}</strong
        ><span v-for="(f, i) in fields" :key="f">{{ labels[i] }} · {{ cell(f, rows[selected][f]) }}</span>
      </p></template
    >
  </section>
</template>
