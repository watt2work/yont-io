import {
  ACESFilmicToneMapping, Color, HemisphereLight, Mesh, PMREMGenerator, PointLight, Scene, Vector3,
  type Material, type ToneMapping, type WebGLRenderer,
} from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import type { Signal } from '../simulation'
import { inspection } from '../../twin/inspect'
import { applyValues, loadScene, spin } from './model'
import type { TourTag } from '../../tour/types'
import type { SunAt } from './tour'

/**
 * The tower foot of one turbine (plants/res/tower_base.py, `base.glb`): the entrance platform inside the door, the
 * switchgear, the ground controller, the service lift and the ladder up to the nacelle, the cable cellar under an
 * open hatch. A walkable tour scene between the site and the nacelle, with the shared inspection tools for its parts.
 */
type XYZ = [number, number, number]
type Layout = {
  floor: number; inner_radius: number
  rmu: { front: number; back: number; half: number }
  controller: { x0: number; x1: number; front: number; back: number }
  hatch: { x0: number; x1: number; z0: number; z1: number }
  lift: { at: XYZ; front: XYZ }
  ladder: { at: XYZ }
}

// Labels of the pipeline -> the yont.io channels they carry and the part they open (the scene is built for wtg-1).
const BASE_TAGS: Record<string, { channels: Signal[]; part: string; info: string }> = {
  'OG hücresi': { channels: ['active_power'], part: 'rmu-breaker', info: '34,5 kV hücre: dizinin kablosu girer ve çıkar, kesicili hücre nasel trafosunu besler.' },
  'Zemin kontrol panosu': { channels: ['active_power', 'wind_speed'], part: 'ground-controller', info: 'Türbin kontrol sisteminin zemin birimi; servis ekranı, durdurma ve haberleşme.' },
  'AG dağıtım panosu': { channels: [], part: 'lv-board', info: 'Aydınlatma, asansör, priz ve ısıtıcı sigortaları.' },
  'Servis asansörü': { channels: [], part: 'service-lift', info: 'İki kişilik servis asansörü; kılavuz halatlar boyunca nasele çıkar.' },
  'Kablo girişi': { channels: [], part: 'cable-ducts', info: 'Dizi kabloları ve topraklama temelden PE borularla bodruma girer, hücrelerin altına bağlanır.' },
  'Merdiven': { channels: [], part: 'ladder', info: 'Düşüş durdurucu raylı kule merdiveni; asansör yokken nasele buradan çıkılır.' },
}
const channelsOf = (id: string) => Object.values(BASE_TAGS).find(tag => id.endsWith(`/${tag.part}`))?.channels ?? []

/** Tower-foot scene: lamps on the wall, the room light, the shared inspection tools over its parts. */
export async function baseStage(renderer: WebGLRenderer, repaint: () => void, abort: AbortSignal) {
  const model = await loadScene('base', abort)
  const extras = model.root.userData ?? {}
  const layout = extras.layout as Layout
  const scene = new Scene()
  scene.background = new Color('#0f171e')
  const pmrem = new PMREMGenerator(renderer), env = pmrem.fromScene(new RoomEnvironment(), .04)
  scene.environment = env.texture; scene.environmentIntensity = .3
  const sky = new HemisphereLight('#eef2f6', '#5b5a55', .3)
  scene.add(model.root, sky)
  // The wall lamps (the pipeline's lamp points): the four over the platform light it, those up the ladder glow.
  const lamps = (extras.lighting?.lamps?.at ?? []) as XYZ[]
  const low = lamps.filter(at => at[1] < layout.floor + 4), above = lamps.filter(at => at[1] >= layout.floor + 4).slice(0, 1)
  for (const at of [...low, ...above]) {
    const light = new PointLight('#f2efe6', at[1] < layout.floor + 4 ? 2.6 : 1.6, 7, 1.6)
    light.position.set(...at); scene.add(light)
  }
  for (const mesh of model.root.getObjectsByProperty('isMesh', true)) mesh.castShadow = mesh.receiveShadow = false
  for (const entry of model.bound) if (entry.bind.effect === 'opacity') entry.object.userData.live = 'opacity'
  const tools = inspection({ root: model.root, explode: model.explode, repaint, channelsOf })
  const inside = (x: number, z: number) => Math.hypot(x, z) < layout.inner_radius - .3
  const floor = layout.floor
  const lift = new Vector3(...layout.lift.front)
  const doorSpot = new Vector3(layout.inner_radius - .6, floor, 0)
  const out = doorSpot.clone().sub(lift).setY(0).normalize() // off the lift, the door is ahead
  return {
    ...tools,
    scene, model, layout, toneMapping: ACESFilmicToneMapping as ToneMapping, exposure: .78,
    box: (extras.camera?.box ?? [-1.8, .25, -1.8, 1.8, 19, 1.8]) as number[],
    /** Just inside the door, looking into the tower. */
    door: { spot: doorSpot, yaw: Math.PI / 2 },
    /** Before the lift cabin, facing the door. */
    lift: { spot: lift.clone().setY(floor), yaw: Math.atan2(-out.x, -out.z) },
    inside,
    daylight(_: SunAt) { /* no window: the tower foot is lit by its own lamps */ },
    update(dt: number, values: Partial<Record<Signal, number | null>>, motion: boolean, eye: Vector3) {
      applyValues(model, values, motion); spin(model, dt); tools.aim(eye)
    },
    dispose() {
      pmrem.dispose(); env.dispose(); tools.dispose()
      model.root.traverse(o => { if (o instanceof Mesh) { o.geometry.dispose(); (o.material as Material).dispose() } })
    },
  }
}
export type BaseStage = Awaited<ReturnType<typeof baseStage>>

/** Live tags of the tower foot, and the ways out of it: the door, and the lift to the nacelle. */
export function baseTags(stage: BaseStage): TourTag[] {
  const { layout } = stage, floor = layout.floor
  const way: TourTag[] = [
    { id: 'door-in', name: 'Kule kapısı', at: [layout.inner_radius - .25, floor + 2.4, 0], channels: [], way: 'out',
      info: 'Kapıdan dışarı, sahanlığa ve merdivene çıkılır.' },
    { id: 'lift', name: 'Asansör', at: [stage.lift.spot.x, floor + 2.5, stage.lift.spot.z], channels: [], way: 'up',
      info: 'Servis asansörü 78 m yukarıdaki nasele çıkar; asansör yoksa merdiven kullanılır.' },
  ]
  return [...way, ...stage.model.labels.map((label, k): TourTag => {
    const known = BASE_TAGS[label.text]
    return { id: `b${k}`, name: label.text, at: label.at as XYZ, info: known?.info ?? '', channels: known?.channels ?? [], part: known && `wtg-1-base/${known.part}` }
  })]
}

/** Walking on the entrance platform: round the tower, round the switchgear, controller, lift, ladder and the open hatch. */
export function baseWalker(stage: BaseStage) {
  const { layout } = stage, floor = layout.floor, m = .25
  const boxes = [
    { x0: layout.rmu.back, x1: layout.rmu.front, z0: -layout.rmu.half, z1: layout.rmu.half },
    { x0: layout.controller.x0, x1: layout.controller.x1, z0: layout.controller.front, z1: layout.controller.back },
    layout.hatch,
  ]
  const circles: [number, number, number][] = [[layout.lift.at[0], layout.lift.at[2], .5], [layout.ladder.at[0], layout.ladder.at[2], .3]]
  const free = (x: number, z: number) => stage.inside(x, z)
    && !boxes.some(b => x > b.x0 - m && x < b.x1 + m && z > b.z0 - m && z < b.z1 + m)
    && !circles.some(([cx, cz, r]) => Math.hypot(x - cx, z - cz) < r + m)
  return {
    start(x: number, z: number) { return free(x, z) ? new Vector3(x, floor, z) : stage.door.spot.clone() },
    find(x: number, z: number) { return stage.inside(x, z) ? new Vector3(x, floor, z) : undefined },
    headroom: () => Infinity,
    move(feet: Vector3, dx: number, dz: number) {
      for (const [sx, sz] of [[dx, dz], [dx, 0], [0, dz]]) if (free(feet.x + sx, feet.z + sz)) return new Vector3(feet.x + sx, floor, feet.z + sz)
      return feet
    },
  }
}
