<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch, watchEffect } from 'vue'
import { number } from '../api'
import { t } from '../i18n'
import { language, theme } from '../preferences'
import { tagContext, tagKey, validValue, type Reading, type Result } from './model'
import { formatTime, plotTime, type DateFormat } from './time'

const props = defineProps<{ result: Result; format: DateFormat }>()
type Point = { t: number; row: Reading; contiguous: boolean }
type Line = { id: string; name: string; context: string; unit: string; points: Point[]; color: string }
const surface = ref<HTMLElement>(), plot = ref<HTMLCanvasElement>()
const viewport = ref(700), height = 285
const hidden = shallowRef(new Set<string>())
const cursor = ref<number | null>(null)
let resize: ResizeObserver | undefined
const colors = computed(() => {
  void theme.value
  const style = getComputedStyle(document.documentElement)
  const css = (key: string) => style.getPropertyValue('--' + key).trim()
  return { bg: css('panel'), ink: css('text'), muted: css('dim'), grid: css('line'),
    series: ['series-blue','amber','series-green','violet','cyan','rose'].map(css) }
})
const series = computed(() => {
  const lines: Line[] = []
  for (const {tag, rows} of props.result.series) {
    const grouped = new Map<string,Line>()
    let previousUnit: string | undefined
    for (const row of rows) {
      if (!grouped.has(row.unit)) {
        const index = lines.length
        const line = { id: JSON.stringify([tagKey(tag), row.unit]), name: tag.name, context: tagContext(tag), unit: row.unit,
          color: index < colors.value.series.length ? colors.value.series[index] : 'hsl(' + ((index * 137.5) % 360) + ' 65% ' + (theme.value === 'dark' ? 68 : 35) + '%)', points: [] }
        grouped.set(row.unit, line); lines.push(line)
      }
      grouped.get(row.unit)!.points.push({ t: plotTime(row.time), row, contiguous: previousUnit === row.unit })
      previousUnit = row.unit
    }
  }
  return lines
})
const shown = computed(() => series.value.filter(line => !hidden.value.has(line.id)))
const axes = computed(() => {
  const units = new Map<string, { min: number; max: number }>()
  for (const line of shown.value) for (const { row } of line.points) {
    if (!validValue(row)) continue
    const value = row.value!, scale = units.get(line.unit)
    if (scale) { scale.min = Math.min(scale.min, value); scale.max = Math.max(scale.max, value) }
    else units.set(line.unit, { min: value, max: value })
  }
  return [...units].map(([unit, range]) => {
    const pad = range.max === range.min ? Math.max(Math.abs(range.max) * .05, .1) : (range.max - range.min) * .08
    const min = range.min - pad, max = range.max + pad
    const labels = Array.from({ length: 5 }, (_, i) => number(max - i / 4 * (max - min), 3))
    const span = Math.max(51, 19 + Math.max(unit.length, ...labels.map(s => s.length)) * 7)
    return {unit, min, max, labels, span}
  })
})
const left = computed(() => axes.value.reduce((sum, axis) => sum + axis.span, 2))
const width = computed(() => Math.max(viewport.value, left.value + 200))
const start = computed(() => plotTime(props.result.start)), end = computed(() => plotTime(props.result.end))
const top = 28, bottom = height - 33, right = 16
const x = (ts: number) => left.value + (ts - start.value) / (end.value - start.value || 1) * (width.value - left.value - right)
const timeline = computed(() => [...new Set(shown.value.flatMap(s => s.points.map(p => p.t)))].sort((a,b) => a-b))
function lowerBound<T>(list: T[], target: number, time: (v:T) => number) {
  let lo = 0, hi = list.length
  while (lo < hi) {
    const mid = (lo + hi) >>> 1
    if (time(list[mid]) < target) lo = mid + 1
    else hi = mid
  }
  return lo
}
const focus = computed(() => {
  if (cursor.value == null) return []
  const time = cursor.value
  return shown.value.flatMap(line => {
    const i = lowerBound(line.points, time, p => p.t)
    const result = []
    for (let k = i; k < line.points.length && line.points[k].t === time; k++) result.push({ line, point: line.points[k] })
    return result
  })
})
watch(() => props.result, () => { hidden.value = new Set(); cursor.value = null })
function toggle(id: string) {
  const next = new Set(hidden.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  hidden.value = next; cursor.value = null
}
function move(event: PointerEvent) {
  if (!plot.value || !timeline.value.length) return
  const pos = event.clientX - plot.value.getBoundingClientRect().left
  const target = start.value + (pos - left.value) / (width.value - left.value - right) * (end.value - start.value)
  const times = timeline.value, i = lowerBound(times, target, v => v)
  cursor.value = i && (i === times.length || target-times[i-1] < times[i]-target) ? times[i-1] : times[i]
}
function key(delta: number) {
  const times = timeline.value
  const i = cursor.value == null ? (delta > 0 ? -1 : times.length) : lowerBound(times, cursor.value, v => v)
  cursor.value = times[Math.max(0, Math.min(times.length-1, i+delta))] ?? null
}
function render(el: HTMLCanvasElement | undefined, format: DateFormat | 'iso') {
  if (!el) return
  const ctx = el.getContext('2d')
  if (!ctx) return
  const ratio = Math.min(window.devicePixelRatio || 1, 2)
  el.width = Math.ceil(width.value * ratio); el.height = height * ratio
  ctx.scale(ratio, ratio)
  const c = colors.value, w = width.value, l = left.value
  ctx.fillStyle = c.bg; ctx.fillRect(0, 0, w, height)
  ctx.font = '12px "DM Sans", sans-serif'
  for (let i = 0; i < 5; i++) {
    const y = top + (bottom-top) * i / 4
    ctx.strokeStyle = c.grid; ctx.beginPath(); ctx.moveTo(l, y); ctx.lineTo(w-right, y); ctx.stroke()
  }
  let edge = 2
  for (const axis of axes.value) {
    edge += axis.span
    ctx.textAlign = 'right'; ctx.fillStyle = c.ink; ctx.fillText(axis.unit || '—', edge-8, top-11)
    ctx.fillStyle = c.muted
    axis.labels.forEach((label,i) => { ctx.fillText(label, edge-8, top + (bottom-top)*i/4 + 4) })
  }
  const ticks = Math.max(2, Math.min(6, Math.floor((w-l-right) / 120)))
  for (let i = 0; i < ticks; i++) {
    const ts = start.value + (end.value - start.value) * i / (ticks-1)
    const px = x(ts)
    ctx.strokeStyle = c.grid; ctx.beginPath(); ctx.moveTo(px,top); ctx.lineTo(px,bottom); ctx.stroke()
    ctx.textAlign = i === 0 ? 'left' : i === ticks-1 ? 'right' : 'center'
    const stamp = formatTime(new Date(ts).toISOString(), format).replace('T',' ')
    ctx.fillStyle = c.muted
    ctx.fillText(end.value - start.value >= 86400000 ? stamp.split(' ')[0] : stamp.split(' ')[1].slice(0,8), px, bottom+21)
  }
  ctx.save(); ctx.beginPath(); ctx.rect(l-3, top-3, w-l-right+6, bottom-top+6); ctx.clip()
  for (const line of shown.value) {
    const scale = axes.value.find(a => a.unit === line.unit)
    if (!scale) continue
    ctx.strokeStyle = line.color; ctx.fillStyle = line.color; ctx.lineWidth = 1.8; ctx.beginPath()
    let previous = false
    for (const point of line.points) {
      if (!validValue(point.row)) { previous = false; continue }
      const px = x(point.t), py = bottom - (point.row.value! - scale.min) / (scale.max-scale.min) * (bottom-top)
      if (previous && point.contiguous) ctx.lineTo(px, py)
      else { ctx.moveTo(px, py); ctx.fillRect(px-1.5,py-1.5,3,3) }
      previous = true
    }
    ctx.stroke()
  }
  ctx.restore()
}
watchEffect(() => { void language.value; render(plot.value, props.format) }, { flush: 'post' })
onMounted(() => {
  resize = new ResizeObserver(entries => { viewport.value = Math.floor(entries[0].contentRect.width) })
  if (surface.value) resize.observe(surface.value)
})
onBeforeUnmount(() => resize?.disconnect())

async function png(format: DateFormat | 'iso') {
  if (!plot.value) throw new Error('Chart unavailable')
  const exportedPlot = document.createElement('canvas')
  render(exportedPlot, format)
  const result = document.createElement('canvas')
  const w = Math.max(600, width.value), ratio = 2
  const labels = shown.value.map(line => ({ text: line.name + ' (' + (line.unit || '—') + ') · ' + line.context, color:line.color }))
  const measure = plot.value.getContext('2d')!
  measure.save(); measure.font = '13px sans-serif'
  const lines = labels.flatMap(label => {
    const parts: string[] = []
    let part = ''
    for (const word of label.text.split(' ')) {
      if (part && measure.measureText(part + ' ' + word).width > w-76) { parts.push(part); part = '' }
      part += (part ? ' ' : '') + word
    }
    return [...parts, part].map((text,i) => ({ text, color: label.color, first:i === 0 }))
  })
  measure.restore()
  result.width = w * ratio; result.height = (height+86+lines.length*20) * ratio
  const ctx = result.getContext('2d')!
  ctx.scale(ratio,ratio); ctx.fillStyle = colors.value.bg; ctx.fillRect(0,0,w,result.height/ratio)
  ctx.fillStyle = colors.value.ink; ctx.font = 'bold 18px sans-serif'; ctx.fillText('yont.io Dataport',18,25)
  ctx.font = '13px sans-serif'
  ctx.fillText(formatTime(props.result.start,format) + ' — ' + formatTime(props.result.end,format) + ' UTC',18,47)
  ctx.drawImage(exportedPlot,0,58,w,height)
  lines.forEach((line,i) => {
    const y = height+77+i*20
    if (line.first) { ctx.fillStyle = line.color; ctx.fillRect(18,y-6,18,3) }
    ctx.fillStyle = colors.value.ink; ctx.fillText(line.text,45,y,w-60)
  })
  return new Promise<Blob>((resolve,reject) => result.toBlob(blob => blob ? resolve(blob) : reject(new Error('PNG')), 'image/png'))
}
defineExpose({ png })
</script>
<template>
  <div ref="surface" class="dp-chart">
    <p v-if="!axes.length" class="dp-help">{{ t('Görüntülenecek iyi kaliteli değer yok.') }}</p>
    <div class="dp-chart-scroll" role="group" tabindex="0" :aria-label="t('Ölçüm grafiği. Noktalar için sağ ve sol ok tuşlarını kullanın.')"
      @keydown.left.prevent="key(-1)" @keydown.right.prevent="key(1)" @keydown.esc="cursor = null">
      <div class="dp-plot" :style="{width:width+'px'}">
        <canvas ref="plot" :style="{width:width+'px',height:height+'px'}" :aria-label="t('Ortak UTC ekseninde seçili tagler')" @pointermove="move" @pointerleave="cursor = null"/>
        <i v-if="cursor != null" class="dp-crosshair" :style="{left:x(cursor)+'px',top:top+'px',height:(bottom-top)+'px'}"/>
      </div>
    </div>
    <div class="dp-legend" :aria-label="t('Seçili tagler')">
      <button v-for="line in series" :key="line.id" type="button" :aria-pressed="!hidden.has(line.id)" @click="toggle(line.id)">
        <i :style="{background:line.color}"/><span><strong>{{ line.name }} ({{ line.unit || '—' }})</strong><small>{{ line.context }}</small></span>
      </button>
    </div>
    <div v-if="focus.length" class="dp-cursor-values" role="status">
      <time>{{ formatTime(focus[0].point.row.time, format) }} UTC</time>
      <span v-for="({line,point},i) in focus" :key="i">{{ line.name }} · {{ line.context }} · {{ number(point.row.value,4) }} {{ line.unit }}</span>
    </div>
  </div>
</template>
