<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { energy, number } from '../../format'
import { t } from '../../i18n'
import Icon, { type IconName } from '../../Icon.vue'
import { blocksFor, identityOf, isLink, isStringPcs, layoutOf, type Plant, type Role, ratings, stringUnits, transformerOfBlock, transformersOf, type UnitPlace } from '../1-equipment'
import { stationTag, type StationPin } from '../../../transformer/scene'
import {
  type Alarm, type AlarmKind, type AlarmLevel, alarmPlace as alarmUnitPlace, alarmsOf, type GroupBy, groupByIdentity, type IdentityGroup, auxView, bosView, batteryView, cellVoltage, type Fault, type LimitReason, lineView, type Pack, lvKV, moduleHeatMap, moduleSummary, type PackAt, packHeatMap, mvKV, mvView,
  pcsView, type Readings, rackSummary, type RunawayOptions, runawaySpread, runawaySummary, runawayTemp, spread, trafoView, type Unit, unitSoc, unitTemp,
} from '../3-calc'
import BatteryScene from './BatteryScene.vue'
import HeatMap from './HeatMap.vue'
import { describeMechanism, mechanismFor } from './inspection'
import { childGroups, isBos, keyOfPath, type Level, levelOf, openUnit, type Path, parseKey, stepToward, upPath } from './navigation'

const props = defineProps<{
  values: Readings
  capacityMW: number
  capacityMWh: number
  plant: Plant
  /** Where the readings come from, shown as a tag in the panel header. */
  source: string
  /** Scenario faults; the alarms are found from the values they shift. */
  faults?: readonly Fault[]
  /** Cells of a running plant from the time simulation; without it the cells are a steady snapshot of the values. */
  pack?: Pack | null
  /** Outdoor air temperature, °C, for the cooling units. */
  ambientC?: number
  activeAlarms?: readonly Alarm[]
  overviewInHeader?: boolean
  demonstration?: boolean
  /** The presentation tour's stage: where the camera goes, the x-ray, a unit to pick, a build to play (a new number). */
  director?: { at: Path; xray: boolean; pick: string | null; build: number; scene: string; explode?: boolean; heat?: boolean; hero?: boolean } | null
  /**
   * Where to open the scene from outside: a unit, the x-ray and the heat map, and a unit to pick; a new key applies it
   * again. With `fly`, keys of units in that view, the camera comes up to the first and stands back to hold the rest.
   */
  focus?: { at: Path; pick: string | null; xray: boolean; heat: boolean; fly?: string[]; key: number } | null
  /** The plant's block transformers in yont.io, each with its twin's verdict; pinned over its transformer on the site. */
  stations?: readonly StationPin[]
}>()
const emit = defineEmits<{ present: []; station: [id: string] }>()
// Each station stands over the transformer its block feeds; two on one transformer stack up.
const stationAt = computed(() => (props.stations ?? []).flatMap(station => station.block
  ? [{ station, trafo: transformerOfBlock(props.plant, station.block) }] : []))
const pinned = computed(() => [...new Set(stationAt.value.map(s => s.trafo))])
const pins = ref<Record<number, { x: number; y: number }>>({})
const stationPins = computed(() => stationAt.value.flatMap(({ station, trafo }, i) => {
  const at = pins.value[trafo]
  if (!at) return []
  const below = stationAt.value.slice(0, i).filter(s => s.trafo === trafo).length
  return [{ station, x: at.x, y: at.y + below * 24 }]
}))
type Row = { label: string; value: string; href?: string }
const failed = ref(false)
const path = ref<Path>({})
const selected = ref<string | null>(null)
const blocks = computed(() => blocksFor(props.plant, props.capacityMWh))
const site = computed(() => ({ plant: props.plant, capacityMW: props.capacityMW, capacityMWh: props.capacityMWh, blocks: blocks.value }))
const state = computed(() => batteryView(props.values, site.value))
const faults = computed(() => props.faults ?? [])
const inputs = computed(() => ({
  soc: state.value.soc, power: state.value.power, rackTemp: state.value.rackTemp, capacityMW: props.capacityMW, plant: props.plant, faults: faults.value,
  blocks: blocks.value, pack: props.pack ?? undefined, soh: state.value.soh ?? undefined, ambientC: props.ambientC,
}))
// Temperatures for the scene's indicator lights, from the same model run as the panel.
const tempOf = computed(() => { const now = inputs.value; return (unit: Unit) => unitTemp(now, unit) })
const alarms = computed(() => props.activeAlarms ?? alarmsOf(state.value, inputs.value))
// For this view, the units that hold an alarm or lead down to one; a critical alarm outranks a warning.
// Alarms grouped by the production batch or design revision of the unit; picking a group marks only its alarms.
const alarmMode = ref<'list' | GroupBy>('list')
const focusGroup = ref<string | null>(null)
const alarmGroups = computed(() => (alarmMode.value === 'list' ? [] : groupByIdentity(props.plant, alarms.value, alarmUnitPlace, alarmMode.value)))
const focused = computed(() => alarmGroups.value.find((group) => group.key === focusGroup.value) ?? null)
// The alarm signs on the scene can be hidden from the toolbar; the alarm list stays.
const showMarks = ref(true)
const marks = computed(() => {
  const found: Record<string, AlarmLevel> = {}
  if (!showMarks.value && !xray.value) return found
  for (const alarm of xray.value ? xrayAlarms.value : (focused.value?.items ?? alarms.value)) {
    const key = stepToward(path.value, alarm.at)
    if (key && found[key] !== 'critical') found[key] = alarm.level
  }
  return found
})
const shown = ref<string | null>(null)
// The energy flow along the cables is off until asked for.
const showFlow = ref(false)
// The side panel can be folded away so the scene takes the full width, and thermal monitoring (the module heat map)
// opens under the scene only when asked for. Both choices stay in this browser.
const VIEW_KEY = 'bess-twin.v1.view'
function storedView(): { panel: boolean; thermal: boolean } {
  if (props.demonstration) return {panel:true, thermal:false}
  try {
    const saved = JSON.parse(localStorage.getItem(VIEW_KEY) ?? '{}') as { panel?: unknown; thermal?: unknown }
    return { panel: saved.panel !== false, thermal: saved.thermal === true }
  } catch { return { panel: true, thermal: false } }
}
const panelOpen = ref(storedView().panel)
const thermalOpen = ref(storedView().thermal)
const thermalEl = ref<HTMLElement | null>(null)
watch([panelOpen, thermalOpen], ([panel, thermal]) => {
  if (props.demonstration) return
  try { localStorage.setItem(VIEW_KEY, JSON.stringify({ panel, thermal })) } catch { /* storage full or blocked: keep it for this visit */ }
})
function toggleThermal() {
  thermalOpen.value = !thermalOpen.value
  if (thermalOpen.value) nextTick(() => thermalEl.value?.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }))
}
// X-ray finds the faults: everything turns to faint outlines and only the units with an alarm are in colour, with the
// spread of the heat around an overheating one. It shows every alarm (or a focused group's), or the one asked for.
const xray = ref(false)
const xrayOnly = ref<string | null>(null)
watch(xray, (on) => { if (!on) xrayOnly.value = null })
const THERMAL_ALARMS = new Set<AlarmKind>(['hot-cell', 'cooling', 'pcs-heat', 'fire'])
const xrayAlarms = computed(() => (xrayOnly.value ? alarms.value.filter((alarm) => alarm.id === xrayOnly.value) : (focused.value?.items ?? alarms.value)))
const faultsAt = computed(() => (xray.value
  ? xrayAlarms.value.map((alarm) => ({ at: alarm.at as Path, level: alarm.level, thermal: THERMAL_ALARMS.has(alarm.kind) }))
  : []))
/** Over each marked unit in x-ray: what its alarm is, and how many more it holds. */
const notes = computed(() => {
  const found: Record<string, { text: string; more: number }> = {}
  if (!xray.value) return {}
  for (const alarm of xrayAlarms.value) {
    const key = stepToward(path.value, alarm.at)
    if (!key) continue
    if (found[key]) found[key].more++
    else found[key] = { text: alarmTitle(alarm), more: 0 }
  }
  return Object.fromEntries(Object.entries(found).map(([key, { text, more }]) => [key, more ? t('{a} · +{n}', { a: text, n: more }) : text]))
})
/**
 * The site in x-ray with the faults in colour: all of them, or only the alarm given. For one alarm the camera comes up
 * to the container or the piece of equipment that holds it, without going in; the x-ray marks the faulty unit inside,
 * down to the cell.
 */
function locateFaults(alarm?: Alarm) {
  xrayOnly.value = alarm?.id ?? null
  if (alarm) shown.value = alarm.id
  isolated.value = false
  const target = alarm ? stepToward({}, alarm.at) : null
  if (JSON.stringify(path.value) !== '{}') {
    if (target) sceneView.value?.holdCamera()
    go({})
  }
  xray.value = true
  if (!alarm || !target) return
  // After the site is built again for the x-ray, so the container and the units inside it are there to fly to.
  nextTick(() => {
    const scene = sceneView.value
    if (scene && !scene.flyToAlarm(target)) scene.flyToAlarm(`block:${alarm.at.block}`)
  })
}
/** An alarm sign clicked in x-ray: down to the faulty unit itself (the cell, the rack, the equipment), the worst first. */
function openAlarm(key: string) {
  const found = xrayAlarms.value.filter((alarm) => stepToward(path.value, alarm.at) === key)
    .sort((a, b) => (a.level === b.level ? 0 : a.level === 'critical' ? -1 : 1))[0]
  if (!found) return
  shown.value = found.id
  const target: Path = found.at
  isolated.value = !!target.part
  go(target)
}

// Thermal runaway from the scenario's venting cell, played back on the scene: each unit glows with its hottest cell.
// One second of playback is a minute after venting; the slider covers the first half hour.
const RUN_END = 1800, RUN_SPEED = 60
const venting = computed(() => faults.value.find((fault) => fault.kind === 'fire' && fault.rack && fault.module && fault.cell) ?? null)
const runOptions = ref<RunawayOptions>({ suppression: true, barriers: false })
const runaway = computed(() => {
  const at = venting.value
  return at ? runawaySpread(props.plant, { block: at.block, rack: at.rack!, module: at.module!, cell: at.cell! }, runOptions.value) : null
})
const runT = ref(0)
const runShown = ref(false)
const runPlaying = ref(false)
let runFrame = 0, runLast = 0
function runTick(now: number) {
  runT.value = Math.min(RUN_END, runT.value + (runLast ? (now - runLast) / 1000 : 0) * RUN_SPEED)
  runLast = now
  if (runT.value >= RUN_END) { runPlaying.value = false; return }
  runFrame = requestAnimationFrame(runTick)
}
function stopRun() { runPlaying.value = false; cancelAnimationFrame(runFrame) }
function playRun() {
  if (runPlaying.value) { stopRun(); return }
  if (runT.value >= RUN_END) runT.value = 0
  runShown.value = true; runPlaying.value = true; runLast = 0
  runFrame = requestAnimationFrame(runTick)
}
function seekRun(event: Event) { stopRun(); runShown.value = true; runT.value = Number((event.target as HTMLInputElement).value) }
function resetRun() { stopRun(); runT.value = 0; runShown.value = false }
watch(venting, resetRun)
onBeforeUnmount(stopRun)
const heatOf = computed(() => {
  const run = runaway.value, at = runT.value
  return run && runShown.value ? (unit: Path) => runawayTemp(run, at, unit) : null
})
const runNow = computed(() => runaway.value && runawaySummary(runaway.value, runT.value))
const runEnd = computed(() => runaway.value && runawaySummary(runaway.value, Number.POSITIVE_INFINITY))
const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
const runOutcome = computed(() => {
  const end = runEnd.value
  if (!end) return ''
  if (end.racks > 1) return t('Raftan rafa geçiyor ({n} raf)', { n: end.racks })
  if (end.modules > 1) return t('Rafta sınırlı kalıyor ({n} modül)', { n: end.modules })
  return t('Modülde sınırlı kalıyor')
})
// Thermal monitoring: the cell temperature map of one pack (module), from the same model run as the indicator lights.
// It shows the module opened or picked on the scene; otherwise the one picked on the map, at first the plant's hottest.
const heatMap = computed(() => moduleHeatMap(inputs.value))
const mapCurrent = computed(() => {
  const { block, rack, module } = path.value
  if (!block || !rack) return null
  if (module) return { block, rack, module }
  const picked = selected.value && parseKey(selected.value)
  return picked && picked.kind === 'module' ? { block, rack, module: picked.n } : null
})
const packPicked = ref<PackAt | null>(null)
watch(mapCurrent, (at) => { if (at) packPicked.value = at }, { immediate: true })
const packMap = computed(() => {
  const picked = packPicked.value && packHeatMap(inputs.value, packPicked.value)
  if (picked) return picked
  const hottest = heatMap.value?.hottest[0]
  return hottest ? packHeatMap(inputs.value, hottest) : null
})
const packLayout = computed(() => ({ blocks: blocks.value, racks: layoutOf(props.plant).racks, modules: layoutOf(props.plant).modules }))
const packCell = computed(() => {
  const at = packMap.value, { block, rack, module, cell } = path.value
  return at && cell && block === at.block && rack === at.rack && module === at.module ? cell : null
})
const stageEl = ref<HTMLElement | null>(null)
/** A pack or cell picked on the map slides out of its rack on the scene. */
function openFromMap(at: PackAt & { cell?: number }) {
  isolated.value = false
  go(at)
  stageEl.value?.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
}
// The presentation tour sets the stage from outside: the camera's path, the x-ray and the picked unit follow it; a new
// build number plays the build animation once the scene has its units.
let entering = 0
onBeforeUnmount(() => clearTimeout(entering))
watch(() => props.director, (now, before) => {
  clearTimeout(entering)
  if (!now) {
    if (before) { xray.value = false; go({}); recenter.value++ }
    return
  }
  xrayOnly.value = null
  xray.value = now.xray
  isolated.value = false
  const open = () => {
    if (JSON.stringify(path.value) !== JSON.stringify(now.at)) go(now.at)
    nextTick(() => { selected.value = now.pick })
    if (now.explode) nextTick(() => slideLayers(100, 2800, 700))
  }
  // From the site into a part of it: the camera first glides to the unit where it stands, then the view opens.
  const into = now.at.part && !now.at.component && levelOf(path.value) === 'site' && now.scene === before?.scene ? keyOfPath(now.at) : ''
  if (into && sceneView.value?.flyTo(into)) entering = window.setTimeout(open, 1900)
  else open()
  // Another plant on the stage: the camera takes in the whole new site once it is built.
  if (now.scene !== before?.scene && levelOf(now.at) === 'site') window.setTimeout(() => recenter.value++, 120)
  // As soon as the new site is built, before it is ever seen whole.
  if (now.build && now.build !== before?.build) nextTick(() => sceneView.value?.playBuild())
}, { deep: true })
/** Down to the venting module in place, its drawer out and the cell selected. */
function toVenting() {
  const at = venting.value
  if (!at) return
  const to: Path = { block: at.block, rack: at.rack, module: at.module }
  const here = JSON.stringify(to) === JSON.stringify(path.value) && !isolated.value
  isolated.value = false
  go(to); selected.value = `cell:${at.cell}`
  runShown.value = true
  if (here) sceneView.value?.frame()
}
// Bumped to bring the camera back to the view's starting position.
const recenter = ref(0)
const level = computed(() => levelOf(path.value))
const groups = computed(() => childGroups(level.value, state.value.blocks, layoutOf(props.plant), transformersOf(props.plant)))
watch(() => state.value.blocks, (blocks) => { if ((path.value.block ?? 0) > blocks) go({}) })

const flowText = computed(() => ({ charge: t('Şarj'), discharge: t('Deşarj'), idle: t('Beklemede') })[state.value.flow ?? 'idle'])
const heatText = computed(() => ({ normal: t('Olağan'), watch: t('İzlenmeli'), high: t('Yüksek') })[state.value.heat ?? 'normal'])
const untilText = computed(() => state.value.until === 'full' ? t('Dolmasına') : state.value.until === 'empty' ? t('Boşalmasına') : t('Tahmini süre'))
const duration = computed(() => {
  const hours = state.value.hours
  if (hours === null) return '—'
  if (hours > 99) return t('99 saatten fazla')
  const minutes = Math.round(hours * 60)
  return t('{h} sa {m} dk', { h: Math.floor(minutes / 60), m: minutes % 60 })
})

/** A value with its unit; megawatts and megawatt-hours under one read as kW and kWh, as on a cabinet. */
const at = (value: number | null, digits: number, unit: string) =>
  (unit === 'MW' || unit === 'MWh') && value !== null && Math.abs(value) < 1 ? `${number(value * 1000, 0)} k${unit.slice(1)}` : `${number(value, digits)} ${unit}`
const between = (low: number | null, high: number | null, digits: number, unit: string) =>
  low === null || high === null ? '—' : `${number(low, digits)}–${number(high, digits)} ${unit}`
const ratio = computed(() => `${number(mvKV(props.plant), 1)} / ${number(lvKV(props.plant), 2)} kV`)
const dry = computed(() => props.plant.transformer.kind === 'dry')
const stringPcs = computed(() => isStringPcs(props.plant.pcs))

const inspection = computed(() => {
  const { part, component } = path.value
  return part && component ? describeMechanism(mechanismFor(part, component, dry.value, stringPcs.value)) : null
})
const separation = ref(100)
let motion = 0
function stopMotion() { cancelAnimationFrame(motion) }
onBeforeUnmount(stopMotion)
watch(path, (next) => {
  stopMotion()
  separation.value = props.director?.explode ? 0 : 100
  if (next.component && (next.part === 'line' || (next.part === 'trafo' && next.component <= 3))) {
    selected.value = 'layer:' + next.component
  }
})
function overview() {
  stopMotion()
  selected.value = null
  recenter.value++
}
function adjust(value: number) {
  stopMotion()
  if (selected.value) overview()
  separation.value = value
}
function moveLayers(target: number) {
  overview()
  const start = performance.now(), from = separation.value
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { separation.value = target; return }
  const step = (now: number) => {
    const u = Math.max(0, Math.min(1, (now - start) / 760))
    separation.value = Math.round(from + (target - from) * u * u * (3 - 2 * u))
    if (u < 1) motion = requestAnimationFrame(step)
  }
  motion = requestAnimationFrame(step)
}
/** The exploded view slides to `target` over `ms`, after `wait`; for the presentation tour. */
function slideLayers(target: number, ms: number, wait: number) {
  stopMotion()
  const begin = performance.now() + wait, from = separation.value
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { separation.value = target; return }
  const step = (now: number) => {
    const u = Math.max(0, Math.min(1, (now - begin) / ms))
    separation.value = Math.round(from + (target - from) * u * u * (3 - 2 * u))
    if (u < 1) motion = requestAnimationFrame(step)
  }
  motion = requestAnimationFrame(step)
}
function focusLayer(index: number) {
  stopMotion()
  separation.value = 100
  nextTick(() => approach('layer:' + (index + 1)))
}

function partName(where: Level, n: number) {
  if (where === 'hvac') return [t('Kompresör'), t('Isı eşanjörü'), t('Fan grubu')][n - 1] ?? ''
  if (where === 'fire') return [t('Söndürücü tüp'), t('Algılama paneli'), t('Sesli ve ışıklı uyarıcı')][n - 1] ?? ''
  if (where === 'scada') return [t('Kontrolör'), t('Ağ anahtarı'), t('Giriş ve çıkış modülleri')][n - 1] ?? ''
  if (where === 'aux') return [t('Yardımcı trafo'), t('UPS modülleri'), t('Dağıtım panosu')][n - 1] ?? ''
  if (where === 'pcs' && stringPcs.value) {
    if (n >= 2 && n <= 6) return t('String PCS {n}', { n: n - 1 })
    return [t('DC toplama kutusu'), t('AC toplama kutusu'), t('Haberleşme kutusu')][[1, 7, 8].indexOf(n)] ?? ''
  }
  if (where === 'pcs') {
    if (n >= 2 && n <= 5) return t('Güç modülü {n}', { n: n - 1 })
    return [t('DC ayırıcı'), t('AC filtre'), t('Kontrol ünitesi'), t('Soğutma fanları')][[1, 6, 7, 8].indexOf(n)] ?? ''
  }
  if (where === 'trafo') return (dry.value
    ? [t('Çekirdek'), t('Reçine dökümlü OG sargıları'), t('AG folyo sargıları'), t('Soğutma fanları'), t('Sıcaklık rölesi'), t('Bağlantı baraları')]
    : [t('Çekirdek'), t('OG sargıları'), t('AG sargıları'), t('Radyatörler'), t('Genleşme tankı'), t('Buşingler')])[n - 1] ?? ''
  if (where === 'mv') return [t('Şebeke girişi'), t('Ölçüm hücresi'), t('Trafo çıkışı'), t('İç ihtiyaç')][n - 1] ?? ''
  if (where === 'line') return describeMechanism('cable').layers[n - 1] ?? ''
  return ''
}
function nameOfKey(key: string) {
  const { kind, n } = parseKey(key)
  if (kind === 'layer') return inspection.value?.layers[n - 1] ?? ''
  if (kind === 'block') return t('Blok {n}', { n })
  if (kind === 'pcs') return t('PCS {n}', { n })
  if (kind === 'line') return t('Kablo hattı {n}', { n })
  if (kind === 'trafo') return transformersOf(props.plant) > 1 ? t('Trafo {n}', { n }) : t('Trafo')
  if (kind === 'mv') return t('OG şalt')
  if (kind === 'rack') return t('Raf {n}', { n })
  if (kind === 'module') return t('Modül {n}', { n })
  if (kind === 'cell') return t('Hücre {n}', { n })
  if (kind === 'hvac') return t('Soğutma {n}', { n })
  if (kind === 'fire') return t('Yangın sistemi {n}', { n })
  if (kind === 'scada') return t('SCADA')
  if (kind === 'aux') return t('Yardımcı güç')
  return `${n} · ${partName(level.value, n)}`
}
// The chosen model of a role and its datasheet link, from the equipment layer. Catalogue names are looked up in the
// reader's language; a name the user typed shows as typed.
function modelRows(role: Role, label: string): Row[] {
  const link = props.plant.datasheets[role] ?? ''
  const rows: Row[] = [{ label: t('Model'), value: t(label) }]
  if (isLink(link)) rows.push({ label: t('Datasheet'), value: t('Aç'), href: link })
  return rows
}
// Serial number, production batch and design revision of a unit, from the equipment layer's production record.
function identityRows(place: UnitPlace): Row[] {
  const id = identityOf(props.plant, place)
  return [
    { label: t('Seri no'), value: id.serial },
    ...(id.batch === '—' ? [] : [{ label: t('Üretim partisi'), value: id.made ? `${id.batch} · ${id.made}` : id.batch }]),
    { label: t('Revizyon'), value: id.revision },
  ]
}
const groupTitle = (kind: string) => ({
  block: t('Bloklar'), pcs: t('PCS'), line: t('Kablo hatları'), equipment: t('Trafo ve şalt'),
  rack: t('Raflar'), module: t('Modüller'), cell: t('Hücreler'), part: t('Parçalar'), bos: t('Yardımcı sistemler (BOS)'),
})[kind] ?? ''
const chipText = (kind: string, key: string) => (
  kind === 'part' ? partName(level.value, parseKey(key).n) : String(parseKey(key).n)
)
const assetIcons: Record<string, IconName> = {
  block: 'equipment', pcs: 'flow', line: 'cable', trafo: 'transformer', mv: 'grid',
  hvac: 'fan', fire: 'shield', scada: 'network', aux: 'flow',
}
const assetIcon = (key: string) => assetIcons[parseKey(key).kind] ?? 'scene'

// Rows for an opened unit. Everything below the yard totals is representative and derived from the screen's values.
function rowsOf(to: Path): Row[] {
  const { block = 0, rack = 0, module = 0, cell = 0 } = to
  const where = levelOf(to)
  if (to.component) return partRows(where, to.component)
  if (isBos(where)) return bosRows(where, block || 1)
  if (where === 'block') return [
    { label: t('Güç payı'), value: at(state.value.blockMW, 2, 'MW') },
    { label: t('Anma enerjisi'), value: at(ratings(props.plant).blockMWh, 2, 'MWh') },
    { label: t('Enerji'), value: `${energy(state.value.blockStoredMWh)} / ${energy(state.value.blockMWh)}` },
    { label: t('Doluluk'), value: at(unitSoc(inputs.value, { block }), 1, '%') },
    { label: t('Ortalama raf sıcaklığı'), value: at(unitTemp(inputs.value, { block }), 1, '°C') },
  ]
  if (where === 'rack') {
    const item = rackSummary(inputs.value, block, rack)
    return [
      { label: t('Raf gerilimi'), value: at(item.volt, 0, 'V') },
      { label: t('Raf sıcaklığı'), value: at(item.temp, 1, '°C') },
      { label: t('Doluluk'), value: at(item.soc, 1, '%') },
      { label: t('Raf akımı'), value: at(item.current === null ? null : Math.abs(item.current), 0, 'A') },
      { label: t('Hücre gerilimi aralığı'), value: between(item.vMin, item.vMax, 3, 'V') },
      ...(item.limitedBy ? [{ label: t('BMS sınırlıyor'), value: limitText(item.limitedBy) }] : []),
      ...modelRows('rack', props.plant.rack.label),
      ...identityRows({ kind: 'rack', block, rack }),
    ]
  }
  if (where === 'module') {
    const item = moduleSummary(inputs.value, block, rack, module)
    return [
      { label: t('Modül gerilimi'), value: at(item.volt, 1, 'V') },
      { label: t('Modül sıcaklığı'), value: at(item.temp, 1, '°C') },
      { label: t('Doluluk'), value: at(item.soc, 1, '%') },
      { label: t('Hücre gerilimi aralığı'), value: between(item.vMin, item.vMax, 3, 'V') },
      { label: t('Hücre sıcaklığı aralığı'), value: between(item.tMin, item.tMax, 1, '°C') },
      ...modelRows('module', props.plant.module.label),
      ...identityRows({ kind: 'module', block, rack, module }),
    ]
  }
  if (where === 'cell') {
    const unit = { block, rack, module, cell }
    return [
      { label: t('Hücre gerilimi'), value: at(cellVoltage(inputs.value, unit), 3, 'V') },
      { label: t('Hücre sıcaklığı'), value: at(unitTemp(inputs.value, unit), 1, '°C') },
      { label: t('Doluluk'), value: at(unitSoc(inputs.value, unit), 1, '%') },
      { label: t('Kapasite'), value: at(props.plant.cell.capacityAh, 0, 'Ah') },
      ...modelRows('cell', props.plant.cell.label),
    ]
  }
  if (where === 'pcs') {
    const pcs = pcsView(state.value, inputs.value, block)
    return [
      { label: t('AC güç'), value: at(pcs.ac, 2, 'MW') },
      { label: t('DC güç'), value: at(pcs.dc, 2, 'MW') },
      { label: t('Yüklenme'), value: at(pcs.load, 0, '%') },
      { label: t('Verim'), value: at(pcs.eff, 1, '%') },
      { label: t('Kayıplar'), value: at(pcs.lossKW, 0, 'kW') },
      { label: t('DC bara gerilimi'), value: at(pcs.dcVolt, 0, 'V') },
      { label: t('AC akım'), value: at(pcs.acAmps, 0, 'A') },
      { label: t('Soğutucu sıcaklığı'), value: at(pcs.temp, 1, '°C') },
      { label: t('Anma gücü'), value: at(pcs.ratingMW, 2, 'MW') },
      ...modelRows('pcs', props.plant.pcs.label),
      ...identityRows({ kind: 'pcs', block }),
    ]
  }
  if (where === 'trafo') {
    const trafo = trafoView(state.value, inputs.value, block || 1)
    return [
      { label: t('Güç'), value: at(trafo.power, 2, 'MW') },
      { label: t('Anma gücü'), value: at(trafo.ratingMVA, trafo.ratingMVA < 10 ? 1 : 0, 'MVA') },
      { label: t('Yüklenme'), value: at(trafo.load, 0, '%') },
      { label: t('Gerilim oranı'), value: ratio.value },
      ...(dry.value ? [] : [{ label: t('Yağ sıcaklığı'), value: at(trafo.oil, 1, '°C') }]),
      { label: t('Sargı sıcaklığı'), value: at(trafo.winding, 1, '°C') },
      { label: t('Kayıplar'), value: at(trafo.lossKW, 0, 'kW') },
      { label: t('OG akımı'), value: at(trafo.mvAmps, 0, 'A') },
      { label: t('Bağlantı grubu'), value: props.plant.transformer.vector },
      ...modelRows('transformer', props.plant.transformer.label),
    ]
  }
  if (where === 'mv') {
    const grid = mvView(state.value, inputs.value)
    return [
      { label: t('Şebeke gücü'), value: at(grid.gridMW, 2, 'MW') },
      { label: t('Yön'), value: gridDirection(grid.direction) },
      { label: t('Akım'), value: at(grid.amps, 0, 'A') },
      { label: t('Gerilim'), value: at(mvKV(props.plant), 1, 'kV') },
      { label: t('Kesiciler'), value: t('Kapalı') },
      { label: t('İç ihtiyaç'), value: at(grid.auxKW, 0, 'kW') },
      ...(isLink(props.plant.datasheets.switchgear ?? '') ? [{ label: t('Datasheet'), value: t('Aç'), href: props.plant.datasheets.switchgear }] : []),
    ]
  }
  if (where === 'line') {
    const line = lineView(state.value, inputs.value, block)
    return [
      { label: t('Hat gücü'), value: at(line.power, 2, 'MW') },
      { label: t('Akış yönü'), value: lineDirection(line.direction) },
      { label: t('Akım'), value: at(line.current, 0, 'A') },
      { label: t('Gerilim'), value: at(lvKV(props.plant), 2, 'kV') },
      { label: t('İletken sıcaklığı'), value: at(line.temp, 1, '°C') },
    ]
  }
  return []
}
function gridDirection(direction: string | null) {
  return direction === 'export' ? t('Şebekeye veriliyor') : direction === 'import' ? t('Şebekeden alınıyor') : direction === 'idle' ? t('Beklemede') : '—'
}
function lineDirection(direction: string | null) {
  return direction === 'to-grid' ? t('Bloktan trafoya') : direction === 'to-block' ? t('Trafodan bloğa') : direction === 'idle' ? t('Beklemede') : '—'
}

// Rows for one numbered part inside a piece of equipment.
function partRows(where: Level, n: number): Row[] {
  const block = path.value.block ?? 0
  if (isBos(where)) return [{ label: t('Alt bileşen'), value: partName(where, n) }, ...bosRows(where, block || 1).slice(0, 2)]
  if (where === 'pcs' && stringPcs.value) {
    const pcs = pcsView(state.value, inputs.value, block), units = stringUnits(props.plant.pcs)
    if (n === 1) return [{ label: t('Durum'), value: t('Kapalı') }, { label: t('DC gerilim'), value: at(pcs.dcVolt, 0, 'V') }]
    if (n <= 6) return [
      { label: t('Güç'), value: at(pcs.ac === null ? null : pcs.ac / units, 2, 'MW') },
      { label: t('Sıcaklık'), value: at(pcs.temp === null ? null : pcs.temp + spread(17, block, n), 1, '°C') },
    ]
    if (n === 7) return [{ label: t('AC akım'), value: at(pcs.acAmps, 0, 'A') }]
    return [{ label: t('Çalışma modu'), value: state.value.flow ? flowText.value : '—' }, { label: t('Verim'), value: at(pcs.eff, 1, '%') }]
  }
  if (where === 'pcs') {
    const pcs = pcsView(state.value, inputs.value, block)
    if (n === 1) return [{ label: t('Durum'), value: t('Kapalı') }, { label: t('DC gerilim'), value: at(pcs.dcVolt, 0, 'V') }]
    if (n <= 5) return [
      { label: t('Güç'), value: at(pcs.ac === null ? null : pcs.ac / 4, 2, 'MW') },
      { label: t('Sıcaklık'), value: at(pcs.temp === null ? null : pcs.temp + spread(17, block, n), 1, '°C') },
    ]
    if (n === 6) return [{ label: t('AC akım'), value: at(pcs.acAmps, 0, 'A') }]
    if (n === 7) return [{ label: t('Çalışma modu'), value: state.value.flow ? flowText.value : '—' }, { label: t('Verim'), value: at(pcs.eff, 1, '%') }]
    return [{ label: t('Fan hızı'), value: at(pcs.fan, 0, '%') }]
  }
  if (where === 'trafo') {
    const trafo = trafoView(state.value, inputs.value, block || 1)
    return [
      [{ label: t('Boşta kayıp'), value: at(trafo.idleKW, 0, 'kW') }],
      [{ label: t('Gerilim'), value: at(mvKV(props.plant), 1, 'kV') }, { label: t('Akım'), value: at(trafo.mvAmps, 0, 'A') }, { label: t('Sargı sıcaklığı'), value: at(trafo.winding, 1, '°C') }],
      [{ label: t('Gerilim'), value: at(lvKV(props.plant), 2, 'kV') }, { label: t('Akım'), value: at(trafo.lvAmps, 0, 'A') }],
      dry.value ? [{ label: t('Fan durumu'), value: (trafo.load ?? 0) > 70 ? t('Çalışıyor') : t('Beklemede') }] : [{ label: t('Yağ sıcaklığı'), value: at(trafo.oil, 1, '°C') }],
      dry.value ? [{ label: t('Sargı sıcaklığı'), value: at(trafo.winding, 1, '°C') }] : [{ label: t('Yağ seviyesi'), value: t('Olağan') }],
      [{ label: t('Gerilim oranı'), value: ratio.value }],
    ][n - 1] ?? []
  }
  if (where === 'mv') {
    const grid = mvView(state.value, inputs.value)
    const trafo = trafoView(state.value, inputs.value, 1)
    return [
      [{ label: t('Güç'), value: at(grid.gridMW, 2, 'MW') }, { label: t('Akım'), value: at(grid.amps, 0, 'A') }, { label: t('Kesici'), value: t('Kapalı') }],
      [{ label: t('Güç'), value: at(grid.gridMW, 2, 'MW') }, { label: t('Gerilim'), value: at(mvKV(props.plant), 1, 'kV') }],
      [{ label: t('Akım'), value: at(trafo.mvAmps, 0, 'A') }, { label: t('Kesici'), value: t('Kapalı') }],
      [{ label: t('Güç'), value: at(grid.auxKW, 0, 'kW') }],
    ][n - 1] ?? []
  }
  // Only a cable line has these layers; any other unit falls through to no rows rather than the cable's.
  if (where !== 'line') return []
  const roles = [
    t('Akımı taşır. Çok telli bakırdır; teller kabloyu esnek yapar.'),
    t('İletkeni çevresinden elektriksel olarak yalıtır. Çapraz bağlı polietilendir (XLPE); yüksek sıcaklığa dayanır.'),
    t('Yalıtımı iç kılıftan ayırır; katmanların birbirine yapışmasını önler.'),
    t('Zırh tellerinin yalıtıma bastırmaması için araya konan yastık katmanıdır.'),
    t('Kabloyu ezilmeye ve darbeye karşı korur. Tek damarlı AC kabloda çelik yerine alüminyum kullanılır; çelik manyetik olduğu için ısınır.'),
    t('Kabloyu nemden, güneşten ve topraktan korur.'),
  ]
  const rows = [{ label: t('Görevi'), value: roles[n - 1] ?? '' }]
  if (n === 1) rows.push({ label: t('Akım'), value: at(lineView(state.value, inputs.value, block).current, 0, 'A') })
  return rows
}

const openedRows = computed(() => (level.value === 'site' ? [] : rowsOf(path.value)))
const canOpen = (key: string) => openUnit(path.value, key) !== path.value
const pickedRows = computed(() => {
  const key = selected.value
  if (!key) return []
  const { kind, n } = parseKey(key)
  if (isBos(kind)) return bosRows(kind, n)
  // A block, rack, module or cell picked away from the view's own children (another block seen from a module) is shown
  // from the level that holds it, never as a numbered part of the current view.
  if (CHAIN.includes(kind)) {
    const to = intoPath(key)
    return to ? rowsOf(to) : []
  }
  return canOpen(key) ? rowsOf(openUnit(path.value, key)) : partRows(level.value, n)
})
// Balance of system: what the monitoring system reads from each unit.
function bosRows(kind: string, n: number): Row[] {
  if (kind === 'hvac') {
    const h = bosView(inputs.value, n).hvac
    return [
      { label: t('Durum'), value: h.running ? t('Çalışıyor') : t('Durdu') },
      { label: t('Isı yükü'), value: at(h.loadKW, 1, 'kW') },
      { label: t('Kapasite (bu dış sıcaklıkta)'), value: at(h.capacityKW, 1, 'kW') },
      { label: t('Yüklenme'), value: at(h.loadPct, 0, '%') },
      { label: t('Besleme sıcaklığı'), value: `${at(h.supplyC, 1, '°C')} (${t('ayar')} ${at(h.setC, 0, '°C')})` },
      { label: t('Elektrik tüketimi'), value: at(h.powerKW, 1, 'kW') },
      { label: t('Dış sıcaklık'), value: at(props.ambientC ?? 25, 0, '°C') },
      ...modelRows('hvac', props.plant.hvac.label),
      ...identityRows({ kind: 'hvac', block: n }),
    ]
  }
  if (kind === 'fire') {
    const f = bosView(inputs.value, n).fire
    return [
      { label: t('Durum'), value: f.status === 'alarm' ? t('ALARM') : t('Normal') },
      ...(f.h2ppm === null ? [] : [{ label: t('Hidrojen (H₂)'), value: at(f.h2ppm, 0, 'ppm') }, { label: t('Karbon monoksit (CO)'), value: at(f.coppm, 0, 'ppm') }]),
      { label: t('Duman'), value: at(f.smoke, 1, '%/m') },
      { label: t('Söndürücü tüp'), value: String(f.cylinders) },
      ...modelRows('fire', props.plant.fire.label),
      ...identityRows({ kind: 'fire', block: n }),
    ]
  }
  if (kind === 'scada') {
    const links = Array.from({ length: state.value.blocks }, (_, i) => {
      const s = bosView(inputs.value, i + 1).scada
      return { label: nameOfKey(`block:${i + 1}`), value: s.online ? t('Bağlı') : t('Kesik, son veri {s} s önce', { s: number(s.ageS, 0) }) }
    })
    return [
      { label: t('Protokol'), value: props.plant.scada.protocol },
      { label: t('Okuma aralığı'), value: at(props.plant.scada.pollS, 0, 's') },
      ...links,
      ...modelRows('scada', props.plant.scada.label),
      ...identityRows({ kind: 'scada', block: 1 }),
    ]
  }
  const a = auxView(inputs.value, state.value.blocks)
  return [
    { label: t('Besleme'), value: a.powered ? t('Var') : t('Yok') },
    { label: t('İç tüketim'), value: at(a.loadKW, 0, 'kW') },
    { label: t('Soğutma tüketimi'), value: at(a.hvacKW, 0, 'kW') },
    { label: t('Kontrol ve güvenlik yükleri'), value: at(a.controlKW, 1, 'kW') },
    { label: t('Yardımcı trafo yüklenmesi'), value: at(a.loadPct, 0, '%') },
    { label: t('UPS doluluğu'), value: at(a.upsLeftPct, 0, '%') },
    ...(a.upsMin === null ? [] : [{ label: t('UPS ile kalan süre'), value: at(a.upsMin, 0, t('dk')) }]),
    ...modelRows('aux', props.plant.aux.label),
    ...identityRows({ kind: 'aux', block: 1 }),
  ]
}
const title = computed(() => (level.value === 'site' ? t('Batarya görünümü') : nameOfKey(keyOfPath(path.value))))
const crumbs = computed(() => {
  const { part, block, rack, module, cell } = path.value
  const list: { label: string; to: Path }[] = [{ label: t('Batarya sahası'), to: {} }]
  if (part) {
    const equipment = path.value.component ? upPath(path.value) : path.value
    list.push({ label: nameOfKey(keyOfPath(equipment)), to: equipment })
    if (path.value.component) list.push({ label: title.value, to: path.value })
  }
  else {
    if (block) list.push({ label: nameOfKey(`block:${block}`), to: { block } })
    if (rack) list.push({ label: nameOfKey(`rack:${rack}`), to: { block, rack } })
    if (module) list.push({ label: nameOfKey(`module:${module}`), to: { block, rack, module } })
    if (cell) list.push({ label: nameOfKey(`cell:${cell}`), to: { block, rack, module, cell } })
  }
  return list
})
const chain = computed(() => ['block', 'rack', 'module', 'cell'].includes(level.value))

// The path opens in place on the site (double click goes one level down: block, rack, module, cell); the isolated view
// shows the unit on its own and is asked for from the menu.
const isolated = ref(false)
function go(to: Path) { path.value = to; selected.value = null; if (levelOf(to) === 'site') isolated.value = false }
// Opened from outside on a unit (an operator case or a link from an alarm): the camera goes there, with the x-ray and
// the heat map when asked and the unit picked. A new key opens it again.
watch(() => props.focus?.key, () => {
  const now = props.focus
  if (!now) return
  xrayOnly.value = null
  isolated.value = false
  go(now.at)
  xray.value = now.xray
  if (now.heat) thermalOpen.value = true
  nextTick(() => {
    if (now.fly?.length) sceneView.value?.flyToAlarm(now.fly[0], now.fly.slice(1))
    selected.value = now.pick
    stageEl.value?.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  })
}, { immediate: true })
function open(key: string) { if (canOpen(key)) { isolated.value = true; go(openUnit(path.value, key)) } }
const CHAIN = ['block', 'rack', 'module', 'cell']
/** Where a double click on a unit leads: into it, from the nearest level that holds it (a sibling rack, another block). */
function intoPath(key: string): Path | null {
  if (!CHAIN.includes(parseKey(key).kind)) {
    const next = openUnit(path.value, key)
    return next === path.value ? null : next
  }
  let from = path.value
  for (;;) {
    const next = openUnit(from, key)
    if (levelOf(next) !== levelOf(from)) return next
    if (levelOf(from) === 'site') return null
    from = upPath(from)
  }
}
/**
 * A unit picked deeper than the view's own children (a module in an open rack seen from the block) has a key such as
 * "rack:5/module:4": the path moves to its parent, the camera stays, and the unit is selected under its own key.
 */
function settle(key: string) {
  if (!key.includes('/')) return key
  const parts = key.split('/'), last = parts.pop()!
  const to = parts.reduce((at, part) => openUnit(at, part), path.value)
  if (JSON.stringify(to) !== JSON.stringify(path.value)) { sceneView.value?.holdCamera(); path.value = to }
  return last
}
function select(key: string | null) { selected.value = key === null ? null : settle(key) }
function enter(key: string) {
  if (key.startsWith('layer:')) { focusLayer(parseKey(key).n - 1); return }
  key = settle(key)
  const next = intoPath(key)
  if (!next || (JSON.stringify(next) === JSON.stringify(path.value) && !isolated.value)) { approach(key); return }
  isolated.value = !!next.part
  go(next)
  nextTick(() => stageEl.value?.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' }))
}
function showOnSite() {
  if (path.value.part) {
    const equipment = path.value.component ? upPath(path.value) : path.value
    go({})
    selected.value = keyOfPath(equipment)
  } else isolated.value = false
}
function up() { if (level.value !== 'site') { const from = keyOfPath(path.value); go(upPath(path.value)); selected.value = from } }
function pick(key: string | null) { selected.value = key === selected.value ? null : key }

// Double click (scene or chip) flies to the unit where it stands; the right-click menu offers the isolated view.
const sceneView = ref<InstanceType<typeof BatteryScene> | null>(null)
function approach(key: string) { selected.value = key; sceneView.value?.flyTo(key) }
const canEnter = (key: string) => intoPath(key) !== null
type Menu = { unit: string | null; x: number; y: number }
const menu = ref<Menu | null>(null)
const menuEl = ref<HTMLElement | null>(null)
function showMenu(at: Menu) {
  menu.value = at.unit ? { ...at, unit: settle(at.unit) } : at
  nextTick(() => {
    const el = menuEl.value, stage = el?.parentElement
    if (!el || !stage || !menu.value) return
    // Keep the menu inside the stage near its right and bottom edges.
    const x = Math.min(menu.value.x, stage.clientWidth - el.offsetWidth - 4), y = Math.min(menu.value.y, stage.clientHeight - el.offsetHeight - 4)
    if (x !== menu.value.x || y !== menu.value.y) menu.value = { ...menu.value, x, y }
    el.querySelector<HTMLButtonElement>('button')?.focus()
  })
}
function closeMenu() { menu.value = null }
function menuDo(action: () => void) { action(); closeMenu() }
function outside(event: PointerEvent) { if (menu.value && !menuEl.value?.contains(event.target as Node)) closeMenu() }
watch(menu, (now) => { if (now) addEventListener('pointerdown', outside, true); else removeEventListener('pointerdown', outside, true) })
watch(path, closeMenu)
onBeforeUnmount(() => removeEventListener('pointerdown', outside, true))
const menuStyle = computed(() => menu.value && ({ left: `${Math.max(4, menu.value.x)}px`, top: `${Math.max(4, menu.value.y)}px` }))
function menuKeys(event: KeyboardEvent) {
  const items = [...(menuEl.value?.querySelectorAll<HTMLButtonElement>('button') ?? [])]
  const i = items.indexOf(document.activeElement as HTMLButtonElement)
  if (event.key === 'Escape') { closeMenu(); event.preventDefault() }
  else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    items[(i + (event.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length]?.focus(); event.preventDefault()
  }
}

// Alarms: what happened, where, and the first thing to do. Showing one opens the view that holds the unit and picks it.
const limitText = (reason: LimitReason) => ({ rate: t('C-oranı'), temperature: t('Sıcaklık'), voltage: t('Gerilim penceresi') })[reason]
function alarmTitle(alarm: Alarm) {
  return ({
    'hvac-fail': t('Soğutma ünitesi durdu'), 'hvac-capacity': t('Soğutma kapasitesi yetersiz'), fire: t('Yangın sistemi: gaz ya da duman algılandı'),
    'comms-loss': t('Haberleşme kesildi, veri eskidi'), 'aux-loss': t('Yardımcı güç kesildi, UPS devrede'),
    'hot-cell': t('Hücre aşırı ısınıyor'),
    'weak-cell': alarm.value < alarm.reference ? t('Hücre gerilimi düşük') : t('Hücre gerilimi yüksek'),
    cooling: t('Raf soğutması yetersiz'), 'pcs-heat': t('PCS soğutucu sıcaklığı yüksek'),
  })[alarm.kind]
}
function alarmAction(kind: AlarmKind) {
  return ({
    'hvac-fail': t('Bloğun gücünü sınırlayın; soğutma ünitesinin beslemesini, arıza kodunu ve kompresörü kontrol edin.'),
    'hvac-capacity': t('Gücü sınırlayın ya da ön soğutma yapın; kondenser serpantinini ve filtreleri kontrol edin. Sürekli tekrarlıyorsa kapasite yetersizdir.'),
    fire: t('Bloğu ayırın ve tesisin acil durum planını uygulayın. Kabini açmayın; söndürme ve havalandırma sisteminin durumunu uzaktan izleyin.'),
    'comms-loss': t('Bloğun değerleri eskidir; kararları bu değerlere dayandırmayın. Ağ bağlantısını, anahtarı ve BMS ağ geçidini kontrol edin.'),
    'aux-loss': t('Yardımcı trafo ve besleme kesicisini kontrol edin. UPS süresi bitmeden beslemeyi geri getirin ya da tesisi güvenli biçimde durdurun.'),
    'hot-cell': t('Bloğun gücünü düşürün ya da durdurun. Kabine yaklaşmadan önce gaz ve duman algılamayı kontrol edin; hücreye üreticinin prosedürüyle müdahale edin.'),
    'weak-cell': t('Dengelemeden sonra yeniden ölçün. Sapma sürerse modülü bakım listesine alın.'),
    cooling: t('Rafın soğutma birimini, filtreleri ve sıvı soğutmalıysa pompa ve debiyi kontrol edin.'),
    'pcs-heat': t('PCS gücünü sınırlayın; fanları ve hava filtrelerini kontrol edin.'),
  })[kind]
}
function alarmPlace(alarm: Alarm) {
  const { part, block, rack, module, cell } = alarm.at
  if (part) return nameOfKey(`${part}:${block}`)
  return [nameOfKey(`block:${block}`), rack && nameOfKey(`rack:${rack}`), module && nameOfKey(`module:${module}`), cell && nameOfKey(`cell:${cell}`)]
    .filter(Boolean).join(' › ')
}
function alarmValue(alarm: Alarm) {
  const digits = alarm.unit === 'V' ? 3 : 1
  const v = at(alarm.value, alarm.unit === 'ppm' || alarm.unit === 's' || alarm.unit === 'min' ? 0 : digits, alarm.unit === 'min' ? t('dk') : alarm.unit)
  const r = at(alarm.reference, alarm.unit === 'ppm' || alarm.unit === 's' ? 0 : digits, alarm.unit)
  if (alarm.kind === 'hvac-fail') return t('Besleme {v} (ayar {r})', { v, r })
  if (alarm.kind === 'hvac-capacity') return t('Yüklenme {v}', { v })
  if (alarm.kind === 'fire') return alarm.unit === 'ppm' ? t('H₂ {v} (eşik {r})', { v, r }) : t('Duman {v} (eşik {r})', { v, r })
  if (alarm.kind === 'comms-loss') return t('Son veri {v} önce (sınır {r})', { v, r })
  if (alarm.kind === 'aux-loss') return t('UPS ile yaklaşık {v}', { v })
  return alarm.kind === 'cooling'
    ? t('{v} (raf ortancası {r})', { v: at(alarm.value, digits, alarm.unit), r: at(alarm.reference, digits, alarm.unit) })
    : alarm.kind === 'pcs-heat'
      ? t('{v} (diğer PCS {r})', { v: at(alarm.value, digits, alarm.unit), r: at(alarm.reference, digits, alarm.unit) })
      : t('{v} (modül ortancası {r})', { v: at(alarm.value, digits, alarm.unit), r: at(alarm.reference, digits, alarm.unit) })
        + (alarm.cells && alarm.cells > 1 ? ` · ${t('modülde {n} hücre', { n: alarm.cells })}` : '')
}
function showAlarm(alarm: Alarm) {
  shown.value = alarm.id
  const target: Path = alarm.at
  go(upPath(target)); selected.value = keyOfPath(target)
}
const levelText = (level: AlarmLevel) => (level === 'critical' ? t('Kritik') : t('Uyarı'))
const alarmModes = computed(() => [{ id: 'list' as const, label: t('Liste') }, { id: 'batch' as const, label: t('Parti') }, { id: 'revision' as const, label: t('Revizyon') }])
function setAlarmMode(mode: 'list' | GroupBy) { alarmMode.value = mode; focusGroup.value = null }
const familyName = (family: string) => ({
  module: t('Modül'), rack: t('Raf'), pcs: t('PCS'), hvac: t('Soğutma ünitesi'), fire: t('Yangın sistemi'), scada: t('SCADA'), aux: t('Yardımcı güç'),
  distribution: t('Dağıtım panosu'),
})[family] ?? family
const groupName = (group: IdentityGroup<Alarm>) => [familyName(group.family), group.batch, t('rev. {r}', { r: group.revision })].filter(Boolean).join(' · ')
const groupLift = (group: IdentityGroup<Alarm>) =>
  group.lift === Number.POSITIVE_INFINITY ? t('yalnız bu grupta') : t('diğerlerinin {x} katı', { x: number(group.lift ?? 0, 1) })
const unplaced = computed(() => alarms.value.length - alarmGroups.value.reduce((sum, group) => sum + group.items.length, 0))
</script>

<template>
  <section class="battery-view" :class="{ touring: director }" :data-panel="panelOpen ? undefined : 'closed'">
    <div ref="stageEl" class="battery-stage">
      <BatteryScene v-if="!failed" ref="sceneView" :plant="plant" :blocks="state.blocks" :flow="state.flow" :soc="state.soc" :heat="state.heat" :temp-of="tempOf"
        :path="path" :isolated="isolated" :selected="selected" :separation="separation" :faults="faults" :marks="marks" :power="state.power" :show-flow="showFlow" :xray="xray" :faults-at="faultsAt" :notes="notes" :heat-of="heatOf" :recenter="recenter" :glide="!!director" :hero="!!director?.hero" @alarm="openAlarm"
        :pinned="pinned" @pins="pins = $event" @select="select" @open="open" @enter="enter" @up="up" @menu="showMenu" @failure="failed = true"/>
      <div v-else class="battery-fallback">
        <p>{{ t('3B görünüm açılmadı. Tesis verilerini ayrıntı panelinden inceleyebilirsiniz.') }}</p>
        <button type="button" class="battery-icon" @click="failed = false">{{ t('Yeniden dene') }}</button>
      </div>
      <div v-if="menu" ref="menuEl" class="battery-menu" role="menu" :style="menuStyle" :aria-label="menu.unit ? nameOfKey(menu.unit) : t('Görünüm')" @keydown="menuKeys">
        <strong v-if="menu.unit">{{ nameOfKey(menu.unit) }}</strong>
        <button v-if="menu.unit && canEnter(menu.unit)" type="button" role="menuitem" @click="menuDo(() => enter(menu!.unit!))"><Icon name="enter" :size="14"/>{{ CHAIN.includes(parseKey(menu.unit).kind) ? t('Yerinde aç') : t('İçini incele') }}</button>
        <button v-if="menu.unit" type="button" role="menuitem" @click="menuDo(() => approach(menu!.unit!))"><Icon name="locate" :size="14"/>{{ t('Yaklaş') }}</button>
        <button v-if="menu.unit && canOpen(menu.unit) && CHAIN.includes(parseKey(menu.unit).kind)" type="button" role="menuitem" @click="menuDo(() => open(menu!.unit!))"><Icon name="scene" :size="14"/>{{ t('İzole görünümde aç') }}</button>
        <button v-if="isolated" type="button" role="menuitem" @click="menuDo(showOnSite)"><Icon name="home" :size="14"/>{{ t('Sahada göster') }}</button>
        <button type="button" role="menuitem" @click="menuDo(() => recenter++)"><Icon name="home" :size="14"/>{{ t('Görünümü ortala') }}</button>
        <button v-if="level !== 'site'" type="button" role="menuitem" @click="menuDo(up)"><Icon name="back" :size="14"/>{{ t('Bir üst düzeye çık') }}</button>
      </div>
      <nav class="battery-crumbs" :aria-label="t('Batarya düzeyi')">
        <button v-if="level !== 'site'" type="button" class="battery-back" :title="t('Geri')" :aria-label="t('Geri')" @click="up"><Icon name="back" :size="14"/></button>
        <template v-for="(crumb, i) in crumbs" :key="crumb.label">
          <span v-if="i" class="battery-crumb-sep" aria-hidden="true">/</span>
          <button type="button" :aria-current="i === crumbs.length - 1 ? 'location' : undefined" @click="go(crumb.to)">{{ crumb.label }}</button>
        </template>
      </nav>
      <div v-if="!failed" class="battery-tools" role="toolbar" :aria-label="t('Görünüm')">
        <button type="button" :title="panelOpen ? t('Paneli kapat') : t('Paneli aç')" :aria-label="panelOpen ? t('Paneli kapat') : t('Paneli aç')"
          :aria-pressed="panelOpen" aria-controls="battery-panel" @click="panelOpen = !panelOpen"><Icon name="panel"/></button>
        <button v-if="packMap" type="button" :title="thermalOpen ? t('Termal izlemeyi kapat') : t('Termal izleme')" :aria-label="thermalOpen ? t('Termal izlemeyi kapat') : t('Termal izleme')"
          :aria-pressed="thermalOpen" aria-controls="battery-thermal" @click="toggleThermal"><Icon name="temperature"/></button>
        <button type="button" :title="t('Görünümü ortala')" :aria-label="t('Görünümü ortala')" @click="recenter++"><Icon name="home"/></button>
        <button v-if="isolated" type="button" :title="t('Sahada göster')" :aria-label="t('Sahada göster')" @click="showOnSite"><Icon name="scene"/></button>
        <button type="button" :title="xray ? t('Röntgeni kapat') : t('Röntgen: arızaların yeri')" :aria-label="t('Röntgen: arızaların yeri')" :aria-pressed="xray" @click="xray = !xray">
          <Icon name="xray"/></button>
        <button type="button" :title="t('Sunum turu')" :aria-label="t('Sunum turu')" :aria-pressed="!!director" @click="emit('present')"><Icon name="tour"/></button>
        <button v-if="level === 'site'" type="button" :title="t('Enerji akışı')" :aria-label="t('Enerji akışı')" :aria-pressed="showFlow" @click="showFlow = !showFlow">
          <Icon name="flow"/></button>
        <button type="button" :title="showMarks ? t('Alarm işaretlerini gizle') : t('Alarm işaretlerini göster')" :aria-label="t('Alarm işaretleri')" :aria-pressed="showMarks"
          @click="showMarks = !showMarks"><Icon name="alert"/></button>
      </div>
      <div v-if="!failed && xray" class="battery-xkey" role="note">
        <strong>{{ t('Röntgen · arızaların yeri') }}</strong>
        <template v-if="xrayAlarms.length">
          <span><i data-tone="critical"/>{{ t('kritik') }}</span>
          <span><i data-tone="warning"/>{{ t('uyarı') }}</span>
          <span><i data-tone="spread"/>{{ t('ısının yayıldığı birimler') }}</span>
          <button v-if="xrayOnly && alarms.length > 1" type="button" @click="xrayOnly = null">{{ t('Tüm arızalar') }}</button>
        </template>
        <small v-else>{{ t('Etkin arıza yok') }}</small>
      </div>
      <div v-if="selected && !inspection && groups.length && !director" class="battery-block">
        <div class="battery-block-head">
          <strong>{{ nameOfKey(selected) }}</strong>
          <span>
            <button type="button" class="battery-icon" :title="t('Yaklaş')" :aria-label="t('Yaklaş')" @click="approach(selected)"><Icon name="locate"/></button>
            <button v-if="canEnter(selected)" type="button" class="battery-inspect" @click="enter(selected)"><Icon :name="CHAIN.includes(parseKey(selected).kind) ? 'enter' : 'section'"/>{{ CHAIN.includes(parseKey(selected).kind) ? t('Yerinde aç') : t('İçini incele') }}</button>
            <button v-if="canOpen(selected) && CHAIN.includes(parseKey(selected).kind)" type="button" class="battery-icon" :title="t('İzole görünümde aç')" :aria-label="t('İzole görünümde aç')" @click="open(selected)"><Icon name="scene"/></button>
            <button type="button" class="battery-icon" :title="t('Kapat')" :aria-label="t('Kapat')" @click="pick(null)"><Icon name="close"/></button>
          </span>
        </div>
        <dl class="battery-rows"><div v-for="row in pickedRows" :key="row.label"><dt>{{ row.label }}</dt>
          <dd><a v-if="row.href" :href="row.href" target="_blank" rel="noopener noreferrer">{{ row.value }}</a><template v-else>{{ row.value }}</template></dd></div></dl>
      </div>
      <div v-if="inspection && !failed && !director" class="cutaway-controls">
        <button type="button" :aria-pressed="separation === 0" @click="moveLayers(0)">{{ t('Birleştir') }}</button>
        <label>{{ t('Ayrım') }} <output>{{ separation }}%</output>
          <input type="range" :value="separation" min="0" max="100" :aria-label="t('Ayrım')" @input="adjust(Number(($event.target as HTMLInputElement).value))">
        </label>
        <button type="button" :aria-pressed="separation === 100" @click="moveLayers(100)">{{ t('Parçaları ayır') }}</button>
      </div>
      <div v-if="!failed && !director && stationPins.length" class="station-pins">
        <button v-for="pin in stationPins" :key="pin.station.id" type="button" class="station-pin" :data-station="pin.station.id" :data-tone="pin.station.tone"
          :style="{ left: `${pin.x}px`, top: `${pin.y}px`, '--tone': pin.station.color }"
          :title="`${pin.station.name} · ${t(pin.station.label)} · ${t('Trafo ikizini aç')}`" :aria-label="`${pin.station.name} · ${t(pin.station.label)}`"
          @click="emit('station', pin.station.id)"><i/><strong>{{ stationTag(pin.station.id) }}</strong></button>
      </div>
      <slot name="overlay"/>
      <ul v-if="!failed && showFlow && level === 'site'" class="battery-key" :aria-label="t('Enerji akışı')">
        <li><i data-line="dc"/>DC</li><li><i data-line="lv"/>{{ t('AG') }}</li><li><i data-line="mv"/>{{ t('OG') }}</li>
      </ul>
    </div>

    <aside v-show="panelOpen" id="battery-panel" class="panel battery-panel">
      <header class="battery-head">
        <strong>{{ title }}</strong>
        <span class="tag">{{ source }}</span>
      </header>
      <p v-if="path.part" class="battery-hint">{{ t('Temsili ekipman kesiti. Gösterilen çalışma değerleri ekipmana aittir.') }}</p>

      <section v-if="alarms.length" class="battery-section battery-alarms" :aria-label="t('Alarmlar')">
        <h3>{{ t('Alarmlar') }} <span class="battery-count">{{ alarms.length }}</span>
          <button type="button" class="battery-locate-all" @click="locateFaults()"><Icon name="xray" :size="14"/> {{ t('Arızaların yerini göster') }}</button></h3>
        <fieldset class="battery-modes" :aria-label="t('Alarmları grupla')">
          <button v-for="mode in alarmModes" :key="mode.id" type="button" :aria-pressed="alarmMode === mode.id" @click="setAlarmMode(mode.id)">{{ mode.label }}</button>
        </fieldset>
        <ul v-if="alarmMode !== 'list'" class="battery-groups">
          <li v-for="group in alarmGroups" :key="group.key" :data-focus="focusGroup === group.key || undefined">
            <button type="button" class="battery-group-head" :aria-expanded="focusGroup === group.key" @click="focusGroup = focusGroup === group.key ? null : group.key">
              <strong>{{ groupName(group) }}</strong>
              <span>{{ t('{n} alarm · {u}/{p} birim', { n: group.items.length, u: group.units, p: group.population }) }}
                <em v-if="group.concentrated" :title="t('Bu gruptaki birimlerde alarm oranı aynı türün diğer birimlerine göre')">▲ {{ groupLift(group) }}</em>
                <small v-if="group.oneBlock" :title="t('Partiler bloklara kurulum sırasıyla dağılır; tek bloktaki yığılma soğutma ya da besleme gibi bir saha nedeninden de gelebilir.')">
                  · {{ t('hepsi Blok {b}’de, saha nedeni olabilir', { b: group.blocks[0] }) }}</small></span>
            </button>
            <ul v-if="focusGroup === group.key">
              <li v-for="alarm in group.items" :key="alarm.id" :data-level="alarm.level">
                <span>{{ alarmTitle(alarm) }} · {{ alarmPlace(alarm) }}</span>
                <button type="button" class="battery-icon" :title="t('Röntgende göster')" :aria-label="t('Röntgende göster')" @click="locateFaults(alarm)"><Icon name="xray" :size="14"/></button>
                <button type="button" class="battery-icon" :title="t('Yerini göster')" :aria-label="t('Yerini göster')" @click="showAlarm(alarm)"><Icon name="locate" :size="14"/></button>
              </li>
            </ul>
          </li>
          <li v-if="unplaced" class="battery-hint">{{ t('{n} alarm bir birime bağlı değil (blok düzeyi).', { n: unplaced }) }}</li>
        </ul>
        <p v-if="alarmMode !== 'list'" class="battery-hint">{{ t('Bir grubu açınca sahnede yalnız o grubun alarmları işaretlenir.') }}</p>
        <ul v-else>
          <li v-for="alarm in alarms.slice(0, 8)" :key="alarm.id" :data-level="alarm.level" :data-shown="shown === alarm.id || undefined">
            <span class="battery-alarm-icon"><Icon name="alert" :size="14"/></span>
            <div class="battery-alarm-body">
              <div class="battery-alarm-head"><strong>{{ alarmTitle(alarm) }}</strong><small>{{ levelText(alarm.level) }}</small></div>
              <span>{{ alarmPlace(alarm) }}</span>
              <span class="battery-alarm-value">{{ alarmValue(alarm) }}</span>
              <p v-if="shown === alarm.id">{{ alarmAction(alarm.kind) }}</p>
            </div>
            <div class="battery-alarm-tools">
              <button type="button" class="battery-icon" :title="t('Röntgende göster')" :aria-label="t('Röntgende göster')" @click="locateFaults(alarm)"><Icon name="xray"/></button>
              <button type="button" class="battery-icon" :title="t('Yerini göster')" :aria-label="t('Yerini göster')" @click="showAlarm(alarm)"><Icon name="locate"/></button>
            </div>
          </li>
        </ul>
        <p v-if="alarmMode === 'list' && alarms.length > 8" class="battery-hint">{{ t('ve {n} alarm daha', { n: alarms.length - 8 }) }}</p>
      </section>

      <section v-if="runaway && venting" class="battery-section battery-runaway" :aria-label="t('Isıl kaçak yayılımı')">
        <h3>{{ t('Isıl kaçak yayılımı') }}</h3>
        <p class="battery-hint">{{ t('Blok {b} · Raf {r} · Modül {m} · Hücre {c} gaz çıkarıyor. Isının hücreden hücreye, modülden modüle ve raftan rafa yayılışı oynatılır.', { b: venting.block, r: venting.rack!, m: venting.module!, c: venting.cell! }) }}</p>
        <div class="battery-run">
          <button type="button" class="battery-icon" :title="runPlaying ? t('Duraklat') : t('Oynat')" :aria-label="runPlaying ? t('Duraklat') : t('Oynat')" @click="playRun">
            <Icon :name="runPlaying ? 'pause' : 'play'"/></button>
          <input type="range" min="0" :max="RUN_END" step="5" :value="runT" :aria-label="t('Gaz çıkışından sonra geçen süre')" @input="seekRun">
          <output>{{ clock(runT) }}</output>
          <button type="button" class="battery-icon" :title="t('Başa sar')" :aria-label="t('Başa sar')" @click="resetRun"><Icon name="restart"/></button>
        </div>
        <div class="battery-run-options">
          <label><input v-model="runOptions.suppression" type="checkbox">{{ t('Söndürme devrede') }}</label>
          <label><input v-model="runOptions.barriers" type="checkbox">{{ t('Hücreler arası ısıl bariyer') }}</label>
        </div>
        <dl v-if="runNow && runEnd" class="battery-rows">
          <div><dt>{{ t('Kaçakta') }}</dt><dd>{{ t('{c} hücre · {m} modül · {r} raf', { c: runNow.cells, m: runNow.modules, r: runNow.racks }) }}</dd></div>
          <div><dt>{{ t('Söndürücü boşalması') }}</dt><dd>{{ runEnd.releaseAt === null ? t('yok') : clock(runEnd.releaseAt) }}</dd></div>
          <div><dt>{{ t('Sonuç') }}</dt><dd>{{ runOutcome }}</dd></div>
        </dl>
        <button type="button" class="battery-run-go" @click="toVenting"><Icon name="locate" :size="14"/>{{ t('Kaynağa git') }}</button>
        <p class="battery-hint">{{ t('Gecikmeler LFP modüller için temsili büyüklüklerdir; gerçek değerleri modülün yayılım testi (UL 9540A) verir.') }}</p>
      </section>

      <template v-if="level === 'site'">
        <div v-if="!overviewInHeader" class="battery-kpis">
          <div><span>{{ t('Aktif güç') }}</span><strong>{{ number(state.power, 2) }}<small>MW</small></strong>
            <em v-if="state.flow" :data-flow="state.flow">{{ flowText }}</em></div>
          <div><span>{{ t('Doluluk') }}</span><strong>{{ number(state.soc) }}<small>%</small></strong>
            <b class="battery-gauge" aria-hidden="true"><i :style="{ width: `${Math.min(100, Math.max(0, state.soc ?? 0))}%` }"/></b></div>
          <div><span>{{ t('Güç kullanımı') }}</span><strong>{{ number(state.usePct, 0) }}<small>%</small></strong>
            <em>{{ t('kurulu {mw} MW', { mw: number(capacityMW, 0) }) }}</em></div>
          <div><span>{{ t('Raf sıcaklığı') }}</span><strong>{{ number(state.rackTemp) }}<small>°C</small></strong>
            <em v-if="state.heat" :data-heat="state.heat">{{ heatText }}</em></div>
        </div>
        <dl class="battery-rows">
          <div><dt>{{ t('Depolanan enerji') }}</dt><dd>{{ energy(state.storedMWh) }} / {{ energy(capacityMWh * (state.soh ?? 100) / 100) }}</dd></div>
          <div v-if="state.soh !== null && state.soh < 100"><dt>{{ t('Sağlık (SOH)') }}</dt><dd>{{ number(state.soh, 1) }} %</dd></div>
          <div><dt>{{ t('Şarj edilebilir enerji') }}</dt><dd>{{ energy(state.roomMWh) }}</dd></div>
          <div><dt>{{ untilText }}</dt><dd>{{ duration }}</dd></div>
        </dl>
      </template>
      <dl v-else class="battery-rows">
        <div v-for="row in openedRows" :key="row.label"><dt>{{ row.label }}</dt>
          <dd><a v-if="row.href" :href="row.href" target="_blank" rel="noopener noreferrer">{{ row.value }}</a><template v-else>{{ row.value }}</template></dd></div>
      </dl>

      <section v-if="inspection" class="battery-section inspection">
        <h3>{{ t('Kesit katmanları') }}</h3>
        <p class="battery-hint">{{ t('Katmanı seçerek yakınlaşın.') }}</p>
        <div class="battery-chips" data-layout="parts">
          <button v-for="(name, i) in inspection.layers" :key="name" type="button" :aria-pressed="selected === 'layer:' + (i + 1)" @click="focusLayer(i)">
            <span class="part-index">{{ i + 1 }}</span>{{ name }}
          </button>
        </div>
        <button type="button" class="battery-inspect" @click="overview"><Icon name="section"/>{{ t('Tüm katmanlar') }}</button>
        <div class="principle">
          <strong>{{ t('Çalışma prensibi') }}</strong>
          <p>{{ inspection.principle }}</p>
        </div>
        <p class="battery-hint">{{ t('Temsili mekanizma. Ölçek ve parça yerleşimi örnek amaçlıdır.') }}</p>
      </section>
      <section v-else-if="groups.length" class="battery-section">
        <p v-if="!path.part" class="battery-hint">{{ t('Ayrıntıları görmek için bir varlık seçin. İç görünümü açmak için çift tıklayın veya Enter tuşuna basın.') }}</p>
        <template v-for="group in groups" :key="group.kind">
          <details v-if="group.keys.length > 24" class="battery-many">
            <summary><h3>{{ groupTitle(group.kind) }}</h3><span>{{ group.keys.length }}</span>
              <i v-if="group.keys.some((key) => marks[key])" :data-alarm="group.keys.some((key) => marks[key] === 'critical') ? 'critical' : 'warning'" :title="t('Alarm var')"/></summary>
            <div class="battery-chips" data-dense="true">
              <button v-for="key in group.keys" :key="key" type="button" :aria-pressed="selected === key" :title="nameOfKey(key)" :aria-label="nameOfKey(key)" :data-alarm="marks[key]"
                @click="pick(key)" @dblclick="enter(key)" @keydown.enter.prevent="enter(key)">{{ ['block', 'pcs', 'line'].includes(group.kind) ? chipText(group.kind, key) : nameOfKey(key) }}</button>
            </div>
          </details>
          <template v-else>
          <h3>{{ groupTitle(group.kind) }}</h3>
          <div class="battery-chips" :data-layout="level === 'site' ? 'assets' : group.kind === 'part' ? 'parts' : undefined" :data-dense="group.keys.length > 12 || undefined">
            <button v-for="key in group.keys" :key="key" type="button" :aria-pressed="selected === key" :title="nameOfKey(key)" :aria-label="nameOfKey(key)" :data-alarm="marks[key]"
              @click="group.kind === 'part' ? enter(key) : pick(key)" @dblclick="enter(key)" @keydown.enter.prevent="enter(key)">
              <Icon v-if="level === 'site'" :name="assetIcon(key)" :size="16"/>
              <span v-else-if="group.kind === 'part'" class="part-index">{{ parseKey(key).n }}</span>
              {{ level === 'site' ? nameOfKey(key) : chipText(group.kind, key) }}
              <span v-if="group.kind === 'part'" class="open-cutaway" aria-hidden="true">{{ t('Kesiti aç') }}</span>
            </button>
          </div>
          </template>
        </template>
      </section>

      <ul v-if="level === 'site' || chain" class="battery-legend">
        <template v-if="level === 'site'">
          <li><i data-flow="charge"/>{{ t('Şarj') }}</li><li><i data-flow="discharge"/>{{ t('Deşarj') }}</li>
          <li><i data-flow="idle"/>{{ t('Beklemede') }}</li><li><i data-heat="watch"/>{{ t('Soğutma birimi: raf sıcaklığı') }}</li>
        </template>
        <template v-else>
          <li><i data-heat="normal"/>{{ t('Olağan') }}</li><li><i data-heat="watch"/>{{ t('İzlenmeli') }}</li>
          <li><i data-heat="high"/>{{ t('Yüksek') }}</li><li>{{ t('Gösterge ışığı: sıcaklık') }}</li>
        </template>
      </ul>

      <details class="battery-notes">
        <summary><Icon name="info" :size="13"/>{{ t('Açıklamalar') }}</summary>
        <p>{{ t('Yerleşim temsilidir: {blocks} blok, her biri yaklaşık {mwh} MWh. Güç bloklara eşit paylaştırılır.', { blocks: state.blocks, mwh: number(ratings(plant).blockMWh, 1) }) }}</p>
        <p>{{ t('Yalnız bu ekranın güç, doluluk ve raf sıcaklığı değerleri kullanılır; raf, modül ve hücre değerleri bunlardan türetilen temsili değerlerdir. Sıcaklık renkleri gösterim eşiğidir (35 °C ve 45 °C).') }}</p>
        <p>{{ t('PCS, trafo, şalt ve kablo değerleri genel gerilim seviyeleri ve basit kayıp eğrileriyle hesaplanan temsili değerlerdir.') }}</p>
        <p>{{ t('Süre tahmini, güç bugünkü değerinde sabit kalırsa geçerlidir.') }}</p>
        <p>{{ t('Sahne: sol tuşla sürükleyerek sahada gezinin, orta tuşla (tekerleğe basılı) açıyı çevirin, tekerlekle imlecin olduğu yere yakınlaşın. Çift tık sahne değişmeden içine iner: konteynerin kapıları açılır, raf seçilir, modül raftan çekmece gibi çıkar, hücre sırasından biraz yükselir. Sağ tık menüsünden izole görünüme geçilir. Esc bir üst düzeye çıkar.') }}</p>
      </details>
    </aside>

    <div v-if="packMap && (director ? director.heat : thermalOpen)" id="battery-thermal" ref="thermalEl" class="battery-heatmap">
      <HeatMap :pack="packMap" :layout="packLayout" :hottest-packs="heatMap?.hottest ?? []" :current-cell="packCell" closable
        @select="packPicked = $event" @open="openFromMap" @close="thermalOpen = false"/>
    </div>
  </section>
</template>

<style scoped>
.battery-view { display:grid; grid-template-columns:minmax(0, 1fr) clamp(290px, 26%, 336px); gap:14px; align-items:start; }
.battery-view[data-panel=closed] { grid-template-columns:minmax(0, 1fr); }
.battery-heatmap { grid-column:1 / -1; }
.station-pins { position:absolute; inset:0; pointer-events:none; z-index:2; }
.station-pin { position:absolute; transform:translate(-50%,-115%); display:flex; gap:5px; align-items:center; padding:3px 7px; border:0; border-radius:3px; background:#11202ce6; color:#fff; font-size:12px; line-height:1.3; white-space:nowrap; cursor:pointer; pointer-events:auto; box-shadow:0 1px 4px #0b192e; }
.station-pin i { width:9px; height:9px; border-radius:50%; background:var(--tone); box-shadow:0 0 0 2px #fff3; }
.station-pin:hover, .station-pin:focus-visible { outline:2px solid var(--tone); outline-offset:1px; }
.battery-stage { position:relative; scroll-margin-top:64px; min-height:max(540px, calc(100vh - 182px)); border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px);
  overflow:hidden; background:var(--panel, #ffffff); box-shadow:var(--shadow, none); }
.battery-fallback { display:grid; min-height:inherit; place-content:center; justify-items:center; gap:8px; padding:24px; color:var(--dim, #5f6b78); text-align:center; }
.battery-fallback p { margin:0; }
.battery-crumbs, .battery-tools, .battery-key { position:absolute; background:rgba(255, 255, 255, .94); border:1px solid var(--line, #e2e6ea);
  border-radius:6px; box-shadow:0 1px 3px rgba(16, 24, 40, .08); backdrop-filter:blur(4px); }
.battery-crumbs { top:14px; left:14px; display:flex; flex-wrap:wrap; align-items:center; gap:2px; max-width:calc(100% - 80px); padding:3px 6px 3px 3px;
  font-size:var(--text-sm, 12.5px); color:var(--faint, #8b96a2); }
.battery-crumbs button { height:30px; padding:0 6px; border:0; border-radius:4px; background:none; color:var(--dim, #5f6b78); font:500 var(--text-sm, 12.5px) var(--body-font, system-ui, sans-serif); cursor:pointer; }
.battery-crumbs button:hover { background:var(--hover, #f2f4f6); color:var(--ink, #17202a); }
.battery-crumbs button[aria-current] { color:var(--ink, #17202a); font-weight:600; cursor:default; }
.battery-crumbs button[aria-current]:hover { background:none; }
.battery-crumbs .battery-back { display:grid; place-items:center; width:24px; padding:0; margin-right:2px; border-right:1px solid var(--line, #e2e6ea); border-radius:4px 0 0 4px; }
.battery-crumb-sep { color:var(--line-strong, #cfd6dd); }
.battery-menu { position:absolute; z-index:5; display:grid; min-width:180px; padding:4px; border:1px solid var(--line, #e2e6ea); border-radius:6px; background:var(--panel, #fff);
  box-shadow:0 6px 20px rgb(15 23 42 / .16); font-size:var(--text-sm, 12.5px); }
.battery-menu strong { padding:4px 8px 6px; border-bottom:1px solid var(--line, #e2e6ea); margin-bottom:2px; font-weight:600; }
.battery-menu button { display:flex; gap:8px; align-items:center; padding:6px 8px; border:0; border-radius:4px; background:none; color:var(--ink, #17202a); text-align:left; cursor:pointer; }
.battery-menu button:hover, .battery-menu button:focus-visible { background:var(--hover, #f2f4f6); outline:none; }
.battery-xkey { position:absolute; left:50%; bottom:10px; display:flex; flex-wrap:wrap; justify-content:center; align-items:center; gap:6px 12px; max-width:calc(100% - 20px); padding:6px 12px; transform:translateX(-50%);
  border:1px solid rgba(255, 255, 255, .14); border-radius:6px; background:rgba(18, 19, 21, .82); color:#d5d9de; font-size:var(--text-xs, 11.5px); }
.battery-xkey strong { font-weight:600; white-space:nowrap; }
.battery-xkey span { display:inline-flex; align-items:center; gap:5px; white-space:nowrap; }
.battery-xkey i { width:14px; height:3px; border-radius:2px; box-shadow:0 0 6px currentColor; }
.battery-xkey i[data-tone=critical] { background:#ef4444; color:#ef4444; }
.battery-xkey i[data-tone=warning] { background:#f59e0b; color:#f59e0b; }
.battery-xkey i[data-tone=spread] { background:linear-gradient(90deg, #ffd166, #ff7a1a); color:#ff9a3c; }
.battery-xkey small { color:#8a9097; }
.battery-xkey button { padding:2px 8px; border:1px solid rgba(255, 255, 255, .25); border-radius:999px; background:none; color:#d5d9de; font:inherit; cursor:pointer; }
.battery-xkey button:hover { background:rgba(255, 255, 255, .08); }
.battery-locate-all { display:inline-flex; align-items:center; gap:4px; margin-left:auto; padding:2px 8px; border:1px solid var(--line, #e2e6ea); border-radius:999px;
  background:none; color:var(--text, #1f2933); font:inherit; font-size:var(--text-xs, 11.5px); font-weight:500; letter-spacing:0; text-transform:none; cursor:pointer; }
.battery-locate-all:hover { background:var(--hover, #f2f4f6); }
.battery-alarm-tools { display:flex; flex-direction:column; gap:2px; }
.battery-tools { top:14px; right:14px; display:grid; gap:4px; padding:5px; border:1px solid #ffffff40; border-radius:12px; background:#102536ed; box-shadow:0 4px 16px #10243530; }
.battery-tools button { display:grid; place-items:center; width:35px; height:35px; padding:0; border:0; border-radius:8px; background:none; color:#f0f6fb; cursor:pointer; transition:background .15s; }
.battery-tools svg { width:19px; height:19px; }
.battery-tools button:hover { background:#ffffff26; }
.battery-tools button[aria-pressed=true] { background:#83e6d4; color:#153747; }
.battery-key { bottom:10px; right:10px; display:flex; gap:12px; margin:0; padding:5px 10px; list-style:none; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-weight:600; }
.battery-key li { display:flex; align-items:center; gap:5px; }
.battery-key i { width:14px; height:3px; border-radius:2px; }
i[data-line=dc] { background:#22c55e; } i[data-line=lv] { background:#3b82f6; } i[data-line=mv] { background:#ef4444; }

.battery-panel { display:grid; gap:14px; padding:16px; min-width:0; }
@media (min-width:1081px) {
  .battery-panel { max-height:max(540px, calc(100vh - 182px)); overflow:auto; }
}
.battery-head { display:flex; justify-content:space-between; align-items:center; gap:8px; padding-bottom:10px; border-bottom:1px solid var(--line, #e2e6ea); }
.battery-head strong { font-size:16px; font-weight:650; }
.battery-section { display:grid; gap:7px; }
.battery-many summary { display:flex; gap:6px; align-items:center; cursor:pointer; list-style-position:outside; }
.battery-many summary h3 { margin:0; }
.battery-many summary span { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.battery-many summary i { width:7px; height:7px; border-radius:50%; background:#d97706; }
.battery-many summary i[data-alarm=critical] { background:#dc2626; }
.battery-many .battery-chips { margin-top:6px; }
.battery-panel h3 { display:flex; align-items:center; gap:6px; margin:6px 0 0; color:var(--dim, #54677a); font-size:11px; font-weight:600; letter-spacing:.07em; text-transform:uppercase; }
.battery-count { min-width:18px; height:16px; padding:0 5px; border-radius:8px; background:#ef4444; color:#fff; font-size:10.5px; line-height:16px; letter-spacing:0; text-align:center; }

.battery-kpis { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
.battery-kpis div { display:grid; gap:2px; align-content:start; padding:9px 10px; border:1px solid var(--line, #e2e6ea); border-radius:6px; background:#fbfcfd; }
.battery-kpis span { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.battery-kpis strong { font-size:19px; font-weight:650; letter-spacing:-.01em; font-variant-numeric:tabular-nums; }
.battery-kpis small { margin-left:3px; color:var(--faint, #8b96a2); font-size:11.5px; font-weight:600; }
.battery-kpis em { color:var(--faint, #8b96a2); font-size:var(--text-xs, 11.5px); font-style:normal; font-weight:600; }
.battery-gauge { display:block; height:4px; margin-top:4px; border-radius:2px; background:var(--line, #e2e6ea); overflow:hidden; }
.battery-gauge i { display:block; height:100%; background:var(--action, #2f7bf0); transition:width .4s; }

.battery-rows { display:grid; margin:0; }
.battery-rows div { display:flex; justify-content:space-between; align-items:baseline; gap:12px; padding:6px 0; border-bottom:1px solid var(--line, #e2e6ea); }
.battery-rows div:last-child { border-bottom:0; }
.battery-rows dt { color:var(--dim, #5f6b78); font-size:var(--text-sm, 12.5px); }
.battery-rows dd { margin:0; font-size:var(--text-md, 13.5px); font-weight:600; font-variant-numeric:tabular-nums; text-align:right; }

.battery-chips { display:flex; flex-wrap:wrap; gap:4px; }
.battery-chips button { min-width:28px; height:26px; padding:0 7px; border:1px solid var(--line, #e2e6ea); border-radius:5px; background:var(--panel, #fff); color:var(--dim, #5f6b78);
  font:600 var(--text-xs, 11.5px) var(--body-font, system-ui, sans-serif); font-variant-numeric:tabular-nums; cursor:pointer; }
.battery-chips button:hover { border-color:var(--line-strong, #cfd6dd); color:var(--ink, #17202a); }
.battery-chips[data-dense] button { min-width:25px; height:23px; padding:0 3px; font-size:11px; }
.battery-chips button[aria-pressed=true] { border-color:var(--accent, #1d64d8); background:var(--tint, #edf3fd); color:var(--accent, #1d64d8); }
.battery-chips button[data-alarm=warning] { border-color:#f59e0b; box-shadow:inset 0 -2px 0 #f59e0b; }
.battery-chips button[data-alarm=critical] { border-color:#ef4444; box-shadow:inset 0 -2px 0 #ef4444; }
.cutaway-controls { position:absolute; bottom:20px; left:50%; transform:translateX(-50%); width:min(460px, calc(100% - 24px)); display:flex; align-items:center; gap:12px; padding:10px; border:1px solid #ffffff38; border-radius:14px; background:#132b3df5; color:#fff; box-shadow:0 5px 18px #15293926; }
.battery-stage:has(.battery-xkey) .cutaway-controls { bottom:64px; }
.cutaway-controls button { border:0; padding:9px; border-radius:7px; background:#ffffff13; color:white; font:600 12px var(--body-font, system-ui); cursor:pointer; }
.cutaway-controls button[aria-pressed=true] { background:#83e6d4; color:#153747; }
.cutaway-controls button:hover { box-shadow:inset 0 0 0 1px #83e6d4; }
.cutaway-controls label { flex:1; min-width:55px; color:white; font-size:11px; }
.cutaway-controls output { float:right; color:#83e6d4; font-variant-numeric:tabular-nums; }
.cutaway-controls input { display:block; width:100%; margin:2px 0 0; accent-color:#83e6d4; cursor:ew-resize; }
.principle { margin:8px 0; padding:13px; background:#eef6f7; color:#234451; border-radius:9px; line-height:1.55; }
.principle p { margin:5px 0 0; }
.inspection .battery-inspect { justify-content:center; padding:9px; }
.open-cutaway { margin-left:auto; white-space:nowrap; color:var(--accent, #086d70); font-size:11px; }
.battery-block { position:absolute; bottom:14px; left:14px; width:min(338px, calc(100% - 28px)); max-height:36%; overflow:auto; display:grid; gap:4px; padding:12px; border:1px solid var(--line, #e2e6ea); border-radius:10px; background:#fffffff5; box-shadow:0 6px 24px #10243523; }
.battery-stage:has(.battery-key, .battery-xkey) .battery-block { bottom:60px; }
.battery-block-head { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; }
.battery-block-head strong { font-size:var(--text-md, 13.5px); }
.battery-block-head span { display:flex; gap:2px; }
.battery-inspect { display:inline-flex; align-items:center; gap:5px; padding:4px 7px; border:1px solid var(--line, #e2e6ea); border-radius:5px; background:var(--tint, #edf3fd); color:var(--accent, #1d64d8); font:inherit; font-weight:600; cursor:pointer; }
.battery-chips[data-layout] { display:grid; gap:6px; }
.battery-chips[data-layout=assets] { grid-template-columns:repeat(2, minmax(0, 1fr)); }
.battery-chips[data-layout] button { display:flex; align-items:center; gap:7px; min-height:34px; height:auto; padding:6px 8px; text-align:left; border-radius:7px; font-size:12px; overflow-wrap:anywhere; transition:background .16s, border-color .16s; }
.battery-chips[data-layout] button:not([aria-pressed=true]) { background:#f6f9fb; color:#35495b; }
.battery-chips[data-layout] button:hover { background:var(--tint, #e1f4f1); color:var(--accent, #086d70); }
.battery-chips[data-layout] svg { flex:none; color:var(--accent, #086d70); }
.part-index { display:grid; flex:none; place-items:center; width:23px; height:23px; border-radius:50%; background:#182b41; color:white; }
.inspection .battery-chips[data-layout=parts] button::after { content:''; margin-left:auto; width:6px; height:6px; border:solid currentColor; border-width:1.5px 1.5px 0 0; transform:rotate(45deg); margin-right:5px; }
.battery-icon { display:grid; place-items:center; width:26px; height:26px; padding:0; border:0; border-radius:5px; background:none; color:var(--dim, #5f6b78); cursor:pointer; }
.battery-icon:hover { background:var(--hover, #f2f4f6); color:var(--accent, #1d64d8); }
.battery-fallback .battery-icon { width:auto; padding:0 10px; }

.battery-alarms ul { display:grid; gap:6px; margin:0; padding:0; list-style:none; }
.battery-alarms li { display:grid; grid-template-columns:auto 1fr auto; gap:8px; align-items:start; padding:8px 6px 8px 9px; border:1px solid var(--line, #e2e6ea);
  border-radius:6px; font-size:var(--text-sm, 12.5px); }
.battery-alarms li[data-shown] { border-color:#c9d9f5; background:var(--tint, #edf3fd); }
.battery-alarm-icon { display:grid; place-items:center; width:22px; height:22px; border-radius:5px; background:#fef3c7; color:#b45309; }
.battery-alarms li[data-level=critical] .battery-alarm-icon { background:#fee2e2; color:#dc2626; }
.battery-alarm-body { display:grid; gap:1px; min-width:0; color:var(--dim, #5f6b78); }
.battery-alarm-head { display:flex; justify-content:space-between; align-items:baseline; gap:8px; }
.battery-alarm-head strong { color:var(--ink, #17202a); font-weight:600; }
.battery-alarm-head small { color:#b45309; font-size:11px; font-weight:600; }
.battery-alarms li[data-level=critical] .battery-alarm-head small { color:#dc2626; }
.battery-modes { display:inline-flex; min-width:0; padding:0; margin:0 0 6px; border:1px solid var(--line, #e2e6ea); border-radius:5px; overflow:hidden; }
.battery-modes button { padding:2px 8px; border:0; border-radius:0; background:transparent; font-size:var(--text-xs, 11.5px); }
.battery-modes button + button { border-left:1px solid var(--line, #e2e6ea); }
.battery-modes button[aria-pressed=true] { background:var(--tint, #edf3fd); color:var(--accent, #257de0); font-weight:600; }
.battery-groups { display:grid; gap:6px; margin:0; padding:0; list-style:none; }
.battery-groups > li { border:1px solid var(--line, #e2e6ea); border-radius:6px; }
.battery-groups > li[data-focus] { border-color:#c9d9f5; background:var(--tint, #edf3fd); }
.battery-groups > li.battery-hint { border:0; }
.battery-group-head { display:grid; gap:1px; width:100%; padding:6px 9px; border:0; background:transparent; text-align:left; }
.battery-group-head strong { font-weight:600; }
.battery-group-head span { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-variant-numeric:tabular-nums; }
.battery-group-head small { color:var(--dim, #5f6b78); font-size:inherit; }
.battery-group-head em { margin-left:6px; color:#b45309; font-style:normal; font-weight:600; }
.battery-groups ul { display:grid; gap:2px; margin:0; padding:0 6px 6px 9px; list-style:none; }
.battery-groups ul li { display:flex; gap:6px; align-items:center; justify-content:space-between; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.battery-groups ul li span { flex:1; }
.battery-groups ul li[data-level=critical] span { color:#b91c1c; }
.battery-alarm-value { color:var(--faint, #8b96a2); font-size:var(--text-xs, 11.5px); font-variant-numeric:tabular-nums; }
.battery-alarms p { margin:4px 0 0; color:var(--ink, #17202a); line-height:1.45; }

.battery-run { display:grid; grid-template-columns:auto 1fr auto auto; gap:6px; align-items:center; }
.battery-run input { width:100%; accent-color:#ff6a1a; }
.battery-run output { min-width:36px; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-variant-numeric:tabular-nums; text-align:right; }
.battery-run-options { display:flex; flex-wrap:wrap; gap:4px 12px; font-size:var(--text-xs, 11.5px); color:var(--dim, #5f6b78); }
.battery-run-options label { display:inline-flex; align-items:center; gap:5px; cursor:pointer; }
.battery-run-options input { width:14px; height:14px; margin:0; accent-color:var(--accent, #257de0); }
.battery-run-go { display:inline-flex; align-items:center; justify-self:start; gap:5px; padding:3px 9px; font-size:var(--text-xs, 11.5px); }
.battery-hint { margin:0; color:var(--faint, #8b96a2); font-size:var(--text-xs, 11.5px); }
.battery-legend { display:flex; flex-wrap:wrap; gap:4px 12px; margin:0; padding:10px 0 0; border-top:1px solid var(--line, #e2e6ea); list-style:none;
  font-size:var(--text-xs, 11.5px); color:var(--dim, #5f6b78); }
.battery-legend li { display:flex; align-items:center; gap:5px; }
.battery-legend i { width:9px; height:9px; border-radius:2px; background:var(--line, #e2e6ea); }
.battery-notes summary { display:flex; align-items:center; gap:6px; color:var(--faint, #8b96a2); font-size:var(--text-xs, 11.5px); font-weight:600; cursor:pointer; list-style:none; }
.battery-notes summary::-webkit-details-marker { display:none; }
.battery-notes p { margin:8px 0 0; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); line-height:1.5; }
[data-flow=charge] { color:var(--cyan, #0e7490); } i[data-flow=charge] { background:var(--cyan, #0e7490); }
[data-flow=discharge] { color:var(--success, #16a34a); } i[data-flow=discharge] { background:var(--success, #16a34a); }
i[data-flow=idle] { background:#8a949d; }
i[data-heat=normal] { background:var(--success, #16a34a); }
[data-heat=watch] { color:var(--amber, #d97706); } i[data-heat=watch] { background:var(--amber, #d97706); }
[data-heat=high] { color:var(--danger, #dc2626); } i[data-heat=high] { background:var(--danger, #dc2626); }
@media (max-width: 1080px) { .battery-view { grid-template-columns:1fr; } }

.battery-view.touring { position:fixed; inset:0; z-index:500; display:block; background:#eaf1f6; }
.touring .battery-stage { height:100%; min-height:0; border:0; border-radius:0; }
.touring .battery-panel, .touring .battery-tools, .touring .battery-crumbs, .touring .battery-key, .touring .battery-xkey { display:none; }
.touring .battery-scene { bottom:64px; }
.touring .battery-heatmap { position:absolute; right:24px; bottom:88px; z-index:6; width:min(440px, 34vw); margin:0; border-radius:16px; box-shadow:0 14px 40px #041e3840; }
@media(max-width:800px) { .touring .battery-scene { bottom:104px; } }
</style>
