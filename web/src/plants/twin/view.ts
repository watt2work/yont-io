import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import {
  type Box3, MOUSE, PCFShadowMap, PerspectiveCamera, Raycaster, type Scene, Sphere, type ToneMapping, Vector2, Vector3, WebGLRenderer,
} from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { tourOpen } from '../tour/state'
import { frameBudget } from './frameBudget'

export type TwinValues = Readonly<Record<string, number | null | undefined>>
/**
 * What a plant gives the shared 3D view: a scene and how it moves with the values. The view owns the renderer,
 * camera, controls, frame rate and picking; a stage owns only its content.
 */
export interface TwinStage {
  scene: Scene
  toneMapping: ToneMapping
  exposure: number
  /** One frame: live values, motion, the eye (a cut faces it) and what it looks at (a site's sun follows it). */
  update(dt: number, values: TwinValues, motion: boolean, eye: Vector3, target: Vector3): void
  /** The part under the ray, if any. */
  pick?(ray: Raycaster): string | undefined
  dispose(): void
}
export type TwinViewOptions<S extends TwinStage> = {
  /** Builds the plant's stage on this renderer; `repaint` asks for a frame (and a shadow refresh). */
  load: (renderer: WebGLRenderer, repaint: () => void, signal: AbortSignal) => Promise<S>
  values: () => TwinValues
  motion: () => boolean
  /** The stage has loaded: scope it, frame it. */
  start: (stage: S) => void
  /** A click (not a drag) on the model: the part under it, if any. */
  pick?: (id: string | undefined) => void
  /** Before each drawn frame (keep the eye above ground, move the near plane, refresh shadows). */
  tick?: (dt: number, stage: S) => void
  /** After each drawn frame, with the frame time in seconds. */
  frame?: (dt: number) => void
  /** The panel changed size (a view framed to its shape frames again). */
  resized?: () => void
  failure: () => void
  camera?: { fov?: number; near?: number; far?: number }
  power?: WebGLPowerPreference
  /** Draw over the page's own background. */
  transparent?: boolean
  shadows?: boolean
  /** While the model moves its shadows are redrawn every this many seconds (0, the default: every frame). */
  shadowEvery?: number
}

/**
 * The one 3D view of every plant's Plants panels (site, machine section, components, assemblies): renderer,
 * Atlas-style camera (left-drag pans, right-drag orbits, wheel zooms), click picking, the live values, and the
 * frame cost kept down for integrated graphics: full rate while the view moves, 30 frames a second while only
 * the machine turns, nothing while off screen, and an adaptive pixel ratio while moving (frameBudget).
 */
export function useTwinView<S extends TwinStage>(host: Ref<HTMLElement | undefined>, options: TwinViewOptions<S>) {
  const camera = new PerspectiveCamera(options.camera?.fov ?? 35, 1, options.camera?.near ?? .05, options.camera?.far ?? 200), ready = ref(false)
  let renderer: WebGLRenderer | undefined, controls: OrbitControls | undefined, stage: S | undefined
  let resize: ResizeObserver | undefined, visibility: IntersectionObserver | undefined, visible = true, previous = 0
  let press: { x: number; y: number } | undefined, budget: ReturnType<typeof frameBudget> | undefined
  let awake = 1, since = 0, turning = 0
  const abort = new AbortController(), ray = new Raycaster(), pointer = new Vector2(), point = new Vector3()
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')

  /** Frames a box from `direction` (a little above, by default). */
  function frameBox(box: Box3, direction = new Vector3(.95, .55, 1.15), fill = 1.15) {
    if (!controls || box.isEmpty()) return
    const centre = box.getCenter(new Vector3()), size = Math.max(.8, box.getSize(new Vector3()).length())
    controls.target.copy(centre)
    camera.position.copy(centre).add(direction.clone().normalize().multiplyScalar(size * fill))
    controls.minDistance = size * .2; controls.maxDistance = size * 4
    controls.update()
    repaint()
  }
  /** Frames a box keeping the current viewing direction (a pick, its group, a part alone). */
  function frameKeep(box: Box3) {
    if (!controls || box.isEmpty()) return
    const sphere = box.getBoundingSphere(new Sphere()), along = camera.position.clone().sub(controls.target)
    if (along.lengthSq() < 1e-6) along.set(.4, .3, 1)
    along.normalize()
    // The nearest eye from which every corner of the box is in view (a long machine fills the panel's width, not a sphere round it).
    const right = new Vector3().crossVectors(camera.up, along).normalize(), up = new Vector3().crossVectors(along, right)
    const tanV = Math.tan(camera.fov * Math.PI / 360) * .94, tanH = tanV * camera.aspect
    let fit = 0
    for (const x of [box.min.x, box.max.x]) for (const y of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z]) {
      const d = new Vector3(x, y, z).sub(sphere.center)
      fit = Math.max(fit, Math.abs(d.dot(right)) / tanH + d.dot(along), Math.abs(d.dot(up)) / tanV + d.dot(along))
    }
    controls.minDistance = Math.min(controls.minDistance, sphere.radius * .4); controls.maxDistance = Math.max(controls.maxDistance, fit * 2)
    controls.target.copy(sphere.center)
    camera.position.copy(sphere.center).addScaledVector(along, Math.max(.8, fit))
    controls.update()
    repaint()
  }
  /** Puts the eye at a viewpoint. */
  function place(at: Vector3, look: Vector3) {
    if (!controls) return
    camera.position.copy(at); controls.target.copy(look); controls.update(); repaint()
  }
  /** Draw again soon, and refresh the shadow map. */
  let shadowAge = 0
  function repaint() { wake(); if (renderer) renderer.shadowMap.needsUpdate = true }
  /** A world point on the panel, in per cent of its width and height; undefined when behind or outside. */
  function project(world: Vector3): [number, number] | undefined {
    point.copy(world).project(camera)
    return point.z < 1 && Math.abs(point.x) <= 1.05 && Math.abs(point.y) <= 1.05 ? [(point.x + 1) * 50, (1 - point.y) * 50] : undefined
  }
  function wake(seconds = .5) { awake = Math.max(awake, seconds) }
  function draw(now: number) {
    const raw = Math.min(.1, Math.max(0, (now - previous) / 1000)); previous = now
    if (!renderer || !stage || !visible || document.hidden || tourOpen.value) return
    since += raw; awake -= raw
    const moving = awake > 0
    if (!moving && since < 1 / 30) return
    const dt = Math.min(.1, since); since = 0
    controls?.update()
    options.tick?.(dt, stage)
    const running = options.motion() && !reduced.matches
    stage.update(dt, options.values(), running, camera.position, controls?.target ?? point.set(0, 0, 0))
    // Shadows are drawn on demand (repaint); while the machine turns they follow it, or a blade's shadow stays put
    // on a hub turning under it. A wide site redraws them less often (shadowEvery).
    if (running && options.shadows !== false) {
      shadowAge += dt
      if (shadowAge >= (options.shadowEvery ?? 0)) { shadowAge = 0; renderer.shadowMap.needsUpdate = true }
    }
    renderer.toneMapping = stage.toneMapping; renderer.toneMappingExposure = stage.exposure
    // Before drawing: a pixel-ratio change clears the canvas. Fewer pixels only while the camera itself turns, where
    // the motion hides them; a cut moved, x-ray or a pick (the view woken, the camera still) draws sharp.
    turning -= raw
    if (turning > 0) budget?.moving(raw)
    else budget?.resting()
    renderer.render(stage.scene, camera)
    options.frame?.(dt)
  }
  function down(e: PointerEvent) { press = { x: e.clientX, y: e.clientY } }
  function up(e: PointerEvent) {
    const p = press; press = undefined
    if (!p || !stage?.pick || !renderer || e.button !== 0 || Math.hypot(e.clientX - p.x, e.clientY - p.y) > 5) return
    const rect = renderer.domElement.getBoundingClientRect()
    pointer.set((e.clientX - rect.left) / rect.width * 2 - 1, 1 - (e.clientY - rect.top) / rect.height * 2)
    ray.setFromCamera(pointer, camera)
    options.pick?.(stage.pick(ray))
  }
  function lost(e: Event) { e.preventDefault(); options.failure() }
  onMounted(async () => {
    const el = host.value
    if (!el) return
    try {
      renderer = new WebGLRenderer({ antialias: true, stencil: true, alpha: !!options.transparent, powerPreference: options.power ?? 'low-power' })
      if (options.transparent) renderer.setClearColor(0x000000, 0)
      budget = frameBudget(renderer)
      if (options.shadows !== false) { renderer.shadowMap.enabled = true; renderer.shadowMap.type = PCFShadowMap; renderer.shadowMap.autoUpdate = false }
      const canvas = renderer.domElement
      el.prepend(canvas)
      canvas.addEventListener('webglcontextlost', lost); canvas.addEventListener('pointerdown', down); canvas.addEventListener('pointerup', up)
      controls = new OrbitControls(camera, canvas)
      controls.enableDamping = true; controls.dampingFactor = .12
      controls.mouseButtons = { LEFT: MOUSE.PAN, MIDDLE: MOUSE.DOLLY, RIGHT: MOUSE.ROTATE }
      controls.screenSpacePanning = true
      controls.addEventListener('change', () => { turning = .25; wake() })
      const fit = () => { const w = el.clientWidth, h = el.clientHeight; if (w && h && renderer) { renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); if (stage) options.resized?.(); wake() } }
      resize = new ResizeObserver(fit); resize.observe(el); fit()
      visibility = new IntersectionObserver(entries => { visible = entries[0].isIntersecting; wake() }); visibility.observe(el)
      stage = await options.load(renderer, repaint, abort.signal)
      options.start(stage)
      ready.value = true
      renderer.setAnimationLoop(draw)
    } catch (error) {
      if ((error as Error).name !== 'AbortError') options.failure()
    }
  })
  onBeforeUnmount(() => {
    abort.abort()
    resize?.disconnect(); visibility?.disconnect(); renderer?.setAnimationLoop(null); controls?.dispose()
    const canvas = renderer?.domElement
    canvas?.removeEventListener('webglcontextlost', lost); canvas?.removeEventListener('pointerdown', down); canvas?.removeEventListener('pointerup', up)
    stage?.dispose(); renderer?.dispose(); renderer?.forceContextLoss(); canvas?.remove()
  })
  return { camera, ready, frameBox, frameKeep, place, project, repaint, shadows: repaint, wake, stage: () => stage, controls: () => controls }
}
export type TwinView<S extends TwinStage> = ReturnType<typeof useTwinView<S>>
