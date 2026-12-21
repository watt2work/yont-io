<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ACESFilmicToneMapping, Box3, Color, DirectionalLight, HemisphereLight, Mesh, PerspectiveCamera,
  PCFSoftShadowMap, PMREMGenerator, Raycaster, Scene, Spherical, Vector2, Vector3, WebGLRenderer,
  type Object3D, type WebGLRenderTarget } from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { t } from '../../i18n'
import { anchors } from './layout'
import { buildPowerBlock } from './geometry'
import { buildMachinery } from './machinery'
import { workshop } from './workshop'
import { instrumentLocation, type AssemblyView, type FeatureView } from './inspection'
import type { EquipmentId } from './equipment'
import type { Signal } from './model'

export type ScreenAnchors = Partial<Record<Signal, [number, number]>>
const props = defineProps<{ pins: Signal[]; selected: Signal; motion: number; assembly?: EquipmentId;
  part?: string; layout: AssemblyView; spread: number }>()
const emit = defineEmits<{ project: [points: ScreenAnchors]; pick: [id:string]; inspect:[id:EquipmentId]; unavailable: [] }>()
const host = ref<HTMLElement>()
const camera = new PerspectiveCamera(36, 1, .05, 320), scene = new Scene()
const background = new Color('#172637')
let hall: ReturnType<typeof workshop> | undefined
let sun: DirectionalLight, fill: HemisphereLight, rim: DirectionalLight
const ray = new Raycaster(), pointer = new Vector2()
let renderer: WebGLRenderer | undefined, controls: OrbitControls | undefined, environment: WebGLRenderTarget | undefined
let block: ReturnType<typeof buildPowerBlock> | undefined, machine: ReturnType<typeof buildMachinery> | undefined
let resize: ResizeObserver | undefined, visibility: IntersectionObserver | undefined
let raf = 0, last = 0, visible = true, dirty = true
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
function project() {
  camera.updateMatrixWorld()
  const points: ScreenAnchors = {}
  for (const signal of props.pins) {
    let location: Vector3 | undefined
    if (props.assembly) {
      const meter = instrumentLocation(props.assembly,signal)
      if (meter) location = machine?.parts.get(meter.owner)?.localToWorld(new Vector3(...meter.point))
    } else location = new Vector3(...anchors[signal].world)
    if (!location) continue
    const p = location.project(camera)
    if (Math.abs(p.x)<.98 && Math.abs(p.y)<.97 && p.z>=-1 && p.z<=1) points[signal] = [(p.x+1)*50,(1-p.y)*50]
  }
  emit('project', points)
}
function changed() { dirty = true; project() }
const defaultAngle = new Vector3(.44,.25,1).normalize()
function frame(object: Object3D, direction: Vector3) {
  if (!controls) return
  const box = new Box3().setFromObject(object)
  if (box.isEmpty()) return
  box.getCenter(controls.target)
  // Fit the eight corners in camera space so both an end-on and a broadside view fit.
  const right = new Vector3().crossVectors(camera.up,direction).normalize()
  const up = new Vector3().crossVectors(direction,right)
  const slope = Math.tan(camera.fov*Math.PI/360)
  let distance = controls.minDistance
  for (const x of [box.min.x,box.max.x]) for (const y of [box.min.y,box.max.y]) for (const z of [box.min.z,box.max.z]) {
    const v = new Vector3(x,y,z).sub(controls.target)
    distance = Math.max(distance,v.dot(direction)+1.10*Math.max(Math.abs(v.dot(up))/slope,Math.abs(v.dot(right))/(slope*camera.aspect)))
  }
  camera.position.copy(controls.target).addScaledVector(direction,distance)
  controls.update(); changed()
}
let closeup: {id:string; feature:FeatureView; world:Vector3} | undefined
function focusFeature(feature:FeatureView) {
  const group=props.part && machine?.parts.get(props.part)
  if (!controls || !group || !props.part) return
  const world=group.localToWorld(new Vector3(...feature.point))
  const distance=feature.distance*Math.max(1,1.35/camera.aspect)
  controls.target.copy(world)
  camera.position.copy(world).addScaledVector(new Vector3(...feature.direction).normalize(),distance)
  closeup={id:props.part,feature,world}
  controls.update(); changed()
}
function overview() {
  closeup=undefined
  if (!controls) return
  if (machine) { frame(machine.root,defaultAngle); return }
  controls.target.set(0,3.8,0)
  camera.position.copy(new Vector3(12,25,59).normalize().multiplyScalar(Math.max(60,103/camera.aspect))).add(controls.target)
  controls.update(); changed()
}
function focus() {
  closeup=undefined
  if (!controls) return
  const direction = camera.position.clone().sub(controls.target).normalize()
  const part = props.part && machine?.parts.get(props.part)
  if (part) { frame(part,direction); return }
  controls.target.set(...anchors[props.selected].world)
  camera.position.copy(direction.multiplyScalar(18)).add(controls.target)
  controls.update(); changed()
}
function configure() {
  machine?.configure(props.layout,props.spread,props.part || '')
  if (closeup && machine && props.part && props.part!==closeup.id) {
    focus()
    return
  }
  if (closeup && controls && machine && props.part===closeup.id && props.layout!=='closed') {
    const next=machine.parts.get(closeup.id)!.localToWorld(new Vector3(...closeup.feature.point))
    const shift=next.clone().sub(closeup.world)
    camera.position.add(shift); controls.target.add(shift); closeup.world=next; controls.update()
  } else closeup=undefined
  changed()
}
function setLighting() {
  if (!renderer || !environment) return
  const detailed = Boolean(props.assembly)
  const hdr = detailed && hall?.lighting
  scene.background = hdr || background
  scene.backgroundBlurriness = hdr ? .045 : 0
  scene.backgroundIntensity = .52
  scene.environment = hdr || environment.texture
  scene.environmentIntensity = hdr ? .94 : .76
  scene.environmentRotation.y = scene.backgroundRotation.y = hdr ? 1.96 : 0
  renderer.toneMappingExposure = detailed ? .91 : 1.02
  fill.intensity = hdr ? .30 : .90
  rim.intensity = hdr ? .84 : 1.1
  sun.intensity = detailed ? 1.70 : 2.35
  sun.position.set(...(detailed ? [-6,14,7] : [-22,35,21]) as [number,number,number])
  Object.assign(sun.shadow.camera, detailed ? {left:-12,right:12,top:9,bottom:-9,far:40} :
    {left:-32,right:32,top:25,bottom:-25,far:100})
  sun.shadow.camera.updateProjectionMatrix()
  sun.shadow.normalBias = detailed ? .010 : .035
  changed()
}
function switchModel() {
  closeup=undefined
  if (!controls) return
  if (machine) { scene.remove(machine.root); machine.dispose(); machine = undefined }
  if (props.assembly && !hall && renderer) {
    hall=workshop(renderer,setLighting)
    scene.add(hall.root)
  }
  if (hall) hall.root.visible=!!props.assembly
  setLighting()
  if (block) block.root.visible = !props.assembly
  if (props.assembly) {
    machine = buildMachinery(props.assembly)
    scene.add(machine.root); configure()
  } else if (!block) {
    block = buildPowerBlock(); scene.add(block.root)
  }
  controls.minDistance = machine ? 1.3 : 6
  controls.maxDistance = machine ? 68 : 200
  controls.maxPolarAngle = Math.PI*(machine ? .89 : .49)
  overview()
}
function key(event: KeyboardEvent) {
  if (!controls || !['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','=','-','Home'].includes(event.key)) return
  event.preventDefault()
  if (event.key === 'Home') { overview(); return }
  const pose = new Spherical().setFromVector3(camera.position.clone().sub(controls.target))
  if (event.key === 'ArrowLeft') pose.theta -= .16
  if (event.key === 'ArrowRight') pose.theta += .16
  if (event.key === 'ArrowUp') pose.phi -= .1
  if (event.key === 'ArrowDown') pose.phi += .1
  if (['+','='].includes(event.key)) pose.radius *= .86
  if (event.key === '-') pose.radius *= 1.16
  pose.phi = Math.max(controls.minPolarAngle, Math.min(controls.maxPolarAngle, pose.phi))
  pose.radius = Math.max(controls.minDistance, Math.min(controls.maxDistance, pose.radius))
  camera.position.setFromSpherical(pose).add(controls.target)
  controls.update(); changed()
}
let press: {id:number; x:number; y:number} | undefined
function down(e:PointerEvent) {
  press = e.isPrimary && e.button===0 ? {id:e.pointerId,x:e.clientX,y:e.clientY} : undefined
}
function move(e:PointerEvent) {
  if (press && (press.id!==e.pointerId || Math.hypot(e.clientX-press.x,e.clientY-press.y)>5)) press = undefined
}
function clickPart(e:PointerEvent) {
  const start = press
  press = undefined
  const target = machine?.root || block?.root
  if (!target || !start || start.id!==e.pointerId || Math.hypot(e.clientX-start.x,e.clientY-start.y)>5) return
  const bounds = host.value!.getBoundingClientRect()
  pointer.set(2*(e.clientX-bounds.left)/bounds.width-1,1-2*(e.clientY-bounds.top)/bounds.height)
  ray.setFromCamera(pointer,camera)
  const candidates: Object3D[] = []
  target.traverseVisible(o => { if (o instanceof Mesh) candidates.push(o) })
  const hit = ray.intersectObjects(candidates,false)[0]
  for (let obj: Object3D | null = hit?.object || null; obj; obj=obj.parent) {
    if (obj.userData.part) { emit('pick',obj.userData.part); break }
    if (obj.userData.assembly) { emit('inspect',obj.userData.assembly); break }
  }
}
function render(now:number) {
  raf = requestAnimationFrame(render)
  if (document.hidden || !visible || now-last<32 || !renderer) return
  const delta = Math.min((now-last)/1000,.1)
  last = now
  const spin = !reducedMotion.matches && props.motion>0 && (machine ? machine.rotors.length>0 : !!block)
  if (!dirty && !spin) return
  if (spin && machine) for (const rotor of machine.rotors) rotor.rotation.x += delta*(.5+props.motion*1.5)
  else if (spin) block?.fans.forEach(f => { f.rotation.y += delta*(1+props.motion*2) })
  renderer.render(scene,camera); dirty = false
}
function contextLost(event:Event) { event.preventDefault(); emit('unavailable') }
onMounted(() => {
  try {
    const element = host.value!
    renderer = new WebGLRenderer({antialias:true,powerPreference:'low-power'})
    renderer.setPixelRatio(Math.min(devicePixelRatio,1.6))
    renderer.toneMapping = ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05
    renderer.shadowMap.enabled = true; renderer.shadowMap.type = PCFSoftShadowMap
    element.appendChild(renderer.domElement)
    renderer.domElement.addEventListener('webglcontextlost',contextLost)
    scene.background = background
    const pmrem = new PMREMGenerator(renderer), room = new RoomEnvironment()
    environment = pmrem.fromScene(room,.04); scene.environment = environment.texture; scene.environmentIntensity = .76
    room.dispose(); pmrem.dispose()
    fill=new HemisphereLight('#e4efff','#666b68',.90); scene.add(fill)
    sun = new DirectionalLight('#fff1d5',2.35)
    sun.position.set(-22,35,21); sun.castShadow = true
    Object.assign(sun.shadow.camera,{left:-32,right:32,top:25,bottom:-25,near:1,far:100})
    sun.shadow.camera.updateProjectionMatrix(); sun.shadow.mapSize.set(1024,1024)
    sun.shadow.normalBias = .035; scene.add(sun)
    rim = new DirectionalLight('#cadff3',1.1)
    rim.position.set(8,7,-11); scene.add(rim)
    controls = new OrbitControls(camera,renderer.domElement)
    controls.minPolarAngle = .12; controls.addEventListener('change',changed)
    function fit() {
      const {clientWidth:width,clientHeight:height} = element
      if (!width || !height) return
      camera.aspect = width/height; camera.updateProjectionMatrix(); renderer!.setSize(width,height,false); changed()
    }
    fit(); switchModel()
    resize = new ResizeObserver(fit); resize.observe(element)
    visibility = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; dirty = true })
    visibility.observe(element)
    raf = requestAnimationFrame(render)
  } catch { emit('unavailable') }
})
watch(() => props.assembly,switchModel)
watch(() => [props.layout,props.spread,props.part],configure)
watch(() => props.layout,() => { if (machine && controls && !closeup) frame(machine.root,camera.position.clone().sub(controls.target).normalize()) })
watch(() => props.pins,changed)
onBeforeUnmount(() => {
  cancelAnimationFrame(raf); resize?.disconnect(); visibility?.disconnect()
  hall?.dispose()
  controls?.dispose(); block?.dispose(); machine?.dispose(); environment?.dispose()
  scene.traverse(object => { if (object instanceof DirectionalLight) object.shadow.dispose() })
  renderer?.domElement.removeEventListener('webglcontextlost',contextLost)
  renderer?.dispose(); renderer?.forceContextLoss()
})
defineExpose({overview,focus,focusFeature})
</script>
<template><div ref="host" class="thermal-scene" role="group" tabindex="0" @keydown="key" @pointerdown.capture="down"
  @pointermove.capture="move" @pointercancel="press=undefined" @pointerup.capture="clickPart"
  :aria-label="t('3B tesis modeli. Ok tuşlarıyla döndürün, artı ve eksi ile yakınlaştırın.')"></div></template>
<style scoped>
.thermal-scene { position:absolute; inset:0; cursor:grab; touch-action:none }
.thermal-scene:active { cursor:grabbing }
.thermal-scene :deep(canvas) { display:block; width:100%; height:100% }
</style>
