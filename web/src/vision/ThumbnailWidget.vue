<script setup lang="ts">
import { computed } from 'vue'
import { latest, number, type ChartSample } from '../api'
import { cardName, qualityLabel } from '../navigation'
import { kinds, type Widget } from './model'
const props = defineProps<{ card: Widget; samples: ChartSample[] }>()
const last = computed(() => latest(props.samples))
const valid = (s: ChartSample) =>
  !s.withdrawn && s.normalized_value !== null && !['bad', 'missing'].includes(s.quality.toLowerCase())
const value = computed(() => (last.value && valid(last.value) ? last.value.normalized_value : null))
const path = computed(() => {
  if (props.card.kind !== 'trend' || !last.value) return ''
  const rows = props.samples
    .filter((r) => r.source === last.value!.source)
    .sort((a, b) => Date.parse(a.source_time) - Date.parse(b.source_time))
  const values = rows.filter(valid).map((r) => r.normalized_value!)
  if (values.length < 2) return ''
  const first = Date.parse(rows[0].source_time),
    span = Date.parse(rows.at(-1)!.source_time) - first
  const min = Math.min(...values),
    max = Math.max(...values)
  let connected = false
  return rows
    .map((row) => {
      if (!valid(row)) {
        connected = false
        return ''
      }
      const x = 2 + (96 * (Date.parse(row.source_time) - first)) / (span || 1)
      const y = max === min ? 15 : 27 - (24 * (row.normalized_value! - min)) / (max - min)
      const point = (connected ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1)
      connected = true
      return point
    })
    .join(' ')
})
</script>
<template>
  <span class="vd-mini-inner"
    ><span class="vd-mini-title"
      ><component :is="kinds[card.kind].icon" /><span>{{ cardName(card) }}</span></span
    >
    <svg v-if="path" class="vd-mini-chart" viewBox="0 0 100 30" preserveAspectRatio="none">
      <path :d="path" fill="none" stroke="currentColor" stroke-width="1.25" vector-effect="non-scaling-stroke" />
    </svg>
    <span v-else-if="card.kind === 'note' && card.text" class="vd-mini-note">{{ card.text }}</span>
    <b v-else-if="card.kind === 'quality' && last">{{ qualityLabel(last.quality) }}</b>
    <b v-else-if="card.kind !== 'trend' && value !== null"
      >{{ number(value, 1) }} <small>{{ last?.normalized_unit }}</small></b
    >
  </span>
</template>
