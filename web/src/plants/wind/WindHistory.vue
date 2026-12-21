<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { chartSeries, number, utc, type Asset } from '../../api'
import { useLoad } from '../../context'
import { t } from '../../i18n'
import { sourceLabel } from '../../navigation'
import { historyWindow, type HistoryPoint } from './history'
import { reference, type Signal } from './simulation'

const props = defineProps<{ asset: Asset; channel: Signal; at: number | null; declared: boolean; waiting: boolean; source?: string }>()
const minutes = ref(10), visible = ref(!document.hidden), host = ref<HTMLElement>(), inView = ref(false)
const cursorTime = ref<number | null>(null)
const sensor = computed(() => reference.sensors[props.channel])
const load = useLoad(async abort => {
  if (!visible.value || !inView.value || !props.declared || props.waiting) return
  const end = props.at ?? Date.now(), start = end - minutes.value * 60000
  const unit = sensor.value.unit, source = props.source
  const page = await chartSeries({ site_id:props.asset.site_id, equipment_id:props.asset.id, signal:props.channel, source,
    start:new Date(start).toISOString(), end:new Date(end+1).toISOString(), order:'desc', limit:1000 },abort)
  return { ...historyWindow(page.samples,start,end,unit,source), start, end, truncated:page.truncated }
})
const data = load.data
const points = computed(() => data.value?.points ?? [])
const minimum = computed(() => Math.min(...points.value.map(p => p.value)))
const maximum = computed(() => Math.max(...points.value.map(p => p.value)))
const selection = computed(() => {
  if (cursorTime.value === null) return points.value.length-1
  const after = points.value.findIndex(p => p.time >= cursorTime.value!)
  if (after < 0) return points.value.length-1
  if (after === 0) return 0
  return points.value[after].time - cursorTime.value < cursorTime.value - points.value[after-1].time ? after : after-1
})
const selected = computed(() => points.value[selection.value])
function choose(index: number) { cursorTime.value = points.value[index]?.time ?? null }
function x(time: number) { return data.value ? 4 + 592*(time-data.value.start)/(data.value.end-data.value.start) : 0 }
function y(value: number) { return maximum.value === minimum.value ? 36 : 62-52*(value-minimum.value)/(maximum.value-minimum.value) }
function line(segment: HistoryPoint[]) { return segment.map((p,i) => (i ? 'L':'M')+x(p.time).toFixed(2)+' '+y(p.value).toFixed(2)).join(' ') }
function inspect(event: PointerEvent) {
  if (!data.value) return
  const box = (event.currentTarget as SVGSVGElement).getBoundingClientRect()
  const fraction = Math.max(0,Math.min(1,((event.clientX-box.left)/box.width*600-4)/592))
  cursorTime.value = data.value.start + fraction*(data.value.end-data.value.start)
}
watch(() => [props.asset.id,props.asset.site_id,props.channel,props.at,props.source,minutes.value], () => { cursorTime.value=null })
let observer: IntersectionObserver | undefined, timer: number | undefined
function visibility() { visible.value = !document.hidden }
onMounted(() => {
  if (host.value && typeof IntersectionObserver === 'function') {
    observer = new IntersectionObserver(([entry]) => { inView.value=entry.isIntersecting }, { rootMargin:'120px' })
    observer.observe(host.value)
  } else inView.value=true
  document.addEventListener('visibilitychange',visibility)
  timer=window.setInterval(() => { if (visible.value && inView.value && props.at===null && props.declared && !load.loading.value) load.refresh() },5000)
})
onBeforeUnmount(() => { clearInterval(timer); observer?.disconnect(); document.removeEventListener('visibilitychange',visibility) })
</script>
<template>
  <section ref="host" class="wind-history" :data-history-channel="channel" :aria-label="t('Sensör geçmişi')">
    <header><div><small>{{ t('Sensör geçmişi') }} · {{ sensor.tag }}</small><h3>{{ t(sensor.tr) }} <span>· {{ sensor.unit }}</span></h3></div>
      <div class="wind-periods" role="group" :aria-label="t('Geçmiş aralığı')"><button v-for="m in [2,10,30]" :key="m" type="button" :aria-pressed="minutes===m" @click="minutes=m">{{ m }} {{ t('dk') }}</button></div>
    </header>
    <template v-if="data && selected && !load.error.value">
      <div class="wind-history-range"><span>{{ t('En düşük') }} <b>{{ number(minimum,sensor.digits) }} {{ sensor.unit }}</b></span>
        <span>{{ t('En yüksek') }} <b>{{ number(maximum,sensor.digits) }} {{ sensor.unit }}</b></span>
        <span>{{ t('Geçerli örnek') }} <b>{{ points.length }} / {{ data.total }}</b></span></div>
      <svg viewBox="0 0 600 72" preserveAspectRatio="none" role="img" :aria-label="t(sensor.tr)+' · '+t('Sensör geçmişi')" @pointerdown="inspect">
        <line v-for="row in [10,36,62]" :key="row" x1="0" x2="600" :y1="row" :y2="row" class="guide"/>
        <template v-for="(segment,index) in data.segments" :key="index">
          <circle v-if="segment.length===1" :cx="x(segment[0].time)" :cy="y(segment[0].value)" r="2.5"/>
          <path v-else :d="line(segment)"/>
        </template>
        <line :x1="x(selected.time)" :x2="x(selected.time)" y1="3" y2="69" class="sample-cursor"/>
        <circle :cx="x(selected.time)" :cy="y(selected.value)" r="3.5"/>
      </svg>
      <div class="wind-history-axis"><span>{{ utc(new Date(data.start).toISOString(),false) }}</span><span>UTC</span><span>{{ utc(new Date(data.end).toISOString(),false) }}</span></div>
      <div class="wind-history-scrub"><output><b>{{ number(selected.value,sensor.digits) }} {{ sensor.unit }}</b> · {{ utc(new Date(selected.time).toISOString(),false) }} UTC</output>
        <input type="range" min="0" :max="points.length-1" :value="selection" :disabled="points.length<2" :aria-label="t('Geçmiş örneği')"
          :aria-valuetext="utc(new Date(selected.time).toISOString())+' UTC · '+number(selected.value,sensor.digits)+' '+sensor.unit" @input="choose(Number(($event.target as HTMLInputElement).value))"/>
        <small>{{ sourceLabel(data.source || '') }}</small></div>
      <small v-if="data.truncated">{{ t('Seçili aralıktaki en son 1.000 kayıt gösteriliyor.') }}</small>
    </template>
    <p v-else class="wind-history-empty" role="status">{{ t(!declared ? 'Katalogda yok' : load.error.value || (waiting || load.loading.value || !inView ? 'Yükleniyor…' : 'Bu aralıkta geçerli ölçüm yok.')) }}</p>
  </section>
</template>
