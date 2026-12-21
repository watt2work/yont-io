<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import { percent, type Sample, type SeriesKey } from './metrics'
const props=defineProps<{computer:string;samples:Sample[];end:number;minutes:number}>()
const keys:SeriesKey[]=['ram','graphics','util']
const lines=computed(()=>keys.map(key=>{
  const span=props.minutes*60000, start=props.end-span
  let last=0, path=''
  const points:{x:number;y:number}[]=[]
  for(const sample of props.samples){
    const ms=Date.parse(sample.at), value=percent(sample,key)
    if(value==null || ms<start){last=0;continue}
    const x=2+296*(ms-start)/span, y=59-56*Math.max(0,Math.min(100,value))/100
    path+=(last && ms-last<=Math.max(15000,props.minutes*2200) ? 'L' : 'M')+x.toFixed(2)+' '+y.toFixed(2)+' '
    points.push({x,y});last=ms
  }
  return {key,path,points}
}))
</script>
<template>
  <figure class="chart">
    <svg viewBox="0 0 300 62" preserveAspectRatio="none" role="img" :aria-label="computer+' · '+t('Zaman içinde RAM, GPU belleği ve GPU yükü yüzdeleri')">
      <path d="M0 3H300 M0 31H300 M0 59H300" class="grid"/>
      <g v-for="line in lines" :key="line.key" :class="line.key">
        <path :d="line.path" class="trace" />
        <circle v-for="pt in line.points" :key="pt.x" :cx="pt.x" :cy="pt.y" r="1.2" />
      </g>
    </svg>
    <figcaption><span>−{{ minutes }} {{ t('dk') }}</span><span>0–100%</span><span>{{ t('Şimdi') }}</span></figcaption>
  </figure>
</template>
<style scoped>
.chart{margin:.65rem 0 .2rem}.chart svg{display:block;width:100%;height:3.9rem;overflow:hidden}
.grid{fill:none;stroke:var(--line);stroke-width:1}.trace{fill:none;stroke:currentColor;stroke-width:2;vector-effect:non-scaling-stroke}
.ram{color:var(--accent)}.graphics{color:var(--amber)}.graphics .trace{stroke-dasharray:6 3}.util{color:var(--series-green)}.util .trace{stroke-dasharray:1 3}
circle{fill:currentColor}figcaption{display:flex;justify-content:space-between;color:var(--dim);font-size:.72rem}
</style>
