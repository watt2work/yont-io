<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { Box, Cog, DraftingCompass, Expand, Feather, Hand, Layers3, Minimize, Mountain, ScanSearch, Tags } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import { reference, type Signal } from './simulation'
import { LAYER_NOTES, bladeSections, planform, profileAt, sectionFor, type BladeLayers, type BladeSectionId } from './bladeProfile'
import { stageOptions, stageLabels, type StageId } from './gearing'
import { assemblies, assemblyFor, type AssemblyId } from './assemblies'
import field from './media/ridgeline.webp'
import cutaway from './media/drivetrain.webp'
import assemblyImage from './media/drivetrain-assemblies.webp'
import '../twin/twin.css'
import TwinShotSelect from '../twin/TwinShotSelect.vue'
import type { MachineContent } from '../twin/machine'
import type { SiteContent } from '../twin/site'
import { AREAS, ASSEMBLY } from './ege/scope'
import { windAuxOf } from './ege/auxiliaries'

const WindOrbit = defineAsyncComponent(() => import('./WindOrbit.vue'))
const SiteView = defineAsyncComponent(() => import('../twin/SiteView.vue'))
const EgeDrivetrain = defineAsyncComponent(() => import('./ege/EgeDrivetrain.vue'))
const MachineView = defineAsyncComponent(() => import('../twin/MachineView.vue'))
const egeNacelle = () => import('./ege/machine').then(m => m.egeNacelle)
type View = 'field' | 'cutaway' | 'orbit' | 'assembly' | 'components'
type Marker = { id: Signal; point: [number,number]; label: [number,number] }
const props = defineProps<{ values: Record<Signal, number | null>; selected: Signal;
  simulated: boolean; motion: boolean; angle: number | null;
  model?: boolean; unit?: number }>()
const emit = defineEmits<{ select: [id: Signal]; part: [id: string]; pick: [id: string]; depth:[stage:StageId|null]; section:[id:BladeSectionId|null]; exit3d:[]; unit:[n:number] }>()
// Full screen for the 3D plate (as the HES scene's).
const plate = ref<HTMLDivElement>(), full = ref(false)
function enlarge() {
  if (document.fullscreenElement) void document.exitFullscreen()
  else void plate.value?.requestFullscreen?.().catch(() => undefined)
}
function onFullscreen() { full.value = !!plate.value && document.fullscreenElement === plate.value }
onMounted(() => document.addEventListener('fullscreenchange', onFullscreen))
onBeforeUnmount(() => document.removeEventListener('fullscreenchange', onFullscreen))
const view = ref<View>('field'), show = ref(true), unavailable = ref(false)
const inside = ref(false), focusPart=ref<AssemblyId|null>(null), isolated=ref(false), handAngle=ref<number|null>(null)
const gearStage=ref<StageId|null>(null), gearPoints=ref<([number,number]|null)[]>([])
const gearMode=computed(()=>stageOptions.find(stage=>stage.id===gearStage.value))
const bladeSection=ref<BladeSectionId|null>(null), layers=ref<BladeLayers>('open'), applyPitch=ref(false)
const blade=planform()
const layerSteps:{id:BladeLayers;name:string}[]=[{id:'closed',name:'Kabuk kapalı'},{id:'open',name:'Üst kabuk açık'},{id:'core',name:'Yalnız iç yapı'}]
const bladeMode=computed(()=>sectionFor(bladeSection.value))
const profile=computed(()=>bladeMode.value ? profileAt(bladeMode.value.span) : null)
// The section's layers, numbered on the model where they show and named in the legend under it, each in its own colour.
// A layer of the shell is not there with the structure alone: its number leaves the model, its line in the legend dims.
const bladeLayers=computed(()=>bladeMode.value?.labels.map((name,i)=>({name,n:i+1,colour:bladeMode.value!.colours[i],note:LAYER_NOTES[name],point:gearPoints.value[i],gone:layers.value==='core' && bladeMode.value!.hull[i]})) ?? [])
const guideLabels:[[number,number],[number,number],[number,number]]=[[18,27],[78,24],[76,75]]
const machineLabels=computed(()=>gearStage.value ? stageLabels(gearStage.value).flatMap((item,i)=>{
  const point=gearPoints.value[i]
  return point ? [{...item,point,label:guideLabels[i]}] : []
}) : [])
const orbit=ref<{openInternal:()=>void;openExternal:()=>void}>()
const focused=computed(()=>assemblies.find(part=>part.id===focusPart.value))
const projections = ref<Partial<Record<Signal, [number,number]>>>({})
// Ege RES: the plant's own 3D scenes (plants pipeline) replace the field, cut-away and assembly pictures.
const modelFailed = ref(false), modelPoints = ref<Record<string,[number,number]>>({})
const usingModel = computed(() => !!props.model && !modelFailed.value && view.value !== 'orbit')
function placed(markers: Marker[]) {
  return markers.flatMap(marker => { const point = modelPoints.value[marker.id]; return point ? [{ ...marker, point }] : [] })
}
// HES order: the whole plant with its sensors, the machine cut open, the plant's components; wind's own views follow.
const allViews = [{ id:'field', name:'Saha görünümü', icon:Mountain }, { id:'cutaway', name:'Nasel kesiti', icon:Layers3 },
  { id:'components', name:'Santral bileşenleri', icon:ScanSearch }, { id:'assembly', name:'Bileşen açılımı', icon:Cog },
  { id:'orbit', name:'3B türbin', icon:Box }] as const
// A modelled plant's site view already is its real 3D turbine: the reference turbine stays for the blade section only.
const views = computed(() => allViews.filter(item => !(props.model && item.id==='orbit')))
// Ege RES site view: the chosen unit, or one of the ridge's own viewpoints; another unit opens that unit's twin.
const siteView = ref('turbine'), sectionFocus = ref<AssemblyId|null>(null), sectionPick = ref<string|null>(null)
// The drivetrain's chosen station and the section area it opens (brake and coupling has no assembly of its own).
const lineStation = ref<string|null>(null), sectionStation = ref<string|null>(null)
// The section and the components view link both ways with the part picked: the section's card opens it on its own
// ("Bileşenlerde aç", where it belongs to a component card); the components view opens the section on it ("Kesitte yerinde gör").
const assemblyOf = (group: string) => (Object.keys(ASSEMBLY) as AssemblyId[]).find(id => ASSEMBLY[id](group))
/** The component card a section part opens: its assembly, or its auxiliary system (./ege/auxiliaries.ts). */
const componentOf = (group: string) => assemblyOf(group) ?? windAuxOf(group)
function openParts(part: { id: string; group: string }) {
  const id = componentOf(part.group)
  if (!id) return
  setView('components'); emit('part', id); emit('pick', part.id)
}
function openSection(id: AssemblyId, pick: string | null) { setView('cutaway'); sectionStation.value = null; sectionFocus.value = id; sectionPick.value = pick }
/** An auxiliary system's "Kesitte yerinde gör": the section on its area (the systems or the electrical one), with the picked part. */
function openArea(area: string, pick: string | null) { setView('cutaway'); sectionStation.value = area; sectionPick.value = pick }
function inspectStation() {
  const area = AREAS.find(a => a.id === lineStation.value)
  if (!area || area.assembly) { open3D(area?.assembly ?? selectedAssembly.value.id); return }
  sectionStation.value = area.id; sectionPick.value = null; setView('cutaway')
}
// The nacelle section: the shared machine view (twin/MachineView.vue) with the nacelle's content, its area from the chosen assembly.
const nacelle = shallowRef<MachineContent>()
watch(() => !!props.model, on => { if (on && !nacelle.value) void egeNacelle().then(content => { nacelle.value = content as unknown as MachineContent }) }, { immediate: true })
// The site view: the shared site view (twin/SiteView.vue) with the ridge's content for this unit.
const ridge = shallowRef<SiteContent>()
watch(() => [!!props.model, props.unit] as const, ([on, unit]) => { if (on) void import('./ege/site').then(m => { ridge.value = m.egeSite(unit ?? 1) }) }, { immediate: true })
const sectionArea = computed(() => sectionStation.value ?? AREAS.find(a => a.assembly === sectionFocus.value)?.id ?? null)
const siteFocus = computed(() => siteView.value==='turbine' ? `wtg-${props.unit ?? 1}` : siteView.value)
const unitShots = [{ id:'nacelle', name:'Nasel ve göbek yakından' }, { id:'base', name:'Kule dibi' }]
// The site's viewpoints, as the HES exterior lists its own: the plant, the row, the switchyard, then this unit and the others.
const siteShots = computed(() => [{ id:'overview', name:t('Santralin tamamı') }, { id:'row', name:t('Türbin dizisi') }, { id:'substation', name:t('Şalt sahası ve trafo merkezi') }])
const siteGroups = computed(() => [
  { label:'WTG-'+(props.unit ?? 1), options:unitShots.map(shot => ({ id:shot.id, name:t(shot.name) })) },
  { label:t('Türbinler'), options:Array.from({ length:12 }, (_, i) => ({ id:'wtg-'+(i + 1), name:'WTG-'+(i + 1) })) },
])
function chooseSite(value: string) {
  const unit = /^wtg-(\d+)$/.exec(value)?.[1]
  if (!unit) { siteView.value = value; return }
  siteView.value = 'turbine'
  if (Number(unit) !== (props.unit ?? 1)) emit('unit', Number(unit))
}
const fieldMarkers: Marker[] = [
  { id:'wind_speed', point:[50.1,32.2], label:[73,18] },
  { id:'rotor_speed', point:[47.4,35.3], label:[23,28] },
  { id:'blade_pitch', point:[49.2,36.7], label:[75,58] },
  { id:'active_power', point:[49.7,86.5], label:[23,76] },
]
const cutawayMarkers: Marker[] = [
  { id:'bearing_vibration', point:[37.2,47], label:[19,77] },
  { id:'gearbox_oil_temperature', point:[53.7,56], label:[51,16] },
  { id:'generator_temperature', point:[79.1,36], label:[83,72] },
  { id:'yaw_error', point:[47.5,79], label:[53,90] },
]
const assemblyLocations: Record<string, Pick<Marker,'point'|'label'>> = {
  rotor: { point:[14,40], label:[12,19] }, bearing: { point:[33,35], label:[32,11] },
  gearbox: { point:[60,38], label:[60,8] }, generator: { point:[85,36], label:[85,12] },
  yaw: { point:[57,81], label:[46,89] },
}
const selectedAssembly = computed(() => assemblyFor(props.selected))
const assemblyMarkers = computed(() => assemblies.flatMap(part => {
  if (usingModel.value) return [] // the drivetrain view labels its own stations
  const point = assemblyLocations[part.id].point
  return point ? [{ ...assemblyLocations[part.id], point, id:part.channels[0], name:part.name, part:part.id }] : []
}))
const internalPins = [
  { group:'rotor', id:'rotor_speed', label:[13,32] },
  { group:'bearing', id:'bearing_vibration', label:[29,14] },
  { group:'gearbox', id:'gearbox_oil_pressure', label:[48,14] },
  { group:'generator', id:'generator_temperature', label:[82,19] },
  { group:'yaw', id:'yaw_error', label:[20,80] },
] as const
const pins = computed(() => {
  if (view.value === 'assembly' || bladeSection.value || (inside.value && gearStage.value)) return []
  if (view.value === 'cutaway') return usingModel.value ? [] : cutawayMarkers
  if (view.value === 'field') return usingModel.value ? placed(fieldMarkers) : fieldMarkers
  if (inside.value && focused.value) {
    const labels=[[20,21],[77,18],[21,72]]
    return focused.value.channels.flatMap((id,i)=>{
      const point=projections.value[id]
      return point ? [{id,point,label:labels[i] as [number,number]}] : []
    })
  }
  if (inside.value) return internalPins.flatMap(pin => {
    const id=selectedAssembly.value.id===pin.group && projections.value[props.selected] ? props.selected : pin.id
    const point=projections.value[id]
    return point ? [{id,point,label:pin.label}] : []
  })
  return fieldMarkers.flatMap(marker => {
    const point = projections.value[marker.id]
    return point ? [{ ...marker, point }] : []
  })
})
function focus(id: Signal) {
  if (view.value === 'assembly' || view.value === 'components') return
  if (view.value==='orbit') {
    if(bladeSection.value && id==='blade_pitch')return
    if(bladeSection.value) {bladeSection.value=null; gearPoints.value=[];emit('section',null)}
    if (id==='wind_speed' && inside.value) { orbit.value?.openExternal(); return }
    if (inside.value || !fieldMarkers.some(p=>p.id===id)) {
      const part=assemblyFor(id).id
      if(focusPart.value!==part)gearStage.value=null
      focusPart.value=part; if(!inside.value)orbit.value?.openInternal()
    }
    return
  }
  if (['main_bearing_temperature','gearbox_oil_pressure','generator_speed'].includes(id)) setView('assembly')
  else if (cutawayMarkers.some(p => p.id === id)) view.value = 'cutaway'
  else if (view.value === 'cutaway') view.value = 'field'
}
function openAssembly() { setView('assembly') }
function open3D(id:AssemblyId, stage?:StageId|null, section:BladeSectionId|null=null) {
  if(props.model && !modelFailed.value && !section) { sectionStation.value=null; sectionFocus.value=id; setView('cutaway'); return } // the plant's own nacelle section
  if(view.value!=='orbit')setView('orbit',true)
  if(bladeSection.value!==section)gearPoints.value=[]
  bladeSection.value=id==='rotor' ? section : null
  if(id!=='gearbox')gearStage.value=null
  else if(stage!==undefined){gearStage.value=stage;if(stage)isolated.value=true}
  focusPart.value=id
  if(!inside.value)orbit.value?.openInternal()
}
function chooseBlade(id:BladeSectionId) {
  open3D('rotor',null,id);emit('section',id)
}
function leaveBlade() {
  bladeSection.value=null;gearPoints.value=[];applyPitch.value=false
  emit('section',null)
}
function select3D(id:AssemblyId|null) {
  if(bladeSection.value)leaveBlade()
  if(id!==focusPart.value){gearStage.value=null;gearPoints.value=[]}
  focusPart.value=id
  if(id)emit('part',id)
  else isolated.value=false
}
function inspectPart(id:AssemblyId) {
  if(view.value==='components')return
  if(usingModel.value && view.value==='cutaway') { sectionStation.value=null; sectionFocus.value=id; return }
  if(view.value==='orbit')open3D(id,undefined,id==='rotor' ? bladeSection.value : null)
  else openAssembly()
}
function selectStage(id:StageId|null) {
  gearStage.value=id; gearPoints.value=[]
  if(id)isolated.value=true
  emit('depth',id)
}
function toggleInspection(on:boolean) {
  inside.value=on
  if(!on){bladeSection.value=null;applyPitch.value=false;focusPart.value=null;gearStage.value=null;isolated.value=false;handAngle.value=null;emit('exit3d')}
}
defineExpose({ focus, openAssembly, open3D, inspectPart, openSection, openArea })
function setView(value: View, open=false) {
  if (view.value===value) return
  if(view.value==='orbit' && value!=='orbit')emit('exit3d')
  unavailable.value = false
  bladeSection.value=null;layers.value='open';applyPitch.value=false
  gearStage.value=null;gearPoints.value=[]
  inside.value=open
  focusPart.value=null;isolated.value=false;handAngle.value=null
  projections.value = {}; modelPoints.value = {}
  sectionPick.value = null
  view.value = value
}
function fallback() { bladeSection.value=null;applyPitch.value=false;view.value = inside.value ? 'assembly' : 'field'; inside.value=false;focusPart.value=null;gearStage.value=null;gearPoints.value=[];unavailable.value=true }
</script>
<template>
  <section class="twin-scene wind-scene" :aria-label="t('Türbin incelemesi')">
    <header class="twin-scene-tools">
      <div class="twin-view-switch" role="group" :aria-label="t('Türbin görünümü')">
        <button v-for="item in views" :key="item.id" type="button" :aria-pressed="view===item.id && !bladeSection" @click="item.id==='orbit' && bladeSection ? leaveBlade() : setView(item.id)">
          <component :is="item.icon" :size="15"/>{{ t(item.name) }}
        </button>
        <button type="button" :aria-pressed="!!bladeSection" @click="chooseBlade(bladeSection || 'shoulder')"><Feather :size="15"/>{{ t('Kanat kesiti') }}</button>
      </div>
      <div v-if="view!=='components' && !(usingModel && view==='cutaway')" class="twin-layers" role="group" :aria-label="t('Sahne katmanları')">
        <button type="button" :aria-pressed="show" :aria-label="t(bladeSection ? 'Parça etiketleri' : 'Sensör etiketleri')" :title="t(bladeSection ? 'Parça etiketleri' : 'Sensör etiketleri')" @click="show=!show"><Tags :size="16"/></button>
      </div>
    </header>
    <slot v-if="view==='components'" name="equipment"/>
    <div v-else ref="plate" class="wind-viewport" :data-view="view">
      <button v-if="usingModel || view==='orbit'" class="twin-enlarge wind-enlarge" type="button" :aria-label="t(full ? 'Tam ekrandan çık' : '3B görünümü tam ekran yap')" :title="t(full ? 'Tam ekrandan çık' : 'Tam ekran')" @click="enlarge"><component :is="full ? Minimize : Expand" :size="16"/></button>
      <WindOrbit ref="orbit" v-if="view==='orbit'" :rpm="values.rotor_speed" :pitch="values.blade_pitch" :wind="values.wind_speed"
        :yaw="values.yaw_error" :motion="motion" :angle="angle" :start-open="inside" :focus-part="focusPart" :isolated="isolated" :gear-stage="gearStage" :blade-section="bladeSection" :layers="layers" :apply-pitch="applyPitch" @marks="gearPoints=$event" :hand-angle="handAngle" @pick="select3D" @inspection="toggleInspection" @project="projections=$event" @failure="fallback" />
      <template v-else-if="usingModel && view==='field'"><SiteView v-if="ridge" :key="unit ?? 1" class="ege-model" compact :content="ridge" :shot="siteView" :values="values" :motion="motion"
        @project="modelPoints=$event" @failure="modelFailed=true"/></template>
      <MachineView v-else-if="usingModel && view==='cutaway' && nacelle" key="cutaway" :content="nacelle" :focus="sectionArea" :pick="sectionPick" :open="p => !!componentOf(p.group)"
        @pick="sectionPick=$event" @open="openParts" :values="values" :motion="motion" @failure="modelFailed=true"/>
      <EgeDrivetrain v-else-if="usingModel && view==='assembly'" key="assembly" :assembly="selectedAssembly.id" :labels="show" :values="values" :motion="motion" @part="emit('part',$event)" @station="lineStation=$event" @inspect="inspectStation" @failure="modelFailed=true"/>
      <img v-else-if="view==='assembly'" :src="assemblyImage" :alt="t('Rotor göbeği, ana yatak, açık dişli kutusu ve jeneratör. Önde yönlendirme çemberi bulunur.')" />
      <img v-else :src="view==='field' ? field : cutaway" :alt="t(view==='field' ? 'Ege sırtlarında temsili bir rüzgâr santrali' : 'Rotor, ana yatak, dişli kutusu, jeneratör ve yaw yatağının nasel kesiti')" />
      <TwinShotSelect v-if="usingModel && view==='field'" :value="siteFocus" :label="t('Saha görünümü odağı')" :options="siteShots" :groups="siteGroups" @choose="chooseSite"/>
      <template v-if="show">
        <svg class="wind-leaders" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <line v-for="pin in view==='assembly' ? assemblyMarkers : []" :key="pin.part" :class="{ chosen:selectedAssembly.id===pin.part }"
            :x1="pin.point[0]" :y1="pin.point[1]" :x2="pin.label[0]" :y2="pin.label[1]" />
          <line v-for="tag in machineLabels" :key="tag.name" :x1="tag.point[0]" :y1="tag.point[1]" :x2="tag.label[0]" :y2="tag.label[1]"/>
          <polyline v-for="pin in pins" :key="pin.id" :class="{ chosen:selected===pin.id }"
            :points="[pin.point,[pin.label[0]+(pin.point[0]-pin.label[0])*.3,pin.label[1]],pin.label].map(p=>p.join(',')).join(' ')" />
        </svg>
        <template v-for="pin in view==='assembly' ? assemblyMarkers : []" :key="pin.part">
          <i aria-hidden="true" class="wind-dot" :class="{chosen:selectedAssembly.id===pin.part}" :style="{left:pin.point[0]+'%',top:pin.point[1]+'%'}"/>
          <button type="button" class="wind-pin wind-part-pin" :data-part="pin.part" :aria-pressed="selectedAssembly.id===pin.part"
            :style="{left:pin.label[0]+'%',top:pin.label[1]+'%'}" @click="emit('part',pin.part)">{{ t(pin.name) }}</button>
        </template>
        <template v-for="layer in bladeLayers" :key="layer.name">
          <span v-if="layer.point && !layer.gone" class="wind-layer-badge" aria-hidden="true" :style="{left:layer.point[0]+'%',top:layer.point[1]+'%','--layer':layer.colour}">{{ layer.n }}</span>
        </template>
        <template v-for="tag in machineLabels" :key="tag.name">
          <i aria-hidden="true" class="wind-dot" :style="{left:tag.point[0]+'%',top:tag.point[1]+'%'}"/>
          <span class="wind-gear-marker" :style="{left:tag.label[0]+'%',top:tag.label[1]+'%'}">{{ t(tag.name) }} <b>{{ tag.teeth }} {{ t('diş') }}</b></span>
        </template>
        <template v-for="pin in pins" :key="pin.id">
          <i aria-hidden="true" class="wind-dot" :class="{chosen:selected===pin.id}" :style="{left:pin.point[0]+'%',top:pin.point[1]+'%'}"/>
          <button type="button" class="wind-pin" :data-sensor="pin.id" :aria-pressed="selected===pin.id"
            :aria-label="reference.sensors[pin.id].tag+' · '+t(reference.sensors[pin.id].tr)"
            :style="{left:pin.label[0]+'%',top:pin.label[1]+'%'}" @click="emit('select',pin.id)">
            <code>{{ reference.sensors[pin.id].tag }}</code><b>{{ number(props.values[pin.id],reference.sensors[pin.id].digits) }} <small>{{ reference.sensors[pin.id].unit }}</small></b>
          </button>
        </template>
      </template>
      <div v-if="view==='assembly' && !usingModel" class="wind-camera"><button type="button" @click="open3D(selectedAssembly.id)"><Box :size="15"/>{{ t(usingModel ? 'Nasel kesitinde incele' : '3B kesitte aç') }}</button></div>
    </div>
    <div v-if="view==='orbit' && bladeMode && profile" class="wind-mechanical-tools wind-blade-tools">
      <div class="wind-section-where">
        <svg class="wind-section-locator" viewBox="0 0 100 20" preserveAspectRatio="none" aria-hidden="true">
          <polygon :points="blade.outline"/>
          <rect v-for="cut in blade.cuts" :key="cut.id" :class="{ chosen:cut.id===bladeSection }" :x="cut.x" y="0" :width="cut.width" height="20"/>
        </svg>
        <div class="wind-section-stations" role="group" :aria-label="t('Kanat kesit konumu')">
          <button v-for="station in bladeSections" :key="station.id" type="button" :aria-pressed="bladeSection===station.id" @click="chooseBlade(station.id)">{{ t(station.name) }}</button>
        </div>
      </div>
      <div class="wind-section-stations" role="group" :aria-label="t('Kesit katmanları')">
        <button v-for="step in layerSteps" :key="step.id" type="button" :aria-pressed="layers===step.id" @click="layers=step.id"><Layers3 v-if="step.id==='closed'" :size="14"/>{{ t(step.name) }}</button>
      </div>
      <button type="button" :aria-pressed="applyPitch && values.blade_pitch!==null" :disabled="values.blade_pitch===null" @click="applyPitch=!applyPitch">
        {{ t('Hatveyi uygula') }} <b>PIT-01 · {{ number(values.blade_pitch,1) }}°</b>
      </button>
      <ol class="wind-layer-legend">
        <li v-for="layer in bladeLayers" :key="layer.name" class="wind-section-marker" :class="{ gone:layer.gone }" :style="{'--layer':layer.colour}">
          <span class="wind-layer-badge" aria-hidden="true">{{ layer.n }}</span><b>{{ t(layer.name) }}</b><small>{{ t(layer.note) }}</small>
        </li>
      </ol>
      <dl class="wind-section-dimensions">
        <div><dt>{{ t('Kökten mesafe') }}</dt><dd>{{ number(bladeMode.span,2) }} m</dd></div>
        <div><dt>{{ t('Veter uzunluğu') }}</dt><dd>{{ number(profile.chord,3) }} m</dd></div>
        <div><dt>{{ t('Geometrik burulma') }}</dt><dd>{{ number(profile.twist,2) }}°</dd></div>
        <div><dt>{{ t('Kanat profili') }}</dt><dd>{{ bladeSection==='root' ? t('Silindirik') : bladeMode.profile }}</dd></div>
      </dl>
      <small class="wind-gear-note">{{ t('Dış profil OpenFAST 5 MW referansından alınmıştır. İç yapı temsili yont.io kesitidir.') }}</small>
    </div>
    <div v-else-if="view==='orbit' && inside" class="wind-mechanical-tools" :aria-label="t('3B bileşen incelemesi')">
      <label class="wind-focus-select"><span>{{ t('3B odak') }}</span><select :value="focusPart || ''" @change="select3D(($event.target as HTMLSelectElement).value as AssemblyId || null)">
        <option value="">{{ t('Aktarma hattının tamamı') }}</option><option v-for="part in assemblies" :key="part.id" :value="part.id">{{ t(part.name) }}</option></select></label>
      <button type="button" :disabled="!focusPart || !!gearStage" :aria-pressed="isolated" @click="isolated=!isolated"><Box :size="15"/>{{ t('Bileşeni ayır') }}</button>
      <button type="button" :aria-pressed="handAngle!==null" @click="handAngle=handAngle===null ? 0 : null"><Hand :size="15"/>{{ t('Elle çevir') }}</button>
      <div v-if="handAngle!==null" class="wind-hand-angle">
        <label>{{ t('Rotor açısı') }} <output>{{ number(handAngle) }}°</output><input type="range" min="0" max="360" step="1" v-model.number="handAngle" :aria-label="t('Rotor açısı')" /></label>
        <small>{{ t('Elle çevirme yalnızca 3B mekanizmayı hareket ettirir.') }}</small>
      </div>
      <div v-if="focusPart==='gearbox'" class="wind-gear-controls">
        <label class="wind-focus-select"><span>{{ t('Dişli kademesi') }}</span><select :value="gearStage || ''" @change="selectStage(($event.target as HTMLSelectElement).value as StageId || null)">
          <option value="">{{ t('Tüm kademeler') }}</option><option v-for="stage in stageOptions" :key="stage.id" :value="stage.id">{{ t(stage.name) }}</option></select></label>
        <span v-if="gearMode" class="wind-stage-speed">{{ t('Kademede hesaplanan devir') }}
          <b>{{ number(values.rotor_speed===null ? null : values.rotor_speed*gearMode.inputRatio,1) }} → {{ number(values.rotor_speed===null ? null : values.rotor_speed*gearMode.outputRatio,1) }} rpm</b>
        </span>
      </div>
      <small v-if="gearMode" class="wind-gear-note">{{ t('Diş sayıları yont.io eğitim modeline aittir.') }}</small>
      <p v-if="focusPart==='gearbox' && !gearMode" class="wind-gear-legend">{{ t('İki planet kademe ve bir helisel dişli çifti') }} <b>4 × 5 × {{ number(4.85,2) }} = 97:1</b></p>
    </div>
    <p v-if="unavailable" class="twin-fallback" role="status">{{ t('3B grafik kullanılamıyor. Saha ve nasel kesiti kullanılabilir.') }}</p>
    <footer v-if="view!=='components'" class="twin-legend"><small><DraftingCompass :size="13"/>{{ t(bladeSection ? 'Kanat kesiti' : usingModel ? (view==='field' ? 'Gerçek sırtta 3B saha' : view==='assembly' ? '3B aktarma hattı açılımı' : '3B nasel kesiti') : view==='field' ? 'Temsili saha görünümü' : view==='orbit' ? 'Etkileşimli referans türbin' : view==='assembly' ? 'Temsili bileşen yerleşimi' : 'Temsili mekanik kesit') }} · {{ t(simulated ? 'Senaryo etiketleri' : 'Tesis etiketleri') }}</small></footer>
  </section>
</template>
