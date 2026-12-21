<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { BatteryCharging, Box, Camera, Focus, Layers, ScanSearch, Sun, Thermometer, UtilityPole, Zap } from 'lucide-vue-next'
import { t } from '../../i18n'
import { formatReading, primaryTags, sensors, siteAnchors, solarImage, zoneOf, zones, type Zone } from './sensors'
import { equipmentViews, type SceneMode } from './inspection'
import type { SensorId } from './model'
import { stationTag, type StationPin } from '../transformer/scene'

const SolarOrbit = defineAsyncComponent(() => import('./SolarOrbit.vue'))
const SolarAssembly = defineAsyncComponent(() => import('./SolarAssembly.vue'))
const props = defineProps<{ selected: SensorId; values: Partial<Record<SensorId, number | null>>; storage: boolean;
  mode: SceneMode; zone: Zone; simulation: boolean; cloudShade: number; channelIds: SensorId[]; stations?: StationPin[] }>()
const emit = defineEmits<{ select: [id: SensorId]; view: [mode: SceneMode]; zone: [zone: Zone]; assembly: [zone: Zone]; station: [id: string] }>()
const view = ref<Zone | 'overview'>('overview')
const labels = ref(true)
const failed = ref(false)
const failedAssembly = ref(false)
const model = computed(() => props.mode === 'assembly' || props.mode === 'section')
const detailed = computed(() => props.mode === 'inspect' || model.value)
const projected = ref<Partial<Record<Zone, [number, number]>>>({})
const stationPoints = ref<Record<string, [number, number]>>({})
const icons = { weather: Sun, array: Thermometer, inverter: Zap, storage: BatteryCharging, grid: UtilityPole }
const pins = computed(() => {
  if (props.mode === 'inspect') {
    const anchors = equipmentViews[props.zone].anchors
    return props.channelIds.flatMap(id => {
      const point = anchors[id]
      return point ? [{ id, zone: props.zone, x: point[0], y: point[1] }] : []
    })
  }
  const selectedZone = zoneOf(props.selected)
  const points = props.mode === 'photo' ? siteAnchors : projected.value
  // One label per physical location. Selecting another sensor replaces its neighbour.
  return primaryTags.flatMap(main => {
    const zone = zoneOf(main)
    const id = selectedZone === zone && props.channelIds.includes(props.selected) ? props.selected :
      props.channelIds.includes(main) ? main : props.channelIds.find(channel => zoneOf(channel) === zone)
    const point = points[zone]
    if (!point || !id) return []
    return [{ id, zone, x: point[0], y: point[1] }]
  })
})
function failedOrbit() { failed.value = true; emit('view', 'photo') }
function openAssembly(zone: Zone) { failedAssembly.value = false; emit('assembly', zone) }
function fallback() { failedAssembly.value = true; emit('view', 'inspect') }
</script>
<template>
  <section class="solar-scene" :aria-label="t('Saha görünümü')">
    <div class="scene-tools">
      <div class="scene-tabs" role="group" :aria-label="t('Saha görünümü')">
        <button type="button" :aria-pressed="mode === 'photo'" @click="emit('view', 'photo')"><Camera :size="15"/>{{ t('Saha görünümü') }}</button>
        <button type="button" :aria-pressed="mode === 'orbit'" @click="failed = false; emit('view', 'orbit')"><Box :size="15"/>{{ t('3B model') }}</button>
        <button type="button" :aria-pressed="detailed" @click="emit('view', 'inspect')"><ScanSearch :size="15"/>{{ t('Ekipman incelemesi') }}</button>
      </div>
      <label v-if="mode === 'orbit'" class="camera-view"><Focus :size="14"/><select v-model="view" :aria-label="t('Bakış noktası')">
        <option value="overview">{{ t('Genel görünüm') }}</option>
        <template v-for="(label, id) in zones" :key="id"><option v-if="id !== 'storage' || storage" :value="id">{{ t(label) }}</option></template>
      </select></label>
      <button v-if="mode === 'orbit'" type="button" class="open-assembly" @click="openAssembly(view === 'overview' ? zoneOf(selected) : view)"><ScanSearch :size="14"/>{{ t('3B ekipmanı aç') }}</button>
      <button type="button" class="label-toggle" :aria-pressed="labels" @click="labels = !labels"><Layers :size="15"/>{{ t('Etiketler') }}</button>
    </div>
    <div v-if="detailed" class="equipment-nav" role="group" :aria-label="t('Ekipman bölümleri')">
      <template v-for="(_, key) in equipmentViews" :key="key">
        <button v-if="key !== 'storage' || storage" type="button" :data-zone="key" :aria-pressed="zone === key" @click="emit('zone', key)">
          <component :is="icons[key]" :size="14"/>{{ t(zones[key]) }}</button>
      </template>
    </div>
    <div v-if="detailed" class="equipment-format" role="group" :aria-label="t('Ekipman görünümü')">
      <button type="button" :aria-pressed="mode === 'inspect'" @click="emit('view','inspect')"><Camera :size="14"/>{{ t('Fotoğraf') }}</button>
      <button type="button" :aria-pressed="model" @click="openAssembly(zone)"><Box :size="14"/>{{ t('3B ekipman') }}</button>
    </div>
    <SolarAssembly v-if="model" :internal="mode === 'section'" @internal="emit('view',$event ? 'section' : 'assembly')" :zone="zone" :selected="selected" :channel-ids="channelIds" :labels="labels"
      :values="values" :simulation="simulation" @select="emit('select',$event)" @failure="fallback"/>
    <div v-else class="field-image" :class="{ model: mode === 'orbit', inspection: mode === 'inspect' }">
      <div class="scene-plane" :class="{ photo: mode !== 'orbit' }">
      <img v-if="mode === 'photo'" :src="solarImage(storage)" width="1536" height="1024"
        :alt="t(storage ? 'Panel dizileri, meteoroloji direği, invertör, batarya ve trafonun temsili saha görünümü' : 'Panel dizileri, meteoroloji direği, invertör ve trafonun temsili saha görünümü')" />
      <img v-else-if="mode === 'inspect'" :src="equipmentViews[zone].image" width="1200" height="800" :alt="t(zones[zone]) + ' · ' + t('Temsili ekipman görünümü')" />
      <SolarOrbit v-else :view="view" :storage="storage" :irradiance="simulation ? values.poa ?? undefined : undefined"
        :stations="stations?.map(s => ({ id: s.id, color: s.color }))" @station="emit('station', $event)"
        @assembly="openAssembly" @project="projected = $event" @stations="stationPoints = $event" @failure="failedOrbit" />
      <div v-if="mode === 'photo' && simulation" class="cloud-shadow" :style="{ opacity: cloudShade }" />
      <div v-if="labels" class="sensor-pins">
        <div v-for="pin in pins" :key="pin.id" class="pin-origin" :style="{ left: pin.x + '%', top: pin.y + '%' }">
          <button type="button" class="sensor-pin" :aria-pressed="selected === pin.id" :data-pin="pin.id"
            :aria-label="sensors[pin.id].tag + ' · ' + t(sensors[pin.id].label)" @click="emit('select', pin.id)">
            <component :is="icons[pin.zone]" :size="15" />
            <span><code>{{ sensors[pin.id].tag }}</code><strong>{{ formatReading(pin.id, values[pin.id]) }} <small>{{ sensors[pin.id].unit }}</small></strong></span>
          </button>
        </div>
      </div>
      <div v-if="mode === 'orbit' && labels" class="station-pins">
        <template v-for="station in stations" :key="station.id">
          <button v-if="stationPoints[station.id]" type="button" class="station-pin" :data-station="station.id" :data-tone="station.tone"
            :style="{ left: `${stationPoints[station.id][0]}%`, top: `${stationPoints[station.id][1]}%`, '--tone': station.color }"
            :title="`${station.name} · ${t(station.label)} · ${t('Trafo ikizini aç')}`" :aria-label="`${station.name} · ${t(station.label)}`" @click="emit('station', station.id)">
            <i/><strong>{{ stationTag(station.id) }}</strong>
          </button>
        </template>
      </div>
      </div>
      <span class="image-caption">{{ t(mode === 'inspect' ? 'Temsili ekipman görünümü' : mode === 'photo' ? 'Temsili saha görünümü' : 'Temsili 3B model') }}</span>
    </div>
    <div v-if="detailed" class="equipment-caption">
      <component :is="icons[zone]" :size="19"/><div><h3>{{ t(zones[zone]) }}</h3><p>{{ t(equipmentViews[zone].description) }}</p></div>
    </div>
    <p v-if="failed && mode === 'photo'" class="scene-message" role="status">{{ t('3B grafikler kullanılamıyor. Sensörler saha görünümünde açık.') }}</p>
    <p v-if="failedAssembly && mode === 'inspect'" class="scene-message" role="status">{{ t('3B ekipman açılamadı. Fotoğraf ve sensör etiketleri açık.') }}</p>
  </section>
</template>
<style scoped>
.solar-scene { min-width:0; }
.field-image { position:relative; aspect-ratio:16 / 9; overflow:hidden; border-radius:8px; background:var(--surface); isolation:isolate; }
.scene-plane { position:absolute; inset:0; }.scene-plane.photo { inset:50% 0 auto; aspect-ratio:3/2; transform:translateY(-50%); }
.cloud-shadow { position:absolute; inset:0; pointer-events:none; background:linear-gradient(126deg,#1d2e4a99 8%,#1e30477d 54%,transparent 93%); }
.field-image img { width:100%; height:100%; display:block; }
.image-caption { position:absolute; bottom:8px; left:9px; font-size:var(--text-2xs); line-height:1.45; padding:2px 7px; color:#fff; background:#11202cd9; border-radius:3px; pointer-events:none; }
.sensor-pins { position:absolute; inset:0; pointer-events:none; }
.station-pins { position:absolute; inset:0; pointer-events:none; }
.station-pin { position:absolute; transform:translate(-50%,-100%); display:flex; gap:5px; align-items:center; padding:3px 7px; border:0; border-radius:3px; background:#11202ce6; color:#fff; font-size:var(--text-2xs); line-height:1.3; text-align:left; white-space:nowrap; cursor:pointer; pointer-events:auto; box-shadow:0 1px 4px #0b192e; }
.station-pin i { width:9px; height:9px; border-radius:50%; background:var(--tone); box-shadow:0 0 0 2px #fff3; }
.station-pin:hover, .station-pin:focus-visible { outline:2px solid var(--tone); outline-offset:1px; }
.pin-origin { position:absolute; width:0; height:0; }
.pin-origin::before { content:''; position:absolute; top:-15px; height:15px; border-left:1.5px solid white; filter:drop-shadow(0 1px 2px #07131d); }
.pin-origin::after { content:''; position:absolute; width:6px; height:6px; border-radius:50%; background:#fff; transform:translate(-50%,-50%); box-shadow:0 1px 4px #0b192e; }
.sensor-pin { pointer-events:auto; position:absolute; left:0; bottom:14px; transform:translateX(-50%); display:flex; align-items:start; gap:6px;
  min-height:0; padding:6px 9px; border:1px solid #f0f5f999; color:white; background:#101c27ec; border-radius:5px; box-shadow:0 2px 6px #0a15254a; white-space:nowrap; text-align:left; }
.sensor-pin:hover,.sensor-pin[aria-pressed=true] { background:#0c2e50f5; border-color:#9dd5ff; }
.sensor-pin svg { margin-top:1px; color:#d9e8f4; }
.sensor-pin span { display:grid; gap:1px; }
.sensor-pin code { font:600 var(--text-sm)/1.2 ui-monospace,monospace; color:#e1eaf2; }
.sensor-pin strong { font-size:var(--text-md); font-variant-numeric:tabular-nums; line-height:1.2; }
.sensor-pin small { font-size:var(--text-2xs); font-weight:500; }
.scene-tools,.scene-tabs,.camera-view { display:flex; align-items:center; gap:5px; flex-wrap:wrap; }
.scene-tools { padding:0 1px 8px; gap:8px; }
.scene-tools button,.scene-tools select { min-height:31px; padding:4px 8px; font-size:var(--text-sm); }
.scene-tabs button,.label-toggle { border-color:transparent; background:transparent; color:var(--dim); }
.scene-tools button[aria-pressed=true] { background:var(--tint); color:var(--accent); border-color:var(--tint-border); }
.label-toggle { margin-left:auto; }.scene-message { margin:8px 0 0; color:var(--dim); font-size:var(--text-sm); }
.equipment-nav { display:flex; flex-wrap:wrap; gap:4px; padding:0 0 8px; }
.equipment-nav button { min-height:30px; padding:4px 8px; font-size:var(--text-sm); background:var(--panel); color:var(--dim); }
.equipment-nav button[aria-pressed=true] { color:var(--accent); background:var(--tint); border-color:var(--accent); }
.equipment-format{display:flex;gap:4px;margin:0 0 7px}.equipment-format button{min-height:27px;padding:3px 8px;font-size:var(--text-sm);color:var(--dim);background:transparent;border-color:transparent}
.equipment-format button[aria-pressed=true]{color:var(--accent);border-color:var(--tint-border);background:var(--tint)}
.equipment-caption { display:flex; align-items:flex-start; gap:10px; padding:11px 3px 3px; }
.equipment-caption svg { color:var(--accent); flex:none; }.equipment-caption h3 { margin:0; font-size:var(--text-lg); }
.equipment-caption p { margin:3px 0 0; font-size:var(--text-sm); color:var(--dim); line-height:1.5; }
@media(max-width:550px) {
  .scene-tools { display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:end; gap:5px; }
  .scene-tabs { display:grid; grid-template-columns:auto auto; justify-content:start; gap:4px; }
  .scene-tabs button:nth-child(3) { grid-column:1 / -1; justify-self:start; }
  .label-toggle { grid-column:2; grid-row:1; }.camera-view { grid-column:1 / -1; }
  .field-image { aspect-ratio:3 / 2; }
  .sensor-pin { padding:4px 6px; gap:3px; bottom:8px; }.pin-origin::before { top:-9px;height:9px; }
  .sensor-pin svg { display:none; }.sensor-pin strong { font-size:var(--text-sm); }.sensor-pin code { font-size:var(--text-2xs); }
  .camera-view { order:3; }.image-caption { font-size:var(--text-2xs); bottom:4px; left:5px; }
}
</style>
