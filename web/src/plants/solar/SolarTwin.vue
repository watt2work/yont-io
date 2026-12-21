<script setup lang="ts">
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Activity, ArrowUpRight, BatteryCharging, Box, FlaskConical, PanelsTopLeft, Radio, Sun } from 'lucide-vue-next'
import { number, session, utc, type Asset } from '../../api'
import { manifestKey, useLoad } from '../../context'
import { t } from '../../i18n'
import { assetName, qualityLabel, sourceLabel } from '../../navigation'
import { thermalLimitFraction, type SensorId, type SolarFrame } from './model'
import reference from './reference.json'
import { formatReading, installed, meterValue, netValue, overviewIds, owner, readSensors, sensorIds, sensors, zoneOf, zones, type Readings, type SolarScope, type Zone } from './sensors'
import { equipmentViews, sectionSensors, type SceneMode } from './inspection'
import SolarTrace from './SolarTrace.vue'
import SolarFlow from './SolarFlow.vue'
import SolarLab from './SolarLab.vue'
import SolarScene from './SolarScene.vue'
import BessTwin from './BessTwin.vue'
import { bessTwinFeed, hasBessTwin } from './bessTwin'
import GesTwin from './GesTwin.vue'
import { gesTwinFeed, hasGesTwin } from './gesTwin'
import type { StationPin } from '../transformer/scene'
import { readStations, unreadStations } from '../transformer/stations'

const props = defineProps<{ scope: SolarScope; equipment: string; at: number | null; stations?: Asset[] }>()
const route = useRoute(), router = useRouter()
const manifest = inject(manifestKey)
const mode = ref<'monitor' | 'simulate'>('monitor')
const clock = ref(Date.now())
const atTime = computed(() => props.at ?? clock.value)
const selected = ref<SensorId>('pv')
const frame = ref<SolarFrame>()
const frames = shallowRef<SolarFrame[]>([])
const sceneColumn = ref<HTMLElement>()
const view = ref<SceneMode>('photo')
const detailed = computed(() => view.value === 'inspect' || view.value === 'assembly' || view.value === 'section')
const zone = ref<Zone>('inverter')
const meters = useLoad(signal => mode.value === 'monitor'
  ? readSensors(props.scope, props.at ?? Date.now(), signal) : Promise.resolve<Readings>({}))
const extra = useLoad(signal => mode.value === 'monitor' && detailed.value
  ? readSensors(props.scope, props.at ?? Date.now(), signal, sensorIds.filter(id => !overviewIds.includes(id) && zoneOf(id) === zone.value))
  : Promise.resolve<Readings>({}))
const twinAvailable = computed(() => !!props.scope.battery &&
  hasBessTwin(props.scope.battery.capacity, props.scope.battery.asset.capacity_mwh))
const twinOpen = computed(() => twinAvailable.value && route.query.twin === 'bess')
// The layered solar plant twin is built at the plant's own AC rating.
const gesAvailable = computed(() => hasGesTwin(props.scope.pv.capacity))
const gesOpen = computed(() => gesAvailable.value && route.query.twin === 'ges')
// Rack temperature is not an overview channel, so it is read separately while the battery twin is open.
const rack = useLoad(signal => mode.value === 'monitor' && twinOpen.value
  ? readSensors(props.scope, props.at ?? Date.now(), signal, ['rack']) : Promise.resolve<Readings>({}))
const readings = computed(() => ({ ...meters.data.value, ...extra.data.value, ...rack.data.value }))
// The station transformers' twins: each one's latest verdict colours it in the 3D yard.
const stationReads = useLoad(async signal => mode.value !== 'monitor' || view.value !== 'orbit' || !props.stations?.length
  ? [] : readStations(props.stations, props.at ?? Date.now(), signal))
const stations = computed<StationPin[]>(() => stationReads.data.value ?? unreadStations(props.stations ?? []))
function openStation(id: string) {
  void router.replace({ name: 'plants', query: { ...route.query, equipment: id, twin: undefined } })
}
const ratings = computed(() => ({ pvMW: props.scope.pv.capacity ?? 0,
  storageMW: props.scope.battery?.capacity ?? 0, storageMWh: props.scope.battery?.asset.capacity_mwh ?? 0 }))
const canSimulate = computed(() => ratings.value.pvMW > 0 && (!props.scope.battery ||
  ratings.value.storageMW > 0 && ratings.value.storageMWh > 0))
const availableIds = computed(() => sensorIds.filter(id => owner(props.scope, id) &&
  (mode.value === 'simulate' || installed(props.scope, id) || id === 'net' && installed(props.scope, 'pv'))))
const visibleIds = computed(() => availableIds.value.filter(id => detailed.value ? zoneOf(id) === zone.value : overviewIds.includes(id)))
const values = computed(() => Object.fromEntries(availableIds.value.map(id => {
  const value = mode.value === 'simulate' ? frame.value?.[id] ?? null :
    id === 'net' ? netValue(props.scope, readings.value, atTime.value) : meterValue(readings.value, id, atTime.value)
  return [id, value]
})) as Partial<Record<SensorId, number | null>>)
const stringDifference = computed(() => {
  if (!detailed.value || zone.value !== 'array') return null
  const a = values.value.stringA, b = values.value.stringB
  if (a == null || b == null || a <= 0) return null
  if (mode.value === 'monitor') {
    const sourceTime = (id: SensorId) => Date.parse(readings.value[id]?.sample?.source_time ?? '')
    if (Math.abs(sourceTime('stringA') - sourceTime('stringB')) > 5000) return null
  }
  return 100 * (b - a) / a
})
const measured = computed(() => ({
  poa: meterValue(meters.data.value, 'poa', atTime.value), ambient: meterValue(meters.data.value, 'ambient', atTime.value),
  soc: meterValue(meters.data.value, 'soc', atTime.value),
}))
const captured = ref(measured.value)
function simulateMode() {
  if (mode.value === 'simulate' || !canSimulate.value) return
  captured.value = { ...measured.value }
  mode.value = 'simulate'
}
function monitorMode() {
  if (mode.value === 'monitor') return
  mode.value = 'monitor'
  if (!availableIds.value.includes(selected.value)) chooseZone(zone.value)
  clock.value = Date.now()
}
const twinFeed = computed(() => bessTwinFeed(values.value, mode.value))
function toggleTwin() {
  void router.replace({ name: 'plants', query: { ...route.query, twin: twinOpen.value ? undefined : 'bess' } })
}
const gesFeed = computed(() => gesTwinFeed(values.value, mode.value, atTime.value, props.scope.pv.asset.longitude ?? null))
function toggleGes() {
  void router.replace({ name: 'plants', query: { ...route.query, twin: gesOpen.value ? undefined : 'ges' } })
}
const channel = computed(() => sensors[selected.value])
const unit = computed(() => owner(props.scope, selected.value))
const sample = computed(() => readings.value[selected.value]?.sample)
const failure = computed(() => readings.value[selected.value]?.error)
const available = computed(() => values.value[selected.value] != null)
const observation = computed(() => {
  if (mode.value === 'simulate') return t('Modellenen değer')
  if (selected.value === 'net') return t(available.value ? 'Hesaplanan değer' : 'Eşzamanlı güç ölçümü eksik')
  if (failure.value) return t(failure.value)
  if (!sample.value) return t((meters.loading.value || extra.loading.value) ? 'Yükleniyor…' : 'Ölçüm yok')
  if (sample.value.quality?.toLowerCase() !== 'good') return qualityLabel(sample.value.quality)
  if (sample.value.normalized_unit !== channel.value.unit) return t('Ölçü birimi uyuşmuyor')
  return available.value ? qualityLabel(sample.value.quality) : t('Güncel ölçüm yok')
})
const trend = computed(() => {
  if (mode.value !== 'monitor' || !unit.value || !installed(props.scope, selected.value) ||
      manifest?.value && !manifest.value.some(m => m.id === 'trend' && m.enabled !== false)) return
  const at = props.at
  return { name: 'trend', query: { site: unit.value.site, equipment: unit.value.asset.id, signal: channel.value.signal,
    source: sample.value?.source, start: at === null ? undefined : new Date(at - 3600000).toISOString(),
    end: at === null ? undefined : new Date(at + 1).toISOString() }, hash: '#trend-records' }
})
function navigate(equipment: string, inspect?: string) {
  const image = view.value === 'section' ? 'section' : view.value === 'assembly' ? '3d' : undefined
  const display = inspect && image ? image : ['3d','section'].includes(String(route.query.display)) ? undefined : route.query.display
  if (equipment === props.equipment && inspect === route.query.inspect && display === route.query.display) return
  void router.replace({ name: 'plants', query: { ...route.query, equipment, inspect, display } })
}
function pick(id: SensorId) {
  if (!availableIds.value.includes(id)) return
  if (view.value === 'section' && id !== sectionSensors[zoneOf(id)]) view.value = 'assembly'
  selected.value = id
  zone.value = zoneOf(id)
  navigate(owner(props.scope, id)!.asset.id, detailed.value ? id : undefined)
}
function chooseZone(target: Zone) {
  if (target === 'storage' && !props.scope.battery) return
  zone.value = target
  const primary = view.value === 'section' ? sectionSensors[target] : equipmentViews[target].primary
  if (view.value === 'section' && !availableIds.value.includes(primary)) {
    selected.value = availableIds.value.find(id => zoneOf(id) === target) ?? primary
    navigate((target === 'storage' ? props.scope.battery! : props.scope.pv).asset.id,target)
    return
  }
  const id = availableIds.value.includes(primary) ? primary : availableIds.value.find(id => zoneOf(id) === target)
  if (id) pick(id)
  else navigate((target === 'storage' ? props.scope.battery! : props.scope.pv).asset.id, target)
}
function changeView(target: SceneMode) {
  if (view.value === target) return
  const wasDetailed = detailed.value
  view.value = target
  if (target === 'section') { chooseZone(zone.value); return }
  if (detailed.value) {
    if (wasDetailed && visibleIds.value.includes(selected.value)) pick(selected.value)
    else chooseZone(zone.value)
    return
  }
  if (visibleIds.value.includes(selected.value)) {
    navigate(owner(props.scope, selected.value)!.asset.id)
    return
  }
  const id = overviewIds.find(id => zoneOf(id) === zone.value && availableIds.value.includes(id))
  if (id) pick(id)
  else navigate(props.equipment)
}
function openAssembly(target: Zone) {
  if (target === 'storage' && !props.scope.battery) return
  const keepSelection = detailed.value && target === zone.value && visibleIds.value.includes(selected.value)
  view.value = 'assembly'
  if (keepSelection) pick(selected.value)
  else chooseZone(target)
}
async function inspect(id: SensorId) {
  if (!detailed.value) view.value = 'inspect'
  pick(id)
  await nextTick()
  sceneColumn.value?.focus()
}
function pickUnit(battery: boolean) {
  const unit = battery ? props.scope.battery : props.scope.pv
  if (!unit) return
  const main = battery ? 'soc' : 'pv'
  const id = availableIds.value.includes(main) ? main : availableIds.value.find(s => owner(props.scope, s)?.key === unit.key)
  if (id) pick(id)
  else navigate(unit.asset.id)
}
watch([() => route.query.inspect, () => props.equipment, () => route.query.display], ([detail, equipment, display]) => {
  if (typeof detail === 'string') {
    const id = sensorIds.find(id => id === detail && owner(props.scope, id)?.asset.id === equipment)
    const requestedZone = id ? zoneOf(id) : Object.keys(zones).find(z => z === detail) as Zone | undefined
    if (requestedZone && (requestedZone !== 'storage' || props.scope.battery)) {
      view.value = display === 'section' ? 'section' : display === '3d' ? 'assembly' : 'inspect'
      zone.value = requestedZone
      const preferred = view.value === 'section' ? sectionSensors[requestedZone] : id ?? equipmentViews[requestedZone].primary
      selected.value = availableIds.value.includes(preferred) ? preferred : visibleIds.value[0] ?? preferred
      return
    }
  }
  if (detailed.value) view.value = 'photo'
  if (!visibleIds.value.includes(selected.value) || owner(props.scope, selected.value)?.asset.id !== equipment) {
    const main = equipment === props.scope.battery?.asset.id ? 'soc' : 'pv'
    selected.value = visibleIds.value.includes(main) ? main : visibleIds.value.find(id => owner(props.scope, id)?.asset.id === equipment) ?? main
  }
  zone.value = zoneOf(selected.value)
}, { immediate: true })
let timer: number | undefined
function refresh() {
  if (mode.value !== 'monitor') return
  clock.value = Date.now()
  if (props.at === null && !document.hidden) {
    if (!meters.loading.value) meters.refresh()
    if (detailed.value && !extra.loading.value) extra.refresh()
    if (twinOpen.value && !rack.loading.value) rack.refresh()
    if (view.value === 'orbit' && !stationReads.loading.value) stationReads.refresh()
  }
}
onMounted(() => {
  if (props.at === null) {
    timer = window.setInterval(refresh, 5000)
    document.addEventListener('visibilitychange', refresh)
  }
})
onBeforeUnmount(() => { window.clearInterval(timer); document.removeEventListener('visibilitychange', refresh) })
</script>
<template>
  <article class="solar-twin" :aria-label="t('GES dijital ikizi')">
    <header class="twin-heading">
      <h2>{{ scope.pv.siteName }}</h2>
      <div class="ratings">
        <button type="button" :aria-label="assetName(scope.pv.asset)" @click="pickUnit(false)"><Sun :size="19"/>
          <span><small>{{ assetName(scope.pv.asset) }}</small><strong>{{ number(scope.pv.capacity) }} MW</strong></span></button>
        <button v-if="scope.battery" type="button" :aria-label="assetName(scope.battery.asset)" @click="pickUnit(true)"><BatteryCharging :size="20"/>
          <span><small>{{ assetName(scope.battery.asset) }}</small><strong>{{ number(scope.battery.capacity) }} MW / {{ number(scope.battery.asset.capacity_mwh) }} MWh</strong></span></button>
        <button v-if="twinAvailable" type="button" data-action="bess-twin" :aria-pressed="twinOpen" @click="toggleTwin"><Box :size="18"/>
          <strong>{{ t('3B batarya ikizi') }}</strong></button>
        <button v-if="gesAvailable" type="button" data-action="ges-twin" :aria-pressed="gesOpen" @click="toggleGes"><PanelsTopLeft :size="18"/>
          <strong>{{ t('GES ikizi') }}</strong></button>
      </div>
      <div class="mode-buttons" role="group" :aria-label="t('İkiz modu')">
        <button type="button" :aria-pressed="mode === 'monitor'" @click="monitorMode"><Radio :size="16"/>{{ t('İzleme') }}</button>
        <button type="button" :aria-pressed="mode === 'simulate'" :disabled="!canSimulate" @click="simulateMode"><FlaskConical :size="16"/>{{ t('Simülasyon') }}</button>
      </div>
    </header>
    <p v-if="!canSimulate" class="mode-note">{{ t('Simülasyon için ünite ve bağlı bataryanın kapasite bilgileri gereklidir.') }}</p>
    <BessTwin v-if="twinOpen" :feed="twinFeed" :site="scope.pv.siteName"/>
    <GesTwin v-else-if="gesOpen" :feed="gesFeed" :site="scope.pv.siteName" :capacity="scope.pv.capacity ?? 0"/>
    <div v-else class="twin-workspace">
      <div ref="sceneColumn" class="scene-column" tabindex="-1">
      <SolarScene :mode="view" :zone="zone" @view="changeView" @zone="chooseZone" @assembly="openAssembly" :selected="selected" :values="values" :storage="!!scope.battery" :simulation="mode === 'simulate'" :cloud-shade="frame?.cloudShade ?? 0" :channel-ids="visibleIds" :stations="stations" @station="openStation" @select="pick" />
      <SolarFlow v-if="detailed" :values="values" :ids="availableIds" :storage="!!scope.battery" :selected="selected" @select="pick"/>
      </div>
      <section class="inspector twin-detail">
        <header><h3><Activity :size="17"/>{{ t('Telemetri') }}</h3>
          <span class="data-mode"><i :class="{sim: mode === 'simulate'}"/>{{ t(mode === 'simulate' ? 'Senaryo' : at !== null ? 'Geçmiş' : session?.simulation === 'fleet-demo' ? 'Canlı demo' : 'İzleme') }}</span></header>
        <div class="sensor-list" :aria-label="t('Sensör etiketleri')">
          <button v-for="id in visibleIds" :key="id" type="button" :data-channel="id" :aria-pressed="selected === id" @click="pick(id)">
            <span><code>{{ sensors[id].tag }}</code><small>{{ t(sensors[id].label) }}</small></span>
            <strong>{{ formatReading(id, values[id]) }} <small>{{ sensors[id].unit }}</small></strong>
          </button>
        </div>
        <div v-if="stringDifference !== null" class="diagnostic" data-diagnostic="strings">
          <span>{{ t('B dizisinin A’ya göre akım farkı') }}</span><strong>{{ number(stringDifference,1) }} %</strong></div>
        <div v-if="detailed && zone === 'inverter' && mode === 'simulate' && frame" class="diagnostic" data-diagnostic="thermal">
          <span>{{ t('Isıl güç sınırı') }}<small>{{ t('Model eşiği') }} · {{ number(reference.inspection.deratingStartC) }} °C</small></span><strong>{{ number(ratings.pvMW * thermalLimitFraction(frame.sink),2) }} MW</strong></div>
        <div v-if="visibleIds.length" class="channel-info">
          <div class="channel-heading"><PanelsTopLeft :size="15"/><strong>{{ channel.tag }}</strong><span>{{ observation }}</span></div>
          <div v-if="mode === 'simulate'" class="source-line">{{ t('Senaryo modeli') }} · {{ frame?.minute ?? 0 }} {{ t('dk') }}</div>
          <div v-else-if="selected === 'net'" class="source-line">{{ t(scope.battery ? 'Ünite AC gücü + bağlı batarya gücü' : 'Seçili ünitenin AC gücü') }}</div>
          <div v-else class="source-line">{{ sourceLabel(sample?.source || '') || '—' }}<template v-if="sample"> · {{ utc(sample.source_time) }} UTC</template></div>
          <div class="channel-context"><span>{{ assetName(scope.pv.asset) }}<template v-if="scope.battery && unit?.key === scope.battery.key">
            · {{ assetName(scope.battery.asset) }} · {{ number(scope.battery.asset.capacity_mwh) }} MWh</template></span>
            <RouterLink v-if="trend" :to="trend">Trend <ArrowUpRight :size="13"/></RouterLink></div>
        </div>
        <p v-else class="empty">{{ t('Bu ekipman için sorgulanabilir ölçüm bulunamadı.') }}</p>
        <SolarTrace v-if="detailed && visibleIds.includes(selected)" :scope="scope" :id="selected" :at="at" :simulation="mode === 'simulate'" :frames="frames" :minute="frame?.minute ?? 0" :readings="readings"/>
      </section>
    </div>
    <SolarLab v-if="mode === 'simulate' && canSimulate" :ratings="ratings" :measured="captured" @frame="frame = $event" @trajectory="frames = $event" @inspect="inspect" />
  </article>
</template>
<style scoped>
.solar-twin { display:grid; gap:12px; min-width:0; }
.twin-heading,.ratings,.mode-buttons,.inspector>header,.inspector h3,.data-mode,.channel-heading,.channel-context,.channel-context a { display:flex; align-items:center; }
.twin-heading { flex-wrap:wrap; gap:8px 18px; padding:10px 15px; background:var(--panel); border:1px solid var(--line); border-radius:9px; }
.twin-heading h2 { margin:0; font-size:var(--text-2xl); letter-spacing:-.035em; }
.ratings { gap:4px; }.ratings button { border:0; border-left:1px solid var(--line); border-radius:0; background:transparent; text-align:left; padding:1px 12px; gap:9px; }
.ratings span { display:grid; }.ratings small { color:var(--dim); font-size:var(--text-xs); }.ratings strong { font:650 var(--text-md)/1.35 var(--body-font); }
.ratings svg { color:var(--accent); }.ratings button:hover { background:var(--hover); }
.ratings button[data-action] { display:flex; align-items:center; }.ratings button[aria-pressed=true] { background:var(--tint); box-shadow:inset 0 -3px var(--accent); }
.mode-buttons { margin-left:auto; gap:5px; }.mode-buttons button { min-height:35px; padding:6px 12px; font-size:var(--text-base); }
.mode-buttons button[aria-pressed=true] { color:var(--on-action); border-color:var(--action); background:var(--action); }
.scene-column { min-width:0; display:grid; gap:12px; }.twin-workspace { display:grid; grid-template-columns:minmax(0,2.15fr) minmax(250px,1fr); align-items:start; gap:12px; }
.mode-note { font-size:var(--text-sm); margin:0; color:var(--dim); }
.inspector { border:1px solid var(--line); border-radius:9px; overflow:hidden; background:var(--panel); }
.inspector>header { padding:12px 13px; justify-content:space-between; border-bottom:1px solid var(--line); }
.inspector h3 { margin:0; gap:7px; font-size:var(--text-lg); }.inspector h3 svg { color:var(--accent); }
.data-mode { gap:6px; color:var(--dim); font-size:var(--text-xs); }.data-mode i { background:var(--accent); border-radius:50%; width:6px; height:6px; }.data-mode .sim { background:var(--amber); }
.sensor-list button { display:flex; align-items:center; justify-content:space-between; gap:7px; width:100%; padding:8px 13px; border:0; border-bottom:1px solid var(--line); border-radius:0; text-align:left; background:transparent; min-height:42px; }
.sensor-list button[aria-pressed=true] { background:var(--tint); box-shadow:inset 0 0 0 1px var(--tint-border); }.sensor-list button:hover { background:var(--hover); }
.sensor-list button>span { display:grid; gap:2px; min-width:0; }.sensor-list code { font:650 var(--text-sm)/1.25 ui-monospace,monospace; color:var(--text); letter-spacing:.02em; }
.sensor-list small,.channel-context,.source-line { font-size:var(--text-xs); color:var(--dim); }.sensor-list strong { font-size:var(--text-md); white-space:nowrap; font-variant-numeric:tabular-nums; }
.sensor-list strong small { font-weight:500; }
.diagnostic { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:8px 13px; border-bottom:1px solid var(--line); background:var(--surface); }
.diagnostic span {font-size:var(--text-sm); color:var(--dim);}.diagnostic small {display:block; margin-top:2px; font-size:var(--text-2xs)}.diagnostic strong {font-size:var(--text-md);white-space:nowrap;font-variant-numeric:tabular-nums}
.channel-info { padding:12px 13px; }.channel-heading { gap:6px; font-size:var(--text-sm); }.channel-heading span { margin-left:auto; color:var(--dim); text-align:right; }
.source-line { margin:5px 0; overflow-wrap:anywhere; }.channel-context { gap:8px; justify-content:space-between; }.channel-context a { gap:3px; color:var(--accent); font-weight:600; }
@media(min-width:1200px){ .sensor-list button { padding-block:10px; } }
@media(max-width:850px){ .twin-workspace { grid-template-columns:minmax(0,1.65fr) minmax(230px,1fr); } }
@media(max-width:720px){ .twin-workspace { grid-template-columns:minmax(0,1fr); }.twin-heading { gap:8px 12px; padding:10px; }
  .ratings { order:3; width:100%; border-top:1px solid var(--line); padding-top:8px; }.ratings button:first-child{border-left:0;padding-left:0}
  .mode-buttons button{font-size:var(--text-sm);padding:4px 7px}.mode-buttons svg{width:14px}.sensor-list button { min-height:41px; } }
</style>
