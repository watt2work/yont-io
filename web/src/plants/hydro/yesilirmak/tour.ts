import {
  ACESFilmicToneMapping, Color, MathUtils, DirectionalLight, HemisphereLight, Mesh, NoToneMapping, PMREMGenerator,
  Raycaster, Scene, Vector3,
  type Material, type Object3D, type ToneMapping, type WebGLRenderer,
} from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { triangleGrid } from '../../tour/triangleGrid'
import type { Channel, Values } from '../model'
import { CREST, HALL, LEVEL, PORTAL, SWITCHYARD, TOWER, UNIT_X, YARD, groundHeight, toLocal, toWorld, yesilirmakShots } from './exterior'
import { BAY, CONTROL, DECK, FLOOR, UNIT, floorGaps, hallAreas, hallColliders, machineHall, type Area } from './hall'
import { hallEquipment, type Box } from './hallEquipment'
import { pairedInspection } from '../../twin/paired'
import { unitInspection } from '../unitStage'
import { exteriorStage } from './stage'

/**
 * Whole-plant inspection (Plants → "Santrali gez"): the site and the machine hall as walkable scenes
 * with viewpoints and live tags, in the spirit of the first stand-alone plant viewer.
 */
export type TourScene = 'site' | 'hall'
type XYZ = [number, number, number]
export type TourView = { id: string; name: string; target: XYZ; camera: XYZ; cut?: boolean }
/** part: the unit component the tag opens in the inspection. */
export type TourTag = { id: string; name: string; info: string; at: XYZ; channels: Channel[]; below?: boolean; part?: string; view?: { camera: XYZ; target: XYZ } }

const site = (x: number, y: number, z: number): XYZ => { const [wx, wz] = toWorld(x, z); return [wx, y, wz] }
const shotView = (id: keyof typeof yesilirmakShots, name: string): TourView => ({ id, name, ...yesilirmakShots[id] })
const zm = (HALL.z0 + HALL.z1) / 2

export const tourViews: Record<TourScene, TourView[]> = {
  site: [
    shotView('site', 'Tesis bütünü'),
    { id: 'crest', name: 'Baraj kreti', target: site(4, CREST - 6, 40), camera: site(-70, CREST + 30, -60) },
    shotView('intake', 'Su alma yapısı'),
    shotView('spillway', 'Dolusavak'),
    shotView('outlet', 'Dolusavak çıkışı'),
    shotView('powerhouse', 'Santral binası'),
    shotView('switchyard', 'Şalt sahası'),
    shotView('transformer', 'Ana trafo'),
  ],
  hall: [
    { id: 'hall', name: 'Makine salonu', target: [UNIT.x + 1, FLOOR + 1.5, zm - 1], camera: [BAY + 1.2, DECK + 3.2, zm + 8.5] },
    { id: 'floor', name: 'Jeneratör katı', target: [UNIT.x, FLOOR + 2.2, zm], camera: [UNIT.x + 10, FLOOR + 1.7, zm - 6.5] },
    { id: 'section', name: 'Ünite kesiti', target: [UNIT.x, -3.5, zm], camera: [UNIT.x + 11, FLOOR + 2.5, zm - 2], cut: true },
    { id: 'valve', name: 'Vana çukuru', target: [116, -2.6, 64], camera: [123.5, FLOOR + 5.5, 57.5] },
    // Leaning over the gallery rail (the eye just past the handrail, so neither rail nor grating is in view),
    // past the stair tower, looking down the length of the hall toward the erection bay.
    { id: 'gallery', name: 'Galeri', target: [130, FLOOR + 3.5, zm + 7], camera: [HALL.x0 + 13, DECK + 1.9, HALL.z0 + 2.65] },
    { id: 'crane', name: 'Köprülü vinç', target: [UNIT.x + 8, DECK + 9, zm], camera: [BAY + 2, DECK + 4, HALL.z0 + 4] },
    { id: 'control', name: 'Kumanda odası', target: [BAY + 6.6, CONTROL.y + 1.2, zm - 2.2], camera: [BAY + 1.3, CONTROL.y + 2.3, zm + 6.5] }, // from the downstream corner across the desks to the video walls
  ],
}

export const tourTags: Record<TourScene, TourTag[]> = {
  site: [
    { id: 'dam', name: 'Baraj ve rezervuar', info: 'Beton ağırlık barajı, kret 416 m. Normal su kotu 412 m.', at: site(-6, CREST + 8, 70), channels: ['headwater_level'] },
    { id: 'intake', name: 'Su alma yapısı', info: 'Izgaralı su alma kulesi ve kapakları; cebri boru tüneline girer.', at: site(TOWER[0], CREST + 16, TOWER[1]), channels: ['turbine_flow'] },
    { id: 'spillway', name: 'Dolusavak', info: 'Üç radyal kapaklı dolusavak, sol sahilde şut ve enerji kırıcı havuz.', at: site(16, CREST + 12, -126), channels: ['spillway_flow'] },
    { id: 'penstock', name: 'Cebri boru', info: 'Ø4,6 m çelik cebri boru: sağ sahil tüneli, portal, açık hat, ankraj bloğu.', at: [toWorld(PORTAL.x, PORTAL.z)[0], PORTAL.y + 8, toWorld(PORTAL.x, PORTAL.z)[1]], channels: ['penstock_pressure'] },
    { id: 'powerhouse', name: 'Santral binası', info: 'Tek Francis ünitesi, 60 MW, 250 d/d, 10,5 kV.', at: site(130, YARD + 34, 62), channels: ['active_power', 'guide_vane_position'] },
    { id: 'tailrace', name: 'Kuyruk suyu kanalı', info: 'Emme borusu çıkışından nehre açık kanal.', at: site(UNIT_X - 4, YARD - 6, 22), channels: ['tailwater_level', 'net_head'] },
    { id: 'switchyard', name: 'Şalt sahası', info: '154 kV hava yalıtımlı şalt sahası: trafo fideri ve hat fideri, tek bara.', at: site(196, SWITCHYARD + 15, 80), channels: ['active_power'] },
    { id: 'transformer', name: 'Ana trafo', info: 'Ana trafo: 75 MVA, 10,5/154 kV, ONAF. Yangın duvarları arasında, yağ çukurunun üstünde raylarda durur.', at: site(133, YARD + 13, 80), channels: ['active_power'] },
    { id: 'outlet', name: 'Dolusavak çıkışı', info: 'Şuttan gelen su enerji kırıcı havuzda hidrolik sıçramayla yavaşlar, eşik ve apron üzerinden nehre katılır.', at: site(432, 24, 40), channels: ['spillway_flow'] },
  ],
  hall: [
    { id: 'generator', name: 'Jeneratör', info: 'Senkron jeneratör: stator gövdesi, hava-su soğutucuları, üst yatak köprüsü.', at: [UNIT.x - 2.2, FLOOR + 4.6, zm - 2.2], channels: ['active_power'], part: 'stator-frame' },
    { id: 'bearing', name: 'Yatak grubu', info: 'Taşıyıcı ve kılavuz yataklar; C01 bu yatak pabuçlarının sıcaklığını izler.', at: [UNIT.x + .6, FLOOR + 3.9, zm + .6], channels: ['bearing_temperature'], part: 'thrust-bearing' },
    { id: 'turbine', name: 'Francis türbini', info: 'Spiral gövde, ayar kanatları ve çark; jeneratör katının altında.', at: [UNIT.x + 2.4, -1.4, zm + 2.4], channels: ['turbine_flow', 'guide_vane_position'], below: true, part: 'runner' },
    { id: 'valve', name: 'Ana giriş vanası', info: 'Kelebek vana, karşı ağırlıklı kol ve servomotor; söküm parçası ve baypas.', at: [UNIT.x + 3.4, -.6, zm + 4.3], channels: ['penstock_pressure'], below: true, part: 'inlet-valve' },
    { id: 'draft', name: 'Emme borusu', info: 'Dirsekli emme borusu kuyruk suyu kanalına açılır.', at: [UNIT.x, -4.6, zm - 4.8], channels: ['tailwater_level', 'net_head'], below: true, part: 'draft-elbow' },
    { id: 'governor', name: 'Regülatör basınç ünitesi', info: 'Yağ tankı, motor-pompalar ve akümülatörler ayar halkası servomotorlarını besler.', at: [105.8, FLOOR + 3.2, 67.4], channels: ['guide_vane_position'], view: { camera: [106.3, FLOOR + 3.8, 60.6], target: [104.8, FLOOR + 1.1, 67.3] } },
    { id: 'governor-cabinet', name: 'Regülatör panosu', info: 'Hız ve güç regülatörü; ayar kanadı açıklığı komutunu basınç ünitesine verir.', at: [103.15, FLOOR + 2.6, 67.6], channels: ['guide_vane_position'], view: { camera: [103.9, FLOOR + 2.6, 62.8], target: [103, FLOOR + 1.2, 67.6] } },
    { id: 'boards', name: 'Ünite kumanda panoları', info: 'Ünite kumanda, koruma, senkronizasyon ve gerilim regülatörü panoları.', at: [124, FLOOR + 3.1, 68.2], channels: ['active_power'], view: { camera: [124.6, FLOOR + 2.8, 62.6], target: [124, FLOOR + 1.2, 68.3] } },
    { id: 'excitation', name: 'Uyartım kabinleri', info: 'Uyartım trafosu, tristör köprüleri ve alan kesicisi; jeneratörün rotor akımını verir.', at: [131, FLOOR + 3.3, 68.2], channels: [], view: { camera: [130.4, FLOOR + 2.8, 62.8], target: [131, FLOOR + 1.3, 68.3] } },
    { id: 'cooling', name: 'Soğutma suyu skidi', info: 'Dubleks süzgeç, iki pompa (biri yedek) ve plakalı eşanjör; jeneratör ve yatak soğutucularını besler.', at: [113.4, FLOOR + 3.4, 47.2], channels: [], view: { camera: [118.5, FLOOR + 4.6, 53.5], target: [113.5, FLOOR + .9, 46.8] } },
    { id: 'oil', name: 'Yatak yağlama ünitesi', info: 'Yağ tankı, iki pompa, filtre ve yağ soğutucusu; yatak pabuçlarını yağlar.', at: [122.6, FLOOR + 2.4, 46.2], channels: ['bearing_temperature'], view: { camera: [122.4, FLOOR + 2.6, 51.4], target: [121.2, FLOOR + .9, 46.1] } },
    { id: 'air', name: 'Basınçlı hava istasyonu', info: 'İki kompresör, kurutucu ve iki 1 m³ tank; jeneratör frenleri ve salmastralar için.', at: [130.4, FLOOR + 2.9, 46.1], channels: [], view: { camera: [132.6, FLOOR + 3.2, 52.4], target: [130, FLOOR + 1, 46.2] } },
    { id: 'spare', name: 'Yedek Francis çarkı', info: 'Ø3,1 m paslanmaz yedek çark, taşıma sehpasında ahşap takozlar üzerinde.', at: [128, FLOOR + 2.5, 52.6], channels: [] },
    { id: 'co2', name: 'Jeneratör CO2 söndürme tüpleri', info: '14 adet 45 kg CO2 tüpü; jeneratör içindeki yangını boğar.', at: [144.4, DECK + 2.9, 68.3], channels: [] },
    { id: 'crane', name: 'Köprülü vinç', info: '250 t çift kirişli vinç; montaj alanından kuyuya parça indirir.', at: [UNIT.x + 9, DECK + 14.8, HALL.z0 + 3], channels: [] },
    { id: 'control', name: 'Kumanda odası', info: 'Santral kumanda odası, makine salonunu görür. Jeneratör katındaki nehir tarafı kapıdan merdivenle çıkılır.', at: [BAY + 2, 16.3, zm], channels: [] },
  ],
}

/**
 * Section modes of the hall inspection: none; the partial section (generator floor and the unit's front slice
 * opened, as built); a vertical cutting plane along the waterway (long, across x) or across it (cross, across z),
 * at an offset from the unit axis, taking off the side towards the eye (twin/section.ts).
 */
export type SectionMode = 'none' | 'partial' | 'long' | 'cross'
type Unit = ReturnType<typeof machineHall>['unit']
const ACROSS = { long: new Vector3(1, 0, 0), cross: new Vector3(0, 0, 1) }

/**
 * Machine hall scene: the hall, the unit at plant proportions, room lighting, and the shared inspection tools
 * (twin/inspect.ts) over the unit, the same as the Plants views, with the pit and the floor over it cut and
 * see-through with the unit.
 */
export function hallStage(renderer: WebGLRenderer, repaint: () => void) {
  const scene = new Scene()
  scene.background = new Color('#dfe4e2')
  const hall = machineHall(repaint)
  const equipment = hallEquipment(repaint)
  hall.root.add(equipment.root) // with the hall: hidden when a part is shown alone
  const pmrem = new PMREMGenerator(renderer), env = pmrem.fromScene(new RoomEnvironment(), .04)
  scene.environment = env.texture; scene.environmentIntensity = .55
  const sky = new HemisphereLight('#f4f6f2', '#8a857c', 1.1)
  const sun = new DirectionalLight('#fff1dc', 1.6)
  sun.position.set(UNIT.x - 30, DECK + 40, HALL.z0 - 30); sun.target.position.set(UNIT.x + 8, FLOOR, (HALL.z0 + HALL.z1) / 2)
  sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.normalBias = .04
  Object.assign(sun.shadow.camera, { left: -38, right: 38, top: 34, bottom: -34, near: 1, far: 160 })
  scene.add(hall.root, sky, sun, sun.target)

  // The closed unit carries the plane cut (with the pit round it); the unit opened as built (the partial section) is
  // built on first use, its tools following the same state: the two builds of the Plants turbine section (twin/paired.ts).
  renderer.localClippingEnabled = true
  const pitMaterials = hall.pit.map(p => p.material as Material)
  const tools = (unit: Unit, around?: Mesh[]) => ({ unit, body: unit.body, tools: unitInspection(unit, repaint, { root: unit.body, plain: false, centre: UNIT.clone(), around }) })
  const pair = pairedInspection(tools(hall.unit, hall.pit), () => tools(hall.openUnit()), repaint)
  let mode: SectionMode = 'none', seeThrough = false, alone = false, travel = 0
  /** The hall round the unit from the state: which unit shows, the floors over the pit, the section walls. */
  function arrange() {
    const partial = mode === 'partial'
    const body = pair.shown().body, opened = pair.builds()[1]?.body
    for (const child of hall.root.children) {
      let on = true
      if (child === hall.unit.body) on = !partial
      else if (child === opened) on = partial
      else if (child === hall.frontFloor) on = !partial
      else if (child === hall.sectionWalls) on = mode !== 'none'
      child.visible = on && (!alone || child === body)
    }
    repaint()
  }
  const under = (o: Object3D | null, body: Object3D) => { for (; o; o = o.parent) if (o === body) return true; return false }

  return {
    scene, hall, toneMapping: ACESFilmicToneMapping as ToneMapping,
    /** The unit's parts, for the part card. */
    parts: pair.parts,
    /** Station equipment: its items (for tags) and the footprints the walk goes round. */
    equipment: equipment.items, colliders: [...equipment.colliders, ...hallColliders],
    /** Daylight from the local sun: the sun through the clerestory fades out at night; the lamps stay on. */
    daylight(s: SunAt) {
      const day = MathUtils.clamp(s.up * 6, 0, 1)
      sun.intensity = 1.6 * day; sky.intensity = .85 + .25 * day; scene.environmentIntensity = .5 + .05 * day
      repaint()
    },
    setSection(next: SectionMode, at = 0) {
      mode = next
      pair.setPartial(next === 'partial')
      pair.setSection(next === 'long' || next === 'cross' ? ACROSS[next] : undefined, at)
      arrange()
    },
    setXray(on: boolean) { seeThrough = on; pair.setXray(on) },
    setFocus(id?: string) { if (!id) alone = false; pair.setFocus(id); arrange() },
    /** Shows only this part's group of the unit (the hall and the rest hidden); undefined restores. */
    setIsolated(id?: string) { alone = !!id; pair.setIsolated(id); arrange() },
    /** Whether the view reaches below the generator floor (camera and labels may go there). */
    deep: () => mode !== 'none' || seeThrough || alone,
    bounds: (id: string) => pair.bounds(id),
    /** The part under the ray; the hall in front of the unit (a wall, the floor over the pit) takes the click. */
    pick(ray: Raycaster) {
      const { body } = pair.shown()
      for (const hit of ray.intersectObject(hall.root, true)) {
        if (!pair.stops(hit)) continue
        return under(hit.object, body) ? pair.pick(ray) : undefined
      }
      return pair.pick(ray) // only see-through housings on the way
    },
    /** Redraws the control room displays from the unit values. */
    screens: (values: Values) => hall.screens.update(values),
    update(dt: number, gate: number | null, flow: number | null, running: boolean, eye: Vector3) {
      if (running) travel += dt * 1.2
      pair.aim(eye)
      pair.shown().unit.update(travel, gate, flow, (seeThrough || mode === 'long' || mode === 'cross') && pair.calm())
    },
    dispose() {
      pmrem.dispose(); env.dispose(); sun.shadow.dispose(); hall.screens.dispose()
      pair.dispose()
      hall.root.traverse(o => { if (o instanceof Mesh) o.geometry.dispose() })
      for (const m of pitMaterials) m.dispose()
    },
  }
}

/** Site scene (the Atlas/Plants exterior), with a sun that follows the inspected place. */
export type SunAt = { east: number; north: number; up: number }
const DAY_SKY = new Color('#b9d0dc'), DUSK_SKY = new Color('#d6a988'), NIGHT_SKY = new Color('#0b1725')
const NOON_SUN = new Color('#fff1d3'), LOW_SUN = new Color('#ffb377'), DAY_HEMI = new Color('#edf5ff'), NIGHT_HEMI = new Color('#6f86a8')
export function siteStage(repaint: () => void) {
  const stage = exteriorStage(repaint)
  const background = stage.scene.background as Color, fog = stage.scene.fog as { color: Color }
  let waters: { value: number }[] | undefined
  return {
    ...stage, toneMapping: NoToneMapping as ToneMapping,
    /**
     * Light by the hour, as Atlas lights its model (sunlight from the local sun, fading in over the first
     * degrees above the horizon), with the sky, fog and fill going to dusk and night colours.
     */
    daylight(s: SunAt) {
      const day = MathUtils.clamp(s.up * 6, 0, 1), dusk = 1 - MathUtils.clamp(Math.abs(s.up) * 8, 0, 1)
      const lit = MathUtils.smoothstep(s.up, -.12, .08)
      stage.sunOffset.set(s.east, Math.max(.06, s.up), -s.north).setLength(800)
      stage.sun.position.copy(stage.sun.target.position).add(stage.sunOffset)
      stage.sun.intensity = 1.9 * day
      stage.sun.color.copy(LOW_SUN).lerp(NOON_SUN, MathUtils.clamp(s.up * 4, 0, 1))
      stage.sky.intensity = .16 + lit * (.55 + .85 * Math.max(0, s.up))
      stage.sky.color.copy(NIGHT_HEMI).lerp(DAY_HEMI, lit)
      background.copy(NIGHT_SKY).lerp(DAY_SKY, lit).lerp(DUSK_SKY, dusk * .45)
      fog.color.copy(background)
      if (!waters) { waters = []; stage.scene.traverse(o => { const m = (o as Mesh).material as Material | undefined; if (m?.userData.waterLight) waters!.push(m.userData.waterLight) }) }
      for (const w of waters) w.value = .12 + .88 * lit // the sky in the water and the foam dim with the sky
      repaint()
    },
  }
}

const down = new Vector3(0, -1, 0)

/** Walking on the site: terrain plus the tops of structures; buildings and water block the way. */
export function siteWalker(structures: Object3D[]) {
  const grid = triangleGrid(structures), from = new Vector3()
  const level = (x: number, z: number, feet: number) => {
    let y = groundHeight(x, z)
    const far = Math.max(.1, feet + 1 - y), d = grid.hit(from.set(x, feet + .9, z), down, far)
    if (d != null && feet + .9 - d > y) y = feet + .9 - d
    return y
  }
  return {
    start(x: number, z: number) { return new Vector3(x, level(x, z, 400), z) },
    move(feet: Vector3, dx: number, dz: number) {
      const tryStep = (sx: number, sz: number) => {
        const x = feet.x + sx, z = feet.z + sz
        if (Math.abs(x) > 1050 || Math.abs(z) > 850) return null
        const step = new Vector3(sx, 0, sz), length = step.length()
        if (length > 1e-4) { // wall ahead at knee and chest height
          step.divideScalar(length)
          for (const h of [.5, 1.4]) if (grid.hit(from.set(feet.x, feet.y + h, feet.z), step, length + .35) != null) return null
        }
        const y = level(x, z, feet.y)
        if (y > feet.y + .7) return null
        const [lx] = toLocal(x, z), ground = groundHeight(x, z)
        if (y === ground && (lx < 8 ? ground < LEVEL + .3 : ground < 3.3)) return null // reservoir and river
        return new Vector3(x, y, z)
      }
      return tryStep(dx, dz) ?? tryStep(dx, 0) ?? tryStep(0, dz) ?? feet
    },
  }
}

/** Walking in the hall: on the floor, landing or stair flight one stands on; walls, railings and the unit block. */
export function hallWalker(colliders: Box[] = [], unitRadius = 3.6) {
  // Equipment blocks the body (0.3 m round) from knee to head height of the level one stands on.
  const blocked = (x: number, z: number, y: number) => colliders.some(b => b.y0 < y + 1.8 && b.y1 > y + .3
    && x > b.x0 - .3 && x < b.x1 + .3 && z > b.z0 - .3 && z < b.z1 + .3)
  const within = (r: { x0: number; x1: number; z0: number; z1: number }, x: number, z: number) => x >= r.x0 && x <= r.x1 && z >= r.z0 && z <= r.z1
  const height = (a: Area, x: number, z: number) => a.y1 == null ? a.y
    : a.y + (a.y1 - a.y) * (a.along === 'z' ? (z - a.z0) / (a.z1 - a.z0) : (x - a.x0) / (a.x1 - a.x0))
  // The level under (x, z) one can step to from height y: the nearest within a step, none where there is none.
  const level = (x: number, z: number, y: number, reach = .45) => {
    let best: number | undefined
    for (const a of hallAreas) {
      if (!within(a, x, z) || (a.y === FLOOR && a.y1 == null && floorGaps.some(g => within(g, x, z)))) continue
      const h = height(a, x, z)
      if (Math.abs(h - y) <= reach && (best == null || Math.abs(h - y) < Math.abs(best - y))) best = h
    }
    return best
  }
  return {
    /** The level one would stand on under (x, z) near height y, if any. */
    find(x: number, z: number, y: number) { const h = level(x, z, y, 3); return h == null ? undefined : new Vector3(x, h, z) },
    start(x: number, z: number, y: number) {
      const h = level(x, z, y, 3)
      return h != null ? new Vector3(x, h, z) : new Vector3(UNIT.x + 8, FLOOR, (HALL.z0 + HALL.z1) / 2 - 6)
    },
    move(feet: Vector3, dx: number, dz: number) {
      for (const [sx, sz] of [[dx, dz], [dx, 0], [0, dz]]) {
        const x = feet.x + sx, z = feet.z + sz, h = level(x, z, feet.y)
        if (h == null || (Math.abs(h - FLOOR) < .5 && Math.hypot(x - UNIT.x, z - UNIT.z) < unitRadius + .3) || blocked(x, z, h)) continue
        return new Vector3(x, h, z)
      }
      return feet
    },
  }
}
