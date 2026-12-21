<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch, watchEffect } from 'vue'
import { DoorOpen, Focus, Layers3, RotateCcw, PanelTop, Wrench } from 'lucide-vue-next'
import {
  ACESFilmicToneMapping, CanvasTexture, Color, DirectionalLight, EquirectangularReflectionMapping, Fog, HemisphereLight,
  Group, InstancedMesh, type Material, Mesh, ShadowMaterial, type Object3D, PCFSoftShadowMap, PerspectiveCamera, PlaneGeometry, PMREMGenerator, Raycaster, Scene, Spherical, SRGBColorSpace,
  Texture, TextureLoader, Vector2, Vector3, WebGLRenderer, type WebGLRenderTarget,
} from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { buildBladeCutaway } from './bladeCutaway'
import type { BladeLayers, BladeSectionId } from './bladeProfile'
import type { StageId } from './gearing'
import type { AssemblyId } from './assemblies'
import { t } from '../../i18n'
import type { Signal } from './simulation'
import { buildTurbine } from './turbine'
import { buildDrivetrain } from './drivetrain'
import { windFarmExterior } from './exterior'
import horizon from './media/ridge-horizon.webp'

const props = defineProps<{ rpm: number | null; pitch: number | null; yaw: number | null; wind: number | null;
  motion: boolean; angle: number | null; startOpen: boolean; focusPart: AssemblyId | null; isolated: boolean; gearStage: StageId|null; bladeSection:BladeSectionId|null; layers:BladeLayers; applyPitch:boolean; handAngle: number|null }>()
const emit = defineEmits<{ project: [points: Partial<Record<Signal, [number, number]>>]; inspection: [open: boolean]; pick:[id:AssemblyId]; marks:[points: ([number,number]|null)[]]; failure: [] }>()
const host = ref<HTMLElement>(), ready = ref(false), textured = ref(false), skyReady = ref(false)
const scene = new Scene(), camera = new PerspectiveCamera(40, 1, .07, 2300)
const open = ref(false), separation = ref(0), exteriorStop=ref<'site'|'nacelle'|'tower'|'service'>('site')
let drive: ReturnType<typeof buildDrivetrain> | undefined
const bladeModels=new Map<BladeSectionId,ReturnType<typeof buildBladeCutaway>>()
let blade:ReturnType<typeof buildBladeCutaway>|undefined
let surroundings: Group | undefined, studio: Group | undefined, studioMap: WebGLRenderTarget | undefined, backdrop: CanvasTexture | undefined
let floor:Mesh|undefined
let sun:DirectionalLight|undefined, ambient:HemisphereLight|undefined
const framing:Record<AssemblyId,{offset:[number,number,number];target:[number,number,number]}> = {
  rotor:{offset:[3.5,1.85,4.5],target:[0,.05,.1]}, bearing:{offset:[3.7,1.9,3.05],target:[0,-.10,.04]},
  gearbox:{offset:[4.65,2.54,4.3],target:[0,.06,.10]},generator:{offset:[3.64,1.95,3.80],target:[0,0,.05]},
  yaw:{offset:[3.35,4.7,3.92],target:[0,.03,0]},
}
const targetEnd=new Vector3(), cameraEnd=new Vector3()
let movingCamera=false, lastMarks='', previousDriveAngle=NaN, previousPitch=NaN, needsProjection=true
function makeStudio() {
  if (!renderer || !model || studio) return
  studio=new Group()
  model.nacelle.add(studio)
  const room=new RoomEnvironment(), filter=new PMREMGenerator(renderer)
  studioMap=filter.fromScene(room,.04); room.dispose(); filter.dispose()
  const canvas=document.createElement('canvas');canvas.width=2;canvas.height=128
  const ctx=canvas.getContext('2d')
  if (ctx) {
    const g=ctx.createLinearGradient(0,0,0,128);g.addColorStop(0,'#182735');g.addColorStop(.63,'#44576a');g.addColorStop(1,'#667887')
    ctx.fillStyle=g;ctx.fillRect(0,0,2,128);backdrop=new CanvasTexture(canvas);backdrop.colorSpace=SRGBColorSpace
  }
  floor=new Mesh(new PlaneGeometry(65,55),new ShadowMaterial({opacity:.22,depthWrite:false}))
  floor.rotation.x=-Math.PI/2;floor.position.y=-2.62;floor.receiveShadow=true;studio.add(floor)
  const light=new DirectionalLight('#fff2de',2.25)
  light.position.set(5,9,4);light.target.position.set(0,-.3,-.2);light.castShadow=true
  Object.assign(light.shadow.camera,{left:-10,right:10,top:10,bottom:-10,near:.2,far:32})
  light.shadow.mapSize.set(1024,1024);light.shadow.normalBias=.015;light.shadow.camera.updateProjectionMatrix()
  const rim=new DirectionalLight('#dceafb',1.15)
  rim.position.set(-6,3,-4);rim.target.position.set(0,0,-.5)
  studio.add(light,light.target,rim,rim.target)
}
function setFocus(axial=false,snap=false) {
  if (!controls||!model||!open.value) return
  const id=props.focusPart
  model.nacelle.updateWorldMatrix(true,true)
  if(blade) {
    targetEnd.copy(blade.center);blade.root.localToWorld(targetEnd)
    // Nearly end on, so the profile reads as a drawing, turned just enough to show the section's depth.
    const back=new Vector3(...(axial ? [0,.03,6.1] : [1.25,1.05,6.05]) as [number,number,number])
    back.transformDirection(model.nacelle.matrixWorld)
    cameraEnd.copy(back).multiplyScalar(blade.viewDistance(targetEnd,back,camera.aspect,camera.fov)).add(targetEnd)
  } else if(!drive) return
  else if(id==='gearbox' && props.gearStage) {
    targetEnd.copy(drive.stageCenter(props.gearStage))
    const displacement=axial ? new Vector3(.04,.07,4.1) : new Vector3(2.3,1.62,3.80)
    model.nacelle.localToWorld(displacement)
    cameraEnd.copy(displacement).sub(model.nacelle.getWorldPosition(world)).add(targetEnd)
  } else if(id) {
    const pose=framing[id], part=drive.parts[id]
    targetEnd.set(...pose.target);part.localToWorld(targetEnd)
    cameraEnd.set(...pose.target).add(axial ? new Vector3(.1,id==='yaw'?6:.35,id==='yaw'?.15:5.65) : new Vector3(...pose.offset))
    part.localToWorld(cameraEnd)
  } else {
    targetEnd.set(0,-.05,-.50);model.nacelle.localToWorld(targetEnd)
    cameraEnd.set(13,6.7,6.7);model.nacelle.localToWorld(cameraEnd)
  }
  // Preserve the horizontal field of view on narrow screens.
  if (!blade && camera.aspect<1.25) cameraEnd.sub(targetEnd).multiplyScalar(1.25/camera.aspect).add(targetEnd)
  movingCamera=!(snap||reduced.matches)
  if(!movingCamera){controls.target.copy(targetEnd);camera.position.copy(cameraEnd);controls.update()}
  lastProjection=-Infinity
}
const picker=new Raycaster(), pointer=new Vector2(), pressed=new Vector2()
let pointerId:number|null=null
function pointerDown(event:PointerEvent){ if(event.isPrimary && event.button===0){pointerId=event.pointerId;pressed.set(event.clientX,event.clientY)}else pointerId=null }
function pointerUp(event:PointerEvent){
  if(event.pointerId!==pointerId||blade||!drive||!open.value||!renderer)return
  pointerId=null
  if(Math.hypot(event.clientX-pressed.x,event.clientY-pressed.y)>5)return
  const r=renderer.domElement.getBoundingClientRect()
  pointer.set(2*(event.clientX-r.left)/r.width-1,1-2*(event.clientY-r.top)/r.height)
  picker.setFromCamera(pointer,camera)
  const parts=Object.entries(drive.parts).filter(([,group])=>group.visible)
  const hit=picker.intersectObjects(parts.map(([,group])=>group),true)[0]
  if(!hit)return
  let object:Object3D|null=hit.object
  while(object && object.parent!==drive.root)object=object.parent
  const picked=parts.find(([,group])=>group===object)
  if(picked)emit('pick',picked[0] as AssemblyId)
}
function stopCamera(){movingCamera=false}
function showModel(enabled:boolean) {
  if(!model)return
  if(blade)blade.root.visible=false
  blade=undefined
  if(enabled && props.bladeSection) {
    blade=bladeModels.get(props.bladeSection)
    if(!blade) {
      blade=buildBladeCutaway(props.bladeSection)
      bladeModels.set(props.bladeSection,blade);model.nacelle.add(blade.root)
    }
    blade.root.visible=true;showLayers()
  } else if(enabled && !drive) {
    drive=buildDrivetrain();model.nacelle.add(drive.root)
  }
  if(floor)floor.position.y=blade ? blade.setPitch(props.applyPitch ? props.pitch ?? 0 : 0) : -2.62
  if(controls)controls.maxPolarAngle=Math.PI*(blade ? .92 : .51)
  if(drive) {
    drive.root.visible=enabled && !blade
    drive.isolate(enabled && (props.isolated || props.gearStage) ? props.focusPart : null,enabled ? props.gearStage : null)
  }
  previousDriveAngle=NaN;lastProjection=-Infinity
}
watch(()=>[props.focusPart,props.isolated,props.gearStage,props.bladeSection] as const,()=>{
  if(!open.value)return
  showModel(true);setFocus()
})
function showLayers() { if(blade){blade.lid.visible=props.layers==='closed';blade.hull.visible=props.layers!=='core';lastProjection=-Infinity} }
watch(()=>props.layers,showLayers)
const skyColor = new Color('#b3c9dc'), studioColor = new Color('#374858')
let renderer: WebGLRenderer | undefined, controls: OrbitControls | undefined, sky: Texture | undefined
let model: ReturnType<typeof buildTurbine> | undefined, resize: ResizeObserver | undefined, visibility: IntersectionObserver | undefined
let frame = 0, previous = 0, lastProjection = -Infinity, visible = true, failed = false, lastPoints = ''
const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
function viewpoint(close: boolean) {
  if (!controls) return
  if (open.value && model) {
    setFocus(false,true)
    if(close) camera.position.sub(controls.target).multiplyScalar(.72).add(controls.target)
    return
  }
  exteriorStop.value=close ? 'nacelle' : 'site'
  controls.minDistance=8
  controls.target.set(0, close ? 91 : 77, 0)
  camera.position.set(...(close ? [12, 98, 19] : [99, 88, 226]) as [number, number, number])
  controls.update()
  lastProjection = -Infinity
}
function viewTower() {
  if(!model || !controls || open.value)return
  exteriorStop.value='tower'; controls.minDistance=2.7
  model.root.updateWorldMatrix(true,false)
  controls.target.copy(model.root.localToWorld(new Vector3(0,2.45,2.95)))
  camera.position.copy(model.root.localToWorld(new Vector3(5.8,4.8,12)))
  controls.update();lastProjection=-Infinity
}
function viewService() {
  if(!model || !controls || open.value)return
  exteriorStop.value='service';controls.minDistance=1.8
  controls.target.copy(model.nacelle.localToWorld(new Vector3(0,2.02,-3.55)))
  camera.position.copy(model.nacelle.localToWorld(new Vector3(6.95,6.42,-8.00)))
  controls.update();lastProjection=-Infinity
}
function inspect(enabled: boolean) {
  if (!model || !controls) return
  if(enabled)makeStudio()
  showModel(enabled)
  open.value=enabled
  previousDriveAngle=NaN
  if(studio)studio.visible=enabled
  if(sun)sun.visible=!enabled
  if(ambient)ambient.intensity=enabled ? .42 : 1.3
  if(renderer)renderer.toneMappingExposure=enabled ? .93 : 1.12
  model.cover.visible=!enabled
  model.rotor.visible=model.yawHousing.visible=!enabled
  for (const part of model.root.children) if (part!==model.nacelle) part.visible=!enabled
  if (surroundings) surroundings.visible=!enabled
  scene.background=enabled ? backdrop ?? studioColor : sky ?? skyColor
  scene.environment=enabled ? studioMap?.texture ?? sky ?? null : sky ?? null
  scene.environmentIntensity=enabled ? .77 : .65
  movingCamera=false
  controls.minDistance=enabled ? 1.2 : 8
  controls.maxDistance=enabled ? 33 : 370
  emit('inspection',enabled)
  viewpoint(false)
}
defineExpose({openInternal:()=>inspect(true),openExternal:()=>inspect(false)})
function keyboard(event: KeyboardEvent) {
  if (!controls || !['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','=','-','Home'].includes(event.key)) return
  event.preventDefault()
  movingCamera=false
  if (event.key === 'Home') { viewpoint(false); return }
  const orbit = new Spherical().setFromVector3(camera.position.clone().sub(controls.target))
  if (event.key === 'ArrowLeft') orbit.theta -= .12
  if (event.key === 'ArrowRight') orbit.theta += .12
  if (event.key === 'ArrowUp') orbit.phi = Math.max(.06,orbit.phi-.1)
  if (event.key === 'ArrowDown') orbit.phi = Math.min(controls.maxPolarAngle,orbit.phi+.1)
  if (['+','=','-'].includes(event.key))
    orbit.radius = Math.max(controls.minDistance,Math.min(controls.maxDistance,orbit.radius*(event.key === '-' ? 1.18 : .85)))
  camera.position.setFromSpherical(orbit).add(controls.target)
  controls.update()
  lastProjection = -Infinity
}
watchEffect(() => {
  if (ready.value) renderer?.domElement.setAttribute('aria-label',
    t('Türbini sürükleyerek veya ok tuşlarıyla döndürün. Tekerlek veya + / − ile yakınlaştırın.'))
})
watch(separation,()=>{
  if(!drive || blade || !open.value)return
  if(!props.focusPart){drive.separate(separation.value/100);return}
  const followed=drive.parts[props.focusPart], end=new Vector3(), before=followed.getWorldPosition(new Vector3())
  drive.separate(separation.value/100);followed.getWorldPosition(end).sub(before)
  controls?.target.add(end);camera.position.add(end);targetEnd.add(end);cameraEnd.add(end);lastProjection=-Infinity
})
const world = new Vector3()
function project() {
  if (!model) return
  const points: Partial<Record<Signal, [number,number]>> = {}
  for (const [id, anchor] of Object.entries(blade ? {} : open.value && drive ? drive.anchors : model.anchors)) {
    world.copy(anchor.point).applyMatrix4(anchor.parent.matrixWorld).project(camera)
    if (Math.abs(world.x) <= .99 && Math.abs(world.y) <= .99 && Math.abs(world.z) <= 1)
      points[id as Signal] = [Math.round((world.x+1)*500)/10, Math.round((1-world.y)*500)/10]
  }
  const anchors=blade ? blade.anchors.map(point=>({parent:blade!.root,point})) :
    open.value && drive && props.gearStage ? drive.stageMarks(props.gearStage) : null
  if(anchors) {
    const marks=anchors.map(anchor=>{
      world.copy(anchor.point).applyMatrix4(anchor.parent.matrixWorld).project(camera)
      return Math.abs(world.x)<1 && Math.abs(world.y)<1 && Math.abs(world.z)<=1 ? [Math.round((world.x+1)*500)/10,Math.round((1-world.y)*500)/10] as [number,number] : null
    })
    const mk=JSON.stringify(marks)
    if(mk!==lastMarks){lastMarks=mk;emit('marks',marks)}
  } else if(lastMarks){lastMarks='';emit('marks',[])}
  const key = JSON.stringify(points)
  if (key !== lastPoints) { lastPoints = key; emit('project', points) }
}
const oldCenter=new Vector3(), newCenter=new Vector3(), viewBack=new Vector3()
function followBladePitch(degrees:number, priorAspect=camera.aspect) {
  if(!blade || !controls || !floor)return
  oldCenter.copy(blade.center);blade.root.localToWorld(oldCenter)
  viewBack.copy(movingCamera ? cameraEnd : camera.position).sub(movingCamera ? targetEnd : controls.target).normalize()
  const oldFit=blade.viewDistance(oldCenter,viewBack,priorAspect,camera.fov)
  floor.position.y=blade.setPitch(degrees)
  newCenter.copy(blade.center);blade.root.localToWorld(newCenter)
  const scale=blade.viewDistance(newCenter,viewBack,camera.aspect,camera.fov)/oldFit
  const shift=newCenter.sub(oldCenter)
  function follow(eye:Vector3,target:Vector3) {
    eye.sub(target).multiplyScalar(scale);target.add(shift);eye.add(target)
  }
  follow(camera.position,controls.target)
  if(movingCamera)follow(cameraEnd,targetEnd)
}
function tick(now: number) {
  if (failed || !renderer || !model || !visible || document.hidden) return
  const dt = previous ? Math.min((now-previous)/1000, .1) : 0
  previous = now
  const moving = props.motion && !reduced.matches
  const oldRotor=model.rotor.rotation.z, oldYaw=model.nacelle.rotation.y, oldPitch=model.blades[0].rotation.y
  const cameraWasMoving=movingCamera
  if (props.angle !== null) {
    if (!reduced.matches || !props.motion) model.rotor.rotation.z = -props.angle
  } else if (moving) model.rotor.rotation.z -= dt * (props.rpm ?? 0) * Math.PI/30
  if (moving && !open.value) model.cups.rotation.y += dt * (props.wind ?? 0)
  for (const blade of model.blades) blade.rotation.y = (props.pitch ?? 0) * Math.PI/180
  model.nacelle.rotation.y = open.value ? 0 : (props.yaw ?? 0) * Math.PI/180
  const driveAngle=props.handAngle===null ? model.rotor.rotation.z : props.handAngle*Math.PI/180
  const gearMoved=open.value && !blade && (driveAngle!==previousDriveAngle || (props.pitch ?? 0)!==previousPitch)
  const pitchAngle=props.applyPitch ? (props.pitch ?? 0)*Math.PI/180 : 0
  const bladeMoved=!!blade && blade.root.rotation.z!==pitchAngle
  if(bladeMoved)followBladePitch(props.applyPitch ? props.pitch ?? 0 : 0)
  if (open.value) {
    if(gearMoved && drive){
      drive.rotate(driveAngle,props.pitch ?? 0)
      previousDriveAngle=driveAngle; previousPitch=props.pitch ?? 0
    }
    if (controls && movingCamera) {
      const f=1-Math.exp(-dt*12)
      controls.target.lerp(targetEnd,f);camera.position.lerp(cameraEnd,f)
      if(camera.position.distanceToSquared(cameraEnd)<.00004 && controls.target.distanceToSquared(targetEnd)<.00004) movingCamera=false
    }
  }
  const cameraChanged=controls?.update()
  const exteriorMoved=!open.value && (oldRotor!==model.rotor.rotation.z || oldYaw!==model.nacelle.rotation.y ||
    oldPitch!==model.blades[0].rotation.y || (moving && !!props.wind))
  if (cameraChanged || cameraWasMoving || exteriorMoved || gearMoved || bladeMoved || lastProjection===-Infinity) {
    renderer.render(scene,camera)
    needsProjection=true
  }
  if (needsProjection && now-lastProjection>=80) { project(); lastProjection=now;needsProjection=false }
  frame = requestAnimationFrame(tick)
}
function wake() {
  cancelAnimationFrame(frame)
  previous = 0;lastProjection=-Infinity
  if (!document.hidden && visible && !failed) frame = requestAnimationFrame(tick)
}
function lose(event: Event) {
  event.preventDefault()
  failed = true
  cancelAnimationFrame(frame)
  emit('failure')
}
onMounted(() => {
  if (!host.value) return
  try {
    renderer = new WebGLRenderer({ antialias: true, powerPreference: 'low-power' })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5))
    renderer.shadowMap.enabled = true
    renderer.shadowMap.type = PCFSoftShadowMap
    renderer.toneMapping = ACESFilmicToneMapping
    renderer.toneMappingExposure = 1.12
    const canvas = renderer.domElement
    host.value.prepend(canvas)
    canvas.addEventListener('webglcontextlost',lose)
    canvas.tabIndex = 0
    canvas.addEventListener('keydown',keyboard)
    canvas.addEventListener('pointerdown',pointerDown);canvas.addEventListener('pointerup',pointerUp)
    controls = new OrbitControls(camera, canvas)
    controls.enableDamping = true
    controls.addEventListener('start',stopCamera)
    controls.enablePan = false
    controls.minDistance = 8
    controls.maxDistance = 370
    controls.maxPolarAngle = Math.PI * .51
    scene.background = skyColor
    scene.fog = new Fog('#b3c9dc',350,1650)
    new TextureLoader().load(horizon, texture => {
      if (failed) { texture.dispose(); return }
      texture.colorSpace = SRGBColorSpace
      texture.mapping = EquirectangularReflectionMapping
      sky = texture
      if (!open.value) { scene.background=sky;scene.environment=sky;scene.environmentIntensity=.65 }
      skyReady.value = true;lastProjection=-Infinity
    })
    ambient=new HemisphereLight('#d9edff','#7d8a78',1.3);scene.add(ambient)
    sun = new DirectionalLight('#fff0d5',3)
    sun.position.set(-110,165,90)
    sun.castShadow = true
    sun.shadow.mapSize.set(1024,1024)
    Object.assign(sun.shadow.camera, { left: -145, right: 145, top: 180, bottom: -100, far: 490 })
    sun.shadow.normalBias = .14
    sun.shadow.camera.updateProjectionMatrix()
    scene.add(sun)
    surroundings=windFarmExterior({inspectPrimary:true, repaint:()=>{ textured.value=true;lastProjection=-Infinity }})
    scene.add(surroundings)
    model = buildTurbine({movingExterior:true})
    model.root.rotation.y = -.33
    scene.add(model.root)
    viewpoint(false)
    const fit = () => {
      if (!renderer || !host.value) return
      const w = host.value.clientWidth, h = host.value.clientHeight
      if (!w || !h) return
      renderer.setSize(w,h,false)
      const priorAspect=camera.aspect
      camera.aspect = w/h
      camera.updateProjectionMatrix()
      if(blade && priorAspect!==camera.aspect)followBladePitch(props.applyPitch ? props.pitch ?? 0 : 0,priorAspect)
      lastProjection = -Infinity
    }
    resize = new ResizeObserver(fit); resize.observe(host.value); fit()
    if (props.startOpen) inspect(true)
    visibility = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; wake() })
    visibility.observe(host.value)
    document.addEventListener('visibilitychange',wake)
    ready.value = true
    wake()
  } catch { failed = true; emit('failure') }
})
onBeforeUnmount(() => {
  failed = true
  cancelAnimationFrame(frame)
  resize?.disconnect(); visibility?.disconnect()
  document.removeEventListener('visibilitychange',wake)
  renderer?.domElement.removeEventListener('webglcontextlost',lose)
  renderer?.domElement.removeEventListener('keydown',keyboard)
  renderer?.domElement.removeEventListener('pointerdown',pointerDown);renderer?.domElement.removeEventListener('pointerup',pointerUp)
  controls?.removeEventListener('start',stopCamera); controls?.dispose()
  const geometries = new Set<{dispose: () => void}>(), materials = new Set<Material>()
  scene.traverse(obj => {
    if (obj instanceof Mesh) {
      if (obj instanceof InstancedMesh) obj.dispose()
      geometries.add(obj.geometry)
      for (const material of [obj.material].flat()) materials.add(material)
    } else if (obj instanceof DirectionalLight) obj.shadow.dispose()
  })
  geometries.forEach(g => { g.dispose() })
  const textures=new Set<Texture>()
  materials.forEach(m => {
    for (const value of Object.values(m)) if (value instanceof Texture) textures.add(value)
    m.dispose()
  })
  textures.forEach(texture=>{ texture.dispose() })
  studioMap?.dispose();backdrop?.dispose();sky?.dispose(); renderer?.dispose(); renderer?.forceContextLoss()
})
</script>
<template>
  <div ref="host" class="wind-orbit" :data-ready="ready" :data-textured="textured && skyReady" :data-open="open" :data-separation="separation" :data-focus="focusPart || 'all'" :data-isolated="isolated" :data-hand-angle="handAngle" :data-gear-stage="gearStage" :data-blade-section="bladeSection" :data-shell="bladeSection ? layers : undefined" :data-section-pitch="bladeSection ? (applyPitch ? pitch : 0) : undefined" :data-exterior-stop="open ? undefined : exteriorStop">
    <div class="wind-camera">
      <label v-if="open && !bladeSection" class="wind-separation"><span>{{ t('Parça aralığı') }}</span><input v-model.number="separation" type="range" min="0" max="100" step="5" :aria-label="t('Parça aralığı')"/></label>
      <button v-if="!bladeSection" type="button" :aria-pressed="open" @click="inspect(!open)" :aria-label="t(open ? 'Naseli kapat' : 'Naseli aç')" :title="t(open ? 'Naseli kapat' : 'Naseli aç')"><Layers3 :size="16"/><span>{{ t(open ? 'Naseli kapat' : 'Naseli aç') }}</span></button>
      <button v-if="!open" type="button" @click="viewService" :title="t('Bakım platformunu incele')" :aria-label="t('Bakım platformunu incele')"><Wrench :size="16"/></button>
      <button v-if="!open" type="button" @click="viewTower" :title="t('Kule girişine yaklaş')" :aria-label="t('Kule girişine yaklaş')"><DoorOpen :size="16"/></button>
      <button v-if="open && focusPart" type="button" @click="setFocus(true)" :title="t('Eksen boyunca bak')" :aria-label="t('Eksen boyunca bak')"><PanelTop :size="16"/></button>
      <button v-if="!bladeSection" type="button" @click="viewpoint(true)" :title="t('Naseli yakınlaştır')" :aria-label="t('Naseli yakınlaştır')"><Focus :size="17" /></button>
      <button type="button" @click="viewpoint(false)" :title="t('Kamerayı sıfırla')" :aria-label="t('Kamerayı sıfırla')"><RotateCcw :size="16" /></button>
    </div>
  </div>
</template>
