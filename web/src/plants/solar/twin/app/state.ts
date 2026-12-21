import { computed, reactive, ref } from 'vue'
import { type Mounting, type Plant, PLANT_ID, plantFor, locate } from '../layers/1-equipment'
import { type AlarmKind, alarmKind, alarmLossSeries, atRisk, detect, expectedDay, exposure, lossBreakdown, lossSeries, FIRST_HOUR, LAST_HOUR, maintenanceForecasts, plantDay, rankFindings, rankInverters, SAMPLE_DRIFTS, simulatedSignals, simulateDay, simulateHistory, sliceDay, STEP_HOURS, stoppageTotals } from '../layers/3-calc'

// The reader's choices and what follows from them. One module-wide state: the plant comes from the choices, and the
// scene, tree, inspector and lists all read the same plant.
export const spec = reactive({ acMW: 50, mounting: 'tracker' as Mounting, inverterId: 'string-250', moduleId: 'bifacial-600', stringModules: 26 })

export const plant = computed<Plant>(() => {
  const mw = Number.isFinite(spec.acMW) ? Math.min(200, Math.max(1, spec.acMW)) : 50
  return plantFor(mw, spec.mounting, { inverterId: spec.inverterId, moduleId: spec.moduleId, stringModules: spec.stringModules })
})

// ---- selection ----

export const selection = ref(PLANT_ID)
/** Set when the next selection should also fly the camera there (a click in the tree, not in the scene). */
export const flyOnSelect = { value: false }
export const expanded = reactive(new Set<string>([PLANT_ID]))
export const tab = ref<'inspect' | 'performance' | 'maintenance' | 'alarms' | 'checks'>('inspect')

export function selectUnit(id: string, fly = false) {
  flyOnSelect.value = fly
  selection.value = id
  // Open the tree down to the unit.
  const parts = id.split('.')
  expanded.add(PLANT_ID)
  if (parts.length > 1) expanded.add(parts[0])
  if (parts.length > 2) expanded.add(parts.slice(0, 2).join('.'))
}

// ---- time ----

export const date = ref('2026-06-21')
export const hour = ref(12)

// ---- alarms ----

/** An alarm in force from `from` up to `to`, in local solar hours; the whole day by default. */
export type ActiveAlarm = { key: number; kindId: string; unitId: string; from: number; to: number }
export const WHOLE_DAY: [number, number] = [0, 24]
export const alarms = ref<ActiveAlarm[]>([])
let nextKey = 1

export const activeAlarms = computed(() =>
  alarms.value.flatMap((alarm) => {
    const kind = alarmKind(alarm.kindId)
    const at = exposure(plant.value, kind, alarm.unitId)
    return at ? [{ ...alarm, kind, ...at }] : []
  }),
)
export const risk = computed(() => atRisk(plant.value, activeAlarms.value.map((a) => ({ kind: a.kind, unitId: a.unitId }))))
/** What each alarm alone takes from the plant, kW per step, against the same day without alarms; and what all of them
 *  take together, where overlapping alarms count once. Null for an alarm the simulation does not model yet. */
export const alarmLosses = computed(() => {
  const base = simulateDay(plant.value, date.value, [], { spread: false })
  const list = activeAlarms.value
  return {
    hours: base.hours,
    one: new Map(list.map((alarm) => [alarm.key, alarmLossSeries(plant.value, date.value, alarm, base)])),
    all: list.length ? lossSeries(base, simulateDay(plant.value, date.value, list, { spread: false })) : null,
  }
})

// ---- performance: the day as the data source gives it ----

/** The chosen day with the active alarms, and the same day for a healthy plant. */
export const fullDay = computed(() => simulateDay(plant.value, date.value, activeAlarms.value))
export const fullExpected = computed(() => expectedDay(plant.value, date.value))

/** How much of the day the numbers cover: all of it, up to the hour on the time bar, the three hours before it, or the
 *  window of a finding (an hour either side of it). */
export type Scope = 'day' | 'sofar' | 'recent' | 'finding'
export const scope = ref<Scope>('day')
const findingWindow = ref<[number, number]>([FIRST_HOUR, LAST_HOUR])
export function focusFinding(from: number, to: number) {
  findingWindow.value = [Math.max(FIRST_HOUR, from - 1), Math.min(LAST_HOUR + STEP_HOURS, to + 1)]
  scope.value = 'finding'
}
export const range = computed<[number, number]>(() => {
  switch (scope.value) {
    case 'sofar': return [FIRST_HOUR, hour.value + STEP_HOURS]
    case 'recent': return [hour.value - 3 + STEP_HOURS, hour.value + STEP_HOURS]
    case 'finding': return findingWindow.value
    default: return [FIRST_HOUR, LAST_HOUR + STEP_HOURS]
  }
})
/** The part of the day in scope, and the same part for a healthy plant: everything on the performance tab reads these. */
export const day = computed(() => (scope.value === 'day' ? fullDay.value : sliceDay(fullDay.value, ...range.value)))
export const expected = computed(() => (scope.value === 'day' ? fullExpected.value : sliceDay(fullExpected.value, ...range.value)))
export const summary = computed(() => plantDay(plant.value, day.value, expected.value))
export const ranking = computed(() => rankInverters(plant.value, day.value, expected.value))
export const loss = computed(() => lossBreakdown(plant.value, date.value, activeAlarms.value, scope.value === 'day' ? undefined : range.value))
/** What the rules find in the whole day's signals, without looking at the alarms: a window would cut a run in two. */
export const findings = computed(() => detect(simulatedSignals(plant.value, fullDay.value, activeAlarms.value)))
/** The same, with what each costs and whether it is going on at the hour on the time bar. */
export const rankedFindings = computed(() => rankFindings(plant.value, fullDay.value, fullExpected.value, findings.value, hour.value))
export const totals = computed(() => stoppageTotals(rankedFindings.value))
/** Colour the modules in the scene by how each inverter stands against its peers. */
export const heatOn = ref(false)

export function raise(kind: AlarmKind, unitId: string, [from, to]: [number, number] = WHOLE_DAY) {
  if (alarms.value.some((a) => a.kindId === kind.id && a.unitId === unitId)) return
  alarms.value = [...alarms.value, { key: nextKey++, kindId: kind.id, unitId, from, to }]
}
/** Changes the hours an alarm is in force. */
export function setWindow(key: number, from: number, to: number) {
  alarms.value = alarms.value.map((a) => (a.key === key ? { ...a, from, to } : a))
}
export const clearAlarm = (key: number) => {
  alarms.value = alarms.value.filter((a) => a.key !== key)
}
export const clearAlarms = () => {
  alarms.value = []
}

/** A spread of alarms over the plant, to see what the kinds look like. Units the plant lacks are skipped. */
const SAMPLE: [string, string, [number, number]?][] = [
  ['inverter-trip', 'TM03.INV05', [9.5, 13]], ['inverter-insulation', 'TM08.INV02'], ['inverter-comm', 'TM10.INV04', [8, 11]], ['inverter-derate', 'TM06.INV09'],
  ['string-open', 'TM12.INV09.S03'], ['string-low', 'TM07.INV02.S11', [10, 15]], ['tracker-motor', 'TM05.INV01.TK07'], ['tracker-angle', 'TM11.INV08.TK04'],
  ['tracker-controller', 'TM15.NCU2'], ['transformer-temp', 'TM02'], ['station-breaker', 'TM14', [14, 16.5]], ['soiling-high', 'MET02'], ['weather-sensor', 'MET01'],
]
export function raiseSamples() {
  for (const [kindId, unitId, window] of SAMPLE) {
    const kind = alarmKind(kindId)
    if (exposure(plant.value, kind, unitId)) raise(kind, unitId, window)
  }
}

/** The units that no longer exist after the plant changed drop out of the selection and the alarm list. */
export function keepValid() {
  if (!locate(plant.value, selection.value)) selectUnit(PLANT_ID)
  const valid = alarms.value.filter((a) => locate(plant.value, a.unitId))
  if (valid.length !== alarms.value.length) alarms.value = valid
}

// ---- many days ----

/** A sample history of the plant ending on the chosen day, with a slow fault of each kind (`SAMPLE_DRIFTS`). Worked out
 *  only when something reads it: the maintenance tab. */
export const HISTORY_DAYS = 30
export const history = computed(() => simulateHistory(plant.value, date.value, HISTORY_DAYS, SAMPLE_DRIFTS))
/** The history takes a moment: the scene's pins and the inspector read its forecasts only once the page has settled. */
export const historyReady = ref(false)
export const forecasts = computed(() => (historyReady.value ? maintenanceForecasts(history.value) : []))
/** What a MWh is worth and what a wash costs, in one unit of money: the reader's to set. */
export const washPrice = ref(80)
export const washCost = ref(12000)
