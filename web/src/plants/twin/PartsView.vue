<script setup lang="ts">
import { inject, ref, watch } from 'vue'
import { RotateCcw, ScanEye } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import type { InspectPart } from './inspect'
import MachinePick from './MachinePick.vue'
import { partCardPlace } from './partCard'
import type { MachineStage } from './machine'
import type { PartsContent } from './parts'
import { usePartPick } from './partPick'
import { type TwinValues, useTwinView } from './view'
import './twin.css'

/**
 * The components view of every plant ("Santral bileşenleri": the HES unit, the RES nacelle, and any plant's
 * machine after them): the chosen component alone from the plant's own model, live, turnable as in Atlas, its
 * housings see-through so what is inside stays in sight. A click, or a chip beside the view (`pick`), picks one
 * of its parts: the shared pick panel shows it with the rest see-through, its group alone or taken apart. Only
 * `content` differs between plants (twin/parts.ts).
 */
const props = defineProps<{ content: PartsContent; scope: string; values: TwinValues; motion: boolean; pick: string | null
  tags?: Readonly<Record<string, string>> }>()
const emit = defineEmits<{ pick: [id: string | null]; items: [parts: InspectPart[]]; failure: [] }>()

const host = ref<HTMLDivElement>(), xray = ref(false)
// In a parts panel the picked part's card goes to its detail column (not over the model); alone, it floats on the model.
const place = inject(partCardPlace, undefined)
const view = useTwinView<MachineStage>(host, {
  load: (renderer, repaint, signal) => props.content.load(renderer, repaint, signal),
  values: () => props.values, motion: () => props.motion, failure: () => emit('failure'),
  start(stage) { stage.setGhostRest(true); stage.setXray(xray.value); show(stage); picking.pick(props.pick) },
  pick: id => picking.pick(id ?? null),
  camera: props.content.camera, transparent: props.content.transparent, shadows: props.content.shadows,
})
const ready = view.ready
let members: string[] = []
const picking = usePartPick(view, {
  reading: id => {
    const s = props.content.sensor(id)
    return s && { id, tag: props.tags?.[id] ?? s.tag, name: t(s.tr), value: number(props.values[id] ?? null, s.digits), unit: s.unit }
  },
  base: () => members, whole: () => reset(),
})
const { scope: pickScope, spread: pickSpread, part: pickedPart } = picking

/** The chosen component's parts make the view. */
function show(stage: MachineStage | undefined = view.stage()) {
  if (!stage) return
  const own = props.content.scope(props.scope)
  const parts = [...stage.parts.values()].filter(p => own(p.group))
  members = parts.map(p => p.id)
  emit('items', parts)
  if (picking.picked.value && !members.includes(picking.picked.value)) picking.close()
  picking.apply(stage)
  reset()
}
function reset() {
  const stage = view.stage(), own = props.content.frameOf?.(props.scope)
  if (stage) view.frameBox(stage.scopeBounds(), own?.side ?? props.content.side, own?.fill)
}
watch(() => props.scope, () => show())
watch(() => props.pick, id => { if (id) picking.pick(id); else if (picking.picked.value) picking.close() })
watch(picking.picked, id => { if (id !== props.pick) emit('pick', id) })
watch(xray, on => view.stage()?.setXray(on))
</script>
<template>
  <div class="twin-parts-model" :data-ready="ready" :data-scope="scope" :style="{ background: content.background }" @contextmenu.prevent>
    <div ref="host" class="twin-parts-stage" role="img" :aria-label="t(content.label)"/>
    <p v-if="!ready" class="twin-parts-loading" role="status">{{ t(content.loading) }}</p>
    <div class="twin-parts-tools">
      <button type="button" :aria-pressed="xray" @click="xray=!xray"><ScanEye :size="14"/>{{ t('Saydam gövde') }}</button>
      <button type="button" :title="t('Kamerayı sıfırla')" :aria-label="t('Kamerayı sıfırla')" @click="reset"><RotateCcw :size="15"/></button>
    </div>
    <Teleport defer :to="place?.target.value" :disabled="!place?.target.value">
      <MachinePick v-if="pickedPart" :compact="!place" :back="place?.back()" :name="picking.name.value" :group="picking.group.value" :info="picking.info.value" :readings="picking.readings.value"
        :scope="pickScope" :spread="pickSpread" @close="picking.close" @scope="picking.setScope" @spread="picking.setSpread" @settle="picking.frameGroup"><slot name="card"/></MachinePick>
    </Teleport>
  </div>
</template>
