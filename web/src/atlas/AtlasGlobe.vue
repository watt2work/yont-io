<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import maplibregl, { type Map as GlobeMap, type GeoJSONSource, type StyleSpecification } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { number } from '../api'
import type { Coordinates } from '../fleetMap'
import { riverCentre } from '../plants/hydro/valley'
import { hydroHall } from '../plants/hydro/exterior'
import { type ModelledShot, modelledModel, modelledSite } from './modelledSites'
import { t } from '../i18n'
import { language } from '../preferences'
import type { Layer } from './layers'
import { exteriorLayer } from './modelLayer'
import { previewCamera } from './preview'
import { nightBands, type Sun } from './solar'
import type { AtlasSite, sitePower } from './sites'

const props = defineProps<{sites:AtlasSite[]; selected?:string; target?:string; sun:Sun; layers:Layer[];
  readings:Record<string,ReturnType<typeof sitePower>>; mode:'pan'|'rotate'; filter:string; historical:boolean; preview:boolean; waterPlaying:boolean; arrival?:string; unit?:number}>()
const emit = defineEmits<{select:[id:string]; model:[id:string,state:'loading'|'ready'|'error']; keys:[keys:string[]]; ready:[value:boolean]; heading:[degrees:number]; error:[message:string]}>()
const surface=ref<HTMLDivElement>(), ready=ref(false), error=ref(''), revision=ref(0)
let map:GlobeMap | undefined, resize:ResizeObserver | undefined, flight=0, homeView=true
let pendingMoveEnd:(()=>void) | undefined
let keyFrame=0, previous=0
const pressed=new Set<string>()
const reduced=matchMedia('(prefers-reduced-motion: reduce)')
const models=exteriorLayer(()=>props.sites,()=>props.sun,()=>props.layers,()=>props.historical?'history':props.waterPlaying?'live':'paused',(id,state)=>{
  emit('model',id,state)
  if (props.preview && id === props.target && state === 'ready' && targetSite.value?.model === 'package') framePreview()
})
const cameraState=ref({zoom:0,bearing:0,pitch:0})
watch(error, message => emit('error', message), { immediate: true })
function redraw() {
  if (!map) return
  revision.value++
  const bearing=map.getBearing()
  if (bearing!==cameraState.value.bearing) emit('heading',bearing)
  cameraState.value={zoom:map.getZoom(),bearing,pitch:map.getPitch()}
}
function interrupt() {
  flight++
  if (pendingMoveEnd) {map?.off('moveend',pendingMoveEnd);pendingMoveEnd=undefined}
  map?.stop()
}
function focus() { map?.getCanvas().focus({preventScroll:true}) }
function home(animate=true) {
  if (!map || !surface.value) return
  interrupt()
  homeView=true
  const points=props.sites.flatMap(s=>s.point ? [s.point] : [])
  let x=0,y=0,z=0
  for (const [lon,lat] of points) {
    const a=lon*Math.PI/180,b=lat*Math.PI/180
    x+=Math.cos(b)*Math.cos(a);y+=Math.cos(b)*Math.sin(a);z+=Math.sin(b)
  }
  const centre:Coordinates=points.length && Math.hypot(x,y,z)>.01 ?
    [Math.atan2(y,x)*180/Math.PI,Math.atan2(z,Math.hypot(x,y))*180/Math.PI] : [20,25]
  const diameter=Math.min(surface.value.clientWidth*.91,surface.value.clientHeight*.97)
  const zoom=Math.log2(Math.max(180,diameter)*Math.PI/512)
  map.flyTo({center:centre,zoom:Math.min(2.9,zoom),pitch:0,bearing:0,duration:animate && !reduced.matches ? 1300 : 0})
}
function flyTo(id:string,animate=true) {
  const site=props.sites.find(s=>s.id===id)
  if (!map || !ready.value || !site?.point) return
  interrupt()
  const ticket=flight, centre=site.point, gl=map
  homeView=false
  const zoom=(site.thermal || site.technology==='hydro') && site.model==='illustrative'
    ? 16.65 + Math.min(1.35, Math.max(0, Math.log2(gl.getContainer().clientWidth / 400))) : 16.65
  const yard = site.model==='illustrative' && site.technology==='storage'
    ? previewCamera(site, gl.getContainer().clientWidth, gl.getContainer().clientHeight) : undefined
  const go=(shot?:ModelledShot)=>{
    if (ticket!==flight) return
    const destination=shot ? {center:offset(centre,shot.at[0],shot.at[1]),zoom:shot.zoom,pitch:shot.pitch,bearing:shot.bearing} : yard ?? {center:centre,zoom,pitch:56,bearing:-26}
    if (!animate || reduced.matches) {gl.jumpTo(destination);return}
    const land=()=>{
      pendingMoveEnd=undefined
      if (ticket===flight) gl.easeTo({...destination,duration:1550})
    }
    pendingMoveEnd=land
    gl.once('moveend',land)
    gl.flyTo({center:centre,zoom:10,pitch:15,bearing:0,duration:1650,curve:1.65})
  }
  // A modelled site lands on its whole-site view; a unit link (Plants → Atlas) may name another (?view=): the
  // dam's powerhouse, the unit's turbine…
  const model=modelledModel(site.exterior)
  if (model) void model.then(m=>go(m.shot(props.arrival,props.unit ?? 1,gl.getContainer().clientHeight)),()=>go())
  else go()
}
function goHome() { home();focus() }
function zoomBy(step:number) {
  if (!map) return
  interrupt();homeView=false
  map.zoomTo(map.getZoom()+step,{duration:reduced.matches ? 0 : 240});focus()
}
function north() {interrupt();map?.rotateTo(0,{duration:reduced.matches ? 0 : 350});focus()}
function offset([lon,lat]:Coordinates,east:number,south:number):Coordinates {
  return [lon+east/(111320*Math.cos(lat*Math.PI/180)),lat-south/111320]
}
/** An inspection view of the chosen site (Atlas's picker): a modelled site's shot, else the generic dam's. */
function inspect(view:string,unit=1){
  const site=props.sites.find(s=>s.id===props.selected)
  if(!map||!site?.point)return
  const model=modelledModel(site.exterior)
  if(model){
    interrupt();homeView=false
    const ticket=flight, point=site.point, ease=modelledSite(site.exterior)?.ease ?? 620
    void model.then(m=>{
      if(ticket!==flight||!map)return
      const shot=m.shot(view,unit,map.getContainer().clientHeight)
      map.easeTo({center:offset(point,shot.at[0],shot.at[1]),zoom:shot.zoom,pitch:shot.pitch,bearing:shot.bearing,duration:reduced.matches?0:ease})
    },()=>{})
    return
  }
  if(site.technology!=='hydro'||site.model!=='illustrative')return
  if(view==='site'){flyTo(site.id);return}
  const spill=view==='spillway',x=spill?riverCentre(-43)-9:hydroHall.x,z=spill?-30:hydroHall.z
  const angle=site.bearing*Math.PI/180,east=x*Math.cos(angle)-z*Math.sin(angle),south=x*Math.sin(angle)+z*Math.cos(angle)
  const [lon,lat]=site.point
  const center:Coordinates=[lon+east/(111320*Math.cos(lat*Math.PI/180)),lat-south/111320]
  interrupt();homeView=false
  map.easeTo({center,zoom:spill?19.45:19.05,pitch:53,bearing:(spill?-27:-35)+site.bearing,duration:reduced.matches?0:620})
}
defineExpose({flyTo,home:goHome,zoomBy,north,focus,inspect})

const targetSite = computed(() => props.sites.find(site => site.id === props.target))
const targetPosition = computed(() => targetSite.value?.point ? JSON.stringify([targetSite.value.id, ...targetSite.value.point]) : '')
let openingTarget=props.preview ? undefined : props.target
let orbitTimer: number | undefined, orbitSeconds = 0
function framePreview() {
  if (!map || !surface.value || !targetSite.value) return
  const camera = previewCamera(targetSite.value, surface.value.clientWidth, surface.value.clientHeight, models.packageSpan(targetSite.value.id), 9 * Math.sin(orbitSeconds / 15))
  if (!camera) return
  homeView = false
  map.easeTo({ ...camera, duration: 0 })
}
function syncOrbit() {
  window.clearInterval(orbitTimer)
  if (!props.preview || !ready.value || reduced.matches || document.hidden || error.value) return
  let previousTick = performance.now()
  orbitTimer = window.setInterval(() => {
    const now = performance.now()
    orbitSeconds += Math.min(0.3, (now - previousTick) / 1000)
    previousTick = now
    framePreview()
  }, 80)
}
watch([targetPosition, () => props.preview], ([target, preview], [priorTarget, wasPreview]) => {
  if (preview) {
    interrupt()
    orbitSeconds = 0
    framePreview()
  } else if (target !== priorTarget || !wasPreview || homeView) {
    syncCamera()
  }
  syncOrbit()
})
const geography=computed(()=>JSON.stringify(props.sites.map(s=>[s.id,s.point,s.model,s.modelFile,s.bearing,s.technology,s.thermal,s.solarStorage,s.site.equipmentIds])))
watch(geography,()=>{models.sync();if (ready.value && homeView && !targetPosition.value) home(false);redraw()})
watch(()=>[props.layers,props.historical,props.waterPlaying],()=>map?.triggerRepaint(),{deep:true})
watch(()=>props.sun, sun=>{
  if (!map || !ready.value) return
  ;(map.getSource('night') as GeoJSONSource).setData(nightBands(sun))
  map.triggerRepaint()
})
function dragMode() {
  if (!map) return
  if (props.mode==='rotate') map.dragPan.disable()
  else map.dragPan.enable()
}
watch(()=>props.mode,()=>{dragMode();focus()})
watch(language,()=>map?.getCanvas().setAttribute('aria-label',t('Atlas küresi')))

let rotation:{id:number;x:number;y:number;bearing:number;pitch:number} | undefined
function pointerDown(e:PointerEvent) {
  interrupt();homeView=false
  if (!e.isPrimary) {rotation=undefined;return}
  if (props.mode!=='rotate' || e.button!==0 || !map) return
  rotation={id:e.pointerId,x:e.clientX,y:e.clientY,bearing:map.getBearing(),pitch:map.getPitch()}
  map.getCanvas().setPointerCapture(e.pointerId)
}
function pointerMove(e:PointerEvent) {
  if (rotation && e.pointerId===rotation.id) map?.jumpTo({bearing:rotation.bearing+(e.clientX-rotation.x)*.5,
    pitch:Math.max(0,Math.min(75,rotation.pitch-(e.clientY-rotation.y)*.35))})
}
function pointerUp() { rotation=undefined }
function step(time:number) {
  if (!map || !pressed.size) {keyFrame=0;return}
  const dt=Math.min(.05,(time-previous)/1000)
  previous=time
  const axis=(a:string,b:string)=>Number(pressed.has(a))-Number(pressed.has(b))
  const dx=axis('d','a')*dt*370,dy=axis('s','w')*dt*370,dz=axis('x','e')*dt*1.8
  if (dx || dy) map.panBy([dx,dy],{duration:0})
  if (dz) map.setZoom(map.getZoom()+dz)
  keyFrame=requestAnimationFrame(step)
}
function keyDown(e:KeyboardEvent) {
  if (e.metaKey || e.ctrlKey || e.altKey) return
  const key=e.key.toLowerCase()
  if (key==='home') {e.preventDefault();goHome();return}
  if (!['w','a','s','d','e','x'].includes(key)) return
  e.preventDefault()
  if (pressed.has(key)) return
  interrupt();homeView=false;pressed.add(key);emit('keys',[...pressed])
  if (!keyFrame) {previous=performance.now()-16;keyFrame=requestAnimationFrame(step)}
}
function keyUp(e:KeyboardEvent) { if (pressed.delete(e.key.toLowerCase())) emit('keys',[...pressed]) }
function clearKeys() { pressed.clear();emit('keys',[]);cancelAnimationFrame(keyFrame);keyFrame=0 }
function syncCamera() {
  if (props.preview) framePreview()
  else if (props.target && targetPosition.value && ready.value) {
    flyTo(props.target,props.target!==openingTarget)
    openingTarget=undefined
  }
  else home(false)
}
function readyMap() {
  if (!map) return
  ready.value=true;emit('ready',true);map.addLayer(models.layer)
  dragMode();syncCamera();syncOrbit();redraw()
}
function contextLost() { error.value='3B grafik bağlantısı kesildi.';clearKeys();syncOrbit();emit('ready',false) }
function contextRestored() {error.value='';emit('ready',true);syncOrbit();map?.triggerRepaint()}
onMounted(()=>{
  if (!surface.value) return
  try {
    const style:StyleSpecification={version:8,projection:{type:'globe'},
      sky:{'sky-color':'#0b1725','horizon-color':'#91c5ce','fog-color':'#819b9c','sky-horizon-blend':.35,'horizon-fog-blend':.2,'atmosphere-blend':.68},
      sources:{
        land:{type:'geojson',data:'/maps/world.geojson'},
        relief:{type:'raster',tiles:[location.origin+'/maps/atlas-earth.webp'],tileSize:512,maxzoom:0},
        night:{type:'geojson',data:nightBands(props.sun),tolerance:.3}
      },layers:[
        {id:'sea',type:'background',paint:{'background-color':'#28536a'}},
        {id:'land',type:'fill',source:'land',paint:{'fill-color':'#617763'}},
        {id:'relief',type:'raster',source:'relief',paint:{'raster-saturation':-.22,'raster-brightness-min':.055,
          'raster-opacity':['interpolate',['linear'],['zoom'],5,1,10,.65,14,0],'raster-fade-duration':0}},
        {id:'borders',type:'line',source:'land',paint:{'line-color':'#bccab0','line-opacity':.3,'line-width':.65}},
        {id:'night',type:'fill',source:'night',paint:{'fill-color':'#07152b','fill-opacity':.19,'fill-antialias':false}},
      ]}
    map=new maplibregl.Map({container:surface.value,style,center:[30,32],zoom:1,minZoom:-1.5,maxZoom:20,maxPitch:75,
      renderWorldCopies:false,keyboard:false,attributionControl:false,canvasContextAttributes:{antialias:true}})
    const canvas=map.getCanvas()
    canvas.setAttribute('aria-label',t('Atlas küresi'));canvas.setAttribute('aria-keyshortcuts','W A S D E X Home')
    canvas.addEventListener('keydown',keyDown);canvas.addEventListener('keyup',keyUp);canvas.addEventListener('blur',clearKeys)
    canvas.addEventListener('pointerdown',pointerDown);canvas.addEventListener('pointermove',pointerMove)
    canvas.addEventListener('pointerup',pointerUp);canvas.addEventListener('pointercancel',pointerUp)
    canvas.addEventListener('wheel',manualMove,{passive:true,capture:true})
    map.on('move',redraw);map.on('load',readyMap)
    map.on('webglcontextlost',contextLost);map.on('webglcontextrestored',contextRestored)
    map.on('error',()=>{error.value='Bir Atlas katmanı yüklenemedi.'})
    resize=new ResizeObserver(()=>{
      map?.resize()
      if (props.preview) framePreview()
      else if (homeView && map && ready.value) home(false)
      redraw()
    })
    resize.observe(surface.value)
    if (props.preview) framePreview()
    else home(false)
    reduced.addEventListener('change',syncOrbit)
    document.addEventListener('visibilitychange',syncOrbit)
  } catch { error.value='3B küre için WebGL kullanılamıyor.' }
})
function manualMove() { if (pendingMoveEnd) interrupt();homeView=false }
onBeforeUnmount(()=>{
  clearInterval(orbitTimer)
  reduced.removeEventListener('change',syncOrbit)
  document.removeEventListener('visibilitychange',syncOrbit)
  interrupt();clearKeys();resize?.disconnect()
  const canvas=map?.getCanvas()
  canvas?.removeEventListener('wheel',manualMove,true)
  map?.remove();map=undefined
})

// Keep marker tips at the projected facility and spread adjacent callouts into
// free space. Occluded and off-screen features never appear through the globe.
const pins=computed(()=>{
  void revision.value
  if (!ready.value || !map || !surface.value) return []
  const width=surface.value.clientWidth,height=surface.value.clientHeight
  const labelWidth=width<550 ? 119 : 143, labelHeight=49
  const chosen=[...props.sites].sort((a,b)=>Number(b.id===props.selected)-Number(a.id===props.selected))
  const placed:{site:AtlasSite;x:number;y:number;left:number;top:number;width:number}[]=[]
  for (const site of chosen) {
    if (!site.point || map.transform.isLocationOccluded(maplibregl.LngLat.convert(site.point))) continue
    const {x,y}=map.project(site.point)
    if (x<0 || y<0 || x>width || y>height) continue
    // Reserve the middle of a landed scene for its exterior model.
    const gap=map.getZoom()>12 ? 67 : 16
    const clamp=(n:number,min:number,max:number)=>Math.max(min,Math.min(max,n))
    let candidate:{left:number;top:number}|undefined
    for (const row of [-1,0,-2,1,-3,2,-4,3]) {
      for (const dx of [gap,-gap-labelWidth]) {
        const left=clamp(x+dx,4,width-labelWidth-4),top=clamp(y+row*(labelHeight+4)-7,4,height-labelHeight-4)
        if (placed.every(p=>Math.abs(left-p.left)>=labelWidth+3 || Math.abs(top-p.top)>=labelHeight+3)) {
          candidate={left,top};break
        }
      }
      if(candidate) break
    }
    if (candidate) placed.push({site,x,y,...candidate,width:labelWidth})
  }
  return placed
})
</script>
<template>
  <div class="atlas-scene map-frame" :data-filter="filter" :data-mode="mode" :data-map-ready="ready"
    :data-zoom="cameraState.zoom.toFixed(3)" :data-pitch="cameraState.pitch.toFixed(1)" :data-bearing="cameraState.bearing.toFixed(1)">
    <div ref="surface" class="atlas-surface" :inert="preview" :aria-hidden="preview || undefined"/>
    <div v-if="!preview" class="atlas-overlay">
      <div v-for="pin in pins" :key="pin.site.id" class="atlas-pin-set" :class="{ selected:pin.site.id===selected }">
        <svg aria-hidden="true" class="atlas-leader"><line :x1="pin.x" :y1="pin.y" :x2="pin.left+pin.width/2" :y2="pin.top+24"/>
          <circle :cx="pin.x" :cy="pin.y" r="4"/></svg>
        <button type="button" class="atlas-pin" :data-site="pin.site.id" :aria-pressed="pin.site.id===selected"
          :style="{left:pin.left+'px',top:pin.top+'px',width:pin.width+'px'}" @click="emit('select',pin.site.id)">
          <strong>{{ pin.site.name }}</strong>
          <span>{{ number(readings[pin.site.id]?.generation) }} MW <small>{{ number(readings[pin.site.id]?.percent,0) }}%</small></span>
          <i class="atlas-meter" :role="readings[pin.site.id]?.percent==null ? 'img' : 'meter'" :aria-label="t('Kapasite kullanımı')"
            :aria-valuemin="0" :aria-valuemax="100" :aria-valuenow="readings[pin.site.id]?.percent==null ? undefined : Math.max(0,Math.min(100,readings[pin.site.id].percent!))"
            :aria-valuetext="number(readings[pin.site.id]?.generation)+' / '+number(pin.site.capacity)+' MW'"
            :title="t(historical ? 'Seçilen zamandaki üretim / kapasite' : 'Üretim / kapasite')+' · '+number(readings[pin.site.id]?.generation)+' / '+number(pin.site.capacity)+' MW'">
            <b v-if="readings[pin.site.id]?.percent != null" :style="{width:Math.max(0,Math.min(100,readings[pin.site.id].percent!))+'%'}"/></i>
        </button>
      </div>
    </div>
    <div v-if="error && !preview" class="atlas-map-error" role="status">{{ t(error) }} {{ t('Tesis listesinden devam edebilirsiniz.') }}</div>
  </div>
</template>
