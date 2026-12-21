<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { MapPin } from 'lucide-vue-next'
import { t } from '../i18n'
import { sites, type SiteId, type Scenario } from './caseSites'

const props = defineProps<{ scenario: Scenario }>()
const emit = defineEmits<{ select: [site: SiteId] }>()
const pins: SiteId[] = props.scenario === 'basin' ? ['upstream', 'basin'] : [props.scenario]
const failed = ref(false)
const canvas = ref<HTMLCanvasElement>()
const abort = new AbortController()
type Line = [number, number][]
type Land = { properties: {code:string}, geometry: { type: 'Polygon', coordinates:Line[] } | { type: 'MultiPolygon', coordinates:Line[][] } }
const x = (lon:number) => (lon - 23) * 40
const y = (lat:number) => (44.5 - lat) * 51
onMounted(async () => {
  try {
    const [world, boundaries] = await Promise.all(['fleet-world','turkey-provinces'].map(async id => {
      const response = await fetch('/maps/' + id + '.geojson', { signal: abort.signal })
      return response.json()
    }))
    const ctx = canvas.value?.getContext('2d')
    if (!ctx) return
    ctx.scale(2,2)
    function trace(line:Line) {
      line.forEach(([lon,lat],i) => {
        if (i === 0) ctx?.moveTo(x(lon),y(lat))
        else ctx?.lineTo(x(lon),y(lat))
      })
    }
    for (const {properties,geometry} of world.features as Land[]) {
      const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
      for (const polygon of polygons) {
        if (!polygon[0].some(([lon,lat]) => lon>22 && lon<49 && lat>32 && lat<46)) continue
        ctx.beginPath()
        polygon.forEach(trace)
        ctx.fillStyle = properties.code==='TUR' ? '#315a78' : '#1d3447'
        ctx.strokeStyle = properties.code==='TUR' ? '#83b6da' : '#425c72'
        ctx.fill('evenodd')
        ctx.stroke()
      }
    }
    ctx.beginPath()
    for (const lines of boundaries.geometries) {
      if (lines.type === 'LineString') trace(lines.coordinates)
      else lines.coordinates.forEach(trace)
    }
    ctx.strokeStyle = '#6085a0'
    ctx.lineWidth = .8
    ctx.stroke()
  } catch { if (!abort.signal.aborted) failed.value = true }
})
onBeforeUnmount(() => abort.abort())
</script>
<template>
  <div class="site-map">
    <div class="geo">
      <canvas ref="canvas" width="2000" height="1040" aria-hidden="true"/>
      <span class="sea">{{ t('Karadeniz') }}</span>
      <span class="sea south">{{ t('Akdeniz') }}</span>
      <div v-for="id in pins" :key="id" class="anchor" :class="id"
        :style="{left:x(sites[id].lon)/10+'%', top:y(sites[id].lat)/5.2+'%'}">
        <button type="button" @click="emit('select',id)"><MapPin :size="16" aria-hidden="true"/>{{ t(sites[id].name) }}</button>
      </div>
    </div>
    <small>{{ failed ? t('Harita yüklenemedi. Tesis düğmeleri kullanılabilir.') : t('Temsili konumlar') }} · Natural Earth</small>
  </div>
</template>
<style scoped>
.site-map { position:relative; background:#0d223a; color:#e4efff; display:grid; align-items:center; min-height:19rem }
.geo { position:relative; background-image:linear-gradient(#47749c26 1px,transparent 1px),linear-gradient(90deg,#47749c26 1px,transparent 1px);background-size:10% 20% }
canvas { width:100%; display:block }
.sea { position:absolute; top:7%; left:45%; color:#97bcdd; letter-spacing:.12em; font-size:clamp(.65rem,1vw,.9rem) }
.south { top:87%; left:26% }
.anchor { position:absolute; width:14px; height:14px; transform:translate(-50%,-50%); border-radius:50%; background:#ffcb57; border:2px solid #fff; box-shadow:0 0 0 7px #ffcb5738 }
.anchor::before { content:""; position:absolute; bottom:100%; left:50%; height:26px; border-left:1px solid #ffcb57 }
.anchor button { position:absolute; bottom:calc(100% + 26px); left:-1.3rem; display:flex; align-items:center; gap:.4rem; white-space:nowrap; color:white; background:#10243e; border-color:#8bbdf7 }
.anchor button:hover { background:#234b75 }
.upstream::before { top:100% }
.upstream button { top:calc(100% + 26px); right:-1rem; left:auto; bottom:auto }
small { position:absolute; left:.75rem; bottom:.65rem; font-size:.76rem; color:#b2ccea }
@media(max-width:520px){ .site-map{min-height:16rem}.anchor button{font-size:.8rem;padding:.45rem}.sea{left:12%}.south{left:57%} }
</style>
