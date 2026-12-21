<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { Box, BoxSelect, Focus, Layers3, Minus, Plus, ScanLine, UnfoldVertical } from 'lucide-vue-next'
import {
  ACESFilmicToneMapping,
  Box3,
  CanvasTexture,
  Color,
  DirectionalLight,
  EquirectangularReflectionMapping,
  GridHelper,
  type Group,
  HemisphereLight,
  InstancedMesh,
  Mesh,
  type MeshStandardMaterial,
  MeshPhysicalMaterial,
  type Object3D,
  PCFSoftShadowMap,
  PerspectiveCamera,
  PlaneGeometry,
  PMREMGenerator,
  Raycaster,
  Scene,
  ShadowMaterial,
  Spherical,
  SRGBColorSpace,
  Vector2,
  Vector3,
  WebGLRenderer,
  type WebGLRenderTarget,
} from 'three'
import { RGBELoader } from 'three/addons/loaders/RGBELoader.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { number } from '../../api'
import { t } from '../../i18n'
import { disposeExterior } from '../../atlas/exterior'
import { assemblyFiles, partNames } from './assemblies'
import { equipmentFinishes } from './equipmentMaterials'
import workshopLight from './media/inspection-light.hdr?url'
import type { SensorId } from './model'
import reference from './reference.json'
import { formatReading, sensors, zones, type Zone } from './sensors'

const props = defineProps<{
  zone: Zone
  selected: SensorId
  channelIds: SensorId[]
  labels: boolean
  internal: boolean
  simulation: boolean
  values: Partial<Record<SensorId, number | null>>
}>()
const emit = defineEmits<{ select: [id: SensorId]; failure: []; internal: [enabled: boolean] }>()
const styles = [
  { id: 'closed', label: 'Birleşik model', icon: Box },
  { id: 'cutaway', label: 'Kesit', icon: ScanLine },
  { id: 'exploded', label: 'Ayrılmış görünüm', icon: Layers3 },
  { id: 'isolated', label: 'Tek parça', icon: BoxSelect },
  { id: 'section', label: 'İç yapı', icon: UnfoldVertical },
] as const
type AssemblyStyle = (typeof styles)[number]['id']
type Part = { group: Object3D; meshes: Mesh[]; offset: Vector3; sensor?: SensorId; anchor?: Object3D }
type Pin = { id: SensorId; x: number; y: number; left: boolean; labelY: number }
type Layer = { id: string; label: string; group: Object3D; travel: Vector3; point: Vector3; direction?: Vector3 }
type Section = {
  root: Object3D
  owner: Object3D
  sensor: SensorId
  home: Vector3
  direction: Vector3
  service: Vector3
  layers: Layer[]
  title: string
  anchor?: Object3D
}
type LayerPin = { id: string; label: string; x: number; y: number; labelY: number }
const layerPins = shallowRef<LayerPin[]>([])
const section = shallowRef<Section>()
const focusedLayer = ref(''),
  spacing = ref(64),
  lightSource = ref<'loading' | 'hdr' | 'studio'>('loading')
const style = ref<Exclude<AssemblyStyle, 'section'>>('cutaway'),
  explosion = ref(75)
const host = ref<HTMLDivElement>(),
  ready = ref(false),
  pins = shallowRef<Pin[]>([])
const layout = computed<AssemblyStyle>(() => (props.internal ? 'section' : style.value))
const canIsolate = computed(() => props.channelIds.includes(props.selected) && !!partNames[props.selected])
const scene = new Scene(),
  camera = new PerspectiveCamera(34, 1, 0.002, 100)
const ray = new Raycaster(),
  pointer = new Vector2()
const bounds = new Box3(),
  center = new Vector3()
const cameraAngles: Record<Zone, [number, number, number]> = {
  array: [0.34, 0.88, 1],
  inverter: [0.33, 0.22, 1],
  grid: [0.59, 0.36, 1],
  storage: [0.34, 0.22, 1],
  weather: [0.38, 0.25, 1],
}
const barOn = new Color('#66d4b0'),
  barOff = new Color('#374c53')
let chargeSegments: InstancedMesh | undefined, oilPointer: Object3D | undefined
let renderer: WebGLRenderer | undefined,
  controls: OrbitControls | undefined,
  environment: WebGLRenderTarget | undefined
let geometry: Group | undefined,
  parts: Part[] = [],
  pickables: Mesh[] = [],
  blockers: Mesh[] = []
let frameId = 0,
  resize: ResizeObserver | undefined,
  request: AbortController | undefined
let floor: Mesh<PlaneGeometry, ShadowMaterial> | undefined,
  grid: GridHelper | undefined,
  key: DirectionalLight | undefined
let pointerDown: { x: number; y: number; id: number } | undefined
let backdrop: CanvasTexture | undefined
const gltf = new GLTFLoader()
const normalCell = new Color(0x223f61),
  shadedCell = new Color(0x0a1725)
const normalSink = new Color(0xb4c1c4),
  warmSink = new Color(0xe68c48)
let cellMaterial: MeshStandardMaterial | undefined, sinkMaterial: MeshStandardMaterial | undefined
const shade = computed(() => {
  const a = props.values.stringA,
    b = props.values.stringB
  return props.simulation && props.zone === 'array' && a != null && a > 0 && b != null
    ? Math.max(0, Math.min(1, 1 - b / a))
    : 0
})
const heat = computed(() =>
  props.simulation && props.zone === 'inverter' && props.values.sink != null
    ? Math.min(1, Math.max(0, (props.values.sink - reference.inspection.deratingStartC) / 28))
    : 0
)

function spaceLabels<T extends { y: number; labelY: number }>(points: T[]) {
  points.sort((a, b) => a.y - b.y)
  const gap = Math.min(23, Math.max(13, 4300 / Math.max(1, host.value?.clientHeight ?? 400)))
  let last = 12 - gap
  for (const pin of points) {
    pin.labelY = Math.max(last + gap, Math.min(85, pin.y))
    last = pin.labelY
  }
  for (let i = points.length - 1; i >= 0; i--)
    points[i].labelY = Math.min(points[i].labelY, i === points.length - 1 ? 85 : points[i + 1].labelY - gap)
}
function project() {
  if (!props.labels || !geometry) {
    pins.value = []
    layerPins.value = []
    return
  }
  const projected: Pin[] = []
  for (const part of parts) {
    if (!part.sensor || !part.anchor || !part.group.visible || !props.channelIds.includes(part.sensor)) continue
    let anchor = part.anchor
    if (props.internal) {
      const detail = section.value
      if (part.sensor !== detail?.sensor || !detail.anchor || !detail.anchor.parent?.visible) continue
      anchor = detail.anchor
    }
    const world = anchor.getWorldPosition(new Vector3()),
      ndc = world.clone().project(camera)
    if (Math.abs(ndc.x) > 0.97 || Math.abs(ndc.y) > 0.94 || ndc.z < -1 || ndc.z > 1) continue
    ray.set(camera.position, world.clone().sub(camera.position).normalize())
    ray.far = camera.position.distanceTo(world) - 0.045
    if (ray.intersectObjects(blockers, false).length) continue
    projected.push({
      id: part.sensor,
      x: (ndc.x + 1) * 50,
      y: (1 - ndc.y) * 50,
      left: !props.internal && ndc.x < 0,
      labelY: 0,
    })
  }
  for (const left of [false, true]) spaceLabels(projected.filter((p) => p.left === left))
  const callouts: LayerPin[] = []
  if (props.internal && !focusedLayer.value && section.value) {
    for (const layer of section.value.layers) {
      const ndc = layer.group.localToWorld(layer.point.clone()).project(camera)
      if (ndc.z < -1 || ndc.z > 1 || Math.abs(ndc.x) > 0.98 || Math.abs(ndc.y) > 0.95) continue
      callouts.push({ id: layer.id, label: layer.label, x: (ndc.x + 1) * 50, y: (1 - ndc.y) * 50, labelY: 0 })
    }
    spaceLabels(callouts)
  }
  layerPins.value = callouts
  pins.value = projected
}
function draw() {
  if (!renderer || frameId) return
  frameId = requestAnimationFrame(() => {
    frameId = 0
    if (!renderer) return
    const annotated = props.internal && props.labels && !focusedLayer.value
    const offset = annotated
      ? -0.13 * camera.getFilmWidth() * Math.tan((camera.fov * Math.PI) / 360) * camera.aspect
      : 0
    if (offset !== camera.filmOffset) {
      camera.filmOffset = offset
      camera.updateProjectionMatrix()
    }
    renderer.render(scene, camera)
    project()
  })
}
function fit(keepAngle = false) {
  if (!controls || !geometry) return
  bounds.makeEmpty()
  const subjects =
    props.internal && section.value ? section.value.layers.map((l) => l.group) : parts.map((p) => p.group)
  for (const group of subjects) if (group.visible) bounds.union(new Box3().setFromObject(group))
  if (bounds.isEmpty()) return
  bounds.getCenter(center)
  controls.maxPolarAngle = props.internal ? Math.PI - 0.025 : Math.PI * 0.485
  const layerCamera = section.value?.layers.find((l) => l.id === focusedLayer.value)?.direction
  const direction = keepAngle
    ? camera.position.clone().sub(controls.target).normalize()
    : props.internal && section.value
      ? (layerCamera ?? section.value.direction)
      : new Vector3(...cameraAngles[props.zone]).normalize()
  const size = bounds.getSize(new Vector3())
  controls.minDistance = props.internal ? Math.max(0.018, size.length() * 0.08) : 0.3
  if (floor && grid) {
    const base = props.internal ? bounds.min.y - Math.min(0.06, size.y * 0.1) : -0.012
    floor.position.y = base
    grid.position.y = base + 0.001
    grid.visible = !props.internal
  }
  const right = new Vector3().crossVectors(camera.up, direction).normalize()
  const up = new Vector3().crossVectors(direction, right)
  if (key) {
    const radius = Math.max(0.08, size.length() * 0.87)
    key.target.position.copy(center)
    key.position.copy(center).addScaledVector(new Vector3(-0.68, 1, 0.76), radius * 3.2)
    Object.assign(key.shadow.camera, {
      left: -radius,
      right: radius,
      top: radius,
      bottom: -radius,
      near: 0.01,
      far: radius * 8,
    })
    key.shadow.camera.updateProjectionMatrix()
    key.shadow.normalBias = Math.min(0.002, radius * 0.0013)
  }
  const tanY = Math.tan((camera.fov * Math.PI) / 360)
  let distance = props.internal ? 0.03 : 0.65
  for (const x of [bounds.min.x, bounds.max.x])
    for (const y of [bounds.min.y, bounds.max.y])
      for (const z of [bounds.min.z, bounds.max.z]) {
        const relative = new Vector3(x, y, z).sub(center),
          depth = relative.dot(direction)
        distance = Math.max(
          distance,
          depth + (1.26 * Math.abs(relative.dot(right))) / (tanY * camera.aspect),
          depth + (1.18 * Math.abs(relative.dot(up))) / tanY
        )
      }
  controls.target.copy(center)
  camera.position.copy(center).addScaledVector(direction, distance)
  controls.update()
  draw()
}
function appearance() {
  for (const part of parts)
    for (const mesh of part.meshes) {
      const mat = mesh.material as MeshStandardMaterial
      if (mat.emissive)
        mat.emissive.setHex(
          part.sensor === props.selected && props.channelIds.includes(props.selected) ? 0x102029 : 0
        )
    }
  if (oilPointer) {
    const oil = props.values.oil,
      dial = oilPointer.userData.dial
    oilPointer.visible = oil != null
    if (oil != null)
      oilPointer.rotation.z = (0.5 - Math.max(0, Math.min(1, (oil - dial.min) / (dial.max - dial.min)))) * dial.sweep
  }
  if (chargeSegments) {
    const soc = props.values.soc
    const active = soc == null ? 0 : Math.round((chargeSegments.count * Math.max(0, Math.min(100, soc))) / 100)
    for (let i = 0; i < chargeSegments.count; i++) chargeSegments.setColorAt(i, i < active ? barOn : barOff)
    if (chargeSegments.instanceColor) chargeSegments.instanceColor.needsUpdate = true
  }
  cellMaterial?.color.copy(normalCell).lerp(shadedCell, shade.value)
  sinkMaterial?.color.copy(normalSink).lerp(warmSink, heat.value)
  draw()
}
function chooseLayout(id: AssemblyStyle) {
  if (id === 'section') {
    if (!props.internal) emit('internal', true)
    return
  }
  style.value = id
  if (props.internal) emit('internal', false)
}

function arrange(reframe = true) {
  if (!geometry) return
  const modelStyle = layout.value,
    inside = modelStyle === 'section',
    detail = section.value
  const amount = modelStyle === 'exploded' ? explosion.value / 100 : 0
  if (detail) {
    for (const child of detail.owner.children) child.visible = !inside || child === detail.root
    // The service position pulls a real rack drawer out along its rails in the cutaway.
    detail.root.position.copy(detail.home)
    if (modelStyle === 'cutaway' || modelStyle === 'exploded') detail.root.position.add(detail.service)
    for (const layer of detail.layers) {
      layer.group.visible = !inside || !focusedLayer.value || focusedLayer.value === layer.id
      layer.group.position.copy(layer.travel).multiplyScalar(inside && !focusedLayer.value ? spacing.value / 100 : 0)
    }
  }
  pickables = []
  blockers = []
  for (const part of parts) {
    const isCover = part.group.name === 'cover'
    part.group.visible = inside
      ? part.group === detail?.owner
      : modelStyle === 'isolated'
        ? part.sensor === props.selected
        : !isCover || modelStyle !== 'cutaway'
    part.group.position.copy(part.offset).multiplyScalar(amount)
    if (isCover) part.group.rotation.y = amount * 0.52
    if (!part.group.visible) continue
    part.group.traverseVisible((node) => {
      if (!(node instanceof Mesh)) return
      pickables.push(node)
      if (isCover || part.group.name === 'chassis') blockers.push(node)
    })
  }
  geometry.updateMatrixWorld(true)
  if (reframe) fit()
  appearance()
}
function clearModel() {
  ready.value = false
  pins.value = []
  layerPins.value = []
  parts = []
  section.value = undefined
  pickables = []
  blockers = []
  cellMaterial = undefined
  sinkMaterial = undefined
  chargeSegments = undefined
  oilPointer = undefined
  if (geometry) {
    scene.remove(geometry)
    disposeExterior(geometry)
    geometry = undefined
  }
  draw()
}
async function load() {
  if (!renderer) return
  request?.abort()
  const token = new AbortController()
  request = token
  clearModel()
  style.value = 'cutaway'
  explosion.value = 75
  focusedLayer.value = ''
  spacing.value = 64
  try {
    const response = await fetch(assemblyFiles[props.zone], { signal: token.signal })
    if (!response.ok) throw new Error('GLB ' + response.status)
    const asset = await gltf.parseAsync(await response.arrayBuffer(), '')
    if (token.signal.aborted) {
      disposeExterior(asset.scene)
      return
    }
    const root = asset.scene.getObjectByName(props.zone)
    if (!root) {
      disposeExterior(asset.scene)
      throw new Error('Assembly root')
    }
    geometry = asset.scene
    scene.add(geometry)
    // Each logical part owns its material copies, so highlighting or shading never spills to a neighbour.
    const originals = new Set<MeshStandardMaterial>()
    const finish = equipmentFinishes(renderer.capabilities.getMaxAnisotropy())
    parts = root.children.map((group) => {
      const sensor = group.userData.sensor as SensorId | undefined,
        meshes: Mesh[] = []
      const materials = new Map<MeshStandardMaterial, MeshStandardMaterial>()
      group.traverse((obj) => {
        if (!(obj instanceof Mesh)) return
        const original = obj.material as MeshStandardMaterial
        originals.add(original)
        if (!materials.has(original)) {
          const copy = original.clone()
          finish(copy)
          materials.set(original, copy)
        }
        const material = materials.get(original)!
        obj.material = material
        obj.castShadow =
          !material.transparent && !(material instanceof MeshPhysicalMaterial && material.transmission > 0)
        obj.receiveShadow = true
        obj.userData.sensor = sensor
        meshes.push(obj)
        if (sensor === 'soc' && material.name === 'socbar' && obj instanceof InstancedMesh) chargeSegments = obj
        if (sensor === 'stringB' && material.name === 'cell') cellMaterial = material
        if (sensor === 'sink' && material.name === 'sink') sinkMaterial = material
      })
      return {
        group,
        meshes,
        offset: new Vector3().fromArray(group.userData.explode),
        sensor,
        anchor: sensor ? group.getObjectByName('anchor_' + sensor) : undefined,
      }
    })
    for (const material of originals) material.dispose()
    const interior = root.getObjectByName('inner_section')
    if (interior?.parent && interior.userData.section) {
      const spec = interior.userData.section
      section.value = {
        root: interior,
        owner: interior.parent,
        sensor: interior.parent.userData.sensor,
        title: spec.title,
        home: interior.position.clone(),
        direction: new Vector3().fromArray(spec.direction).normalize(),
        service: new Vector3().fromArray(spec.service),
        anchor: interior.getObjectByName('section_anchor'),
        layers: interior.children.map((group) => ({
          group,
          id: group.userData.layer.id,
          label: group.userData.layer.label,
          travel: new Vector3().fromArray(group.userData.layer.travel),
          point: new Vector3().fromArray(group.userData.layer.point),
          direction: group.userData.layer.direction
            ? new Vector3().fromArray(group.userData.layer.direction).normalize()
            : undefined,
        })),
      }
    }
    oilPointer = root.getObjectByName('oil_pointer')
    ready.value = true
    arrange()
  } catch {
    if (!token.signal.aborted) emit('failure')
  }
}
function zoom(factor: number) {
  if (!controls) return
  const delta = camera.position.clone().sub(controls.target)
  delta.setLength(Math.max(controls.minDistance, Math.min(controls.maxDistance, delta.length() * factor)))
  camera.position.copy(controls.target).add(delta)
  controls.update()
  draw()
}
function keys(event: KeyboardEvent) {
  if (!controls) return
  if (event.key === 'Escape' && props.internal && focusedLayer.value) focusedLayer.value = ''
  else if (event.key === 'Home') fit()
  else if (['+', '=', '-'].includes(event.key)) zoom(event.key === '-' ? 1.22 : 0.82)
  else if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(event.key)) {
    const pos = new Spherical().setFromVector3(camera.position.clone().sub(controls.target))
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') pos.theta += event.key === 'ArrowLeft' ? -0.12 : 0.12
    else
      pos.phi = Math.max(0.08, Math.min(controls.maxPolarAngle, pos.phi + (event.key === 'ArrowUp' ? -0.12 : 0.12)))
    camera.position.copy(controls.target).add(new Vector3().setFromSpherical(pos))
    controls.update()
  } else return
  event.preventDefault()
}
function startPick(e: PointerEvent) {
  pointerDown = e.isPrimary && e.button === 0 ? { x: e.clientX, y: e.clientY, id: e.pointerId } : undefined
}
function endPick(e: PointerEvent) {
  const start = pointerDown
  pointerDown = undefined
  if (!start || !ready.value || e.pointerId !== start.id || Math.hypot(e.clientX - start.x, e.clientY - start.y) > 5)
    return
  const r = host.value!.getBoundingClientRect()
  pointer.set(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2)
  ray.far = Infinity
  ray.setFromCamera(pointer, camera)
  const hit = ray.intersectObjects(pickables, false)[0]?.object
  if (props.internal) {
    let node: Object3D | null | undefined = hit
    while (node && !node.userData.layer) node = node.parent
    if (node) focusedLayer.value = node.userData.layer.id
    return
  }
  const id = hit?.userData.sensor as SensorId | undefined
  if (id && props.channelIds.includes(id)) emit('select', id)
}
function lost(e: Event) {
  e.preventDefault()
  emit('failure')
}
onMounted(() => {
  try {
    const el = host.value!
    renderer = new WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'low-power' })
    renderer.setPixelRatio(Math.min(devicePixelRatio, 1.6))
    renderer.setClearColor(0, 0)
    renderer.transmissionResolutionScale = 0.55
    const sheet = document.createElement('canvas')
    sheet.width = sheet.height = 128
    const brush = sheet.getContext('2d')!
    const gradient = brush.createLinearGradient(12, 0, 109, 128)
    gradient.addColorStop(0, '#e5ebee')
    gradient.addColorStop(0.52, '#c9d5db')
    gradient.addColorStop(1, '#adbec9')
    brush.fillStyle = gradient
    brush.fillRect(0, 0, 128, 128)
    backdrop = new CanvasTexture(sheet)
    backdrop.colorSpace = SRGBColorSpace
    scene.background = backdrop
    renderer.toneMapping = ACESFilmicToneMapping
    renderer.shadowMap.enabled = true
    renderer.shadowMap.type = PCFSoftShadowMap
    el.append(renderer.domElement)
    renderer.domElement.addEventListener('webglcontextlost', lost)
    const gl = renderer
    new RGBELoader().load(
      workshopLight,
      (texture) => {
        if (renderer !== gl) {
          texture.dispose()
          return
        }
        texture.mapping = EquirectangularReflectionMapping
        const generator = new PMREMGenerator(gl)
        environment = generator.fromEquirectangular(texture)
        scene.environment = environment.texture
        texture.dispose()
        generator.dispose()
        lightSource.value = 'hdr'
        draw()
      },
      undefined,
      () => {
        if (renderer !== gl) return
        const generator = new PMREMGenerator(gl),
          room = new RoomEnvironment()
        environment = generator.fromScene(room, 0.04)
        scene.environment = environment.texture
        room.dispose()
        generator.dispose()
        lightSource.value = 'studio'
        draw()
      }
    )
    scene.environmentIntensity = 1.05
    scene.environmentRotation.y = 0.62
    scene.add(new HemisphereLight('#f3f7fc', '#b9aaa0', 0.62))
    key = new DirectionalLight('#fff2d9', 2.15)
    key.position.set(-3, 6, 4)
    key.castShadow = true
    Object.assign(key.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, far: 20 })
    key.shadow.camera.updateProjectionMatrix()
    key.shadow.mapSize.set(1024, 1024)
    key.shadow.normalBias = 0.0018
    key.shadow.bias = -0.00008
    scene.add(key, key.target)
    const rim = new DirectionalLight('#c0d9ed', 0.74)
    rim.position.set(4, 3, -3)
    scene.add(rim)
    floor = new Mesh(new PlaneGeometry(80, 80), new ShadowMaterial({ opacity: 0.18 }))
    floor.rotation.x = -Math.PI / 2
    floor.position.y = -0.012
    floor.receiveShadow = true
    scene.add(floor)
    grid = new GridHelper(24, 48, 0x748a98, 0x8ca2ad)
    grid.material.transparent = true
    grid.material.opacity = 0.17
    grid.position.y = -0.008
    scene.add(grid)
    controls = new OrbitControls(camera, renderer.domElement)
    controls.enablePan = true
    controls.minDistance = 0.3
    controls.maxDistance = 22
    controls.maxPolarAngle = Math.PI * 0.485
    controls.addEventListener('change', draw)
    let priorAspect = 0
    function size() {
      if (!renderer || !el.clientWidth || !el.clientHeight) return
      renderer.setSize(el.clientWidth, el.clientHeight)
      camera.aspect = el.clientWidth / el.clientHeight
      camera.updateProjectionMatrix()
      if (Math.abs(camera.aspect - priorAspect) > 0.25) fit()
      priorAspect = camera.aspect
      draw()
    }
    size()
    resize = new ResizeObserver(size)
    resize.observe(el)
    void load()
  } catch {
    emit('failure')
  }
})
watch(() => props.zone, load)
watch(layout, () => {
  focusedLayer.value = ''
  arrange()
})
watch(focusedLayer, () => {
  if (props.internal) arrange()
})
watch(spacing, () => {
  if (props.internal) {
    arrange(false)
    fit(true)
  }
})
watch(explosion, () => arrange(false))
watch(
  () => props.selected,
  () => {
    if (layout.value === 'isolated') {
      if (canIsolate.value) arrange()
      else style.value = 'cutaway'
    } else appearance()
  }
)
watch(
  [
    shade,
    heat,
    () => (props.zone === 'storage' ? props.values.soc : null),
    () => (props.zone === 'grid' ? props.values.oil : null),
  ],
  appearance
)
watch(canIsolate, (allowed) => {
  if (!allowed && layout.value === 'isolated') style.value = 'cutaway'
})
watch([() => props.labels, () => props.channelIds], draw)
onBeforeUnmount(() => {
  request?.abort()
  resize?.disconnect()
  controls?.dispose()
  clearModel()
  cancelAnimationFrame(frameId)
  key?.shadow.dispose()
  floor?.geometry.dispose()
  floor?.material.dispose()
  grid?.dispose()
  environment?.dispose()
  backdrop?.dispose()
  renderer?.domElement.removeEventListener('webglcontextlost', lost)
  renderer?.dispose()
  renderer?.forceContextLoss()
  renderer = undefined
})
</script>

<template>
  <section
    class="assembly"
    :aria-label="t('3B ekipman')"
    :data-assembly="zone"
    :data-state="ready ? 'ready' : 'loading'"
    :data-layout="layout"
    :data-lighting="lightSource"
    :data-layer="internal ? focusedLayer || 'all' : undefined"
  >
    <div class="assembly-stage">
      <div
        ref="host"
        class="assembly-canvas"
        tabindex="0"
        :aria-label="t('Parçayı seçmek için tıklayın. Ok tuşlarıyla döndürün, artı ve eksiyle yakınlaştırın.')"
        @keydown="keys"
        @pointerdown.capture="startPick"
        @pointerup.capture="endPick"
        @pointercancel="pointerDown = undefined"
      />
      <span v-if="!ready" class="loading" role="status">{{ t('3B ekipman yükleniyor…') }}</span>
      <svg
        v-if="pins.length || layerPins.length"
        class="leaders"
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        <path
          v-for="p in pins"
          :key="p.id"
          :class="{ active: p.id === selected }"
          :d="
            'M ' +
            (p.left ? 8 : 92) +
            ' ' +
            p.labelY +
            ' L ' +
            (p.left ? 21 : 79) +
            ' ' +
            p.labelY +
            ' L ' +
            p.x +
            ' ' +
            p.y
          "
        />
        <path
          v-for="pin in layerPins"
          :key="pin.id"
          class="mechanical"
          :d="'M 12 ' + pin.labelY + ' L 27 ' + pin.labelY + ' L ' + pin.x + ' ' + pin.y"
        />
      </svg>
      <template v-for="pin in layerPins" :key="pin.id">
        <i
          class="layer-dot"
          :data-layer-dot="pin.id"
          aria-hidden="true"
          :style="{ left: pin.x + '%', top: pin.y + '%' }"
        />
        <button
          type="button"
          class="layer-label"
          :data-layer-label="pin.id"
          :style="{ top: pin.labelY + '%' }"
          @click="focusedLayer = pin.id"
        >
          {{ t(pin.label) }}
        </button>
      </template>
      <template v-for="p in pins" :key="p.id">
        <i
          class="anchor"
          :data-anchor="p.id"
          :class="{ active: p.id === selected }"
          :style="{ left: p.x + '%', top: p.y + '%' }"
          aria-hidden="true"
        />
        <button
          type="button"
          class="part-pin"
          :class="{ left: p.left }"
          :style="{ top: p.labelY + '%' }"
          :aria-pressed="p.id === selected"
          :data-pin="p.id"
          :aria-label="sensors[p.id].tag + ' · ' + t(sensors[p.id].label)"
          @click="emit('select', p.id)"
        >
          <code>{{ sensors[p.id].tag }}</code
          ><b
            >{{ formatReading(p.id, values[p.id]) }} <small>{{ sensors[p.id].unit }}</small></b
          >
        </button>
      </template>
      <div class="model-caption">
        {{ t('Temsili 3B model') }} · {{ t(internal && section ? section.title : zones[zone]) }}
      </div>
      <div class="camera-buttons">
        <button type="button" :aria-label="t('Yakınlaştır')" @click="zoom(0.8)"><Plus :size="15" /></button>
        <button type="button" :aria-label="t('Uzaklaştır')" @click="zoom(1.25)"><Minus :size="15" /></button>
        <button type="button" :aria-label="t('Modeli ortala')" @click="fit()"><Focus :size="15" /></button>
      </div>
    </div>
    <div class="assembly-controls" role="group" :aria-label="t('Model katmanları')">
      <button
        v-for="entry in styles"
        :key="entry.id"
        type="button"
        :data-layout-choice="entry.id"
        :aria-pressed="entry.id === layout"
        :disabled="!ready || (entry.id === 'isolated' && !canIsolate) || (entry.id === 'section' && !section)"
        @click="chooseLayout(entry.id)"
      >
        <component :is="entry.icon" :size="14" />{{ t(entry.label) }}
      </button>
    </div>
    <div v-if="internal && section" class="section-controls">
      <label
        >{{ t('İç katman')
        }}<select v-model="focusedLayer">
          <option value="">{{ t('Tüm katmanlar') }}</option>
          <option v-for="layer in section.layers" :key="layer.id" :value="layer.id">{{ t(layer.label) }}</option>
        </select></label
      >
      <label v-if="!focusedLayer" class="spread"
        >{{ t('Katman açıklığı') }}<input v-model.number="spacing" type="range" min="0" max="100" step="1" /><output
          >{{ spacing }}%</output
        ></label
      >
    </div>
    <label v-if="layout === 'exploded'" class="spread"
      >{{ t('Parça aralığı') }}<input v-model.number="explosion" type="range" min="0" max="100" step="1" /><output
        >{{ explosion }}%</output
      ></label
    >
    <p v-if="layout === 'closed'" class="part-note">{{ t('İç parçaları görmek için kesiti açın.') }}</p>
    <p v-else-if="canIsolate && (!internal || selected === section?.sensor)" class="part-note">
      <b>{{ sensors[selected].tag }}</b> · {{ t(partNames[selected]!) }}
      <span v-if="shade > 0.01"> · {{ t('Modellenen B dizisi akım kaybı') }} {{ number(shade * 100) }}%</span>
      <span v-if="heat > 0"> · {{ t('Modellenen soğutucu sıcaklığı') }} {{ number(values.sink) }} °C</span>
    </p>
  </section>
</template>
<style scoped>
.layer-label {
  position: absolute;
  left: 1.7%;
  transform: translateY(-50%);
  max-width: 23%;
  min-height: 0;
  text-align: left;
  padding: 4px 7px;
  line-height: 1.23;
  font-size: var(--text-xs);
  color: #193545;
  background: #f4f8f9ee;
  border: 1px solid #8da2ae;
  border-radius: 4px;
  box-shadow: 0 1px 3px #15283516;
}
.layer-label:hover,
.layer-label:focus-visible {
  background: white;
  border-color: #277fa7;
}
.layer-dot {
  position: absolute;
  pointer-events: none;
  width: 5px;
  height: 5px;
  transform: translate(-50%, -50%);
  border-radius: 50%;
  background: #64818e;
  border: 1px solid #eff6f7;
}
.leaders path.mechanical {
  stroke: #72858e;
  stroke-width: 0.9;
}
@media (max-width: 600px) {
  .layer-label {
    font-size: var(--text-2xs);
    padding: 3px 4px;
    max-width: 26%;
  }
}
.section-controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 16px;
  margin-top: 8px;
}
.section-controls label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-sm);
  color: var(--dim);
}
.section-controls .spread {
  margin: 0;
}
.section-controls select {
  max-width: 100%;
  font-size: var(--text-sm);
  min-height: 28px;
}
.section-controls input {
  max-width: 130px;
}
.assembly-stage {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  aspect-ratio: 1.82;
  min-height: 220px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: radial-gradient(ellipse at 38% 25%, #f4f7f8 4%, #e3ebee 54%, #beced5 100%);
}
.assembly-canvas,
.leaders {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.assembly-canvas {
  touch-action: none;
  cursor: grab;
}
.assembly-canvas:active {
  cursor: grabbing;
}
.assembly-canvas :deep(canvas) {
  display: block;
  width: 100%;
  height: 100%;
}
.leaders,
.anchor,
.model-caption {
  pointer-events: none;
}
.leaders path {
  fill: none;
  stroke: #435e6e;
  stroke-width: 1;
  vector-effect: non-scaling-stroke;
}
.leaders .active {
  stroke: #126599;
  stroke-width: 1.6;
}
.anchor {
  position: absolute;
  width: 7px;
  height: 7px;
  border: 1px solid white;
  border-radius: 50%;
  background: #405d6b;
  transform: translate(-50%, -50%);
}
.anchor.active {
  background: #1377a9;
}
.part-pin {
  position: absolute;
  right: 2%;
  transform: translateY(-50%);
  display: grid;
  gap: 1px;
  min-height: 0;
  text-align: left;
  padding: 5px 8px;
  color: #f2f7fa;
  background: #203440f5;
  border: 1px solid #8c9fa6;
  border-radius: 4px;
  box-shadow: 0 2px 5px #15283535;
}
.part-pin.left {
  left: 2%;
  right: auto;
}
.part-pin[aria-pressed='true'],
.part-pin:hover {
  background: #07486c;
  color: white;
  border-color: #c3e4fa;
}
.part-pin code {
  font:
    600 var(--text-sm)/1.2 ui-monospace,
    monospace;
  color: inherit;
}
.part-pin b {
  font: 650 var(--text-md)/1.2 var(--heading-font);
  color: inherit;
}
.part-pin small {
  font-size: var(--text-2xs);
  font-weight: 450;
}
.model-caption,
.loading {
  position: absolute;
  left: 9px;
  bottom: 9px;
  font-size: var(--text-2xs);
  background: #243845e8;
  color: white;
  border-radius: 3px;
  padding: 3px 7px;
}
.loading {
  bottom: auto;
  top: 12px;
  left: 12px;
}
.camera-buttons {
  position: absolute;
  bottom: 8px;
  right: 8px;
  display: flex;
  gap: 3px;
}
.camera-buttons button {
  min-height: 27px;
  padding: 4px 6px;
  background: #f5f9faef;
  color: #233b48;
  border-color: #aebcc3;
}
.assembly-controls,
.spread {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  margin-top: 8px;
}
.assembly-controls button {
  min-height: 29px;
  font-size: var(--text-sm);
  padding: 4px 8px;
  background: var(--panel);
  color: var(--dim);
}
.assembly-controls button[aria-pressed='true'] {
  color: var(--accent);
  background: var(--tint);
  border-color: var(--tint-border);
}
.spread,
.part-note {
  font-size: var(--text-sm);
  color: var(--dim);
}
.spread input {
  max-width: 190px;
  min-height: 17px;
  accent-color: var(--action);
  padding: 0;
}
.part-note {
  margin: 6px 1px 0;
  line-height: 1.5;
}
.part-note b {
  font:
    600 var(--text-sm) ui-monospace,
    monospace;
  color: var(--text);
}
@media (max-width: 600px) {
  .assembly-stage {
    aspect-ratio: 1.28;
    min-height: 205px;
  }
  .part-pin {
    padding: 3px 5px;
  }
  .part-pin code {
    font-size: var(--text-2xs);
  }
  .part-pin b {
    font-size: var(--text-sm);
  }
  .model-caption {
    font-size: var(--text-2xs);
    bottom: 6px;
    left: 5px;
  }
  .assembly-controls {
    gap: 3px;
  }
  .assembly-controls button {
    font-size: var(--text-xs);
    padding: 3px 6px;
  }
}
</style>
