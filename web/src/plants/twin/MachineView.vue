<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { Vector3 } from 'three'
import { Boxes, RotateCcw } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import type { InspectPart } from './inspect'
import { MEDIUM_COLOURS, type MachineLinks, machineLinks } from './links'
import MachinePick from './MachinePick.vue'
import MachineTools from './MachineTools.vue'
import type { MachineContent, MachineCut, MachineStage } from './machine'
import { usePartPick } from './partPick'
import { type TwinValues, useTwinView } from './view'

/**
 * The machine section of every plant (HES turbine section, RES nacelle section, and any plant added after
 * them): the plant's own model in place, cut open (by a plane, or as built where the plant has that model), the cut
 * moved and mirrored to the eye's side, housings see-through, the chosen sensor's
 * reading on the model. Choosing an area in the list and clicking a part do the same: the area stays solid and the
 * rest fades, the clicked part tinted with its card. Where the plant gives its auxiliary systems (content.aux), a
 * focus of their own shows them round the machine with their links (twin/links.ts). A part on its own (alone, its group taken apart) is the
 * components view's (twin/PartsView.vue): the card opens it (`open`). Only `content` differs between plants (twin/machine.ts).
 */
const props = defineProps<{ content: MachineContent; values: TwinValues; motion: boolean
  /** The area to show (an id of content.areas), the picked part, the chosen sensor and its tag text. */
  focus?: string | null; pick?: string | null; selected?: string; tags?: Readonly<Record<string, string>>; showTags?: boolean
  /** Whether the card offers to open the picked part in the components view (the plant has it there). */
  open?: (part: InspectPart) => boolean }>()
const emit = defineEmits<{ area: [id: string]; pick: [id: string | null]; open: [part: InspectPart]; failure: [] }>()

const host = ref<HTMLDivElement>(), tagEl = ref<HTMLElement>()
const view = useTwinView<MachineStage>(host, {
  load: (renderer, repaint, signal) => props.content.load(renderer, repaint, signal),
  values: () => props.values, motion: () => props.motion, failure: () => emit('failure'),
  start, pick: choose, frame: placeTag, tick: dt => links.value?.update(dt, props.values),
  camera: props.content.camera, transparent: props.content.transparent, shadows: props.content.shadows,
})
const ready = view.ready
const area = ref(props.focus ?? 'all'), cut = ref<MachineCut>(props.content.partial ? 'partial' : 'plane'), offset = ref(props.content.offset), reach = ref(2)
const xray = ref(false)
/** The auxiliaries' focus (content.aux): the machine with its auxiliary systems round it and their links. */
const AUX = 'with-aux'
const aux = props.content.aux
const areaList = computed(() => [...(aux ? [{ id: AUX, name: t(aux.name) }] : []), ...props.content.areas.map(item => ({ id: item.id, name: t(item.name) }))])
const inAux = computed(() => area.value === AUX)
const links = shallowRef<MachineLinks>()
const MEDIA = { oil: 'Yağ', water: 'Su', air: 'Basınçlı hava', power: 'Elektrik', signal: 'Kumanda' } as const
const legend = computed(() => (links.value?.media() ?? []).map(id => ({ id, name: t(MEDIA[id]), colour: MEDIUM_COLOURS[id] })))
/** Outside their focus, the auxiliaries are hidden: the machine's own parts are what the view shows. */
function base(stage = view.stage()) {
  const apart = aux?.parts
  if (!apart || inAux.value || !stage) return undefined
  return [...stage.parts.values()].filter(p => !apart(p)).map(p => p.id)
}
const sensor = (id: string) => {
  const s = props.content.sensor(id)
  return s && { ...s, tag: props.tags?.[id] ?? s.tag }
}
const picking = usePartPick(view, {
  reading: id => { const s = sensor(id); return s && { id, tag: s.tag, name: t(s.tr), value: number(props.values[id] ?? null, s.digits), unit: s.unit } },
  base: () => base(), whole: () => showArea(),
})
const { picked, part: pickedPart } = picking
watch(picked, id => { if (id !== (props.pick ?? null)) emit('pick', id); relate() })
watch(() => props.pick, id => choose(id ?? undefined))
// Any change to what is shown: draw at full rate for a moment (the view idles at 30 frames a second).
watch([area, cut, offset, xray, picked], () => view.wake())

function start(stage: MachineStage) {
  reach.value = stage.reach(props.content.across)
  section(stage)
  showArea(stage)
  if (props.pick) choose(props.pick)
}
function areaParts(stage: MachineStage, id: string) {
  const test = props.content.areas.find(a => a.id === id)?.test
  return test ? [...stage.parts.values()].filter(p => test(p.group)).map(p => p.id) : []
}
function showArea(stage = view.stage()) {
  if (!stage) return
  const { side, fill } = props.content
  stage.setScope(base(stage))
  if (links.value) links.value.group.visible = inAux.value
  if (aux && inAux.value) {
    if (!links.value) { links.value = machineLinks(aux.links, id => stage.boundsOf(new Set([id])), aux.size); stage.scene.add(links.value.group) }
    relate(stage)
    // Auxiliaries standing apart are framed with the machine; those in it, as the whole machine is.
    view.frameBox(aux.parts ? stage.scopeBounds() : props.content.frame?.(stage) ?? stage.scopeBounds(), aux.side, aux.fill)
    return
  }
  if (area.value === 'all') { stage.setEmphasis(undefined); view.frameBox(props.content.frame?.(stage) ?? stage.scopeBounds(), side, fill.whole); return }
  const ids = areaParts(stage, area.value)
  stage.setEmphasis(ids)
  view.frameBox(stage.boundsOf(new Set(ids)), side, fill.area)
}
function reset() { showArea() }
/**
 * In the auxiliaries' focus a pick brings its links forward: an auxiliary's to what it serves, a machine part's to
 * the systems that feed its group; what they join stays solid, the rest fades. Nothing picked: all alike.
 */
function relate(stage = view.stage()) {
  if (!stage || !aux || !links.value || !inAux.value) return
  const id = picked.value, group = id ? stage.parts.get(id)?.group : undefined
  if (!id) { stage.setEmphasis(undefined); links.value.highlight(undefined); return }
  const groupOf = (p: string) => stage.parts.get(p)?.group
  const related = aux.links.map((link, i) => ({ link, i })).filter(({ link }) => link.from === id || link.to === id || groupOf(link.from) === group || groupOf(link.to) === group)
  const kept = new Set([id, ...(aux.floor ? [aux.floor] : [])])
  if (aux.links.some(link => groupOf(link.from) === group)) for (const p of stage.parts.values()) if (p.group === group) kept.add(p.id) // an auxiliary: all its items
  for (const { link } of related) {
    kept.add(link.to)
    for (const p of stage.parts.values()) if (p.group === groupOf(link.from)) kept.add(p.id)
  }
  stage.setEmphasis(kept)
  links.value.highlight(new Set(related.map(r => r.i)))
}
/** The area a part belongs to, if any. */
function ownerOf(id: string | null | undefined) {
  const group = id ? view.stage()?.parts.get(id)?.group : undefined
  return group === undefined ? undefined : props.content.areas.find(a => a.test(group))?.id
}
/** A click or a pick from outside: the part tinted, its area chosen (solid, the rest faded) as the list does. */
function choose(id: string | undefined) {
  const stage = view.stage()
  if (!stage) return
  if (!id) { picking.close(); return }
  picking.pick(id)
  if (inAux.value && stage.parts.has(id)) return // the auxiliaries' focus keeps everything it shows
  const owner = ownerOf(id)
  if (owner) area.value = owner
}
/** The section on the stage: whole, opened as built (the plant's own model) or cut by the plane at the offset. */
function section(stage = view.stage()) {
  stage?.setPartial?.(cut.value === 'partial')
  stage?.setSection(cut.value === 'plane' ? props.content.across : undefined, offset.value)
}
function setCut(next: MachineCut) { cut.value = next; offset.value = props.content.offset; section() }
watch(offset, () => { if (cut.value === 'plane') section() })
watch(xray, on => view.stage()?.setXray(on))
// Another area (or the whole machine) closes a pick outside it.
watch(area, id => { emit('area', id); if (picked.value && id !== AUX && ownerOf(picked.value) !== id) picking.close(); showArea() })
onBeforeUnmount(() => links.value?.dispose())
watch(() => props.focus, id => { area.value = id ?? 'all' })

// The chosen sensor's reading on the model, where the plant places it.
function placeTag() {
  const el = tagEl.value, at = props.selected ? view.stage()?.anchor?.(props.selected) : undefined
  if (!el) return
  const point = at && view.project(at)
  el.style.visibility = point ? 'visible' : 'hidden'
  if (point) { el.style.left = `${point[0]}%`; el.style.top = `${point[1]}%` }
}
const tag = computed(() => (props.selected ? sensor(props.selected) : undefined))

function keys(e: KeyboardEvent) {
  const controls = view.controls()
  if (e.target !== e.currentTarget || !controls || !['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', '+', '-', 'Home', 'Escape'].includes(e.key)) return
  e.preventDefault()
  if (e.key === 'Home') { reset(); return }
  if (e.key === 'Escape') { if (picked.value) picking.close(); else area.value = 'all'; return } // the pick first, then the focus
  const camera = view.camera, delta = camera.position.clone().sub(controls.target)
  if (e.key === '+' || e.key === '-') delta.setLength(Math.max(controls.minDistance, Math.min(controls.maxDistance, delta.length() * (e.key === '+' ? .86 : 1.16))))
  else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') delta.applyAxisAngle(new Vector3(0, 1, 0), e.key === 'ArrowLeft' ? -.15 : .15)
  else delta.applyAxisAngle(new Vector3().crossVectors(delta, camera.up).normalize(), e.key === 'ArrowUp' ? .12 : -.12)
  camera.position.copy(controls.target).add(delta); controls.update(); view.wake()
}
</script>
<template>
  <div class="twin-machine" :data-ready="ready" :data-focus="area" :data-cut="cut" role="region" tabindex="0"
    :aria-label="t(content.label)" @keydown="keys" @contextmenu.prevent>
    <div ref="host" class="twin-machine-stage"/>
    <p v-if="!ready" class="twin-machine-loading" role="status">{{ t(content.loading) }}</p>
    <MachineTools :focus="area" :focuses="areaList" :whole="t(content.whole)" :cut="cut"
      :open-title="t(content.openTitle)" :closed-title="t(content.closedTitle)" :partial-title="content.partial && t(content.partial)"
      :offset="offset" :reach="reach" :xray="xray" @focus="area=$event" @cut="setCut" @offset="offset=$event" @xray="xray=$event"/>
    <span v-if="tag" v-show="showTags" ref="tagEl" class="twin-machine-tag"><code>{{ tag.tag }}</code><b>{{ number(values[selected!] ?? null, tag.digits) }} {{ tag.unit }}</b></span>
    <MachinePick v-if="pickedPart" :name="picking.name.value" :group="picking.group.value" :info="picking.info.value" :readings="picking.readings.value"
      :tools="false" @close="picking.close">
      <button v-if="open?.(pickedPart)" class="twin-part-action" type="button" @click="emit('open', pickedPart)"><Boxes :size="14"/>{{ t('Bileşenlerde aç') }}</button>
    </MachinePick>
    <div v-if="inAux && legend.length" class="twin-machine-legend">
      <span v-for="m in legend" :key="m.id"><i :style="{ background: m.colour }"/>{{ m.name }}</span>
      <small>{{ t(aux!.note) }}</small>
    </div>
    <button class="twin-machine-reset" type="button" :title="t('Kamerayı sıfırla')" :aria-label="t('Kamerayı sıfırla')" @click="reset"><RotateCcw :size="16"/></button>
    <small class="twin-machine-hint">{{ t('Sağ tık sürükle: döndür · sol: kaydır · tekerlek: yakınlaş · tıkla: parça seç') }}</small>
  </div>
</template>
