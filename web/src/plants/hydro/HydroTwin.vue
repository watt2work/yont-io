<script setup lang="ts">
import { computed, inject, onBeforeUnmount, ref, toRef, useTemplateRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowDownUp, Droplets, Waves, Zap } from 'lucide-vue-next'
import { number, utc, type Asset } from '../../api'
import { manifestKey } from '../../context'
import { t } from '../../i18n'
import { assetName, sourceLabel } from '../../navigation'
import { pins, type View } from './geometry'
import { channels, disturbance, duration, playbackRate, presets, ratedFlow, reference, runScenario, secondsPerStep, timeLabel, type Channel, type Scenario } from './model'
import { partFor, parts, type PartId } from './parts'
import { useHydroTelemetry } from './telemetry'
import HydroScene from './HydroScene.vue'
import HydroSimulation from './HydroSimulation.vue'
import HydroInspection from './HydroInspection.vue'
import HydroHistory from './HydroHistory.vue'
import HydroBalance from './HydroBalance.vue'
import PlantTwin from '../twin/PlantTwin.vue'
import type { TwinModel } from '../twin/types'
const yesilirmakTour = () => import('./yesilirmak/tourPlant').then(m => m.yesilirmakTour)

const props = defineProps<{ asset: Asset; plant?: Asset; at: number | null }>()
const route=useRoute(), router=useRouter()
const manifest = inject(manifestKey)
const canTrend = computed(() => manifest?.value?.some(m => m.id === 'trend' && m.enabled !== false))
const canAtlas = computed(() => manifest?.value?.some(m => m.id === 'atlas' && m.enabled !== false))
// The reverse of Atlas' plant link: same site, unit and UTC time.
const atlasQuery = computed(() => ({
  site: typeof route.query.site === 'string' ? route.query.site : props.asset.site_id, equipment: props.asset.id,
  view: design.value === 'yesilirmak-dam' ? 'powerhouse' : undefined,
  at: props.at === null ? undefined : new Date(props.at).toISOString(),
}))
const mode = ref<'telemetry'|'simulation'>('telemetry')
const telemetry = useHydroTelemetry(toRef(props,'asset'),toRef(props,'at'),computed(() => mode.value === 'telemetry'))
const view = ref<View>('waterway3d')
// A plant whose catalog entry names a modelled site design shows that model as its exterior.
const design = computed(() => { const d = props.plant?.attributes?.atlas_exterior; return typeof d === 'string' ? d : undefined })
const selected = ref<Channel>(telemetry.declared.value.has('turbine_flow') ? 'turbine_flow' : 'active_power')
const part = ref<PartId>(partFor(selected.value))
const catalogCapacity = computed(() => Number.isFinite(props.asset.capacity_mw) && props.asset.capacity_mw! > 0 ? props.asset.capacity_mw! : null)
const capacity = computed(() => catalogCapacity.value ?? reference.ratedMW)
const scenario = ref<Scenario>('steady')
const inflow = ref(presets.steady.inflow), gate = ref(presets.steady.gate)
const magnitude = ref(0)
const frames = computed(() => runScenario(scenario.value, capacity.value, inflow.value, gate.value, magnitude.value))
const comparison = computed(() => disturbance(scenario.value)
  ? runScenario(scenario.value,capacity.value,inflow.value,gate.value,0) : undefined)
const index = ref(0), running = ref(false), baseline = ref<number | null>(null)
const pausedSeconds=ref(0)
let startedAt=0, startedSeconds=0
function scenarioSeconds(){
  return running.value ? Math.min(duration,startedSeconds+(performance.now()-startedAt)*playbackRate/1000) : pausedSeconds.value
}
const frame = computed(() => frames.value[index.value])
const sim = computed(() => mode.value === 'simulation')
const values = computed(() => sim.value ? frame.value : telemetry.values.value)
const tags = computed(() => Object.fromEntries(channels.map(id => [id,
  (!sim.value && telemetry.readings.value[id]?.sample?.sensor_id) || reference.sensors[id].tag])) as Record<Channel,string>)
const chosen = computed(() => reference.sensors[selected.value])
const reading = computed(() => telemetry.readings.value[selected.value]?.sample)
const shown = (id: Channel) => number(values.value[id],reference.sensors[id].digits)
const metrics = computed(() => ([['active_power',Zap],['turbine_flow',Droplets],['net_head',ArrowDownUp],['spillway_flow',Waves]] as const)
  .map(([id,icon]) => ({ id, icon, name:t(reference.sensors[id].tr), value:shown(id), unit:reference.sensors[id].unit })))
const sensorRows = computed(() => channels.map(id => ({ id, tag:tags.value[id], name:t(reference.sensors[id].tr),
  value:shown(id), unit:reference.sensors[id].unit, ready:values.value[id]!==null })))
const readyCount = computed(() => channels.filter(id => telemetry.values.value[id] !== null).length)
const trendQuery = computed(() => ({
  site: props.asset.site_id, equipment: props.asset.id, signal: selected.value, source: reading.value?.source,
  ...(props.at === null ? {} : { start: new Date(props.at-30*60000).toISOString(), end: new Date(props.at+1).toISOString() }),
}))
/** The frame, for opening its tour at an auxiliary's place in the machine hall. */
const plantTwin = useTemplateRef<InstanceType<typeof PlantTwin>>('plantTwin')
const twin = computed<TwinModel>(() => ({
  icon: Waves, name: props.plant?.name || assetName(props.asset), subtitle: t('HES dijital ikizi')+' · '+assetName(props.asset),
  simulation: sim.value, history: props.at!==null,
  tour: design.value === 'yesilirmak-dam' ? { title: t('Santrali saha ve makine salonuyla gez'), load: yesilirmakTour } : undefined,
  atlas: canAtlas.value ? { name:'atlas', query:atlasQuery.value } : undefined,
  values: values.value, simulated: sim.value,
  metrics: metrics.value, metricsLabel: t(sim.value ? 'Senaryo sonuçları' : 'Ünite ölçümleri'),
  inspector: { selected: selected.value, tag: tags.value[selected.value], name: t(chosen.value.tr), value: shown(selected.value), unit: chosen.value.unit,
    trend: !sim.value && canTrend.value && telemetry.declared.value.has(selected.value) ? { name:'trend', query:trendQuery.value } : undefined },
  sensors: sim.value ? undefined : { rows: sensorRows.value, ready: readyCount.value,
    footer: t(props.at===null ? 'Tesis telemetrisi' : 'Atlas zamanı')+' · '+(props.at===null ? t('5 sn yenileme') : utc(new Date(props.at).toISOString())+' UTC') },
}))
function changeMode(next: typeof mode.value) {
  if (next === mode.value) return
  if (next === 'simulation') baseline.value = telemetry.values.value.active_power
  pause()
  mode.value = next
  if(next==='simulation' && (view.value==='waterway' || view.value==='waterway3d')){
    show('waterway3d')
    if(!matchMedia('(prefers-reduced-motion: reduce)').matches) play()
  }
}
function inspect(channel: Channel) {
  selected.value = channel
  part.value = partFor(channel,part.value)
  if (view.value === 'equipment') { linkPart(part.value); return }
  if (view.value === 'waterway3d') return
  if (view.value === 'exterior' || !pins[view.value].some(pin => pin.channel === channel)) {
    view.value = pins.waterway.some(pin => pin.channel === channel) ? 'waterway3d' : 'unit'
  }
}
function show(next: View) {
  view.value = next
  if (next === 'equipment') { part.value = partFor(selected.value,part.value); linkPart(part.value); return }
  linkPart(null)
  if (next !== 'exterior' && next !== 'waterway3d' && !pins[next].some(pin => pin.channel === selected.value))
    selected.value = next === 'unit' ? 'guide_vane_position' : 'turbine_flow'
}
function linkPart(id: PartId | null) {
  if ((route.query.hydroPart ?? null) === id) return
  const query={...route.query}
  if(id) query.hydroPart=id
  else delete query.hydroPart
  void router.replace({query})
}
function choosePart(id:PartId, updateLink=true) {
  part.value=id
  const signals=parts[id].channels
  if (!signals.includes(selected.value))
    selected.value=signals.find(signal => values.value[signal]!==null)
      ?? signals.find(signal => telemetry.declared.value.has(signal)) ?? signals[0]
  if(updateLink) linkPart(id)
}
watch(()=>route.query.hydroPart, id=>{
  if(typeof id==='string' && Object.hasOwn(parts,id)){
    view.value='equipment'
    choosePart(id as PartId,false)
  } else if (view.value==='equipment') view.value='waterway3d'
},{immediate:true})
function choose(id: Scenario) {
  const resume=running.value
  scenario.value = id
  inflow.value = presets[id].inflow
  gate.value = presets[id].gate
  magnitude.value = disturbance(id)?.initial ?? 0
  seek(0)
  if(resume) play()
}
function seek(to:number){
  running.value=false
  index.value=to
  pausedSeconds.value=to*secondsPerStep
}
function pause(){
  if(!running.value)return
  pausedSeconds.value=scenarioSeconds()
  index.value=Math.floor(pausedSeconds.value/secondsPerStep)
  running.value=false
}
function play(){
  if(running.value){pause();return}
  if(pausedSeconds.value>=duration) seek(0)
  startedSeconds=pausedSeconds.value
  startedAt=performance.now()
  running.value=true
}
const sceneClock=computed(()=>{
  if(!sim.value)return
  const pausedAt=pausedSeconds.value
  return {frames:frames.value,seconds:running.value ? scenarioSeconds : () => pausedAt}
})
watch(running,(active,_,cleanup)=>{
  if(!active)return
  const timer=window.setInterval(()=>{
    const seconds=scenarioSeconds()
    index.value=Math.floor(seconds/secondsPerStep)
    if(seconds===duration) seek(frames.value.length-1)
  },80)
  cleanup(()=>clearInterval(timer))
})
watch([()=>route.query.hydroView,()=>route.query.hydroScenario],([requested,preset])=>{
  if(route.query.hydroPart)return
  if(requested==='waterway3d')show('waterway3d')
  if(typeof preset==='string' && Object.hasOwn(presets,preset)){
    show('waterway3d')
    choose(preset as Scenario)
    changeMode('simulation')
  }
},{immediate:true})
function visibility(){if(document.hidden) pause()}
document.addEventListener('visibilitychange', visibility)
onBeforeUnmount(() => document.removeEventListener('visibilitychange', visibility))
</script>
<template>
  <PlantTwin ref="plantTwin" class="hy-twin" :data-mode="mode" :aria-label="t('HES dijital ikizi')" :model="twin" @mode="changeMode" @select="inspect($event as Channel)">
    <template #scene>
        <HydroScene :view="view" :selected="selected" :values="values" :tags="tags" :design-flow="ratedFlow(capacity)"
          :clock="sceneClock" :design="design" :animated="sim ? running : at===null" @select="inspect" @view="show" @part="choosePart">
          <template #equipment="{ openMachine, pick }">
            <HydroInspection :part="part" :start-pick="pick" :selected="selected" :values="values" :tags="tags" :simulation="sim" :design="design" :design-flow="ratedFlow(capacity)" :animated="sim ? running : at===null" :clock="sceneClock"
              :hall="!!twin.tour" @part="choosePart" @select="inspect" @machine="openMachine" @tour="tag => plantTwin?.tour({ scene: 'hall', tag })">
              <HydroHistory :asset="asset" :channel="selected" :tag="tags[selected]" :source="reading?.source"
                :declared="telemetry.declared.value.has(selected)" :at="at" :clock="telemetry.clock.value"
                :frames="sim ? frames : undefined" :seconds="sim ? frame.seconds : 0"/>
            </HydroInspection>
          </template>
        </HydroScene>
    </template>
    <template #status>
          <template v-if="sim"> · {{ t('Senaryo hesabı') }} · T+{{ timeLabel(frame.seconds) }}</template>
          <template v-else> · {{ t(telemetry.status(selected)) }}<template v-if="reading"> · {{ sourceLabel(reading.source) }} · <time :datetime="reading.source_time">{{ utc(reading.source_time) }} UTC</time></template><template v-if="!reading?.sensor_id"> · {{ t('Referans etiketi') }}</template></template>
    </template>
    <template v-if="sim" #side>
      <HydroSimulation :scenario="scenario" :inflow="inflow" :gate="gate" :capacity="capacity" :reference-capacity="catalogCapacity===null"
        :frames="frames" :comparison="comparison" :magnitude="magnitude" :index="index" :running="running" :baseline="baseline"
        @magnitude="pause(); magnitude=$event" @choose="choose" @inflow="pause(); inflow=$event" @gate="pause(); gate=$event"
        @seek="seek" @play="play" @reset="seek(0)"/>
    </template>
    <HydroBalance v-if="sim" :frame="frame" :comparison="comparison?.[index]"/>
  </PlantTwin>
</template>
