<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { ArrowRight, Box, DraftingCompass, Expand, Minimize, Mountain, ScanSearch, Tags, Waves } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import { arrows, pins, waterways, type View } from './geometry'
import { reference, type Channel, type Values } from './model'
import { meanVelocity, type ScenarioClock } from './flowMotion'
import { parts, type MachinePart, type PartId } from './parts'
import { unitComponents } from './components'
import { auxiliaries, auxOfItem } from './auxiliaries'
import { plantInspectionPoints } from './francis'
import type { MachineContent } from '../twin/machine'
import type { SiteContent } from '../twin/site'
import landscape from './media/waterway.webp'
import closedSpillway from './media/spillway-closed.webp'
import machinery from './media/francis.webp'
import exterior from './media/exterior.webp'
import '../twin/twin.css'

const props = defineProps<{
  view: View; selected: Channel; values: Values; tags: Record<Channel, string>
  designFlow: number; animated: boolean; clock?:ScenarioClock; design?: string
}>()
const emit = defineEmits<{ select: [Channel]; view: [View]; part: [PartId] }>()
const SiteView = defineAsyncComponent(() => import('../twin/SiteView.vue'))
const MachineView = defineAsyncComponent(() => import('../twin/MachineView.vue'))
// The views are models; the drawings remain only for devices without WebGL.
const orbit = ref(true), orbitError = ref(false), exteriorError = ref(false)
const modelledExterior = computed(() => props.design === 'yesilirmak-dam' && !exteriorError.value)
const focusPart = ref<string | null>(null), machinePick = ref<string | null>(null), partsPick = ref<string | null>(null)
// The two 3D views link both ways with the part picked: "Kesitte yerinde gör" (Santral bileşenleri) opens the turbine
// section on it in place; "Bileşenlerde aç" (the section's card) opens it on its own. The scene is brought back to the
// top of the screen with its tabs (the wheel zooms the model, so the page could not be scrolled back over it).
const scene = ref<HTMLElement>()
watch(() => props.view, (v, was) => { if (was === 'unit') machinePick.value = null; if (was === 'equipment') partsPick.value = null })
function openParts(id: string) {
  const c = unitComponents[id], a = auxOfItem(id)
  if (!c && !a) return
  partsPick.value = id
  emit('part', c ? c.part : auxiliaries[a!].serves[0] ?? 'generator') // an auxiliary's item: its own card (HydroInspection)
}
function openMachine(part:MachinePart, pick?: string | null) {
  focusPart.value = part
  machinePick.value = pick ?? null
  orbitError.value = false
  orbit.value = true
  emit('view','unit')
  void nextTick(() => scene.value?.scrollIntoView({ block:'start', behavior:'smooth' }))
}
const machineWanted = computed(() => props.view==='unit')
const machineOpen = computed(() => machineWanted.value && orbit.value)
const showTags = ref(true)
const showFlow = ref(true)
// The turbine section: the shared machine view (twin/MachineView.vue) with the plant unit's content.
const unitContent = shallowRef<MachineContent>()
watch(machineWanted, on => { if (on && !unitContent.value) void import('./machine').then(m => { unitContent.value = m.hydroMachine({ designFlow: props.designFlow, showFlow: () => showFlow.value, clock: () => props.clock }) }) }, { immediate: true })
/** A focused machine part shows its own reading: the chosen sensor moves to it unless it already belongs there. */
function areaChosen(id: string) {
  if (id === 'all') { focusPart.value = null; return }
  focusPart.value = id
  if (Object.hasOwn(parts, id) && !parts[id as MachinePart].channels.includes(props.selected)) emit('select', plantInspectionPoints[id as MachinePart].channel)
}
// The waterway course and the exterior: the shared site view (twin/SiteView.vue) with the plant's content.
const courseContent = shallowRef<SiteContent>(), exteriorContent = shallowRef<SiteContent>()
watch(() => props.view, v => {
  if (v === 'waterway3d' && !courseContent.value) void import('./course').then(m => { courseContent.value = m.hydroCourse({ designFlow: props.designFlow, showFlow: () => showFlow.value, clock: () => props.clock }) })
  if (v === 'exterior' && modelledExterior.value && !exteriorContent.value) void import('./yesilirmak/site').then(m => { exteriorContent.value = m.yesilirmakSite })
}, { immediate: true })
const waterView=computed(()=>props.view==='waterway' || props.view==='waterway3d')
const courseError=ref(false)
watch(()=>props.view,v=>{if(v==='waterway3d' && courseError.value)emit('view','waterway')},{immediate:true})
function waterwayUnavailable(){
  courseError.value=true
  emit('view','waterway')
}
// Every 3D view can fill the screen; Santral bileşenleri has its own button on the part view.
const plate=ref<HTMLElement>(), full=ref(false)
const modelShown=computed(()=>props.view==='waterway3d' || (props.view==='exterior' && modelledExterior.value) || machineOpen.value)
function syncFull(){full.value=Boolean(plate.value && document.fullscreenElement===plate.value)}
function enlarge(){
  if(document.fullscreenElement) void document.exitFullscreen()
  else void plate.value?.requestFullscreen?.().catch(()=>undefined)
}
onMounted(()=>document.addEventListener('fullscreenchange',syncFull))
onBeforeUnmount(()=>document.removeEventListener('fullscreenchange',syncFull))
const visiblePins = computed(() => props.view === 'exterior' || props.view === 'equipment' || props.view==='waterway3d' ? [] : pins[props.view].filter(pin => !pin.selectedOnly || pin.channel === props.selected))
const routes = computed(() => {
  if (props.view === 'exterior' || props.view === 'equipment' || props.view === 'waterway3d') return []
  const list = [{ key: props.view, flow: props.values.turbine_flow, type: 'turbine' }]
  if (props.view === 'waterway') return [...list, { key: 'spill' as const, flow: props.values.spillway_flow, type: 'spill' }]
  return list
})
function flowStyle(value: number | null) {
  const fraction = Math.min(1.8, Math.max(0, (value ?? 0) / props.designFlow))
  return { '--flow-duration': (1.8 / (.22 + fraction)).toFixed(2) + 's', '--flow-width': 3.5 + 3.5 * fraction }
}
</script>
<template>
  <section ref="scene" class="twin-scene hy-scene" :aria-label="t('HES kesit görünümleri')">
    <header class="twin-scene-tools">
      <div class="twin-view-switch" role="group" :aria-label="t('Kesit görünümü')">
        <button type="button" :aria-pressed="waterView" @click="emit('view',courseError?'waterway':'waterway3d')"><Waves :size="16"/>{{ t('Su yolu') }}</button>
        <button type="button" :aria-pressed="view === 'unit'" @click="emit('view','unit')"><Box :size="15"/>{{ t('Türbin kesiti') }}</button>
        <button type="button" :aria-pressed="view === 'equipment'" @click="emit('view','equipment')"><ScanSearch :size="15"/>{{ t('Santral bileşenleri') }}</button>
        <button type="button" :aria-pressed="view === 'exterior'" @click="emit('view','exterior')"><Mountain :size="15"/>{{ t('Dış görünüm') }}</button>
      </div>
      <div v-if="waterView || view==='unit'" class="twin-layers" role="group" :aria-label="t('Sahne katmanları')">
        <button type="button" :aria-pressed="showTags" :aria-label="t('Sensör etiketleri')" :title="t('Sensör etiketleri')" @click="showTags=!showTags"><Tags :size="16"/></button>
        <button type="button" :aria-pressed="showFlow" :aria-label="t('Akış izleri')" :title="t('Akış izleri')" @click="showFlow=!showFlow"><ArrowRight :size="16"/></button>
      </div>
    </header>
    <slot v-if="view==='equipment'" name="equipment" :openMachine="openMachine" :pick="partsPick"/>
    <div v-else ref="plate" class="hy-plate" :data-view="view">
      <template v-if="view==='waterway3d'"><SiteView v-if="courseContent" key="waterway" class="hy-waterway-3d" :content="courseContent" :values="values" :motion="animated" :selected="selected" :tags="tags" :show-tags="showTags" @select="emit('select',$event as Channel)" @failure="waterwayUnavailable"/></template>
      <template v-else-if="view==='exterior' && modelledExterior"><SiteView v-if="exteriorContent" key="exterior" class="hy-exterior" :content="exteriorContent" :values="values" shot="site" @failure="exteriorError=true"/></template>
      <MachineView v-else-if="machineOpen && unitContent" key="machine" :content="unitContent" :values="values" :motion="animated" :focus="focusPart" :pick="machinePick" :open="p => !!unitComponents[p.id] || !!auxOfItem(p.id)" :selected="selected" :tags="tags" :show-tags="showTags" @area="areaChosen" @pick="machinePick=$event" @open="p => openParts(p.id)" @failure="orbit=false;orbitError=true"/>
      <template v-else>
      <img class="hy-render" :src="view==='exterior' ? exterior : view==='waterway' ? landscape : machinery" :alt="t(view==='exterior' ? 'Baraj, su alma yapısı, santral binası ve mansabın dış görünümü' : view==='waterway' ? 'Rezervuardan türbine inen cebri boru, jeneratör, dolusavak ve mansap kesiti' : 'Francis türbininin ayar kanatları, çarkı, mili, jeneratörü ve emme borusu')" draggable="false"/>
      <img v-if="view==='waterway'" alt="" class="hy-spill-plate" :src="closedSpillway" :style="{opacity:1-Math.min(1,(values.spillway_flow ?? 0)/(designFlow*.18))}" draggable="false"/>
      <svg v-if="showFlow && view!=='exterior'" class="hy-water" viewBox="0 0 1000 562" preserveAspectRatio="none" aria-hidden="true" :class="{moving:animated}">
        <g v-for="path in routes" :key="path.key" :class="['hy-stream',path.type]" :data-flow="path.flow === null ? 'unknown' : path.flow > 0 ? 'flowing' : 'closed'" :style="flowStyle(path.flow)">
          <path class="hy-flow-edge" :d="waterways[path.key]"/><path class="hy-flow-bed" :d="waterways[path.key]"/><path class="hy-tracers" :d="waterways[path.key]"/>
          <g class="hy-arrows"><path v-for="([x,y,a], index) in arrows[path.key]" :key="index" :transform="'translate('+x+' '+y+') rotate('+a+')'" d="m -5 -4 6 4 -6 4"/></g>
        </g>
      </svg>
      <template v-if="showTags && view!=='exterior'">
        <svg class="hy-leaders" viewBox="0 0 1000 562" preserveAspectRatio="none" aria-hidden="true">
          <g v-for="pin in visiblePins" :key="pin.channel" :class="{chosen:selected===pin.channel}">
            <line :x1="pin.anchor[0]*10" :y1="pin.anchor[1]*5.62" :x2="pin.label[0]*10" :y2="pin.label[1]*5.62"/>
            <circle :cx="pin.anchor[0]*10" :cy="pin.anchor[1]*5.62" r="3.4"/>
          </g>
        </svg>
        <button v-for="pin in visiblePins" :key="pin.channel" type="button" class="hy-pin" :data-sensor="pin.channel" :aria-pressed="selected===pin.channel"
          :aria-label="tags[pin.channel]+' · '+t(reference.sensors[pin.channel].tr)+' · '+number(values[pin.channel],reference.sensors[pin.channel].digits)+' '+reference.sensors[pin.channel].unit"
          :style="{left:pin.label[0]+'%',top:pin.label[1]+'%'}" @click="emit('select',pin.channel)">
          <code>{{ tags[pin.channel] }}</code><b>{{ number(values[pin.channel],reference.sensors[pin.channel].digits) }} <small>{{ reference.sensors[pin.channel].unit }}</small></b>
        </button>
      </template>
      </template>
      <button v-if="modelShown" class="hy-enlarge" type="button" :aria-label="t(full ? 'Tam ekrandan çık' : '3B görünümü tam ekran yap')" :title="t(full ? 'Tam ekrandan çık' : 'Tam ekran')" @click="enlarge"><component :is="full ? Minimize : Expand" :size="16"/></button>
    </div>
    <p v-if="courseError && view==='waterway'" class="twin-fallback" role="status">{{ t('3B su yolu bu cihazda açılamadı. Su yolu kesiti ve sensörler gösteriliyor.') }}</p>
    <p v-if="orbitError && view==='unit'" class="twin-fallback" role="status">{{ t('3B görünüm bu cihazda açılamadı. Türbin kesiti ve sensörler kullanılabilir.') }}</p>
    <dl v-if="view==='waterway3d'" class="hy-hydraulics">
      <div><dt>{{ t('Memba seviyesi') }}</dt><dd>{{ number(values.headwater_level,2) }} m</dd></div>
      <div><dt>{{ t('Boru ortalama hızı') }}</dt><dd data-water-speed>{{ number(meanVelocity(values.turbine_flow),2) }} m/s</dd></div>
      <div><dt>{{ t('Çarkın görsel hızı') }}</dt><dd>{{ number(values.turbine_flow===null?null:100*values.turbine_flow/designFlow,1) }} %</dd></div>
      <div><dt>{{ t('Mansap seviyesi') }}</dt><dd>{{ number(values.tailwater_level,2) }} m</dd></div>
    </dl>
    <footer v-if="view!=='equipment'" class="twin-legend"><span v-if="view!=='exterior'"><i/>{{ t('Türbin hattı') }}</span><span v-if="waterView"><i class="spill"/> {{ t('Dolusavak') }}</span><small><DraftingCompass :size="13"/>{{ t(view==='exterior' ? modelledExterior ? 'Yeşilırmak HES saha modeli · arazi ve su Atlas ile aynı' : 'Temsili dış ortam modeli' : view==='waterway3d' || machineOpen ? 'Temsili 3B model' : 'Temsili kesit') }}</small></footer>
  </section>
</template>
<style scoped>
.hy-plate {position:relative;aspect-ratio:16/9;isolation:isolate;overflow:hidden;background:#18323c}
.hy-plate:fullscreen {aspect-ratio:auto;min-height:100dvh}
.hy-enlarge {position:absolute;top:8px;right:8px;z-index:3;display:flex;padding:6px;min-height:0;color:#f1f8fa;background:#09252cdb;border:1px solid #91b7ba77;border-radius:4px}
.hy-plate :deep(.twin-machine-tools) {right:46px}
.hy-hydraulics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));margin:0;border-block:1px solid var(--line);font-variant-numeric:tabular-nums}
.hy-hydraulics div{padding:8px 12px}.hy-hydraulics div+div{border-left:1px solid var(--line)}.hy-hydraulics dt{color:var(--dim);font-size:var(--text-xs)}.hy-hydraulics dd{margin:2px 0 0;font:630 var(--text-md) var(--heading-font)}
@media(max-width:620px){.hy-plate[data-view=waterway3d]{aspect-ratio:1.36}.hy-hydraulics div{padding:5px}.hy-hydraulics dt{font-size:var(--text-2xs)}.hy-hydraulics dd{font-size:var(--text-sm)}}
.hy-render,.hy-water,.hy-leaders {position:absolute;inset:0;width:100%;height:100%;pointer-events:none}.hy-render{object-fit:fill}
.hy-spill-plate{position:absolute;right:0;top:26.14%;width:20.81%;height:52.29%;pointer-events:none;mask-image:linear-gradient(90deg,transparent,#000 7%);clip-path:polygon(0 0,100% 0,100% 100%,40% 97%,17% 79%,0 62%)}
.hy-stream {--stream:#45eed9;--spark:#ecfff7;fill:none;stroke-linecap:round;stroke-linejoin:round}
.hy-stream.spill {--stream:#76bdff;--spark:#ecf8ff}
.hy-flow-edge {stroke:#073c50;stroke-width:calc(var(--flow-width) + 4px);opacity:.65}
.hy-flow-bed {stroke:var(--stream);stroke-width:var(--flow-width);opacity:.85}
.hy-tracers {stroke:var(--spark);stroke-width:2.4;stroke-dasharray:12 36;stroke-dashoffset:0}
.moving [data-flow=flowing] .hy-tracers {animation:hy-travel var(--flow-duration) linear infinite}
.hy-arrows {stroke:var(--spark);stroke-width:2.8;filter:drop-shadow(0 1px 2px #073c50)}
.hy-stream[data-flow=closed] {display:none}
.hy-stream[data-flow=unknown] .hy-flow-edge,.hy-stream[data-flow=unknown] .hy-tracers,.hy-stream[data-flow=unknown] .hy-arrows {display:none}
.hy-stream[data-flow=unknown] .hy-flow-bed {stroke:#d4eaee;stroke-width:2;stroke-dasharray:3 8;opacity:.7}
@keyframes hy-travel {to{stroke-dashoffset:-48}}
.hy-leaders g {stroke:#edfff9;filter:drop-shadow(0 1px 2px #0b1f25)}.hy-leaders line {stroke-width:1.3;vector-effect:non-scaling-stroke}
.hy-leaders circle {fill:#132c35;stroke-width:1.9;vector-effect:non-scaling-stroke}.hy-leaders .chosen {stroke:#68ffe8}.hy-leaders .chosen circle {fill:#0c847b}
.hy-pin,.hy-pin:hover:not(:disabled) {position:absolute;transform:translate(-50%,-50%);display:grid;gap:1px;justify-items:start;padding:4px 8px;min-height:34px;background:rgba(8,28,37,.94);color:#f0fffa;border:1px solid #b2d6d3;border-radius:5px;box-shadow:0 2px 7px #07182066;white-space:nowrap;line-height:1.1;text-align:left}
.hy-pin[aria-pressed=true] {background:#103e43;border-color:#67ffe8;box-shadow:0 0 0 1px #67ffe8,0 3px 8px #05171c99}
.hy-pin code {color:#b3dfd9;font-size:var(--text-2xs);font-weight:700;letter-spacing:.055em}.hy-pin b{font:680 var(--text-sm) var(--body-font)}.hy-pin small{font-size:.75em;font-weight:500}
@media(prefers-reduced-motion:reduce){.moving [data-flow=flowing] .hy-tracers{animation:none}}
@media(max-width:620px){.hy-pin,.hy-pin:hover:not(:disabled){padding:3px 4px;min-height:25px}.hy-pin code{font-size:var(--text-sm)}.hy-pin b{font-size:var(--text-2xs)}}
</style>
