<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { Activity, ChevronLeft, ChevronRight, Compass, Eye, Focus, Footprints, Glasses, Maximize2, Minimize2, Moon, Pause, Play, ScanEye, Scissors, Sun, Sunrise, Sunset, Tag, X } from 'lucide-vue-next'
import { MOUSE, PCFShadowMap, PerspectiveCamera, Raycaster, Vector2, Vector3, WebGLRenderer, type Scene } from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { CSS2DObject, CSS2DRenderer } from 'three/addons/renderers/CSS2DRenderer.js'
import { number } from '../../api'
import { t } from '../../i18n'
import { localSun, solarDay, sunAt } from '../../atlas/solar'
import { frameBudget } from '../twin/frameBudget'
import { nightLight } from './night'
import '../../atlas/atlas.css'
import { tourOpen } from './state'
import type { TourControl, TourPlant, TourStage, TourStart, TourTag, TourView, TourWay, Values, Walker } from './types'

// Whole-plant inspection, one shell for every modelled plant: its scenes with viewpoints, live tags and a walk
// mode, the inspection tools where there is machinery to pick, the ways between scenes (a tower lift, say) and
// the Atlas time bar. Controls as in Atlas: left-drag pans, right-drag orbits, the wheel zooms; V walks (WASD,
// Shift, C, mouse); F takes the way one stands at. A click (no drag) on machinery picks a part.
// load fetches the plant's definition (with its models' code) only when the tour opens.
const props = withDefaults(defineProps<{ load: () => Promise<TourPlant>; values: Values; motion?: boolean; simulated?: boolean; start?: TourStart }>(), { motion: true })
const plant = shallowRef<TourPlant>()
const emit = defineEmits<{ close: []; inspect: [channel: string] }>()
const root = ref<HTMLDivElement>(), host = ref<HTMLDivElement>()
const scene = ref(''), view = ref(''), labels = ref(true), walking = ref(false)
const full = ref(false), ready = ref(false), loading = ref(false), failed = ref(false), selected = ref<TourTag>()
// Inspection: section mode and plane position, x-ray, the picked part, isolation, explode.
const section = ref('none'), offset = ref(0), xray = ref(false)
const part = ref<string>(), alone = ref(false), locked = ref(false)
// A way between scenes: offered when one stands at its start, and the ride itself.
const near = ref<TourWay>(), riding = ref<TourWay>()
const views = shallowRef<TourView[]>([]), inspection = shallowRef<TourStage['inspection']>()
const definition = computed(() => plant.value?.scenes.find(s => s.id === scene.value))
const card = computed(() => part.value && inspection.value ? inspection.value.card(part.value) : undefined)
const range = computed(() => inspection.value?.range(section.value))
const camera = new PerspectiveCamera(40, 1, .5, 7000)
type Labelled = { stage: TourStage; labels: { tag: TourTag; object: CSS2DObject; value: HTMLElement }[]; night?: ReturnType<typeof nightLight> }
const stages = new Map<string, Labelled>()
let renderer: WebGLRenderer | undefined, controls: OrbitControls | undefined, labelRenderer: CSS2DRenderer | undefined
let flight: { from: [Vector3, Vector3]; to: [Vector3, Vector3]; t: number } | undefined
let resize: ResizeObserver | undefined, previous = 0
const abort = new AbortController()
const reduced = matchMedia('(prefers-reduced-motion: reduce)')
const current = () => stages.get(scene.value)?.stage
const sensor = (channel: string) => plant.value!.sensor(channel)
/** The inspection tools of every built scene (a plant has them in one scene; its state outlives scene changes). */
const inspections = () => [...stages.values()].flatMap(({ stage }) => stage.inspection ? [stage.inspection] : [])

// ---------- time of day (the Atlas time bar) ----------
// Atlas places the plant at its fleet pin; the same point gives the same sunrise, sunset and sun.
const filters = [{ id: 'normal', label: 'Normal görüş', icon: Sun }, { id: 'night', label: 'Gece görüşü', icon: Moon }, { id: 'shades', label: 'Güneş gözlüğü', icon: Glasses }]
const clock = ref(Date.now()), past = ref<number | null>(null), playing = ref(false), editing = ref<string | null>(null), filter = ref('normal')
const at = computed(() => past.value ?? clock.value)
const minute = computed(() => Math.floor(at.value / 60000) * 60000)
const point = computed(() => plant.value?.point ?? [0, 0] as [number, number])
const daylight = computed(() => solarDay(minute.value, point.value))
const sunNow = computed(() => localSun(sunAt(minute.value), point.value))
const inputStamp = (ms: number) => new Date(ms).toISOString().slice(0, 19)
const utcMinute = (ms: number) => new Date(Math.round(ms / 60000) * 60000).toISOString().slice(11, 16)
function travel(ms: number | null) {
  if (ms !== null && !Number.isFinite(ms)) return
  clock.value = Date.now()
  if (ms === null || ms >= clock.value) { playing.value = false; ms = null }
  past.value = ms
}
function changeTime(e: Event) {
  const input = e.target as HTMLInputElement
  if (input.value && input.validity.valid) { editing.value = input.value; playing.value = false; travel(Date.parse(input.value + 'Z')) }
}
function skip(direction: number) { playing.value = false; travel(at.value + direction * 900000) }
/** Sun, sky and fill of every built scene from the chosen time; the shadows are redrawn only when the sun moves. */
function lighten() {
  for (const { stage, night } of stages.values()) { stage.daylight(sunNow.value); night?.set(sunNow.value) }
  if (renderer) renderer.shadowMap.needsUpdate = true
}
watch(sunNow, lighten)
let ticker = 0

// ---------- scenes, viewpoints, tags ----------
function signed(v: number) { return `${v > .05 ? '+' : v < -.05 ? '−' : ''}${number(Math.abs(v), 1)}` }
function format(channel: string) {
  const s = sensor(channel)
  return `${t(s.tr)} ${number(props.values[channel] ?? null, s.digits)} ${s.unit}`
}
function makeTags(tags: TourTag[], into: Scene) {
  return tags.map(tag => {
    const element = document.createElement('button')
    element.type = 'button'; element.className = 'tour-tag'
    const name = document.createElement('b'); name.textContent = t(tag.name)
    const value = document.createElement('span')
    element.append(name, value)
    element.addEventListener('pointerdown', e => e.stopPropagation())
    element.addEventListener('click', () => { selected.value = tag })
    const object = new CSS2DObject(element); object.position.set(...tag.at); into.add(object)
    return { tag, object, value }
  })
}
function refreshTags() {
  for (const { stage, labels } of stages.values()) {
    const deep = !!stage.inspection?.deep()
    for (const label of labels) {
      label.value.textContent = label.tag.channels.map(format).join('\n')
      label.object.element.classList.toggle('active', selected.value?.id === label.tag.id)
      label.object.visible = !alone.value && (!label.tag.below || deep)
    }
  }
}
async function build(id: string) {
  const made = plant.value?.scenes.find(s => s.id === id)
  if (!renderer || !made || stages.has(id)) return
  const repaint = () => { if (renderer) renderer.shadowMap.needsUpdate = true }
  loading.value = true
  try {
    const stage = await made.build(renderer, repaint, abort.signal)
    if (abort.signal.aborted) { stage.dispose(); return }
    // Outdoors the shared night light (night.ts) keeps the scene readable after dark.
    const night = made.inside ? undefined : nightLight()
    if (night) stage.scene.add(night.group)
    stages.set(id, { stage, labels: makeTags(stage.tags, stage.scene), night })
    if (section.value !== 'none') stage.inspection?.setSection(section.value, offset.value)
    if (xray.value) stage.inspection?.setXray(true)
  } catch (error) {
    if ((error as Error).name !== 'AbortError') failed.value = true
  } finally { loading.value = false }
  lighten(); refreshTags()
}
function limits() {
  const d = definition.value, stage = current()
  if (!controls || !d || !stage) return
  const l = d.limits
  camera.near = l.near; camera.far = l.far; camera.updateProjectionMatrix()
  controls.minDistance = l.minDistance; controls.maxDistance = l.maxDistance
  controls.maxPolarAngle = Math.PI * l.maxPolar
  controls.maxTargetRadius = l.maxTargetRadius ?? Infinity
  controls.cursor.set(...(l.cursor ?? stage.views[0]?.target ?? [0, 0, 0]))
}
async function choose(next: string, viewId?: string) {
  if (walking.value) leaveWalk()
  scene.value = next; selected.value = undefined; part.value = undefined
  for (const { labels } of stages.values()) for (const label of labels) label.object.element.style.display = 'none' // the label layer keeps stale elements of the other scene
  await build(next)
  const stage = current()
  if (scene.value !== next || !stage) return
  views.value = stage.views; inspection.value = stage.inspection
  limits(); repace()
  const v = stage.views.find(x => x.id === viewId) ?? stage.views[0]
  if (v) go(v, true)
}
/**
 * A scene chosen from the bar opens on foot where one comes in: its entry, else where a way into it arrives (the
 * tower door), else, indoors, where its first view stands; the machine rooms are too tight to look round by
 * orbiting. An outdoor scene with no way in opens on its first view from above, as before.
 */
async function enter(next: string) {
  await choose(next)
  const stage = current(), made = plant.value?.scenes.find(s => s.id === next)
  if (scene.value !== next || !stage || !made) return
  const end = made.entry ? { spot: new Vector3(...made.entry.spot), yaw: made.entry.yaw } : plant.value?.ways?.find(w => w.to === next)?.arrive(stage)
  if (end) walkFrom(end.spot, end.yaw)
  else if (made.inside) enterWalk()
}
/** Opened at a tag (a Plants card's "Salonda yerinde gör"): its scene, from the tag's own viewpoint, its card open. */
async function openAt(start: TourStart) {
  await choose(start.scene)
  const tag = current()?.tags.find(x => x.id === start.tag)
  if (scene.value !== start.scene || !tag) return
  if (tag.view) { go({ id: '', name: tag.name, ...tag.view }, true); view.value = '' }
  selected.value = tag
}
function go(v: TourView, jump = false) {
  const stage = current()
  if (!controls || !renderer || !stage) return
  view.value = v.id; repace()
  if (stage.inspection) { // a view that opens a section closes it again when one moves on
    const cuts = new Set(stage.views.map(x => x.cut).filter(Boolean))
    if (v.cut) section.value = v.cut
    else if (cuts.has(section.value)) section.value = 'none'
  }
  stage.showView?.(v.id)
  renderer.shadowMap.needsUpdate = true
  if (walking.value) { // walking: step to the viewpoint where one can stand there (gallery, control room…), else fly
    const spot = walker?.find?.(v.camera[0], v.camera[2], v.camera[1] - EYE)
    if (spot) { stand(spot, new Vector3(...v.target)); return }
    leaveWalk()
  }
  const to: [Vector3, Vector3] = [new Vector3(...v.camera), new Vector3(...v.target)]
  if (jump || reduced.matches) { camera.position.copy(to[0]); controls.target.copy(to[1]); controls.update(); flight = undefined; return }
  flight = { from: [camera.position.clone(), controls.target.clone()], to, t: 0 }
}
// ---------- viewpoint bar ----------
// The viewpoints stay on one line beside the scenes: what does not fit scrolls sideways (wheel, arrows, the
// chosen one brought into view), the cut-off edge faded, instead of the bar growing a second row over the view.
const viewsBar = ref<HTMLElement>(), overflow = ref({ left: false, right: false })
function measureViews() {
  const el = viewsBar.value
  if (!el) return
  const left = el.scrollLeft > 2, right = el.scrollLeft + el.clientWidth < el.scrollWidth - 2
  if (left !== overflow.value.left || right !== overflow.value.right) overflow.value = { left, right }
}
function slide(direction: number) { viewsBar.value?.scrollBy({ left: direction * viewsBar.value.clientWidth * .7, behavior: reduced.matches ? 'auto' : 'smooth' }) }
function wheelViews(e: WheelEvent) {
  const el = viewsBar.value
  if (!el || el.scrollWidth <= el.clientWidth || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return
  e.preventDefault(); el.scrollLeft += e.deltaY
}
watch([views, view], async () => {
  await nextTick()
  viewsBar.value?.querySelector('[aria-pressed=true]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  measureViews()
})
/** Puts the walker on a spot looking toward a point (the look kept within a comfortable tilt). */
function stand(spot: Vector3, toward: Vector3) {
  feet = spot; velocity.set(0, 0, 0); eyeY = spot.y; dip = 0
  const d = toward.clone().sub(new Vector3(spot.x, spot.y + EYE, spot.z))
  yaw = Math.atan2(-d.x, -d.z); pitch = Math.max(-.55, Math.min(.35, Math.atan2(d.y, Math.hypot(d.x, d.z))))
}

// ---------- walk mode ----------
const keys = new Set<string>()
let feet = new Vector3(), yaw = 0, pitch = 0, walker: Walker | undefined, armed = false
// The body: velocity gathered and lost as legs can, a gait whose steps bob, sway and roll the eyes, eyes that
// follow the floor up a step or down a drop with a settle, knees that crouch (C), and a low roof that bends the head.
const EYE = 1.7, CROUCH = 1.15, STRIDE = .72, BOB = .022, SWAY = .005, ROLL = .0012, ACCEL = 4.5, BRAKE = 9
const velocity = new Vector3()
let phase = 0, gait = 0, eyeY = 0, height = EYE, dip = 0, crouched = false
function enterWalk() {
  const stage = current(), d = definition.value
  if (!controls || !renderer || !stage || !d) return
  const look = controls.target.clone().sub(camera.position)
  // Outdoors one lands under the point looked at; indoors under the eye.
  const from = d.inside ? camera.position.clone().setY(camera.position.y - 1.6) : controls.target.clone()
  walkFrom(from, Math.atan2(-look.x, -look.z))
}
/** Starts walking on the floor at (or under) a spot, the eyes heading along yaw. */
function walkFrom(spot: Vector3, heading: number) {
  const stage = current()
  if (!controls || !renderer || !stage) return
  flight = undefined
  walker = stage.walker()
  feet = walker.find?.(spot.x, spot.z, spot.y) ?? walker.start(spot.x, spot.z, spot.y)
  yaw = heading; pitch = 0; armed = false
  velocity.set(0, 0, 0); phase = gait = dip = 0; crouched = false; height = EYE; eyeY = feet.y
  walking.value = true; controls.enabled = false
  Promise.resolve(renderer.domElement.requestPointerLock?.()).catch(() => undefined) // refused without a user gesture: a drag looks instead
}
function leaveWalk() {
  if (!controls) return
  walking.value = false; controls.enabled = true; keys.clear(); pressed.value = []
  if (document.pointerLockElement) document.exitPointerLock()
  const ahead = new Vector3(-Math.sin(yaw), 0, -Math.cos(yaw)).multiplyScalar(definition.value?.inside ? Math.max(2, controls.minDistance * 4) : 30)
  controls.target.copy(camera.position).add(ahead); controls.update()
}
/** The way whose start one stands at; a way is offered only after one has stepped away from where one arrived. */
function reach() {
  const stage = current()
  let found: TourWay | undefined, best = Infinity
  if (walking.value && stage) for (const way of plant.value?.ways ?? []) {
    if (way.from !== scene.value) continue
    const s = way.start(stage)
    if (!s) continue
    const d = Math.hypot(feet.x - s.x, feet.z - s.z) + Math.max(0, Math.abs(feet.y - s.y) - .5) * 4
    if (d < best) { best = d; found = way }
  }
  if (best > 2.2) armed = true
  const at = armed && best < 1.4 ? found : undefined
  if (near.value !== at) near.value = at
}
/** Takes a way: a short card while the other scene is made ready, then on foot at its other end. */
async function ride(way: TourWay) {
  if (riding.value || !renderer) return
  riding.value = way; selected.value = undefined; near.value = undefined
  await Promise.all([build(way.to), new Promise(r => setTimeout(r, reduced.matches ? 0 : way.seconds * 1000))])
  await choose(way.to, way.view)
  const stage = current(), end = stage && way.arrive(stage)
  if (end) walkFrom(end.spot, end.yaw)
  riding.value = undefined
}
function look(dx: number, dy: number) {
  yaw -= dx * .0024; pitch = Math.max(-1.3, Math.min(1.3, pitch - dy * .0024))
}
let dragging = false, press: { button: number; moved: number } | undefined
const ray = new Raycaster(), pointer = new Vector2()
function onPointerDown(e: PointerEvent) {
  flight = undefined; press = { button: e.button, moved: 0 }
  if (walking.value && !document.pointerLockElement) dragging = e.button === 0
}
function onPointerMove(e: PointerEvent) {
  if (press) press.moved += Math.abs(e.movementX) + Math.abs(e.movementY)
  if (walking.value && (document.pointerLockElement || dragging)) look(e.movementX, e.movementY)
}
function onPointerUp(e: PointerEvent) {
  dragging = false
  const p = press; press = undefined
  if (p?.button === 0 && p.moved < 6) pick(e) // a click, not a pan or a look
}
/** Picks the part under the pointer (the screen centre while the pointer is locked in walk mode). */
function pick(e: PointerEvent) {
  if (!inspection.value || !renderer) return
  const rect = renderer.domElement.getBoundingClientRect()
  if (document.pointerLockElement) pointer.set(0, 0)
  else pointer.set((e.clientX - rect.left) / rect.width * 2 - 1, 1 - (e.clientY - rect.top) / rect.height * 2)
  ray.setFromCamera(pointer, camera)
  const found = inspection.value.pick(ray)
  if (found) { selected.value = undefined; part.value = found }
}
/** Flies to frame a part, keeping the current viewing direction. */
function frame(id: string) {
  const box = inspection.value?.bounds(id)
  if (!box || box.isEmpty() || !controls) return
  if (walking.value) leaveWalk()
  const centre = box.getCenter(new Vector3()), size = box.getSize(new Vector3()).length()
  const along = camera.position.clone().sub(controls.target)
  if (along.lengthSq() < 1e-4) along.set(.6, .35, -.7)
  const to: [Vector3, Vector3] = [centre.clone().addScaledVector(along.normalize(), Math.max(controls.minDistance * 2, 1.2, size * 1.25)), centre]
  view.value = ''
  if (reduced.matches) { camera.position.copy(to[0]); controls.target.copy(to[1]); controls.update(); flight = undefined; return }
  flight = { from: [camera.position.clone(), controls.target.clone()], to, t: 0 }
}
function onKey(e: KeyboardEvent) {
  if ((e.target as HTMLElement)?.closest?.('input,select,textarea')) return
  const down = e.type === 'keydown'
  if (down && e.key === 'Escape') {
    if (walking.value) leaveWalk()
    else if (part.value) part.value = undefined
    else if (selected.value) selected.value = undefined
    else if (!document.fullscreenElement) emit('close')
    return
  }
  if (down && (e.key === 'v' || e.key === 'V')) { walking.value ? leaveWalk() : enterWalk(); return }
  if (down && e.code === 'KeyF' && near.value && !e.repeat) { void ride(near.value); return }
  const k = e.code
  if (down && walking.value && k === 'KeyC' && !e.repeat) { crouched = !crouched; return }
  if (['KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyE', 'KeyX', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'ShiftLeft', 'ShiftRight'].includes(k)) {
    e.preventDefault(); if (down) keys.add(k); else keys.delete(k)
    pressed.value = [...keys].filter(c => c.startsWith('Key')).map(c => c.slice(3).toLowerCase())
  }
}
const pressed = ref<string[]>([])
/** Outside the walk the keys move the camera as in Atlas: WASD across, E up, X down, Shift faster. */
function fly(dt: number) {
  if (!controls) return
  const fwd = (keys.has('KeyW') || keys.has('ArrowUp') ? 1 : 0) - (keys.has('KeyS') || keys.has('ArrowDown') ? 1 : 0)
  const side = (keys.has('KeyD') || keys.has('ArrowRight') ? 1 : 0) - (keys.has('KeyA') || keys.has('ArrowLeft') ? 1 : 0)
  const lift = (keys.has('KeyE') ? 1 : 0) - (keys.has('KeyX') ? 1 : 0)
  if (!fwd && !side && !lift) return
  flight = undefined
  const inside = !!definition.value?.inside, reach = camera.position.distanceTo(controls.target)
  const speed = (inside ? Math.max(1, controls.minDistance * 2, reach * .6) : Math.max(30, reach * .7)) * (keys.has('ShiftLeft') || keys.has('ShiftRight') ? 3 : 1) * dt
  const f = controls.target.clone().sub(camera.position).setY(0)
  if (f.lengthSq() < 1e-6) f.set(0, 0, -1)
  f.normalize()
  const step = new Vector3(-f.z, 0, f.x).multiplyScalar(side).addScaledVector(f, fwd)
  if (step.lengthSq() > 0) step.setLength(speed)
  step.y = lift * speed
  camera.position.add(step); controls.target.add(step)
}
function walk(dt: number) {
  const d = definition.value
  if (!walker || !d) return
  dt = Math.min(dt, .05)
  const fwd = (keys.has('KeyW') || keys.has('ArrowUp') ? 1 : 0) - (keys.has('KeyS') || keys.has('ArrowDown') ? 1 : 0)
  const side = (keys.has('KeyD') || keys.has('ArrowRight') ? 1 : 0) - (keys.has('KeyA') || keys.has('ArrowLeft') ? 1 : 0)
  const hurry = keys.has('ShiftLeft') || keys.has('ShiftRight')
  // Outdoors a site is a kilometre or more across: a brisk walk, and a fast run with Shift.
  const [WALK, HURRY] = d.pace, pace = crouched ? .6 : hurry ? HURRY : WALK
  const f = new Vector3(-Math.sin(yaw), 0, -Math.cos(yaw)), r = new Vector3(-f.z, 0, f.x)
  const wish = f.multiplyScalar(fwd).add(r.multiplyScalar(side))
  if (wish.lengthSq() > 0) wish.normalize().multiplyScalar(pace)
  const change = wish.clone().sub(velocity)
  const most = (wish.lengthSq() >= velocity.lengthSq() ? ACCEL * (d.inside ? 1.3 : 3) : BRAKE * (d.inside ? 1 : 2)) * dt
  if (change.length() > most) change.setLength(most)
  velocity.add(change)
  let moved = 0
  if (velocity.lengthSq() > 1e-8) {
    const before = feet, next = walker.move(feet, velocity.x * dt, velocity.z * dt)
    const dx = next.x - before.x, dz = next.z - before.z
    moved = Math.hypot(dx, dz)
    velocity.set(dx / dt, 0, dz / dt) // what a wall took is gone: the walk slides on
    const drop = before.y - next.y
    if (drop > .25) dip = Math.min(.14, dip + drop * .06) // the knees take a drop
    feet = next
  }
  // Gait: a step every stride (longer when hurrying); the motion fades in and out with speed.
  const speed = moved / dt
  phase += moved / (STRIDE * (1 + 1.2 * Math.max(0, speed - WALK) / (HURRY - WALK))) * Math.PI
  gait += (Math.min(speed / WALK, 1.15) - gait) * (1 - Math.exp(-dt / .2)) // running does not swing the eyes harder
  eyeY += (feet.y - eyeY) * (1 - Math.exp(-dt / .09))
  if (Math.abs(feet.y - eyeY) > 1.5) eyeY = feet.y
  height += (Math.min(crouched ? CROUCH : EYE, walker.headroom?.(feet) ?? Infinity) - height) * (1 - Math.exp(-dt / .18))
  dip *= Math.exp(-dt / .12)
  const bob = BOB * gait * (Math.cos(2 * phase) - 1) / 2, sway = SWAY * gait * Math.sin(phase)
  const right = new Vector3(Math.cos(yaw), 0, -Math.sin(yaw))
  camera.position.set(feet.x, eyeY + height + bob - dip, feet.z).addScaledVector(right, sway)
  camera.rotation.set(pitch, yaw, -ROLL * gait * Math.sin(phase), 'YXZ')
}

// ---------- frame ----------
// The tour is bound by pixels (a full-screen canvas of textured, shadowed steel and concrete), not by draw
// calls. While the eye moves (walking, flying, a flight, a drag settling) the shared frame budget
// (twin/frameBudget.ts, as at every plant view) lowers the resolution with the frame time, as far as half a CSS
// pixel; once the eye rests the tour is drawn at the screen's own ratio (up to 2) again. Half is for integrated
// graphics in the machine rooms: there the walls, housings and machines fill the screen with lit metal, and at
// 0.75 an Intel UHD drew the RES nacelle at 7 frames a second. Resting at the low ratio left a hi-DPI screen soft.
let budget: ReturnType<typeof frameBudget> | undefined, turning = 0
function pace(dt: number) {
  if (!budget) return
  turning -= dt
  if (walking.value || keys.size || flight || turning > 0) budget.moving(dt)
  else budget.resting()
}
/** A new scene or viewpoint: a ratio that proved too slow elsewhere may suit it. */
function repace() { budget?.reset() }
function draw(now: number) {
  const dt = Math.min(.1, Math.max(0, (now - previous) / 1000)); previous = now
  if (!document.hidden) pace(dt)
  const stage = current()
  if (!renderer || !controls || !stage || document.hidden) return
  if (walking.value) { walk(dt); reach() }
  else if (keys.size) { fly(dt); controls.update() }
  else if (flight) {
    flight.t = Math.min(1, flight.t + dt / 1.2)
    const e = flight.t * flight.t * (3 - 2 * flight.t)
    camera.position.lerpVectors(flight.from[0], flight.to[0], e); controls.target.lerpVectors(flight.from[1], flight.to[1], e)
    if (flight.t >= 1) flight = undefined
    controls.update()
  } else controls.update()
  if (!walking.value && near.value) near.value = undefined
  stage.frame(dt, { values: props.values, motion: props.motion, walking: walking.value, flying: !walking.value && keys.size > 0, reduced: reduced.matches, camera, target: controls.target })
  renderer.toneMapping = stage.toneMapping; renderer.toneMappingExposure = stage.exposure ?? .95
  renderer.render(stage.scene, camera)
  labelRenderer?.render(stage.scene, camera)
}
function fit() {
  const el = host.value
  if (!el || !renderer) return
  const width = el.clientWidth, height = el.clientHeight
  if (!width || !height) return
  renderer.setSize(width, height); labelRenderer?.setSize(width, height)
  camera.aspect = width / height; camera.updateProjectionMatrix()
}
function toggleFull() {
  if (document.fullscreenElement) document.exitFullscreen()
  else root.value?.requestFullscreen?.().catch(() => undefined)
}
function onFullscreen() { full.value = !!document.fullscreenElement }
function onLock() { locked.value = !!document.pointerLockElement; if (!locked.value && walking.value) leaveWalk() }
watch(() => props.values, refreshTags, { deep: true })
watch(selected, refreshTags)
watch(labels, on => labelRenderer?.domElement.classList.toggle('off', !on))
watch(range, r => { if (r) offset.value = Math.min(r[1], Math.max(r[0], offset.value)) })
watch([section, offset], ([mode, at]) => { for (const i of inspections()) i.setSection(mode, at); refreshTags() })
watch(xray, on => { for (const i of inspections()) i.setXray(on); refreshTags() })
watch(() => part.value ?? selected.value?.part, id => { for (const i of inspections()) i.setFocus(id) })
watch(part, (now, before) => { if (now !== before) alone.value = false })
watch(alone, on => {
  for (const i of inspections()) i.setIsolated(on ? part.value : undefined)
  if (on && part.value) frame(part.value)
  refreshTags()
})
const control: TourControl = { choose, enterWalk, walkFrom, stage: id => stages.get(id)?.stage }
onMounted(async () => {
  tourOpen.value = true
  root.value?.focus()
  try { plant.value = await props.load() } catch { failed.value = true; return }
  const el = host.value
  if (!el || abort.signal.aborted) return
  try {
    renderer = new WebGLRenderer({ antialias: true, stencil: true, powerPreference: 'high-performance', logarithmicDepthBuffer: !!plant.value.logarithmicDepth })
    budget = frameBudget(renderer, Math.min(devicePixelRatio, 2), .5)
    // Plain PCF: the soft variant cost the site view half its frame rate (the terrain fills the screen and every
    // pixel took its many shadow taps) for edges that look the same at this shadow-map resolution.
    renderer.shadowMap.enabled = true; renderer.shadowMap.type = PCFShadowMap; renderer.shadowMap.autoUpdate = false
    el.prepend(renderer.domElement)
    labelRenderer = new CSS2DRenderer(); labelRenderer.domElement.className = 'tour-labels'; el.append(labelRenderer.domElement)
    controls = new OrbitControls(camera, renderer.domElement)
    controls.addEventListener('change', () => { turning = .25 })
    controls.enableDamping = true; controls.dampingFactor = .12; controls.screenSpacePanning = false
    controls.mouseButtons = { LEFT: MOUSE.PAN, MIDDLE: MOUSE.DOLLY, RIGHT: MOUSE.ROTATE }
    renderer.domElement.addEventListener('pointerdown', onPointerDown)
    renderer.domElement.addEventListener('wheel', () => { flight = undefined }, { passive: true })
    renderer.domElement.addEventListener('webglcontextlost', e => { e.preventDefault(); failed.value = true })
    addEventListener('pointermove', onPointerMove); addEventListener('pointerup', onPointerUp)
    addEventListener('keydown', onKey); addEventListener('keyup', onKey)
    document.addEventListener('fullscreenchange', onFullscreen); document.addEventListener('pointerlockchange', onLock)
    resize = new ResizeObserver(() => { fit(); measureViews() }); resize.observe(el); fit()
    ticker = window.setInterval(() => {
      if (document.hidden) return
      clock.value = Date.now()
      if (playing.value && past.value !== null) travel(past.value + 60000)
    }, 1000)
    renderer.setAnimationLoop(draw)
    void Promise.resolve(props.start ? openAt(props.start) : plant.value.open(control)).then(() => { ready.value = true }, () => { failed.value = true })
  } catch { failed.value = true }
})
onBeforeUnmount(() => {
  tourOpen.value = false
  abort.abort()
  clearInterval(ticker)
  resize?.disconnect(); renderer?.setAnimationLoop(null); controls?.dispose()
  removeEventListener('pointermove', onPointerMove); removeEventListener('pointerup', onPointerUp)
  removeEventListener('keydown', onKey); removeEventListener('keyup', onKey)
  document.removeEventListener('fullscreenchange', onFullscreen); document.removeEventListener('pointerlockchange', onLock)
  if (document.pointerLockElement) document.exitPointerLock()
  if (document.fullscreenElement) document.exitFullscreen()
  for (const { stage } of stages.values()) stage.dispose()
  const canvas = renderer?.domElement
  renderer?.dispose(); renderer?.forceContextLoss(); canvas?.remove(); labelRenderer?.domElement.remove()
})
</script>
<template>
  <div ref="root" class="tour" tabindex="-1" role="dialog" aria-modal="true" :aria-label="t('Santral gezisi')" :data-scene="scene" :data-view="view" :data-ready="ready" :data-walking="walking" :data-section="section" :data-filter="filter" @contextmenu.prevent>
    <div class="tour-view">
      <div ref="host" class="tour-stage"/>
      <span v-if="walking && locked" class="tour-crosshair" aria-hidden="true"/>
      <p v-if="loading && !riding" class="tour-loading" role="status">{{ t(definition?.loading ?? 'Sahne yükleniyor…') }}</p>
      <button v-if="near && !riding" type="button" class="tour-card tour-way-prompt" @click="ride(near)">
        <component :is="near.icon" :size="16"/><kbd>F</kbd>{{ t(near.prompt) }}
      </button>
      <div v-if="riding" class="tour-ride" role="status">
        <component :is="riding.icon" :size="22"/>
        <strong>{{ t(riding.ride) }}</strong>
        <small>{{ t(riding.note) }}</small><i :style="{ animationDuration: riding.seconds + 's' }"/>
      </div>
      <p v-if="walking" class="tour-hud"><kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> {{ t('yürü') }} · <kbd>Shift</kbd> {{ t('hızlı') }} · <kbd>C</kbd> {{ t('çömel') }} · {{ t('fare: bak') }} · <kbd>Esc</kbd> {{ t('çık') }}</p>
      <small v-else class="tour-hint">{{ t('Sağ tık sürükle: döndür · sol: kaydır · tekerlek: yakınlaş') }} · <kbd>V</kbd> {{ t('yürü') }}</small>
      <p v-if="failed" class="tour-failed">{{ t('3B gezinti bu cihazda açılamadı.') }}</p>
    </div>
    <header class="tour-bar">
      <strong>{{ plant ? t(plant.name) : '' }}<small>{{ t('Santral gezisi') }}<template v-if="plant?.subtitle"> · {{ plant.subtitle }}</template><template v-if="simulated"> · {{ t('Senaryo hesabı') }}</template></small></strong>
      <div class="tour-seg" role="group" :aria-label="t('Sahneler')">
        <button v-for="s in plant?.scenes" :key="s.id" type="button" :aria-pressed="scene === s.id" @click="enter(s.id)">
          <component :is="s.icon" :size="15"/>{{ t(s.name) }}
        </button>
      </div>
      <div class="tour-views-row">
        <button v-if="overflow.left" type="button" class="tour-views-step" :aria-label="t('Önceki bakış noktaları')" @click="slide(-1)"><ChevronLeft :size="15"/></button>
        <nav ref="viewsBar" class="tour-views" :class="{ 'fade-left': overflow.left, 'fade-right': overflow.right }" :aria-label="t('Bakış noktaları')" @scroll="measureViews" @wheel="wheelViews">
          <button v-for="v in views" :key="v.id" type="button" :aria-pressed="view === v.id" @click="go(v)">{{ t(v.name) }}</button>
        </nav>
        <button v-if="overflow.right" type="button" class="tour-views-step" :aria-label="t('Sonraki bakış noktaları')" @click="slide(1)"><ChevronRight :size="15"/></button>
      </div>
      <div class="tour-tools">
        <button type="button" :aria-pressed="walking" :title="t('Yürüme modu (V)')" @click="walking ? leaveWalk() : enterWalk()"><Footprints :size="15"/>{{ t('Yürü') }}</button>
        <button type="button" :aria-pressed="labels" :title="t('Ekipman etiketleri')" @click="labels = !labels"><Tag :size="15"/>{{ t('Etiketler') }}</button>
        <button type="button" :title="t(full ? 'Tam ekrandan çık' : 'Tam ekran')" :aria-label="t(full ? 'Tam ekrandan çık' : 'Tam ekran')" @click="toggleFull"><Minimize2 v-if="full" :size="15"/><Maximize2 v-else :size="15"/></button>
        <button type="button" class="tour-close" :title="t('Kapat')" :aria-label="t('Kapat')" @click="emit('close')"><X :size="16"/></button>
      </div>
    </header>
    <section v-if="inspection" class="tour-card tour-study" :aria-label="t('İnceleme')">
      <h3><ScanEye :size="14"/>{{ t('İnceleme') }}</h3>
      <span class="tour-study-label"><Scissors :size="13"/>{{ t('Kesit') }}</span>
      <div class="tour-cut" role="group" :aria-label="t('Kesit düzlemi')" :style="{ gridTemplateColumns: inspection.sections.length > 3 ? 'repeat(2,1fr)' : `repeat(${inspection.sections.length},auto)` }">
        <button v-for="s in inspection.sections" :key="s.id" type="button" :aria-pressed="section === s.id" :title="t(s.hint)" @click="section = s.id">{{ t(s.label) }}</button>
      </div>
      <label v-if="range" class="tour-range">
        <span>{{ t('Konum') }}</span>
        <input v-model.number="offset" type="range" :min="range[0]" :max="range[1]" :step="range[2]" :aria-label="t(inspection.rangeLabel)">
        <output>{{ signed(offset) }} m</output>
      </label>
      <button type="button" class="tour-wide" :aria-pressed="xray" :title="t(inspection.xrayHint)" @click="xray = !xray"><Eye :size="14"/>{{ t('Saydam gövde') }}</button>
      <small>{{ t('Parçayı incelemek için üzerine tıklayın.') }}</small>
    </section>
    <aside v-if="card && part" class="tour-card tour-panel" :aria-label="card.title">
      <header>
        <h2>{{ card.title }}<small v-if="card.subtitle">{{ card.subtitle }}</small></h2>
        <button type="button" :aria-label="t('Kapat')" @click="part = undefined"><X :size="15"/></button>
      </header>
      <p>{{ card.info }}</p>
      <div v-if="card.items.length" class="tour-components" role="group" :aria-label="t('Aynı gruptaki parçalar')">
        <button v-for="c in card.items" :key="c.id" type="button" @click="part = c.id">{{ c.name }}</button>
      </div>
      <dl v-if="card.channels.length">
        <template v-for="c in card.channels" :key="c">
          <dt>{{ t(sensor(c).tr) }} <code>{{ sensor(c).tag }}</code></dt>
          <dd>{{ number(values[c] ?? null, sensor(c).digits) }} <small>{{ sensor(c).unit }}</small></dd>
        </template>
      </dl>
      <div class="tour-part-tools">
        <button type="button" class="tour-wide" :aria-pressed="alone" @click="alone = !alone"><Focus :size="14"/>{{ t('Yalnız bunu göster') }}</button>
      </div>
      <button v-if="card.channels.length" type="button" class="tour-inspect" @click="emit('inspect', card.channels[0])">{{ t(plant?.inspectLabel ?? '') }}</button>
    </aside>
    <aside v-else-if="selected" class="tour-card tour-panel" :aria-label="t(selected.name)">
      <header><h2>{{ t(selected.name) }}</h2><button type="button" :aria-label="t('Kapat')" @click="selected = undefined"><X :size="15"/></button></header>
      <p>{{ t(selected.info) }}</p>
      <dl v-if="selected.channels.length">
        <template v-for="c in selected.channels" :key="c">
          <dt>{{ t(sensor(c).tr) }} <code>{{ sensor(c).tag }}</code></dt>
          <dd>{{ number(values[c] ?? null, sensor(c).digits) }} <small>{{ sensor(c).unit }}</small></dd>
        </template>
      </dl>
      <button v-if="selected.part" type="button" class="tour-wide" @click="part = selected.part; selected = undefined">{{ t('Bileşeni incele') }}</button>
      <template v-for="way in plant?.ways ?? []" :key="way.id">
        <button v-if="selected.way === way.id" type="button" class="tour-inspect" @click="ride(way)">{{ t(way.prompt) }}</button>
      </template>
      <button v-if="selected.channels.length" type="button" class="tour-inspect" @click="emit('inspect', selected.channels[0])">{{ t(plant?.inspectLabel ?? '') }}</button>
    </aside>
    <footer class="atlas-timeline tour-timeline">
      <div class="atlas-time-group" role="group" :aria-label="t('Zaman modu')">
        <button type="button" :aria-pressed="past===null" @click="travel(null)"><Activity :size="15"/>{{ t('Şimdi') }}</button>
        <button type="button" class="atlas-step" :title="t('15 dakika geri')" :aria-label="t('15 dakika geri')" @click="skip(-1)"><ChevronLeft :size="15"/></button>
        <label class="atlas-time-field"><input type="datetime-local" step="1" :aria-label="t('Gezinti zamanı (UTC)')" :max="inputStamp(clock)"
          :value="editing ?? inputStamp(at)" @focus="editing=($event.target as HTMLInputElement).value" @blur="editing=null" @change="changeTime"/><span>UTC</span></label>
        <button type="button" class="atlas-step" :aria-label="t('15 dakika ileri')" :title="t('15 dakika ileri')" :disabled="past===null" @click="skip(1)"><ChevronRight :size="15"/></button>
        <button v-if="past!==null" type="button" :aria-label="t(playing ? 'Geçmişi duraklat' : 'Geçmişi oynat')" :aria-pressed="playing" @click="playing=!playing"><component :is="playing ? Pause : Play" :size="14"/></button>
      </div>
      <div class="atlas-solar" :title="t('Güneş yüksekliği')+' '+number(sunNow.elevation)+'° · '+t('Azimut')+' '+number(sunNow.azimuth)+'°'">
        <template v-if="daylight.rise!=null && daylight.set!=null">
          <span><Sunrise :size="16"/><span class="atlas-solar-name">{{ t('Gün doğumu') }}</span><time :datetime="new Date(daylight.rise).toISOString()">{{ utcMinute(daylight.rise) }}</time></span>
          <span><Sunset :size="16"/><span class="atlas-solar-name">{{ t('Gün batımı') }}</span><time :datetime="new Date(daylight.set).toISOString()">{{ utcMinute(daylight.set) }}</time></span> <small>UTC</small>
        </template><span v-else><Compass :size="15"/>{{ t(daylight.polar ?? '') }}</span>
      </div>
      <div class="atlas-filters" role="group" :aria-label="t('Görüş filtresi')">
        <button v-for="f in filters" :key="f.id" type="button" :aria-label="t(f.label)" :title="t(f.label)" :aria-pressed="filter===f.id" @click="filter=f.id"><component :is="f.icon" :size="14"/><span>{{ t(f.label) }}</span></button>
      </div>
      <div class="atlas-shortcuts" :aria-label="t('Kamera kısayolları')" :title="t('WASD hareket, E yükselme, X alçalma, V yürüme modu.')">
        <span><kbd v-for="key in ['w','a','s','d']" :key="key" :class="{ pressed:pressed.includes(key) }">{{ key.toUpperCase() }}</kbd> {{ t(walking ? 'Yürü' : 'Taşı') }}</span>
        <span v-if="!walking"><kbd :class="{pressed:pressed.includes('e')}">E</kbd> ↑ <kbd :class="{pressed:pressed.includes('x')}">X</kbd> ↓</span>
      </div>
    </footer>
  </div>
</template>
<style scoped>
/* yont.io twin styling: panel/line/text tokens of the portal theme and the twin's own accent for chosen controls
   (the HES twin's --hy-* tokens, else the portal accent the wind twin uses). */
.tour{--tour-accent:var(--hy-accent,var(--accent));--tour-tint:var(--hy-tint,var(--tint));--tour-border:var(--hy-border,var(--tint-border));--tour-action:var(--hy-accent,var(--action));--tour-ink:var(--hy-ink,var(--on-action));position:fixed;inset:0;z-index:60;display:flex;flex-direction:column;background:#b9d0dc;color:var(--text);outline:none;font-size:var(--text-sm)}
/* The scene and its labels sit in their own layer (z-index 0), so the label boxes stay under the bar, cards and time bar. */
.tour-view{position:relative;flex:1;min-height:0;z-index:0;overflow:hidden}
.tour-stage{position:absolute;inset:0;overflow:hidden;z-index:0}
.tour-bar,.tour-card{z-index:2}
.tour-timeline{--at-bg:#0c1b29;--at-panel:#102636;--at-line:#36505b;--at-ink:#eef5f6;--at-dim:#a8bcc3;--at-teal:#65e2d2;position:relative;z-index:2;font-variant-numeric:tabular-nums}
:global(:root[data-theme=light]) .tour-timeline{--at-bg:#f4f8f8;--at-panel:#e8eff0;--at-line:#aebec1;--at-ink:#19333b;--at-dim:#455d67;--at-teal:#006960}
.tour-timeline button,.tour-timeline input{font:inherit;color:inherit;cursor:pointer}
.tour-timeline .atlas-filters button[aria-pressed=true],.tour-timeline .atlas-time-group>button[aria-pressed=true]{color:var(--at-teal);background:var(--at-panel)}
.tour[data-filter=night] .tour-stage :deep(canvas){filter:grayscale(1) sepia(1) hue-rotate(52deg) saturate(3.2) brightness(1.55) contrast(.9)}
.tour[data-filter=shades] .tour-stage :deep(canvas){filter:brightness(.62) sepia(.38) saturate(.76) contrast(1.12)}
.tour-stage :deep(canvas){display:block;width:100%;height:100%;touch-action:none}
.tour-stage :deep(.tour-labels){position:absolute;inset:0;pointer-events:none}
.tour-stage :deep(.tour-labels.off){display:none}
.tour-stage :deep(.tour-tag){pointer-events:auto;display:flex;flex-direction:column;align-items:flex-start;gap:1px;max-width:260px;min-height:0;padding:3px 7px;border:1px solid var(--line);border-left:2px solid var(--tour-accent);border-radius:3px;background:color-mix(in srgb,var(--panel) 92%,transparent);color:var(--text);font:500 var(--text-xs)/1.25 var(--body-font);cursor:pointer;text-align:left;transform:translateY(-14px)}
.tour-stage :deep(.tour-tag:hover){background:var(--hover)}
.tour-stage :deep(.tour-tag b){font-weight:600}
.tour-stage :deep(.tour-tag span){white-space:pre-line;color:var(--tour-accent);font-variant-numeric:tabular-nums}
.tour-stage :deep(.tour-tag span:empty){display:none}
.tour-stage :deep(.tour-tag::after){content:'';position:absolute;left:12px;bottom:-9px;width:1px;height:8px;background:var(--tour-accent)}
.tour-stage :deep(.tour-tag.active){border-color:var(--amber);box-shadow:0 0 0 1px var(--amber)}
.tour-bar{position:absolute;top:0;left:0;right:0;display:flex;align-items:center;gap:10px;flex-wrap:nowrap;padding:7px 12px;background:color-mix(in srgb,var(--panel) 95%,transparent);border-bottom:1px solid var(--line);box-shadow:0 2px 12px #0003}
.tour-bar strong{flex:none;display:flex;flex-direction:column;white-space:nowrap;font:600 var(--text-lg)/1.15 var(--heading-font);margin-right:6px}
.tour-bar strong small{font:400 var(--text-xs)/1.3 var(--body-font);color:var(--dim)}
.tour-seg,.tour-views,.tour-tools{display:flex;gap:3px;flex-wrap:wrap;padding:3px;border:1px solid var(--line);border-radius:7px;background:var(--surface)}
.tour-seg,.tour-tools{flex:none;flex-wrap:nowrap}
.tour-bar button{white-space:nowrap}
.tour-views-row{flex:1;min-width:0;display:flex;align-items:center;gap:2px}
.tour-views{flex:1;min-width:0;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;border-color:transparent;background:transparent;padding:3px 0}
.tour-views::-webkit-scrollbar{display:none}
.tour-views button{flex:none}
.tour-views.fade-left{mask-image:linear-gradient(90deg,transparent,#000 28px)}
.tour-views.fade-right{mask-image:linear-gradient(90deg,#000 calc(100% - 28px),transparent)}
.tour-views.fade-left.fade-right{mask-image:linear-gradient(90deg,transparent,#000 28px,#000 calc(100% - 28px),transparent)}
.tour-bar .tour-views-step{flex:none;width:26px;padding:0;color:var(--text)}
.tour-bar button,.tour-cut button,.tour-wide{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:var(--control-sm);padding:4px 10px;border:1px solid transparent;border-radius:5px;background:transparent;color:var(--dim);font-size:var(--text-sm);font-weight:580;cursor:pointer}
.tour-views button{border-color:var(--line);background:var(--surface)}
.tour-bar button:hover,.tour-cut button:hover,.tour-wide:hover{background:var(--hover);color:var(--text)}
.tour-bar button:focus-visible,.tour-cut button:focus-visible,.tour-wide:focus-visible,.tour-inspect:focus-visible{outline:2px solid var(--focus);outline-offset:1px}
.tour-bar button[aria-pressed=true],.tour-cut button[aria-pressed=true],.tour-wide[aria-pressed=true]{color:var(--tour-accent);background:var(--tour-tint);border-color:var(--tour-border)}
.tour-close{margin-left:2px}
.tour-card{position:absolute;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:color-mix(in srgb,var(--panel) 96%,transparent);box-shadow:0 8px 24px #0005;color:var(--text)}
.tour-panel{top:68px;right:12px;width:min(340px,calc(100% - 24px));max-height:calc(100% - 150px);overflow:auto}
.tour-panel header{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.tour-panel h2{margin:0;font:600 var(--text-lg)/1.2 var(--heading-font)}
.tour-panel h2 small{display:block;margin-top:3px;font:500 var(--text-xs)/1.2 var(--body-font);color:var(--tour-accent)}
.tour-panel header button{min-height:28px;min-width:28px;padding:2px;border:0;background:none;color:var(--dim);cursor:pointer}
.tour-panel header button:hover{color:var(--text);background:var(--hover)}
.tour-panel p{margin:8px 0;color:var(--dim);line-height:1.45}
.tour-panel dl{display:grid;grid-template-columns:1fr auto;gap:5px 10px;margin:8px 0;padding:8px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.tour-panel dt{color:var(--dim)}
.tour-panel dt code{font-size:var(--text-2xs);color:var(--dim);opacity:.8}
.tour-panel dd{margin:0;text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.tour-panel dd small{color:var(--dim);font-weight:400}
.tour-inspect{display:flex;align-items:center;justify-content:center;width:100%;min-height:var(--control-md);border:1px solid var(--tour-action);border-radius:5px;background:var(--tour-action);color:var(--tour-ink);font-weight:600;cursor:pointer}
.tour-inspect:hover{filter:brightness(1.08)}
.tour-wide{display:flex;width:100%;margin:0 0 6px;border-color:var(--line)}
.tour-study{top:68px;left:12px;width:256px;padding:9px 10px}
.tour-study h3{display:flex;align-items:center;gap:6px;margin:0 0 8px;font:600 var(--text-base)/1.2 var(--heading-font)}
.tour-study h3 svg{color:var(--tour-accent)}
.tour-study-label{display:flex;align-items:center;gap:5px;color:var(--dim)}
.tour-study small{display:block;color:var(--dim);line-height:1.35}
.tour-cut{display:grid;grid-template-columns:repeat(4,1fr);gap:2px;margin:4px 0 8px;padding:2px;border:1px solid var(--line);border-radius:6px;background:var(--surface)}
.tour-cut button{display:block;min-width:0;padding:2px 6px;min-height:28px;font-size:var(--text-xs);text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tour-range{display:grid;grid-template-columns:auto 1fr 3.6em;align-items:center;gap:6px;margin:0 0 8px;color:var(--dim)}
.tour-range input{width:100%;min-height:0;padding:0;border:0;background:none;accent-color:var(--tour-accent)}
.tour-range output{text-align:right;font-variant-numeric:tabular-nums;color:var(--text)}
.tour-part-tools{display:grid;gap:0;margin:10px 0 6px}
.tour-components{display:flex;flex-wrap:wrap;gap:4px;margin:6px 0 8px}
.tour-components button{min-height:26px;padding:2px 8px;border:1px solid var(--line);border-radius:12px;background:transparent;color:var(--dim);font-size:var(--text-xs);cursor:pointer}
.tour-components button:hover{background:var(--hover);color:var(--text)}
.tour-components button[aria-pressed=true]{color:var(--tour-accent);background:var(--tour-tint);border-color:var(--tour-border)}
.tour-hud,.tour-hint{position:absolute;bottom:10px;left:50%;transform:translateX(-50%);margin:0;padding:5px 10px;border:1px solid var(--line);border-radius:6px;background:color-mix(in srgb,var(--panel) 90%,transparent);font-size:var(--text-xs);color:var(--dim);pointer-events:none;white-space:nowrap}
.tour kbd{display:inline-block;min-width:18px;padding:0 4px;margin:0 1px;border:1px solid var(--control-line);border-radius:3px;background:var(--surface);color:var(--text);font:11px/16px ui-monospace,monospace;text-align:center}
.tour-crosshair{position:absolute;left:50%;top:50%;width:14px;height:14px;margin:-7px 0 0 -7px;border:2px solid #fffc;border-radius:50%;box-shadow:0 0 0 1px #0007;pointer-events:none}
.tour-loading{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);margin:0;padding:6px 12px;border-radius:6px;background:#0008;color:#fff}
.tour-failed{position:absolute;inset:auto 0 50% 0;text-align:center;color:#102c37}
.tour[data-walking=true] .tour-stage{cursor:crosshair}
.tour-way-prompt{left:50%;bottom:48px;transform:translateX(-50%);display:flex;align-items:center;gap:8px;font-weight:600;cursor:pointer;color:var(--text)}
.tour-way-prompt svg{color:var(--tour-accent)}
.tour-ride{position:absolute;inset:0;z-index:3;display:grid;place-content:center;justify-items:center;gap:8px;background:#071019e8;color:#eef5f6;text-align:center}
.tour-ride small{color:#a8bcc3}
.tour-ride i{display:block;width:220px;height:3px;border-radius:2px;background:linear-gradient(90deg,var(--tour-accent) 0 30%,#ffffff22 30%);background-size:220px 3px;animation:tour-ride 1.7s ease-in-out forwards}
@keyframes tour-ride{from{background-position:-154px 0}to{background-position:0 0}}
@media (prefers-reduced-motion: reduce){.tour-ride i{animation:none}}
@media(max-width:1100px){.tour-bar{flex-wrap:wrap}.tour-views-row{order:3;flex-basis:100%}}
@media(max-width:760px){.tour-study{top:auto;bottom:96px}}
</style>
