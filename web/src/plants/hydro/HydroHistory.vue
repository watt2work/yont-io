<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Activity } from 'lucide-vue-next'
import { chartSeries, describeError, number, utc, type Asset } from '../../api'
import { t } from '../../i18n'
import { sourceLabel } from '../../navigation'
import { rawTraces } from '../../trend/analysis'
import type { Point } from '../../trend/model'
import { duration, reference, timeLabel, type Channel, type Frame } from './model'

const props = defineProps<{
  asset: Asset; channel: Channel; tag: string; source?: string; declared: boolean
  at: number | null; clock: number; frames?: Frame[]; seconds: number
}>()
const measured = ref<Point[]>([]), error = ref(''), loading = ref(false), limited = ref(false)
const end = computed(() => props.frames ? duration : props.at ?? props.clock)
const start = computed(() => props.frames ? 0 : end.value - 15 * 60000)
const unit = computed(() => reference.sensors[props.channel].unit)
const queryKey = computed(() => JSON.stringify([props.asset.site_id, props.asset.id, props.channel, props.source, props.at, props.declared, !!props.frames]))

watch(queryKey, (_, __, cleanup) => {
  measured.value = []; error.value = ''; limited.value = false; loading.value = false
  if (props.frames || !props.declared || !props.source) return
  const abort = new AbortController(), signal = props.channel, symbol = unit.value, source = props.source
  async function refresh() {
    if (loading.value || abort.signal.aborted) return
    const since = start.value, until = end.value
    loading.value = true
    try {
      const result = await chartSeries({ site_id: props.asset.site_id, equipment_id: props.asset.id, signal, source,
        start: new Date(since).toISOString(), end: new Date(until+1).toISOString(), order: 'desc', limit: 600 }, abort.signal)
      if (abort.signal.aborted) return
      const samples = result.samples.filter(row => row.source === source && Date.parse(row.source_time) >= since && Date.parse(row.source_time) <= until)
        .map(row => row.normalized_unit === symbol ? row : { ...row, normalized_unit: symbol, normalized_value: null })
      measured.value = rawTraces(signal,samples)[0]?.points ?? []
      error.value = ''; limited.value = !!result.truncated
    } catch (cause) {
      if (!abort.signal.aborted) { error.value = describeError(cause); measured.value = []; limited.value = false }
    } finally { if (!abort.signal.aborted) loading.value = false }
  }
  const stop = watch(end, () => { if (!document.hidden) void refresh() })
  cleanup(() => { abort.abort(); stop() })
  void refresh()
}, { immediate:true })

const plot = computed(() => {
  const points = props.frames?.map(f => ({t:f.seconds, v:f[props.channel]})) ?? measured.value
  const visible = points.filter(p => p.t>=start.value && p.t<=end.value)
  const values = visible.flatMap(p => p.v===null ? [] : [p.v])
  if (!values.length) return null
  const min = Math.min(...values), max = Math.max(...values)
  const margin = Math.max((max-min)*.12, .5 * 10**-reference.sensors[props.channel].digits)
  const x = (time:number) => 3 + 474*(time-start.value)/(end.value-start.value)
  const y = (v:number) => 58-52*(v-min+margin)/(max-min+2*margin)
  const segments:string[][] = []
  let last:number|undefined
  for (const p of visible) {
    if (p.v===null) { last=undefined; continue }
    if (last===undefined || p.t-last>(props.frames ? 15 : 15000)) segments.push([])
    segments[segments.length-1].push(x(p.t).toFixed(2)+','+y(p.v).toFixed(2))
    last=p.t
  }
  return {min,max,segments,cursor:props.frames ? x(props.seconds) : null}
})
const timeAxis = (value:number) => props.frames ? timeLabel(value) : utc(new Date(value).toISOString(),false)
</script>
<template>
  <figure class="hy-history" :data-history="channel">
    <figcaption><span><Activity :size="15"/>{{ t(frames ? 'Senaryo profili' : 'Son 15 dakika') }}</span><small>{{ tag }} · {{ t(reference.sensors[channel].tr) }}</small></figcaption>
    <template v-if="plot">
      <svg viewBox="0 0 480 64" preserveAspectRatio="none" role="img" :aria-label="t('Sinyal zaman eğrisi')">
        <path class="grid" d="M3 8H477 M3 32H477 M3 57H477"/>
        <template v-for="(seg,i) in plot.segments" :key="i">
          <circle v-if="seg.length===1" :cx="seg[0].split(',')[0]" :cy="seg[0].split(',')[1]" r="2"/>
          <polyline v-else :points="seg.join(' ')"/>
        </template>
        <line v-if="plot.cursor!==null" :x1="plot.cursor" :x2="plot.cursor" y1="2" y2="62"/>
      </svg>
      <div class="axis"><span>{{ timeAxis(start) }}</span><span>{{ frames ? 'T+' : 'UTC' }}</span><span>{{ timeAxis(end) }}</span></div>
      <div class="range"><span>{{ t('En düşük') }} <b>{{ number(plot.min,reference.sensors[channel].digits) }} {{ unit }}</b></span>
        <span>{{ t('En yüksek') }} <b>{{ number(plot.max,reference.sensors[channel].digits) }} {{ unit }}</b></span>
        <span>{{ frames ? t('Senaryo hesabı') : sourceLabel(source ?? '') }}</span></div>
      <small v-if="limited">{{ t('En yeni 600 kayıt gösteriliyor.') }}</small>
    </template>
    <p v-else role="status">{{ t(error || (loading ? 'Yükleniyor…' : declared ? 'Bu aralıkta kullanılabilir ölçüm yok.' : 'Tesiste tanımlı değil')) }}</p>
  </figure>
</template>
<style scoped>
.hy-history{margin:0;padding:12px 15px 10px;border-top:1px solid var(--line);color:var(--text);font-variant-numeric:tabular-nums}
figcaption,.axis,.range{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
figcaption span{display:flex;align-items:center;gap:6px;font-size:var(--text-base);font-weight:650}figcaption svg{color:var(--hy-accent)}
small,figcaption small,.axis,.range,p{font-size:var(--text-xs);color:var(--dim)}p{padding:12px 0 4px}
svg[role=img]{display:block;width:100%;height:58px;margin-top:4px}svg[role=img] *{vector-effect:non-scaling-stroke}
.grid{fill:none;stroke:var(--line)}polyline{fill:none;stroke:var(--hy-accent);stroke-width:2}circle{fill:var(--hy-accent)}
line{stroke:var(--text);stroke-dasharray:3 3}.axis{font:var(--text-sm) ui-monospace,monospace}.range{justify-content:start;margin-top:7px}.range b{color:var(--text);font-weight:600}.range span:last-child{margin-left:auto}
</style>
