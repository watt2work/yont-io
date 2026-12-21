<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { energy, number, power as powerText } from '../format'
import Icon, { type IconName } from '../Icon.vue'
import { t } from '../i18n'
import EquipmentView from '../layers/1-equipment/EquipmentView.vue'
import { blocksFor, type Plant, ratings, representativePlant } from '../layers/1-equipment'
import type { StationPin } from '../../transformer/scene'
import GridView from '../layers/2-grid/GridView.vue'
import { altitudeFactor, ambientAt, type Connection, representativeConnection, representativeSite, SEASON_START, type Season, type SiteProfile } from '../layers/2-grid'
import CalcView from '../layers/3-calc/CalcView.vue'
import SimCharts from '../layers/3-calc/SimCharts.vue'
import EmsPanel from '../layers/3-calc/EmsPanel.vue'
import BatteryView from '../layers/4-scene/BatteryView.vue'
import { levelOf, type Path } from '../layers/4-scene'
import {
  advanceSim, alarmsOf, batteryView, type CellInputs, createSim, packFor, type Duty, dutyOf, type FaultScenario, sohAfter, TYPICAL_DUTY, type Pack, type PlantSim, type ProfileKind, profileShare, type SimSample, scenarioFaults, setSimFaults, simPack,
  simAmbient, simReadings, simTotals, usageData, CASE_IDS, type CaseId, type CaseResult, caseTime, runCase, type EmsLedger, type EmsSettings, emptyLedger, emsSetpoint, emsSite, emsState, normalizeEms, recordEms, simSoc,
} from '../layers/3-calc'
import ConceptsView from '../layers/5-knowledge/ConceptsView.vue'
import { emptyBook, logPlantChange, passportEvents, type RecordBook, syncEvents } from '../layers/6-records'
import RecordsView from '../layers/6-records/RecordsView.vue'
import { caseFocus } from './case-cards'
import CasesView from './CasesView.vue'
import PresentationTour from './PresentationTour.vue'
import { STEPS, stagePlant } from './presentation'
import { fedSliders, type TwinFeed } from './feed'
import { restore as storedSetting, save } from './storage'

const props = defineProps<{demonstration?:boolean; siteName?:string; feed?:TwinFeed; stations?: readonly StationPin[]}>()
// A block transformer's pin opens its twin in the host page.
const emit = defineEmits<{ station: [id: string] }>()
// The public example starts fresh and keeps edits in memory for this visit.
function restore<T extends object>(key: string, fallback: T): T {
  return props.demonstration ? fallback : storedSetting(key, fallback)
}

const unsavedKeys = ref(new Set<string>())
function persist(key: string, value: unknown) {
  if (props.demonstration) return
  if (save(key, value)) unsavedKeys.value.delete(key)
  else unsavedKeys.value.add(key)
}

// The standalone application: one page per layer, with a simple scenario standing in for live readings.
type Page = 'scene' | 'cases' | 'equipment' | 'grid' | 'calc' | 'knowledge' | 'records'
const page = ref<Page>('scene')
const plant = ref<Plant>(restore('plant', representativePlant()))
const connection = ref<Connection>(restore('connection', representativeConnection()))
watch(plant, (value) => persist('plant', value), { deep: true })
watch(connection, (value) => persist('connection', value), { deep: true })
const site = ref<SiteProfile>(restore('site', representativeSite()))
watch(site, (value) => persist('site', value), { deep: true })
// The run starts at midnight on a typical day of the chosen season; the site layer gives the weather of each hour.
const season = ref<Season>('summer')
const seasonOptions = computed<{ id: Season; label: string }[]>(() => [
  { id: 'winter', label: t('Kış') }, { id: 'spring', label: t('İlkbahar') }, { id: 'summer', label: t('Yaz') }, { id: 'autumn', label: t('Sonbahar') },
])
const outdoorAt = (tS: number) => ambientAt(site.value, SEASON_START[season.value] + tS / 86400)

// The presentation tour borrows the scene for a while: a template plant or a fault for a step, never saved, and the
// user's own plant and scenario back when it ends.
const presenting = ref<number | null>(null)
const phase = ref(0)
watch(presenting, () => { phase.value = 0 }, { flush: 'sync' })
// A step on another plant is staged behind a short curtain: building a large site takes the page a moment, and the
// curtain hides that pause instead of showing the scene stall. The step on the stage may lag the one in the tour by it.
const staged = ref<number | null>(null)
const curtain = ref(false)
let staging = 0
watch(presenting, (index) => {
  clearTimeout(staging)
  if (index === null) { staged.value = null; curtain.value = false; return }
  if (staged.value !== null && STEPS[staged.value].plant === STEPS[index].plant) { staged.value = index; return }
  curtain.value = true
  staging = window.setTimeout(() => {
    staged.value = index
    nextTick(() => { staging = window.setTimeout(() => { curtain.value = false }, 260) })
  }, 260)
}, { flush: 'sync' })
const step = computed(() => (staged.value === null ? null : STEPS[staged.value]))
const shown = computed(() => (step.value ? stagePlant(step.value.plant, plant.value) : plant.value))
const r = computed(() => ratings(shown.value))
const power = ref(-0.6), soc = ref(41), rack = ref(31)
// Age: years of the duty set on the calculations page, turned into a state of health the cells then carry.
const duty = ref<Duty>(restore('duty', { ...TYPICAL_DUTY }))
watch(duty, (value) => persist('duty', value), { deep: true })
const age = ref(0)
const health = computed(() => (age.value > 0 ? sohAfter(plant.value.cell, duty.value, age.value).soh : 100))
const sliderValues = computed(() => ({ battery: power.value * r.value.plantMW, soc: soc.value, rack: rack.value, soh: health.value }))
// A fault picked here shifts the values of one unit; the scene and the panel find it from the values.
const fault = ref<FaultScenario>('none')
// A case that opened the twin may bring its own faults (B07: every failed module); otherwise the scenario's.
const loadedCase = ref<CaseResult | null>(null)
const faults = computed(() => (!step.value && loadedCase.value?.faults) || scenarioFaults(step.value ? step.value.fault : fault.value, shown.value, shown.value.blocks))
const faultOptions = computed<{ id: FaultScenario; label: string }[]>(() => [
  { id: 'none', label: t('Arıza yok') }, { id: 'hot-cell', label: t('Isınan hücre') }, { id: 'weak-cell', label: t('Zayıf hücre') },
  { id: 'cooling', label: t('Raf soğutma arızası') }, { id: 'pcs-heat', label: t('PCS aşırı ısınma') },
  { id: 'hvac-fail', label: t('Soğutma ünitesi durdu') }, { id: 'hvac-fouled', label: t('Soğutma ünitesi kondenseri kirli') }, { id: 'fire', label: t('Hücre gaz çıkarıyor (yangın alarmı)') },
  { id: 'comms-loss', label: t('Haberleşme kesildi') }, { id: 'aux-loss', label: t('Yardımcı güç kesildi') }, { id: 'all', label: t('Hepsi birden') },
])
// Time: the scenario values are the starting point; playing runs the plant model through time from there.
const profile = ref<ProfileKind | 'ems'>('manual')
const profileOptions = computed<{ id: ProfileKind | 'ems'; label: string }[]>(() => [
  { id: 'manual', label: t('Elle (güç kaydırıcısı)') }, { id: 'daily', label: t('Günlük çevrim') }, { id: 'ems', label: t('EMS (çalışma modları)') },
])
// The energy management system: its stacked functions decide the power each step, and the ledger keeps what they did.
const emsSettings = ref<EmsSettings>(normalizeEms(restore<Partial<EmsSettings>>('ems', {}), r.value.plantMW))
watch(emsSettings, (value) => persist('ems', value), { deep: true })
let ledger: EmsLedger = emptyLedger()
let emsMemory = emsState()
const emsView = shallowRef<EmsLedger | null>(null)
const SPEEDS = [{ s: 60, label: '1 dk/s' }, { s: 600, label: '10 dk/s' }, { s: 3600, label: '1 sa/s' }]
const speed = ref(600)
const running = ref(false)
let sim: PlantSim | null = null
let timer = 0
type Frame = { pack: Pack; values: { battery: number; soc: number; rack: number; soh: number }; history: SimSample[]; tS: number; totals: ReturnType<typeof simTotals>; ambientC: number }
const frame = shallowRef<Frame | null>(null)
// The duty the last run showed, offered to the calculations page.
const measured = shallowRef<Duty | null>(null)
const blocks = computed(() => blocksFor(shown.value, r.value.plantMWh))
const request = (tS: number) => {
  if (profile.value === 'ems') {
    const settings = emsSettings.value
    return emsSetpoint(settings, emsSite(settings, tS), tS, { soc: sim ? simSoc(sim) : soc.value, plantMW: r.value.plantMW, plantMWh: r.value.plantMWh }, emsMemory).mw
  }
  return (profileShare(profile.value, tS) ?? power.value) * r.value.plantMW
}
function publish() {
  if (!sim) return
  frame.value = { pack: simPack(sim), values: { ...simReadings(sim), soh: sim.params.soh }, history: [...sim.history], tS: sim.tS, totals: simTotals(sim), ambientC: simAmbient(sim) }
  measured.value = dutyOf(sim.history, plant.value) ?? measured.value
  emsView.value = profile.value === 'ems' ? { ...ledger, history: [...ledger.history] } : null
}
function tick() {
  if (!sim) return
  advanceSim(sim, request, speed.value / 4, speed.value >= 3600 ? 60 : 30,
    profile.value === 'ems' ? (s, fromS, dtS) => recordEms(ledger, emsSettings.value, fromS, dtS, s.actualMW, simSoc(s), emsMemory) : undefined)
  publish()
}
function play() {
  if (!sim) sim = createSim({ soc: soc.value, power: request(0), rackTemp: rack.value, plant: shown.value, blocks: blocks.value, faults: faults.value, soh: health.value,
    climate: { ambientAt: outdoorAt, capacityFactor: altitudeFactor(site.value.altitudeM) } })
  running.value = true
  publish()
  clearInterval(timer)
  timer = window.setInterval(tick, 250)
}
function pause() { running.value = false; clearInterval(timer) }
function restart() { pause(); sim = null; frame.value = null; ledger = emptyLedger(); emsMemory = emsState(); emsView.value = null }
watch(faults, (list) => { if (sim) setSimFaults(sim, list) })
watch([shown, site, season], restart, { deep: true })
watch(profile, () => { ledger = emptyLedger(); emsMemory = emsState(); emsView.value = null })
const ambientNow = computed(() => frame.value?.ambientC ?? outdoorAt(0))

onBeforeUnmount(pause)
// A host's readings stand in for the sliders while no model run, case or tour step holds the plant.
watch(() => props.feed, (feed) => {
  if (!feed || frame.value || loadedCase.value || staged.value !== null) return
  const fed = fedSliders(feed, r.value.plantMW)
  if (fed.power !== null) power.value = fed.power
  if (fed.soc !== null) soc.value = Math.max(0, Math.min(100, fed.soc))
  if (fed.rack !== null) rack.value = fed.rack
}, { immediate: true, deep: true })
const values = computed(() => frame.value?.values ?? sliderValues.value)
const startHint = computed(() => t('Kaydırıcı başlangıç değerini tutar; değiştirmek için başa dönün.'))
const clock = computed(() => {
  const minutes = Math.floor((frame.value?.tS ?? 0) / 60)
  return `${t('Gün')} ${Math.floor(minutes / 1440) + 1} · ${String(Math.floor((minutes % 1440) / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
})
// The plant's cells and alarms, worked out here once so the records keep the event history whichever page is open;
// the scene gets the same cells and does not work them out again.
const sceneSite = computed(() => ({ plant: shown.value, capacityMW: r.value.plantMW, capacityMWh: r.value.plantMWh, blocks: blocks.value }))
const sceneState = computed(() => batteryView(values.value, sceneSite.value))
const sceneInputs = computed<CellInputs>(() => ({
  soc: sceneState.value.soc, power: sceneState.value.power, rackTemp: sceneState.value.rackTemp, capacityMW: r.value.plantMW, plant: shown.value,
  faults: faults.value, blocks: blocks.value, soh: sceneState.value.soh ?? undefined, ambientC: ambientNow.value, pack: frame.value?.pack,
}))
const scenePack = computed(() => packFor(sceneInputs.value))
const liveAlarms = computed(() => alarmsOf(sceneState.value, { ...sceneInputs.value, pack: scenePack.value }))
const alarmSeverity = computed(() =>
  liveAlarms.value.some((alarm) => alarm.level === 'critical') ? 'critical' : liveAlarms.value.length ? 'warning' : 'normal',
)

// Records (layer 6): plant edits go to the change log, alarms to the event history.
const book = shallowRef<RecordBook>(restore('records', emptyBook()))
watch(book, (value) => persist('records', value))
const operator = ref<string>(restore('operator', { name: t('Operatör') }).name)
watch(operator, (name) => persist('operator', { name }))
watch(plant, (after, before) => {
  if (after !== before) book.value = logPlantChange(book.value, before, after, operator.value.trim() || t('Bilinmiyor'), new Date().toISOString())
})
// Usage data for the battery passport: health from the age slider (or the running plant), cycles before the log from
// the age and duty, the log and totals from the last run, negative events from the records.
const usage = computed(() => usageData({
  plant: plant.value, soh: frame.value?.values.soh ?? health.value, history: frame.value?.history ?? [],
  totals: frame.value?.totals ?? { chargedMWh: 0, dischargedMWh: 0, cycles: 0 },
  priorCycles: age.value * 365 * duty.value.cyclesPerDay, events: passportEvents(book.value),
}))
// The tour's staged faults are a demonstration, not events of the plant: they stay out of the records.
watch(liveAlarms, (list) => { if (presenting.value !== null) return; book.value = syncEvents(book.value, list, new Date().toISOString(), frame.value ? clock.value : undefined) }, { immediate: true })
const pages = computed<{ id: Page; label: string; icon: IconName }[]>(() => [
  { id: 'equipment', label: t('Ekipman'), icon: 'equipment' }, { id: 'grid', label: t('Şebeke ve saha'), icon: 'grid' },
  { id: 'calc', label: t('Hesap'), icon: 'calc' }, { id: 'scene', label: t('3B saha'), icon: 'scene' }, { id: 'cases', label: t('Vakalar'), icon: 'alert' },
  { id: 'knowledge', label: t('Kavramlar'), icon: 'knowledge' }, { id: 'records', label: t('Kayıtlar'), icon: 'records' },
])
const current = computed(() => pages.value.find((item) => item.id === page.value)?.label ?? '')
// The stage of the tour's step for the scene: the camera goes down to the first alarm when the step asks for it.
const director = computed(() => {
  const now = step.value
  if (!now) return null
  const beat = now.beats?.[phase.value] ?? {}
  let at = beat.at ?? now.at
  if ('alarm' in at) {
    const alarm = liveAlarms.value.find((item) => item.at.rack) ?? liveAlarms.value[0]
    const depth = ['block', 'rack', 'module'].indexOf(at.alarm)
    at = alarm ? Object.fromEntries((['block', 'rack', 'module'] as const).slice(0, depth + 1).map((key) => [key, alarm.at[key] ?? 1])) : {}
  }
  return {
    at, xray: !!now.xray, pick: beat.pick !== undefined ? beat.pick : beat.at && levelOf(beat.at as Path) !== 'site' ? null : now.pick ?? null,
    build: now.build ? (staged.value ?? 0) + 1 : 0, scene: now.plant, explode: !!beat.explode, heat: !!beat.heat, hero: !!now.hero,
  }
})
// The visible start button works from any layer: it opens the scene first, then the tour.
function startTour() {
  if (presenting.value !== null) { presenting.value = null; return }
  page.value = 'scene'
  void nextTick(() => present())
}
function present() {
  if (presenting.value !== null) { presenting.value = null; return }
  pause(); restart()
  presenting.value = 0
}
// Operator cases: a case opens the twin at its decision moment, the plant run up to it with the fault in it, and the
// camera on the rack with the pack picked, in x-ray with the heat map. A link can ask for it: ?case=B01 for the case,
// with &view=twin for the twin.
const caseId = ref<CaseId>('B01')
const focus = shallowRef<{ at: Path; pick: string | null; xray: boolean; heat: boolean; key: number } | null>(null)
function openCase(run: CaseResult) {
  presenting.value = null
  restart()
  fault.value = run.fault?.kind ?? 'none'
  // A wear case opens the twin at the plant's age and duty, so its health matches the run.
  if (run.ageing) { age.value = run.ageing.years; duty.value = { ...run.ageing.duty } }
  profile.value = 'manual'
  power.value = run.share
  soc.value = run.startSoc
  sim = run.sim
  publish()
  loadedCase.value = run
  page.value = 'scene'
  focus.value = { ...caseFocus(run), key: Date.now() }
}
// The case stays loaded until the scenario is changed by hand or the run starts over.
watch(fault, (now) => { if (loadedCase.value && now !== (loadedCase.value.fault?.kind ?? 'none')) loadedCase.value = null })
watch(frame, (now) => { if (!now) loadedCase.value = null })
const askedCase = new URLSearchParams(location.search).get('case')?.toUpperCase()
if (askedCase && (CASE_IDS as string[]).includes(askedCase)) {
  caseId.value = askedCase as CaseId
  if (new URLSearchParams(location.search).get('view') === 'twin') openCase(runCase(caseId.value, plant.value))
  else page.value = 'cases'
}
function reset() {
  restart(); plant.value = representativePlant(); connection.value = representativeConnection(); site.value = representativeSite()
}
</script>

<template>
  <div class="app">
    <aside class="side">
      <div class="brand">
        <span class="brand-mark"><Icon name="section" :size="25"/></span>
        <span><strong>BESS Twin</strong><small>{{ t('Batarya depolama ikizi') }}</small></span>
      </div>
      <div>
        <h2>{{ t('Katmanlar') }}</h2>
        <nav :aria-label="t('Katmanlar')">
          <button v-for="item in pages" :key="item.id" type="button" :aria-current="page === item.id ? 'page' : undefined" @click="page = item.id">
            <Icon :name="item.icon"/>{{ item.label }}
          </button>
        </nav>
      </div>
      <p class="side-foot">{{ t('Temsili veriler. Gerçek bir üreticiyi ya da tesisi anlatmaz.') }}</p>
    </aside>
    <div class="shell">
      <header class="top">
        <h1>{{ siteName ?? t(shown.name) }}</h1>
        <span class="sep">/</span>
        <span class="crumb">{{ current }}</span>
        <span class="chip">{{ powerText(r.plantMW) }} · {{ energy(r.plantMWh) }}</span>
        <span class="chip"><i/>{{ frame ? t('Model verisi') : feed && !loadedCase ? t(feed.basis === 'monitor' ? 'İzleme verisi' : 'GES simülasyonu') : t('Senaryo verisi') }}</span>
        <span class="spacer"/>
        <button type="button" class="primary tour-start" :aria-pressed="presenting !== null" @click="startTour">
          <Icon name="tour" :size="16"/>{{ presenting !== null ? t('Sunumu kapat') : t('Sunum modunu aç') }}</button>
        <button type="button" class="icon-button" :title="t('Örneğe dön')" :aria-label="t('Örneğe dön')" @click="reset"><Icon name="reset"/></button>
      </header>
      <main>
        <div role="alert">
          <p v-if="unsavedKeys.size" class="storage-warning">
            {{ t('Bazı değişiklikler kaydedilemedi. Sayfayı yenilerseniz veya kapatırsanız bu değişiklikler kaybolur.') }}
          </p>
        </div>
        <template v-if="page === 'scene'">
          <section class="site-status" :aria-label="t('Tesis durumu')">
            <dl class="site-metrics">
              <div><dt><Icon name="flow" :size="22"/>{{ t('Aktif güç') }}</dt><dd>{{ number(values.battery, 1) }} <small>MW</small></dd></div>
              <div><dt><Icon name="equipment" :size="22"/>{{ t('Doluluk') }}</dt><dd>{{ number(values.soc, 1) }} <small>%</small></dd></div>
              <div><dt><Icon name="temperature" :size="22"/>{{ t('Raf sıcaklığı') }}</dt><dd>{{ number(values.rack, 1) }} <small>°C</small></dd></div>
              <div :data-severity="alarmSeverity"><dt><Icon :name="liveAlarms.length ? 'alert' : 'check'" :size="22"/>{{ t('Alarmlar') }}</dt><dd>{{ liveAlarms.length }}
                <small>{{ t(alarmSeverity === 'critical' ? 'Kritik' : alarmSeverity === 'warning' ? 'Uyarı' : 'Olağan') }}</small></dd></div>
            </dl>
            <details class="scenario-settings">
              <summary><Icon name="sliders"/>{{ t('Senaryo ayarları') }}<Icon name="down" :size="14"/></summary>
              <div class="scenario">
                <label><span>{{ t('Güç') }}<output>{{ number(values.battery, 1) }} MW</output></span>
                  <input v-model.number="power" type="range" min="-1" max="1" step="0.05" :disabled="profile !== 'manual'"></label>
                <label><span>{{ t('Doluluk') }}<output>{{ number(frame ? frame.values.soc : soc, 0) }} %</output></span>
                  <input v-model.number="soc" type="range" min="0" max="100" step="1" :disabled="!!frame" :title="frame ? startHint : undefined"></label>
                <label><span>{{ t('Raf sıcaklığı') }}<output>{{ number(frame ? frame.values.rack : rack, 0) }} °C</output></span>
                  <input v-model.number="rack" type="range" min="10" max="55" step="1" :disabled="!!frame" :title="frame ? startHint : undefined"></label>
                <label><span>{{ t('Yaş') }}<output>{{ age }} {{ t('yıl') }} · SOH {{ number(health, 1) }} %</output></span>
                  <input v-model.number="age" type="range" min="0" max="20" step="1" :disabled="!!frame" :title="frame ? startHint : t('Hesap sayfasındaki kullanım profiliyle yaşlandırılır')"></label>
                <label><span>{{ t('Arıza senaryosu') }}</span>
                  <select v-model="fault"><option v-for="item in faultOptions" :key="item.id" :value="item.id">{{ item.label }}</option></select></label>
                <fieldset class="time"><legend class="sr-only">{{ t('Zaman') }}</legend>
                  <label><span>{{ t('Mevsim') }}<output>{{ number(ambientNow, 0) }} °C</output></span>
                    <select v-model="season"><option v-for="item in seasonOptions" :key="item.id" :value="item.id">{{ item.label }}</option></select></label>
                  <label><span>{{ t('Güç profili') }}</span>
                    <select v-model="profile"><option v-for="item in profileOptions" :key="item.id" :value="item.id">{{ item.label }}</option></select></label>
                  <button type="button" class="icon-button play" :aria-pressed="running" :title="running ? t('Durdur') : t('Oynat')" :aria-label="running ? t('Durdur') : t('Oynat')"
                    @click="running ? pause() : play()"><Icon :name="running ? 'pause' : 'play'"/></button>
                  <fieldset class="segmented"><legend class="sr-only">{{ t('Hız') }}</legend>
                    <button v-for="item in SPEEDS" :key="item.s" type="button" :aria-pressed="speed === item.s" @click="speed = item.s">{{ item.label }}</button>
                  </fieldset>
                  <output class="clock" :class="{ live: running }">{{ clock }}</output>
                  <button type="button" class="icon-button" :disabled="!frame" :title="t('Başa dön')" :aria-label="t('Başa dön')" @click="restart"><Icon name="restart"/></button>
                </fieldset>
              </div>
            </details>
          </section>
          <p v-if="loadedCase" class="case-strip"><Icon name="alert" :size="15"/>
            <span>{{ t('{id} vakası: ikiz, vakanın karar anını gösteriyor ({clock}).', { id: loadedCase.id, clock: caseTime(loadedCase, loadedCase.endS) }) }}</span>
            <button type="button" class="ghost" @click="page = 'cases'">{{ t('Vakaya dön') }}</button></p>
          <BatteryView :values="values" :capacity-m-w="r.plantMW" :capacity-m-wh="r.plantMWh" :plant="shown" :source="frame ? t('Model') : t('Senaryo')" :faults="faults"
            :pack="scenePack" :ambient-c="ambientNow" :active-alarms="liveAlarms" overview-in-header :director="director" :focus="focus" :demonstration="demonstration" :stations="stations" @station="emit('station', $event)" @present="present">
            <template #overlay>
              <PresentationTour v-if="presenting !== null" :index="presenting" :curtain="curtain" :plant="shown" :own="plant" :blocks="blocks"
                @phase="phase = $event" @go="(i) => (presenting = Math.max(0, Math.min(STEPS.length - 1, i)))" @close="presenting = null"/>
            </template>
          </BatteryView>
          <EmsPanel v-if="profile === 'ems'" v-model:settings="emsSettings" :ledger="emsView" :plant-m-w="r.plantMW"/>
          <SimCharts v-if="frame" :history="frame.history" :t-s="frame.tS" :capacity-m-w="r.plantMW" :totals="frame.totals"/>
        </template>
        <CasesView v-else-if="page === 'cases'" v-model:picked="caseId" :plant="plant" :operator="operator" @open="openCase"/>
        <EquipmentView v-else-if="page === 'equipment'" v-model="plant"/>
        <RecordsView v-else-if="page === 'records'" v-model:plant="plant" v-model:book="book" v-model:operator="operator" :usage="usage"/>
        <GridView v-else-if="page === 'grid'" v-model="connection" v-model:site="site" :plant="plant"/>
        <CalcView v-else-if="page === 'calc'" v-model:duty="duty" :plant="plant" :site="site" :sim-duty="measured"/>
        <ConceptsView v-else :plant="plant"/>
      </main>
    </div>
  </div>
</template>
