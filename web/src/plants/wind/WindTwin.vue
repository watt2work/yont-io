<script setup lang="ts">
import { computed, defineAsyncComponent, inject, nextTick, onMounted, ref, shallowRef, toRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowUpRight, Box, ChevronDown, CircleDot, Cog, Compass, Fan, Feather, FlaskConical, Gauge, ScanLine, Undo2, Wind, Zap, type LucideIcon } from 'lucide-vue-next'
import { number, session, utc, type Asset } from '../../api'
import { manifestKey } from '../../context'
import { t } from '../../i18n'
import { assetName, sourceLabel } from '../../navigation'
import { reference, scenarios, signals, timecode, type Frame, type Signal } from './simulation'
import { assemblies, assemblyFor, type AssemblyId } from './assemblies'
import { useWindTelemetry } from './telemetry'
import { sectionFor, type BladeSectionId } from './bladeProfile'
import { stageOptions, type StageId } from './gearing'
import WindScene from './WindScene.vue'
import WindLab from './WindLab.vue'
import WindHistory from './WindHistory.vue'
import type { Part } from './ege/tour'
import { useAssemblyThumbnails } from './ege/partThumbnails'
import { isWindAux, windAuxiliaries, windAuxIds, windFeeders, type WindAuxId } from './ege/auxiliaries'
import PlantTwin from '../twin/PlantTwin.vue'
import TwinParts from '../twin/TwinParts.vue'
import type { PartsContent } from '../twin/parts'
import type { PartCard, PartLinks, PartSignal, TwinModel } from '../twin/types'
import assemblyImage from './media/drivetrain-assemblies.webp'
import './wind.css'

const PartsView = defineAsyncComponent(() => import('../twin/PartsView.vue'))
const egeParts = shallowRef<PartsContent>()
const egeTour = () => import('./ege/tourPlant').then(m => m.egeTour(unitNumber.value))

const props = defineProps<{ asset: Asset; plant?: Asset; at: number | null }>()
const route=useRoute(), router=useRouter()
const selected = ref<Signal>('wind_speed'), frame = shallowRef<Frame | null>(null), playing = ref(false)
const baseline = shallowRef<Frame | null>(null)
const part = computed(() => assemblyFor(selected.value))
const sensor = computed(() => reference.sensors[selected.value])
const difference = computed(() => frame.value && baseline.value ? frame.value[selected.value]-baseline.value[selected.value] : 0)
const unitScale = ref(false)
const scene = ref<InstanceType<typeof WindScene>>(), lab = ref<InstanceType<typeof WindLab>>()
const manifest = inject(manifestKey)
const canTrend = computed(() => manifest?.value?.some(m=>m.id==='trend' && m.enabled!==false))
const canAtlas = computed(() => manifest?.value?.some(m=>m.id==='atlas' && m.enabled!==false))
// Ege RES: the plant's own 3D nacelle in Plants, and a unit link that lands Atlas on this turbine.
const modelled = computed(() => props.plant?.attributes?.atlas_exterior==='ege-res')
watch(modelled, on => { if (on && !egeParts.value) void import('./ege/parts').then(m => { egeParts.value = m.egeParts }) }, { immediate: true })
const unitNumber = computed(() => Number(props.asset.id.match(/-(\d+)$/)?.[1] ?? 1))
const atlasLink = computed(() => canAtlas.value ? { name:'atlas', query:{ site:props.asset.site_id, equipment:props.asset.id,
  view:modelled.value ? 'turbine' : undefined, at:props.at===null ? undefined : new Date(props.at).toISOString() } } : undefined)
const partIcons: Record<string, LucideIcon> = { rotor:Fan, bearing:CircleDot, gearbox:Cog, generator:Zap, yaw:Compass }
const thumbnails = useAssemblyThumbnails(() => modelled.value)
const partCards = computed<PartCard[]>(() => assemblies.map(item => ({ id:item.id, name:t(item.name), image:thumbnails.value[item.id], icon:partIcons[item.id] ?? Cog })))
// A nacelle auxiliary system (./ege/auxiliaries.ts) is a component of its own, under the assemblies, on the plant's own
// nacelle: chosen here, it takes the view and the detail until an assembly is chosen again (not in the page's link).
const aux = ref<WindAuxId|null>(null)
const chosenAux = computed(() => aux.value ? windAuxiliaries[aux.value] : undefined)
const auxCards = computed(() => modelled.value ? { title:t('Yardımcı sistemler'), parts:windAuxIds.map(id => ({ id, name:t(windAuxiliaries[id].name), image:thumbnails.value[id], icon:Cog })) } : undefined)
const card = computed(() => chosenAux.value ?? part.value)
const partSignals = computed<PartSignal[]>(() => card.value.channels.map(id => ({ id, tag:reference.sensors[id].tag, name:channelName(id), value:shown(id), unit:reference.sensors[id].unit })))
const linkTo = (id: string) => ({ id, name:t(isWindAux(id) ? windAuxiliaries[id].name : assemblies.find(a => a.id===id)?.name ?? id) })
const partLinks = computed<PartLinks[]>(() => !modelled.value ? [] : chosenAux.value
  ? [{ label:t('Hizmet ettiği'), parts:chosenAux.value.serves.map(linkTo) }]
  : [{ label:t('Bu parçayı besleyen sistemler'), parts:windFeeders(part.value.id).map(linkTo) }])
const partModel = ref(true), partItems = shallowRef<Part[]>([]), partPick = ref<string|null>(null), chipsOpen = ref(false)
const picked = computed(() => partItems.value.find(p => p.id===partPick.value))
// An assembly chosen elsewhere (the sensor list, the link) takes the view back from an auxiliary, unless the change
// came from a reading of the auxiliary's own card.
let ownSelect = false
watch(() => part.value.id, () => { partPick.value=null; if (!ownSelect) aux.value=null })
function auxSignal(id: Signal) { ownSelect=true; pick(id); void nextTick(() => { ownSelect=false }) }
/** "Kesitte yerinde gör" on an auxiliary: the nacelle cutaway on its area, with the picked part (else its main one, so it stands out in the area). */
function auxInPlace() {
  if (!aux.value) return
  const { area, groups } = windAuxiliaries[aux.value]
  scene.value?.openArea(area, partPick.value ?? partItems.value.find(p => p.group===groups[0])?.id ?? null)
}
const observing = computed(() => !frame.value)
const telemetry = useWindTelemetry(toRef(props,'asset'), toRef(props,'at'), observing)
const values = computed(() => Object.fromEntries(signals.map(id=>[id,frame.value ? frame.value[id] : telemetry.value(id)])) as Record<Signal,number|null>)
const reading = computed(() => telemetry.readings.value[selected.value]?.sample)
const source = computed(() => frame.value ? 'Senaryo' : props.at!==null ? 'Geçmiş' : session.value?.simulation==='fleet-demo' ? 'Canlı demo' : session.value?.synthetic ? 'Sentetik tekrar' : 'Tesis verisi')
// The plant chrome HES uses too: masthead with telemetry/simulation, readout strip, inspector and sensor panel.
const mode = ref<'telemetry'|'simulation'>('telemetry'), sim = computed(() => mode.value==='simulation' || !!frame.value)
const shown = (id: Signal) => number(values.value[id],reference.sensors[id].digits)
const metrics = computed(() => ([['active_power',Zap],['wind_speed',Wind],['rotor_speed',Gauge],['blade_pitch',Feather]] as const)
  .map(([id,icon]) => ({ id, icon, name:channelName(id), value:shown(id), unit:reference.sensors[id].unit })))
const sensorRows = computed(() => signals.map(id => ({ id, tag:reference.sensors[id].tag, name:channelName(id), value:shown(id),
  unit:reference.sensors[id].unit, ready:values.value[id]!==null, title:channelName(id)+' · '+t(frame.value ? 'Senaryo' : telemetry.status(id)) })))
const readyCount = computed(() => signals.filter(id => values.value[id]!==null).length)
const trendLink = computed(() => !frame.value && canTrend.value && telemetry.declared.value.has(selected.value)
  ? { name:'trend', query:{ site:props.asset.site_id, equipment:props.asset.id, signal:selected.value, source:reading.value?.source, ...span.value } } : undefined)
function changeMode(next: typeof mode.value) {
  if (next===mode.value && !(next==='telemetry' && frame.value)) return
  mode.value=next
  if (next==='telemetry') lab.value?.leave()
  else void nextTick(() => lab.value?.$el.scrollIntoView({ block:'nearest', behavior:'smooth' }))
}
const notes: Record<Signal,string> = {
  wind_speed: 'Nasel üzerindeki anemometrede rüzgâr hızı.',
  rotor_speed: 'Düşük hızlı şaftta dakikadaki rotor devri.',
  blade_pitch: 'Kanat kökünde kolektif hatve açısı.',
  yaw_error: 'Rüzgâr yönü ile nasel doğrultusu arasındaki işaretli açı.',
  bearing_vibration: 'Ana yatak gövdesinde titreşim hızının RMS değeri.',
  main_bearing_temperature: 'Ana yatak gövdesindeki sıcaklık probu.',
  gearbox_oil_temperature: 'Dişli kutusu yağ devresindeki sıcaklık.',
  gearbox_oil_pressure: 'Dişli kutusuna beslenen yağın hat basıncı.',
  generator_temperature: 'Jeneratör sargısındaki sıcaklık.',
  generator_speed: 'Jeneratör tarafındaki yüksek hızlı şaftın devri.',
  active_power: 'Seçilen ekipmanın elektriksel çıkış gücü.',
}
const twin = computed<TwinModel>(() => ({
  icon: Wind, name: props.plant?.name || session.value?.site_catalog?.[props.asset.site_id] || props.asset.site_id,
  subtitle: t('RES dijital ikizi')+' · '+assetName(props.asset), simulation: sim.value, history: props.at!==null,
  tour: modelled.value ? { title: t('Santrali sırt ve nasel içiyle gez'), load: egeTour, motion: frame.value ? playing.value : props.at===null } : undefined,
  atlas: atlasLink.value, values: values.value, simulated: !!frame.value,
  metrics: metrics.value, metricsLabel: t(frame.value ? 'Senaryo sonuçları' : 'Ünite ölçümleri'),
  inspector: { selected: selected.value, tag: sensor.value.tag, name: channelName(selected.value), value: shown(selected.value), unit: sensor.value.unit, trend: trendLink.value,
    note: t(frame.value && selected.value==='active_power' ? (unitScale.value ? 'Katalog kapasitesine ölçeklenen model çıkış gücü.' : 'Referans türbinin elektriksel çıkış gücü.') : notes[selected.value]) },
  sensors: { rows: sensorRows.value, ready: readyCount.value, footer: t(source.value)+' · '+(props.at===null ? t('5 sn yenileme') : utc(new Date(props.at).toISOString())+' UTC') },
}))
const span = computed(() => props.at===null ? {} : {
  start:new Date(props.at-15*60000).toISOString(),end:new Date(props.at+1).toISOString(),
})
function linkPart(id: string) {
  if (route.query.component!==id) void router.replace({query:{...route.query,component:id,stage:id==='gearbox' ? route.query.stage : undefined,section:id==='rotor' ? route.query.section : undefined}})
}
function selectSignal(id: Signal) {
  selected.value=id; lab.value?.focusSignal(id)
  if (route.query.component) linkPart(part.value.id)
}
function pick(id: Signal) { selectSignal(id); scene.value?.focus(id) }
/** "Bileşenlerde aç" from the nacelle section: the part picked once its card has opened (opening a card clears the pick). */
function openPick(id: string) { void nextTick(() => { partPick.value = id }) }
/** "Kesitte yerinde gör": the nacelle section on this card's assembly, with the picked part. */
function inPlace() { scene.value?.openSection(part.value.id as AssemblyId, partPick.value) }
function choosePart(id: string) {
  if (isWindAux(id)) { if (aux.value!==id) { aux.value=id; partPick.value=null } return }
  aux.value=null
  const next = assemblies.find(item => item.id === id)
  if (next) {
    selected.value=next.channels[0]; lab.value?.focusSignal(selected.value)
    scene.value?.inspectPart(next.id); linkPart(next.id)
  }
}
function openLinkedPart() {
  const linked=assemblies.find(item=>item.id===route.query.component)
  if (!linked) return
  if (part.value.id!==linked.id) { selected.value=linked.channels[0]; lab.value?.focusSignal(selected.value) }
  if(route.query.view==='3d') {
    const section=linked.id==='rotor' ? sectionFor(route.query.section) : undefined
    if(section){selected.value='blade_pitch';lab.value?.focusSignal('blade_pitch')}
    scene.value?.open3D(linked.id,stageOptions.find(stage=>stage.id===route.query.stage)?.id ?? null,section?.id ?? null)
  }
  else scene.value?.openAssembly()
}
onMounted(openLinkedPart)
watch(() => route.query.component, id => { if (id!==part.value.id) openLinkedPart() })
watch(()=>[route.query.view,route.query.stage,route.query.section],()=>{if(route.query.view==='3d')openLinkedPart()})
function linkStage(stage:StageId|null) {
  void router.replace({query:{...route.query,component:'gearbox',view:'3d',stage:stage || undefined,section:undefined}})
}
function linkBlade(section:BladeSectionId|null) {
  if(section){selected.value='blade_pitch';lab.value?.focusSignal('blade_pitch')}
  void router.replace({query:{...route.query,component:section ? 'rotor' : part.value.id,view:'3d',stage:undefined,section:section || undefined}})
}
function leave3D() {
  if(route.query.view==='3d')void router.replace({query:{...route.query,view:undefined,stage:undefined,section:undefined}})
}
/** Another turbine picked in the site view: its own twin opens (Plants follows the equipment in the address). */
function chooseUnit(n: number) {
  const equipment = props.asset.id.replace(/\d+$/, String(n))
  if (equipment !== props.asset.id) void router.replace({ query:{ ...route.query, equipment } })
}
function showAssembly() {
  scene.value?.openAssembly()
  linkPart(part.value.id)
  scene.value?.$el.scrollIntoView({ block:'start' })
}
function inspectScenario() {
  const { scenario, diagnostic } = part.value
  mode.value='simulation'
  selectSignal(diagnostic)
  lab.value?.inspect(scenario, diagnostic)
  lab.value?.$el.scrollIntoView({ block:'start' })
}
function playback(value: Frame | null, moving: boolean, scaled: boolean, normal: Frame | null) {
  frame.value=value; playing.value=moving; unitScale.value=scaled; baseline.value=normal
  if (value) mode.value='simulation'
}
function channelName(id: Signal) {
  return t(id === 'active_power' ? (frame.value && !unitScale.value ? 'Türbin aktif gücü' : 'Ünite aktif gücü') : reference.sensors[id].tr)
}
</script>
<template>
  <PlantTwin class="wind-workspace" :aria-label="t('RES dijital ikizi')" :data-mode="frame ? 'scenario' : at!==null ? 'history' : 'site'" :model="twin" @mode="changeMode" @select="pick($event as Signal)">
    <template #scene>
      <WindScene ref="scene" :values="values" :selected="selected" :simulated="Boolean(frame)" :motion="frame ? playing : at===null" :angle="frame?.angle ?? null"
        :model="modelled" :unit="unitNumber" @select="selectSignal" @part="choosePart" @pick="openPick" @depth="linkStage" @section="linkBlade" @exit3d="leave3D" @unit="chooseUnit">
        <template #equipment>
          <TwinParts class="wind-component-inspection" :aria-label="t('Bileşen incelemesi')" :data-component="aux ?? part.id" :parts="partCards" :extra="auxCards" :part="aux ?? part.id"
            :title="t(card.name)" :description="t(card.description)" :signals-title="t(frame ? 'Hesaplanan değerler' : 'İlgili sensörler')" :links="partLinks"
            :signals="partSignals" :selected="selected" :enlarge="modelled && partModel" :caption="modelled && partModel ? t('Santralin 3B naseli · sağ tık sürükle: döndür · sol: kaydır · tıkla: parça seç') : undefined"
            @part="choosePart" @select="aux ? auxSignal($event as Signal) : pick($event as Signal)">
            <template #model>
              <PartsView v-if="modelled && partModel && egeParts" :content="egeParts" :scope="aux ?? part.id" :values="values" :motion="frame ? playing : at===null" :pick="partPick"
                @pick="partPick=$event" @items="partItems=$event as Part[]" @failure="partModel=false">
                <template #card>
                  <button class="twin-part-action" type="button" @click="aux ? auxInPlace() : inPlace()"><Box :size="15"/>{{ t('Kesitte yerinde gör') }}</button>
                </template>
              </PartsView>
              <img v-else :src="assemblyImage" :alt="t('Rotor göbeği, ana yatak, açık dişli kutusu ve jeneratör. Önde yönlendirme çemberi bulunur.')"/>
            </template>
            <template #detail>
              <template v-if="modelled && partModel && partItems.length">
                <button type="button" class="twin-fold" :aria-expanded="chipsOpen" @click="chipsOpen=!chipsOpen"><ChevronDown :size="14"/>{{ t('Bileşenler') }} <small>{{ picked ? t(picked.name) : partItems.length }}</small></button>
                <div v-show="chipsOpen" class="twin-chips" role="group" :aria-label="t('Bileşenler')">
                  <button type="button" :aria-pressed="!partPick" @click="partPick=null">{{ t('Tüm grup') }}</button>
                  <button v-for="item in partItems" :key="item.id" type="button" :aria-pressed="partPick===item.id" @click="partPick=partPick===item.id ? null : item.id">{{ t(item.name) }}</button>
                </div>
              </template>
              <div v-if="aux" class="twin-part-actions">
                <button type="button" class="twin-part-action" @click="auxInPlace"><Box :size="15"/>{{ t('Kesitte yerinde gör') }}</button>
              </div>
              <div v-else class="twin-part-actions">
                <button v-if="modelled && partModel" type="button" class="twin-part-action" @click="inPlace"><Box :size="15"/>{{ t('Kesitte yerinde gör') }}</button>
                <button type="button" class="twin-part-action wind-open-assembly" @click="showAssembly"><ScanLine :size="15"/>{{ t('Açılımda göster') }}</button>
                <button type="button" class="twin-part-action wind-open-scenario" :data-scenario="part.scenario" @click="inspectScenario"><FlaskConical :size="15"/>{{ t(scenarios[part.scenario][0]) }}</button>
              </div>
            </template>
            <WindHistory v-if="!frame" :asset="asset" :channel="selected" :at="at" :declared="telemetry.declared.value.has(selected)" :source="reading?.source" :waiting="telemetry.loading.value && !reading"/>
            <section v-else-if="baseline" class="wind-comparison" :data-comparison="selected" :aria-label="t('Aynı anda karşılaştırma')">
              <small>{{ t('Aynı anda karşılaştırma') }} · {{ sensor.tag }}</small>
              <header><h3>{{ channelName(selected) }}</h3><time>T+{{ timecode(frame.time) }}</time></header>
              <dl><div><dt>{{ t('Senaryo') }}</dt><dd>{{ number(frame[selected],sensor.digits) }} <small>{{ sensor.unit }}</small></dd></div>
                <div><dt>{{ t('Normal referans') }}</dt><dd>{{ number(baseline[selected],sensor.digits) }} <small>{{ sensor.unit }}</small></dd></div>
                <div><dt>{{ t('Fark') }}</dt><dd>{{ difference>0 ? '+' : '' }}{{ number(difference,sensor.digits) }} <small>{{ sensor.unit }}</small></dd></div></dl>
              <button type="button" class="wind-back" @click="lab?.leave()"><Undo2 :size="14"/>{{ t('Ölçüm geçmişine dön') }}</button>
            </section>
          </TwinParts>
        </template>
      </WindScene>
    </template>
    <template #status>
      <template v-if="frame"> · {{ t('Tarayıcı simülasyonu') }} · {{ reference.model }} · T+{{ timecode(frame.time) }}</template>
      <template v-else> · {{ t(telemetry.status(selected)) }}<template v-if="reading"> · {{ sourceLabel(reading.source) }} · <time :datetime="reading.source_time">{{ utc(reading.source_time) }} UTC</time></template></template>
    </template>
    <WindLab v-show="sim" ref="lab" :site-wind="telemetry.value('wind_speed')" :unit-name="assetName(asset)" :capacity="asset.capacity_mw" @frame="playback" @select="selectSignal"/>
  </PlantTwin>
</template>
