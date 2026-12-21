<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { number } from '../format'
import { type GesFeed, fedPlantMW, openingClock, solarClock, twinHour } from '../feed'
import { language, t } from '../i18n'
import { checks, ratings, locate, inverterId } from '../layers/1-equipment'
import { openingView, sunAt, trackerAngleDeg } from '../layers/2-site'
import { CONDITION_RULES, FIRST_HOUR, STEP_HOURS } from '../layers/3-calc'
import { type PinPlace, SiteScene } from '../layers/4-scene'
import AlarmPanel from './AlarmPanel.vue'
import AssetTree from './AssetTree.vue'
import ChecksPanel from './ChecksPanel.vue'
import EquipmentCutaway from './EquipmentCutaway.vue'
import Inspector from './Inspector.vue'
import MaintenancePanel from './MaintenancePanel.vue'
import PerformancePanel from './PerformancePanel.vue'
import SettingsPanel from './SettingsPanel.vue'
import { activeAlarms, date, flyOnSelect, forecasts, fullDay, heatOn, historyReady, hour, keepValid, plant, rankedFindings, ranking, selectUnit, selection, spec, tab } from './state'
import { HEAT_COLOR, pinWarnings, unitName } from './units'

// A host screen names the site, gives the plant's AC rating and feeds the time and the plant's readings.
const props = defineProps<{ siteName?: string; acMw?: number; feed?: GesFeed }>()
if (props.acMw) spec.acMW = props.acMw
// The time bar follows the host's clock until the reader moves it; a button brings it back.
const following = ref(!!props.feed)
function followHost() {
  if (!props.feed) return
  const now = solarClock(props.feed.at, props.feed.longitude)
  date.value = now.date
  hour.value = twinHour(now.hour)
  following.value = true
}
// At night the twin opens on that day's morning instead, so the site is in sun; the button returns to the screen's time.
if (props.feed) {
  const start = openingClock(props.feed.at, props.feed.longitude)
  date.value = start.date
  hour.value = start.hour
  following.value = start.follow
}
watch(() => props.feed?.at, () => following.value && followHost())
watch(() => props.acMw, (mw) => {
  if (mw) spec.acMW = mw
})
const leaveHost = () => { following.value = false }
const fedMW = computed(() => (props.feed ? fedPlantMW(props.feed) : null))
/** The twin's own plant output at the hour on the time bar, MW, to set beside the host's. */
const twinMW = computed(() => {
  const step = Math.round((hour.value - FIRST_HOUR) / STEP_HOURS)
  const kw = fullDay.value.plantKw[Math.min(fullDay.value.plantKw.length - 1, Math.max(0, step))]
  return Number.isFinite(kw) ? kw / 1000 : null
})
const fed = (value: number | null | undefined, digits: number, unit: string) => (value === null || value === undefined ? '—' : `${number(value, digits)} ${unit}`)

const canvas = ref<HTMLCanvasElement | null>(null)
let scene: SiteScene | null = null
const playing = ref(false)
let timer = 0
const inspecting = ref(false)
const leftOpen = ref(true)
const rightOpen = ref(true)
const selectedUnit = computed(() => locate(plant.value, selection.value))
const cabinetAddress = computed(() => {
  const u = selectedUnit.value
  if (u?.type === 'station') return selection.value
  if (u && 'local' in u) return inverterId(u.station, u.local)
  return inverterId(u && 'station' in u ? u.station : 1, 1)
})
function inspectCabinet() {
  selectUnit(cabinetAddress.value)
  inspecting.value = true
}

const r = computed(() => ratings(plant.value))
const facts = computed(() => {
  const p = plant.value, tracker = p.structure.kind === 'tracker'
  return [
    [r.value.stations, t('istasyon')], [p.inverters, t('inverter')], [r.value.strings, t('string')], [r.value.modules, t('modül')],
    [r.value.structures, tracker ? t('tracker') : t('tabla')], ...(tracker ? [[r.value.motors, t('motor')]] : []),
  ] as [number, string][]
})
const failing = computed(() => checks(plant.value).filter((c) => !c.ok).length)
const sun = computed(() => sunAt(date.value, hour.value))
const angle = computed(() => (plant.value.structure.kind === 'tracker' ? trackerAngleDeg(sun.value, plant.value.structure.maxAngleDeg) : 0))

// Right click on the scene: the unit under the pointer and the units above it, each one click away.
type MenuItem = { id: string; label: string; enter: boolean }
const menu = ref<{ x: number; y: number; items: MenuItem[] } | null>(null)
function openMenu(id: string, x: number, y: number) {
  const parts = id.split('.'), items: MenuItem[] = []
  for (let n = parts.length; n >= 1; n--) {
    const address = parts.slice(0, n).join('.'), unit = locate(plant.value, address)
    if (!unit) continue
    items.push({ id: address, label: `${unitName(unit, plant.value)} · ${address}`, enter: false })
    if (unit.type === 'inverter' || unit.type === 'station') items.push({ id: address, label: `${t('İç görünüm')} · ${address}`, enter: true })
  }
  if (id !== 'PLANT') items.push({ id: 'PLANT', label: t('Santral'), enter: false })
  const width = canvas.value?.clientWidth ?? 600, height = canvas.value?.clientHeight ?? 600
  menu.value = { x: Math.max(4, Math.min(x, width - 250)), y: Math.max(4, Math.min(y, height - 34 * items.length - 12)), items }
}
function chooseFromMenu(item: MenuItem) {
  menu.value = null
  if (item.enter) {
    selectUnit(item.id, false)
    inspecting.value = true
  } else selectUnit(item.id, true)
}
const closeMenu = (event: Event) => {
  if (event instanceof KeyboardEvent ? event.key === 'Escape' : !(event.target as HTMLElement | null)?.closest('.ctx-menu')) menu.value = null
}
const clock = computed(() => `${String(Math.floor(hour.value)).padStart(2, '0')}:${String(Math.round((hour.value % 1) * 60)).padStart(2, '0')}`)

onMounted(() => {
  if (!canvas.value) return
  scene = new SiteScene(canvas.value)
  scene.updateGridLabel(t('Şebeke bağlantısı'))
  scene.onEnter = (id) => {
    selectUnit(id, false)
    inspecting.value = true
  }
  // A click in the scene also brings the camera closer, so the reader need not scroll all the way in.
  scene.onPick = (id) => {
    menu.value = null
    selectUnit(id, true)
  }
  scene.onMenu = openMenu
  window.addEventListener('pointerdown', closeMenu)
  window.addEventListener('keydown', closeMenu)
  scene.onPins = (places) => {
    pinPlaces.value = places
  }
  scene.setPlant(plant.value)
  scene.setSun(date.value, hour.value)
  // By day the twin opens beside an inverter, a little above the rows; at night, over the whole site.
  if (openingView(date.value, hour.value) === 'field') scene.view('field', false)
  scene.select(selection.value)
  scene.setPins([...pinned.value.keys()])
  // The history takes a moment to work out: let the page settle first.
  const later = window.requestIdleCallback ?? ((run: () => void) => window.setTimeout(run, 800))
  later(() => {
    historyReady.value = true
  })
})
onBeforeUnmount(() => {
  window.clearInterval(timer)
  window.removeEventListener('pointerdown', closeMenu)
  window.removeEventListener('keydown', closeMenu)
  scene?.dispose()
})

watch(plant, (next) => {
  inspecting.value = false
  keepValid()
  scene?.setPlant(next)
  scene?.select(selection.value)
})
watch(selection, (id) => {
  if (!['station', 'inverter'].includes(selectedUnit.value?.type ?? '')) inspecting.value = false
  scene?.select(id, flyOnSelect.value)
  flyOnSelect.value = false
})
watch(language, () => scene?.updateGridLabel(t('Şebeke bağlantısı')))
watch([date, hour], () => scene?.setSun(date.value, hour.value))
// The heat view follows the ranking: the plant, the day and the alarms all feed it.
const paintHeat = () => scene?.setHeat(heatOn.value ? ranking.value.map((row) => ({ id: row.id, color: HEAT_COLOR[row.heat] })) : null)
watch([heatOn, ranking], paintHeat)
// A small pin over each unit with a maintenance warning: today's from the day's signals, and, once the history is
// worked out, what it says is coming. The pin's tooltip lists them; a click selects the unit.
const pinned = computed(() =>
  pinWarnings(
    rankedFindings.value.filter((finding) => CONDITION_RULES.has(finding.rule)),
    forecasts.value,
  ),
)
const pinPlaces = shallowRef<PinPlace[]>([])
watch(pinned, (map) => scene?.setPins([...map.keys()]))
const pinTitle = (id: string) => [id, ...(pinned.value.get(id) ?? []).map((warning) => `• ${warning.text}`)].join('\n')

// The scene paints an alarm only while it is in force at the hour on the time bar.
watch(
  [activeAlarms, hour],
  ([list, now]) => scene?.setMarks(list.filter((a) => now >= a.from && now < a.to).map((a) => ({ id: a.unitId, severity: a.kind.severity, cables: a.kind.cables }))),
  { deep: true },
)

function play() {
  leaveHost()
  playing.value = !playing.value
  window.clearInterval(timer)
  if (playing.value) {
    if (hour.value >= 19.5) hour.value = 5
    timer = window.setInterval(() => {
      hour.value = hour.value >= 19.5 ? 5 : Math.round((hour.value + 0.1) * 10) / 10
    }, 60)
  }
}
</script>

<template>
  <div class="app" :class="{ 'left-closed': !leftOpen, 'right-closed': !rightOpen }">
    <header>
      <div class="brand">
        <small>{{ siteName ? t('{site} · temsili yerleşim', { site: siteName }) : t('Temsili yerleşim · gerçek bir santral değil') }}</small>
        <h1>{{ t('GES dijital ikizi') }}</h1>
      </div>
      <div class="facts">
        <span v-for="[value, label] in facts" :key="label"><b>{{ number(value, 0) }}</b> {{ label }}</span>
        <span><b>{{ number(r.dcKwp / 1000, 1) }}</b> MWp · <b>{{ number(plant.exportMW, 0) }}</b> MW {{ t('ihracat') }}</span>
      </div>
      <div v-if="feed" class="fed" :title="t('Ekrandan gelen değerler; ikizin değeri aynı saatte kendi temsili santralinden')">
        <span>{{ feed.basis === 'monitor' ? t('İzleme') : t('Simülasyon') }}</span>
        <span>{{ t('Işınım') }} <b>{{ fed(feed.poa, 0, 'W/m²') }}</b></span>
        <span>{{ t('Ortam') }} <b>{{ fed(feed.ambient, 1, '°C') }}</b></span>
        <span>{{ t('GES gücü') }} <b>{{ fed(fedMW, 1, 'MW') }}</b></span>
        <span>{{ t('İkiz') }} <b>{{ fed(twinMW, 1, 'MW') }}</b></span>
        <button v-if="!following" type="button" @click="followHost">{{ t('Ekranın saatine dön') }}</button>
      </div>
    </header>

    <aside v-show="leftOpen" id="site-sidebar" class="left">
      <SettingsPanel />
      <AssetTree />
    </aside>

    <main class="stage">
        <button class="edge-toggle left-edge" type="button" aria-controls="site-sidebar" :aria-expanded="leftOpen" :title="leftOpen ? t('Sol paneli kapat') : t('Sol paneli aç')" :aria-label="leftOpen ? t('Sol paneli kapat') : t('Sol paneli aç')" @click="leftOpen = !leftOpen"><i class="panel-icon left-icon" aria-hidden="true" /></button>
        <button class="edge-toggle right-edge" type="button" aria-controls="inspector-sidebar" :aria-expanded="rightOpen" :title="rightOpen ? t('Sağ paneli kapat') : t('Sağ paneli aç')" :aria-label="rightOpen ? t('Sağ paneli kapat') : t('Sağ paneli aç')" @click="rightOpen = !rightOpen"><i class="panel-icon right-icon" aria-hidden="true" /></button>
      <canvas v-show="!inspecting" ref="canvas" :aria-label="t('Santralin üç boyutlu temsili')" />
      <div v-if="!inspecting" class="pins">
        <button
          v-for="pin in pinPlaces" :key="pin.id" type="button" class="pin" :class="{ near: pinned.get(pin.id)?.some((w) => w.near) }"
          :style="{ left: `${pin.x}px`, top: `${pin.y}px` }" :title="pinTitle(pin.id)" :aria-label="`${t('Bakım uyarısı')}: ${pinTitle(pin.id)}`"
          @click="selectUnit(pin.id, true)"
        >!</button>
      </div>
      <div v-if="!inspecting" class="overlay top">
        <div class="seg">
          <span class="cap">{{ t('Sol tık seçer · sağ tık üst birimleri listeler') }}</span>
        </div>
        <div class="seg">
          <button type="button" @click="scene?.view('site')">{{ t('Saha') }}</button>
          <button type="button" @click="scene?.view('top')">{{ t('Üstten') }}</button>
          <button type="button" @click="scene?.view('eye')">{{ t('Göz hizası') }}</button>
        </div>
      </div>
      <ul v-if="menu && !inspecting" class="ctx-menu" :style="{ left: `${menu.x}px`, top: `${menu.y}px` }">
        <li v-for="item in menu.items" :key="`${item.id}-${item.enter}`"><button type="button" @click="chooseFromMenu(item)">{{ item.label }}</button></li>
      </ul>
      <button v-if="!inspecting" type="button" class="inspect-entry" @click="inspectCabinet"><span>{{ t('İç görünüm') }} ↗</span><b>{{ cabinetAddress }}</b><small>{{ t('Sahada ekipmana çift tıklayın') }}</small></button>
      <div v-if="!inspecting" class="overlay bottom">
        <button type="button" class="play" :aria-label="playing ? t('Durdur') : t('Oynat')" @click="play">{{ playing ? '❚❚' : '▶' }}</button>
        <input v-model="date" type="date" :aria-label="t('Tarih')" @input="leaveHost" />
        <input v-model.number="hour" type="range" min="4" max="20" step="0.1" :aria-label="t('Saat')" @input="leaveHost" />
        <b class="clock">{{ clock }}</b>
        <span class="sun">
          <template v-if="sun.up > 0.02">{{ t('Güneş yüksekliği {n}°', { n: number(sun.altitudeDeg, 0) }) }}</template>
          <template v-else>{{ t('Güneş ufkun altında') }}</template>
          <template v-if="plant.structure.kind === 'tracker' && sun.up > 0.02"> · {{ t('Tracker açısı') }} {{ number(Math.round(angle) + 0, 0) }}°</template>
          <template v-if="plant.structure.kind === 'fixed'"> · {{ t('Tabla eğimi') }} {{ plant.structure.tiltDeg }}°</template>
        </span>
      </div>
      <EquipmentCutaway v-if="inspecting" :key="cabinetAddress" :address="cabinetAddress" :station="selectedUnit?.type === 'station'" @close="inspecting=false" />
    </main>
    <aside v-show="rightOpen" id="inspector-sidebar" class="right">
      <nav class="tabs">
        <button type="button" :class="{ on: tab === 'inspect' }" @click="tab = 'inspect'">{{ t('Detay') }}</button>
        <button type="button" :class="{ on: tab === 'performance' }" @click="tab = 'performance'">{{ t('Performans') }}</button>
        <button type="button" :class="{ on: tab === 'maintenance' }" @click="tab = 'maintenance'">{{ t('Bakım') }}</button>
        <button type="button" :class="{ on: tab === 'alarms' }" @click="tab = 'alarms'">{{ t('Alarmlar') }}<i v-if="activeAlarms.length">{{ activeAlarms.length }}</i></button>
        <button type="button" :class="{ on: tab === 'checks' }" @click="tab = 'checks'">{{ t('Kontroller') }}<i v-if="failing" class="bad">{{ failing }}</i></button>
      </nav>
      <div class="tab-body">
        <Inspector v-if="tab === 'inspect'" @grid-view="scene?.viewGridConnection()" />
        <PerformancePanel v-else-if="tab === 'performance'" />
        <MaintenancePanel v-else-if="tab === 'maintenance'" />
        <AlarmPanel v-else-if="tab === 'alarms'" />
        <ChecksPanel v-else />
      </div>
    </aside>
  </div>
</template>