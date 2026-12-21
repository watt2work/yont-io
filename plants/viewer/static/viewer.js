// Standalone plant viewer: loads the procedurally built scenes and, when telemetry is present,
// replays the simulator's yont.io messages onto the nodes that carry a `bind` extra.
//
// WebGPU first (three.js WebGPURenderer); browsers without it fall back to WebGL2 through the
// same renderer. `?webgl` forces the fallback, `?stats` shows frame time and draw calls.
import * as THREE from 'three/webgpu'
import { cameraPosition, exp, float, fog, positionWorld, uniform } from 'three/tsl'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { CSS2DObject, CSS2DRenderer } from 'three/addons/renderers/CSS2DRenderer.js'
import { CSMShadowNode } from 'three/addons/csm/CSMShadowNode.js'
import { SkyMesh } from 'three/addons/objects/SkyMesh.js'
import { loadRings, loadTerrain, meshHeights, terrainSettings } from './terrain.js'
import { upgradeWater } from './water.js'
import { loadStructures } from './structures.js'
import { makeDisplay, setStateNames as setDisplayStates } from './display.js'
import { makeInspector } from './inspect.js'
import { makeWalker } from './walk.js'
import { makeApi } from './api.js'
import { makeNature } from './nature.js'

const NAMES = {
  'intake-1': 'Regülatör ve su alma', 'forebay-1': 'Yükleme havuzu', 'meter-1': 'Santral sayacı',
  'turbine-1': 'Türbin 1', 'turbine-2': 'Türbin 2', 'generator-1': 'Jeneratör 1', 'generator-2': 'Jeneratör 2',
}
const VIEWPOINT_NAMES = { overview: 'Genel', intake: 'Regülatör', forebay: 'Yükleme havuzu', powerhouse: 'Santral binası' }
// Manifest scenes (`?scene=` picks one). A scene may name itself (extras `title`) and the manifest
// may name them all (`sceneNames`), so a new scene needs no edit here.
const SCENE_NAMES = { site: 'Saha', powerhouse: 'Makine salonu', switchgear: 'Elektrik odası', nacelle: 'Nasel içi' }
// Binds that move a node (any node, not only meshes) instead of changing a material.
const MOTION = new Set(['yaw', 'rotor', 'pitch'])
const params = new URLSearchParams(location.search)

// Quality profiles of the 3D standard (Yüksek / Düşük). `?profile=high|low` overrides the guess,
// `?dpr=` the pixel ratio, `?depth=reversed` tries reversed float depth instead of logarithmic.
const PROFILES = {
  high: { pixelRatio: 2, antialias: true, cascades: 3, splits: [180, 800, 3500], shadowSize: 2048, detailFar: 480, anisotropy: 8, wideTiling: true },
  low: { pixelRatio: 1, antialias: false, cascades: 2, splits: [300, 3500], shadowSize: 1024, detailFar: 320, anisotropy: 4, wideTiling: true },
}
async function guessProfile() {
  if (params.get('profile') in PROFILES) return params.get('profile')
  const adapter = await navigator.gpu?.requestAdapter?.({ powerPreference: 'high-performance' })
  if (!adapter) return 'low'
  const { vendor = '', architecture = '' } = adapter.info || {}
  // Integrated graphics (Intel in most office laptops) and software adapters get the light profile.
  return adapter.isFallbackAdapter || /intel/i.test(vendor) || /^gen-|^xe/i.test(architecture) ? 'low' : 'high'
}
const profileName = await guessProfile()
const profile = { ...PROFILES[profileName], ...(params.has('dpr') ? { pixelRatio: Number(params.get('dpr')) } : {}) }

const host = document.getElementById('scene')
const status = document.getElementById('status')
const logDepth = params.get('depth') !== 'reversed' // reversed float depth hides the terrain in r187: kept as an experiment flag
const renderer = new THREE.WebGPURenderer({
  antialias: params.has('aa') ? params.get('aa') === '1' : profile.antialias,
  logarithmicDepthBuffer: logDepth,
  reversedDepthBuffer: !logDepth,
  forceWebGL: params.has('webgl'),
  trackTimestamp: params.has('stats'),
})
// Khronos PBR Neutral keeps hue and saturation; AgX turned the forest grey-olive.
renderer.toneMapping = THREE.NeutralToneMapping
renderer.toneMappingExposure = 1.05
renderer.shadowMap.enabled = true
renderer.shadowMap.type = THREE.PCFSoftShadowMap
host.append(renderer.domElement)
const labelRenderer = new CSS2DRenderer()
labelRenderer.domElement.className = 'labels'
host.append(labelRenderer.domElement)

const scene = new THREE.Scene()
const camera = new THREE.PerspectiveCamera(45, 1, 1, 400000) // the horizon ring reaches ~110 km
const controls = new OrbitControls(camera, renderer.domElement)
controls.enableDamping = true
controls.dampingFactor = 0.09
controls.rotateSpeed = 0.8
controls.zoomSpeed = 1.2
controls.zoomToCursor = true // the wheel goes towards what is under the pointer
controls.keyPanSpeed = 24
controls.listenToKeyEvents(window) // arrow keys pan
controls.maxPolarAngle = Math.PI * 0.485
controls.minDistance = 8
controls.maxDistance = 9000 // never far enough to see the edge of the land

// Sun and sky: late-morning sun from upstream and across the valley, so ridges model the slopes.
const sunDirection = new THREE.Vector3(-0.62, 0.58, -0.53).normalize()
const sky = new SkyMesh()
sky.scale.setScalar(300000)
sky.turbidity.value = 2.6
sky.rayleigh.value = 1.1
sky.mieCoefficient.value = 0.004
sky.mieDirectionalG.value = 0.82
sky.sunPosition.value.copy(sunDirection)
scene.add(sky)

const sun = new THREE.DirectionalLight('#fff1dc', 4.2)
sun.position.copy(sunDirection).multiplyScalar(3000)
sun.castShadow = true
sun.shadow.mapSize.set(profile.shadowSize, profile.shadowSize)
sun.shadow.bias = -0.0004
sun.shadow.normalBias = 0.6
// The cascades copy this camera and stand lightMargin (800 m) behind their slice:
// the default far of 500 m left every caster outside the shadow map.
sun.shadow.camera.near = 1
sun.shadow.camera.far = 6000
// Cascade ends in metres: the "practical" split let the first cascade reach ~900 m on low,
// which blurred a building's shadow into a smudge.
const csm = new CSMShadowNode(sun, {
  cascades: profile.cascades,
  maxFar: 3500,
  mode: 'custom',
  customSplitsCallback: (n, near, far, breaks) => breaks.push(...profile.splits.map((m) => Math.min(m / far, 1))),
  lightMargin: 800,
})
csm.fade = profileName === 'high' // the cascade cross-fade costs a second shadow lookup
sun.shadow.shadowNode = csm
scene.add(sun, sun.target)

// Aerial perspective: haze grows with distance (half at ~40 km) and thins over the high ground,
// so the far ranges fade into the sky instead of ending at an edge.
const haze = uniform(new THREE.Color('#aebfcf'))
const hazeRange = uniform(58000)
const distance = positionWorld.sub(cameraPosition).length()
const thinning = exp(positionWorld.y.div(-3200)).clamp(0.4, 1)
scene.fogNode = fog(haze, float(1).sub(exp(distance.negate().div(hazeRange))).mul(thinning))
sky.material.fog = false

terrainSettings.detailFar.value = profile.detailFar
window.viewer = { camera, controls, scene, renderer, terrainSettings, haze, hazeRange, profile: profileName }
const equipment = new Map() // id -> meshes
const bound = [] // { object, bind, base }
const displays = [] // live screens (display.js)
const latest = new Map() // equipment -> Map(signal -> { v, u }), for the panel
let inspecting = false // inspection: no camera limits
let terrain = null
const ghosts = []
// Two levels of detail of lattice steel (gantry, line towers): the members while the main member
// (`lodSize`, m) still draws LOD_PX pixels wide, else a see-through silhouette; thinner members
// break up into dashes that crawl as the camera moves.
const lods = [] // { object, far, size, centre, radius }
const LOD_PX = 1.5
function updateLods() {
  if (!lods.length) return
  const perMetre = renderer.domElement.height / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)))
  for (const lod of lods) {
    if (lod.object.userData.isolated) continue // inspection hides the rest
    const d = Math.max(camera.position.distanceTo(lod.centre) - lod.radius, 0.1)
    const near = lod.size * perMetre / d >= LOD_PX
    lod.object.visible = lod.far ? !near : near
  }
}
let viewpoints = {}
let datum = 0
let groundAt = null // (x, z) -> ground y: the detailed terrain, else the rings
let clearance = 3 // m the camera keeps above the ground (scene extras camera.floor)
let bounds = null // the orbit target stays over the detailed terrain
let box = null, targetBox = null // indoor scenes: camera and target stay inside the hall
// A tight room (scene extras camera.look "around"): the camera turns about itself instead of
// orbiting a point metres away (that arm keeps hitting the walls); the wheel walks it towards
// the pointer, a double click steps up to what was clicked.
let lookAround = false
const AROUND = 0.3 // m from the camera to the point it turns about
const aroundDir = new THREE.Vector3()
const glide = new THREE.Vector3() // m the wheel's walk has still to go

// Keep the view inside the world: target over the detailed valley (or inside the hall), camera
// above the ground and inside the walls, and never a jump.
//
// The orbit the user steers (`arm`: distance and angles about the target) is kept apart from the
// camera drawn. Each frame the arm is put back, the controls turn it, and the camera drawn is
// derived from it again:
// - indoors it is the nearest point of the hall's camera box: against a wall the camera slides
//   along it, and it can never move faster than the orbit itself does (shortening the arm along
//   the line of sight instead jumped metres a frame wherever the arm swept along a wall);
// - outdoors it comes in front of ground between it and the target, quickly in and slowly out
//   again, and stays over the ground.
// What the drag, wheel and keys did to the drawn camera between frames is carried over to the arm,
// and the controls' own closest distance is lowered to the camera drawn, so their updates between
// frames do not push a camera held close by a wall back out.
let arm = null // THREE.Spherical: the orbit the user chose
let seen = null // THREE.Spherical: the camera as drawn last frame
let cut = 0 // m the arm is held short outdoors, smoothed
let minArm = 8 // the scene's closest orbit
const toCamera = new THREE.Vector3()
const offset = new THREE.Spherical()

function forget() { arm = seen = null; cut = 0 }

function restoreDistance() { // before the controls read the camera: they turn the chosen arm
  if (inspecting || lookAround) return
  controls.minDistance = minArm
  if (!arm) return
  offset.setFromVector3(toCamera.subVectors(camera.position, controls.target))
  if (offset.radius < 1e-6) return
  const turn = offset.theta - seen.theta
  arm.theta += Math.atan2(Math.sin(turn), Math.cos(turn))
  arm.phi = THREE.MathUtils.clamp(arm.phi + offset.phi - seen.phi, controls.minPolarAngle, controls.maxPolarAngle)
  arm.makeSafe()
  const ratio = offset.radius / seen.radius
  if (Math.abs(ratio - 1) > 1e-3) { // the wheel: in takes what is seen, out lengthens the arm
    if (ratio < 1) arm.copy(offset)
    else arm.radius = Math.max(offset.radius, arm.radius * ratio)
  }
  camera.position.copy(controls.target).add(toCamera.setFromSpherical(arm))
}

function limitCamera(dt = 1 / 60) {
  if (inspecting) { forget(); return }
  if (lookAround) { forget(); lookFromHere(dt); return }
  if (bounds) {
    const [x0, z0, x1, z1] = bounds
    const t = controls.target
    const x = THREE.MathUtils.clamp(t.x, x0, x1), z = THREE.MathUtils.clamp(t.z, z0, z1)
    if (x !== t.x || z !== t.z) { camera.position.x += x - t.x; camera.position.z += z - t.z; t.x = x; t.z = z }
  }
  if (targetBox) clampTo(controls.target, targetBox)
  toCamera.subVectors(camera.position, controls.target)
  const d = toCamera.length()
  if (d < 1e-6) return
  arm = (arm ?? new THREE.Spherical()).setFromVector3(toCamera)
  if (groundAt) {
    toCamera.divideScalar(d)
    // m of the arm behind the ground. It can change by most of the arm at once (a ridge comes
    // into the line of sight), so the camera follows it at no more than the pace of an orbit.
    const need = d - groundFree(d)
    const most = d * (need > cut ? 1.2 : 0.5) * dt
    cut += THREE.MathUtils.clamp((need - cut) * (1 - Math.exp(-dt / (need > cut ? 0.05 : 0.4))), -most, most)
    camera.position.copy(controls.target).addScaledVector(toCamera, THREE.MathUtils.clamp(d - cut, Math.min(4, d), d))
    const floor = groundAt(camera.position.x, camera.position.z) + clearance
    if (camera.position.y < floor) camera.position.y = floor
  }
  if (box) clampTo(camera.position, box)
  seen = (seen ?? new THREE.Spherical()).setFromVector3(toCamera.subVectors(camera.position, controls.target))
  controls.minDistance = Math.min(minArm, seen.radius)
}

// How far the camera may stand from the target along the arm before the ground comes in between
// (sampled along the arm, then the crossing found to a few centimetres, so it changes smoothly).
function groundFree(d) {
  const t = controls.target
  const under = f => t.y + toCamera.y * f < groundAt(t.x + toCamera.x * f, t.z + toCamera.z * f) + clearance
  const steps = Math.min(160, Math.ceil(d / 2))
  let emerged = false // a target in a pit or cut starts below the ground: only ground met after counts
  for (let i = 1; i <= steps; i++) {
    const f = d * i / steps
    if (f < 4) continue // the target itself may sit on the ground
    const below = under(f)
    if (!emerged) { emerged = !below; continue }
    if (!below) continue
    let lo = d * (i - 1) / steps, hi = f
    for (let k = 0; k < 10; k++) { const mid = (lo + hi) / 2; if (under(mid)) hi = mid; else lo = mid }
    return Math.max(lo, 4)
  }
  return d
}

// A tight room: the point turned about stays just in front of the camera; the wheel's walk is
// eased over a few frames instead of taken at once.
function lookFromHere(dt) {
  aroundDir.subVectors(controls.target, camera.position)
  if (aroundDir.lengthSq() < 1e-10) camera.getWorldDirection(aroundDir)
  if (glide.lengthSq() > 1e-8) {
    const move = glide.clone().multiplyScalar(1 - Math.exp(-dt / 0.08))
    camera.position.add(move)
    glide.sub(move)
  } else glide.set(0, 0, 0)
  if (box) {
    const before = camera.position.clone()
    clampTo(camera.position, box)
    if (!before.equals(camera.position)) glide.set(0, 0, 0)
  }
  controls.target.copy(camera.position).addScaledVector(aroundDir.normalize(), AROUND)
}

// Put the camera at `at` looking at `look` (scene coordinates); forgets the remembered orbit.
function place(at, look) {
  forget()
  glide.set(0, 0, 0)
  camera.position.set(...at)
  controls.target.set(...look)
  controls.update()
}

function clampTo(point, [x0, y0, z0, x1, y1, z1]) {
  point.set(THREE.MathUtils.clamp(point.x, x0, x1), THREE.MathUtils.clamp(point.y, y0, y1), THREE.MathUtils.clamp(point.z, z0, z1))
}

function fit() {
  const { clientWidth: w, clientHeight: h } = host
  renderer.setPixelRatio(Math.min(devicePixelRatio, profile.pixelRatio))
  renderer.setSize(w, h)
  labelRenderer.setSize(w, h)
  camera.aspect = w / h
  offsetView()
}
new ResizeObserver(fit).observe(host)

// While the panel is open the picture's centre moves left by half the panel, so what is framed
// is not under it (a view offset: picking and labels follow the same projection).
const panelBox = document.getElementById('panel')
let shift = 0
function offsetView() {
  const { clientWidth: w, clientHeight: h } = host
  if (Math.abs(shift) > 0.5) camera.setViewOffset(w, h, shift, 0, w, h)
  else camera.clearViewOffset()
  camera.updateProjectionMatrix()
}
function slideView() {
  const goal = !panelBox.hidden && !document.body.classList.contains('walking') && host.clientWidth > 900 ? (panelBox.offsetWidth + 12) / 2 : 0
  if (shift === goal) return
  shift = Math.abs(goal - shift) < 0.5 ? goal : shift + (goal - shift) * 0.18
  offsetView()
}
const topbar = document.querySelector('.topbar') // the panel and badges sit under the bar, however it wraps
new ResizeObserver(() => document.documentElement.style.setProperty('--top', Math.round(topbar.getBoundingClientRect().bottom + 12) + 'px')).observe(topbar)

function go(name) {
  const stop = viewpoints[name]
  if (!stop) return
  forget() // a new stop sets its own distance
  glide.set(0, 0, 0)
  camera.position.set(...stop.at)
  controls.target.set(...stop.look)
  if (stop.span) {
    const half = Math.atan(Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * camera.aspect)
    const distance = stop.span / 2 / Math.tan(half)
    const away = camera.position.clone().sub(controls.target).normalize()
    camera.position.copy(controls.target).addScaledVector(away, distance)
  }
  controls.update()
  for (const button of document.querySelectorAll('#viewpoints button')) button.setAttribute('aria-pressed', String(button.dataset.stop === name))
}

function prepare(root, upgradeStructure) {
  root.traverse(object => {
    const extras = object.userData || {}
    if (extras.role === 'terrain') terrain = object
    if (extras.overlay === 'waterway') ghosts.push(object)
    if (extras.bind && MOTION.has(extras.bind.effect)) bound.push({ object, bind: extras.bind, base: {} })
    if (!object.isMesh) return
    if (object.material?.name === 'water') object.userData.isWater = true // walking stops at the bank
    if (extras.lod) lods.push({ object, far: extras.lod === 'far', size: extras.lodSize ?? 0.1 })
    upgradeWater(object)
    upgradeStructure?.(object)
    const transparent = object.material.transparent
    object.castShadow = !transparent
    object.receiveShadow = !transparent
    const id = extras.equipmentId ?? object.parent?.userData?.equipmentId
    if (id) {
      object.userData.equipmentId = id
      object.material = object.material.clone()
      if (!equipment.has(id)) equipment.set(id, [])
      equipment.get(id).push(object)
    }
    if (extras.bind?.effect === 'display') { displays.push(makeDisplay(object, extras.bind)); return }
    if (extras.bind && !MOTION.has(extras.bind.effect)) {
      if (!object.material.userData.cloned) { object.material = object.material.clone(); object.material.userData.cloned = true }
      bound.push({ object, bind: extras.bind, base: { y: object.position.y, opacity: object.material.opacity, color: object.material.color.clone() } })
      // Until the first sample: spilled water and status lamps stay off unless `initial` says otherwise.
      if (extras.bind.effect === 'opacity') showShare(bound.at(-1), extras.bind.initial ?? 0)
    }
  })
  for (const ghost of ghosts) ghost.visible = false
}

function showShare(entry, value) {
  const share = Math.max(0, Math.min(1, value / entry.bind.full))
  entry.object.material.opacity = entry.base.opacity * share
  entry.object.visible = share > 0.01 && !entry.object.userData.isolated // inspection hides the rest
}

// Apply one sample to the bound nodes; values come in yont.io message units.
export function applySample(equipmentId, signal, value, unit = '') {
  if (value != null) {
    if (!latest.has(equipmentId)) latest.set(equipmentId, new Map())
    latest.get(equipmentId).set(signal, { v: value, u: unit })
  }
  for (const screen of displays) screen.take(equipmentId, signal, value)
  for (const entry of bound) {
    const { object, bind } = entry
    if (object.userData.equipmentId !== equipmentId || bind.signal !== signal || value == null) continue
    if (bind.effect === 'level') object.position.y = value - datum
    else if (bind.effect === 'opacity') showShare(entry, value)
    else if (bind.effect === 'heat') {
      const t = Math.max(0, Math.min(1, (value - bind.low) / (bind.high - bind.low)))
      object.material.color.copy(entry.base.color).lerp(new THREE.Color('#e2572b'), t)
      object.material.emissive?.set('#e2572b').multiplyScalar(0.35 * t)
    } else if (bind.effect === 'spin') entry.spinning = value === 2
    // Wind turbines: value is the compass direction the rotor faces, `bearing` that of the scene's +x.
    else if (bind.effect === 'yaw') object.rotation.y = THREE.MathUtils.degToRad(bind.bearing - value)
    // Turned in frame(): `ratio` takes a measured shaft speed to the turning part's (a gearbox),
    // `visual` slows what is drawn against strobing (the 1/20 spin uses); both default to 1.
    else if (bind.effect === 'rotor') entry.rpm = value * (bind.ratio ?? 1) * (bind.visual ?? 1)
    else if (bind.effect === 'pitch') object.rotation.y = THREE.MathUtils.degToRad(value) * (bind.direction ?? 1)
  }
}
window.viewer.applySample = applySample
window.viewer.place = place

const inspector = makeInspector({
  scene, camera, controls, dom: renderer.domElement, names: NAMES, place, latest,
  setInspecting: on => { inspecting = on },
  aim: sphere => (lookAround && !inspecting ? standBefore(sphere) : null), // never backed out through a wall
  hideOverlays: on => { for (const tag of tags) tag.anchor.visible = !on }, // the part tags stay
})
window.viewer.inspector = inspector
const walker = makeWalker({
  camera, controls, dom: renderer.domElement, root: () => gltfRoot, groundAt: () => groundAt,
  onChange: on => {
    document.body.classList.toggle('walking', on)
    document.getElementById('walk-hud').hidden = !on
    document.getElementById('walk').setAttribute('aria-pressed', String(on))
    if (on) { inspector.select(null, { fly: false }); forget() }
    else limitCamera()
  },
})
document.getElementById('walk').addEventListener('click', () => (walker.active ? walker.leave() : walker.enter()))
window.viewer.walker = walker
let labelsOn = true
function setLabels(on) {
  labelsOn = on
  labelRenderer.domElement.classList.toggle('off', !on)
  document.getElementById('labels-toggle').setAttribute('aria-pressed', String(on))
}
document.getElementById('labels-toggle').addEventListener('click', () => setLabels(!labelsOn))
let manifest = null, sceneKey = 'site'
function openScene(other) {
  const url = new URL(location.href)
  if (other === 'site') url.searchParams.delete('scene')
  else url.searchParams.set('scene', other)
  location.href = url
}
const api = makeApi({
  camera, controls, renderer, scene, inspector, walker, names: NAMES, sceneNames: SCENE_NAMES, viewpointNames: VIEWPOINT_NAMES,
  manifest: () => manifest, sceneKey: () => sceneKey, viewpoints: () => viewpoints, go, place, openScene,
  labels: () => labelsOn, setLabels,
})
window.viewer.api = api
const nature = makeNature({
  root: document.getElementById('nature'), scene, camera, haze, hazeRange,
  outdoors: () => sceneKey === 'site', apply: applySample,
})
window.viewer.nature = nature
let down = null
renderer.domElement.addEventListener('pointerdown', event => { down = [event.clientX, event.clientY] })
renderer.domElement.addEventListener('pointerup', event => {
  if (walker.active) return
  if (!down || Math.hypot(event.clientX - down[0], event.clientY - down[1]) > 4 || event.detail > 1) return
  clearTimeout(picking) // a single click picks; wait a moment in case it is the first of a double click
  picking = setTimeout(() => inspector.pick(event), 230)
})
let picking = null
// Wheel in a tight room: walk the camera towards (or away from) what is under the pointer,
// stopping short of what is in the way.
renderer.domElement.addEventListener('wheel', event => {
  if (!lookAround || inspecting || walker.active) return
  event.preventDefault()
  event.stopImmediatePropagation() // not the orbit's zoom
  const rect = renderer.domElement.getBoundingClientRect()
  focusRay.setFromCamera(new THREE.Vector2(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1), camera)
  const scale = event.deltaMode === 1 ? 40 : event.deltaMode === 2 ? 800 : 1
  const step = THREE.MathUtils.clamp(-event.deltaY * scale * 0.004, -0.8, 0.8)
  const dir = focusRay.ray.direction.clone()
  if (step < 0) dir.negate()
  const from = camera.position.clone().add(glide) // where the walk already under way ends
  focusRay.ray.origin.copy(from)
  focusRay.ray.direction.copy(dir)
  focusRay.far = Math.abs(step) + 0.35
  const hit = focusRay.intersectObjects(scene.children, true).find(h => h.object.isMesh && h.object.visible && !h.object.userData.isolated && h.object !== sky && !h.object.material.transparent)
  focusRay.far = Infinity
  const to = from.addScaledVector(dir, hit ? Math.max(0, hit.distance - 0.35) : Math.abs(step))
  if (box) clampTo(to, box)
  glide.subVectors(to, camera.position) // taken over the next frames (lookFromHere)
}, { capture: true, passive: false })
// Selecting in a tight room: instead of backing away to frame the part (out through the wall),
// step up to it as a double click does: a metre short of its surface, inside the camera box.
function standBefore(sphere) {
  const dir = sphere.center.clone().sub(camera.position)
  const length = dir.length()
  if (length < 1e-6) return { position: camera.position.clone(), target: sphere.center.clone() }
  focusRay.set(camera.position, dir.divideScalar(length))
  focusRay.far = length
  const hit = focusRay.intersectObjects(scene.children, true).find(h => h.object.isMesh && h.object.visible && !h.object.userData.isolated && h.object !== sky)
  focusRay.far = Infinity
  const reach = hit ? hit.distance : Math.max(0, length - sphere.radius)
  const at = camera.position.clone().addScaledVector(dir, Math.max(0, reach - Math.min(1.1, reach * 0.8)))
  if (box) clampTo(at, box)
  return { position: at, target: hit ? hit.point : sphere.center.clone() }
}
// Double click: what is under the pointer becomes the centre the camera turns about.
const focusRay = new THREE.Raycaster()
renderer.domElement.addEventListener('dblclick', event => {
  clearTimeout(picking)
  if (walker.active) return
  const rect = renderer.domElement.getBoundingClientRect()
  focusRay.setFromCamera(new THREE.Vector2(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1), camera)
  const hit = focusRay.intersectObjects(scene.children, true).find(h => h.object.isMesh && h.object.visible && !h.object.userData.isolated && h.object !== sky)
  if (!hit) return
  if (lookAround && !inspecting) { // step up to it: stand a metre short, looking at it
    const at = hit.point.clone().addScaledVector(focusRay.ray.direction, -Math.min(1.1, hit.distance * 0.8))
    if (box) clampTo(at, box)
    inspector.flyBetween(at, hit.point)
    return
  }
  const away = camera.position.clone().sub(controls.target)
  const reach = Math.min(away.length(), Math.max(controls.minDistance * 2, hit.distance * 0.6))
  inspector.flyBetween(hit.point.clone().addScaledVector(away.normalize(), reach), hit.point)
})

document.getElementById('xray').addEventListener('change', event => {
  const on = event.target.checked
  for (const ghost of ghosts) {
    ghost.visible = on
    ghost.material.depthTest = false // the tunnel runs inside the hill; draw it on top
    ghost.renderOrder = 3
  }
  if (terrain) {
    terrain.material.transparent = on
    terrain.material.opacity = on ? 0.55 : 1
    terrain.material.depthWrite = !on
    terrain.material.needsUpdate = true
    terrain.renderOrder = on ? 2 : 0
  }
})

// Equipment tags: a dot on the equipment, a thin stem, and a card with the name, a state light and
// the live value. They fade with distance and dim when something stands in front of them.
const tags = []
const TAG_NEAR = 40, TAG_FAR = 2600 // metres: full / faintest (indoors the scene scales them down)
function makeTag(label) {
  const marker = document.createElement('div')
  marker.className = 'marker'
  const card = document.createElement('button')
  card.className = 'tag'
  const light = document.createElement('span')
  light.className = 'light'
  const name = document.createElement('span')
  name.className = 'name'
  name.textContent = label.text
  const value = document.createElement('span')
  value.className = 'value'
  card.append(light, name, value)
  marker.append(Object.assign(document.createElement('i'), { className: 'stem' }), Object.assign(document.createElement('i'), { className: 'dot' }), card)
  if (label.equipmentId) card.addEventListener('click', () => inspector.selectEquipment(label.equipmentId))
  else card.classList.add('plain')
  const anchor = new CSS2DObject(marker)
  anchor.position.set(...label.at)
  scene.add(anchor)
  return { anchor, marker, light, value, id: label.equipmentId, occluded: false }
}

const tagRay = new THREE.Raycaster()
let tagTurn = 0, tagsAt = 0
function updateTags(now) {
  if (!tags.length || now - tagsAt < 120) return
  tagsAt = now
  const scale = box ? 0.08 : 1 // indoors everything is close
  for (const tag of tags) {
    const d = camera.position.distanceTo(tag.anchor.position)
    const f = THREE.MathUtils.clamp((d - TAG_NEAR * scale) / ((TAG_FAR - TAG_NEAR) * scale), 0, 1)
    tag.marker.style.opacity = String((1 - 0.65 * f) * (tag.occluded ? 0.45 : 1))
    tag.marker.classList.toggle('far', f > 0.5)
    tag.marker.classList.toggle('behind', tag.occluded)
    const signals = tag.id && latest.get(tag.id)
    const state = signals?.get('unit_state')?.v
    tag.light.dataset.state = state == null ? '' : String(Math.round(state))
    const power = signals?.get('active_power')
    tag.value.textContent = power ? power.v.toLocaleString('tr-TR', { maximumFractionDigits: 1 }) + ' ' + (power.u || '') : ''
  }
  // Occlusion, one tag a turn: indoors against the equipment, outdoors against the ground.
  const tag = tags[tagTurn++ % tags.length]
  const to = tag.anchor.position.clone().sub(camera.position)
  const d = to.length()
  to.normalize()
  if (groundAt) {
    tag.occluded = false
    for (let i = 1; i < 40; i++) {
      const p = camera.position.clone().addScaledVector(to, d * i / 40)
      if (p.y < groundAt(p.x, p.z) - 2) { tag.occluded = true; break }
    }
  } else {
    tagRay.set(camera.position, to)
    tagRay.far = d - 0.6
    tag.occluded = tagRay.intersectObjects(gltfRoot ? [gltfRoot] : [], true).some(h => h.object.isMesh && h.object.visible && !h.object.material.transparent)
  }
}
let gltfRoot = null

// Frame statistics for the budget card (?stats).
const stats = params.has('stats') ? document.createElement('output') : null
if (stats) { stats.className = 'stats'; document.body.append(stats) }
let frames = 0, since = performance.now()
let gpuMs = null, pending = 0, resolving = false

// The camera's part of a frame: the walk, or the orbit and its limits (exposed for tests, which
// step it at a fixed rate when the page is in the background).
function steer(dt) {
  if (walker.active) walker.update(dt)
  else {
    inspector.update(performance.now())
    restoreDistance()
    controls.update()
    limitCamera(dt)
  }
}
window.viewer.steer = steer

const clock = new THREE.Timer()
function frame() {
  clock.update()
  const dt = clock.getDelta()
  for (const entry of bound) if (entry.spinning) entry.object.rotation.y += dt * (entry.bind.rpm / 60) * 2 * Math.PI * 0.05
  for (const entry of bound) if (entry.rpm) entry.object.rotation.x += dt * (entry.rpm / 60) * 2 * Math.PI * (entry.bind.direction ?? 1)
  for (const screen of displays) screen.draw(performance.now())
  slideView()
  steer(dt)
  updateLods()
  updateTags(performance.now())
  nature.update(Math.min(dt, 0.1))
  renderer.render(scene, camera)
  labelRenderer.render(scene, camera)
  frames++
  if (stats) {
    pending++
    if (!resolving) {
      resolving = true
      const count = pending
      pending = 0
      renderer.resolveTimestampsAsync('render').then(ms => { if (ms) gpuMs = ms / count; resolving = false })
    }
  }
  const now = performance.now()
  if (stats && now - since > 1000) {
    const info = renderer.info.render
    stats.value = `${renderer.backend.isWebGPUBackend ? 'WebGPU' : 'WebGL2'} · ${profileName} · ${(1000 * frames / (now - since)).toFixed(0)} fps · ${info.drawCalls} çizim · ${(info.triangles / 1e6).toFixed(2)} M üçgen${gpuMs == null ? '' : ' · GPU ' + gpuMs.toFixed(1) + ' ms'}`
    frames = 0
    since = now
  }
}

async function start() {
  await renderer.init()
  const ktx2 = new KTX2Loader().setTranscoderPath('/three/examples/jsm/libs/basis/').detectSupport(renderer)
  manifest = await (await fetch('/data/manifest.json')).json()
  Object.assign(SCENE_NAMES, manifest.sceneNames)
  const key = manifest.scenes[params.get('scene')] ? params.get('scene') : 'site'
  sceneKey = key
  document.getElementById('title').textContent = manifest.title || manifest.site
  document.getElementById('subtitle').textContent = (SCENE_NAMES[key] || key) + ' · 3B'
  const gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync('/data/' + manifest.scenes[key])
  const extras = gltf.scene.userData || {}
  if (extras.title) {
    SCENE_NAMES[key] = extras.title
    document.getElementById('subtitle').textContent = extras.title + ' · 3B'
  }
  datum = extras.datum ?? 0
  const limits = extras.camera || {}
  controls.minDistance = minArm = limits.minDistance ?? 8 // a scene with small parts may let the camera closer
  controls.screenSpacePanning = !extras.terrain // outdoors the drag slides over the ground, as on a map
  if (limits.maxDistance) controls.maxDistance = limits.maxDistance
  if (limits.maxPolar) controls.maxPolarAngle = Math.PI * limits.maxPolar // indoors: look up at the roof
  if (limits.near) camera.near = limits.near
  clearance = limits.floor ?? 3
  box = limits.box || null
  lookAround = limits.look === 'around'
  if (lookAround) { controls.rotateSpeed = 0.45; controls.minDistance = 0.1 } // turning in place: slower than an orbit, the pivot close
  targetBox = limits.targetBox || null
  viewpoints = extras.viewpoints || {}
  Object.assign(NAMES, extras.names) // a scene may name its own equipment and stops
  Object.assign(VIEWPOINT_NAMES, extras.viewpointNames)
  if (extras.signalNames) inspector.setSignalNames(extras.signalNames)
  if (extras.stateNames) { inspector.setStateNames(extras.stateNames); setDisplayStates(extras.stateNames) }
  const nav = document.getElementById('viewpoints')
  for (const name of Object.keys(viewpoints)) {
    const button = document.createElement('button')
    button.textContent = VIEWPOINT_NAMES[name] || name
    button.dataset.stop = name
    button.addEventListener('click', () => go(name))
    nav.append(button)
  }
  const scenes = document.getElementById('scenes')
  for (const other of Object.keys(manifest.scenes)) {
    const button = document.createElement('button')
    button.textContent = SCENE_NAMES[other] || other
    button.dataset.scene = other
    button.setAttribute('aria-pressed', String(other === key))
    if (other !== key) button.addEventListener('click', () => openScene(other))
    scenes.append(button)
  }
  // Structure surfaces first: equipment meshes clone whatever material they end up with.
  const upgradeStructure = extras.structures ? await loadStructures(ktx2, '/data/', extras.structures, { anisotropy: profile.anisotropy }) : null
  prepare(gltf.scene, upgradeStructure)
  inspector.index(gltf.scene)
  if (ghosts.length) document.getElementById('xray').closest('label').style.display = '' // hidden until there is something to show
  let rings = null // first: the near terrain fades into the context ring at its edge
  if (extras.rings) {
    rings = await loadRings(ktx2, '/data/', extras.rings, datum)
    for (const mesh of rings.meshes) scene.add(mesh)
    groundAt = rings.heightAt
    window.viewer.groundAt = groundAt
  }
  if (extras.terrain && terrain) {
    const loaded = await loadTerrain(ktx2, '/data/', extras.terrain, { anisotropy: profile.anisotropy, wide: profile.wideTiling, edge: rings?.edge })
    terrain.material = loaded.material
    terrain.castShadow = terrain.receiveShadow = true
    // The rings are coarse (75 m): in a narrow gorge they float metres above the real floor.
    const detail = meshHeights(terrain)
    const far = groundAt
    groundAt = (x, z) => detail(x, z) ?? (far ? far(x, z) : 0)
    window.viewer.groundAt = groundAt
    const environment = await new HDRLoader().loadAsync(loaded.sky)
    environment.mapping = THREE.EquirectangularReflectionMapping
    scene.environment = environment
    scene.environmentIntensity = 0.45
  }
  // Indoors there is no terrain sky map: a neutral room environment for reflections and fill,
  // and a hemisphere light for the light bounced off floor and walls.
  if (extras.lighting?.environment === 'room') {
    const { RoomEnvironment } = await import('three/addons/environments/RoomEnvironment.js')
    scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture
    scene.environmentIntensity = extras.lighting.environmentIntensity ?? 0.5
  }
  if (extras.lighting?.hemisphere) scene.add(new THREE.HemisphereLight(...extras.lighting.hemisphere))
  // Lamps that light the room (high-bay fittings): point lights without shadows, a warm pool each.
  const lamps = extras.lighting?.lamps
  if (lamps) {
    for (const at of lamps.at) {
      const light = new THREE.PointLight(lamps.colour ?? '#ffe6c4', lamps.intensity ?? 30, lamps.distance ?? 0, 2)
      light.position.set(...at)
      scene.add(light)
    }
  }
  // A building interior needs no cascades: one shadow map fitted to it, [x0, y0, z0, x1, y1, z1].
  if (extras.lighting?.shadowBox) {
    const [x0, y0, z0, x1, y1, z1] = extras.lighting.shadowBox
    const centre = new THREE.Vector3((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    const radius = Math.hypot(x1 - x0, y1 - y0, z1 - z0) / 2
    delete sun.shadow.shadowNode // back to the plain shadow map (null would reach the shader)
    sun.target.position.copy(centre)
    sun.position.copy(sunDirection).multiplyScalar(radius * 2).add(centre)
    Object.assign(sun.shadow.camera, { left: -radius, right: radius, top: radius, bottom: -radius, near: 0.5, far: radius * 4 })
    sun.shadow.camera.updateProjectionMatrix()
    sun.shadow.mapSize.set(2048, 2048)
    sun.shadow.bias = -0.0003
    sun.shadow.normalBias = 0.02
  }
  if (extras.terrain) {
    const [x0, z0, x1, z1] = extras.terrain.extent
    bounds = [x0 + 300, z0 + 300, x1 - 300, z1 - 300]
  }
  scene.add(gltf.scene)
  gltf.scene.updateMatrixWorld(true)
  for (const lod of lods) {
    lod.object.geometry.computeBoundingSphere()
    const sphere = lod.object.geometry.boundingSphere.clone().applyMatrix4(lod.object.matrixWorld)
    lod.centre = sphere.center
    lod.radius = sphere.radius
  }
  gltfRoot = gltf.scene
  for (const label of extras.labels || []) tags.push(makeTag(label))
  fit()
  go('overview')
  renderer.setAnimationLoop(frame)
  if (!params.has('static')) listen(manifest.site)
  status.textContent = 'Sürükle: döndür · sağ tık: kaydır · tekerlek: yakınlaş · çift tık: odakla · tık: seç · V: yürü'
  if (!params.has('static')) api.connect(document.getElementById('agent'))
  host.dataset.ready = 'true'
  host.dataset.backend = renderer.backend.isWebGPUBackend ? 'webgpu' : 'webgl2'
}
// Live simulator feed from serve.py (`?static` turns it off), through the nature card (nature.js),
// which also shows the simulated time and sets the speed. A viewer served elsewhere has no
// /live: the first error closes the stream and the scene keeps its initial state.
function listen(site) {
  nature.listen(site)
}

start().catch(error => { console.error(error); status.textContent = 'Sahne açılamadı: ' + error.message })
