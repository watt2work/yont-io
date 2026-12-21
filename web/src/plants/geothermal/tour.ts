import {
  ACESFilmicToneMapping, Color, DirectionalLight, FogExp2, HemisphereLight, MathUtils, Scene, Vector3, type ToneMapping,
} from 'three'
import { triangleGrid } from '../tour/triangleGrid'
import type { SunAt, TourTag, TourView, Walker, XYZ } from '../tour/types'
import type { HeightField } from './ground'
import type { Loaded } from './model'

/**
 * Gediz JES in the plant tour (tourPlant.ts): the modelled site (plants/jes/yont_io.py) with viewpoints and live
 * tags. The plant is an open-air binary (ORC) unit, so there is no hall: the two scenes are the field (wells,
 * reinjection, 154 kV) and the plant, on the one site model.
 */
export type TourScene = 'field' | 'plant'
type Spec = { id: string; scene: TourScene; name?: string; info: string; channels: string[] }

const well = (n: number) => [`well_${n}_flow`, `well_${n}_wellhead_pressure`, `well_${n}_wellhead_temperature`]
const level = (n: number) => [`turbine_${n}_inlet_pressure`, `turbine_${n}_inlet_temperature`, `turbine_${n}_working_fluid_flow`]
const condenser = (n: number) => [`condenser_${n}_fan_speed`, `condenser_${n}_condensing_pressure`, `condenser_${n}_condensate_temperature`]

// Tags by the scene's label text: the label gives the place, this table what it shows.
const TAGS: Record<string, Spec> = {
  'Kuyu 1': { id: 'well-1', scene: 'field', channels: well(1), info: 'Üretim kuyusu: kuyu başı vanaları ve ölçüm. Akışkan, yalıtımlı hatla santrale iner.' },
  'Kuyu 2': { id: 'well-2', scene: 'field', channels: well(2), info: 'Üretim kuyusu: kuyu başı vanaları ve ölçüm. Akışkan, yalıtımlı hatla santrale iner.' },
  'Kuyu 3': { id: 'well-3', scene: 'field', channels: well(3), info: 'Üretim kuyusu: kuyu başı vanaları ve ölçüm. Akışkan, yalıtımlı hatla santrale iner.' },
  Reenjeksiyon: { id: 'reinjection', name: 'Reenjeksiyon kuyusu', scene: 'field', channels: ['reinjection_temperature'],
    info: 'Isısı alınmış akışkan bu kuyudan rezervuara geri basılır.' },
  'Şalt sahası': { id: 'substation', name: 'Şalt sahası ve sayaç', scene: 'field', channels: ['plant_meter_power', 'auxiliary_power'],
    info: 'Santral trafosu, 154 kV şalt sahası ve satış sayacı; enerji iletim hattıyla şebekeye verilir.' },
  'Eşanjörler': { id: 'exchangers', name: 'Eşanjörler', scene: 'plant',
    channels: ['brine_supply_flow', 'brine_supply_temperature', 'brine_supply_pressure', 'exchanger_differential_pressure'],
    info: 'Jeotermal akışkan ön ısıtıcı ve buharlaştırıcılarda ısısını pentana verir, sonra reenjeksiyona gider.' },
  'Türbin I': { id: 'turbine-1', scene: 'plant', channels: level(1), info: 'Yüksek basınç kademesi: buharlaşan pentan türbinde genişleyip jeneratörü çevirir.' },
  'Türbin II': { id: 'turbine-2', scene: 'plant', channels: level(2), info: 'Alçak basınç kademesi: ikinci pentan çevrimi, akışkandan kalan ısıyı kullanır.' },
  'Jeneratör': { id: 'generator', scene: 'plant', channels: ['active_power', 'stator_temperature', 'bearing_temperature'],
    info: 'İki türbin kademesinin ortak jeneratörü.' },
  'Kondenser 1': { id: 'condenser-1', scene: 'plant', channels: condenser(1), info: 'Hava soğutmalı kondenser: fanlar pentan buharını yoğuşturur ve ölçülen fan hızıyla döner.' },
  'Kondenser 2': { id: 'condenser-2', scene: 'plant', channels: condenser(2), info: 'Hava soğutmalı kondenser: fanlar pentan buharını yoğuşturur ve ölçülen fan hızıyla döner.' },
  'Kontrol binası': { id: 'control', name: 'Kontrol binası', scene: 'plant', channels: ['active_power', 'auxiliary_power', 'outdoor_air_temperature'],
    info: 'Kumanda ve elektrik binası: santral kumandası, koruma panoları ve iç ihtiyaç.' },
}

const PLANT_VIEWS = ['plant', 'turbine', 'exchangers', 'condenser']

/** Viewpoints and tags of each scene from the loaded model: places from the GLB, wells and reinjection framed from their labels. */
export function tourContent(model: Loaded, ground: HeightField) {
  const tags: Record<TourScene, TourTag[]> = { field: [], plant: [] }
  for (const label of model.labels) {
    const spec = TAGS[label.text]
    if (!spec) continue
    const name = (spec.name ?? model.names[label.equipmentId ?? spec.id] ?? label.text).split(' · ')[0]
    tags[spec.scene].push({ id: spec.id, name, info: spec.info, channels: spec.channels, at: label.at })
  }
  const view = (id: string): TourView | undefined => {
    const v = model.viewpoints[id]
    return v && { id, name: model.viewpointNames[id] ?? id, camera: v.at, target: v.look }
  }
  // A well seen from beyond it, with the plant behind: 65 m out, 26 m up, never under the ground.
  const framed = (tag: TourTag): TourView => {
    const target = new Vector3(tag.at[0], ground.height(tag.at[0], tag.at[2]) + 5, tag.at[2])
    const out = new Vector3(target.x, 0, target.z).normalize()
    const eye = target.clone().addScaledVector(out, 65)
    eye.y = Math.max(target.y + 26, ground.height(eye.x, eye.z) + 8)
    return { id: tag.id, name: tag.name, camera: eye.toArray() as XYZ, target: target.toArray() as XYZ }
  }
  const some = (list: (TourView | undefined)[]) => list.filter((v): v is TourView => !!v)
  const views: Record<TourScene, TourView[]> = {
    field: some([view('overview'), ...tags.field.filter(t => t.id !== 'substation').map(framed), view('substation')]),
    plant: some(PLANT_VIEWS.map(view)),
  }
  return { views, tags }
}

const DAY_SKY = new Color('#b4cbe0'), DUSK_SKY = new Color('#d6a988'), NIGHT_SKY = new Color('#0b1725')
const NOON_SUN = new Color('#fff0d4'), LOW_SUN = new Color('#ffb377'), DAY_HEMI = new Color('#e2edf6'), NIGHT_HEMI = new Color('#6f86a8')

/**
 * A scene's sky, sun and fill around the site model, lit by the sun of the chosen time. The model itself is
 * shared by the two scenes: the tour plant moves it into the scene on show.
 */
export function siteStage(repaint: () => void) {
  const scene = new Scene()
  const background = DAY_SKY.clone(), fog = new FogExp2(DAY_SKY.clone(), 2.2e-5)
  scene.background = background; scene.fog = fog
  const sun = new DirectionalLight(NOON_SUN, 2.7)
  sun.castShadow = true
  Object.assign(sun.shadow.camera, { left: -160, right: 160, top: 160, bottom: -160, near: 10, far: 4000 })
  sun.shadow.mapSize.set(2048, 2048); sun.shadow.normalBias = .4
  const sky = new HemisphereLight(DAY_HEMI, '#7a6a50', 1.2)
  scene.add(sun, sun.target, sky)
  const sunOffset = new Vector3(-700, 1300, 900)
  return {
    scene, toneMapping: ACESFilmicToneMapping as ToneMapping,
    /** Keeps the shadowed square of the sun around what one looks at. */
    follow(target: Vector3) { sun.target.position.copy(target); sun.position.copy(target).add(sunOffset); sun.target.updateMatrixWorld() },
    /** Light by the hour, as the other plant tours and Atlas light their models. */
    daylight(s: SunAt) {
      const day = MathUtils.clamp(s.up * 6, 0, 1), dusk = 1 - MathUtils.clamp(Math.abs(s.up) * 8, 0, 1)
      const lit = MathUtils.smoothstep(s.up, -.12, .08)
      sunOffset.set(s.east, Math.max(.06, s.up), -s.north).setLength(1600)
      sun.position.copy(sun.target.position).add(sunOffset)
      sun.intensity = 2.7 * day
      sun.color.copy(LOW_SUN).lerp(NOON_SUN, MathUtils.clamp(s.up * 4, 0, 1))
      sky.intensity = .2 + lit * (.6 + .5 * Math.max(0, s.up))
      sky.color.copy(NIGHT_HEMI).lerp(DAY_HEMI, lit)
      background.copy(NIGHT_SKY).lerp(DAY_SKY, lit).lerp(DUSK_SKY, dusk * .45)
      fog.color.copy(background)
      repaint()
    },
    dispose() { sun.shadow.dispose() },
  }
}

const down = new Vector3(0, -1, 0)
/** Walking on the site: terrain plus the tops of structures; buildings, vessels and pipe racks block the way. */
export function siteWalker(model: Loaded, ground: HeightField): Walker {
  const structures = model.root.children.filter(o => o.userData?.role !== 'terrain' && o.userData?.role !== 'ring')
  const grid = triangleGrid(structures), from = new Vector3(), { x0, x1, z0, z1 } = ground.bounds
  const level = (x: number, z: number, feet: number) => {
    let y = ground.height(x, z)
    const far = Math.max(.1, feet + 1 - y), d = grid.hit(from.set(x, feet + .9, z), down, far)
    if (d != null && feet + .9 - d > y) y = feet + .9 - d
    return y
  }
  return {
    start(x: number, z: number) { return new Vector3(x, level(x, z, ground.height(x, z) + 60), z) },
    move(feet: Vector3, dx: number, dz: number) {
      const tryStep = (sx: number, sz: number) => {
        const x = feet.x + sx, z = feet.z + sz
        if (x < x0 + 40 || x > x1 - 40 || z < z0 + 40 || z > z1 - 40) return null
        const step = new Vector3(sx, 0, sz), length = step.length()
        if (length > 1e-4) { // wall ahead at knee and chest height
          step.divideScalar(length)
          for (const h of [.5, 1.4]) if (grid.hit(from.set(feet.x, feet.y + h, feet.z), step, length + .35) != null) return null
        }
        const y = level(x, z, feet.y)
        if (y > feet.y + .7) return null
        return new Vector3(x, y, z)
      }
      return tryStep(dx, dz) ?? tryStep(dx, 0) ?? tryStep(0, dz) ?? feet
    },
  }
}
