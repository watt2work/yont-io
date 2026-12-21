import {
  BoxGeometry, CylinderGeometry, ExtrudeGeometry, Group, Mesh, MeshStandardMaterial, Path, PlaneGeometry, RingGeometry, Shape, SphereGeometry, TorusGeometry, Vector3,
  type BufferGeometry, type Material,
} from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { concreteMaterial, deckMaterial, hallFloor, paintedSteel } from '../civilMaterials'
import { projectSurface } from '../surfaceProjection'
import { francisUnit } from '../francis'
import { HALL, UNIT_X, YARD } from './exterior'
import { ceilingMaterial, controlScreens, keyboardMaterial, type ScreenKind } from './screens'

/**
 * Machine hall of the Yeşilırmak powerhouse, in the dam frame of exterior.ts (x downstream, z toward the
 * right bank, y = m above 318). The hall is a pit: the design-flood tailwater (~341 m) is far above the
 * generator floor (318.4 m), so the watertight concrete walls rise to the yard (343.4 m) and the steel
 * superstructure, crane and clerestory windows sit above them, as in the exterior. The east bay is the
 * erection bay at yard level, entered through the gable roller door; the 250 t bridge crane lowers parts
 * from it into the pit. A gallery along the river wall links the yard doors to a stair tower.
 */
export const FLOOR = .37 // generator floor top (unit frame 4.37 with the runner axis at 315 m)
export const DECK = YARD + .4 // erection bay and gallery (yard level)
const EAVE = YARD + 19, RIDGE = EAVE + 4
export const BAY = 136 // pit / erection bay boundary
export const UNIT = new Vector3(UNIT_X, -4, (HALL.z0 + HALL.z1) / 2) // unit origin (runner axis at unit y = 1)
const RAIL = DECK + 11.5 // crane rail top
const { x0, x1, z0, z1 } = HALL
const zm = (z0 + z1) / 2

/**
 * Control room in the substructure under the erection bay, behind the window in the pit's east wall. It is
 * reached from the generator floor through the river-side pit door: a switchback stair in its own well (two
 * flights along x, a landing at the east end) climbs to a landing beside the room's door.
 */
export const CONTROL = { x0: BAY + .6, x1: BAY + 8, z0: zm - 7, z1: zm + 7, y: 12, ceiling: 15.6, door: [BAY + .75, BAY + 1.95] as const }
const WELL = { x0: BAY + .6, x1: BAY + 11.6, z1: CONTROL.z0 - .4, foot: BAY + 1.8, head: BAY + 10.2, upZ: [z0 + 2.7, z0 + 4.5] as const, downZ: [z0 + .6, z0 + 2.4] as const }
const MID = (FLOOR + CONTROL.y) / 2
/** Control room furniture the walk goes round: operator desks and chairs (x0..x1, y0..y1, z0..z1). */
const desks = [0, 1, 2, 3].map(k => CONTROL.z0 + 1.75 + k * 3.5)
const DESK_X = BAY + 3.6, CHAIR_X = BAY + 3.05
export const hallColliders = desks.flatMap(z => [
  { x0: DESK_X, x1: DESK_X + .9, y0: CONTROL.y, y1: CONTROL.y + .8, z0: z - 1.1, z1: z + 1.1 },
  { x0: CHAIR_X - .3, x1: CHAIR_X + .3, y0: CONTROL.y, y1: CONTROL.y + 1.1, z0: z - .3, z1: z + .3 },
])

/** A walkable area: level at y, or a stair flight rising from y at its x0 (z0) end to y1 at its x1 (z1) end. */
export type Area = { x0: number; x1: number; z0: number; z1: number; y: number; y1?: number; along?: 'x' | 'z' }
type Rect = { x0: number; x1: number; z0: number; z1: number }

/**
 * Main inlet valve pit: the inlet pipe runs under the generator floor from the upstream wall to the spiral
 * casing, and the valve sits in a concrete chamber whose floor opening (railed, with a steep stair down on
 * its east side) shows the pipe and the valve from above. The opening stays clear of the generator.
 */
export const VALVE_PIT = { x0: 113.2, x1: 120.6, z0: 59.6, z1: 68, open: 61.6, y: -5 }
const PIT_STAIR = { x0: 119.7, x1: 120.5, top: VALVE_PIT.open, bottom: VALVE_PIT.open + 5.4 }
// Stair tower: 9 flights from the generator floor to the gallery, alternating along x, with landings.
const TOWER = { x: x0 + .4, z: z0 + 2.6, run: 5.2, width: 1.5, rise: (DECK - FLOOR) / 9 }

/** Floor openings and spaces under stairs: the generator floor is not walkable there. */
export const floorGaps: Rect[] = [
  { x0: VALVE_PIT.x0, x1: VALVE_PIT.x1, z0: VALVE_PIT.open, z1: VALVE_PIT.z1 },
  { x0: TOWER.x + 1.4, x1: TOWER.x + 2.8 + TOWER.run, z0: TOWER.z, z1: TOWER.z + 2 * TOWER.width + .2 },
]
/** Walkable areas: the generator floor, the erection bay, the river-side gallery, the stair tower and the valve pit. */
export const hallAreas: Area[] = [
  { x0: x0 + .5, x1: BAY - .4, z0: z0 + .5, z1: z1 - .5, y: FLOOR },
  { x0: BAY + .4, x1: x1 - .5, z0: z0 + .5, z1: z1 - .5, y: DECK },
  { x0: x0 + .5, x1: BAY + .4, z0: z0 + .5, z1: z0 + 2.1, y: DECK },
  ...[...Array(9)].flatMap((_, f): Area[] => {
    const up = f % 2 === 0, y0 = FLOOR + f * TOWER.rise, y1 = y0 + TOWER.rise, za = TOWER.z + (up ? 0 : TOWER.width + .2)
    const xa = TOWER.x + 1.4, xb = xa + TOWER.run, land = up ? xb : TOWER.x
    return [
      { x0: xa, x1: xb, z0: za + .25, z1: za + TOWER.width - .25, y: up ? y0 : y1, y1: up ? y1 : y0, along: 'x' },
      { x0: land - .05, x1: land + 1.45, z0: TOWER.z + .25, z1: TOWER.z + 2 * TOWER.width - .05, y: y1 },
    ]
  }),
  { x0: TOWER.x + 1.5 + TOWER.run, x1: TOWER.x + 2.7 + TOWER.run, z0: z0 + 2, z1: TOWER.z + .4, y: DECK }, // top landing to the gallery
  { x0: PIT_STAIR.x0 + .1, x1: PIT_STAIR.x1 - .1, z0: PIT_STAIR.top, z1: PIT_STAIR.bottom, y: FLOOR, y1: VALVE_PIT.y, along: 'z' },
  { x0: 117.95, x1: 119.6, z0: VALVE_PIT.z0 + .35, z1: VALVE_PIT.z1 - .3, y: VALVE_PIT.y }, // beside the valve and pipe
  { x0: 119.4, x1: PIT_STAIR.x1 - .1, z0: PIT_STAIR.bottom, z1: VALVE_PIT.z1 - .3, y: VALVE_PIT.y },
  // Control room: through the river-side pit door, up the stair well, along the landing into the room.
  { x0: BAY - .5, x1: WELL.foot, z0: z0 + 3.2, z1: z0 + 4.2, y: FLOOR }, // the door and the foot of the stair
  { x0: WELL.foot, x1: WELL.head, z0: WELL.upZ[0] + .25, z1: WELL.upZ[1] - .25, y: FLOOR, y1: MID, along: 'x' },
  { x0: WELL.head, x1: WELL.x1 - .25, z0: WELL.downZ[0] + .25, z1: WELL.upZ[1] - .25, y: MID },
  { x0: WELL.foot, x1: WELL.head, z0: WELL.downZ[0] + .25, z1: WELL.downZ[1] - .25, y: CONTROL.y, y1: MID, along: 'x' },
  { x0: WELL.x0 + .25, x1: WELL.foot, z0: WELL.downZ[0] + .25, z1: CONTROL.z0 + .3, y: CONTROL.y }, // top landing to the door
  { x0: CONTROL.x0 + .25, x1: CONTROL.x1 - .25, z0: CONTROL.z0 + .25, z1: CONTROL.z1 - .25, y: CONTROL.y },
]

// The unit's own generator-floor slab is the back half (west), r 2.3–4.9; the stator feet span r 2.42–3.03.
const BORE_R = 2.3

export function machineHall(repaint: () => void) {
  const root = new Group()
  const concrete = concreteMaterial(repaint), floor = hallFloor(repaint), deck = deckMaterial(repaint)
  const paint = (color: string, roughness = .55, metalness = .35) => new MeshStandardMaterial({ color, roughness, metalness })
  const steel = paint('#5d6a70', .5, .45), yellow = paint('#d1a431', .5, .25), grey = paint('#8a9397', .45, .4)
  const sheet = paint('#aab3b6', .5, .5), cabinet = paint('#c9ccc6', .45, .25), dark = paint('#2c3438', .6, .2)
  const glass = new MeshStandardMaterial({ color: '#bcd6e2', emissive: '#c9e2ee', emissiveIntensity: .75, roughness: .1, metalness: 0 })
  const pane = new MeshStandardMaterial({ color: '#a9c2c9', transparent: true, opacity: .16, roughness: .05, metalness: .1, depthWrite: false })
  const lit = new MeshStandardMaterial({ color: '#f6efdf', emissive: '#ffefcc', emissiveIntensity: 1.4 })
  // Control room and its stair well: painted concrete (the cast texture under a light emulsion, lifted a little so
  // the windowless rooms read as lit), a grey-green dado with a dark skirting, and a suspended acoustic ceiling.
  const room = concreteMaterial(repaint)
  room.color.set('#f1eee6'); room.normalScale.setScalar(.32); room.aoMapIntensity = .35
  room.emissive.set('#ffffff'); room.emissiveMap = room.map; room.emissiveIntensity = .16
  const dado = paint('#6f817c', .7, .05), skirting = paint('#33393b', .6, .1), ceiling = ceilingMaterial()
  const screens = controlScreens(), keys = keyboardMaterial()
  const plastic = paint('#202528', .45, .05), led = new MeshStandardMaterial({ color: '#2bd36b', emissive: '#2bd36b', emissiveIntensity: 2 })
  const blue = paint('#5b6d79', .55, .35), green = paint('#4f7a5a', .55, .3), red = paint('#a3302a', .5, .2)
  const aluminium = paint('#b8bcb7', .4, .6), stripe = paint('#e0b22e', .6, .1)
  const batches = new Map<Material, BufferGeometry[]>()
  const tiles = new Map<Material, number>([[concrete, 4.5], [floor, 3.2], [deck, .8], [room, 3], [ceiling, 1.2]])
  function add(material: Material, geometry: BufferGeometry) {
    const tile = tiles.get(material)
    if (tile) projectSurface(geometry, tile)
    const list = batches.get(material) ?? []
    list.push(geometry.index ? geometry.toNonIndexed() : geometry); batches.set(material, list)
  }
  function box(material: Material, ax: number, bx: number, ay: number, by: number, az: number, bz: number) {
    add(material, new BoxGeometry(bx - ax, by - ay, bz - az).translate((ax + bx) / 2, (ay + by) / 2, (az + bz) / 2))
  }
  function member(material: Material, a: Vector3, b: Vector3, size: number, round = false) {
    const d = b.clone().sub(a), g = round ? new CylinderGeometry(size / 2, size / 2, d.length(), 10) : new BoxGeometry(size, d.length(), size)
    const m = new Mesh(g); m.position.copy(a).add(b).multiplyScalar(.5); m.quaternion.setFromUnitVectors(new Vector3(0, 1, 0), d.normalize())
    m.updateMatrix(); g.applyMatrix4(m.matrix); add(material, g)
  }
  function cylinder(material: Material, x: number, y0: number, y1: number, z: number, r: number, segments = 24) {
    add(material, new CylinderGeometry(r, r, y1 - y0, segments).translate(x, (y0 + y1) / 2, z))
  }
  /** A wall in a vertical plane with rectangular openings; `along` is x (plane at z a..b) or z (plane at x a..b). */
  function wall(material: Material, along: 'x' | 'z', s0: number, s1: number, y0: number, y1: number, t0: number, t1: number,
    openings: [number, number, number, number][] = []) {
    const ys = [...new Set([y0, y1, ...openings.flatMap(o => [o[2], o[3]])])].filter(y => y >= y0 && y <= y1).sort((a, b) => a - b)
    for (let i = 0; i < ys.length - 1; i++) {
      const ya = ys[i], yb = ys[i + 1], gaps = openings.filter(o => o[2] <= ya && o[3] >= yb).sort((a, b) => a[0] - b[0])
      let s = s0
      for (const [a, b] of [...gaps.map(o => [o[0], o[1]]), [s1, s1]]) {
        if (a > s + .001) along === 'x' ? box(material, s, a, ya, yb, t0, t1) : box(material, t0, t1, ya, yb, s, a)
        s = Math.max(s, b)
      }
    }
  }

  // ---------- civil works ----------
  const windows = [...Array(8)].map((_, k) => x0 + 3 + 6 * k)
  const band: [number, number, number, number][] = windows.map(x => [x - 2.6, x + 2.6, DECK + 12.7, DECK + 16.6])
  const doors: [number, number, number, number][] = [x0 + 9, x0 + 33].map(x => [x - .65, x + .65, DECK, DECK + 2.4])
  wall(concrete, 'x', x0 - 1.2, x1 + 1.2, FLOOR - .4, EAVE, z0 - 1.2, z0, [...band, ...doors]) // river face
  wall(concrete, 'x', x0 - 1.2, x1 + 1.2, FLOOR - .4, EAVE, z1, z1 + 1.2, [...band, [126.5, 130.5, DECK + 1, DECK + 3.4]]) // upstream face, IPB opening
  wall(concrete, 'z', z0, z1, FLOOR - .4, EAVE, x0 - 1.2, x0)
  const roller: [number, number, number, number] = [zm + .25, zm + 7.75, DECK, DECK + 9]
  wall(concrete, 'z', z0, z1, DECK - .6, EAVE, x1, x1 + 1.2, [roller])
  for (let y = FLOOR + 3; y < DECK; y += 3) { // construction joints of the cast lifts
    box(dark, x0 - .02, BAY, y, y + .03, z0 - .02, z0); box(dark, x0 - .02, BAY, y, y + .03, z1, z1 + .02)
    box(dark, x0 - .02, x0, y, y + .03, z0, z1)
  }
  for (const [x, out] of windows.flatMap(x => [[x, -1], [x, 1]] as const)) { // glazing, mullions, sills
    const z = out < 0 ? z0 - .7 : z1 + .7
    box(glass, x - 2.6, x + 2.6, DECK + 12.7, DECK + 16.6, z - .03, z + .03)
    for (let k = -2; k <= 2; k++) box(grey, x + k * 1.3 - .05, x + k * 1.3 + .05, DECK + 12.7, DECK + 16.6, z - .08, z + .08)
    box(grey, x - 2.6, x + 2.6, DECK + 13.62, DECK + 13.7, z - .08, z + .08)
    box(concrete, x - 2.7, x + 2.7, DECK + 12.55, DECK + 12.7, out < 0 ? z0 : z1 - .25, out < 0 ? z0 + .25 : z1)
  }
  for (const [ax, bx] of doors) { // yard doors open onto the gallery
    box(grey, ax, bx, DECK, DECK + 2.4, z0 - .35, z0 - .25)
    box(lit, ax + .3, bx - .3, DECK + 2.6, DECK + 2.75, z0 + .02, z0 + .12)
  }
  for (let z = roller[0]; z < roller[1]; z += .3) box(grey, x1 + .35, x1 + .42, DECK + .1, DECK + 9, z, z + .26) // roller door slats
  box(dark, x1 + .1, x1 + .9, DECK + 9, DECK + 9.8, roller[0] - .3, roller[1] + .3)
  for (const z of [roller[0] - .12, roller[1]]) box(yellow, x1 - .12, x1, DECK, DECK + 9, z, z + .12)

  // Generator floor (hall floor) with the unit opening; the front half can be lifted for a cutaway.
  const hole = (r: number, front: boolean) => {
    const s = new Shape()
    const [cx, cz] = [UNIT.x, UNIT.z], h = 7.5
    // Shape plane (x, -z): front = +x half (the unit's cut side faces the erection bay).
    if (front) {
      const { x0: px, open } = VALVE_PIT // the valve pit opening takes the cover's upstream corner
      s.moveTo(cx, -(cz - h)); s.lineTo(cx + h, -(cz - h)); s.lineTo(cx + h, -open); s.lineTo(px, -open); s.lineTo(px, -(cz + h)); s.lineTo(cx, -(cz + h)); s.lineTo(cx, -(cz + r))
      s.absarc(cx, -cz, r, -Math.PI / 2, Math.PI / 2, false); s.lineTo(cx, -(cz - h))
    } else {
      s.moveTo(cx, -(cz - h)); s.lineTo(cx, -(cz - r)); s.absarc(cx, -cz, r, Math.PI / 2, Math.PI * 1.5, false)
      s.lineTo(cx, -(cz + h)); s.lineTo(cx - h, -(cz + h)); s.lineTo(cx - h, -(cz - h)); s.lineTo(cx, -(cz - h))
    }
    return new ExtrudeGeometry(s, { depth: .4, bevelEnabled: false, curveSegments: 72 }).rotateX(-Math.PI / 2).translate(0, FLOOR - .4, 0)
  }
  const slab = new Shape(); slab.moveTo(x0, -z0); slab.lineTo(BAY, -z0); slab.lineTo(BAY, -z1); slab.lineTo(x0, -z1); slab.lineTo(x0, -z0)
  const square = new Path(), V = VALVE_PIT // the unit's square and the valve pit opening beside it, one hole
  square.moveTo(UNIT.x - 7.5, -(UNIT.z - 7.5)); square.lineTo(UNIT.x - 7.5, -(UNIT.z + 7.5)); square.lineTo(V.x0, -(UNIT.z + 7.5))
  square.lineTo(V.x0, -V.z1); square.lineTo(V.x1, -V.z1); square.lineTo(V.x1, -V.open); square.lineTo(UNIT.x + 7.5, -V.open)
  square.lineTo(UNIT.x + 7.5, -(UNIT.z - 7.5)); square.lineTo(UNIT.x - 7.5, -(UNIT.z - 7.5))
  slab.holes.push(square)
  add(floor, new ExtrudeGeometry(slab, { depth: .4, bevelEnabled: false }).rotateX(-Math.PI / 2).translate(0, FLOOR - .4, 0))
  // The floor over the unit pit (inside the 15 m square) has its own material, so the inspection section
  // plane cuts it without cutting the hall floor around it. The back half covers the unit's own slab top
  // (pushed back below); the front half can be lifted for the partial section.
  const coverFloor = floor.clone()
  const backFloor = new Mesh(projectSurface(hole(BORE_R, false), 3.2), coverFloor)
  backFloor.castShadow = backFloor.receiveShadow = true; backFloor.name = 'back floor'
  const frontFloor = new Mesh(projectSurface(hole(BORE_R, true), 3.2), coverFloor)
  frontFloor.receiveShadow = true; frontFloor.name = 'front floor'
  // Walkway marking and hatches on the generator floor.
  const line = (ax: number, bx: number, az: number, bz: number) => box(stripe, ax, bx, FLOOR, FLOOR + .012, az, bz)
  line(x0 + 1, BAY - 1, z0 + 3.6, z0 + 3.72); line(x0 + 1, VALVE_PIT.x0 - 1, z1 - 3.72, z1 - 3.6); line(VALVE_PIT.x1 + 1, BAY - 1, z1 - 3.72, z1 - 3.6)
  for (const [hx, hz] of [[x0 + 4, zm + 2], [124, zm + 2]]) {
    box(deck, hx - 1.1, hx + 1.1, FLOOR - .02, FLOOR + .025, hz - 1.1, hz + 1.1)
    box(stripe, hx - 1.2, hx + 1.2, FLOOR, FLOOR + .015, hz - 1.2, hz - 1.1); box(stripe, hx - 1.2, hx + 1.2, FLOOR, FLOOR + .015, hz + 1.1, hz + 1.2)
  }

  { // Main inlet valve pit: concrete chamber, the inlet pipe on to the upstream wall, railing, stair, sump.
    const V = VALVE_PIT, top = FLOOR - .4, base = V.y, t = .5, pipeX = 115.4, pipeY = -2.69, R = 1.4
    box(concrete, V.x0 - t, V.x0, base - t, top, V.z0 - t, V.z1 + t)
    box(concrete, V.x1, V.x1 + t, base - t, top, V.z0 - t, V.z1 + t)
    box(concrete, V.x0, V.x1, base - t, base, V.z0, V.z1)
    for (const [za, zb] of [[V.z0 - t, V.z0], [V.z1, V.z1 + t]]) { // end walls with the pipe through them
      const s = new Shape(); s.moveTo(V.x0, base); s.lineTo(V.x1, base); s.lineTo(V.x1, top); s.lineTo(V.x0, top); s.lineTo(V.x0, base)
      const bore = new Path(); bore.absarc(pipeX, pipeY, R + .06, 0, Math.PI * 2, true); s.holes.push(bore)
      add(concrete, new ExtrudeGeometry(s, { depth: zb - za, bevelEnabled: false, curveSegments: 48 }).translate(0, 0, za))
    }
    box(concrete, V.x0, V.x1, top - .35, top, V.open - .3, V.open) // downstand beam at the opening's unit side
    // The inlet pipe from the dismantling joint's flange on through the upstream wall: stiffener rings, a
    // puddle flange where it enters the concrete, and a concrete saddle carrying it in the pit.
    const pipe = paintedSteel('#61787a', repaint)
    const along = (r0: number, r1: number, za: number, zb: number, m: Material, seg = 64) => {
      const g = new CylinderGeometry(r1, r1, zb - za, seg, 1, r0 === 0 ? false : true).rotateX(Math.PI / 2).translate(pipeX, pipeY, (za + zb) / 2)
      add(m, g)
      if (r0 > 0) for (const [z, turn] of [[za, Math.PI], [zb, 0]]) add(m, new RingGeometry(r0, r1, seg).rotateY(turn).translate(pipeX, pipeY, z))
    }
    along(0, R, 63.4, z1 + .6, pipe)
    along(R, R + .36, 63.4, 63.52, pipe)
    for (const z of [65.2, 67]) along(R, R + .12, z - .06, z + .06, pipe)
    along(R, R + .4, V.z1 - .05, V.z1, steel)
    box(concrete, pipeX - 1, pipeX + 1, base, pipeY - R * .55, 65.7, 66.5)
    add(concrete, new CylinderGeometry(R + .02, R + .02, .8, 48, 1, false, Math.PI * .6, Math.PI * .8).rotateX(Math.PI / 2).translate(pipeX, pipeY, 66.1))
    // Manhole on the pipe's top, with its bolted cover.
    add(steel, new CylinderGeometry(.32, .32, .3, 32).translate(pipeX, pipeY + R + .1, 64.5))
    add(steel, new CylinderGeometry(.4, .4, .05, 32).translate(pipeX, pipeY + R + .27, 64.5))
    for (let k = 0; k < 12; k++) {
      const a = k * Math.PI / 6
      add(dark, new CylinderGeometry(.025, .025, .06, 6).translate(pipeX + .36 * Math.cos(a), pipeY + R + .31, 64.5 + .36 * Math.sin(a)))
    }
    // Drainage: a gutter along the east wall to a sump with a grating, and a drain pump's discharge riser.
    box(dark, V.x1 - .35, V.x1 - .05, base - .02, base + .005, V.z0 + .3, V.z1 - .3)
    box(dark, 113.5, 114.5, base - .02, base + .01, V.z1 - 1.3, V.z1 - .3)
    for (let k = 0; k < 9; k++) box(steel, 113.52 + k * .11, 113.55 + k * .11, base + .01, base + .03, V.z1 - 1.28, V.z1 - .32)
    cylinder(green, 113.75, base, top - .2, V.z1 - .2, .06, 12)
    member(green, new Vector3(113.75, top - .25, V.z1 - .2), new Vector3(113.75, top - .25, z1 - .1), .12, true)
    // Bulkhead lights on the side walls.
    for (const z of [62.5, 66.5]) for (const [x, s] of [[V.x0, 1], [V.x1, -1]] as const) {
      box(grey, Math.min(x, x + s * .12), Math.max(x, x + s * .12), -1.6, -1.35, z - .2, z + .2)
      box(lit, Math.min(x + s * .12, x + s * .14), Math.max(x + s * .12, x + s * .14), -1.57, -1.38, z - .16, z + .16)
    }
    // Railing round the opening with a gap at the stair head; toe boards.
    const S = PIT_STAIR
    railing(V.x0, V.open, S.x0 - .1, V.open, FLOOR); railing(V.x0, V.open, V.x0, V.z1, FLOOR)
    railing(V.x0, V.z1, V.x1, V.z1, FLOOR); railing(V.x1, V.open, V.x1, V.z1, FLOOR)
    box(stripe, V.x0, S.x0 - .1, FLOOR, FLOOR + .12, V.open - .03, V.open)
    box(stripe, V.x0 - .03, V.x0, FLOOR, FLOOR + .12, V.open, V.z1)
    box(stripe, V.x0, V.x1, FLOOR, FLOOR + .12, V.z1, V.z1 + .03)
    box(stripe, V.x1, V.x1 + .03, FLOOR, FLOOR + .12, V.open, V.z1)
    // Steep stair down the east side: channel stringers, chequer treads, handrails both sides.
    const n = 20, drop = FLOOR - base, run = S.bottom - S.top
    for (const x of [S.x0, S.x1]) member(steel, new Vector3(x, FLOOR - .2, S.top), new Vector3(x, base, S.bottom), .14)
    for (let k = 1; k <= n; k++) {
      const z = S.top + run * (k - .5) / n, y = FLOOR - drop * k / (n + 1)
      box(deck, S.x0 + .07, S.x1 - .07, y - .03, y, z - .13, z + .13)
    }
    for (const x of [S.x0 - .02, S.x1 + .02]) {
      member(yellow, new Vector3(x, FLOOR + 1, S.top), new Vector3(x, base + 1, S.bottom), .05, true)
      member(yellow, new Vector3(x, base, S.bottom), new Vector3(x, base + 1, S.bottom), .05, true)
      member(yellow, new Vector3(x, FLOOR, S.top), new Vector3(x, FLOOR + 1.1, S.top), .05, true)
    }
    // Floor plate and mimic sign at the stair head.
    box(stripe, S.x0 - .1, S.x1 + .1, FLOOR, FLOOR + .01, S.top - .5, S.top - .05)
  }

  // Erection bay at yard level on the east substructure; its pit face carries the control room window.
  box(floor, BAY, x1, DECK - .6, DECK, z0, z1)
  const control: [number, number, number, number] = [zm - 7, zm + 7, 12, 15.2]
  const pitDoors: [number, number, number, number][] = [[z0 + 3, z0 + 4.4, FLOOR, FLOOR + 2.4], [z1 - 4.4, z1 - 3, FLOOR, FLOOR + 2.4]]
  wall(concrete, 'z', z0, z1, FLOOR - .4, DECK - .6, BAY, BAY + .6, [control, ...pitDoors])
  { // Control room: floor, ceiling, back wall, upstream end, and the river end with the door to the stair well.
    const C = CONTROL
    box(floor, C.x0, C.x1, C.y - .4, C.y, C.z0, C.z1)
    box(ceiling, C.x0, C.x1, C.ceiling, C.ceiling + .4, C.z0, C.z1)
    box(room, C.x1, C.x1 + .4, C.y - .4, C.ceiling + .4, C.z0 - .4, C.z1 + .4)
    box(room, C.x0, C.x1, C.y - .4, C.ceiling + .4, C.z1, C.z1 + .4)
    for (let x = C.x0 + 1.4; x < C.x1; x += 2.2) for (const z of [C.z0 + 3.5, C.z1 - 3.5]) box(lit, x - .6, x + .6, C.ceiling - .03, C.ceiling, z - .3, z + .3) // ceiling panels
    // Dado and skirting on the back wall, the downstream end and the stair-well wall either side of the door.
    const strip = (m: Material, ya: number, yb: number, t: number) => {
      box(m, C.x1 - t, C.x1, C.y + ya, C.y + yb, C.z0, C.z1)
      box(m, C.x0, C.x1, C.y + ya, C.y + yb, C.z1 - t, C.z1)
      for (const [a, b] of [[C.x0, C.door[0] - .05], [C.door[1] + .05, C.x1]]) box(m, a, b, C.y + ya, C.y + yb, C.z0, C.z0 + t)
    }
    strip(dado, 0, 1.05, .012); strip(skirting, 0, .1, .02); strip(skirting, 1.05, 1.08, .02)
    for (const x of C.door) box(grey, x - .05, x + .05, C.y, C.y + 2.35, C.z0 - .45, C.z0 + .05) // door frame: jambs and head; the leaf stands open
    box(grey, C.door[0] - .05, C.door[1] + .05, C.y + 2.3, C.y + 2.4, C.z0 - .45, C.z0 + .05)
    box(grey, C.door[1] - .05, C.door[1], C.y, C.y + 2.2, C.z0, C.z0 + 1.15)
  }
  for (const z of desks) { // operator desks facing the video wall on the back wall
    const d = DESK_X
    box(cabinet, d, d + .9, 12.72, 12.76, z - 1.1, z + 1.1) // desk top on two drawer pedestals and a modesty panel
    for (const s of [-1, 1]) box(cabinet, d + .05, d + .85, 12, 12.72, z + s * .78 - .22, z + s * .78 + .22)
    for (const s of [-1, 1]) for (let r = 0; r < 3; r++) box(grey, d - .005, d, 12.12 + r * .2, 12.14 + r * .2, z + s * .78 - .1, z + s * .78 + .1)
    box(cabinet, d + .8, d + .85, 12.1, 12.72, z - .56, z + .56)
    const k = desks.indexOf(z), shown: ScreenKind[][] = [['alarms', 'mimic', 'unit'], ['trend', 'unit', 'alarms'], ['unit', 'mimic', 'trend'], ['mimic', 'trend', 'alarms']]
    for (const [i, dz] of [-.72, 0, .72].entries()) { // three 27" monitors on stands, each showing a SCADA page
      member(plastic, new Vector3(d + .63, 12.76, z + dz), new Vector3(d + .63, 12.98, z + dz), .05, true)
      box(plastic, d + .54, d + .72, 12.76, 12.775, z + dz - .12, z + dz + .12)
      box(plastic, d + .52, d + .58, 12.92, 13.32, z + dz - .34, z + dz + .34) // housing
      box(plastic, d + .58, d + .62, 13.0, 13.24, z + dz - .2, z + dz + .2) // its rear bulge
      add(screens.material(shown[k][i]), new PlaneGeometry(.66, .37).rotateY(-Math.PI / 2).translate(d + .5195, 13.12, z + dz))
      box(led, d + .5185, d + .52, 12.935, 12.94, z + dz + .3, z + dz + .31) // power lamp
    }
    // Keyboard (legends on its top) and a mouse on its pad; a thin client behind the middle monitor.
    box(plastic, d + .12, d + .29, 12.76, 12.782, z - .27, z + .27)
    add(keys, new PlaneGeometry(.53, .16).rotateX(-Math.PI / 2).rotateY(-Math.PI / 2).translate(d + .205, 12.7825, z))
    box(skirting, d + .12, d + .32, 12.76, 12.763, z + .34, z + .58)
    add(plastic, new SphereGeometry(.05, 18, 8, 0, Math.PI * 2, 0, Math.PI / 2).scale(1.15, .55, .62).translate(d + .21, 12.763, z + .46))
    box(plastic, d + .7, d + .86, 12.76, 12.8, z - .36, z - .16); box(led, d + .699, d + .7, 12.785, 12.79, z - .2, z - .19)
    const c = CHAIR_X // chair: five-star base, gas column, seat and back
    for (let a = 0; a < 5; a++) member(dark, new Vector3(c, 12.08, z), new Vector3(c + .3 * Math.cos(a * 1.2566), 12.04, z + .3 * Math.sin(a * 1.2566)), .04)
    member(steel, new Vector3(c, 12.08, z), new Vector3(c, 12.45, z), .06, true)
    box(blue, c - .25, c + .25, 12.45, 12.53, z - .25, z + .25); box(blue, c - .32, c - .26, 12.56, 13.12, z - .23, z + .23)
    const w = CONTROL.x1 - .12 // video wall: 3 x 2 tiles with thin bezels on a frame, one page across all six
    box(dark, w, w + .1, 13.05, 14.75, z - 1.4, z + 1.4)
    const page = screens.material(k % 2 ? 'wallB' : 'wallA')
    for (let i = 0; i < 3; i++) for (let j = 0; j < 2; j++) {
      const za = z - 1.36 + i * .907, ya = 13.09 + j * .83, tile = new PlaneGeometry(.88, .8).rotateY(-Math.PI / 2).translate(w - .005, ya + .4, za + .44)
      const uv = tile.getAttribute('uv'), u0 = (za - (z - 1.36)) / 2.701, v0 = (ya - 13.09) / 1.63
      for (let n = 0; n < uv.count; n++) uv.setXY(n, u0 + uv.getX(n) * .88 / 2.701, v0 + uv.getY(n) * .8 / 1.63)
      add(page, tile)
    }
  }
  box(pane, BAY + .25, BAY + .31, control[2], control[3], control[0], control[1])
  for (let z = control[0]; z <= control[1] + .01; z += 1.75) box(grey, BAY + .22, BAY + .34, control[2], control[3], z - .03, z + .03)
  // Pit doors: the river-side one stands open onto the control room stair, the upstream one is shut.
  box(grey, BAY - 1.4, BAY, FLOOR, FLOOR + 2.4, pitDoors[0][0] - .06, pitDoors[0][0])
  box(grey, BAY - .06, BAY, FLOOR, FLOOR + 2.4, pitDoors[1][0], pitDoors[1][1])
  { // Stair well: light walls and ceiling, a concrete floor, two steel flights with chequer treads, landings, rails.
    const W = WELL, top = CONTROL.ceiling + .4
    box(concrete, W.x0, W.x1, FLOOR - .4, FLOOR, z0, W.z1)
    box(room, W.x1, W.x1 + .4, FLOOR - .4, top, z0, W.z1 + .4) // east wall
    wall(room, 'x', W.x0, W.x1, FLOOR - .4, top, W.z1, CONTROL.z0, [[CONTROL.door[0], CONTROL.door[1], CONTROL.y, CONTROL.y + 2.3]]) // to the room
    box(room, CONTROL.x1 + .4, W.x1, CONTROL.y - .4, top, CONTROL.z0, CONTROL.z0 + .4)
    box(room, W.x0, W.x1, top - .4, top, z0, W.z1)
    for (const x of [W.x0 + 3, W.x0 + 7, W.x1 - 1]) for (const y of [3.2, 9.2, 14.6]) box(lit, x - .3, x + .3, y, y + .12, z0 + .02, z0 + .1) // bulkhead lights
    const flight = (za: number, zb: number, ya: number, yb: number) => { // ya at the foot (x foot), yb at the head
      const n = 32, run = W.head - W.foot
      for (const z of [za, zb]) member(steel, new Vector3(W.foot, ya - .15, z), new Vector3(W.head, yb - .15, z), .16)
      for (let k = 0; k < n; k++) {
        const t = (k + .5) / n, x = W.foot + run * t, y = ya + (yb - ya) * t
        box(deck, x - run / n / 2 - .02, x + run / n / 2 + .02, y - .03, y + .01, za + .05, zb - .05)
      }
    }
    flight(W.upZ[0], W.upZ[1], FLOOR, MID)
    flight(W.downZ[0], W.downZ[1], CONTROL.y, MID)
    // Handrails: on the wall sides, and a guard rail between the flights (the high flight drops onto the low one).
    member(yellow, new Vector3(W.foot, FLOOR + .9, W.upZ[1] + .05), new Vector3(W.head, MID + .9, W.upZ[1] + .05), .05, true)
    member(yellow, new Vector3(W.foot, CONTROL.y + .9, W.downZ[0] - .05), new Vector3(W.head, MID + .9, W.downZ[0] - .05), .05, true)
    const between = (W.downZ[1] + W.upZ[0]) / 2
    for (const h of [.55, 1.1]) member(yellow, new Vector3(W.foot, CONTROL.y + h, between), new Vector3(W.head, MID + h, between), .05, true)
    for (let k = 0; k <= 6; k++) {
      const t = k / 6, x = W.foot + (W.head - W.foot) * t, y = CONTROL.y + (MID - CONTROL.y) * t
      member(yellow, new Vector3(x, y, between), new Vector3(x, y + 1.1, between), .05, true)
      if (k > 0) member(steel, new Vector3(x, FLOOR, W.downZ[1] - .1), new Vector3(x, y - .3, W.downZ[1] - .1), .1) // posts under the high flight
    }
    // Landings: at the east end half-way up, and at the top beside the room door; posts to the floor.
    box(deck, W.head, W.x1, MID - .12, MID, W.downZ[0], W.upZ[1])
    box(floor, W.x0, W.foot, CONTROL.y - .3, CONTROL.y, z0 + .3, W.z1)
    for (const [x, z] of [[W.head, W.downZ[0]], [W.head, W.upZ[1]], [W.foot, W.z1 - .1], [W.foot, z0 + .4]] as const) box(steel, x - .08, x + .08, FLOOR, x === W.head ? MID - .12 : CONTROL.y - .3, z - .08, z + .08)
    railing(W.foot, W.upZ[0] - .05, W.foot, W.z1 - .05, CONTROL.y) // top landing edge over the low flight
  }
  railing(BAY + .15, z0 + .3, BAY + .15, z1 - .3, DECK) // erection bay edge
  box(stripe, BAY + .1, BAY + .14, DECK, DECK + .15, z0 + .3, z1 - .3) // toe board

  // River-side gallery at yard level on steel brackets, and the stair tower down to the generator floor.
  box(deck, x0, BAY, DECK - .25, DECK, z0, z0 + 2.4)
  box(steel, x0, BAY, DECK - .7, DECK - .25, z0 + 2.2, z0 + 2.4)
  for (let x = x0 + 3; x < BAY; x += 3) member(steel, new Vector3(x, DECK - 2.6, z0), new Vector3(x, DECK - .3, z0 + 2.3), .2)
  const tower = TOWER
  railing(x0 + .2, z0 + 2.35, tower.x + 1.4 + tower.run, z0 + 2.35, DECK) // open at the stair tower's top landing
  railing(tower.x + 2.8 + tower.run, z0 + 2.35, BAY, z0 + 2.35, DECK)
  for (let f = 0; f < 9; f++) {
    const up = f % 2 === 0, za = tower.z + (up ? 0 : tower.width + .2), y0 = FLOOR + f * tower.rise
    const xa = up ? tower.x + 1.4 : tower.x + 1.4 + tower.run, xb = up ? tower.x + 1.4 + tower.run : tower.x + 1.4
    for (const side of [za, za + tower.width]) member(steel, new Vector3(xa, y0 - .15, side), new Vector3(xb, y0 + tower.rise - .15, side), .16)
    for (let k = 0; k < 15; k++) {
      const t = (k + .5) / 15, x = xa + (xb - xa) * t, y = y0 + tower.rise * t
      box(deck, x - .17, x + .17, y - .03, y + .01, za + .05, za + tower.width - .05)
    }
    const outer = up ? za : za + tower.width
    for (const h of [.5, 1]) member(yellow, new Vector3(xa, y0 + h, outer), new Vector3(xb, y0 + tower.rise + h, outer), .05, true)
    const land = up ? tower.x + 1.4 + tower.run : tower.x // landings at the turns
    box(deck, Math.min(land, land + 1.4), Math.max(land, land + 1.4), y0 + tower.rise - .1, y0 + tower.rise, tower.z, tower.z + 2 * tower.width + .2)
  }
  for (const x of [tower.x, tower.x + 1.4, tower.x + 1.4 + tower.run, tower.x + 2.8 + tower.run]) for (const z of [tower.z, tower.z + 2 * tower.width + .2])
    box(steel, x - .08, x + .08, FLOOR, DECK, z - .08, z + .08)

  // Crane runway on concrete corbels, and the 250 t double-girder bridge crane parked beside the unit.
  for (const [z, s] of [[z0, 1], [z1, -1]] as const) {
    const zc = z + s * .9
    box(steel, x0, x1, RAIL - 1.4, RAIL - 1.35, zc - .35, zc + .35); box(steel, x0, x1, RAIL - .3, RAIL - .25, zc - .35, zc + .35)
    box(steel, x0, x1, RAIL - 1.35, RAIL - .3, zc - .03, zc + .03); box(dark, x0, x1, RAIL - .25, RAIL, zc - .06, zc + .06)
    for (let x = x0 + 3; x < x1; x += 6) box(concrete, x - .5, x + .5, RAIL - 2.6, RAIL - 1.4, Math.min(z, z + s * 1.4), Math.max(z, z + s * 1.4))
  }
  const cx = UNIT.x + 9, span: [number, number] = [z0 + .9, z1 - .9]
  for (const dx of [-1.5, 1.5]) {
    box(yellow, cx + dx - .45, cx + dx + .45, RAIL + .35, RAIL + 2.4, span[0] - .4, span[1] + .4)
    for (let z = span[0] + 1; z < span[1]; z += 2) box(yellow, cx + dx - .47, cx + dx + .47, RAIL + .5, RAIL + 2.25, z, z + .05) // stiffeners
  }
  for (const z of span) {
    box(yellow, cx - 3.4, cx + 3.4, RAIL, RAIL + 1.1, z - .55, z + .55) // end carriages
    for (const dx of [-2.6, 2.6]) add(dark, new CylinderGeometry(.4, .4, .3, 20).rotateX(Math.PI / 2).translate(cx + dx, RAIL + .25, z))
  }
  const tz = UNIT.z + 3
  // Trolley: side frames and cross girders on four wheels running on the girders' rails; the hoist drum
  // with rope grooves, its gearbox (split flange, ribs), the coupling and brake to the motor.
  for (const dx of [-1.5, 1.5]) box(dark, cx + dx - .04, cx + dx + .04, RAIL + 2.4, RAIL + 2.46, span[0], span[1])
  for (const dx of [-2.2, 2.2]) box(yellow, cx + dx - .15, cx + dx + .15, RAIL + 2.45, RAIL + 3, tz - 2.6, tz + 2.6)
  for (const dz of [-2.45, -.1, 2.45]) box(yellow, cx - 2.05, cx + 2.05, RAIL + 2.55, RAIL + 2.95, tz + dz - .15, tz + dz + .15)
  box(steel, cx - 2.05, cx + 2.05, RAIL + 2.95, RAIL + 2.98, tz + .05, tz + 2.3)
  for (const dx of [-1.5, 1.5]) for (const dz of [-1.95, 1.95]) {
    add(dark, new CylinderGeometry(.28, .28, .16, 24).rotateZ(Math.PI / 2).translate(cx + dx, RAIL + 2.72, tz + dz))
    add(steel, new CylinderGeometry(.07, .07, .5, 12).rotateZ(Math.PI / 2).translate(cx + dx, RAIL + 2.72, tz + dz))
  }
  add(grey, new CylinderGeometry(.7, .7, 3.4, 32).rotateZ(Math.PI / 2).translate(cx, RAIL + 3.75, tz - .8))
  for (const dx of [-1.7, 1.7]) add(grey, new CylinderGeometry(.86, .86, .06, 32).rotateZ(Math.PI / 2).translate(cx + dx, RAIL + 3.75, tz - .8))
  for (let k = 0; k < 12; k++) add(dark, new TorusGeometry(.715, .025, 6, 32).rotateY(Math.PI / 2).translate(cx - 1.5 + k * .27, RAIL + 3.75, tz - .8))
  member(steel, new Vector3(cx - .2, RAIL + 3.55, tz - .1), new Vector3(cx - .2, RAIL + 3.55, tz + .8), .2, true)
  box(dark, cx - 1, cx + .6, RAIL + 3, RAIL + 3.8, tz + .8, tz + 2)
  box(dark, cx - 1.04, cx + .64, RAIL + 3.38, RAIL + 3.44, tz + .76, tz + 2.04)
  for (let k = 0; k < 5; k++) box(dark, cx - .9 + k * .3, cx - .86 + k * .3, RAIL + 3.05, RAIL + 3.75, tz + 2, tz + 2.07)
  add(steel, new CylinderGeometry(.15, .15, .45, 20).rotateZ(Math.PI / 2).translate(cx + .82, RAIL + 3.4, tz + 1.4))
  add(red, new CylinderGeometry(.3, .3, .1, 28).rotateZ(Math.PI / 2).translate(cx + .95, RAIL + 3.4, tz + 1.4))
  box(dark, cx + .9, cx + 1, RAIL + 3, RAIL + 3.75, tz + 1.05, tz + 1.15)
  add(blue, new CylinderGeometry(.35, .35, 1.1, 20).rotateZ(Math.PI / 2).translate(cx + 1.6, RAIL + 3.4, tz + 1.4))
  for (let k = 0; k < 8; k++) box(blue, cx + 1.1, cx + 2.1, RAIL + 3.4 + .36 * Math.sin(k * .785) - .02, RAIL + 3.4 + .36 * Math.sin(k * .785) + .02, tz + 1.4 + .36 * Math.cos(k * .785) - .02, tz + 1.4 + .36 * Math.cos(k * .785) + .02)
  box(blue, cx + 1.4, cx + 1.8, RAIL + 3.75, RAIL + 3.95, tz + 1.2, tz + 1.6) // terminal box
  // Driver's cab under the girder: kick panels, glazing on all sides with mullions, roof with an air
  // conditioner, hangers to the girder, seat and joystick consoles inside.
  {
    const za = span[1] - 2.2, zb = span[1] - .4, yb = RAIL - 2.1, yt = RAIL + .2
    box(steel, cx - 1, cx + 1, yb, yb + .08, za, zb)
    box(yellow, cx - 1.08, cx + 1.08, yt, yt + .1, za - .08, zb + .08)
    box(yellow, cx - 1, cx + 1, yb + .08, yb + .55, za, za + .04); box(yellow, cx - 1, cx + 1, yb + .08, yb + .55, zb - .04, zb)
    for (const x of [cx - 1, cx + .96]) box(yellow, x, x + .04, yb + .08, yb + .55, za, zb)
    box(pane, cx - 1.01, cx + 1.01, yb + .55, yt, za - .01, za + .01); box(pane, cx - 1.01, cx + 1.01, yb + .55, yt, zb - .01, zb + .01)
    for (const x of [cx - 1.01, cx + .99]) box(pane, x, x + .02, yb + .55, yt, za, zb)
    for (const x of [cx - 1, cx + 1]) for (const z of [za, zb]) member(steel, new Vector3(x, yb, z), new Vector3(x, yt, z), .07)
    for (const z of [(za + zb) / 2]) for (const x of [cx - 1, cx + 1]) member(steel, new Vector3(x, yb + .55, z), new Vector3(x, yt, z), .04)
    member(steel, new Vector3(cx, yb + .55, za), new Vector3(cx, yt, za), .04)
    for (const x of [cx - .8, cx + .8]) for (const z of [za + .2, zb - .2]) member(steel, new Vector3(x, yt + .1, z), new Vector3(x, RAIL + .35, z), .1)
    box(grey, cx - .45, cx + .45, yt + .1, yt + .45, za + .5, za + 1.1)
    add(dark, new CylinderGeometry(.22, .22, .02, 20).translate(cx, yt + .46, za + .8))
    box(blue, cx - .25, cx + .25, yb + .45, yb + .53, za + .9, za + 1.4); box(blue, cx - .25, cx + .25, yb + .55, yb + 1.1, za + 1.36, za + 1.42)
    for (const s of [-1, 1]) {
      box(dark, cx + s * .45 - .12, cx + s * .45 + .12, yb + .08, yb + .75, za + .9, za + 1.3)
      member(dark, new Vector3(cx + s * .45, yb + .75, za + 1), new Vector3(cx + s * .45, yb + .92, za + 1), .03, true)
    }
  }
  const hookY = DECK + 3.2
  for (const dx of [-.35, .35]) for (const dz of [-.25, .25]) member(dark, new Vector3(cx + dx, RAIL + 3.3, tz - .8 + dz), new Vector3(cx + dx * .6, hookY + .9, tz + dz * .6), .04, true)
  // Hook block: sheaves between yellow side plates, the crosshead, the hook's shank and nut.
  for (const s of [-1, 1]) { // round-topped side plates
    add(yellow, new CylinderGeometry(.58, .58, .08, 36).rotateX(Math.PI / 2).translate(cx, hookY + .55, tz + s * .46))
    box(yellow, cx - .42, cx + .42, hookY, hookY + .55, tz + s * .46 - .04, tz + s * .46 + .04)
    for (const dx of [-.3, 0, .3]) add(dark, new CylinderGeometry(.04, .04, .1, 6).rotateX(Math.PI / 2).translate(cx + dx, hookY + .12, tz + s * .5))
  }
  for (const dx of [-.24, .24]) add(dark, new CylinderGeometry(.42, .42, .2, 28).rotateX(Math.PI / 2).translate(cx + dx, hookY + .55, tz))
  add(steel, new CylinderGeometry(.08, .08, 1, 12).rotateX(Math.PI / 2).translate(cx, hookY + .55, tz))
  box(steel, cx - .42, cx + .42, hookY - .12, hookY, tz - .42, tz + .42)
  add(steel, new CylinderGeometry(.1, .1, .22, 16).translate(cx, hookY - .2, tz))
  add(dark, new CylinderGeometry(.16, .16, .08, 6).translate(cx, hookY - .08, tz))
  add(steel, new TorusGeometry(.32, .1, 10, 20, Math.PI * 1.4).rotateZ(Math.PI * 1.3).translate(cx, hookY - .4, tz))

  // Roof: Pratt trusses on the pilasters every 6 m, purlins, sheeting, high-bay lamps.
  for (let x = x0; x <= x1 + .01; x += 6) {
    const xs = Math.min(Math.max(x, x0 + .2), x1 - .2)
    const peak = new Vector3(xs, RIDGE - .4, zm)
    member(steel, new Vector3(xs, EAVE, z0), peak, .22); member(steel, new Vector3(xs, EAVE, z1), peak, .22)
    member(steel, new Vector3(xs, EAVE, z0), new Vector3(xs, EAVE, z1), .2)
    for (let k = 1; k < 8; k++) {
      const z = z0 + (z1 - z0) * k / 8, top = EAVE + (RIDGE - .4 - EAVE) * (1 - Math.abs(z - zm) / ((z1 - z0) / 2))
      member(steel, new Vector3(xs, EAVE, z), new Vector3(xs, top, z), .1)
      const zp = z0 + (z1 - z0) * (k + (z < zm ? -1 : 1)) / 8
      const tp = EAVE + (RIDGE - .4 - EAVE) * (1 - Math.abs(zp - zm) / ((z1 - z0) / 2))
      if (k !== 4) member(steel, new Vector3(xs, EAVE, z), new Vector3(xs, tp, zp), .09)
    }
  }
  const pitch = Math.atan2(RIDGE - .4 - EAVE, (z1 - z0) / 2), slope = (z1 - z0) / 2 / Math.cos(pitch)
  for (const s of [-1, 1]) {
    for (let k = 0; k <= 6; k++) {
      const t = k / 6, z = zm + s * (1 - t) * (z1 - z0) / 2, y = EAVE + (RIDGE - .4 - EAVE) * t + .2
      box(steel, x0, x1, y, y + .18, z - .08, z + .08)
    }
    const g = new BoxGeometry(x1 - x0 + 1, .1, slope).rotateX(s * pitch).translate((x0 + x1) / 2, (EAVE + RIDGE - .4) / 2 + .45, zm + s * (z1 - z0) / 4)
    add(sheet, g)
  }
  for (let x = x0 + 6; x < x1; x += 6) for (const z of [zm - 6, zm + 6]) {
    member(dark, new Vector3(x, EAVE, z), new Vector3(x, EAVE - 1.2, z), .03, true)
    add(grey, new CylinderGeometry(.18, .42, .4, 20).translate(x, EAVE - 1.4, z))
    add(lit, new CylinderGeometry(.38, .38, .03, 20).translate(x, EAVE - 1.61, z))
  }

  // The station equipment (governor, boards, cooling water, oil, air, excitation, fire, erection-bay kit) is
  // in hallEquipment.ts; the hall keeps the bus that leaves the generator.
  // Isolated-phase bus: three aluminium enclosures from the generator terminals along the upstream wall,
  // up to yard level and out through the wall toward the main transformer.
  // The bus leaves the generator terminals downward into the bus gallery under the generator floor and
  // reappears only as the riser in the upstream corner, which climbs to yard level and leaves for the transformer.
  const terminal = new Vector3(UNIT.x - 2.19, FLOOR + 1.05, UNIT.z - 2.19)
  for (let p = -1; p <= 1; p++) {
    const drop = terminal.clone().add(new Vector3(p * .14, 0, -p * .14))
    member(aluminium, drop, new Vector3(drop.x, FLOOR - .2, drop.z), .24, true)
    const x = 127.5 - p * .9, top = DECK + 2.2
    member(aluminium, new Vector3(x, FLOOR - .2, z1 - 1.3), new Vector3(x, top, z1 - 1.3), .55, true)
    add(aluminium, new SphereGeometry(.275, 12, 8).translate(x, top, z1 - 1.3))
    member(aluminium, new Vector3(x, top, z1 - 1.3), new Vector3(x, top, z1 + 1.3), .55, true)
    for (let y = FLOOR + 3; y < top; y += 3) box(steel, x - .35, x + .35, y - .08, y + .08, z1 - 1.3, z1) // wall brackets
  }
  box(deck, 126.2, 128.8, FLOOR - .01, FLOOR + .02, z1 - 2, z1 - .6) // floor penetration cover

  function railing(ax: number, az: number, bx: number, bz: number, y: number) {
    for (const h of [.55, 1.1]) member(yellow, new Vector3(ax, y + h, az), new Vector3(bx, y + h, bz), .05, true)
    const n = Math.max(1, Math.round(Math.hypot(bx - ax, bz - az) / 1.8))
    for (let i = 0; i <= n; i++) member(yellow, new Vector3(ax + (bx - ax) * i / n, y, az + (bz - az) * i / n), new Vector3(ax + (bx - ax) * i / n, y + 1.1, az + (bz - az) * i / n), .05, true)
  }

  for (const [material, list] of batches) {
    const mesh = new Mesh(mergeGeometries(list), material)
    mesh.castShadow = material !== glass && material !== lit && material !== pane; mesh.receiveShadow = true
    root.add(mesh)
  }
  root.add(frontFloor, backFloor)

  // The unit itself (plant proportions with its foundation): inlet from the upstream wall (+z), cut side east.
  // Section view: the mass concrete around the cut, drawn as the sawn faces of a 15 m square block
  // down to the draft tube invert, so the opening reads as cut concrete rather than an empty void.
  const sectionWalls = new Group(); sectionWalls.visible = false; sectionWalls.name = 'section walls'
  {
    const h = 7.5, bottom = -7.7, top = FLOOR - .4, parts: BufferGeometry[] = []
    const slab = (ax: number, bx: number, ay: number, by: number, az: number, bz: number) =>
      parts.push(projectSurface(new BoxGeometry(bx - ax, by - ay, bz - az).translate((ax + bx) / 2, (ay + by) / 2, (az + bz) / 2), 4.5).toNonIndexed())
    // Mass concrete of the substructure out past the hall walls, so a cut shows solid concrete, not a void.
    const t = 12, b = bottom - 4
    slab(UNIT.x - h, UNIT.x + h, b, bottom, UNIT.z - h, UNIT.z + h)
    slab(UNIT.x - h - t, UNIT.x + h + t, b, top, UNIT.z - h - t, UNIT.z - h)
    slab(UNIT.x - h - t, UNIT.x + h + t, b, top, UNIT.z + h, UNIT.z + h + t)
    slab(UNIT.x + h, UNIT.x + h + t, b, top, UNIT.z - h, UNIT.z + h)
    slab(UNIT.x - h - t, UNIT.x - h, b, top, UNIT.z - h, UNIT.z + h)
    const mesh = new Mesh(mergeGeometries(parts), concrete.clone()); mesh.receiveShadow = true; mesh.name = 'section walls'
    sectionWalls.add(mesh)
  }
  root.add(sectionWalls)
  // The unit's foundation slab is coplanar with the hall floor; offset it so the floor finish wins.
  const pit = concrete.clone(); pit.polygonOffset = true; pit.polygonOffsetFactor = 2; pit.polygonOffsetUnits = 4
  // Closed generator in the hall; the cut-open unit is built on demand for the section view.
  const place = (closed: boolean) => {
    const u = francisUnit({ foundation: closed ? pit : pit.clone(), closed, repaint }) // each unit its own concrete: each is cut by its own tools
    u.body.position.copy(UNIT); u.body.rotation.y = Math.PI / 2
    u.body.traverse(o => { if (o instanceof Mesh) { o.castShadow = o.receiveShadow = true } })
    root.add(u.body)
    return u
  }
  const unit = place(true)
  let open: typeof unit | undefined
  const pitMeshes = [backFloor, frontFloor, ...frontFloor.children, ...sectionWalls.children].filter((o): o is Mesh => o instanceof Mesh)
  return {
    root, unit, frontFloor, backFloor, sectionWalls,
    /** The control room displays: redraw from the live values (throttled to about once a second). */
    screens,
    /** Civil meshes over and around the unit pit, each with its own material: the section plane cuts these, not the hall. */
    pit: pitMeshes,
    /** The cut-open unit of the partial section, built on first use and left hidden; the caller shows it. */
    openUnit() {
      if (!open) { open = place(false); open.body.visible = false }
      return open
    },
  }
}
