<script setup lang="ts">
import { theme } from '../preferences'
import { t } from '../i18n'
import { sitePath } from '../api'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Box3, Color, DirectionalLight, HemisphereLight, type Material, Mesh, PerspectiveCamera, Raycaster, Scene, Vector2, Vector3, WebGLRenderer } from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'

const props = defineProps<{ viewpoint: string; equipment: string; allowed: string[]; graphics: string }>()
const emit = defineEmits<{ select: [id: string]; failure: [message: string] }>()
const element = ref<HTMLElement>()
const ready = ref(false)
let renderer: WebGLRenderer | undefined
let resize: ResizeObserver | undefined
let destroyed = false
let frame = 0
let yaw = 0
let pitch = 0
let previous = 0
let drag: { x: number; y: number; startX: number; startY: number } | null = null
const pressed = new Set<string>()
const scene = new Scene()
const camera = new PerspectiveCamera(60, 1, .14, 130)
const target = new Vector3()
const raycaster = new Raycaster()
const pointer = new Vector2()
const meshesById = new Map<string, Mesh[]>()
const colliders: Box3[] = []
const decorative: Mesh[] = []
let highlighted = new Set<Material>()
const stops: Record<string, { at: [number,number,number]; look: [number,number,number] }> = {
  approach: { at: [7.78,1.69,15], look: [7.78,1.69,-1.5] },
  hall: { at: [8.4,1.69,5.8], look: [0,1.75,-2] },
  generator: { at: [7.7,1.69,.5], look: [4,1.46,-2] },
  overview: { at: [26,18,28], look: [0,2,-3] },
}

function place() {
  const stop = stops[props.viewpoint] || stops.hall
  camera.position.set(...stop.at)
  target.set(...stop.look).sub(camera.position).normalize()
  yaw = Math.atan2(target.x,-target.z)
  pitch = Math.asin(target.y)
  aim()
}
function aim() {
  target.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch))
  camera.lookAt(target.add(camera.position))
}
function move(dt: number) {
  if (!pressed.size) return
  if (camera.position.y !== 1.69) camera.position.set(8.4,1.69,5.8)
  const dx = (Number(pressed.has('d')) - Number(pressed.has('a'))) * dt * 4.1
  const dz = (Number(pressed.has('w') || pressed.has('arrowup')) - Number(pressed.has('s') || pressed.has('arrowdown'))) * dt * 4.1
  const next = new Vector3(
    Math.max(-11.5, Math.min(14, camera.position.x + dx*Math.cos(yaw) + dz*Math.sin(yaw))),
    1.69,
    Math.max(-8.17, Math.min(22, camera.position.z + dx*Math.sin(yaw) - dz*Math.cos(yaw))),
  )
  if (!colliders.some(box => box.containsPoint(next))) camera.position.copy(next)
  yaw += dt * 1.65 * (Number(pressed.has('arrowright')) - Number(pressed.has('arrowleft')))
  aim()
}
function tick(time: number) {
  const dt = Math.min(.04, (time - previous)/1000)
  previous = time
  move(dt)
  renderer?.render(scene,camera)
  if (element.value?.dataset.measurement === 'on') {
    element.value.dispatchEvent(new CustomEvent('yont-io:scene-frame', { detail: time }))
  }
  frame = requestAnimationFrame(tick)
}
function updateGraphics() {
  if (!renderer || !element.value) return
  renderer.setPixelRatio(props.graphics === 'low' ? 1 : Math.min(devicePixelRatio, 1.6))
  renderer.setSize(element.value.clientWidth, element.value.clientHeight)
  for (const mesh of decorative) mesh.visible = props.graphics !== 'low'
}
function updateSelection() {
  for (const material of highlighted) if ('emissive' in material) (material.emissive as Color).set(0x000000)
  highlighted = new Set()
  for (const mesh of meshesById.get(props.equipment) || []) {
    const material = mesh.material as Material
    if ('emissive' in material) {
      (material.emissive as Color).set('#315fa1')
      highlighted.add(material)
    }
  }
}
function clickScene(event: PointerEvent) {
  if (!element.value) return
  const { left, top, width, height } = element.value.getBoundingClientRect()
  pointer.set((event.clientX-left)/width*2-1,-(event.clientY-top)/height*2+1)
  raycaster.setFromCamera(pointer,camera)
  const first = raycaster.intersectObjects(scene.children, true).find(hit => hit.object instanceof Mesh && hit.object.visible)
  const id = first?.object.userData.equipmentId
  if (typeof id === 'string' && props.allowed.includes(id)) emit('select',id)
}
function startDrag(event: PointerEvent) {
  if (event.button !== 0) return
  drag = { x: event.clientX, y: event.clientY, startX: event.clientX, startY: event.clientY }
  element.value?.setPointerCapture(event.pointerId)
}
function continueDrag(event: PointerEvent) {
  if (!drag) return
  yaw += (event.clientX-drag.x)*.0045
  pitch = Math.max(-1.2,Math.min(1.2,pitch+(event.clientY-drag.y)*.0045))
  drag.x = event.clientX
  drag.y = event.clientY
  aim()
}
function endDrag(event: PointerEvent) {
  if (drag && Math.hypot(event.clientX-drag.startX,event.clientY-drag.startY) < 5) clickScene(event)
  drag = null
}
function key(event: KeyboardEvent, down: boolean) {
  const value = event.key.toLowerCase()
  if (!['w','a','s','d','arrowleft','arrowright','arrowup','arrowdown'].includes(value)) return
  event.preventDefault()
  if (down) pressed.add(value)
  else pressed.delete(value)
}
function disposeScene() {
  scene.traverse(object => {
    if (!(object instanceof Mesh)) return
    object.geometry.dispose()
    const materials = Array.isArray(object.material) ? object.material : [object.material]
    materials.forEach(material => { material.dispose() })
  })
}

function updateSky() {
  if (element.value) scene.background = new Color(getComputedStyle(element.value).getPropertyValue('--scene-sky').trim())
}
watch(theme, updateSky, { flush: 'post' })

onMounted(async () => {
  if (!element.value) return
  try {
    renderer = new WebGLRenderer({ antialias: true, powerPreference: 'low-power' })
    renderer.setPixelRatio(props.graphics === 'low' ? 1 : Math.min(devicePixelRatio, 1.6))
    element.value.append(renderer.domElement)
    renderer.domElement.addEventListener('webglcontextlost', () => emit('failure','3B grafik bağlantısı kesildi. Ekipman listesinden devam edebilirsiniz.'))
    const fit = () => {
      if (!element.value || !renderer) return
      const { clientWidth, clientHeight } = element.value
      if (!clientWidth || !clientHeight) return
      camera.aspect = clientWidth / clientHeight
      camera.updateProjectionMatrix()
      renderer.setSize(clientWidth, clientHeight)
    }
    resize = new ResizeObserver(fit)
    resize.observe(element.value)
    fit()
    updateSky()
    scene.add(new HemisphereLight('#dbeaff','#5a7169',2.35))
    const sunlight = new DirectionalLight('#fcf1d2',2.1)
    sunlight.position.set(5,12,10)
    scene.add(sunlight)
    const asset = await new GLTFLoader().loadAsync(sitePath('/scenes/powerhouse-r1.glb'))
    if (destroyed) {
      scene.add(asset.scene)
      disposeScene()
      return
    }
    asset.scene.updateMatrixWorld(true)
    asset.scene.traverse(object => {
      if (!(object instanceof Mesh)) return
      if (object.userData.detail || object.parent?.userData.detail) decorative.push(object)
      if (object.userData.collider || object.parent?.userData.collider) colliders.push(new Box3().setFromObject(object).expandByScalar(.22))
      const id = object.userData.equipmentId ?? object.parent?.userData.equipmentId
      if (typeof id !== 'string') return
      object.userData.equipmentId = id
      object.material = (object.material as Material).clone()
      const meshes = meshesById.get(id) || []
      meshes.push(object)
      meshesById.set(id,meshes)
    })
    for (const meshes of meshesById.values()) {
      const box = new Box3()
      meshes.forEach(mesh => { box.expandByObject(mesh) })
      box.expandByScalar(.26)
      box.min.y = 0
      box.max.y = 2.4
      colliders.push(box)
    }
    scene.add(asset.scene)
    place()
    updateSelection()
    updateGraphics()
    ready.value = true
    previous = performance.now()
    frame = requestAnimationFrame(tick)
  } catch {
    emit('failure','3B sahne başlatılamadı. Ekipman listesinden aynı ölçümlere erişebilirsiniz.')
  }
})
watch(() => props.viewpoint,place)
watch(() => props.equipment,updateSelection)
watch(() => props.graphics,updateGraphics)
onBeforeUnmount(() => {
  destroyed = true
  cancelAnimationFrame(frame)
  resize?.disconnect()
  renderer?.dispose()
  disposeScene()
})
</script>

<template>
  <div ref="element" class="scene-frame" :data-scene-ready="ready" tabindex="0" role="region" :aria-label="t('3B makine salonu. Klavyede W A S D ile yürüyün, ok tuşlarıyla yön değiştirin.')" @pointerdown="startDrag" @pointermove="continueDrag" @pointerup="endDrag" @pointercancel="drag = null" @keydown="key($event,true)" @keyup="key($event,false)" @blur="pressed.clear">
    <p v-if="!ready" role="status" class="empty">{{ t('3B bina yükleniyor…') }}</p>
  </div>
</template>
<style scoped>
.scene-frame { width: 100%; height: clamp(350px,58vh,670px); background: var(--surface); position: relative; overflow: hidden; touch-action: none; cursor: grab; }
.scene-frame:active { cursor: grabbing; }
.scene-frame:focus-visible { outline-offset: -4px; }
.scene-frame :deep(canvas) { display: block; }
</style>
