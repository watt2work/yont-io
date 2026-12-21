<script setup lang="ts">
import { ref, shallowRef, watch } from 'vue'
import { Vector3 } from 'three'
import { ArrowRight, RotateCcw } from 'lucide-vue-next'
import { number } from '../../../api'
import { t } from '../../../i18n'
import { reference, type Signal } from '../simulation'
import { assemblies, type AssemblyId } from '../assemblies'
import { LINE, stationOf } from './scope'
import { type NacelleStage, useNacelleView } from './nacelleView'

/**
 * The RES drivetrain view (its own view, on the shared 3D view and inspection: twin/view.ts, twin/inspect.ts):
 * only the shaft line, from the hub to the generator, pulled apart along the shaft with the yaw system below it,
 * the chosen assembly solid and labelled with its reading, the speed-up shown underneath. The nacelle section is
 * the shared machine view (twin/MachineView.vue) with the nacelle's content (machine.ts).
 */
const props = defineProps<{ values: Record<Signal, number | null>; motion: boolean; assembly: AssemblyId; labels?: boolean }>()
const emit = defineEmits<{ part: [id: AssemblyId]; station: [id: string]; inspect: []; failure: [] }>()
// The chosen station of the line: an assembly's (the app's selection) or one without sensors of its own (brake and coupling).
const chosen = ref(LINE.find(s => s.assembly === props.assembly)?.id)
watch(() => props.assembly, id => { if (LINE.find(s => s.id === chosen.value)?.assembly !== id) chosen.value = LINE.find(s => s.assembly === id)?.id; emit('station', chosen.value ?? id) }, { immediate: true })
// The chosen station is outlined on the model, as a picked part is in the other views.
watch(chosen, mark)
function mark() { view.stage()?.setMarked(chosen.value ? stations.get(chosen.value) : undefined) }
function choose(id: string) {
  const station = LINE.find(s => s.id === id)
  if (!station) return
  chosen.value = id; emit('station', id)
  if (station.assembly && station.assembly !== props.assembly) emit('part', station.assembly)
}

const host = ref<HTMLDivElement>(), spread = ref(0)
let goal = 0
const view = useNacelleView(host, {
  values: () => props.values, motion: () => props.motion, failure: () => emit('failure'),
  start: stage => startLine(stage),
  pick: id => chooseStation(id),
  frame: dt => { ease(dt); placePins() },
})
const ready = view.ready
function ease(dt: number) {
  if (spread.value === goal) return
  view.wake(.2)
  spread.value = Math.abs(goal - spread.value) <= dt * 1.6 ? goal : spread.value + Math.sign(goal - spread.value) * dt * 1.6
  view.stage()?.setSpread(spread.value)
}
function setSpread(amount: number) { goal = spread.value = amount; view.stage()?.setSpread(amount) }

// -- drivetrain ---------------------------------------------------------------------------------------------
type Pin = { id: string; name: string; at: [number, number]; assembly?: AssemblyId; channel?: Signal }
const pins = shallowRef<Pin[]>([]), stations = new Map<string, Set<string>>(), ratio = ref<number | null>(null)
function startLine(stage: NacelleStage) {
  const shaft = stage.shaft()
  for (const station of LINE) stations.set(station.id, new Set([...stage.parts.values()].filter(p => station.test(p.group)).map(p => p.id)))
  stage.setScope([...stations.values()].flatMap(ids => [...ids]))
  stage.setLayout(part => {
    const station = stationOf(part)
    if (!station) return undefined
    return station.drop !== undefined ? new Vector3(0, station.drop, 0) : shaft.clone().multiplyScalar(station.along ?? 0)
  })
  ratio.value = Number(stage.model.root.userData?.layout?.gear_ratio) || null
  frameLine(stage); mark()
  setSpread(0); goal = 1
}
function frameLine(stage: NacelleStage) {
  const before = stage === view.stage() ? spread.value : 0
  stage.setSpread(1)
  view.frameBox(stage.scopeBounds(), new Vector3(.2, .35, 1.3), 1.02)
  stage.setSpread(before)
}
function reset() { const stage = view.stage(); if (stage) frameLine(stage) }
function chooseStation(id: string | undefined) {
  const part = id ? view.stage()?.parts.get(id) : undefined
  const station = part && stationOf(part)
  if (station) choose(station.id)
}
function placePins() {
  const stage = view.stage()
  if (!stage || !props.labels) { if (pins.value.length) pins.value = []; return }
  const next: Pin[] = []
  for (const station of LINE) {
    const box = stage.boundsOf(stations.get(station.id) ?? new Set())
    if (box.isEmpty()) continue
    const top = new Vector3((box.min.x + box.max.x) / 2, station.drop === undefined ? box.max.y : box.min.y, (box.min.z + box.max.z) / 2)
    const at = view.project(top)
    if (!at) continue
    const channel = station.assembly ? assemblies.find(a => a.id === station.assembly)?.channels[0] : undefined
    next.push({ id: station.id, name: station.name, at: [Math.round(at[0] * 10) / 10, Math.round(at[1] * 10) / 10], assembly: station.assembly, channel })
  }
  if (JSON.stringify(next) !== JSON.stringify(pins.value)) pins.value = next
}
</script>
<template>
  <div class="twin-machine ege-drivetrain" :data-ready="ready" role="region" tabindex="0" :aria-label="t('Etkileşimli 3B aktarma hattı')" @contextmenu.prevent>
    <div ref="host" class="twin-machine-stage"/>
    <p v-if="!ready" class="twin-machine-loading" role="status">{{ t('Nasel yükleniyor…') }}</p>
      <template v-for="pin in pins" :key="pin.id">
        <i class="twin-machine-dot" aria-hidden="true" :style="{ left: pin.at[0]+'%', top: pin.at[1]+'%' }"/>
        <div class="twin-machine-pin twin-station" :class="{ below: pin.id==='yaw', chosen: pin.id===chosen }" :style="{ left: pin.at[0]+'%', top: pin.at[1]+'%' }">
          <button type="button" :data-part="pin.assembly ?? pin.id" :aria-pressed="pin.id===chosen" @click="choose(pin.id)">
            <span>{{ t(pin.name) }}</span>
            <b v-if="pin.channel"><code>{{ reference.sensors[pin.channel].tag }}</code> {{ number(values[pin.channel],reference.sensors[pin.channel].digits) }} {{ reference.sensors[pin.channel].unit }}</b>
          </button>
          <button v-if="pin.id===chosen" type="button" class="twin-station-go" @click="emit('inspect')">{{ t('Kesitte incele') }} <ArrowRight :size="13" aria-hidden="true"/></button>
        </div>
      </template>
      <p class="twin-machine-flow" :aria-label="t('Devir artışı')">
        <span>{{ t('Rotor') }} <b>{{ number(values.rotor_speed,1) }} rpm</b></span><i aria-hidden="true">→</i>
        <span>{{ t('Dişli kutusu') }} <b v-if="ratio">1:{{ number(ratio,1) }}</b></span><i aria-hidden="true">→</i>
        <span>{{ t('Jeneratör') }} <b>{{ number(values.generator_speed,0) }} rpm</b></span>
      </p>
      <label class="twin-machine-range twin-machine-spread"><span>{{ t('Ayrıştır') }}</span>
        <input :value="spread" type="range" min="0" max="1" step="0.05" :aria-label="t('Ayrıştırma miktarı')" @input="setSpread(Number(($event.target as HTMLInputElement).value))"/></label>
    <button class="twin-machine-reset" type="button" :title="t('Kamerayı sıfırla')" :aria-label="t('Kamerayı sıfırla')" @click="reset"><RotateCcw :size="16"/></button>
  </div>
</template>
