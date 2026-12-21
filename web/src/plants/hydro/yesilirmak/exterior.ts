import {
  BoxGeometry, BufferGeometry, CylinderGeometry, DoubleSide, ExtrudeGeometry, Float32BufferAttribute, Group,
  InstancedMesh, type Material, type Matrix4, Mesh, MeshLambertMaterial, MeshStandardMaterial, Object3D, Shape, ShapeUtils, Vector2, Vector3,
} from 'three'
import { boulders, cardForest, clamp01, decodeGrid, dressedTerrain, edgeFade, gridHeight, seeded, type Bounds } from '../../../atlas/terrainDress'
import { concreteMaterial, paintedSteel, projectSurface } from '../civilMaterials'
import type { WaterTime } from '../stationWater'
import { buildSwitchyard } from './switchyard'
import { flowingWater } from './water'
import { weathered } from './weathering'
import { kelkit, terrainGrid } from './terrainData'

/*
 * Yeşilırmak HES in Atlas: a 1 × 60 MW dam-toe scheme on the Kelkit at river km 20, on GLO-30 terrain.
 * Levels follow plants/hes/yesilirmak.py (heights here are metres above the 318 m thalweg):
 *   crest 416 (98), normal water 412 (94), spillway crest 400 (82), radial gates to 413 (95),
 *   intake sill 385 (67), runner axis 315 (-3), normal tailwater ~320.7 (2.7).
 * The tailwater rating in plants/hes/dam.py gives ~341.4 m (23.4) at the spillway design flood, so the
 * powerhouse substructure is a watertight box up to 343 m and the yard, draft tube gate deck,
 * transformer and switchyard sit at 343–345 m (25–27).
 * Layout (dam frame: x downstream, z toward the right bank, y up):
 *   concrete gravity dam on the axis x = 0, gated spillway with a curved left-bank chute ending ~450 m
 *   downstream in a hydraulic-jump stilling basin that joins the river (well below the tailrace), right-bank
 *   intake tower with an approach channel, Ø4.6 m penstock (tunnel through the abutment, portal,
 *   exposed run on saddles, anchor block, buried run) to the inlet valve in a bank powerhouse whose
 *   draft tube discharges through an open tailrace; main transformer, 154 kV switchyard and line.
 */

type Layer = 'boundary' | 'water' | 'buildings' | 'equipment'
type P2 = [number, number]

export const LEVEL = 93.5 // reservoir surface drawn at 411.5 m (rule curve mid-band)
export const CREST = 98, YARD = 25, SWITCHYARD = 27
const SPILL_CREST = 82, GATE_TOP = 95
const T: P2 = [-0.951, -0.309] // downstream unit vector (east, south)
const N: P2 = [0.309, -0.951] // right-bank unit vector
const THETA = Math.atan2(-T[1], T[0])
export const toWorld = (x: number, z: number): P2 => [x * T[0] + z * N[0], x * T[1] + z * N[1]]
export const toLocal = (x: number, z: number): P2 => [x * T[0] + z * T[1], x * N[0] + z * N[1]]
const bounds: Bounds = { halfX: 1100, halfZ: 900, fade: 140 }

// Dam body: vertical upstream face, 10 m crest, 0.8:1 downstream face below 88 (406 m).
const DAM_LEFT = -215, DAM_RIGHT = 280, FOUNDATION = -8
const faceX = (y: number) => (y >= 88 ? 10 : 10 + 0.8 * (88 - y))

// Spillway: end wall, three 12 m bays with 3.5 m piers, end wall (z from -150.5 to -101.5).
const SPILL_Z0 = -150.5, SPILL_Z1 = -101.5
const BAYS = [-141.5, -126, -110.5]
const PIERS = [-133.75, -118.25]
const SILL: P2 = [8, 81.5], TRUNNION: P2 = [22, 89.5], RADIUS = Math.hypot(14, 8)

// Chute centreline (dam frame): straight off the bays, then one continuous curve (centripetal Catmull-Rom
// through the control points, resampled every 4 m) that turns the chute toward the river; the last ~80 m are
// the stilling basin, aimed 17° to the river flow and ending at the left bank.
const CHUTE_CONTROL: P2[] = [[3, -126], [80, -126], [200, -100], [300, -50], [385, 8], [447, 60]]
function smoothPath(points: P2[], step: number): P2[] {
  const out: P2[] = [points[0]]
  const ext = [[2 * points[0][0] - points[1][0], 2 * points[0][1] - points[1][1]] as P2, ...points,
    [2 * points[points.length - 1][0] - points[points.length - 2][0], 2 * points[points.length - 1][1] - points[points.length - 2][1]] as P2]
  for (let i = 1; i < ext.length - 2; i++) {
    const [p0, p1, p2, p3] = [ext[i - 1], ext[i], ext[i + 1], ext[i + 2]]
    const d = (a: P2, b: P2) => Math.max(1e-6, Math.hypot(b[0] - a[0], b[1] - a[1]) ** .5)
    const t1 = d(p0, p1), t2 = t1 + d(p1, p2), t3 = t2 + d(p2, p3)
    const n = Math.max(1, Math.round(Math.hypot(p2[0] - p1[0], p2[1] - p1[1]) / step))
    for (let k = 1; k <= n; k++) {
      const t = t1 + (t2 - t1) * k / n
      const lerp = (a: P2, b: P2, ta: number, tb: number): P2 => [(a[0] * (tb - t) + b[0] * (t - ta)) / (tb - ta), (a[1] * (tb - t) + b[1] * (t - ta)) / (tb - ta)]
      const a1 = lerp(p0, p1, 0, t1), a2 = lerp(p1, p2, t1, t2), a3 = lerp(p2, p3, t2, t3)
      const b1 = lerp(a1, a2, 0, t2), b2 = lerp(a2, a3, t1, t3)
      out.push(lerp(b1, b2, t1, t2))
    }
  }
  return out
}
const CHUTE = smoothPath(CHUTE_CONTROL, 4)
function polyline(points: P2[]) {
  const s = [0]
  for (let i = 1; i < points.length; i++) s.push(s[i - 1] + Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]))
  const length = s[s.length - 1]
  function at(d: number) {
    const v = Math.min(length, Math.max(0, d))
    let i = 1
    while (i < s.length - 1 && s[i] < v) i++
    const f = (v - s[i - 1]) / (s[i] - s[i - 1]), a = points[i - 1], b = points[i]
    const len = s[i] - s[i - 1]
    return { x: a[0] + (b[0] - a[0]) * f, z: a[1] + (b[1] - a[1]) * f, tx: (b[0] - a[0]) / len, tz: (b[1] - a[1]) / len }
  }
  function nearest(x: number, z: number) {
    let best = Infinity, along = 0, px = 0, pz = 0
    for (let i = 1; i < points.length; i++) {
      const [ax, az] = points[i - 1], [bx, bz] = points[i], dx = bx - ax, dz = bz - az
      const f = Math.min(1, Math.max(0, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz)))
      const d = Math.hypot(x - ax - dx * f, z - az - dz * f)
      if (d < best) { best = d; along = s[i - 1] + f * (s[i] - s[i - 1]); px = ax + dx * f; pz = az + dz * f }
    }
    return { distance: best, along, px, pz }
  }
  return { length, at, nearest }
}
const chute = polyline(CHUTE)
// Stilling basin (USBR type II proportions for a ~35 m/s inflow): floor at -6 (312 m) for 62 m, chute blocks at
// its entrance, a dentated end sill, then a short apron at -2 onto the river bed. The chute reaches the basin
// floor through a concave vertical curve, so the jet stays on the floor.
const BASIN_FLOOR = -6, APRON = -2, BASIN_LENGTH = 62, SILL_LENGTH = 6, APRON_LENGTH = 8
const BASIN_S = chute.length - BASIN_LENGTH - SILL_LENGTH - APRON_LENGTH, TOE_CURVE = 46
// Ogee profile to s = 50, then a parabolic vertical curve onto the chute grade (no crease).
const ogee = (s: number) => SPILL_CREST - 37 * (s / 75) ** 1.6
const GRADE = (BASIN_FLOOR - 45) / (BASIN_S - 75 - TOE_CURVE / 2), CURVE_S = 50
const CURVE_A = -37 * 1.6 * CURVE_S ** .6 / 75 ** 1.6, CURVE_Y = ogee(CURVE_S)
const CURVE_D = (45 + GRADE * (CURVE_S - 75) - CURVE_Y) / ((CURVE_A - GRADE) / 2)
function chuteFloor(s: number) {
  if (s <= CURVE_S) return ogee(s)
  const t = s - CURVE_S
  if (t <= CURVE_D) return CURVE_Y + CURVE_A * t + (GRADE - CURVE_A) / (2 * CURVE_D) * t * t
  const toe = BASIN_S - TOE_CURVE
  if (s <= toe) return 45 + GRADE * (s - 75)
  if (s <= BASIN_S) { const u = s - toe; return 45 + GRADE * (toe - 75) + GRADE * u - GRADE * u * u / (2 * TOE_CURVE) }
  const sill = s - (BASIN_S + BASIN_LENGTH)
  if (sill <= 0) return BASIN_FLOOR
  if (sill <= SILL_LENGTH) return BASIN_FLOOR + (APRON - BASIN_FLOOR) * (1 - Math.cos(Math.PI * sill / SILL_LENGTH)) / 2
  return APRON
}
const chuteWidth = (s: number) => s <= 8 ? 43 : s >= 110 ? 28 : 43 - 15 * (s - 8) / 102
/** max(0, d) with the knee rounded over k. */
const softRamp = (d: number, k: number) => d <= 0 ? 0 : d >= k ? d - k / 2 : d * d / (2 * k)
// Training wall coping: 8 m above the floor down the chute, rising smoothly over the toe curve to 9 m along
// the stilling basin (above the jump), with no step.
const CHUTE_WALL = 8, TOE_S = BASIN_S - TOE_CURVE
const chuteWallTop = (s: number) => {
  const y = chuteFloor(s) + CHUTE_WALL
  if (s <= TOE_S) return y
  const t = clamp01((s - TOE_S) / TOE_CURVE), y0 = chuteFloor(TOE_S) + CHUTE_WALL
  return Math.max(y, y0 + (9 - y0) * t * t * (3 - 2 * t))
}

// Penstock: intake tower → tunnel through the right abutment (via (0,225) and (60,225), ≥15 m rock
// cover) → portal → exposed run on saddles → anchor block → buried run → inlet valve inside the hall
// (112, -3, 64), on the spiral case inlet at the runner axis.
export const TOWER: P2 = [-40, 190]
export const PORTAL = new Vector3(105, 46, 200)
const BEND = new Vector3(112, 30, 105)
const PENSTOCK_RADIUS = 2.3
// Powerhouse hall, tailrace and yards.
export const HALL = { x0: 100, x1: 148, z0: 45, z1: 69 }
export const UNIT_X = 112
// Tailrace: 22 m wide channel from the draft tube outlet face (z0 - 12) through the river wall, between
// 6 m thick gravity walls; the bed rises from the outlet invert (-8) to -3 over 25 m.
const TAIL_HALF = 11, TAIL_WALL = 6, TAIL_FACE = HALL.z0 - 12
const tailBed = (lz: number) => -3 - 5 * (1 - clamp01((TAIL_FACE - lz) / 25))

// Downstream river along the OSM centreline (world frame), level falling gently from the tailrace.
// The ribbon starts inside the dam body so it never folds back on itself.
const riverWorld = kelkit.filter(([x, z]) => toLocal(x, z)[0] > 90)
const river = polyline([[toWorld(50, 0)[0], toWorld(50, 0)[1]], ...riverWorld])
const RIVER_HALF = 17
const riverLevel = (s: number) => Math.max(.2, 2.7 - .0022 * s)
const riverLocal = (s: number) => { const p = river.at(s); return toLocal(p.x, p.z) }
// Right-bank river wall (gravity retaining wall, top at the yard, above the design-flood tailwater):
// the powerhouse yard and switchyard sit behind it. Inner face 20 m from the river centreline, 6 m thick.
const WALL_IN = RIVER_HALF + 3, WALL_OUT = WALL_IN + 6, WALL_MID = (WALL_IN + WALL_OUT) / 2
const WALL_S = (() => {
  let s0 = 0, s1 = 0
  for (let s = 0; s < river.length; s += 1) { const [lx] = riverLocal(s); if (lx < 62) s0 = s; if (lx < 246) s1 = s }
  return [s0, s1]
})()
/** Local z of the river wall's inner face at a given local x (for the tailrace walls). */
const wallInnerZ = (lx: number) => {
  for (let s = WALL_S[0]; s < WALL_S[1]; s += 1) { const [x, z] = riverLocal(s); if (x >= lx) return z + WALL_IN }
  return 25
}

// Roads: powerhouse access down the right bank (north of the switchyard), crest approaches on both
// abutments along the slopes.
const accessRoad = (() => {
  const pts: P2[] = [[152, 104], [160, 130], [244, 130]]
  for (const [x, z] of riverWorld) {
    const [lx, lz] = toLocal(x, z)
    if (lx > 300) pts.push([lx, lz + 72])
  }
  return polyline(pts.filter(([lx, lz]) => { const [x, z] = toWorld(lx, lz); return Math.abs(x) < 1090 && Math.abs(z) < 890 }))
})()
const crestRoads = [polyline([[5, DAM_RIGHT - 4], [-20, 262], [-60, 244], [-100, 232], [-160, 236]]),
  polyline([[5, DAM_LEFT + 4], [35, -228], [42, -262], [42, -320], [40, -380], [40, -430]])]

// Outgoing 154 kV line: switchyard line gantry, then suspension towers up the right bank.
const LINE_TOWERS: P2[] = [[330, 150], [590, 320], [850, 490]]
const line = polyline([[228, 98], ...LINE_TOWERS])

// Junction of the basin outlet with the river: the left bank is cut back to the apron level.
const POOL = { x0: 436, x1: 470, z0: 46, z1: 76, bed: -1.5 }
// Crest control house pad (right abutment) and environmental flow valve house pad (left toe).
const CREST_PAD = { x0: 10, x1: 32, z0: 250, z1: 276 }
const ENV_PAD = { x0: 70, x1: 96, z0: -40, z1: -16, level: 4 }

const base = gridHeight(decodeGrid(terrainGrid))
const boxOut = (lx: number, lz: number, b: { x0: number; x1: number; z0: number; z1: number }) =>
  Math.hypot(Math.max(0, b.x0 - lx, lx - b.x1), Math.max(0, b.z0 - lz, lz - b.z1))
/** Cut and fill to a level inside a rectangle with 1:1.5 batters outside it. */
const platform = (h: number, out: number, level: number) => Math.min(Math.max(h, level - out / 1.5), level + out / 1.5)

/** Terrain with the excavations and platforms the works need (world frame in, world frame out). */
export function groundHeight(x: number, z: number) {
  let h = base(x, z)
  const [lx, lz] = toLocal(x, z)
  // Dam: rock excavated to the crest under the crest slab; downstream the slopes meet the face as they are.
  if (lz > DAM_LEFT - 2 && lz < DAM_RIGHT + 2 && lx > -2 && lx < 12) h = Math.min(h, CREST - .4)
  h = platform(h, boxOut(lx, lz, CREST_PAD), CREST)
  // Intake approach channel and spillway approach, excavated below the reservoir.
  h = Math.min(h, 63 + boxOut(lx, lz, { x0: -130, x1: -47, z0: 172, z1: 208 }) / 1.5)
  h = Math.min(h, 74 + boxOut(lx, lz, { x0: -90, x1: 0, z0: -152, z1: -100 }) / 1.5)
  // Spillway chute cut: an 8 m bench beyond each wall, then 1:1 side slopes.
  const c = chute.nearest(lx, lz)
  if (c.along < chute.length + 2) {
    // Down the chute an 8 m bench and 1:1 slopes; along the basin the ground is left against its walls
    // (backfilled on the hill side, free-standing toward the river) and only the slab footprint is excavated.
    if (c.along < BASIN_S - TOE_CURVE) h = Math.min(h, chuteFloor(c.along) - 1.5 + Math.max(0, c.distance - chuteWidth(c.along) / 2 - 8))
    else if (c.distance < chuteWidth(c.along) / 2 + 1.5) h = Math.min(h, chuteFloor(c.along) - 1.5)
    // Behind the basin walls: a level 6 m berm 0.6 m under the coping, then a 1:1.5 cut slope, so the
    // ground meets the wall on a straight line.
    // The knee at the berm edge is rounded over 4 m.
    if (c.along >= TOE_S) h = Math.min(h, chuteWallTop(Math.min(c.along, chute.length)) - .6 + softRamp(c.distance - chuteWidth(c.along) / 2 - 7, 4) / 1.5)
  }
  // Where the valley side falls away below the chute, it runs on a compacted rockfill embankment whose crest
  // is level with the underside of the floor slab, with 1:1.5 batters; the training walls stand free above it
  // (no step for the 2 m ground mesh to show); the stilling basin is founded in the excavation at the end.
  if (c.along > 200 && c.along < BASIN_S - 20) {
    const crest = chuteFloor(c.along) - 1.5
    const out = c.distance - chuteWidth(c.along) / 2 - 1
    h = out <= 0 ? Math.max(h, chuteFloor(c.along) - 1.5) : Math.max(h, crest - out / 1.5)
  }
  // River wall: which side of its centreline the point is on (the wall itself hides the step).
  const r = river.nearest(x, z), rightBank = lz > toLocal(r.px, r.pz)[1]
  const reach = Math.min(r.along - WALL_S[0], WALL_S[1] - r.along)
  const riverFront = rightBank && reach > 0 && r.distance <= WALL_MID
  const behindWall = rightBank && r.distance > WALL_MID
  // Powerhouse yard and switchyard platforms behind the wall.
  if (!riverFront) {
    h = platform(h, boxOut(lx, lz, { x0: 70, x1: 244, z0: 0, z1: 112 }), YARD)
    h = platform(h, boxOut(lx, lz, { x0: 160, x1: 238, z0: 46, z1: 114 }), SWITCHYARD - .2) // under the 0.6 m gravel layer
    if (lx > 126.4 && lx < 139.6 && lz > 74.5 && lz < 85.5) h = Math.min(h, YARD - 1.2) // transformer oil pit
    if (lx > 150 && lx < 160 && lz > 86 && lz < 94) h = Math.max(h, YARD + (lx - 150) / 10 * (SWITCHYARD - .2 - YARD)) // ramp to the yard gate
  }
  // Tailrace channel between its walls (split in the middle of each wall).
  if (Math.abs(lx - UNIT_X) < TAIL_HALF + TAIL_WALL / 2 && lz < TAIL_FACE + 4 && lz > -12) h = Math.min(h, tailBed(lz)) // runs on under the outlet block
  // Penstock trench along the exposed run and the cut in front of the portal.
  const run = new Vector3().subVectors(BEND, PORTAL)
  const f = ((lx - PORTAL.x) * run.x + (lz - PORTAL.z) * run.z) / (run.x ** 2 + run.z ** 2), fc = clamp01(f)
  const off = Math.hypot(lx - PORTAL.x - run.x * fc, lz - PORTAL.z - run.z * fc)
  if (f > -.03 && f < 1) h = Math.min(h, PORTAL.y + run.y * fc - PENSTOCK_RADIUS - 1.2 + Math.max(0, off - 7))
  // River channel below the dam with 1:1.1 banks (not behind the river wall; ramped past its end), and the plunge pool.
  if (lx > 58) { // from just under the toe, so no rock nub stands proud of the face
    const held = behindWall ? Math.max(0, reach + 6) * 1.5 : 0
    h = Math.min(h, riverLevel(r.along) - 1.8 + Math.max(0, r.distance - RIVER_HALF + 4) * .9 + held)
    h = Math.min(h, POOL.bed + boxOut(lx, lz, POOL) * .9)
  }
  // Valve house pad at the left toe.
  h = platform(h, boxOut(lx, lz, ENV_PAD), ENV_PAD.level)
  // Roads benched into the slopes.
  for (const road of [accessRoad, ...crestRoads]) {
    const r = road.nearest(lx, lz)
    if (r.distance < 60 && r.along > 0 && r.along < road.length) h = platform(h, Math.max(0, r.distance - 4.5), roadLevel(road, r.along))
  }
  return h
}
function roadLevel(road: ReturnType<typeof polyline>, s: number) {
  // A running mean of the natural ground, held at crest level where it leaves the dam.
  let sum = 0
  for (let k = -4; k <= 4; k++) { const p = road.at(s + k * 8); const [x, z] = toWorld(p.x, p.z); sum += base(x, z) }
  const ground = sum / 9
  if (road === accessRoad) return Math.max(YARD, ground)
  // Crest roads leave the dam at crest level and then follow the slope at no more than 8%.
  return Math.min(Math.max(ground, CREST - .08 * s), CREST + .08 * s)
}
const localGround = (lx: number, lz: number) => { const [x, z] = toWorld(lx, lz); return groundHeight(x, z) }

// Map bearings: downstream is 288°, so 105° looks upstream at the dam face.
export const yesilirmakViews = {
  site: { at: toWorld(150, 10), zoom: 16.3, bearing: 100 },
  spillway: { at: toWorld(70, -120), zoom: 17.9, bearing: 122 },
  powerhouse: { at: toWorld(124, 60), zoom: 18.5, bearing: 52 },
}

// Camera shots for the Plants page (world frame: east, up, south; metres). Given in the dam frame.
type XYZ = [number, number, number]
const shot = (target: XYZ, camera: XYZ) => {
  const [tx, tz] = toWorld(target[0], target[2]), [cx, cz] = toWorld(camera[0], camera[2])
  return { target: [tx, target[1], tz] as XYZ, camera: [cx, camera[1], cz] as XYZ }
}
export const yesilirmakShots = {
  site: shot([110, 40, 10], [560, 250, 250]),
  intake: shot([-40, 88, 192], [-130, 140, 110]),
  spillway: shot([40, 70, -126], [170, 175, -250]),
  powerhouse: shot([125, 28, 55], [215, 95, -35]),
  outlet: shot([420, 0, 30], [520, 70, -70]),
  switchyard: shot([196, 28, 80], [285, 80, 5]),
  transformer: shot([133, 29, 80], [138, 52, 116]), // over the control building into the bay between the fire walls
}
export type YesilirmakShot = keyof typeof yesilirmakShots

export function yesilirmakExterior(options: { waterTime?: WaterTime; repaint?: () => void } = {}) {
  const repaint = options.repaint, time = options.waterTime ?? { value: 0 }
  const root = new Group()
  const groups = Object.fromEntries((['boundary', 'water', 'buildings', 'equipment'] as Layer[]).map(name => {
    const g = new Group(); g.name = name; root.add(g); return [name, g]
  })) as Record<Layer, Group>
  // Structures are authored in the dam frame; each layer holds one rotated frame.
  const frames = Object.fromEntries((Object.keys(groups) as Layer[]).map(name => {
    const f = new Group(); f.rotation.y = THETA; groups[name].add(f); return [name, f]
  })) as Record<Layer, Group>

  // ---------- ground, trees, boulders ----------
  const shore = (x: number, z: number, y: number) => {
    const [lx] = toLocal(x, z)
    if (lx < 0) return (y - LEVEL) * 3
    return river.nearest(x, z).distance - RIVER_HALF
  }
  // Walls meet cut ground around the powerhouse, and the chute's backfill meets its 1 m training walls: mesh
  // both areas (one world rectangle, as their boxes overlap) at 2 m so the walls hide every step.
  const corners = ([[55, -20], [255, -20], [55, 118], [255, 118], [190, -140], [300, -90], [420, -20], [470, -50], [470, 80], [380, 60], [190, -60]] as P2[])
    .map(([a, b]) => toWorld(a, b))
  const patch = { x0: Math.min(...corners.map(c => c[0])), x1: Math.max(...corners.map(c => c[0])),
    z0: Math.min(...corners.map(c => c[1])), z1: Math.max(...corners.map(c => c[1])), step: 2 }
  const ground = dressedTerrain(bounds, 10, groundHeight, shore, repaint, [patch])
  ground.name = ''
  root.add(ground)

  const random = seeded(4721)
  const keepClear = (x: number, z: number, y: number) => {
    const [lx, lz] = toLocal(x, z)
    if (lx < 6 && y < LEVEL + 1.5) return true
    if (lx > 60 && river.nearest(x, z).distance < RIVER_HALF + 6) return true
    if (lx > -24 && lx < 105 && lz > DAM_LEFT - 18 && lz < DAM_RIGHT + 18) return true
    if (chute.nearest(lx, lz).distance < 30) return true
    if (lx > 60 && lx < 255 && lz > -15 && lz < 140) return true // yards, tailrace and their slopes
    if (boxOut(lx, lz, POOL) < 15 || boxOut(lx, lz, ENV_PAD) < 8 || boxOut(lx, lz, CREST_PAD) < 10) return true
    if (lx > -62 && lx < -18 && lz > 168 && lz < 262) return true
    if (line.nearest(lx, lz).distance < 14) return true // line corridor
    const run = new Vector3().subVectors(BEND, PORTAL), f = ((lx - PORTAL.x) * run.x + (lz - PORTAL.z) * run.z) / (run.x ** 2 + run.z ** 2)
    if (f > -0.1 && f < 1.1 && Math.hypot(lx - PORTAL.x - run.x * f, lz - PORTAL.z - run.z * f) < 13) return true
    for (const road of [accessRoad, ...crestRoads]) if (road.nearest(lx, lz).distance < 9) return true
    return false
  }
  cardForest(groups.boundary, {
    count: 7600, tries: 40000, area: bounds, random, height: [6, 15],
    place: (x, z) => {
      const y = groundHeight(x, z)
      if (keepClear(x, z, y)) return null
      const slope = Math.hypot(base(x + 6, z) - base(x - 6, z), base(x, z + 6) - base(x, z - 6)) / 12
      if (slope > 1.1 || (slope > .75 && random() < .6)) return null // rock faces stay open
      return y
    },
  }, repaint)
  boulders(groups.boundary, 520, random, () => {
    const s = 40 + random() * (river.length - 60), p = river.at(s), side = random() < .5 ? -1 : 1
    const off = RIVER_HALF + random() * 5 - 1.5, x = p.x - p.tz * off * side, z = p.z + p.tx * off * side
    if (Math.abs(x) > 1040 || Math.abs(z) > 840) return null
    return [x, groundHeight(x, z), z, .25 + random() ** 2 * 1.5]
  }, repaint)

  // ---------- water ----------
  addReservoir(groups.water, time)
  addRiver(groups.water, time)

  // ---------- batched small parts (dam frame) ----------
  const transform = new Object3D()
  const shapes = { box: new BoxGeometry(1, 1, 1), cylinder: new CylinderGeometry(.5, .5, 1, 14) }
  const colours = new Map<string, MeshLambertMaterial>()
  const batches = new Map<string, { layer: Layer; geometry: BufferGeometry; material: Material; matrices: Matrix4[] }>()
  const finish = (color: string | Material) => {
    if (typeof color !== 'string') return color
    if (!colours.has(color)) colours.set(color, new MeshLambertMaterial({ color }))
    return colours.get(color)!
  }
  function shape(layer: Layer, kind: keyof typeof shapes, color: string | Material, x: number, y: number, z: number,
    w: number, h: number, d: number, rx = 0, ry = 0, rz = 0) {
    const id = [layer, kind, typeof color === 'string' ? color : color.uuid].join('/')
    if (!batches.has(id)) batches.set(id, { layer, geometry: shapes[kind], material: finish(color), matrices: [] })
    transform.position.set(x, y, z); transform.scale.set(w, h, d); transform.rotation.set(rx, ry, rz); transform.updateMatrix()
    batches.get(id)!.matrices.push(transform.matrix.clone())
  }
  /** A box or cylinder spanning two points (cylinders and square beams). */
  function member(layer: Layer, kind: keyof typeof shapes, color: string | Material, a: Vector3, b: Vector3, size: number) {
    const mid = new Vector3().addVectors(a, b).multiplyScalar(.5), len = a.distanceTo(b)
    transform.position.copy(mid); transform.scale.set(size, len, size)
    transform.quaternion.setFromUnitVectors(new Vector3(0, 1, 0), new Vector3().subVectors(b, a).normalize())
    transform.updateMatrix()
    const id = [layer, kind, typeof color === 'string' ? color : color.uuid].join('/')
    if (!batches.has(id)) batches.set(id, { layer, geometry: shapes[kind], material: finish(color), matrices: [] })
    batches.get(id)!.matrices.push(transform.matrix.clone())
    transform.rotation.set(0, 0, 0)
  }

  const cast = weathered(concreteMaterial(() => repaint?.()), { key: 'cast' })
  const damCast = weathered(concreteMaterial(() => repaint?.()), { key: 'dam', blocks: 15 })
  function concrete(layer: Layer, geometry: BufferGeometry, tile = 5, material: Material = cast) {
    if (!geometry.getAttribute('uv')) geometry.setAttribute('uv', new Float32BufferAttribute(new Float32Array(geometry.getAttribute('position').count * 2), 2))
    const mesh = new Mesh(projectSurface(geometry, tile), material)
    mesh.castShadow = mesh.receiveShadow = true
    frames[layer].add(mesh)
    return mesh
  }
  function block(layer: Layer, x0: number, x1: number, y0: number, y1: number, z0: number, z1: number, tile = 5) {
    const g = new BoxGeometry(x1 - x0, y1 - y0, z1 - z0)
    g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    return concrete(layer, g, tile)
  }
  /** Lowest ground under a dam-frame rectangle, for foundations. */
  function footing(x0: number, x1: number, z0: number, z1: number) {
    let low = Infinity
    for (let i = 0; i <= 4; i++) for (let j = 0; j <= 4; j++) low = Math.min(low, localGround(x0 + (x1 - x0) * i / 4, z0 + (z1 - z0) * j / 4))
    return low - 1.5
  }

  // ---------- façade, roof and plant kit (dam frame) ----------
  // Every fitting is built from parts at their site size: pressed-steel door frames with hinges, levers and kick
  // plates, bulkhead lamps with lens and guard, framed louvres with raked blades, roller shutters with coil hood,
  // drive and guides, condensing units with fan guards, outdoor enclosures with door seam, hinges and gland plate.
  // A wall is given by its normal axis, its coordinate and its outward sign; u runs along it in dam coordinates.
  type Wall = { axis: 'x' | 'z'; at: number; n: number }
  const trim = '#3c464a', coping = '#c6c7c0', plinth = '#999d97', stainless = '#c9cdcd', galvanised = '#9ea7a6'
  const safety = '#cfa64a', ink = '#262b2d', signWhite = '#eceee8', hydraulic = '#2e7394', hydraulicDark = '#295d74'
  const bulb = new MeshStandardMaterial({ color: '#fff4d6', emissive: '#ffe2a0', emissiveIntensity: .7 })
  /** Box on a wall: bw along the wall, bh tall, t thick, standing `out` proud; tilt rakes it about the wall line. */
  function onWall(wall: Wall, u: number, y: number, bw: number, bh: number, t: number, colour: string | Material, out = 0, tilt = 0, layer: Layer = 'buildings') {
    const o = wall.at + wall.n * (out + t / 2)
    if (wall.axis === 'x') shape(layer, 'box', colour, o, y, u, t, bh, bw, 0, 0, -tilt * wall.n)
    else shape(layer, 'box', colour, u, y, o, bw, bh, t, tilt * wall.n, 0, 0)
  }
  const wallPoint = (wall: Wall, u: number, y: number, out: number) =>
    wall.axis === 'x' ? new Vector3(wall.at + wall.n * out, y, u) : new Vector3(u, y, wall.at + wall.n * out)
  /** Cylinder on a wall, its axis across the wall (`across`) or along it; `out` is its near end or its axis. */
  function wallCylinder(wall: Wall, u: number, y: number, diameter: number, length: number, colour: string | Material, out: number, across: boolean, layer: Layer = 'buildings') {
    const p = wallPoint(wall, u, y, across ? out + length / 2 : out), alongX = (wall.axis === 'x') === across
    shape(layer, 'cylinder', colour, p.x, p.y, p.z, diameter, length, diameter, alongX ? 0 : Math.PI / 2, 0, alongX ? Math.PI / 2 : 0)
  }
  /** Bulkhead lamp: back plate, die-cast body, opal lens, two guard bars, cable gland underneath. */
  function bulkhead(wall: Wall, u: number, y: number, layer: Layer = 'buildings') {
    onWall(wall, u, y, .34, .26, .03, trim, 0, 0, layer)
    onWall(wall, u, y, .3, .22, .1, '#4a5052', .03, 0, layer)
    onWall(wall, u, y - .01, .23, .14, .02, bulb, .13, 0, layer)
    for (const s of [-1, 1]) onWall(wall, u + s * .06, y - .01, .015, .18, .015, trim, .15, 0, layer)
    const g = wallPoint(wall, u, y - .15, .08)
    shape(layer, 'cylinder', ink, g.x, g.y, g.z, .04, .06, .04)
  }
  /** Pressed-steel doorset: frame in the reveal, leaves with hinges, lever and escutcheon, kick plate, grille. */
  function door(wall: Wall, u: number, base: number, width: number, height: number, leaves: 1 | 2, paint: string) {
    onWall(wall, u, base + height + .05, width + .2, .1, .2, trim)
    for (const s of [-1, 1]) onWall(wall, u + s * (width / 2 + .05), base + height / 2, .1, height, .2, trim)
    const leaf = width / leaves
    for (let i = 0; i < leaves; i++) {
      const c = u - width / 2 + leaf * (i + .5), hinge = leaves === 2 && i === 1 ? 1 : -1
      onWall(wall, c, base + height / 2, leaf - .02, height - .02, .05, paint, .1)
      onWall(wall, c, base + .18, leaf - .16, .3, .01, stainless, .15) // kick plate
      for (const y of [.25, height / 2, height - .25]) onWall(wall, c + hinge * (leaf / 2 - .015), base + y, .05, .15, .04, trim, .14) // hinge knuckles
      const h = c - hinge * (leaf / 2 - .1)
      onWall(wall, h, base + 1.05, .05, .24, .015, stainless, .15) // escutcheon
      onWall(wall, h, base + 1.1, .025, .025, .04, stainless, .16) // spindle
      onWall(wall, h + hinge * .07, base + 1.1, .16, .025, .025, stainless, .2) // lever
      if (i === 0) { // transfer grille low in the leaf
        onWall(wall, c, base + .72, leaf - .4, .42, .01, ink, .15)
        for (let k = 0; k < 4; k++) onWall(wall, c, base + .57 + k * .1, leaf - .44, .02, .05, trim, .15, .6)
      }
    }
  }
  /** Steel canopy with a fascia gutter, hung on two tie rods from wall plates. */
  function canopy(wall: Wall, u: number, y: number, width: number, depth: number) {
    onWall(wall, u, y, width, .12, depth, '#9aa0a0')
    onWall(wall, u, y + .03, width + .04, .2, .04, trim, depth)
    for (const s of [-1, 1]) {
      const uu = u + s * (width / 2 - .25)
      onWall(wall, uu, y + .95, .12, .16, .03, trim)
      member('buildings', 'cylinder', trim, wallPoint(wall, uu, y + .95, .03), wallPoint(wall, uu, y + .07, depth - .08), .035)
    }
  }
  /** Concrete step with a yellow nosing strip. */
  function step(wall: Wall, u: number, base: number, width: number, depth: number) {
    onWall(wall, u, base + .09, width, .18, depth, '#a9aba5')
    onWall(wall, u, base + .186, width - .1, .012, .06, safety, depth - .07)
  }
  /** Sign plate: white enamel with a coloured title band and lettering lines. */
  function sign(wall: Wall, u: number, y: number, w: number, h: number, band = '#2b4f7a', layer: Layer = 'buildings') {
    onWall(wall, u, y, w, h, .02, signWhite, 0, 0, layer)
    onWall(wall, u, y + h * .28, w - .04, h * .26, .004, band, .02, 0, layer)
    for (const k of [0, 1]) onWall(wall, u - w * .08 * k, y - h * (.06 + .2 * k), w * (.76 - .2 * k), h * .08, .004, ink, .02, 0, layer)
  }
  /** Louvre: frame, insect mesh behind, raked blades, drip sill. */
  function louvre(wall: Wall, u: number, y: number, w: number, h: number) {
    onWall(wall, u, y, w - .1, h - .1, .02, ink)
    for (const s of [-1, 1]) {
      onWall(wall, u, y + s * (h / 2 - .03), w, .06, .12, trim)
      onWall(wall, u + s * (w / 2 - .03), y, .06, h - .12, .12, trim)
    }
    const n = Math.max(4, Math.round((h - .12) / .11))
    for (let k = 0; k < n; k++) onWall(wall, u, y - h / 2 + .1 + k * (h - .2) / (n - 1), w - .12, .025, .13, '#79858a', .01, .7)
    onWall(wall, u, y - h / 2 - .03, w + .1, .04, .18, coping)
  }
  /** Roller shutter: curtain with slat joints and bottom bar, guides, coil hood with end plates, gear motor and
   *  hand chain, push-button station and two bollards guarding the jambs. */
  function rollerDoor(wall: Wall, u: number, base: number, rw: number, rh: number) {
    onWall(wall, u, base + rh / 2, rw, rh, .04, '#8c938f', .12)
    for (let y = base + .25; y < base + rh - .1; y += .25) onWall(wall, u, y, rw - .04, .03, .025, '#7d8582', .16)
    onWall(wall, u, base + .06, rw, .12, .09, '#4a5052', .11)
    for (const s of [-1, 1]) onWall(wall, u + s * (rw / 2 + .07), base + (rh + .3) / 2, .14, rh + .3, .22, '#cfa64a')
    const hy = base + rh + .42
    wallCylinder(wall, u, hy, .7, rw + .3, '#7d8582', .38, false)
    for (const s of [-1, 1]) onWall(wall, u + s * (rw / 2 + .18), hy, .06, .8, .76, '#7d8582')
    const m = u + rw / 2 + .21
    onWall(wall, m + .09, hy, .14, .3, .28, '#2e7394', .24)
    wallCylinder(wall, m + .41, hy, .26, .5, '#2e7394', .38, false)
    wallCylinder(wall, m + .7, hy, .2, .08, ink, .38, false)
    onWall(wall, m + .1, hy - rh * .4, .015, rh * .8, .015, '#8d9696', .3)
    const b = u + rw / 2 + .75
    onWall(wall, b, base + 1.4, .2, .32, .1, '#c9cdcd')
    for (const [k, c] of [[-1, '#c9cdcd'], [0, '#b8322a'], [1, ink]] as const) wallCylinder(wall, b, base + 1.4 + k * .09, .045, .03, c, .1, true)
    for (const s of [-1, 1]) {
      const p = wallPoint(wall, u + s * (rw / 2 + .45), base + .5, .55)
      shape('buildings', 'cylinder', safety, p.x, p.y, p.z, .2, 1, .2)
      shape('buildings', 'cylinder', ink, p.x, base + .8, p.z, .21, .1, .21)
    }
  }
  /** Air-cooled condensing unit on two roof rails: corner posts and frame, louvred coil guards, two fans under
   *  wire guards, service panel with screws, nameplate, isolator, insulated refrigerant lines into the roof. */
  function condenser(x: number, y: number, z: number) {
    const casing = '#c9cdcd', y0 = y + .12, h = 1.15, yc = y0 + h / 2
    for (const dz of [-.5, .5]) shape('equipment', 'box', '#4a5052', x, y + .06, z + dz, 2.5, .12, .1)
    shape('equipment', 'box', '#4a5052', x, yc, z, 2.06, h - .1, 1.26)
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) shape('equipment', 'box', casing, x + sx * 1.06, yc, z + sz * .66, .08, h, .08)
    for (const yy of [y0 + .04, y0 + h - .04]) {
      for (const sz of [-1, 1]) shape('equipment', 'box', casing, x, yy, z + sz * .66, 2.2, .08, .08)
      for (const sx of [-1, 1]) shape('equipment', 'box', casing, x + sx * 1.06, yy, z, .08, .08, 1.24)
    }
    for (const sz of [-1, 1]) for (let k = 0; k < 8; k++) shape('equipment', 'box', casing, x, y0 + .16 + k * .12, z + sz * .655, 2.04, .03, .07, sz * .5)
    for (const sx of [-1, 1]) shape('equipment', 'box', casing, x + sx * 1.085, yc, z, .02, h - .1, 1.24)
    shape('equipment', 'box', casing, x, y0 + h + .015, z, 2.2, .03, 1.4)
    for (const fx of [-.52, .52]) {
      shape('equipment', 'cylinder', '#262b2d', x + fx, y0 + h + .06, z, .9, .06, .9)
      for (let k = -3; k <= 3; k++) {
        const c = 2 * Math.sqrt(.45 ** 2 - (k * .12) ** 2)
        shape('equipment', 'box', '#c9cdcd', x + fx + k * .12, y0 + h + .1, z, .015, .015, c)
        shape('equipment', 'box', '#c9cdcd', x + fx, y0 + h + .1, z + k * .12, c, .015, .015)
      }
      shape('equipment', 'cylinder', '#262b2d', x + fx, y0 + h + .1, z, .16, .04, .16)
    }
    const end = x + 1.1
    shape('equipment', 'box', '#c9cdcd', end + .005, yc + .1, z + .2, .01, .5, .5)
    for (const dy of [-.22, .22]) for (const dz of [-.22, .22]) shape('equipment', 'box', ink, end + .012, yc + .1 + dy, z + .2 + dz, .01, .02, .02)
    shape('equipment', 'box', signWhite, end + .012, yc - .3, z + .2, .01, .08, .16)
    shape('equipment', 'box', '#8d9696', end + .05, yc - .05, z - .45, .1, .25, .15) // isolator
    shape('equipment', 'box', '#b8322a', end + .12, yc - .02, z - .45, .04, .1, .03)
    for (const [dz, d] of [[-.25, .07], [-.12, .045]]) {
      member('equipment', 'cylinder', '#262b2d', new Vector3(end, yc - .3, z + dz), new Vector3(end + .32, yc - .3, z + dz), d)
      member('equipment', 'cylinder', '#262b2d', new Vector3(end + .32, yc - .3 + d / 2, z + dz), new Vector3(end + .32, y + .1, z + dz), d)
    }
    shape('equipment', 'cylinder', '#4a5052', end + .32, y + .2, z - .18, .3, .2, .3) // pipe boot through the membrane
  }
  /** Roof vent stack with a flashing collar and a mushroom cowl on three stays. */
  function ventStack(x: number, y: number, z: number) {
    shape('equipment', 'cylinder', '#4a5052', x, y + .05, z, .4, .1, .4)
    shape('equipment', 'cylinder', '#8d9696', x, y + .5, z, .22, .8, .22)
    for (let k = 0; k < 3; k++) shape('equipment', 'box', '#8d9696', x + .09 * Math.cos(k * 2.094), y + .97, z + .09 * Math.sin(k * 2.094), .02, .16, .02)
    shape('equipment', 'cylinder', '#8d9696', x, y + 1.07, z, .46, .05, .46)
    shape('equipment', 'cylinder', '#8d9696', x, y + 1.12, z, .26, .06, .26)
  }
  /** Telemetry mast on a ballasted roof frame: stays, Yagi, whip, feeder, optional microwave dish. */
  function radioMast(x: number, y: number, z: number, height: number, dish: boolean) {
    shape('equipment', 'box', '#4a5052', x, y + .05, z, 1.4, .1, 1.4)
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
      shape('equipment', 'box', '#a9aba5', x + sx * .5, y + .15, z + sz * .5, .38, .1, .38)
      member('equipment', 'box', galvanised, new Vector3(x + sx * .6, y + .1, z + sz * .6), new Vector3(x, y + 1.3, z), .04)
    }
    const top = y + .1 + height
    shape('equipment', 'cylinder', galvanised, x, (y + .1 + top) / 2, z, .11, height, .11)
    shape('equipment', 'cylinder', ink, x + .07, (y + .1 + top) / 2, z, .025, height, .025)
    shape('equipment', 'cylinder', '#eceee8', x, top + .5, z, .03, 1, .03)
    shape('equipment', 'cylinder', galvanised, x + .7, top - .5, z, .035, 1.6, .035, 0, 0, Math.PI / 2)
    for (let k = 0; k < 6; k++) shape('equipment', 'cylinder', galvanised, x + .1 + k * .26, top - .5, z, .015, .5 - k * .03, .015, Math.PI / 2)
    if (dish) {
      shape('equipment', 'box', galvanised, x, top - 1.4, z + .12, .08, .3, .24)
      shape('equipment', 'cylinder', '#eceee8', x, top - 1.4, z + .3, .8, .12, .8, Math.PI / 2)
      shape('equipment', 'cylinder', '#eceee8', x, top - 1.4, z + .45, .3, .18, .3, Math.PI / 2)
    }
  }
  /** Outdoor steel enclosure: body, door leaf in a dark seam, hinges, handle, nameplate, rain hood, gland plate. */
  function enclosure(cx: number, y0: number, cz: number, w: number, h: number, d: number, face: Wall['axis'], n: number, paint: string, layer: Layer = 'equipment') {
    shape(layer, 'box', paint, cx, y0 + h / 2, cz, w, h, d)
    const wall: Wall = { axis: face, at: face === 'x' ? cx + n * w / 2 : cz + n * d / 2, n }
    const u = face === 'x' ? cz : cx, span = face === 'x' ? d : w
    onWall(wall, u, y0 + h / 2, span - .03, h - .03, .006, ink, 0, 0, layer)
    onWall(wall, u, y0 + h / 2, span - .07, h - .07, .015, paint, .006, 0, layer)
    for (const k of [.2, .8]) onWall(wall, u - (span / 2 - .04), y0 + h * k, .03, .08, .03, '#8d9696', 0, 0, layer)
    onWall(wall, u + span / 2 - .09, y0 + h * .55, .035, .14, .03, ink, .02, 0, layer)
    onWall(wall, u, y0 + h * .8, Math.min(.18, span * .4), .06, .004, signWhite, .021, 0, layer)
    shape(layer, 'box', paint, cx + (face === 'x' ? n * .03 : 0), y0 + h + .015, cz + (face === 'z' ? n * .03 : 0), w + (face === 'x' ? .1 : .06), .03, d + (face === 'z' ? .1 : .06))
    shape(layer, 'box', '#8d9696', cx, y0 - .01, cz, w - .04, .02, d - .04)
  }
  /** Guard railing on posts with knee rail and toe board along a straight edge. */
  function railing(a: Vector3, b: Vector3, layer: Layer = 'equipment') {
    const len = a.distanceTo(b), n = Math.max(1, Math.round(len / 1.8))
    for (let i = 0; i <= n; i++) { const p = a.clone().lerp(b, i / n); shape(layer, 'box', '#8d9696', p.x, p.y + .54, p.z, .06, 1.08, .06) }
    for (const h of [.55, 1.06]) member(layer, 'cylinder', '#cfa64a', a.clone().setY(a.y + h), b.clone().setY(b.y + h), .05)
    member(layer, 'box', '#cfa64a', a.clone().setY(a.y + .08), b.clone().setY(b.y + .08), .025)
  }

  // ---------- ancillary buildings ----------
  // Rendered reinforced-concrete buildings on a plinth, flat roof behind a coped parapet with its
  // membrane, condensing unit, vent stacks and air terminals, rainwater heads and downpipes, framed windows with
  // sills, steel doorsets under canopies with a step, lamp and sign, louvres and roller shutters.
  type Face = 'x0' | 'x1' | 'z0' | 'z1'
  type House = { x0: number; x1: number; z0: number; z1: number; base: number; top: number; bottom?: number; floors?: number
    faces: Partial<Record<Face, { rows?: number[]; door?: number; roller?: [number, number, number]; louvres?: number[] }>> }
  const render = weathered(concreteMaterial(() => repaint?.()), { key: 'render' }); render.color.set('#ece6da')
  const pane = new MeshStandardMaterial({ color: '#2a4250', roughness: .08, metalness: .55 })
  function house(h: House) {
    const { x0, x1, z0, z1, base, top } = h, bottom = h.bottom ?? base - .5, w = x1 - x0, d = z1 - z0, cx = (x0 + x1) / 2, cz = (z0 + z1) / 2
    const body = new BoxGeometry(w, top - bottom, d); body.translate(cx, (top + bottom) / 2, cz)
    concrete('buildings', body, 4, render)
    shape('buildings', 'box', plinth, cx, base + .2, cz, w + .16, .9, d + .16)
    for (let f = 1; f < (h.floors ?? 1); f++) shape('buildings', 'box', coping, cx, base + (top - base) * f / (h.floors ?? 1), cz, w + .08, .22, d + .08) // floor band
    // Parapet, coping and roof.
    for (const z of [z0 + .125, z1 - .125]) shape('buildings', 'box', render, cx, top + .45, z, w, .9, .25)
    for (const x of [x0 + .125, x1 - .125]) shape('buildings', 'box', render, x, top + .45, cz, .25, .9, d - .5)
    for (const z of [z0 + .15, z1 - .15]) shape('buildings', 'box', coping, cx, top + .94, z, w + .1, .08, .4)
    for (const x of [x0 + .15, x1 - .15]) shape('buildings', 'box', coping, x, top + .94, cz, .4, .08, d - .5)
    shape('buildings', 'box', '#55595a', cx, top + .05, cz, w - .5, .1, d - .5)
    condenser(x0 + Math.min(3, w * .3), top + .1, z0 + Math.min(2.6, d * .3))
    for (const k of [.45, .7]) ventStack(x0 + w * k, top + .1, z1 - 1.2)
    // Air terminals on the parapet corners, copper down conductor with its test clamp on one corner.
    for (const x of [x0 + .15, x1 - .15]) for (const z of [z0 + .15, z1 - .15]) {
      shape('equipment', 'box', '#8d9696', x, top + 1, z, .1, .04, .1)
      shape('equipment', 'cylinder', '#c9cdcd', x, top + 1.52, z, .02, 1, .02)
    }
    shape('buildings', 'box', '#b07a4a', x1 - .6, (base + top + 1) / 2, z0 - .005, .03, top + 1 - base, .01)
    shape('buildings', 'box', '#8d9696', x1 - .6, base + 1.5, z0 - .03, .1, .14, .05)
    // Rainwater: scupper through the parapet, hopper head, downpipe on brackets, shoe onto a splash block.
    for (const [x, zw, nz] of [[x0 + .4, z0, -1], [x1 - .4, z1, 1]]) {
      const z = zw + nz * .12
      shape('buildings', 'cylinder', '#6d7577', x, (base + .2 + top) / 2, z, .14, top - base - .2, .14)
      shape('buildings', 'box', coping, x, top + .2, zw + nz * .04, .22, .12, .2)
      shape('buildings', 'box', '#6d7577', x, top + .1, zw + nz * .15, .34, .34, .3)
      for (let y = base + 1.5; y < top - .4; y += 2) shape('buildings', 'box', '#6d7577', x, y, zw + nz * .1, .2, .05, .2)
      shape('buildings', 'box', '#6d7577', x, base + .22, zw + nz * .2, .16, .12, .26)
      shape('buildings', 'box', '#a9aba5', x, base + .03, zw + nz * .5, .35, .06, .5)
    }
    for (const [face, spec] of Object.entries(h.faces) as [Face, NonNullable<House['faces'][Face]>][]) {
      const along = face[0] === 'x' ? d : w, n = face.endsWith('0') ? -1 : 1
      const wall: Wall = { axis: face[0] as 'x' | 'z', at: face === 'x0' ? x0 : face === 'x1' ? x1 : face === 'z0' ? z0 : z1, n }
      const origin = face[0] === 'x' ? z0 : x0
      const put = (u: number, y: number, bw: number, bh: number, t: number, colour: string | Material, out = 0) => onWall(wall, origin + u, y, bw, bh, t, colour, out)
      const clear = (u: number, half: number) => (spec.door === undefined || Math.abs(u - spec.door) > half + 1.6) &&
        (!spec.roller || Math.abs(u - spec.roller[0]) > half + spec.roller[1] / 2 + .6) && !(spec.louvres ?? []).some(l => Math.abs(u - l) < half + 1)
      for (const row of spec.rows ?? []) for (let u = 2; u <= along - 2; u += 3) {
        if (!clear(u, .75)) continue
        const y = base + row
        put(u, y, 1.5, 1.3, .04, pane, -.02)
        for (const dy of [-.68, .68]) put(u, y + dy, 1.64, .07, .08, trim)
        for (const du of [-.78, 0, .78]) put(u + du, y, .07, 1.3, .08, trim)
        put(u, y - .74, 1.8, .06, .22, coping)
      }
      if (spec.door !== undefined) {
        const u = origin + spec.door
        door(wall, u, base + .18, 1.9, 2.3, 2, '#56646a')
        canopy(wall, u, base + 2.85, 2.9, 1.3)
        step(wall, u, base, 2.7, 1.1)
        bulkhead(wall, u + 1.32, base + 2.2)
        sign(wall, u - 1.32, base + 1.65, .36, .26, '#b8322a')
      }
      if (spec.roller) rollerDoor(wall, origin + spec.roller[0], base, spec.roller[1], spec.roller[2])
      for (const l of spec.louvres ?? []) louvre(wall, origin + l, base + 2.2, 1.3, 1.3)
    }
  }

  // ---------- dam ----------
  function damSection(z0: number, z1: number) {
    const s = new Shape()
    s.moveTo(0, FOUNDATION); s.lineTo(faceX(FOUNDATION), FOUNDATION); s.lineTo(10, 88); s.lineTo(10, CREST); s.lineTo(0, CREST); s.closePath()
    const g = new ExtrudeGeometry(s, { depth: z1 - z0, bevelEnabled: false })
    g.translate(0, 0, z0)
    concrete('buildings', g, 6, damCast)
  }
  damSection(DAM_LEFT, SPILL_Z0)
  damSection(SPILL_Z1, DAM_RIGHT)
  // Contraction joints every 15 m and the formwork lifts are drawn by the dam concrete itself.
  // Crest road: upstream parapet, downstream railing, lamps.
  for (const [z0, z1] of [[DAM_LEFT, SPILL_Z0], [SPILL_Z1, DAM_RIGHT]]) {
    shape('buildings', 'box', '#c9c6bb', .3, CREST + .6, (z0 + z1) / 2, .6, 1.2, z1 - z0)
    shape('buildings', 'box', '#5d625f', 5.2, CREST + .03, (z0 + z1) / 2, 7.6, .06, z1 - z0) // asphalt
    shape('equipment', 'box', '#cfa64a', 9.75, CREST + 1.05, (z0 + z1) / 2, .08, .08, z1 - z0)
    shape('equipment', 'box', '#cfa64a', 9.75, CREST + .55, (z0 + z1) / 2, .08, .08, z1 - z0)
    for (let z = z0 + 1; z < z1; z += 2.5) shape('equipment', 'box', '#8d9696', 9.75, CREST + .55, z, .09, 1.1, .09)
    for (let z = z0 + 12; z < z1 - 5; z += 30) streetLight(9.3, CREST, z)
  }
  /** Crest road light: base flange on four bolts, two-stage pole with an inspection door, outreach arm with a
   *  spigot clamp, flat luminaire housing with its lens over the road. */
  function streetLight(x: number, y: number, z: number) {
    const pole = '#7e8888', head = '#4a5052'
    shape('equipment', 'cylinder', '#9aa0a0', x, y + .05, z, .42, .1, .42)
    for (let k = 0; k < 4; k++) shape('equipment', 'cylinder', ink, x + .16 * Math.cos(k * Math.PI / 2 + .78), y + .13, z + .16 * Math.sin(k * Math.PI / 2 + .78), .045, .07, .045)
    shape('equipment', 'cylinder', pole, x, y + 2.6, z, .22, 5, .22)
    shape('equipment', 'cylinder', pole, x, y + 6.55, z, .16, 2.9, .16)
    shape('equipment', 'cylinder', pole, x, y + 5.1, z, .24, .1, .24)
    shape('equipment', 'box', '#7e8888', x - .11, y + .95, z, .02, .4, .1)
    member('equipment', 'cylinder', pole, new Vector3(x, y + 7.7, z), new Vector3(x - 1.1, y + 8.15, z), .07)
    shape('equipment', 'box', head, x - 1.12, y + 8.17, z, .16, .1, .12)
    shape('equipment', 'box', head, x - 1.5, y + 8.2, z, .66, .13, .3, 0, 0, .06)
    shape('equipment', 'box', bulb, x - 1.52, y + 8.125, z, .54, .02, .24, 0, 0, .06)
  }
  // Crest control house at the right abutment (gate and dam instrumentation), its telemetry mast on the roof.
  house({ x0: 12, x1: 22, z0: DAM_RIGHT - 24, z1: DAM_RIGHT - 12, base: CREST, top: CREST + 4, bottom: footing(12, 22, DAM_RIGHT - 24, DAM_RIGHT - 12),
    faces: { x0: { door: 6, rows: [1.7] }, x1: { rows: [1.7] }, z0: { louvres: [5] }, z1: { rows: [1.7] } } })
  radioMast(20, CREST + 4.1, DAM_RIGHT - 15.5, 4.5, false)
  sign({ axis: 'x', at: 12, n: -1 }, DAM_RIGHT - 18, CREST + 3.35, 1.4, .4)

  // ---------- spillway ----------
  // Upstream lip of the overflow block, end walls, piers with round noses, bridge, gates and hoists.
  block('buildings', 0, 3, FOUNDATION, SPILL_CREST - .4, SPILL_Z0 + 3, SPILL_Z1 - 3)
  for (const [z0, z1] of [[SPILL_Z0, SPILL_Z0 + 3], [SPILL_Z1 - 3, SPILL_Z1]]) block('buildings', -10, 30, FOUNDATION, CREST, z0, z1)
  for (const z of PIERS) {
    block('buildings', -7, 30, FOUNDATION, CREST, z - 1.75, z + 1.75)
    const nose = new CylinderGeometry(1.75, 1.75, CREST - FOUNDATION, 24)
    nose.translate(-7, (CREST + FOUNDATION) / 2, z)
    concrete('buildings', nose, 4)
  }
  // Road bridge on the pier tops, clear of the gate leaf as it swings up toward the trunnions.
  block('buildings', -2, 6.5, CREST - 1.2, CREST + .1, SPILL_Z0 + .1, SPILL_Z1 - .1) // deck stands proud of the pier tops and end walls
  shape('buildings', 'box', '#5d625f', 2.25, CREST + .13, (SPILL_Z0 + SPILL_Z1) / 2, 7.6, .06, SPILL_Z1 - SPILL_Z0 - .2)
  for (const x of [-1.8, 6.3]) {
    shape('equipment', 'box', '#cfa64a', x, CREST + 1.05, (SPILL_Z0 + SPILL_Z1) / 2, .08, .08, SPILL_Z1 - SPILL_Z0)
    for (let z = SPILL_Z0 + 1; z < SPILL_Z1; z += 2.5) shape('equipment', 'box', '#8d9696', x, CREST + .55, z, .09, 1.1, .09)
  }
  const steel = new MeshStandardMaterial({ color: '#2f6b86', roughness: .48, metalness: .3, side: DoubleSide })
  const top = -Math.PI + Math.atan2(Math.sqrt(RADIUS ** 2 - (GATE_TOP - TRUNNION[1]) ** 2), GATE_TOP - TRUNNION[1]) // top edge
  const sill = Math.atan2(SILL[0] - TRUNNION[0], TRUNNION[1] - SILL[1])
  const arc = (theta: number): P2 => [TRUNNION[0] + RADIUS * Math.sin(theta), TRUNNION[1] - RADIUS * Math.cos(theta)]
  const hoists: { a: Vector3; b: Vector3 }[] = []
  for (const zc of BAYS) {
    const skin = new CylinderGeometry(RADIUS, RADIUS, 11.8, 28, 1, true, top, sill - top)
    skin.rotateX(Math.PI / 2)
    const gate = new Mesh(skin, steel)
    gate.position.set(TRUNNION[0], TRUNNION[1], zc); gate.castShadow = gate.receiveShadow = true
    frames.equipment.add(gate)
    for (let k = 0; k <= 4; k++) { // horizontal girders behind the skin plate
      const [gx, gy] = arc(top + (sill - top) * (k + .5) / 5.4)
      shape('equipment', 'box', '#295d74', gx + .45, gy, zc, .7, .5, 11.6)
    }
    for (const side of [-1, 1]) {
      // Arms in a plane 1.3 m inside the pier face; trunnion hub anchored in the pier.
      const zs = zc + side * 4.7
      for (const theta of [top + .18, sill - .16]) {
        const [ax, ay] = arc(theta)
        member('equipment', 'box', '#2c6680', new Vector3(TRUNNION[0], TRUNNION[1], zs), new Vector3(ax + .3, ay, zs), .55)
      }
      // Trunnion: hub in its bearing housing, on an anchorage plate bolted to the pier face, four gussets.
      const face = zc + side * 6, [tX, tY] = TRUNNION
      shape('equipment', 'cylinder', '#3f4b4d', tX, tY, zc + side * 5.3, 1.6, 1.4, 1.6, Math.PI / 2)
      shape('equipment', 'box', '#3f4b4d', tX, tY, face - side * .05, 2.6, 2.6, .1)
      shape('equipment', 'box', '#3f4b4d', tX, tY, face - side * .25, 2, 2, .3)
      for (let k = 0; k < 12; k++) {
        const a = k * Math.PI / 6 + .26
        shape('equipment', 'cylinder', ink, tX + 1.15 * Math.cos(a), tY + 1.15 * Math.sin(a), face - side * .13, .07, .06, .07, Math.PI / 2)
      }
      for (const s of [-1, 1]) {
        shape('equipment', 'box', '#3f4b4d', tX, tY + s * 1.05, face - side * .55, .05, .5, .5)
        shape('equipment', 'box', '#3f4b4d', tX + s * 1.05, tY, face - side * .55, .5, .05, .5)
      }
      // Hydraulic hoist: trunnion bracket bolted on the pier top, cylinder outside the arm plane to the top lug.
      const [lx, ly] = arc(top + .05)
      hoists.push({ a: new Vector3(12, CREST + 1.2, zc + side * 6.4), b: new Vector3(lx + .5, ly, zc + side * 5.4) })
    }
  }
  /** Double-acting hoist cylinder: bracket with cheek plates and pin, barrel with head and gland flanges, chromed
   *  rod and rod eye, the rod-end line clipped along the barrel; returns the two port positions. */
  function gateHoist(a: Vector3, b: Vector3, side: number) {
    const pz = a.z + side * .4 // base plate kept wholly on the pier top
    shape('equipment', 'box', '#3f4b4d', a.x, CREST + .04, pz, 1.8, .08, 1.3)
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) for (const k of [0, 1]) shape('equipment', 'cylinder', ink, a.x + sx * (.5 + k * .3), CREST + .11, pz + sz * .52, .06, .06, .06)
    for (const s of [-1, 1]) shape('equipment', 'box', hydraulic, a.x, CREST + .66, a.z + s * .36, 1.1, 1.16, .07)
    shape('equipment', 'cylinder', '#c9cdcd', a.x, a.y, a.z, .18, .8, .18, Math.PI / 2)
    const dir = b.clone().sub(a), len = dir.length(); dir.normalize()
    const up = new Vector3(dir.y, -dir.x, 0); if (up.y < 0) up.negate()
    const at = (s: number, o = 0) => a.clone().addScaledVector(dir, s).addScaledVector(up, o)
    const barrel = len * .6
    member('equipment', 'cylinder', hydraulic, at(0), at(.32), .34)
    member('equipment', 'cylinder', hydraulic, at(.25), at(barrel), .5)
    member('equipment', 'cylinder', hydraulicDark, at(.2), at(.36), .64)
    member('equipment', 'cylinder', hydraulicDark, at(barrel - .1), at(barrel + .12), .62)
    member('equipment', 'cylinder', '#c9cdcd', at(barrel), at(len - .15), .2)
    shape('equipment', 'cylinder', '#3f4b4d', b.x, b.y, b.z, .36, .32, .36, Math.PI / 2)
    member('equipment', 'cylinder', '#c9cdcd', at(1, .34), at(barrel - .12, .34), .05)
    for (let s = 1.6; s < barrel - .4; s += 1.4) member('equipment', 'box', '#c9cdcd', at(s, .22), at(s, .38), .06)
    return [at(.9, .27), at(1, .34)]
  }
  /** Hydraulic power pack on a pier top under a sheet canopy: skid, reservoir with bolted lid and sight glass,
   *  duty and standby motor-pumps, valve manifold with solenoids and gauge, accumulator, local control panel,
   *  pipework along the pier top and flexible hoses to each cylinder it serves. */
  function powerPack(x: number, z: number, served: { a: Vector3; b: Vector3 }[]) {
    const y = CREST
    shape('equipment', 'box', '#4a5052', x, y + .06, z, 3, .12, 1.3)
    shape('equipment', 'box', hydraulic, x - .3, y + .47, z, 1.7, .7, 1.1)
    shape('equipment', 'box', hydraulicDark, x - .3, y + .835, z, 1.76, .03, 1.16)
    for (let k = 0; k < 8; k++) for (const s of [-1, 1]) shape('equipment', 'cylinder', ink, x - 1.1 + k * .23, y + .86, z + s * .55, .04, .03, .04)
    shape('equipment', 'box', '#c9cdcd', x - .9, y + .5, z - .56, .08, .34, .02)
    shape('equipment', 'box', '#cfa64a', x - .9, y + .46, z - .572, .03, .18, .005)
    for (const k of [0, 1]) {
      const mx = x - .85 + k * .6
      shape('equipment', 'cylinder', hydraulicDark, mx, y + .95, z, .3, .2, .3)
      shape('equipment', 'cylinder', hydraulic, mx, y + 1.3, z, .42, .5, .42)
      for (const r of [1.15, 1.3, 1.45]) shape('equipment', 'cylinder', hydraulicDark, mx, y + r, z, .45, .03, .45)
      shape('equipment', 'cylinder', ink, mx, y + 1.6, z, .44, .1, .44)
      shape('equipment', 'box', hydraulic, mx, y + 1.35, z - .27, .16, .16, .1)
    }
    shape('equipment', 'box', '#8d9696', x + .3, y + .98, z, .4, .26, .5)
    for (const s of [-1, 1]) for (const k of [0, 1]) shape('equipment', 'cylinder', ink, x + .2 + k * .2, y + 1.18, z + s * .12, .08, .14, .08)
    shape('equipment', 'cylinder', signWhite, x + .515, y + 1.02, z, .14, .03, .14, 0, 0, Math.PI / 2)
    shape('equipment', 'cylinder', hydraulic, x + 1.05, y + .67, z + .3, .26, 1.1, .26)
    shape('equipment', 'cylinder', ink, x + 1.05, y + 1.25, z + .3, .1, .06, .1)
    enclosure(x + 1.05, y + .15, z - .28, .4, 1, .5, 'x', 1, '#c9cdcd')
    // Sheet canopy on four posts.
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) shape('equipment', 'cylinder', '#8d9696', x + sx * 1.65, y + 1.2, z + sz * .72, .08, 2.4, .08)
    for (const sz of [-1, 1]) shape('equipment', 'box', '#8d9696', x, y + 2.43, z + sz * .72, 3.5, .08, .08)
    shape('equipment', 'box', '#9aa0a0', x, y + 2.5, z, 3.7, .04, 1.8)
    // Pipe pairs from the manifold along the pier top on low supports, hoses up to the cylinder ports.
    for (const h of served) {
      const toward = Math.sign(z - h.a.z), ports = gateHoist(h.a, h.b, toward)
      ports.forEach((port, i) => {
        const pz = h.a.z + toward * (.5 + i * .14), x0 = h.a.x + .95, out = z + Math.max(-.4, Math.min(.4, pz - z))
        member('equipment', 'cylinder', '#c9cdcd', new Vector3(x - 1.15, y + .4, out), new Vector3(x - 1.6, y + .16, pz), .05)
        member('equipment', 'cylinder', '#c9cdcd', new Vector3(x - 1.6, y + .16, pz), new Vector3(x0, y + .16, pz), .05)
        const riser = new Vector3(x0, h.a.y + .4, pz)
        member('equipment', 'cylinder', ink, new Vector3(x0, y + .16, pz), riser, .06)
        member('equipment', 'cylinder', ink, riser, port, .06)
      })
      for (let px = h.a.x + 1.6; px < x - 1.6; px += 1.2) shape('equipment', 'box', '#8d9696', px, y + .06, h.a.z + toward * .57, .1, .12, .36)
    }
  }
  // One power pack on each pier top and end wall serves the hoists anchored on it.
  for (const pz of [(SPILL_Z0 * 2 + 3) / 2, ...PIERS, (SPILL_Z1 * 2 - 3) / 2]) powerPack(18, pz, hoists.filter(h => Math.abs(h.a.z - pz) < 2))
  // Chute: floor, training walls and foundation skirts down to rock, stilling basin at the end.
  addChute(frames.buildings, cast)

  // ---------- intake tower and access bridge ----------
  const [tx, tz] = TOWER
  const towerBase = footing(tx - 7, tx + 7, tz - 6, tz + 6)
  block('buildings', tx - 7, tx + 7, towerBase, CREST + 2.5, tz - 7, tz + 7)
  // Two screened openings facing the reservoir, sill 385 m, top 392 m: 7 m below MOL 395 (Gordon
  // submergence ~6.8 m); 2 × 5.5 × 7 m of rack gives ~1 m/s at 75.5 m³/s.
  for (const dz of [-3.4, 3.4]) {
    shape('buildings', 'box', '#2c3a3d', tx - 7.05, 70.5, tz + dz, .3, 7, 5.5)
    for (let k = -2.6; k <= 2.6; k += .2) shape('equipment', 'box', '#55625f', tx - 7.25, 70.5, tz + dz + k, .12, 7, .07)
  }
  house({ x0: tx - 5, x1: tx + 5, z0: tz - 4.5, z1: tz + 4.5, base: CREST + 2.5, top: CREST + 8.5, bottom: CREST + 2.4, // gate hoist house
    faces: { x0: { rows: [4.2] }, x1: { rows: [4.2] }, z0: { louvres: [3], rows: [4.2] }, z1: { door: 5 } } })
  {
    // Guard railing round the tower top (open to the bridge), and the trashrack monorail out of the reservoir
    // face: I-beam on a wall bracket, end stop, chain hoist on a trolley, hook block.
    const y = CREST + 2.5, e = .15
    railing(new Vector3(tx - 7 + e, y, tz - 7 + e), new Vector3(tx - 7 + e, y, tz + 7 - e))
    railing(new Vector3(tx + 7 - e, y, tz - 7 + e), new Vector3(tx + 7 - e, y, tz + 7 - e))
    railing(new Vector3(tx - 7 + e, y, tz - 7 + e), new Vector3(tx + 7 - e, y, tz - 7 + e))
    for (const [a, b] of [[tx - 7 + e, tx - 2.7], [tx + 2.7, tx + 7 - e]]) railing(new Vector3(a, y, tz + 7 - e), new Vector3(b, y, tz + 7 - e))
    const wall: Wall = { axis: 'x', at: tx - 5, n: -1 }, u = tz, by = CREST + 8.5 - .6, len = 3.2
    onWall(wall, u, by + .18, .2, .03, len, '#3f4b4d')
    onWall(wall, u, by - .18, .2, .03, len, '#3f4b4d')
    onWall(wall, u, by, .02, .33, len, '#3f4b4d')
    onWall(wall, u, by, .5, .6, .03, '#3f4b4d')
    onWall(wall, u, by - .05, .22, .1, .04, safety, len - .04)
    onWall(wall, u, by - .3, .3, .22, .4, safety, 2)
    for (const s of [-1, 1]) wallCylinder(wall, u + s * .14, by - .14, .1, .04, ink, 2.05, true)
    wallCylinder(wall, u + .25, by - .32, .2, .26, '#4a5052', 2.2, false)
    const hook = wallPoint(wall, u, by - 1.9, 2.2)
    shape('equipment', 'cylinder', '#8d9696', hook.x, by - .9, hook.z, .03, 1.7, .03)
    shape('equipment', 'box', safety, hook.x, by - 1.82, hook.z, .14, .22, .1)
    shape('equipment', 'cylinder', ink, hook.x, by - 2.03, hook.z, .05, .2, .05)
  }
  const bridgeEnd = (() => { for (let z = tz + 6; z < tz + 120; z += 2) if (localGround(tx, z) > CREST + 1.5) return z; return tz + 120 })()
  block('buildings', tx - 2.5, tx + 2.5, CREST + 1.5, CREST + 2.45, tz + 7, bridgeEnd)
  for (let z = tz + 6 + 14; z < bridgeEnd - 4; z += 14) {
    const foot = localGround(tx, z) - 1.5
    if (foot < CREST + 1.5) block('buildings', tx - 1.5, tx + 1.5, foot, CREST + 1.5, z - 1, z + 1)
  }
  for (const x of [tx - 2.4, tx + 2.4]) {
    for (const h of [3.5, 3]) shape('equipment', 'box', '#cfa64a', x, CREST + h, (tz + 7 + bridgeEnd) / 2, .07, .07, bridgeEnd - tz - 7)
    for (let z = tz + 7.2; z <= bridgeEnd; z += 2) shape('equipment', 'box', '#8d9696', x, CREST + 2.98, z, .08, 1.06, .08) // posts on the deck
  }

  // ---------- penstock ----------
  const paint = paintedSteel('#61787a', repaint) // the penstock shell: the shared paint layer, 2 m per repeat
  function pipe(a: Vector3, b: Vector3, radius: number) {
    const len = a.distanceTo(b), g = new CylinderGeometry(radius, radius, len, 48, 1, true)
    { const uv = g.getAttribute('uv'); for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * 2 * Math.PI * radius / 2, uv.getY(i) * len / 2) } // metres / 2 m
    const mesh = new Mesh(g, paint)
    mesh.position.copy(a).add(b).multiplyScalar(.5)
    mesh.quaternion.setFromUnitVectors(new Vector3(0, 1, 0), new Vector3().subVectors(b, a).normalize())
    mesh.castShadow = mesh.receiveShadow = true
    frames.equipment.add(mesh)
  }
  const along = new Vector3().subVectors(BEND, PORTAL), runLength = along.length(); along.normalize()
  pipe(PORTAL.clone().addScaledVector(along, -6), BEND, PENSTOCK_RADIUS) // starts inside the tunnel
  const across = new Vector3(along.z, 0, -along.x).normalize()
  for (let d = 9; d < runLength - 7; d += 9) { // stiffener rings and saddles on the exposed run
    const c = PORTAL.clone().addScaledVector(along, d)
    member('equipment', 'cylinder', '#566b6d', c.clone().addScaledVector(along, -.12), c.clone().addScaledVector(along, .12), PENSTOCK_RADIUS * 2 + .3)
    const g = localGround(c.x, c.z), bottom = c.y - PENSTOCK_RADIUS
    if (bottom - g > .2) {
      const saddle = new BoxGeometry(1.6, bottom - g + 1.6, 5.4)
      saddle.translate(0, (bottom + g - 1.6) / 2 + .55, 0)
      saddle.rotateY(Math.atan2(across.x, across.z))
      saddle.translate(c.x, 0, c.z)
      concrete('buildings', saddle, 3)
    }
  }
  // Portal headwall and the anchor block at the bend where the pipe goes underground.
  const portalWall = new BoxGeometry(16, 13, 2.5)
  portalWall.rotateY(Math.atan2(across.x, across.z) + Math.PI / 2)
  portalWall.translate(PORTAL.x - along.x * 1.5, PORTAL.y + 1.5, PORTAL.z - along.z * 1.5)
  concrete('buildings', portalWall, 4)
  block('buildings', BEND.x - 6, BEND.x + 6, YARD - 8, BEND.y + 4.5, BEND.z - 13, BEND.z + 6)

  // ---------- powerhouse ----------
  const { x0, x1, z0, z1 } = HALL
  // Watertight substructure (spiral case, draft tube, turbine and generator floors) up to the yard,
  // above the design-flood tailwater; its river face is the flood wall.
  block('buildings', x0, x1, -12, YARD + .4, z0 - 3, z1)
  // Superstructure as built: board-marked cast walls with pilasters every 6 m, a continuous clerestory
  // window band, louvres and doors at yard level, a standing-seam steel roof with gutters and downpipes.
  const H = 19
  block('buildings', x0, x1, YARD + .4, YARD + H, z0, z1, 4)
  const glazing = new MeshStandardMaterial({ color: '#2a4651', metalness: .55, roughness: .07 })
  const sheet = new MeshStandardMaterial({ color: '#b3bcbf', metalness: .55, roughness: .38 })
  const frameGrey = '#8a9397'
  const pitch = Math.atan(4 / ((z1 - z0) / 2)), slopeLength = (z1 - z0) / 2 / Math.cos(pitch) + 1
  for (const side of [-1, 1]) {
    const zc = (z0 + z1) / 2 + side * (z1 - z0) / 4, ny = Math.cos(pitch), nz = side * Math.sin(pitch)
    shape('buildings', 'box', sheet, (x0 + x1) / 2, YARD + H + 2, zc, x1 - x0 + 1.6, .3, slopeLength, side * pitch)
    for (let x = x0 - .6; x <= x1 + .6; x += .6) // standing seams
      shape('buildings', 'box', sheet, x, YARD + H + 2 + ny * .19, zc + nz * .19, .05, .08, slopeLength, side * pitch)
    const eaveZ = side > 0 ? z1 + .9 : z0 - .9
    shape('buildings', 'box', frameGrey, (x0 + x1) / 2, YARD + H - .05, eaveZ, x1 - x0 + 1.6, .3, .3) // gutter
    for (let x = x0 + 3; x < x1; x += 12) { // downpipes from the gutter to the yard
      shape('buildings', 'cylinder', frameGrey, x, YARD + (H + .4) / 2, side > 0 ? z1 + .25 : z0 - .25, .18, H - .4, .18)
      shape('buildings', 'box', frameGrey, x, YARD + H - .25, (eaveZ + (side > 0 ? z1 + .25 : z0 - .25)) / 2, .18, .18, .8)
    }
  }
  shape('buildings', 'box', '#7f898c', (x0 + x1) / 2, YARD + H + 4.05, (z0 + z1) / 2, x1 - x0 + 1.6, .3, .9) // ridge cap
  for (const x of [x0, x1]) { // gable ends in the same cast concrete
    const g = new Shape(); g.moveTo(z0, YARD + H); g.lineTo(z1, YARD + H); g.lineTo((z0 + z1) / 2, YARD + H + 4); g.closePath()
    const tri = new ExtrudeGeometry(g, { depth: .4, bevelEnabled: false })
    tri.rotateY(-Math.PI / 2); tri.translate(x + .2, 0, 0)
    concrete('buildings', tri, 4)
  }
  for (let x = x0; x <= x1 + .1; x += 6) for (const z of [z0 - .2, z1 + .2]) shape('buildings', 'box', '#bdb9ae', x, YARD + (H + .4) / 2 + .2, z, .7, H - .4, .4) // pilasters
  for (const [z, out] of [[z0, -1], [z1, 1]] as const) {
    const zf = z + out * .06
    shape('buildings', 'box', '#c9c5b9', (x0 + x1) / 2, YARD + 12.55, z + out * .2, x1 - x0, .3, .4) // sill band
    shape('buildings', 'box', '#c9c5b9', (x0 + x1) / 2, YARD + 16.75, z + out * .2, x1 - x0, .3, .4) // head band
    for (let x = x0 + 3; x < x1; x += 6) {
      shape('buildings', 'box', glazing, x, YARD + 14.65, zf, 5.2, 3.9, .08)
      for (let k = -2; k <= 2; k++) shape('buildings', 'box', frameGrey, x + k * 1.3, YARD + 14.65, zf + out * .05, .08, 3.9, .1) // mullions
      shape('buildings', 'box', frameGrey, x, YARD + 15.6, zf + out * .05, 5.2, .07, .1) // transom
      if ((x - x0 - 3) % 12 === 6) louvre({ axis: 'z', at: z, n: out }, x, YARD + 5, 1.8, 1.3) // hall ventilation at yard level
    }
  }
  // Doorsets with canopies and lamps on the river face; the erection bay roller shutter and a personnel door on
  // the east gable.
  const riverFace: Wall = { axis: 'z', at: z0, n: -1 }, gable: Wall = { axis: 'x', at: x1, n: 1 }
  for (const x of [x0 + 9, x0 + 33]) {
    door(riverFace, x, YARD + .4, 1.3, 2.4, 1, '#56646a')
    canopy(riverFace, x, YARD + 3.05, 1.9, .8)
    bulkhead(riverFace, x, YARD + 2.72)
    sign(riverFace, x + 1.25, YARD + 1.9, .34, .24, '#2b4f7a')
  }
  rollerDoor(gable, (z0 + z1) / 2 + 4, YARD, 7.5, 9)
  bulkhead(gable, (z0 + z1) / 2 + 4, YARD + 10.15)
  door(gable, (z0 + z1) / 2 - 6, YARD, 1.2, 2.4, 1, '#56646a')
  canopy(gable, (z0 + z1) / 2 - 6, YARD + 2.75, 1.8, .8)
  bulkhead(gable, (z0 + z1) / 2 - 6 - 1.05, YARD + 2.2)
  sign(gable, (z0 + z1) / 2 + 4, YARD + 11.2, 4.4, 1.1)
  // Ridge ventilators: upstand on the ridge cap, throat with stiffening rings, weather cowl on four stays.
  for (const x of [x0 + 10, x0 + 30]) {
    const y = YARD + H + 4.2, z = (z0 + z1) / 2
    shape('buildings', 'box', '#7f898c', x, y - .1, z, 1.1, .6, 1.1)
    shape('buildings', 'cylinder', '#7f898c', x, y + .7, z, .7, 1, .7)
    for (const r of [.45, .85]) shape('buildings', 'cylinder', '#6d7577', x, y + r, z, .76, .05, .76)
    for (let k = 0; k < 4; k++) shape('buildings', 'box', '#6d7577', x + .3 * Math.cos(k * Math.PI / 2 + .78), y + 1.3, z + .3 * Math.sin(k * Math.PI / 2 + .78), .04, .22, .04)
    shape('buildings', 'cylinder', '#7f898c', x, y + 1.44, z, 1.2, .06, 1.2)
    shape('buildings', 'cylinder', '#7f898c', x, y + 1.52, z, .7, .1, .7)
  }
  // Tailrace side walls (6 m gravity walls) from the powerhouse to the river wall, and the river wall.
  for (const side of [-1, 1]) {
    const xa = UNIT_X + side * TAIL_HALF, xb = UNIT_X + side * (TAIL_HALF + TAIL_WALL)
    block('buildings', Math.min(xa, xb), Math.max(xa, xb), -10, YARD + .55, wallInnerZ(UNIT_X + side * (TAIL_HALF + 3)) - 1, z0 - 3)
  }
  addRiverWall(groups.buildings, cast)
  // Yellow handrail along the river edge of the wall top (posts every 2 m, top and knee rails).
  {
    const rail = '#e3b62e', topY = YARD + .4
    let prev: Vector3 | null = null
    for (let s = WALL_S[0]; s <= WALL_S[1]; s += 2) {
      const p = river.at(s), n = [-p.tz, p.tx]
      const probe = toLocal(p.x + n[0], p.z + n[1])[1] > toLocal(p.x, p.z)[1] ? 1 : -1
      const [lx, lz] = toLocal(p.x + n[0] * (WALL_IN + .3) * probe, p.z + n[1] * (WALL_IN + .3) * probe)
      if (Math.abs(lx - UNIT_X) < TAIL_HALF + 1) { prev = null; continue }
      const post = new Vector3(lx, topY, lz)
      shape('equipment', 'box', rail, lx, topY + .55, lz, .06, 1.1, .06)
      if (prev) for (const h of [.55, 1.08]) member('equipment', 'cylinder', rail, prev.clone().setY(topY + h), post.clone().setY(topY + h), .05)
      prev = post
    }
  }
  // Draft tube outlet block with the stoplog gate deck (above flood tailwater) and its gantry crane.
  block('buildings', UNIT_X - 11, UNIT_X + 11, -10, YARD + .4, TAIL_FACE, z0 - 3)
  shape('buildings', 'box', '#24343a', UNIT_X, -4.5, TAIL_FACE - .05, 13, 6.5, .2) // outlet opening, invert -7.75, under tailwater
  {
    // Deck: chequer-plate covers over the stoplog slot, guard railing on the tailrace edge.
    const D = YARD + .4, yellow = '#cfa64a', dark = '#3f4b4d', zm = (TAIL_FACE + z0 - 3) / 2 + .15
    shape('buildings', 'box', '#4a5052', UNIT_X, D + .02, TAIL_FACE + 1.1, 14.2, .04, .9)
    for (let k = -3; k <= 3; k++) {
      shape('buildings', 'box', ink, UNIT_X + k * 2.03, D + .041, TAIL_FACE + 1.1, .02, .004, .88)
      shape('buildings', 'cylinder', ink, UNIT_X + k * 2.03 + 1, D + .05, TAIL_FACE + 1.1, .08, .02, .08)
    }
    railing(new Vector3(UNIT_X - 10.8, D, TAIL_FACE + .15), new Vector3(UNIT_X + 10.8, D, TAIL_FACE + .15))
    // Stoplog gantry: a double-girder portal travelling along z on two rails across the slot. Each side frame
    // is an end carriage on two wheels (one driven: motor, brake, gearbox) with buffers, two box legs with
    // X-bracing and a head beam; the girders carry the hoist trolley (drum, gearbox, motor, brake) whose ropes
    // drop between them to the stoplog lifting beam. Ladder, walkway and handrail on the east side.
    for (const x of [UNIT_X - 8.5, UNIT_X + 8.5]) {
      const s = Math.sign(x - UNIT_X)
      shape('buildings', 'box', '#4a5052', x, D + .015, zm, .4, .03, 8.3)
      shape('equipment', 'box', '#4a5052', x, D + .1, zm, .07, .14, 8.3)
      for (const z of [zm - 4.12, zm + 4.12]) shape('equipment', 'box', yellow, x, D + .2, z, .3, .34, .12)
      shape('equipment', 'box', yellow, x, D + .625, zm, .5, .55, 7.5)
      for (const z of [zm - 3.05, zm + 3.05]) {
        shape('equipment', 'cylinder', dark, x, D + .47, z, .6, .16, .6, 0, 0, Math.PI / 2)
        for (const k of [-1, 1]) shape('equipment', 'box', dark, x + k * .28, D + .5, z, .06, .26, .3)
      }
      for (const z of [zm - 3.9, zm + 3.9]) {
        shape('equipment', 'cylinder', dark, x, D + .62, z, .22, .28, .22, Math.PI / 2)
        shape('equipment', 'cylinder', ink, x, D + .62, z + Math.sign(z - zm) * .16, .24, .05, .24, Math.PI / 2)
      }
      shape('equipment', 'box', '#2e7394', x + s * .42, D + .55, zm - 3.05, .34, .35, .35)
      shape('equipment', 'cylinder', '#2e7394', x + s * .42, D + .55, zm - 2.6, .28, .55, .28, Math.PI / 2)
      shape('equipment', 'cylinder', ink, x + s * .42, D + .55, zm - 2.28, .3, .06, .3, Math.PI / 2)
      const legs = [zm - 3.35, zm + 3.35], foot = D + .9, head = YARD + 8.9
      for (const z of legs) {
        shape('equipment', 'box', yellow, x, (foot + head) / 2, z, .5, head - foot, .5)
        for (const k of [-1, 1]) shape('equipment', 'box', yellow, x + k * .27, foot + .3, z, .04, .6, .7)
      }
      for (const [za, zb] of [[legs[0], legs[1]], [legs[1], legs[0]]]) member('equipment', 'box', yellow, new Vector3(x, foot + .6, za + Math.sign(zb - za) * .25), new Vector3(x, head - .6, zb - Math.sign(zb - za) * .25), .14)
      for (const z of legs) member('equipment', 'box', yellow, new Vector3(x, head - 1.3, z + Math.sign(zm - z) * .25), new Vector3(x, head, z + Math.sign(zm - z) * 1.4), .14)
      shape('equipment', 'box', yellow, x, head + .3, zm, .7, .6, 7.5)
    }
    const gTop = YARD + 10.4, gz = [zm - .6, zm + .6]
    for (const z of gz) {
      shape('equipment', 'box', yellow, UNIT_X, YARD + 9.95, z, 17.7, .9, .45)
      const outer = z + Math.sign(z - zm) * .235
      for (let x = UNIT_X - 7.5; x <= UNIT_X + 7.5; x += 1.5) shape('equipment', 'box', yellow, x, YARD + 9.95, outer, .05, .86, .03)
      shape('equipment', 'box', '#4a5052', UNIT_X, gTop + .04, z, 17.4, .08, .06)
    }
    sign({ axis: 'z', at: gz[0] - .225, n: -1 }, UNIT_X + .75, YARD + 9.95, 1.2, .5, '#b8322a', 'equipment') // SWL plate between stiffeners
    // Trolley: frame, split deck, wheels, drum on bearings, gearbox, motor with fan cowl, brake disc.
    const tx2 = UNIT_X, ty = gTop + .08
    for (const k of [-1, 1]) {
      shape('equipment', 'box', yellow, tx2 + k * .9, ty + .27, zm, .3, .3, 1.7)
      shape('equipment', 'box', yellow, tx2, ty + .27, zm + k * .75, 2.1, .25, .2)
      shape('equipment', 'box', '#4a5052', tx2, ty + .435, zm + k * .65, 2.1, .03, .5)
      for (const z of gz) shape('equipment', 'cylinder', dark, tx2 + k * .9, ty + .15, z, .3, .1, .3, Math.PI / 2)
    }
    const dy = ty + .45 + .35, dx = tx2 - .25
    shape('equipment', 'cylinder', '#7e8888', dx, dy, zm, .6, 1.1, .6, 0, 0, Math.PI / 2)
    for (let k = -4; k <= 4; k++) shape('equipment', 'cylinder', '#4a5052', dx + k * .12, dy, zm, .62, .02, .62, 0, 0, Math.PI / 2)
    for (const k of [-1, 1]) shape('equipment', 'box', yellow, dx + k * .62, ty + .62, zm, .14, .35, .3)
    shape('equipment', 'box', '#2e7394', tx2 + .62, ty + .75, zm, .4, .6, .5)
    shape('equipment', 'cylinder', '#2e7394', tx2 + .62, ty + .75, zm + .55, .34, .6, .34, Math.PI / 2)
    shape('equipment', 'cylinder', ink, tx2 + .62, ty + .75, zm + .9, .36, .1, .36, Math.PI / 2)
    shape('equipment', 'box', '#2e7394', tx2 + .62, ty + .98, zm + .5, .14, .12, .16)
    shape('equipment', 'cylinder', '#9aa0a0', tx2 + .62, ty + .75, zm - .28, .4, .05, .4, Math.PI / 2)
    for (const k of [-1, 1]) shape('equipment', 'box', '#b8322a', tx2 + .62 + k * .22, ty + .75, zm - .28, .06, .14, .12)
    // Ropes to the lifting beam: sheave block, beam with end guide shoes and two hooks.
    const beamY = YARD + 3.2, sheave = beamY + .55
    for (const k of [-1, 1]) member('equipment', 'cylinder', '#8d9696', new Vector3(dx + k * .2, dy - .3, zm + k * .15), new Vector3(dx + k * .2, sheave + .2, zm + k * .15), .03)
    shape('equipment', 'cylinder', dark, dx, sheave, zm, .5, .32, .5, Math.PI / 2)
    for (const k of [-1, 1]) shape('equipment', 'box', yellow, dx, sheave - .05, zm + k * .19, .6, .6, .04)
    shape('equipment', 'box', yellow, UNIT_X, beamY, zm, 13, .45, .3)
    for (const k of [-1, 1]) {
      shape('equipment', 'box', dark, UNIT_X + k * 6.6, beamY, zm, .2, .6, .5)
      shape('equipment', 'cylinder', '#8d9696', UNIT_X + k * 5, beamY - .4, zm, .08, .4, .08)
      shape('equipment', 'box', '#8d9696', UNIT_X + k * 5, beamY - .63, zm, .16, .08, .08)
    }
    // Control panel on the west leg, ladder up the east leg to a landing and the walkway along the girder.
    enclosure(UNIT_X - 8.5 - .25 - .15, YARD + 2.2, zm - 3.35, .3, .8, .6, 'x', -1, '#c9cdcd')
    const lx2 = UNIT_X + 8.5, lz2 = zm + 3.35 + .25
    for (const k of [-1, 1]) shape('equipment', 'box', galvanised, lx2 + k * .22, (D + .9 + YARD + 10.5) / 2, lz2 + .17, .05, YARD + 10.5 - D - .9, .07)
    for (let y = D + 1.2; y < YARD + 10.4; y += .3) shape('equipment', 'box', galvanised, lx2, y, lz2 + .17, .44, .025, .025)
    for (let y = YARD + 3; y < YARD + 10.4; y += .9) {
      shape('equipment', 'box', galvanised, lx2, y, lz2 + .85, .7, .04, .04)
      for (const k of [-1, 1]) shape('equipment', 'box', galvanised, lx2 + k * .35, y, lz2 + .5, .04, .04, .7)
    }
    const walkY = YARD + 9.52, wz = gz[1] + .225 + .42
    shape('equipment', 'box', '#4a5052', UNIT_X, walkY, wz, 17.4, .04, .8)
    shape('equipment', 'box', '#4a5052', lx2, walkY, (wz + .4 + lz2) / 2, .8, .04, lz2 - wz - .4)
    railing(new Vector3(UNIT_X - 8.7, walkY + .02, wz + .37), new Vector3(UNIT_X + 8.1, walkY + .02, wz + .37))
  }
  // Control and auxiliary building (control room, panels, battery and HVAC rooms), clear of the buried
  // penstock strip (x 104–120) and behind the transformer.
  const cb = { x0: 124, x1: 146, z0: 92, z1: 106 }
  house({ ...cb, base: YARD, top: YARD + 9, floors: 2,
    faces: { z0: { rows: [2.3, 6.8], door: 11 }, x1: { rows: [2.3, 6.8], louvres: [3] }, x0: { rows: [2.3, 6.8] }, z1: { rows: [6.8], roller: [6, 3.2, 3.6], louvres: [12] } } })
  {
    // Name board over the entrance, telemetry mast with a microwave dish, the standby diesel's silencer and
    // exhaust stack beside its roller shutter, a caged roof ladder, and the cable trench from the transformer.
    const front: Wall = { axis: 'z', at: cb.z0, n: -1 }, back: Wall = { axis: 'z', at: cb.z1, n: 1 }, east: Wall = { axis: 'x', at: cb.x1, n: 1 }
    sign(front, cb.x0 + 11, YARD + 4.12, 3, .44)
    radioMast(cb.x1 - 3, YARD + 9.1, cb.z1 - 4.5, 5, true)
    const sy = YARD + 3.9
    wallCylinder(back, 134, sy, .5, 1.6, '#4a5052', .45, false)
    for (const k of [-1, 1]) {
      wallCylinder(back, 134 + k * .8, sy, .56, .06, '#4a5052', .45, false)
      onWall(back, 134 + k * .5, sy - .3, .06, .1, .5, galvanised)
    }
    wallCylinder(back, 133, sy, .15, .45, '#4a5052', 0, true)
    wallCylinder(back, 133.1, sy, .15, .2, '#4a5052', .45, false)
    const stack = wallPoint(back, 134.6, (YARD + 4.1 + YARD + 10.4) / 2, .45)
    shape('buildings', 'cylinder', '#4a5052', stack.x, stack.y, stack.z, .15, 6.3, .15)
    for (const y of [YARD + 6, YARD + 8.2]) onWall(back, 134.6, y, .06, .06, .42, galvanised)
    onWall(back, 134.6, YARD + 10.45, .22, .02, .22, ink, .34, .5)
    const lz = 98.5, ladderTop = YARD + 10.8
    for (const k of [-1, 1]) {
      onWall(east, lz + k * .22, (YARD + ladderTop) / 2, .05, ladderTop - YARD, .07, galvanised, .15)
      for (const y of [YARD + 1, YARD + 4, YARD + 7, YARD + 9.5]) onWall(east, lz + k * .22, y, .04, .04, .15, galvanised)
      onWall(east, lz + k * .2, (YARD + 2.5 + ladderTop) / 2, .04, ladderTop - YARD - 2.5, .04, galvanised, .88)
    }
    for (let y = YARD + .3; y < ladderTop; y += .3) onWall(east, lz, y, .44, .025, .025, galvanised, .17)
    for (let y = YARD + 2.5; y < ladderTop; y += .9) {
      onWall(east, lz, y, .74, .04, .04, galvanised, .88)
      for (const k of [-1, 1]) onWall(east, lz + k * .35, y, .04, .04, .75, galvanised, .15)
    }
    for (let x = 125.3; x < 133.4; x += .62) shape('buildings', 'box', '#a9aba5', x, YARD + .03, 91, .6, .06, 1.1)
    for (const k of [-1, 1]) shape('buildings', 'box', '#999d97', 129.3, YARD + .04, 91 + k * .6, 8.4, .08, .1)
  }
  // Main transformer (75 MVA ONAF on rails in its oil pit between fire walls, IPB from the hall) and the
  // 154 kV air-insulated switchyard: single tubular busbar, transformer bay and line bay with breaker,
  // disconnectors, CTs, CVT and arresters (see switchyard.ts).
  const yard = buildSwitchyard(repaint)
  frames.equipment.add(yard.group)
  const galv = '#9ea7a6', wire = '#9ba3a2'
  // Outgoing 154 kV line: suspension towers turned across the line, phases 5.5 m either side at +22 and
  // one at +27; the line leaves the scene beyond the last tower.
  const route: Vector3[][] = [yard.lineAttach]
  LINE_TOWERS.forEach(([x, z], i) => {
    const next = LINE_TOWERS[Math.min(i + 1, LINE_TOWERS.length - 1)], prev = i === 0 ? [228, 98] : LINE_TOWERS[i - 1]
    const heading = Math.atan2(next[1] - prev[1], next[0] - prev[0])
    const u = new Vector3(Math.cos(heading), 0, Math.sin(heading)), p = new Vector3(-u.z, 0, u.x)
    const tg = localGround(x, z), c = new Vector3(x, tg, z)
    const at = (a: number, b: number, y: number) => c.clone().addScaledVector(u, a).addScaledVector(p, b).setY(tg + y)
    for (const a of [-2.5, 2.5]) for (const b of [-2.5, 2.5]) member('equipment', 'box', galv, at(a, b, -.5), at(a * .25, b * .25, 30), .3)
    for (let y = 4; y < 30; y += 4) {
      const w = 2.5 - y * .0625
      for (const s of [-1, 1]) {
        member('equipment', 'box', galv, at(s * w, -w, y), at(s * w, w, y), .12)
        member('equipment', 'box', galv, at(-w, s * w, y), at(w, s * w, y), .12)
      }
    }
    // Concrete chimney foundations at the legs.
    for (const a of [-2.5, 2.5]) for (const b of [-2.5, 2.5]) { const f = at(a * 1.01, b * 1.01, -.25); shape('equipment', 'cylinder', '#a9aba5', f.x, f.y, f.z, .9, 1.5, .9) }
    // Lattice crossarms: two lower chords from the body corners and an upper tie from the face above meet at
    // the tip, with verticals, diagonals and lower cross ties between them.
    for (const y of [22, 27]) {
      const lo = 2.5 - y * .0625, hy = y + 2.2, hi = 2.5 - hy * .0625
      for (const s of [-1, 1]) {
        const tip = at(0, s * 6.2, y)
        member('equipment', 'box', galv, at(-lo, s * lo, y), at(lo, s * lo, y), .12)
        member('equipment', 'box', galv, at(-hi, s * hi, hy), at(hi, s * hi, hy), .1)
        for (const a of [-1, 1]) member('equipment', 'box', galv, at(a * lo, s * lo, y), tip, .14)
        member('equipment', 'box', galv, at(0, s * hi, hy), tip, .12)
        let prevTop = at(0, s * hi, hy)
        for (const f of [.33, .66]) {
          const b = s * (lo + (6.2 - lo) * f), half = lo * (1 - f), top2 = at(0, s * (hi + (6.2 - hi) * f), hy - 2.2 * f)
          member('equipment', 'box', galv, at(-half, b, y), at(half, b, y), .08)
          member('equipment', 'box', galv, at(0, b, y), top2, .08)
          member('equipment', 'box', galv, at(0, b, y), prevTop, .07)
          prevTop = top2
        }
      }
    }
    // Suspension strings: shackle and yoke, eight cap-and-pin glass discs, suspension clamp on the conductor.
    const phases = [at(0, -5.5, 22), at(0, 5.5, 22), at(0, 4, 27)]
    for (const t of phases) {
      member('equipment', 'cylinder', galv, t, t.clone().setY(t.y - .22), .05)
      shape('equipment', 'box', galv, t.x, t.y - .24, t.z, .2, .04, .08)
      member('equipment', 'cylinder', '#8d9696', t.clone().setY(t.y - .24), t.clone().setY(t.y - 1.36), .035)
      for (let k = 0; k < 8; k++) shape('equipment', 'cylinder', '#58776f', t.x, t.y - .33 - k * .135, t.z, .27, .05, .27)
      shape('equipment', 'box', galv, t.x, t.y - 1.43, t.z, .12, .14, .25)
    }
    route.push([at(0, -5.5, 20.5), at(0, 5.5, 20.5), at(0, 4, 25.5)])
  })
  for (let i = 1; i < route.length; i++) for (let k = 0; k < 3; k++) member('equipment', 'cylinder', wire, route[i - 1][k], route[i][k], .06)

  // ---------- environmental flow outlet at the dam toe ----------
  const toe = faceX(4)
  house({ x0: toe - 2, x1: toe + 9, z0: -34, z1: -22, base: ENV_PAD.level, top: 9.5, bottom: footing(toe - 2, toe + 9, -34, -22),
    faces: { x1: { door: 4, rows: [3.6] }, z0: { louvres: [3, 8] }, z1: { rows: [3.6] } } })
  {
    // The compensation flow leaves the valve house through the river-side wall: wall flange, Ø600 pipe on
    // concrete saddles, electromagnetic flow meter with its converter, motorised gate valve (bonnet, actuator,
    // handwheel), then into an outlet headwall at the pad edge.
    const wall: Wall = { axis: 'z', at: -22, n: 1 }, u = toe + 4.5, y = ENV_PAD.level + 1.2, steelPaint = '#2e7394'
    const run: [number, number, number, string][] = [[0, .1, .9, steelPaint], [.1, .9, .6, steelPaint], [1, .08, .9, steelPaint], [1.08, .5, .78, '#4a5052'],
      [1.58, .08, .9, steelPaint], [1.66, .5, .6, steelPaint], [2.16, .08, .9, steelPaint], [2.24, .45, .76, '#2e7394'], [2.69, .08, .9, steelPaint], [2.77, 1.2, .6, steelPaint]]
    for (const [out, len, d, c] of run) wallCylinder(wall, u, y, d, len, c, out, true)
    for (let k = 0; k < 8; k++) for (const out of [1.04, 1.62, 2.2, 2.73]) {
      const a = k * Math.PI / 4 + .39, p = wallPoint(wall, u + .38 * Math.cos(a), y + .38 * Math.sin(a), out)
      shape('buildings', 'cylinder', ink, p.x, p.y, p.z, .04, .1, .04, Math.PI / 2)
    }
    const meter = wallPoint(wall, u, y + .52, 1.33)
    shape('buildings', 'box', '#c9cdcd', meter.x, meter.y, meter.z, .26, .16, .2)
    shape('buildings', 'cylinder', ink, meter.x, meter.y + .1, meter.z, .14, .04, .14)
    const valve = wallPoint(wall, u, y, 2.465)
    shape('buildings', 'cylinder', '#2e7394', valve.x, y + .65, valve.z, .34, .55, .34)
    shape('buildings', 'cylinder', '#2e7394', valve.x, y + .95, valve.z, .46, .06, .46)
    shape('buildings', 'box', '#2e7394', valve.x, y + 1.2, valve.z, .42, .44, .36)
    shape('buildings', 'cylinder', '#2e7394', valve.x + .36, y + 1.2, valve.z, .22, .3, .22, 0, 0, Math.PI / 2)
    shape('buildings', 'cylinder', '#b8322a', valve.x - .24, y + 1.2, valve.z, .46, .03, .46, 0, 0, Math.PI / 2)
    shape('buildings', 'cylinder', '#b8322a', valve.x - .23, y + 1.2, valve.z, .06, .06, .06, 0, 0, Math.PI / 2)
    for (const out of [.6, 3.3]) {
      const s = wallPoint(wall, u, (ENV_PAD.level - .1 + y - .3) / 2, out)
      shape('buildings', 'box', '#a9aba5', s.x, s.y, s.z, .9, y - .3 - ENV_PAD.level + .1, .4)
    }
    const head = wallPoint(wall, u, ENV_PAD.level + .9, 4.35)
    shape('buildings', 'box', '#a9aba5', head.x, head.y, head.z, 3, 3.6, .9)
    shape('buildings', 'box', coping, head.x, head.y + 1.83, head.z, 3.1, .06, 1)
    sign(wall, u, y + 2.25, .9, .4, '#2b4f7a')
  }

  // ---------- roads (asphalt over the benched ground) ----------
  for (const road of [accessRoad, ...crestRoads]) {
    const positions: number[] = [], indices: number[] = []
    for (let s = 0, k = 0; s <= road.length; s += 4, k++) {
      const p = road.at(s), y = roadLevel(road, s) + .12
      for (const side of [-1, 1]) {
        const lx = p.x - p.tz * 3.6 * side, lz = p.z + p.tx * 3.6 * side
        positions.push(lx, Math.max(y, localGround(lx, lz) + .08), lz)
      }
      if (s > 0) { const a = (k - 1) * 2; indices.push(a, a + 2, a + 1, a + 1, a + 2, a + 3) }
    }
    const g = new BufferGeometry()
    g.setAttribute('position', new Float32BufferAttribute(positions, 3)); g.setIndex(indices); g.computeVertexNormals()
    const asphalt = new Mesh(g, new MeshLambertMaterial({ color: '#5f625d', side: DoubleSide }))
    asphalt.receiveShadow = true; frames.boundary.add(asphalt)
  }

  for (const batch of batches.values()) {
    const mesh = new InstancedMesh(batch.geometry, batch.material, batch.matrices.length)
    mesh.castShadow = mesh.receiveShadow = true
    batch.matrices.forEach((m, i) => { mesh.setMatrixAt(i, m) })
    frames[batch.layer].add(mesh)
  }
  return root
}

function addChute(group: Group, material: Material) {
  // A closed concrete section swept along the chute: walls, floor slab and a foundation that follows the
  // ground under the whole width, so no part of the chute or its bucket is left hanging over the valley.
  const positions: number[] = []
  const rows: Vector3[][] = []
  const THICK = 1, BOTTOM = 6 // ~5 m flow depth at the design flood plus bulking and freeboard
  for (let s = 0; s <= chute.length + .01; s += 2.5) {
    const p = chute.at(s), y = chuteFloor(s), hw = chuteWidth(s) / 2
    const nx = -p.tz, nz = p.tx // to the chute's left looking downstream
    const point = (o: number, h: number) => new Vector3(p.x + nx * o, h, p.z + nz * o)
    const foot = (o: number) => Math.min(localGround(p.x + nx * o, p.z + nz * o) - 1.2, y - 1.5)
    const row = [
      point(hw + THICK, foot(hw + THICK)), point(hw + THICK, chuteWallTop(s)), point(hw, chuteWallTop(s)), point(hw, y),
      point(-hw, y), point(-hw, chuteWallTop(s)), point(-hw - THICK, chuteWallTop(s)), point(-hw - THICK, foot(-hw - THICK)),
    ]
    for (let k = 1; k < BOTTOM; k++) { const o = -hw - THICK + (2 * (hw + THICK)) * k / BOTTOM; row.push(point(o, foot(o))) }
    rows.push(row)
  }
  const width = rows[0].length
  const quad = (a: Vector3, b: Vector3, c: Vector3, d: Vector3) => { for (const v of [a, b, c, c, b, d]) positions.push(v.x, v.y, v.z) }
  for (let i = 1; i < rows.length; i++) for (let j = 0; j < width; j++) {
    const k = (j + 1) % width
    quad(rows[i - 1][j], rows[i][j], rows[i - 1][k], rows[i][k])
  }
  // Maintenance road on the backfill behind the basin walls, level with the berm: it also covers the ground cells
  // that drop into the slab excavation, so the backfill meets the wall on a straight line.
  const ROAD = 4
  for (const side of [1, -1]) {
    let prev: Vector3[] | undefined
    for (let s = TOE_S; s <= chute.length + .01; s += 1) {
      const p = chute.at(s), hw = chuteWidth(s) / 2, nx = -p.tz * side, nz = p.tx * side, berm = chuteWallTop(s) - .6
      const at = (o: number) => new Vector3(p.x + nx * o, berm + .05, p.z + nz * o)
      const held = localGround(p.x + nx * (hw + THICK + ROAD + 1), p.z + nz * (hw + THICK + ROAD + 1)) > berm - .05
      const row = held ? [at(hw + THICK), at(hw + THICK + ROAD)] : undefined
      if (prev && row) side > 0 ? quad(prev[1], row[1], prev[0], row[0]) : quad(prev[0], row[0], prev[1], row[1]) // faces up
      prev = row
    }
  }
  // End face of the walls and apron at the outlet (a simple polygon in the section plane); the channel stays open.
  const last = rows[rows.length - 1], p = chute.at(chute.length), nx = -p.tz, nz = p.tx
  const flat = last.map(v => new Vector2((v.x - p.x) * nx + (v.z - p.z) * nz, v.y))
  for (const [a, b, c] of ShapeUtils.triangulateShape(flat, [])) for (const v of [last[a], last[c], last[b]]) positions.push(v.x, v.y, v.z)
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new Float32BufferAttribute(positions, 3))
  geometry.setAttribute('uv', new Float32BufferAttribute(new Float32Array(positions.length / 3 * 2), 2))
  geometry.computeVertexNormals()
  const mesh = new Mesh(projectSurface(geometry, 5), material)
  mesh.castShadow = mesh.receiveShadow = true
  group.add(mesh)
}

function addRiverWall(group: Group, material: Material) {
  // Swept section along the right bank between the dam and the switchyard, open at the tailrace.
  const top = YARD + .4, bottom = -4
  const segments: Vector3[][][] = [[]]
  for (let s = WALL_S[0]; s <= WALL_S[1]; s += 2) {
    const p = river.at(s), n = [-p.tz, p.tx]
    const probe = toLocal(p.x + n[0], p.z + n[1])[1] > toLocal(p.x, p.z)[1] ? 1 : -1 // toward the right bank
    const at = (o: number, y: number) => new Vector3(p.x + n[0] * o * probe, y, p.z + n[1] * o * probe)
    const [lx] = toLocal(p.x + n[0] * WALL_IN * probe, p.z + n[1] * WALL_IN * probe)
    if (Math.abs(lx - UNIT_X) < TAIL_HALF + TAIL_WALL - 2.2) { if (segments[segments.length - 1].length) segments.push([]); continue } // ends inside the tailrace walls
    segments[segments.length - 1].push([at(WALL_IN, bottom), at(WALL_IN, top), at(WALL_OUT, top), at(WALL_OUT, bottom)])
  }
  const positions: number[] = [], indices: number[] = []
  for (const rows of segments.filter(r => r.length > 1)) {
    const start = positions.length / 3
    rows.forEach((row, i) => {
      for (const v of row) positions.push(v.x, v.y, v.z)
      if (i > 0) for (let j = 0; j < 3; j++) { const a = start + (i - 1) * 4 + j, b = a + 4; indices.push(a, a + 1, b, a + 1, b + 1, b) } // faces out of the wall
    })
    const last = start + (rows.length - 1) * 4
    indices.push(start, start + 3, start + 1, start + 1, start + 3, start + 2, last, last + 1, last + 3, last + 1, last + 2, last + 3) // end faces
  }
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new Float32BufferAttribute(positions, 3))
  geometry.setAttribute('uv', new Float32BufferAttribute(new Float32Array(positions.length / 3 * 2), 2))
  geometry.setIndex(indices)
  const flat = geometry.toNonIndexed(); flat.computeVertexNormals()
  const mesh = new Mesh(projectSurface(flat, 5), material)
  mesh.castShadow = mesh.receiveShadow = true
  group.add(mesh)
}

function addReservoir(group: Group, time: WaterTime) {
  // Horizontal sheet upstream of the dam face; terrain above the waterline hides the rest.
  const positions: number[] = [], uv: number[] = [], tint: number[] = [], indices: number[] = [], flow: number[] = [], foam: number[] = []
  // Surface drift toward the dam (local +x), quickening near the intake and the gates.
  const drift = (lx: number) => { const v = .04 + .22 * Math.exp(lx / 70); return [T[0] * v, T[1] * v] }
  const cols = 60, rows = 70, X0 = -2400, Z0 = -1700, Z1 = 1700
  for (let i = 0; i <= rows; i++) for (let j = 0; j <= cols; j++) {
    const lx = X0 * (1 - j / cols) + .2 * (j / cols), lz = Z0 + (Z1 - Z0) * i / rows
    const [x, z] = toWorld(lx, lz)
    positions.push(x, LEVEL, z); uv.push(j / cols, i / rows); tint.push(1, 1, 1, edgeFade(bounds, x, z)); flow.push(...drift(lx)); foam.push(0)
    if (i < rows && j < cols) { const a = i * (cols + 1) + j; indices.push(a, a + cols + 1, a + 1, a + 1, a + cols + 1, a + cols + 2) }
  }
  // Water in the spillway bays up to the closed gate skin plates (x 6.4 at the drawn level).
  for (const zc of BAYS) {
    const a = positions.length / 3
    for (const [lx, lz] of [[0, zc - 6], [6.4, zc - 6], [0, zc + 6], [6.4, zc + 6]] as P2[]) {
      const [x, z] = toWorld(lx, lz)
      positions.push(x, LEVEL, z); uv.push(.5, .5); tint.push(1, 1, 1, 1); flow.push(...drift(lx)); foam.push(0)
    }
    indices.push(a, a + 2, a + 1, a + 1, a + 2, a + 3)
  }
  const g = new BufferGeometry()
  g.setAttribute('position', new Float32BufferAttribute(positions, 3)); g.setAttribute('uv', new Float32BufferAttribute(uv, 2))
  g.setAttribute('color', new Float32BufferAttribute(tint, 4)); g.setIndex(indices); g.computeVertexNormals()
  g.setAttribute('flow', new Float32BufferAttribute(flow, 2)); g.setAttribute('foam', new Float32BufferAttribute(foam, 1))
  const mesh = new Mesh(g, flowingWater('reservoir', time))
  mesh.name = 'water-reservoir'; mesh.receiveShadow = true; mesh.renderOrder = 2
  group.add(mesh)
}

function addRiver(group: Group, time: WaterTime) {
  // The tailrace joins the Kelkit below the powerhouse; the ribbon follows the river centreline downstream.
  const positions: number[] = [], uv: number[] = [], tint: number[] = [], indices: number[] = [], flow: number[] = [], foam: number[] = []
  const across = 10, step = 6
  const pool = river.nearest(...toWorld((POOL.x0 + POOL.x1) / 2, (POOL.z0 + POOL.z1) / 2))
  const outlet = chute.at(chute.length), [jx, jz] = toWorld(outlet.x, outlet.z)
  let rows = 0
  for (let s = 0; s <= river.length; s += step, rows++) {
    const p = river.at(s), y = riverLevel(s), widen = 1 + 1.75 * Math.exp(-(((s - pool.along) / 32) ** 2))
    for (let j = 0; j <= across; j++) {
      const u = j / across, off = (u * 2 - 1) * (RIVER_HALF + 3) * (u < .5 ? widen : 1) // left bank opens at the basin outlet
      const x = p.x - p.tz * off, z = p.z + p.tx * off
      positions.push(x, y, z); uv.push(u, s / 60); tint.push(1, 1, 1, edgeFade(bounds, x, z))
      // Downstream along the centreline, slower toward the banks where the bed roughness breaks the surface.
      const bank = Math.abs(u * 2 - 1), v = 1.25 * (1 - .55 * bank * bank)
      flow.push(p.tx * v, p.tz * v); foam.push(.16 + .42 * Math.max(0, bank - .55) / .45 + .3 * Math.exp(-Math.hypot(x - jx, z - jz) / 14))
    }
  }
  for (let i = 0; i < rows - 1; i++) for (let j = 0; j < across; j++) {
    const a = i * (across + 1) + j; indices.push(a, a + across + 1, a + 1, a + 1, a + across + 1, a + across + 2)
  }
  // Tailrace from the draft tube outlet to the river, at the same tailwater.
  const start = positions.length / 3, tl = TAIL_FACE + 12
  for (let i = 0; i <= 6; i++) for (let j = 0; j <= 4; j++) {
    const lz = TAIL_FACE - .1 - tl * i / 6, lx = UNIT_X + (j / 4 * 2 - 1) * (TAIL_HALF + 3)
    const [x, z] = toWorld(lx, lz)
    positions.push(x, riverLevel(0) + .02, z); uv.push(j / 4, i / 6); tint.push(1, 1, 1, 1)
    // Out of the draft tube toward the river (local -z), boiling at the outlet and calming over its length.
    flow.push(-N[0] * 1.6, -N[1] * 1.6); foam.push(.25 + .6 * (1 - i / 6) ** 2)
    if (i < 6 && j < 4) { const a = start + i * 5 + j; indices.push(a, a + 5, a + 1, a + 1, a + 5, a + 6) }
  }
  // Stilling basin: tailwater stands in it from where the floor drops below it; the jump boils at the toe and
  // calms toward the end sill, where the water leaves over the apron into the river.
  const wl = riverLevel(pool.along) + .05, first = (() => { for (let q = BASIN_S - TOE_CURVE; q < chute.length; q += .5) if (chuteFloor(q) < wl - .3) return q; return chute.length })()
  const basin = positions.length / 3, slices = Math.ceil((chute.length - first) / 3)
  for (let i = 0; i <= slices; i++) {
    const q = first + (chute.length - first) * i / slices, c = chute.at(q), hw = chuteWidth(q) / 2 - .05
    const [fx, fz] = [T[0] * c.tx + N[0] * c.tz, T[1] * c.tx + N[1] * c.tz]
    for (let j = 0; j <= 4; j++) {
      const o = (j / 2 - 1) * hw, [x, z] = toWorld(c.x - c.tz * o, c.z + c.tx * o)
      positions.push(x, wl, z); uv.push(j / 4, q / 30); tint.push(1, 1, 1, 1)
      const calm = (q - first) / (chute.length - first)
      flow.push(fx * (1.8 - 1.2 * calm), fz * (1.8 - 1.2 * calm)); foam.push(.25 + .75 * Math.exp(-calm * 4))
      if (i < slices && j < 4) { const a = basin + i * 5 + j; indices.push(a, a + 5, a + 1, a + 1, a + 5, a + 6) }
    }
  }
  const g = new BufferGeometry()
  g.setAttribute('position', new Float32BufferAttribute(positions, 3)); g.setAttribute('uv', new Float32BufferAttribute(uv, 2))
  g.setAttribute('color', new Float32BufferAttribute(tint, 4)); g.setIndex(indices); g.computeVertexNormals()
  g.setAttribute('flow', new Float32BufferAttribute(flow, 2)); g.setAttribute('foam', new Float32BufferAttribute(foam, 1))
  const mesh = new Mesh(g, flowingWater('river', time))
  mesh.name = 'water-river'; mesh.receiveShadow = true; mesh.renderOrder = 2
  group.add(mesh)
}
