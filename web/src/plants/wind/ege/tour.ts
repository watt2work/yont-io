import {
  ACESFilmicToneMapping, Box3, Color, DirectionalLight, FogExp2, HemisphereLight, MathUtils, Mesh,
  MirroredRepeatWrapping, NoToneMapping, PMREMGenerator, Quaternion, SRGBColorSpace, Scene, TextureLoader, Vector3,
  type Material, type Object3D, type ToneMapping, type WebGLRenderer,
} from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import type { Signal } from '../simulation'
import { addScrub, applyValues, dressGround, loadScene, setExplode, spin, type Loaded, type Viewpoint } from './model'
import aerialImage from '../media/ridge-ground.webp'
import { inspection } from '../../twin/inspect'
import { heightField } from '../../tour/heightField'
import { triangleGrid } from '../../tour/triangleGrid'
import { VERTICAL } from '../../twin/explode'

/**
 * Whole-plant inspection for Ege RES (Plants → "Santrali gez"), after the Yeşilırmak HES tour: the real ridge
 * and one turbine's walk-in nacelle as walkable scenes, with viewpoints, live tags and, in the nacelle, the
 * section, x-ray, pick, isolate and explode tools. Both scenes are the plants pipeline's GLBs (model.ts).
 */
export type TourScene = 'site' | 'nacelle'
type XYZ = [number, number, number]
export type TourView = { id: string; name: string; target: XYZ; camera: XYZ }
export type TourTag = { id: string; name: string; info: string; at: XYZ; channels: Signal[]; part?: string; ride?: 'up' | 'down' }
export type SectionMode = 'none' | 'long' | 'cross'
export type Part = { id: string; name: string; info: string; group: string; channels: Signal[] }
export type SunAt = { east: number; north: number; up: number }

// The ridge's point as Atlas pins it (fleet.json, Ege RES): the same sunrise, sunset and sun.
export const EGE_POINT: [number, number] = [27.7943, 37.4538]

const view = (id: string, name: string, v: Viewpoint): TourView => ({ id, name, camera: v.at, target: v.look })

/** Viewpoints of a scene from its GLB, the site's turbine views moved onto the chosen unit. */
export function sceneViews(model: Loaded, scene: TourScene, unit: number): TourView[] {
  const names = model.viewpointNames
  const views = Object.entries(model.viewpoints).map(([id, v]) => view(id, names[id] ?? id, v))
  if (scene === 'nacelle') return views
  const target = model.root.getObjectByName(`WTG-${unit}`)
  const turbines = Array.from({ length: 12 }, (_, k) => model.root.getObjectByName(`WTG-${k + 1}`)).filter(Boolean) as Object3D[]
  return views.map(v => {
    if (!['turbine', 'nacelle', 'base'].includes(v.id) || !target) return v
    const look = new Vector3(...v.target)
    const framed = turbines.reduce((a, b) => Math.hypot(a.position.x - look.x, a.position.z - look.z) <= Math.hypot(b.position.x - look.x, b.position.z - look.z) ? a : b)
    const shift = target.position.clone().sub(framed.position)
    return { ...v, camera: new Vector3(...v.camera).add(shift).toArray() as XYZ, target: look.add(shift).toArray() as XYZ }
  })
}

// Nacelle labels of the pipeline -> the yont.io channels they carry and the part they open.
const NACELLE_TAGS: Record<string, { channels: Signal[]; part?: string; info: string }> = {
  'Göbek': { channels: ['rotor_speed', 'blade_pitch'], part: 'hub/hub-casting', info: 'Döküm göbek, üç kanat yatağı ve hidrolik kanat açısı silindirleri.' },
  'Ana yatak': { channels: ['bearing_vibration', 'main_bearing_temperature'], part: 'drivetrain/bearing-housing', info: 'Ana mili taşıyan iki yataklı gövde; rotor yükünü şaseye verir.' },
  'Dişli kutusu': { channels: ['gearbox_oil_temperature', 'gearbox_oil_pressure'], part: 'drivetrain/gearbox-housing', info: 'Bir gezegen ve iki helis kademe: rotor devrini jeneratör devrine çıkarır.' },
  'Jeneratör': { channels: ['generator_temperature', 'generator_speed'], part: 'drivetrain/generator-frame', info: 'Çift beslemeli asenkron jeneratör; rotor devresi konvertörden beslenir.' },
  'Hidrolik ünite': { channels: ['blade_pitch'], part: 'systems/hydraulic-unit', info: 'Kanat açısı silindirlerini ve mekanik freni besleyen hidrolik güç ünitesi.' },
  'Konvertör': { channels: ['active_power'], part: 'electrical/converter', info: 'Rotor devresinin frekans çeviricisi; su soğutmalı.' },
  'Üst kontrolör': { channels: ['active_power', 'wind_speed'], part: 'electrical/top-controller', info: 'Nasel kontrol panosu ve servis ekranı.' },
  'Trafo': { channels: ['active_power'], part: 'electrical/transformer', info: 'Kuru tip yükseltici trafo, kilitli odasında.' },
  'Sapma motorları': { channels: ['yaw_error'], part: 'yaw/yaw-drive-1', info: 'Altı sapma motoru naseli rüzgâra çevirir.' },
}

/** Live tags: the plant's labels, the chosen unit's carrying its readings; and the way between ground and nacelle. */
export function sceneTags(model: Loaded, scene: TourScene, unit: number): TourTag[] {
  const door = scene === 'site' ? towerDoor(model, unit) : undefined
  const way: TourTag[] = scene === 'nacelle'
    ? [{ id: 'exit', name: 'Kule çıkışı', at: NACELLE_ENTRY.label, channels: [], ride: 'down',
        info: 'Kule merdiveninin naseldeki başı (temsili konum). Kule içinden kapının iç sahanlığına inilir.' }]
    : door ? [{ id: 'door', name: 'Kule kapısı', at: door.label.toArray() as XYZ, channels: [], ride: 'up',
        info: 'Kule kapısı. İçeride servis asansörü (temsili) ve merdiven 78 m yukarıdaki nasele çıkar.' }] : []
  return [...way, ...model.labels.map((label, k): TourTag => {
    const at = label.at as XYZ
    if (scene === 'nacelle') {
      const known = NACELLE_TAGS[label.text]
      return { id: `n${k}`, name: label.text, at, info: known?.info ?? '', channels: known?.channels ?? [], part: known?.part && `wtg-1-${known.part}` } // the nacelle scene is built for wtg-1
    }
    const mine = label.text === `WTG-${unit}`
    const substation = label.text === 'Trafo merkezi'
    return {
      id: `s${k}`, name: label.text, at: [at[0], at[1] + 6, at[2]],
      info: substation ? '34,5 kV santral trafo merkezi: on iki türbinin yer altı kabloları burada toplanır, sayaç burada.'
        : mine ? 'Bu türbinin canlı değerleri.' : 'Vestas V90-2.0 MW, 80 m göbek yüksekliği.',
      channels: mine ? ['wind_speed', 'rotor_speed', 'active_power'] : [],
    }
  })]
}

// Part channels: what each nacelle part shows in its card.
const PART_CHANNELS: [RegExp, Signal[]][] = [
  [/-hub\//, ['rotor_speed', 'blade_pitch']],
  [/\/(main-shaft|front-bearing|rear-bearing|bearing-housing|shrink-disc)$/, ['bearing_vibration', 'main_bearing_temperature']],
  [/\/(gearbox|gear-|ring-gear|planet|torque-arms|accelerometer)/, ['gearbox_oil_temperature', 'gearbox_oil_pressure']],
  [/\/(generator|stator|slip-ring|brushes|encoder|grease)/, ['generator_temperature', 'generator_speed']],
  [/\/(brake|coupling)/, ['generator_speed']],
  [/-yaw\/yaw-/, ['yaw_error']],
  [/\/(converter|transformer$|hv-cable|top-controller|hmi|status-lamp)/, ['active_power']],
  [/\/hydraulic-unit/, ['blade_pitch']],
  [/\/wind-sensors$/, ['wind_speed']],
]
const channelsOf = (id: string) => PART_CHANNELS.find(([re]) => re.test(id))?.[1] ?? []


/** Nacelle scene: room light and the shared inspection tools (twin/inspect.ts) over the pipeline's parts. `plainCaps`: see sectionCaps. */
export async function nacelleStage(renderer: WebGLRenderer, repaint: () => void, abort: AbortSignal, plainCaps = false) {
  const model = await loadScene('nacelle', abort)
  const scene = new Scene()
  scene.background = new Color('#1d2a36')
  const pmrem = new PMREMGenerator(renderer), env = pmrem.fromScene(new RoomEnvironment(), .04, .1, 100, { size: 64 }) // small: it is all blur, and integrated graphics read it a fifth faster
  scene.environment = env.texture; scene.environmentIntensity = .55
  const key = new DirectionalLight('#fff2de', 1.25)
  key.position.set(4, 9, 7); key.castShadow = true
  Object.assign(key.shadow.camera, { left: -9, right: 9, top: 9, bottom: -9, near: .5, far: 40 })
  key.shadow.mapSize.set(2048, 2048); key.shadow.normalBias = .02
  const sky = new HemisphereLight('#e4eef7', '#3b4046', .35)
  scene.add(model.root, key, sky)
  renderer.localClippingEnabled = true

  // Content for the shared tools: GRP and the transformer room cut and ghost as stone; heat and lamp meshes are live.
  model.root.traverse(o => { if (typeof o.userData?.id === 'string' && o.userData.part && STONE.test(o.userData.id)) o.userData.stone = true })
  for (const entry of model.bound) if (entry.bind.effect === 'heat' || entry.bind.effect === 'opacity') entry.object.userData.live = entry.bind.effect
  const tilt = MathUtils.degToRad(Number(model.root.userData?.layout?.tilt_deg ?? 6))
  const shaft = new Vector3(Math.cos(tilt), Math.sin(tilt), 0), hub = model.root.getObjectByName('Rotor') // on the shaft: it turns about its own origin
  const tools = inspection({
    root: model.root, explode: model.explode, repaint, channelsOf, plain: plainCaps,
    // The partial section opens the housings and the fixed rings round what turns: the generator's rotor and the planets in view.
    opens: id => /\/(stator|ring-gear)$/.test(id),
    halves: id => /-structure\/cover$/.test(id), // the cover's whole near half: the drivetrain in full view
    // The x-ray also clears the way in: the service floor with its stairs, railings and platforms, the tower top's platform and ladder.
    ghosts: id => /\/(service-floor|tower-platform|tower-ladder)$/.test(id),
    // The shaft line and hub come apart along the shaft (behind the nacelle centre, backwards into the free space
    // there), the yaw system round the tower axis; blades and the rest spread out.
    axisOf(group, centre) {
      if (/^Aktarma organları · /.test(group) || (/^Göbek · /.test(group) && !/Kanat \d/.test(group))) return { index: 0, direction: centre.x < -.5 ? shaft.clone().negate() : shaft.clone() }
      if (/^Sapma sistemi · /.test(group)) return VERTICAL
      // A blade's root, bearing and pitch drive come off along that blade, out from the hub, at the rotor's angle.
      if (/^Göbek · .*Kanat \d/.test(group) && hub) {
        const out = centre.clone().sub(hub.getWorldPosition(new Vector3()))
        out.addScaledVector(shaft, -out.dot(shaft))
        if (out.lengthSq() > 1e-4) {
          out.normalize()
          const index = ([0, 1, 2] as const).reduce((k, i) => (Math.abs(out.getComponent(i)) > Math.abs(out.getComponent(k)) ? i : k), 0)
          return { index, direction: out }
        }
      }
      return undefined
    },
    turns: o => (o.userData?.bind?.effect === 'rotor' ? new Vector3(1, 0, 0) : undefined), // model.ts spin(): rotation.x
  })
  const ACROSS = { long: new Vector3(0, 0, 1), cross: new Vector3(1, 0, 0) }
  const extras = model.root.userData ?? {}
  return {
    ...tools,
    scene, model, toneMapping: ACESFilmicToneMapping as ToneMapping, exposure: .82,
    box: (extras.camera?.box ?? [-7.6, -3.2, -2, 5.5, 3.3, 2]) as number[],
    daylight(s: SunAt) { const day = MathUtils.clamp(s.up * 6, 0, 1); key.intensity = 1.1 + .25 * day; scene.environmentIntensity = .5 + .08 * day; repaint() },
    /** The tour's section modes: lengthwise or across the nacelle. */
    setMode(next: SectionMode, at = 0) { tools.setSection(next === 'none' ? undefined : ACROSS[next], at) },
    /** The partial section: the housings (gearbox, generator, bearing, cover) opened, what turns inside them whole. */
    setPartial: (on: boolean) => tools.setOpenShells(on),
    /** The shaft direction in the nacelle frame (towards the rotor). */
    shaft: () => shaft.clone(),
    update(dt: number, values: Partial<Record<Signal, number | null>>, motion: boolean, eye: Vector3) {
      applyValues(model, values, motion); spin(model, dt); tools.aim(eye)
    },
    dispose() {
      pmrem.dispose(); env.dispose(); key.shadow.dispose(); tools.dispose()
      model.root.traverse(o => { if (o instanceof Mesh) { o.geometry.dispose(); (o.material as Material).dispose() } })
    },
  }
}
const STONE = /cover|spinner|tower-top|transformer-room/

const DAY_SKY = new Color('#a9c3d8'), DUSK_SKY = new Color('#d6a988'), NIGHT_SKY = new Color('#0b1725')
const NOON_SUN = new Color('#fff1d6'), LOW_SUN = new Color('#ffb377'), DAY_HEMI = new Color('#dceaf6'), NIGHT_HEMI = new Color('#6f86a8')

/** Site scene: the ridge with Atlas ground and maquis around the chosen unit, lit by the local sun. */
export async function siteStage(repaint: () => void, abort: AbortSignal, unit: number) {
  const model = await loadScene('site', abort)
  const scene = new Scene()
  const background = DAY_SKY.clone(), fog = new FogExp2('#b9cbd8', 1.6e-5)
  scene.background = background; scene.fog = fog
  const sun = new DirectionalLight('#fff1d6', 2.6), offset = new Vector3(-900, 1400, 600)
  sun.castShadow = true
  Object.assign(sun.shadow.camera, { left: -180, right: 180, top: 180, bottom: -180, near: 10, far: 4000 })
  sun.shadow.mapSize.set(2048, 2048); sun.shadow.normalBias = .4
  const sky = new HemisphereLight('#dceaf6', '#6d604a', 1.25)
  scene.add(model.root, sun, sun.target, sky)
  if (model.terrain) {
    const aerial = new TextureLoader().load(aerialImage)
    aerial.colorSpace = SRGBColorSpace; aerial.wrapS = aerial.wrapT = MirroredRepeatWrapping; aerial.anisotropy = 8
    dressGround(model.terrain, aerial)
    const foot = model.root.getObjectByName(`WTG-${unit}`)
    if (foot) addScrub(model, foot.position)
  }
  const ground = model.terrain ? new Box3().setFromObject(model.terrain) : new Box3(new Vector3(-2000, 0, -1500), new Vector3(2000, 1000, 1500))
  const field = model.terrain && heightField(model.terrain)
  /** Terrain height under (x, z), on the near terrain mesh's triangles. */
  const groundHeight = (x: number, z: number) => field?.(x, z) ?? 0
  return {
    scene, model, ground, groundHeight, toneMapping: NoToneMapping as ToneMapping, exposure: 1,
    /** Light by the hour, as Atlas lights its model, the sky and fog going to dusk and night colours. */
    daylight(s: SunAt) {
      const day = MathUtils.clamp(s.up * 6, 0, 1), dusk = 1 - MathUtils.clamp(Math.abs(s.up) * 8, 0, 1)
      const lit = MathUtils.smoothstep(s.up, -.12, .08)
      offset.set(s.east, Math.max(.06, s.up), -s.north).setLength(1700)
      sun.intensity = 2.6 * day
      sun.color.copy(LOW_SUN).lerp(NOON_SUN, MathUtils.clamp(s.up * 4, 0, 1))
      sky.intensity = .2 + lit * 1.05
      sky.color.copy(NIGHT_HEMI).lerp(DAY_HEMI, lit)
      background.copy(NIGHT_SKY).lerp(DAY_SKY, lit).lerp(DUSK_SKY, dusk * .45)
      fog.color.copy(background)
      repaint()
    },
    update(dt: number, values: Partial<Record<Signal, number | null>>, motion: boolean, target: Vector3) {
      applyValues(model, values, motion); spin(model, dt)
      if (!sun.target.position.equals(target)) { sun.target.position.copy(target); repaint() }
      sun.position.copy(target).add(offset)
    },
    dispose() {
      sun.shadow.dispose()
      model.root.traverse(o => { if (o instanceof Mesh) { o.geometry.dispose(); (o.material as Material).dispose() } })
    },
  }
}

const downward = new Vector3(0, -1, 0)

// The tower door (plants/res/layout.py: Ø4.15 m tower base, sill 0.95 m above the foundation top; turbine.py
// foot(): the landing and stair face the door, which looks along the tower node's +x).
const TOWER_RADIUS = 4.15 / 2, DOOR_SILL = .95
/** The tower node of a turbine; three.js suffixes repeated glTF names (Kule_12). */
const KULE = /^Kule(_\d+)?$/
/** Where one stands on the landing before the door of WTG-n, and the heading out of the door (radians, walk yaw). */
export function towerDoor(model: Loaded, unit: number) {
  const tower = model.root.getObjectByName(`WTG-${unit}`)?.children.find(o => KULE.test(o.name))
  if (!tower) return undefined
  tower.updateWorldMatrix(true, false)
  const spot = tower.localToWorld(new Vector3(TOWER_RADIUS + .55, DOOR_SILL - .04, 0))
  const out = new Vector3(1, 0, 0).transformDirection(tower.matrixWorld).setY(0).normalize()
  return { spot, out, label: tower.localToWorld(new Vector3(TOWER_RADIUS + .2, DOOR_SILL + 2.6, 0)) }
}
/**
 * Arrival in the nacelle off the tower ladder: the left walkway just behind the stair foot, looking across at
 * the walkway past the generator to the transformer room (the stair to the rotor platform is behind). ASSUMPTION: the V90 tower ladder rises through the yaw deck beside the gearbox; the walk-in model has
 * no ladder opening there, so the tour sets one down on the walkway at its head.
 */
export const NACELLE_ENTRY = { spot: new Vector3(-2.25, 0, -1.3), yaw: Math.PI / 2, label: [-2.25, 2.25, -1.3] as XYZ }
/** The nacelle chosen from the tour bar: on the cross walk behind the generator, looking up the drivetrain to the rotor. */
export const NACELLE_VIEW = { spot: [-5.45, 0, -.6] as XYZ, yaw: -Math.PI / 2 }

/** Walking on the ridge: terrain plus foundations and stairs; towers and the substation block the way. */
export function siteWalker(stage: Awaited<ReturnType<typeof siteStage>>) {
  // Only what stands on the ground: of each turbine its tower (the nacelle and rotor are 80 m up).
  const structures = stage.model.root.children.flatMap(o => {
    if (o === stage.model.terrain || o.userData.role === 'terrain' || o.userData.role === 'ring' || o.name === 'maquis') return []
    if (/^WTG-\d+$/.test(o.name)) return o.children.filter(c => KULE.test(c.name))
    return [o]
  })
  const grid = triangleGrid(structures), from = new Vector3()
  const level = (x: number, z: number, feet: number) => {
    let y = stage.groundHeight(x, z)
    const far = Math.max(.1, feet + 1 - y), d = grid.hit(from.set(x, feet + .9, z), downward, far)
    if (d != null && feet + .9 - d > y) y = feet + .9 - d
    return y
  }
  const { min, max } = stage.ground
  return {
    start(x: number, z: number) { return new Vector3(x, level(x, z, 3000), z) },
    /** The level one would stand on under (x, z) near height y. */
    find(x: number, z: number, y: number) { return new Vector3(x, level(x, z, y + 1), z) },
    headroom: () => Infinity,
    move(feet: Vector3, dx: number, dz: number) {
      const tryStep = (sx: number, sz: number) => {
        const x = feet.x + sx, z = feet.z + sz
        if (x < min.x + 5 || x > max.x - 5 || z < min.z + 5 || z > max.z - 5) return null
        const step = new Vector3(sx, 0, sz), length = step.length()
        if (length > 1e-4) {
          step.divideScalar(length)
          for (const h of [.5, 1.4]) if (grid.hit(from.set(feet.x, feet.y + h, feet.z), step, length + .35) != null) return null
        }
        const y = level(x, z, feet.y)
        return y > feet.y + .7 ? null : new Vector3(x, y, z)
      }
      return tryStep(dx, dz) ?? tryStep(dx, 0) ?? tryStep(0, dz) ?? feet
    },
  }
}

// Walk-in nacelle (plants/res/nacelle.py: WALK, CROSS, STAIR, PLATFORM, the wall cabinets): the floors one
// stands on, the ship stairs as ramps, and what blocks the body. Nacelle frame: x towards the rotor, z across.
type Area = { x0: number; x1: number; z0: number; z1: number; y: number; y1?: number; head?: number }
type Box = { x0: number; x1: number; y0: number; y1: number; z0: number; z1: number }
const both = <T extends { z0: number; z1: number }>(a: T): T[] => [a, { ...a, z0: -a.z1, z1: -a.z0 }]
const AREAS: Area[] = [
  ...both({ x0: -5.05, x1: -1.95, z0: .9, z1: 2.08, y: 0 }), // walkways between railing and wall, up to the stair foot
  { x0: -5.9, x1: -5.05, z0: -2.05, z1: 2.05, y: 0 }, // cross walk behind the generator
  { x0: -7.3, x1: -5.9, z0: -1.9, z1: 1.9, y: 0 }, // transformer room
  ...both({ x0: -1.95, x1: -.75, z0: 1.08, z1: 1.72, y: 0, y1: 1.75 }), // ship stairs (ramp along x)
  ...both({ x0: -.75, x1: 2.15, z0: 1.08, z1: 1.82, y: 1.75, head: 1.45 }), // platforms by the main bearing: crouch
]
const COLLIDERS: Box[] = [
  { x0: -4.34, x1: -2.2, y0: 0, y1: 2, z0: -2.11, z1: -1.62 }, // converter
  { x0: -4.45, x1: -3.55, y0: 0, y1: 1.8, z0: 1.62, z1: 2.09 }, // top controller
  { x0: -3.1, x1: -2, y0: 0, y1: 1.25, z0: 1.63, z1: 2.14 }, // hydraulic unit
  { x0: -5.3, x1: -5, y0: 0, y1: .4, z0: 1.75, z1: 2.05 }, // cooling pump
  { x0: -5.69, x1: -5.41, y0: 1.6, y1: 2.2, z0: 1.71, z1: 1.99 }, // expansion tank
  { x0: -4.9, x1: -4.5, y0: .07, y1: .43, z0: -2.06, z1: -1.9 }, { x0: -5.7, x1: -5.3, y0: .07, y1: .43, z0: -2.06, z1: -1.9 }, // heaters
  ...both({ x0: -5.81, x1: -5.69, y0: 0, y1: 3.2, z0: 1.54, z1: 1.66 }), // crane posts
  ...both({ x0: -5.93, x1: -5.8, y0: 0, y1: 2.8, z0: .45, z1: 1.95 }), // transformer room wall, the slid-open door against it
  { x0: -7.11, x1: -6.39, y0: 0, y1: 1.94, z0: -1, z1: 1 }, // transformer
]
const within = (r: { x0: number; x1: number; z0: number; z1: number }, x: number, z: number) => x >= r.x0 && x <= r.x1 && z >= r.z0 && z <= r.z1
const height = (a: Area, x: number) => a.y1 == null ? a.y : a.y + (a.y1 - a.y) * (x - a.x0) / (a.x1 - a.x0)

/** Walking in the nacelle: on the walkways, cross walk, stairs and platforms; cabinets and walls block. */
export function nacelleWalker() {
  const blocked = (x: number, z: number, y: number) => COLLIDERS.some(b => b.y0 < y + 1.8 && b.y1 > y + .3
    && x > b.x0 - .25 && x < b.x1 + .25 && z > b.z0 - .25 && z < b.z1 + .25)
  const area = (x: number, z: number, y: number, reach = .45) => {
    let best: Area | undefined, gap = Infinity
    for (const a of AREAS) {
      if (!within(a, x, z)) continue
      const d = Math.abs(height(a, x) - y)
      if (d <= reach && d < gap) { best = a; gap = d }
    }
    return best
  }
  return {
    find(x: number, z: number, y: number) { const a = area(x, z, y, 3); return a ? new Vector3(x, height(a, x), z) : undefined },
    start(x: number, z: number, y: number) {
      const a = area(x, z, y, 3)
      return a ? new Vector3(x, height(a, x), z) : NACELLE_ENTRY.spot.clone() // else from the ladder head
    },
    /** The highest the eyes may be above the feet here (the platforms sit under the roof). */
    headroom(feet: Vector3) { return area(feet.x, feet.z, feet.y)?.head ?? Infinity },
    move(feet: Vector3, dx: number, dz: number) {
      for (const [sx, sz] of [[dx, dz], [dx, 0], [0, dz]]) {
        const x = feet.x + sx, z = feet.z + sz, a = area(x, z, feet.y)
        if (!a) continue
        const h = height(a, x)
        if (blocked(x, z, h)) continue
        return new Vector3(x, h, z)
      }
      return feet
    },
  }
}
