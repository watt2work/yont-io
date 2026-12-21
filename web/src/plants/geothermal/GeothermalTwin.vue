<script setup lang="ts">
import { computed, defineAsyncComponent, inject, onBeforeUnmount, onMounted, ref, shallowRef, type Component } from 'vue'
import { useRoute } from 'vue-router'
import { Box, Flame, Gauge, Map as MapIcon, ScanSearch, Thermometer, Workflow, Zap } from 'lucide-vue-next'
import { number, session, utc, type Asset } from '../../api'
import { manifestKey, useLoad } from '../../context'
import { t } from '../../i18n'
import { assetName } from '../../navigation'
import PlantTwin from '../twin/PlantTwin.vue'
import type { SiteContent } from '../twin/site'
import type { TwinModel } from '../twin/types'
import type { MachineContent } from '../twin/machine'
import type { StationCard } from './cycle'
import type { EquipmentId } from './equipment'
import type { ComponentId } from './machine'
import { current, declaredSignals, groups, type Label, labelChannel, readGeothermal, sensors, type Samples } from './model'

const SiteView = defineAsyncComponent(() => import('../twin/SiteView.vue'))
import TwinShotSelect from '../twin/TwinShotSelect.vue'
const MachineView = defineAsyncComponent(() => import('../twin/MachineView.vue'))
const GeothermalParts = defineAsyncComponent(() => import('./GeothermalParts.vue'))
const gedizTour = () => import('./tourPlant').then(m => m.gedizTour())
const props = defineProps<{ asset: Asset; plant?: Asset; at: number | null }>()
const route = useRoute(), manifest = inject(manifestKey)
const canOpen = (id: string) => manifest?.value?.some(m => m.id === id && m.enabled !== false)
// The reverse of Atlas' plant link: same site, unit and UTC time.
const atlasQuery = computed(() => ({
  site: typeof route.query.site === 'string' ? route.query.site : props.asset.site_id, equipment: props.asset.id,
  at: props.at === null ? undefined : new Date(props.at).toISOString(),
}))
// A plant whose catalog entry names the modelled site design can be toured as a whole.
const design = computed(() => { const d = props.plant?.attributes?.atlas_exterior; return typeof d === 'string' ? d : undefined })
const clock = ref(Date.now()), atTime = computed(() => props.at ?? clock.value)
const declared = computed(() => declaredSignals(props.asset))
const readings = useLoad<Samples>(abort => readGeothermal({ site_id: props.asset.site_id, equipment_id: props.asset.id }, declared.value, props.at ?? Date.now(), abort))
const points = computed(() => Object.fromEntries(declared.value.map(key => [key, current(readings.data.value?.[key], atTime.value)])))
const values = computed(() => Object.fromEntries(Object.entries(points.value).map(([key, sample]) => [key, sample?.normalized_value ?? undefined])))
const view = ref('plant'), names = ref<Record<string, string>>({}), labels = ref<Label[]>([])
// The site view: the shared site view (twin/SiteView.vue) with the Gediz site's content; the twin draws the label pins.
const site = shallowRef<SiteContent>()
void import('./site').then(m => { site.value = m.gedizSite(scene => { names.value = scene.names; labels.value = scene.labels }) })
// The viewpoints in the shared list at the top left (twin/TwinShotSelect.vue), as at the other plants' site views.
const shots = computed(() => Object.entries(names.value).map(([id, name]) => ({ id, name: t(name) })))
const projected = ref<Record<string, [number, number]>>({}), failed = ref(false), selected = ref('active_power')
const focus = computed(() => sensors[selected.value]?.group)
// The scene's tabs as at the other plants: the site, the plant's own course (the ORC cycle, as the HES waterway), the
// turbine-generator cut open (twin/MachineView.vue), its components one by one (GeothermalParts); the 3D views link
// to one another: a station to its card, a part to its component.
type Tab = 'site' | 'cycle' | 'machine' | 'parts'
const tab = ref<Tab>('site'), component = ref<ComponentId>('turbine-1'), area = ref<string | null>(null), machinePick = ref<string | null>(null)
const partsPick = ref<string | null>(null), partsEquipment = ref<EquipmentId | null>(null), machineFailed = ref(false)
const machineContent = shallowRef<MachineContent>(), componentOf = shallowRef<(group: string) => ComponentId | undefined>(() => undefined)
const tags = Object.fromEntries(Object.entries(sensors).map(([key, spec]) => [key, spec.tag]))
function openTab(next: Tab) {
  if (tab.value === 'machine' && next !== 'machine') machinePick.value = null
  if (tab.value === 'parts' && next !== 'parts') { partsPick.value = null; partsEquipment.value = null }
  tab.value = next
  if (next === 'cycle' && !cycle.value) void import('./cycle').then(m => { cycle.value = m.gedizCycle as unknown as MachineContent; cards.value = Object.fromEntries(Object.entries(m.stations).map(([id, s]) => [id, s.card])) })
  if (next === 'machine' && !machineContent.value) void import('./machine').then(m => { machineContent.value = m.gedizMachine as unknown as MachineContent; componentOf.value = m.componentOf })
}
/** "Kesitte yerinde gör": the turbine section on the component, with the part picked there. */
function openMachine(id: ComponentId, pick: string | null) { area.value = id; machinePick.value = pick; openTab('machine') }
/** "Sahada gör": the site view from the viewpoint where a process equipment stands. */
function onSite(at: string) { if (names.value[at]) view.value = at; openTab('site') }
// The ORC cycle (cycle.ts) in the shared site view, its viewpoint list at the top left; a station leads to its card.
const cycle = shallowRef<MachineContent>(), cycleArea = ref<string | null>(null), cyclePick = ref<string | null>(null), cycleFailed = ref(false)
const cards = shallowRef<Record<string, StationCard | undefined>>({}), media = shallowRef<{ id: string; name: string; colour: string }[]>([])
void import('./cycle').then(m => { media.value = m.media })
const stationCard = (part: { id: string }) => cards.value[part.id.split('/')[0]]
/** "Bileşenlerde aç" on a part of the cycle: its station's process equipment card, or its set component. */
function openStation(part: { id: string }) {
  const card = stationCard(part)
  if (!card) return
  if ('equipment' in card) { partsPick.value = null; openTab('parts'); partsEquipment.value = card.equipment }
  else { component.value = card.component; partsPick.value = null; openTab('parts') }
}
/** "Bileşenlerde aç": the components view on the part's component, the part picked there. */
function openParts(part: { id: string; group: string }) {
  const owner = componentOf.value(part.group)
  if (!owner) return
  component.value = owner; partsPick.value = part.id; openTab('parts')
}
const source = computed(() => t(session.value?.simulation === 'fleet-demo'
  ? (props.at === null ? 'Sentetik tesis ölçümleri' : 'Geçmiş sentetik ölçümler')
  : (props.at === null ? 'Tesis ölçümleri' : 'Geçmiş tesis ölçümleri')))
const region = computed(() => typeof props.plant?.attributes?.region === 'string' ? props.plant.attributes.region : undefined)
const summary: [string, Component][] = [['active_power', Zap], ['plant_meter_power', Gauge], ['brine_supply_temperature', Flame], ['outdoor_air_temperature', Thermometer]]
// The sensor panel lists the declared channels group by group, as the plant is laid out.
const ordered = computed(() => groups.flatMap(g => declared.value.filter(k => sensors[k].group === g.id)))

const shown = (key: string) => number(values.value[key] ?? null, sensors[key]?.digits ?? 1)
function status(key: string) {
  if (!declared.value.includes(key)) return t('Katalogda yok')
  const sample = points.value[key]
  if (!sample) return t(readings.loading.value ? 'Yükleniyor…' : 'Örnek yok')
  return t('{n} sn', { n: number(Math.max(0, (atTime.value - Date.parse(sample.source_time)) / 1000), 0) })
}
const pins = computed(() => labels.value.flatMap((label, i) => {
  const point = projected.value[`${i}`]
  if (!point) return []
  const channel = label.equipmentId ? labelChannel[label.equipmentId] : undefined
  return [{ key: `${i}`, text: label.text, point, channel, value: channel ? `${shown(channel)} ${sensors[channel]?.unit ?? ''}` : '' }]
}))
/** A channel chosen anywhere (pin, readout, sensor panel, the tour): its group's viewpoint comes into view. */
function pick(channel: string) {
  if (!sensors[channel]) return
  selected.value = channel
  const target = groups.find(item => item.id === sensors[channel].group)?.view
  if (target && names.value[target]) view.value = target
}
const trend = computed(() => canOpen('trend') && declared.value.includes(selected.value) ? { name: 'trend', query: {
  site: props.asset.site_id, equipment: props.asset.id, signal: selected.value,
  ...(props.at === null ? {} : { start: new Date(props.at - 15 * 60000).toISOString(), end: new Date(props.at + 1).toISOString() }),
} } : undefined)
const twin = computed<TwinModel>(() => {
  const spec = sensors[selected.value]
  return {
    icon: Flame, name: props.plant?.name || props.asset.site_id,
    subtitle: [t('JES dijital ikizi'), assetName(props.asset), ...(props.asset.capacity_mw != null ? [number(props.asset.capacity_mw, 1) + ' MW'] : []),
      ...(region.value ? [region.value] : [])].join(' · '),
    history: props.at !== null,
    tour: design.value === 'gediz-jes' ? { title: t('Santrali saha, kuyular ve santral alanıyla gez'), load: gedizTour, motion: props.at === null } : undefined,
    atlas: canOpen('atlas') ? { name: 'atlas', query: atlasQuery.value } : undefined,
    values: values.value, simulated: false,
    metrics: summary.map(([id, icon]) => ({ id, icon, name: t(sensors[id].name), value: shown(id), unit: sensors[id].unit })),
    metricsLabel: t('Ünite ölçümleri'),
    inspector: { selected: selected.value, tag: spec.tag, name: t(spec.name), value: shown(selected.value), unit: spec.unit, trend: trend.value },
    sensors: { ready: ordered.value.filter(k => values.value[k] != null).length,
      rows: ordered.value.map(k => ({ id: k, tag: sensors[k].tag, name: t(sensors[k].name), value: shown(k), unit: sensors[k].unit,
        ready: values.value[k] != null, title: t(sensors[k].name) + ' · ' + status(k) })),
      footer: source.value + ' · ' + (props.at === null ? t('5 sn yenileme') : utc(new Date(props.at).toISOString()) + ' UTC') },
  }
})
let timer: number | undefined
function refresh() {
  clock.value = Date.now()
  if (props.at === null && document.visibilityState === 'visible' && !readings.loading.value) readings.refresh()
}
onMounted(() => { timer = window.setInterval(refresh, 5000) })
onBeforeUnmount(() => window.clearInterval(timer))
</script>

<template>
  <PlantTwin class="geo-twin" :aria-label="t('Jeotermal dijital ikiz')" :model="twin" @select="pick">
    <template #notice>
      <p v-if="readings.error.value" class="notice error" role="alert">{{ t(readings.error.value) }} <button type="button" @click="readings.refresh">{{ t('Yeniden dene') }}</button></p>
    </template>
    <template #scene>
      <section class="twin-scene" :aria-label="t('Jeotermal dijital ikiz')">
        <header class="twin-scene-tools">
          <div v-if="design === 'gediz-jes'" class="twin-view-switch" role="group" :aria-label="t('Görünüm')">
            <button type="button" :aria-pressed="tab === 'site'" @click="openTab('site')"><MapIcon :size="15"/>{{ t('Saha görünümü') }}</button>
            <button type="button" :aria-pressed="tab === 'cycle'" @click="openTab('cycle')"><Workflow :size="15"/>{{ t('ORC çevrimi') }}</button>
            <button type="button" :aria-pressed="tab === 'machine'" @click="openTab('machine')"><Box :size="15"/>{{ t('Türbin kesiti') }}</button>
            <button type="button" :aria-pressed="tab === 'parts'" @click="openTab('parts')"><ScanSearch :size="15"/>{{ t('Santral bileşenleri') }}</button>
          </div>
        </header>
        <div v-if="tab === 'machine'" class="geo-viewport geo-machine">
          <MachineView v-if="machineContent && !machineFailed" key="machine" :content="machineContent" :focus="area" :pick="machinePick" :values="values" :motion="at === null"
            :selected="selected" :tags="tags" :open="p => !!componentOf(p.group)" @area="area = $event === 'all' ? null : $event" @pick="machinePick = $event"
            @open="openParts" @failure="machineFailed = true"/>
          <p v-else-if="machineFailed" class="geo-failed" role="status">{{ t('3B grafik kullanılamıyor. Ölçümler sağdaki listede.') }}</p>
        </div>
        <div v-else-if="tab === 'cycle'" class="geo-viewport geo-machine">
          <MachineView v-if="cycle && !cycleFailed" key="cycle" :content="cycle" :focus="cycleArea" :pick="cyclePick" :values="values" :motion="at === null"
            :selected="selected" :tags="tags" :open="p => !!stationCard(p)" @area="cycleArea = $event === 'all' ? null : $event" @pick="cyclePick = $event"
            @open="openStation" @failure="cycleFailed = true"/>
          <p v-if="cycleFailed" class="geo-failed" role="status">{{ t('ORC çevriminin 3B modeli açılamadı. Ölçümler sağdaki listede.') }}</p>
          <template v-else>
            <div class="twin-machine-legend geo-flows"><span v-for="m in media" :key="m.id"><i :style="{ background: m.colour }"/>{{ t(m.name) }}</span>
              <small>{{ t('Akış hızı ölçülen debiyle orantılıdır; yerleşim sahadaki gerçek düzen değil, akış sırasıdır.') }}</small></div>
          </template>
        </div>
        <GeothermalParts v-else-if="tab === 'parts'" :part="component" :start-pick="partsPick" :start-equipment="partsEquipment" :selected="selected" :values="values" :motion="at === null" :tags="tags"
          @part="component = $event" @select="pick" @machine="openMachine" @site="onSite"/>
        <div v-else class="geo-viewport">
          <SiteView v-if="!failed && site" class="geo-model" compact :content="site" :shot="view" :values="values" :motion="at === null"
            @project="projected = $event" @failure="failed = true"/>
          <p v-else class="geo-failed" role="status">{{ t('3B grafik kullanılamıyor. Ölçümler sağdaki listede.') }}</p>
          <TwinShotSelect v-if="!failed && shots.length" :value="view" :label="t('Saha görünümü odağı')" :options="shots" @choose="view = $event"/>
          <button v-for="pin in pins" :key="pin.key" type="button" class="geo-pin" :data-active="!!pin.channel && sensors[pin.channel]?.group === focus"
            :style="{ left: pin.point[0] + '%', top: pin.point[1] + '%' }" @click="pin.channel && pick(pin.channel)">
            <strong>{{ t(pin.text) }}</strong><span v-if="pin.value">{{ pin.value }}</span>
          </button>
        </div>
        <footer class="twin-legend">
          <small v-if="tab === 'site'">{{ t('3B saha Copernicus DEM ve OpenStreetMap verisiyle kurulmuştur. Konum, kuyu yerleri ve yerleşim temsilîdir. Kondenser fanları ölçülen fan hızıyla döner.') }}</small>
          <small v-else-if="tab === 'cycle'">{{ t('Mis-1 iki kademeli ikili çevrimi: brine iki buharlaştırıcı ve ön ısıtıcılardan geçip reenjekte edilir; her kademenin pentanı kendi türbin, reküperatör ve hava soğutmalı kondenserinden döner. Ekipman temsilîdir.') }}</small>
          <small v-else-if="tab === 'parts'">{{ t('Bileşenler ve süreç ekipmanı Mis-1 durum tablosundan boyutlandırılmış temsilî modellerdir.') }}</small>
          <small v-else>{{ t('Türbin-jeneratör Ormat OEC iki kademeli ünite düzeninde, Mis-1 durum tablosundan boyutlandırılmıştır; ölçüler temsilîdir. Mil hattı ünite üretirken 1500 dev/dk döner (ekranda yavaşlatılmış).') }}</small>
        </footer>
      </section>
    </template>
    <template #status> · {{ status(selected) }}<template v-if="points[selected]"> · <time :datetime="points[selected]!.source_time">{{ utc(points[selected]!.source_time) }} UTC</time></template></template>
  </PlantTwin>
</template>

<style scoped>
/* The shared plant frame (twin.css) in the geothermal orange. */
.geo-twin { --twin-accent:#f2a65a; --twin-ink:#2a1606; --twin-tint:#3a2614; --twin-border:#8a5a2e; }
:global(:root[data-theme=light]) .geo-twin { --twin-accent:#9a4a0c; --twin-ink:white; --twin-tint:#f6e6d6; --twin-border:#d3a77c; }
.geo-viewport { position:relative; height:min(62vh, 600px); min-height:340px; overflow:hidden; background:#b4cbe0; }
.geo-machine { background:#1d2a36; }
.geo-flows { bottom:auto; top:50px; }
.geo-failed { position:absolute; inset:0; display:grid; place-items:center; margin:0; }
.geo-pin { position:absolute; transform:translate(-50%, calc(-100% - 6px)); display:grid; gap:1px; padding:3px 8px; border:0; border-radius:6px;
  background:#101826d9; color:#fff; font-size:12px; line-height:1.25; white-space:nowrap; cursor:pointer; text-align:left; }
.geo-pin::after { content:''; position:absolute; left:50%; bottom:-5px; width:8px; height:8px; margin-left:-4px; border-radius:50%; background:#f2a65a; }
.geo-pin span { color:#f6c08a; font-variant-numeric:tabular-nums; }
.geo-pin[data-active=true] { outline:2px solid #f2a65a; }
.twin-legend small { margin-left:0; }
</style>
