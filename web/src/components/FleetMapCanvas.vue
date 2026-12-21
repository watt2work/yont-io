<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import maplibregl, { type Map as GLMap, type FilterSpecification, type StyleSpecification } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { LocateFixed, Minus, Plus } from 'lucide-vue-next'
import { language, theme } from '../preferences'
import { t } from '../i18n'
import { number } from '../api'
import { assetName } from '../navigation'
import { isOperating, isStorage, states, technologyColor, type Coordinates, type MapUnit, type UnitState } from '../fleetMap'

const props = defineProps<{ units: MapUnit[]; selected?: string; highlight: string; status: Record<string, UnitState>; colors: Record<string, string> }>()
const emit = defineEmits<{ select: [key: string]; hover: [site: string]; displayed: [] }>()
const surface = ref<HTMLDivElement>()
const ready = ref(false), failed = ref(false), tick = ref(0)
let map: GLMap | undefined, resize: ResizeObserver | undefined, frame = 0
const controller = new AbortController()
const turkey: [[number,number],[number,number]] = [[24.3,34.55],[46.0,43.55]]
let overview = true
function redraw() {
  if (!frame) frame = requestAnimationFrame(() => { frame = 0; tick.value++ })
}
function duration() { return matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 450 }
function fitTurkey(animate = true) {
  if (!map || !surface.value?.clientWidth || !surface.value.clientHeight) return
  overview = true
  const small = surface.value.clientWidth < 620
  map.fitBounds(turkey, { padding: small ? 15 : 42, duration: animate ? duration() : 0 })
}
function locate(position?: Coordinates) {
  if (!map || !position) return
  overview = false
  map.easeTo({ center: position, zoom: Math.max(6.4, Math.min(9,map.getZoom())), duration: duration() })
}
function zoom(by: number) {
  if (!map) return
  overview = false
  map.zoomTo(map.getZoom() + by,{ duration: duration() })
}
defineExpose({ locate, fitTurkey })
function paint() {
  const css = getComputedStyle(surface.value!)
  const color = (key: string) => css.getPropertyValue('--fleet-' + key).trim()
  return { sea: color('sea'), land: color('land'), tr: color('turkey'), line: color('border'), province: color('province'), coast: color('coast') }
}
function applyTheme() {
  if (!ready.value || !map) return
  const p = paint()
  map.setPaintProperty('water','background-color',p.sea)
  map.setPaintProperty('land','fill-color',p.land)
  map.setPaintProperty('turkey','fill-color',p.tr)
  map.setPaintProperty('borders','line-color',p.line)
  map.setPaintProperty('provinces','line-color',p.province)
  map.setPaintProperty('outline','line-color',p.coast)
}
watch(theme,applyTheme,{ flush: 'post' })
type Label = { code: string; en: string; tr: string; lon: number; lat: number; rank: number; sea?: boolean }
const countries = ref<Label[]>([])
const seas: Label[] = [
  {code:'black-sea',tr:'Karadeniz',en:'Black Sea',lon:34.8,lat:43.45,rank:1,sea:true},
  {code:'mediterranean',tr:'Akdeniz',en:'Mediterranean Sea',lon:31.8,lat:34.7,rank:1,sea:true},
  {code:'aegean',tr:'Ege Denizi',en:'Aegean Sea',lon:25.0,lat:38.7,rank:2,sea:true},
  {code:'marmara',tr:'Marmara Denizi',en:'Sea of Marmara',lon:28.2,lat:40.74,rank:4,sea:true},
]
const maxCapacity = computed(() => Math.max(1,...props.units.map(unit => unit.capacity ?? 0)))
const markers = computed(() => {
  void tick.value
  if (!map || !ready.value) return []
  const gl = map, size = gl.getContainer()
  const points = props.units.flatMap(unit => {
    if (!unit.coordinates) return []
    const { x,y } = gl.project(unit.coordinates)
    if (x < -90 || y < -90 || x > size.clientWidth + 90 || y > size.clientHeight + 90) return []
    const diameter = unit.capacity ? 46 * Math.sqrt(unit.capacity / maxCapacity.value) : 16
    return [{ unit, x, y, anchorX: x, anchorY: y, diameter }]
  })
  // Separate overlapping symbols in screen space. Leader lines keep their geographic anchors visible.
  const placed: typeof points = []
  for (const item of points) {
    const step = Math.max(16,item.diameter / 2 + 5)
    let attempt = 0
    while (placed.some(p => Math.hypot(p.x-item.x,p.y-item.y) < (Math.max(20,p.diameter)+Math.max(20,item.diameter))/2+4)) {
      const dist = step * Math.sqrt(++attempt), angle = attempt * 2.4
      item.x = item.anchorX + Math.cos(angle)*dist
      item.y = item.anchorY + Math.sin(angle)*dist
    }
    placed.push(item)
  }
  return placed
})
const connections = computed(() => markers.value.flatMap(battery => {
  const asset = battery.unit.asset.connected_to
  if (!asset) return []
  const parent = markers.value.find(p => p.unit.site === battery.unit.site && p.unit.asset.id === asset)
  return parent ? [{battery,parent}] : []
}))
const labels = computed(() => {
  void tick.value
  if (!map || !ready.value) return []
  const gl = map, size = gl.getContainer(), zoom = gl.getZoom()
  const output: {label: Label; value: string; x: number; y: number; width: number}[] = []
  const ordered = [...countries.value,...seas].sort((a,b) => (a.code === 'TUR' ? -1 : a.rank) - (b.code === 'TUR' ? -1 : b.rank))
  for (const label of ordered) {
    if (label.rank > zoom + 0.55 || (label.sea && zoom < 3)) continue
    const value = label[language.value], width = value.length * (label.code === 'TUR' ? 8 : 6) + 10
    const {x,y} = gl.project([label.lon,label.lat])
    if (x < width/2 || y < 10 || x > size.clientWidth-width/2 || y > size.clientHeight-10) continue
    if (output.some(p => Math.abs(p.y-y)<19 && Math.abs(p.x-x)<(p.width+width)/2)) continue
    if (markers.value.some(p => Math.abs(p.y-y) < 18 && Math.abs(p.x-x) < width/2+p.diameter/2)) continue
    output.push({label,value,x,y,width})
  }
  return output
})
onMounted(() => {
  if (!surface.value) return
  const p = paint()
  const tr: FilterSpecification = ['==',['get','code'],'TUR']
  const style: StyleSpecification = { version: 8,
    sources: { world: { type:'geojson',data:'/maps/fleet-world.geojson',tolerance:0.3 }, provinces:{ type:'geojson',data:'/maps/turkey-provinces.geojson',tolerance:0.3 } },
    layers:[
      {id:'water',type:'background',paint:{'background-color':p.sea}},
      {id:'land',type:'fill',source:'world',paint:{'fill-color':p.land}},
      {id:'turkey',type:'fill',source:'world',filter:tr,paint:{'fill-color':p.tr}},
      {id:'borders',type:'line',source:'world',paint:{'line-color':p.line,'line-width':0.8}},
      {id:'provinces',type:'line',source:'provinces',paint:{'line-color':p.province,'line-width':0.65,'line-opacity':['interpolate',['linear'],['zoom'],2,0,4,0.8,7,1]}},
      {id:'outline',type:'line',source:'world',filter:tr,paint:{'line-color':p.coast,'line-width':1.4}},
    ] }
  try {
    map = new maplibregl.Map({ container:surface.value,style,center:[35.2,39],zoom:4,
      renderWorldCopies:false,maxPitch:0,maxZoom:14,dragRotate:false,touchPitch:false,attributionControl:false })
    map.touchZoomRotate.disableRotation()
    map.on('load',() => { ready.value = true; applyTheme(); redraw(); emit('displayed') })
    map.on('error',() => { failed.value = true; emit('displayed') })
    map.on('move',redraw)
    map.on('movestart',event => { if (event.originalEvent) overview = false })
    fitTurkey(false)
    resize = new ResizeObserver(() => { map?.resize(); if (overview) fitTurkey(false); redraw() })
    resize.observe(surface.value)
    void fetch('/maps/fleet-labels.json',{signal:controller.signal}).then(r => r.ok ? r.json() : []).then(data => { countries.value = data }).catch(() => {})
  } catch { failed.value = true; emit('displayed') }
})
onBeforeUnmount(() => { controller.abort(); resize?.disconnect(); cancelAnimationFrame(frame); map?.remove(); map = undefined })
</script>

<template>
  <div class="fleet-canvas" ref="surface" :aria-label="t('Üretim üniteleri haritası')" :data-map-ready="ready" />
  <div class="fleet-overlay" aria-hidden="true">
    <span v-for="p in labels" :key="p.label.code" class="fleet-geo-label" :class="{ sea:p.label.sea, turkey:p.label.code === 'TUR' }" :style="{left:p.x+'px',top:p.y+'px'}">{{ p.value }}</span>
    <svg class="fleet-leaders"><line v-for="c in connections" :key="c.battery.unit.key" class="fleet-battery-link" :x1="c.parent.x" :y1="c.parent.y" :x2="c.battery.x" :y2="c.battery.y"/><line v-for="p in markers.filter(m => m.x !== m.anchorX)" :key="p.unit.key" :x1="p.anchorX" :y1="p.anchorY" :x2="p.x" :y2="p.y"/></svg>
  </div>
  <div class="fleet-pins" :aria-label="t('Üretim üniteleri')">
    <button v-for="p in markers" :key="p.unit.key" type="button" class="fleet-pin" :class="{ dimmed:highlight && highlight !== p.unit.site, highlighted:highlight === p.unit.site }"
      :style="{left:p.x+'px',top:p.y+'px','--diameter':p.diameter+'px','--tech':technologyColor(p.unit.technology,colors)}"
      :data-site="p.unit.site" :data-unit="p.unit.asset.id" :data-state="status[p.unit.key]" :aria-pressed="selected === p.unit.key"
      :aria-label="[p.unit.siteName,assetName(p.unit.asset),number(p.unit.capacity)+' MW',t(states[status[p.unit.key]])].join(' · ')"
      @pointerenter="emit('hover',p.unit.site)" @pointerleave="emit('hover','')" @focus="emit('hover',p.unit.site)" @blur="emit('hover','')" @click="emit('select',p.unit.key)">
      <svg class="fleet-disc" viewBox="0 0 48 48" aria-hidden="true"><circle v-if="isOperating(status[p.unit.key])" cx="24" cy="24" r="19" fill="currentColor"/><circle cx="24" cy="24" r="22.3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-dasharray="3.4 2.6" vector-effect="non-scaling-stroke"/><path v-if="isStorage(p.unit) && status[p.unit.key] !== 'unknown'" class="battery-bolt" d="m26 11-12 15h9l-2 11 13-17h-10z"/></svg>
      <span class="fleet-pin-caption" aria-hidden="true">{{ p.unit.siteName }} · {{ assetName(p.unit.asset) }}</span>
      <b v-if="status[p.unit.key] === 'unknown'" aria-hidden="true">?</b>
    </button>
  </div>
  <p v-if="failed" class="fleet-map-error" role="status">{{ t('Temel harita yüklenemedi. Tesisleri listeden inceleyebilirsiniz.') }}</p>
  <div class="fleet-map-actions">
    <button type="button" :aria-label="t('Yakınlaştır')" :title="t('Yakınlaştır')" @click="zoom(1)"><Plus :size="17"/></button>
    <button type="button" :aria-label="t('Uzaklaştır')" :title="t('Uzaklaştır')" @click="zoom(-1)"><Minus :size="17"/></button>
    <button type="button" :aria-label="t('Türkiye’ye sığdır')" :title="t('Türkiye’ye sığdır')" @click="fitTurkey()"><LocateFixed :size="17"/></button>
  </div>
  <small class="fleet-attribution">Natural Earth</small>
</template>
