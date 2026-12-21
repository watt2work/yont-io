import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import { ACESFilmicToneMapping, Box3, DirectionalLight, HemisphereLight, NoToneMapping, PerspectiveCamera, PMREMGenerator, Scene, Vector3, WebGLRenderer, type Group } from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { disposeExterior } from '../../atlas/exterior'
import { concreteMaterial } from './civilMaterials'
import { francisUnit, plantInspectionPoints } from './francis'
import { type AuxId, auxiliaries, auxIds } from './auxiliaries'
import { machineParts, type PartId } from './parts'
import { buildWaterway, waterwayStations } from './waterway'
import { exteriorStage } from './yesilirmak/stage'

// Contact-sheet thumbnails rendered from the same models the panel shows, once per plant design.
// Textures arrive asynchronously, so each sheet is redrawn as they land and then the renderer is released.
type Sheet = Partial<Record<PartId | AuxId, string>>
const WIDTH = 160, HEIGHT = 128, SETTLE = 3500
const cache = new Map<string, Sheet>()

export function usePartThumbnails(design: string | undefined): Ref<Sheet> {
  const key = design ?? 'generic'
  const sheet = ref<Sheet>({ ...cache.get(key) })
  let stop: (() => void) | undefined
  onMounted(() => {
    if (cache.has(key)) return
    try { stop = render(key, design, next => { sheet.value = next; cache.set(key, next) }) } catch { stop?.() }
  })
  onBeforeUnmount(() => stop?.())
  return sheet
}

function render(key: string, design: string | undefined, publish: (sheet: Sheet) => void) {
  const renderer = new WebGLRenderer({ antialias: true, powerPreference: 'low-power' })
  renderer.setPixelRatio(1); renderer.setSize(WIDTH, HEIGHT)
  const sheet: Sheet = { ...cache.get(key) }, bodies: Group[] = [], cleanup: (() => void)[] = []
  const shots: { id: PartId | AuxId; scene: Scene; camera: PerspectiveCamera; exposure: boolean }[] = []
  let timer = 0, closing = 0, stopped = false
  const repaint = () => { if (!timer && !stopped) timer = window.setTimeout(draw, 120) }

  // Machine parts: the Francis unit lit as in the 3D turbine view.
  const generator = new PMREMGenerator(renderer), room = new RoomEnvironment()
  const reflections = generator.fromScene(room, .035)
  room.dispose(); generator.dispose()
  const lit = (body: Group) => {
    const scene = new Scene(), sun = new DirectionalLight('#ffe9c8', 3.35), rim = new DirectionalLight('#a9dbf4', 1.55)
    scene.environment = reflections.texture; scene.environmentIntensity = .7
    sun.position.set(-15, 25, 18); rim.position.set(4, 6, -8)
    scene.add(body, new HemisphereLight('#d8eeff', '#7a7169', 1.25), sun, rim)
    bodies.push(body)
    return scene
  }
  const unit = francisUnit({ foundation: concreteMaterial(repaint), repaint }), machine = lit(unit.body)
  for (const id of machineParts) {
    const point = plantInspectionPoints[id], target = new Vector3(...point.target).add(unit.groups[id].position)
    const camera = new PerspectiveCamera(35, WIDTH / HEIGHT, .1, 100)
    camera.position.set(...point.camera).add(target); camera.lookAt(target)
    shots.push({ id, scene: machine, camera, exposure: true })
  }
  // Intake and spillway: the modelled site where the plant has one, otherwise the generic waterway.
  if (design === 'yesilirmak-dam') {
    const stage = exteriorStage(repaint)
    for (const id of ['intake', 'spillway'] as const) {
      const s = stage.aim(id), camera = new PerspectiveCamera(38, WIDTH / HEIGHT, 1, 7000)
      camera.position.set(...s.camera); camera.lookAt(new Vector3(...s.target))
      shots.push({ id, scene: stage.scene, camera, exposure: false })
    }
    cleanup.push(stage.dispose)
  } else {
    const course = buildWaterway(francisUnit(), repaint), scene = lit(course.root)
    for (const id of ['intake', 'spillway'] as const) {
      const point = waterwayStations[id], target = new Vector3(...point.target)
      const camera = new PerspectiveCamera(35, WIDTH / HEIGHT, .1, 200)
      camera.position.set(...point.offset).add(target); camera.lookAt(target)
      shots.push({ id, scene, camera, exposure: true })
    }
  }
  // Station auxiliaries: each from its front, as the components view frames it (they arrive with the hall kit).
  // The renderer is released a while after they are drawn (or failed), not before.
  const auxiliaryShots = import('./stationAux').then(async ({ auxSide, stationAux }) => {
    const root = await stationAux(repaint)
    if (stopped) { disposeExterior(root); return }
    const scene = lit(root), boxes = new Map<string, Box3>()
    root.updateMatrixWorld(true)
    for (const child of root.children) boxes.set(String(child.userData.id), new Box3().setFromObject(child))
    for (const id of auxIds) {
      const box = new Box3()
      for (const item of auxiliaries[id].items) { const b = boxes.get(`aux:${item}`); if (b) box.union(b) }
      if (box.isEmpty()) continue
      const centre = box.getCenter(new Vector3()), radius = box.getSize(new Vector3()).length() / 2
      const camera = new PerspectiveCamera(35, WIDTH / HEIGHT, .1, 200)
      camera.position.copy(centre).add(auxSide(id).normalize().multiplyScalar(radius * 2.1)); camera.lookAt(centre)
      shots.push({ id, scene, camera, exposure: true })
    }
    repaint()
  }).catch(() => undefined)
  function draw() {
    timer = 0
    if (stopped) return
    for (const shot of shots) {
      renderer.toneMapping = shot.exposure ? ACESFilmicToneMapping : NoToneMapping
      renderer.toneMappingExposure = .91
      renderer.render(shot.scene, shot.camera)
      sheet[shot.id] = renderer.domElement.toDataURL('image/webp', .86)
    }
    publish({ ...sheet })
  }
  function release() {
    stopped = true; clearTimeout(timer); clearTimeout(closing)
    for (const body of bodies) disposeExterior(body)
    for (const done of cleanup) done()
    reflections.dispose(); renderer.dispose(); renderer.forceContextLoss()
  }
  draw()
  void auxiliaryShots.then(() => { if (!stopped) closing = window.setTimeout(release, SETTLE) })
  return () => { if (!stopped) release() }
}
