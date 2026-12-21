<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { BoxGeometry, Color, DirectionalLight, Fog, Group, HemisphereLight, Mesh, MeshStandardMaterial, PerspectiveCamera, Raycaster, Scene, Vector2, Vector3, WebGLRenderer } from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { disposeExterior, illustrativeExterior } from '../../atlas/exterior'
import { t } from '../../i18n'
import { zones, type Zone } from './sensors'
import { worldAnchors } from './yard'
import { stationSpots } from '../transformer/scene'

const props = defineProps<{ storage: boolean; view: Zone | 'overview'; irradiance?: number; stations?: { id: string; color: string }[] }>()
const emit = defineEmits<{ project: [points: Partial<Record<Zone, [number, number]>>]; failure: []; assembly: [zone: Zone];
  stations: [points: Record<string, [number, number]>]; station: [id: string] }>()
const host = ref<HTMLDivElement>()
let renderer: WebGLRenderer | undefined
let controls: OrbitControls | undefined
let resize: ResizeObserver | undefined
let body: Group | undefined
let paint = 0
const camera = new PerspectiveCamera(40, 1, .4, 1300)
const scene = new Scene()
const light = new DirectionalLight('#fff0d9', 2.3)
// The station transformers, each in its twin's verdict colour; their twin opens from the label or a double click.
const stationYard = new Group()
const pad = new BoxGeometry(4.2, .5, 3.6), tank = new BoxGeometry(2.6, 2.2, 1.7), fins = new BoxGeometry(2.4, 1.8, 2.5)
const concrete = new MeshStandardMaterial({ color: '#b8b5a9', roughness: 1 })
function placeStations() {
  for (const child of [...stationYard.children]) {
    stationYard.remove(child)
    child.traverse(o => { if (o instanceof Mesh && o.material !== concrete) o.material.dispose() })
  }
  const list = props.stations ?? []
  stationSpots(list.length).forEach(([x, z], i) => {
    const unit = new Group(), paint = new MeshStandardMaterial({ color: list[i].color, roughness: .55, metalness: .2 })
    unit.name = list[i].id; unit.position.set(x, 0, z)
    const base = new Mesh(pad, concrete); base.position.y = .25
    const body = new Mesh(tank, paint); body.position.y = 1.6
    const ribs = new Mesh(fins, paint); ribs.position.y = 1.5
    for (const m of [base, body, ribs]) { m.castShadow = true; m.receiveShadow = true }
    unit.add(base, body, ribs); stationYard.add(unit)
  })
  render()
}
function render() {
  cancelAnimationFrame(paint)
  paint = requestAnimationFrame(() => {
    if (!renderer) return
    light.intensity = props.irradiance === undefined ? 2.3 : .45 + 1.85 * Math.min(1, props.irradiance / 950)
    renderer.render(scene, camera)
    const points: Partial<Record<Zone, [number, number]>> = {}
    for (const zone of Object.keys(zones) as Zone[]) {
      const p = new Vector3(...worldAnchors[zone]).project(camera)
      if (p.z > -1 && p.z < 1 && Math.abs(p.x) < .87 && p.y < .65 && p.y > -.93)
        points[zone] = [(p.x + 1) * 50, (1 - p.y) * 50]
    }
    emit('project', points)
    const stations: Record<string, [number, number]> = {}
    for (const unit of stationYard.children) {
      const p = new Vector3(unit.position.x, 4.2, unit.position.z).project(camera)
      if (p.z > -1 && p.z < 1 && Math.abs(p.x) < .95 && Math.abs(p.y) < .95) stations[unit.name] = [(p.x + 1) * 50, (1 - p.y) * 50]
    }
    emit('stations', stations)
  })
}
function place() {
  if (!controls) return
  const overview = props.view === 'overview'
  const target = new Vector3(...(props.view === 'overview' ? [0, 1, 0] as const : worldAnchors[props.view]))
  const distance = Math.max(1, 1.6 / camera.aspect)
  controls.target.copy(target)
  camera.position.copy(target).add(new Vector3(...(overview ? [49, 89, 166] as const : [13, 11, 26] as const)).multiplyScalar(distance))
  controls.update()
  render()
}
function keyboard(event: KeyboardEvent) {
  if (!controls) return
  const offset = camera.position.clone().sub(controls.target)
  if (event.key === 'Home') place()
  else if (['+', '=', '-'].includes(event.key)) {
    offset.setLength(Math.max(controls.minDistance, Math.min(controls.maxDistance, offset.length() * (event.key === '-' ? 1.22 : .82))))
    camera.position.copy(controls.target).add(offset)
  } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    offset.applyAxisAngle(new Vector3(0, 1, 0), event.key === 'ArrowLeft' ? -.14 : .14)
    camera.position.copy(controls.target).add(offset)
  } else return
  event.preventDefault()
  controls.update(); render()
}
function openAt(event: MouseEvent) {
  if (!host.value || !body) return
  const rect = host.value.getBoundingClientRect()
  const cursor = new Vector2(2 * (event.clientX - rect.left) / rect.width - 1, 1 - 2 * (event.clientY - rect.top) / rect.height)
  const ray = new Raycaster()
  ray.setFromCamera(cursor, camera)
  const station = ray.intersectObject(stationYard)[0]
  if (station?.object.parent) { emit('station', station.object.parent.name); return }
  const hit = ray.intersectObject(body)[0]
  if (!hit || !['equipment', 'buildings'].includes(hit.object.parent?.name ?? '')) return
  // Classify an actual surface hit using the footprints of the five outdoor installations.
  const { x, z } = hit.point
  if (x >= -98 && x <= 49 && z >= -61 && z <= 18) emit('assembly','array')
  else if (x >= 4 && x <= 20 && z >= 24 && z <= 32) emit('assembly','inverter')
  else if (x >= 58 && x <= 94 && z >= -52 && z <= -12) emit('assembly','grid')
  else if (props.storage && x >= 49 && x <= 85 && z >= 44 && z <= 62) emit('assembly','storage')
  else if (x >= -63 && x <= -57 && z >= 47 && z <= 51) emit('assembly','weather')
}
function lost(event: Event) { event.preventDefault(); emit('failure') }
onMounted(() => {
  const el = host.value!
  try {
    renderer = new WebGLRenderer({ antialias: true, powerPreference: 'low-power' })
    renderer.setPixelRatio(Math.min(devicePixelRatio, 1.6))
    renderer.shadowMap.enabled = true
    renderer.domElement.addEventListener('webglcontextlost', lost)
    el.append(renderer.domElement)
    scene.background = new Color('#c7dbe3')
    scene.fog = new Fog('#c7dbe3', 300, 650)
    scene.add(new HemisphereLight('#f3f6fc', '#b29973', 1.55), light)
    light.position.set(-100, 140, 70); light.castShadow = true
    Object.assign(light.shadow.camera, { left: -140, right: 140, top: 120, bottom: -120, far: 440 })
    light.shadow.camera.updateProjectionMatrix()
    light.shadow.mapSize.set(1024, 1024); light.shadow.normalBias = .12
    body = illustrativeExterior('solar', { storage: props.storage, inspection: true, repaint: render }); scene.add(body, stationYard)
    placeStations()
    controls = new OrbitControls(camera, renderer.domElement)
    controls.minDistance = 6; controls.maxDistance = 420
    controls.maxPolarAngle = Math.PI * .48
    controls.addEventListener('change', render)
    const fit = () => {
      const { clientWidth: w, clientHeight: h } = el
      if (!w || !h || !renderer) return
      renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); render()
    }
    fit(); place()
    resize = new ResizeObserver(fit); resize.observe(el)
  } catch { emit('failure') }
})
watch(() => props.view, place)
watch(() => props.irradiance, render)
watch(() => JSON.stringify(props.stations ?? []), placeStations)
onBeforeUnmount(() => {
  resize?.disconnect(); controls?.dispose(); cancelAnimationFrame(paint)
  if (body) disposeExterior(body)
  for (const unit of stationYard.children) unit.traverse(o => { if (o instanceof Mesh && o.material !== concrete) o.material.dispose() })
  for (const g of [pad, tank, fins]) g.dispose()
  concrete.dispose()
  light.shadow.dispose()
  renderer?.domElement.removeEventListener('webglcontextlost', lost)
  renderer?.dispose(); renderer?.forceContextLoss(); renderer = undefined
})
</script>

<template>
  <div ref="host" class="orbit" tabindex="0" :aria-label="t('3B saha. Oklarla döndürün, artı ve eksiyle yakınlaştırın.')" @keydown="keyboard" @dblclick="openAt" />
</template>
<style scoped>
.orbit { position:absolute; inset:0; touch-action:none; }
.orbit :deep(canvas) { display:block; width:100%; height:100%; }
</style>
