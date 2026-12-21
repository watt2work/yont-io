<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { number } from '../../api'
import { t } from '../../i18n'
import { duration, reference, timecode, type Frame, type Signal } from './simulation'

const props = defineProps<{ normal: Frame[]; trial: Frame[]; channel: Signal; time: number; active: boolean }>()
const plot = ref<HTMLElement>(), width = ref(720)
const left=36, right=computed(()=>width.value-10), top=10, bottom=108
const timeTicks = computed(() => width.value < 420 ? [0,200,400,600] : [0,120,240,360,480,600])
let resize: ResizeObserver | undefined
onMounted(()=>{
  if (!plot.value) return
  resize = new ResizeObserver(([entry])=>{ width.value = Math.max(left+20,entry.contentRect.width) })
  resize.observe(plot.value)
})
onBeforeUnmount(()=>resize?.disconnect())
const extent = computed(() => {
  const values = [...props.normal, ...props.trial].map(f => f[props.channel])
  const low = Math.min(0,...values), high = Math.max(.1,...values)
  const raw = (high-low)/3, magnitude=10**Math.floor(Math.log10(raw))
  const increment = ([1,2,2.5,5,10].find(n => n*magnitude>=raw) || 10)*magnitude
  const min=Math.floor(low/increment)*increment, max=Math.ceil(high/increment)*increment
  return { min, max, ticks:Array.from({length:Math.round((max-min)/increment)+1},(_,i)=>min+i*increment) }
})
const x = (s: number) => left + (right.value-left)*s/duration
const y = (v: number) => bottom - (bottom-top)*(v-extent.value.min)/(extent.value.max-extent.value.min)
function path(frames: Frame[]) {
  return frames.map((f,i)=>(i?'L':'M')+x(f.time).toFixed(2)+' '+y(f[props.channel]).toFixed(2)).join(' ')
}
const trialPath = computed(()=>path(props.trial))
</script>
<template>
  <div ref="plot" class="wind-plot">
    <svg :viewBox="'0 0 '+width+' 133'" preserveAspectRatio="none" role="img"
      :aria-label="t(reference.sensors[channel].tr)+' · '+t('Senaryo ve normal işletme karşılaştırması')">
      <g v-for="tick in extent.ticks" :key="tick"><line class="grid" :x1="left" :x2="right" :y1="y(tick)" :y2="y(tick)"/>
        <text :x="left-8" :y="y(tick)+4" text-anchor="end">{{ number(tick,2) }}</text></g>
      <path class="shade" :d="trialPath+' L'+right+' '+bottom+' L'+left+' '+bottom+' Z'"/>
      <path class="trial" :d="trialPath"/><path class="baseline" :d="path(normal)"/>
      <line v-if="active" class="cursor" :x1="x(time)" :x2="x(time)" :y1="top" :y2="bottom"/>
      <text v-for="s in timeTicks" :key="s" :x="x(s)" y="126" :text-anchor="s===600 ? 'end' : s===0 ? 'start' : 'middle'">{{ timecode(s) }}</text>
    </svg>
  </div>
</template>
