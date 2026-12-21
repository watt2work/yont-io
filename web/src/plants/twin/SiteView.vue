<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { MathUtils, Vector3 } from 'three'
import { RotateCcw } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import TwinShotSelect from './TwinShotSelect.vue'
import type { SiteContent, SiteStage } from './site'
import { type TwinValues, useTwinView } from './view'
import './twin.css'

/**
 * The site view of every plant (HES waterway course and exterior, RES ridge, and any plant's site after them):
 * the plant's scene seen from its viewpoints, turned as in Atlas (left-drag pans, right-drag orbits, the wheel
 * zooms), the eye kept above the ground, a click on the model going to the viewpoint it belongs to, and the
 * chosen channels tagged on the model. Only `content` differs between plants (twin/site.ts).
 */
const props = withDefaults(defineProps<{ content: SiteContent; values: TwinValues; motion?: boolean
  /** The viewpoint to show (its changes move the eye); without it the view opens at the first. */
  shot?: string
  /** No viewpoint list and no hint (a part panel, or a plant that places its own list). */
  compact?: boolean
  selected?: string; tags?: Readonly<Record<string, string>>; showTags?: boolean }>(), { motion: true, selected: '', showTags: true })
const emit = defineEmits<{ shot: [id: string]; select: [channel: string]; project: [points: Record<string, [number, number]>]; failure: [] }>()

const host = ref<HTMLDivElement>(), current = ref(props.shot ?? props.content.shots[0]?.id ?? '')
let reported = ''
const view = useTwinView<SiteStage>(host, {
  load: (renderer, repaint, signal) => props.content.load(renderer, repaint, signal),
  values: () => props.values, motion: () => props.motion, failure: () => emit('failure'),
  start, tick, frame, resized,
  pick: id => { const shot = id && props.content.shotOf?.(id); if (shot) go(shot, true) },
  camera: props.content.camera, transparent: props.content.transparent, shadows: props.content.shadows, power: props.content.power,
  shadowEvery: props.content.shadowEvery ?? Infinity, // a site without its own interval keeps its shadows still
})
const ready = view.ready

function start(stage: SiteStage) {
  const controls = view.controls(), limits = props.content.limits(stage)
  if (controls) {
    controls.minDistance = limits.minDistance; controls.maxDistance = limits.maxDistance
    if (limits.maxPolar !== undefined) controls.maxPolarAngle = limits.maxPolar
    if (limits.cursor) controls.cursor.set(...limits.cursor)
    if (limits.radius !== undefined) controls.maxTargetRadius = limits.radius
    controls.screenSpacePanning = limits.pan === 'screen'
  }
  go(current.value)
}
/** Puts the eye at a viewpoint; `chosen` (by the list or a click) also chooses the channel it is about. */
function go(id: string, chosen = false) {
  const stage = view.stage(), at = stage?.shot(id, view.camera.aspect)
  current.value = id
  if (!at) return
  view.place(new Vector3(...at.camera), new Vector3(...at.target))
  emit('shot', id)
  const channel = chosen ? props.content.channelOf?.(id) : undefined
  if (channel) emit('select', channel)
}
function resized() { if (props.content.wide?.includes(current.value)) go(current.value) }
watch(() => props.shot, id => { if (id && id !== current.value) go(id, true) })

// Before each frame: never under the ground, the near plane out with the view distance.
function tick(_dt: number, stage: SiteStage) {
  const camera = view.camera, controls = view.controls()
  const height = stage.ground?.(camera.position.x, camera.position.z)
  if (height !== undefined && camera.position.y < height + 2.5) camera.position.y = height + 2.5
  const near = props.content.near
  if (near && controls) {
    const clearance = height === undefined ? Infinity : camera.position.y - height
    const next = MathUtils.clamp(Math.min(camera.position.distanceTo(controls.target) / near.per, clearance * .5), near.min, near.max)
    if (Math.abs(next - camera.near) > camera.near * .1) { camera.near = next; camera.updateProjectionMatrix() }
  }
}

// The tags: the content's channels at this viewpoint, placed where their points fall, none overlapping.
const tagged = computed(() => (props.showTags && props.content.tags ? props.content.tags(current.value, props.selected) : []))
const tagEls = new Map<string, HTMLElement>()
const sensor = (id: string) => props.content.sensor?.(id)
function frame() {
  const stage = view.stage(), el = host.value
  if (!stage || !el) return
  const placed: { x: number; y: number; w: number; h: number }[] = []
  for (const id of tagged.value) {
    const tag = tagEls.get(id), at = stage.anchor?.(id), point = at && view.project(at)
    if (!tag) continue
    const w = tag.offsetWidth, h = tag.offsetHeight
    const x = point ? Math.max(3, Math.min(el.clientWidth - w - 3, point[0] / 100 * el.clientWidth - w / 2)) : 0
    const y = point ? point[1] / 100 * el.clientHeight - h - 9 : 0
    const fits = !!point && y >= 0 && y + h < el.clientHeight - 10 && !placed.some(r => x < r.x + r.w + 4 && x + w + 4 > r.x && y < r.y + r.h + 4 && y + h + 4 > r.y)
    tag.style.visibility = fits ? 'visible' : 'hidden'
    if (fits) { tag.style.transform = `translate(${x}px,${y}px)`; placed.push({ x, y, w, h }) }
  }
  if (!props.content.points) return
  const out: Record<string, [number, number]> = {}
  for (const id of props.content.points) { const at = stage.anchor?.(id), point = at && view.project(at); if (point) out[id] = point }
  const next = JSON.stringify(out)
  if (next !== reported) { reported = next; emit('project', out) }
}
watch(() => [props.selected, props.showTags], () => view.wake())

function keys(e: KeyboardEvent) {
  const controls = view.controls()
  if (e.target !== e.currentTarget || !controls || !['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', '+', '-', 'Home'].includes(e.key)) return
  e.preventDefault()
  if (e.key === 'Home') { go(current.value); return }
  const camera = view.camera, delta = camera.position.clone().sub(controls.target)
  if (e.key === '+' || e.key === '-') delta.setLength(Math.max(controls.minDistance, Math.min(controls.maxDistance, delta.length() * (e.key === '+' ? .86 : 1.16))))
  else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') delta.applyAxisAngle(new Vector3(0, 1, 0), e.key === 'ArrowLeft' ? -.15 : .15)
  else delta.applyAxisAngle(new Vector3().crossVectors(delta, camera.up).normalize(), e.key === 'ArrowUp' ? .12 : -.12)
  camera.position.copy(controls.target).add(delta); controls.update(); view.wake()
}
const shotList = computed(() => props.content.shots.map(s => ({ id: s.id, name: t(s.name) })))
const groupList = computed(() => props.content.groups?.map(g => ({ label: t(g.label), options: g.options.map(s => ({ id: s.id, name: t(s.name) })) })))
</script>
<template>
  <div class="twin-site" :data-ready="ready" :data-shot="current" role="region" tabindex="0" :aria-label="t(content.label)" :style="{ background: content.background }"
    @keydown="keys" @contextmenu.prevent>
    <div ref="host" class="twin-site-stage"/>
    <p v-if="!ready" class="twin-site-loading" role="status">{{ t(content.loading) }}</p>
    <TwinShotSelect v-if="!compact" :value="current" :label="t(content.select)" :options="shotList" :groups="groupList" @choose="go($event, true)"/>
    <button v-for="id in tagged" :key="id" :ref="el => el ? tagEls.set(id, el as HTMLElement) : tagEls.delete(id)" type="button" class="twin-site-tag"
      :data-sensor="id" :aria-pressed="id === selected" :aria-label="(tags?.[id] ?? sensor(id)?.tag ?? id) + ' · ' + t(sensor(id)?.tr ?? id)" @click="emit('select', id)">
      <code>{{ tags?.[id] ?? sensor(id)?.tag }}</code><b>{{ number(values[id] ?? null, sensor(id)?.digits ?? 1) }} {{ sensor(id)?.unit }}</b>
    </button>
    <button class="twin-site-reset" type="button" :title="t('Kamerayı sıfırla')" :aria-label="t('Kamerayı sıfırla')" @click="go(current)"><RotateCcw :size="16"/></button>
    <small v-if="!compact && content.hint" class="twin-site-hint">{{ t(content.hint) }}</small>
  </div>
</template>
