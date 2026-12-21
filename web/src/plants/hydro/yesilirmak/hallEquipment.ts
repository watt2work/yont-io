import {
  Box3, BoxGeometry, BufferAttribute, Color, CylinderGeometry, Group, LatheGeometry, Mesh, MeshBasicMaterial, MeshStandardMaterial,
  Quaternion, SphereGeometry, TorusGeometry, Vector2, Vector3,
  type BufferGeometry,
} from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { paintedSteel } from '../civilMaterials'
import { projectSurface } from '../surfaceProjection'
import { BAY, DECK, FLOOR } from './hall'

/**
 * Station equipment of the Yeşilırmak machine hall, ported from the machine hall of the first plant model
 * (yont-io plants/hes/hall.py: governor, auxiliaries, boards, furnishings, details) at its detail
 * level and re-arranged for this hall, in the dam frame of hall.ts (x toward the erection bay, z across
 * toward the upstream wall, y up; metres):
 * - upstream wall strip: governor station by the unit, the unit boards, and the excitation cubicles beside
 *   the bus riser;
 * - river wall strip: cooling-water skid with its headers, bearing-oil unit, compressed-air station;
 * - open floor: the spare runner on its stand;
 * - erection bay (yard level): workbench, tool cabinet, generator CO2 bottles, spare-parts racks;
 * - walls: cable tray, ventilation duct, lights, fire equipment, signs, junction boxes, clock.
 * Sized for the plant: one 60 MW Francis unit, ~90 m head, 250 rpm, 10.5 kV (DN250 cooling-water headers,
 * ~45 kW cooling pumps, three governor accumulators, 1 m³ air receivers for brakes and seals, 3.1 m runner).
 * Each item is one group of a few meshes: its geometry is merged per material, and small coloured details
 * (signs, dials, LEDs) share two vertex-coloured materials, so an item costs a handful of draw calls.
 * Every mesh carries `userData.equipment` with its item id for picking.
 */
export type EquipmentItem = { id: string; name: string; info: string; group: Group; at: [number, number, number] }
/** Walk-blocking footprint of a floor-standing item. */
export type Box = { x0: number; x1: number; y0: number; y1: number; z0: number; z1: number }

/**
 * The equipment materials, all made here (the one place a shared surface set can replace them). Surfaces
 * carry a texture tile (m) for `projectSurface`; `marking` (signs, dials, labels), `lamp` (lit LEDs,
 * screens, diffusers) and `stain` take their colours from the vertices, so small coloured details do not
 * each cost a draw call.
 */
function materials(repaint: () => void) {
  // Painted surfaces share the plant's paint layer (the generator housing's and the penstock's): a fine
  // orange-peel relief, wear and grime, so cabinets and skids read as painted steel, not flat colour.
  const paint = (color: string, roughness = .55, metalness = .35) => paintedSteel(color, repaint, { roughness: roughness * 2.7, metalness, relief: .45 })
  return {
    paintBlue: paint('#5b6d79'), // hall.ts blue: governor oil unit, oil tanks, receivers
    paintMotor: paint('#33546f', .5, .3), // motors and pump sets
    paintGreen: paint('#4f7a5a', .55, .3), // hall.ts green: cooling water (DIN 2403)
    paintBrown: paint('#6b3e1a', .55, .3), // oil lines (DIN 2403)
    paintGrey: paint('#8a9397', .45, .4), // hall.ts grey: compressed air (DIN 2403)
    paintRed: paint('#a3302a', .5, .2), // fire equipment, CO2, tool cabinet
    paintYellow: paint('#d1a431', .5, .25), // hall.ts yellow: guards, floor lines, safety rails
    cabinet: paint('#c9ccc6', .45, .25), // RAL 7035 boards
    excitation: paint('#b7bcb4', .5, .25),
    skid: paint('#3a3d3f', .6, .3),
    steel: paint('#5d6a70', .5, .45), // hall.ts steel: frames, stands, posts
    dark: paint('#2c3438', .6, .2),
    stainless: paint('#b9bcbd', .3, .85),
    galvanised: paint('#a3a9a6', .4, .7),
    bronze: paint('#a07d45', .35, .8),
    timber: paint('#9a7648', .85, 0),
    cork: paint('#8c6a46', .9, 0),
    carton: paint('#a98557', .9, 0),
    rack: paint('#c8622c', .5, .3), // pallet rack uprights and beams
    drum: paint('#244a7a', .45, .4),
    glass: new MeshStandardMaterial({ color: '#9fb6bd', roughness: .08, metalness: .2 }),
    marking: new MeshStandardMaterial({ vertexColors: true, roughness: .5, metalness: .05 }),
    lamp: new MeshBasicMaterial({ vertexColors: true }),
    stain: new MeshStandardMaterial({
      vertexColors: true, roughness: .25, metalness: 0, transparent: true, opacity: .45, depthWrite: false,
      polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    }),
  }
}
type Key = keyof ReturnType<typeof materials>
const coloured = new Set<Key>(['marking', 'lamp', 'stain'])
const TILE: Partial<Record<Key, number>> = { timber: .6, cork: .5, carton: .6, galvanised: .8, glass: 1, cabinet: 2, excitation: 2, paintBlue: 2, paintMotor: 2, paintGreen: 2, paintBrown: 2, paintGrey: 2, paintRed: 2, paintYellow: 2, skid: 2, steel: 2, dark: 2, rack: 2, drum: 2 }
type Tone = { key: Key; color: Color }
const tone = (key: Key, hex = '#ffffff'): Tone => ({ key, color: new Color(hex) })

const GOV = tone('paintBlue'), MOTOR = tone('paintMotor'), SKID = tone('skid'), CAB = tone('cabinet'), EXC = tone('excitation')
const DARK = tone('dark'), STEEL = tone('steel'), WATER = tone('paintGreen'), OIL = tone('paintBrown'), AIR = tone('paintGrey')
const RED = tone('paintRed'), YELLOW = tone('paintYellow'), CORK = tone('cork'), TIMBER = tone('timber'), CARTON = tone('carton')
const RACK = tone('rack'), DRUM = tone('drum'), GLASS = tone('glass')
const STAINLESS = tone('stainless'), GALV = tone('galvanised'), BRONZE = tone('bronze')
const WHITE = tone('marking', '#eeede6'), BLACK = tone('marking', '#18191a'), BLUE = tone('marking', '#1f5aa6')
const GREEN = tone('marking', '#1f8a4c'), SIGN = tone('marking', '#e2b22a'), OILGLASS = tone('marking', '#c98a2a'), OFF = tone('marking', '#3a3d3e')
const SCREEN = tone('lamp', '#4a9fd6'), LED_G = tone('lamp', '#3be070'), LED_R = tone('lamp', '#ff4433'), LED_A = tone('lamp', '#ffb02e')
const LAMP = tone('lamp', '#fff3d6'), EXIT = tone('lamp', '#1fc35a'), GLOW_W = tone('lamp', '#f4f6f2')
const STAIN = tone('stain', '#2b2620')

const X = new Vector3(1, 0, 0), Y = new Vector3(0, 1, 0), Z = new Vector3(0, 0, 1)
const v = (x: number, y: number, z: number) => new Vector3(x, y, z)
const off = (p: Vector3, d: Vector3, s: number) => p.clone().addScaledVector(d, s)
const turn = new Quaternion()

/** Two unit vectors square to `d` (the first horizontal when it can be). */
function across(d: Vector3): [Vector3, Vector3] {
  const e1 = (Math.abs(d.y) < .9 ? d.clone().cross(Y) : d.clone().cross(X)).normalize()
  return [e1, d.clone().cross(e1)]
}

/** `only`: build just these items (the station auxiliaries away from the hall need 9 of them). */
export function hallEquipment(repaint: () => void, only?: ReadonlySet<string>) {
  const F = FLOOR, D = DECK
  const root = new Group(); root.name = 'hall equipment'
  const items: EquipmentItem[] = [], colliders: Box[] = []
  const mat = materials(repaint)

  // ---------- geometry kit: everything lands in the batch of the item being built ----------
  let batch = new Map<Key, BufferGeometry[]>()
  function add(t: Tone, g: BufferGeometry) {
    const geometry = g.index ? g.toNonIndexed() : g
    if (coloured.has(t.key)) {
      const n = geometry.getAttribute('position').count, colour = new Float32Array(n * 3)
      for (let i = 0; i < n; i++) { colour[3 * i] = t.color.r; colour[3 * i + 1] = t.color.g; colour[3 * i + 2] = t.color.b }
      geometry.setAttribute('color', new BufferAttribute(colour, 3))
    } else projectSurface(geometry, TILE[t.key] ?? 1.2)
    const list = batch.get(t.key) ?? []
    list.push(geometry); batch.set(t.key, list)
  }
  function box(t: Tone, ax: number, bx: number, ay: number, by: number, az: number, bz: number) {
    add(t, new BoxGeometry(bx - ax, by - ay, bz - az).translate((ax + bx) / 2, (ay + by) / 2, (az + bz) / 2))
  }
  function blk(t: Tone, c: Vector3, sx: number, sy: number, sz: number) {
    add(t, new BoxGeometry(sx, sy, sz).translate(c.x, c.y, c.z))
  }
  /** A geometry built along +y, turned onto a → b and centred between them. */
  function orient(t: Tone, g: BufferGeometry, a: Vector3, b: Vector3) {
    g.applyQuaternion(turn.setFromUnitVectors(Y, b.clone().sub(a).normalize()))
    add(t, g.translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2))
  }
  /** A cylinder from a (radius r) to b (radius rb). */
  function rod(t: Tone, a: Vector3, b: Vector3, r: number, seg = 12, rb = r) {
    const length = a.distanceTo(b)
    if (length > 1e-4) orient(t, new CylinderGeometry(rb, r, length, seg), a, b)
  }
  /** A square bar from a to b. */
  function bar(t: Tone, a: Vector3, b: Vector3, w: number) {
    const length = a.distanceTo(b)
    if (length > 1e-4) orient(t, new BoxGeometry(w, length, w), a, b)
  }
  /** Box sizes for a part lying along the horizontal `d` (x or z). */
  const sized = (d: Vector3, along: number, up: number, side: number): [number, number, number] =>
    Math.abs(d.x) > .5 ? [along, up, side] : [side, up, along]
  /** A pipe through `points` with welded elbows; flanged joints at the given point indices. */
  function pipe(t: Tone, points: Vector3[], r: number, flanges: number[] = []) {
    const seg = r > .05 ? 14 : 8, n = points.length
    for (let i = 0; i < n - 1; i++) rod(t, points[i], points[i + 1], r, seg)
    for (let i = 1; i < n - 1; i++) add(t, new SphereGeometry(r, seg, 6).translate(points[i].x, points[i].y, points[i].z))
    for (const i of flanges) {
      const d = points[Math.min(i + 1, n - 1)].clone().sub(points[Math.max(i - 1, 0)]).normalize()
      rod(t, off(points[i], d, -.025), off(points[i], d, .025), 1.6 * r + .03, 16)
      bolts(STEEL, off(points[i], d, .025), d, 1.35 * r + .02, 8, .008 + .04 * r, .02)
    }
  }
  /** A circle of hexagon bolt heads on a flange face (`n` out of the face). */
  function bolts(t: Tone, c: Vector3, n: Vector3, radius: number, count: number, size = .03, length = .04) {
    const [e1, e2] = across(n)
    for (let k = 0; k < count; k++) {
      const a = 2 * Math.PI * (k + .5) / count
      const p = c.clone().addScaledVector(e1, radius * Math.cos(a)).addScaledVector(e2, radius * Math.sin(a))
      rod(t, p, off(p, n, length), size, 6)
    }
  }
  /** A spoked handwheel: rim, hub and three spokes. */
  function handwheel(c: Vector3, n: Vector3, radius: number, t = RED) {
    const ring = new TorusGeometry(radius, .01 + .05 * radius, 6, 24).applyQuaternion(turn.setFromUnitVectors(Z, n))
    add(t, ring.translate(c.x, c.y, c.z))
    rod(t, off(c, n, -.02), off(c, n, .02), .025 + .1 * radius, 10)
    const [e1, e2] = across(n)
    for (let k = 0; k < 3; k++) {
      const a = 2 * Math.PI * k / 3
      rod(t, c, c.clone().addScaledVector(e1, radius * Math.cos(a)).addScaledVector(e2, radius * Math.sin(a)), .007 + .03 * radius, 5)
    }
  }
  /** A pressure gauge: case, white dial, needle; `n` is the dial direction. */
  function gauge(c: Vector3, n: Vector3, r = .06, angle = 1.2) {
    rod(STAINLESS, off(c, n, -.03), c, r + .008, 16)
    rod(WHITE, c, off(c, n, .004), r, 16)
    const [e1, e2] = across(n)
    const tip = off(c, n, .006).addScaledVector(e1, .8 * r * Math.cos(angle)).addScaledVector(e2, .8 * r * Math.sin(angle))
    rod(BLACK, off(c, n, .006), tip, .003, 4)
  }
  /** An inline gate valve: flanged body with bolts, bonnet toward `up`, rising stem, handwheel. */
  function gateValve(at: Vector3, d: Vector3, r: number, up = Y, body = WATER) {
    const half = 1.5 * r + .04
    rod(body, off(at, d, -half), off(at, d, half), 1.2 * r + .01, 16)
    for (const s of [-1, 1]) {
      const q = off(at, d, s * half)
      rod(body, off(q, d, -.02), off(q, d, .02), 1.6 * r + .03, 16)
      bolts(STEEL, off(q, d, s * .02), d.clone().multiplyScalar(s), 1.35 * r + .02, 8, .008 + .04 * r, .02)
    }
    const top = off(at, up, 2.6 * r + .08)
    rod(body, at, top, .75 * r + .01, 12)
    rod(body, off(top, up, -.02), off(top, up, .02), .9 * r + .02, 12)
    const stem = off(top, up, .12 + .8 * r)
    rod(STAINLESS, top, stem, .008 + .06 * r, 8)
    handwheel(stem, up, .07 + 1.3 * r)
  }
  /** A wafer butterfly valve with its worm gearbox and handwheel on the side. */
  function butterfly(at: Vector3, d: Vector3, r: number, body = WATER, side?: Vector3) {
    rod(body, off(at, d, -.06), off(at, d, .06), 1.45 * r + .02, 20)
    const e1 = side ?? across(d)[0], gear = off(at, e1, 1.45 * r + .12)
    rod(body, at, gear, .03 + .12 * r, 10)
    blk(DARK, gear, .16, .16, .16)
    handwheel(off(gear, d, .14), d, .09 + .6 * r)
  }
  /** A ball valve on a line along `d`: body, stem and a flat lever. */
  function ballValve(at: Vector3, d: Vector3, r: number, lever: Vector3, handle = RED) {
    rod(STEEL, off(at, d, -2.2 * r), off(at, d, 2.2 * r), 1.5 * r, 10)
    const stem = off(at, Math.abs(d.y) > .9 ? lever.clone().cross(d).normalize() : Y, 2 * r)
    rod(STAINLESS, at, stem, .35 * r, 8)
    bar(handle, stem, off(stem, lever, 6 * r + .06), .018)
  }
  /** Horizontal end-suction pump set on its baseplate (`at` on its foundation, `d` from motor to pump). */
  function pump(at: Vector3, d: Vector3, s: number, colour = MOTOR) {
    const rm = .16 * s, lm = .5 * s
    const b0 = off(at, d, -.75 * s), b1 = off(at, d, .6 * s)
    const [bx, , bz] = sized(d, Math.abs(b1.x - b0.x) + Math.abs(b1.z - b0.z), .1, .44 * s)
    blk(SKID, v((b0.x + b1.x) / 2, at.y + .05, (b0.z + b1.z) / 2), bx, .1, bz)
    const axis = v(at.x, at.y + .1 + rm + .08, at.z)
    const m0 = off(axis, d, -.65 * s), m1 = off(m0, d, lm)
    rod(colour, m0, m1, rm, 20)
    for (let j = 0; j < 9; j++) { const q = off(m0, d, .08 + j * (lm - .14) / 8); rod(colour, off(q, d, -.008), off(q, d, .008), rm + .02, 20) }
    rod(colour, off(m0, d, -.13 * s), m0, rm * .9, 20, rm + .01) // fan cowl
    rod(GALV, off(m0, d, -.135 * s), off(m0, d, -.13 * s), rm * .85, 20)
    blk(colour, off(m0, d, .5 * lm).add(v(0, rm + .06, 0)), .14, .12, .14) // terminal box
    rod(DARK, off(m0, d, .5 * lm).add(v(0, rm + .06, 0)), off(m0, d, .5 * lm).add(v(0, rm + .06, 0)).addScaledVector(across(d)[0], .1), .018, 8)
    for (const q of [off(m0, d, .12), off(m1, d, -.08)]) blk(colour, q.clone().add(v(0, -(rm + .08) / 2, 0)), ...sized(d, .1, rm + .08, .3 * s))
    rod(YELLOW, m1, off(m1, d, .2 * s), .085 * s, 12) // coupling guard
    const vol = off(m1, d, .33 * s)
    rod(colour, off(vol, d, -.08 * s), off(vol, d, .08 * s), rm * 1.3, 20)
    blk(colour, vol.clone().add(v(0, -(rm + .08) / 2, 0)), ...sized(d, .12, rm + .08, .2 * s))
    const suction = off(vol, d, .3 * s)
    rod(colour, off(vol, d, .08 * s), suction, .075 * s, 12)
    rod(colour, off(suction, d, -.02), suction, .11 * s, 14)
    const out = vol.clone().add(v(0, rm * 1.3 + .16 * s, 0))
    rod(colour, vol, out, .06 * s, 12)
    rod(colour, out.clone().add(v(0, -.02, 0)), out, .095 * s, 14)
    blk(WHITE, off(m0, d, .5 * lm).addScaledVector(across(d)[0], rm + .021).add(v(0, 0, 0)), ...sized(d, .12, .07, .004))
    return { out, suction }
  }
  /** A vertical pressure vessel on three legs: shell, dished heads, safety valve, gauge, nameplate, drain. */
  function receiver(x: number, z: number, r: number, height: number, face: Vector3, colour = GOV) {
    const leg = .35
    for (let k = 0; k < 3; k++) {
      const a = 2 * Math.PI * k / 3 + .5, fx = x + .75 * r * Math.cos(a), fz = z + .75 * r * Math.sin(a)
      rod(STEEL, v(fx, F, fz), v(fx, F + leg + .15, fz), .03, 8)
      rod(STEEL, v(fx, F, fz), v(fx, F + .015, fz), .07, 10)
    }
    const b = F + leg + .25 * r, t = b + height
    rod(colour, v(x, F + leg, z), v(x, b, z), .45 * r, 24, r)
    rod(colour, v(x, b, z), v(x, t, z), r, 24)
    rod(colour, v(x, t, z), v(x, t + .25 * r, z), r, 24, .45 * r)
    rod(STAINLESS, v(x, t + .25 * r, z), v(x, t + .25 * r + .16, z), .035, 8)
    rod(YELLOW, v(x, t + .25 * r + .12, z), v(x, t + .25 * r + .22, z), .05, 10) // safety valve
    const p = v(x, b + .55 * height, z).addScaledVector(face, r)
    rod(STEEL, p, off(p, face, .05), .02, 8)
    gauge(off(p, face, .08), face, .06, 1.9)
    blk(STAINLESS, v(x, b + .3 * height, z).addScaledVector(face, r + .004), ...sized(face, .01, .16, .22)) // nameplate
    rod(STEEL, v(x, F + leg, z), v(x, F + .22, z), .02, 8) // auto drain
    blk(DARK, v(x, F + .18, z), .09, .08, .09)
    return { b, t }
  }
  /** A frame on a wall face: local x along the wall, y up, -z out of the wall along `n`, origin at `p`. */
  function frame(p: Vector3, n: Vector3) {
    const beta = Math.atan2(-n.x, -n.z)
    const w = (x: number, y: number, z: number) => v(x, y, z).applyAxisAngle(Y, beta).add(p)
    const fbox = (t: Tone, ax: number, bx: number, ay: number, by: number, az: number, bz: number) =>
      add(t, new BoxGeometry(bx - ax, by - ay, bz - az).translate((ax + bx) / 2, (ay + by) / 2, (az + bz) / 2).rotateY(beta).translate(p.x, p.y, p.z))
    /** A flat disc on the face, from depth a to b (negative = out of the wall). */
    const disc = (t: Tone, x: number, y: number, a: number, b: number, r: number, seg = 20) => rod(t, w(x, y, a), w(x, y, b), r, seg)
    /** A flat equilateral triangle, apex up. */
    const tri = (t: Tone, x: number, y: number, a: number, b: number, r: number) =>
      add(t, new CylinderGeometry(r, r, b - a, 3).rotateX(-Math.PI / 2).translate(x, y, (a + b) / 2).rotateY(beta).translate(p.x, p.y, p.z))
    return { w, box: fbox, disc, tri }
  }
  /** Yellow warning triangle with a black border and mark, flat on a face. */
  function warn(p: Vector3, n: Vector3, size = .2) {
    const f = frame(p, n), r = size * .58
    f.tri(BLACK, 0, 0, -.004, 0, r * 1.12)
    f.tri(SIGN, 0, 0, -.007, -.004, r)
    f.box(BLACK, -.012, .012, -.05 * size / .2, .07 * size / .2, -.009, -.007)
    f.box(BLACK, -.012, .012, -.11 * size / .2, -.085 * size / .2, -.009, -.007)
  }
  /** Blue mandatory sign with a white pictogram: hard hat or ear protection. */
  function mandatory(p: Vector3, n: Vector3, kind: 'helmet' | 'ears', r = .15) {
    const f = frame(p, n)
    f.disc(BLUE, 0, 0, 0, -.006, r, 28)
    if (kind === 'helmet') {
      add(WHITE, new CylinderGeometry(.075, .075, .004, 16, 1, false, -Math.PI / 2, Math.PI).rotateX(Math.PI / 2)
        .translate(0, -.02, -.008).rotateY(Math.atan2(-n.x, -n.z)).translate(p.x, p.y, p.z))
      f.box(WHITE, -.1, .1, -.045, -.02, -.01, -.006)
    } else {
      for (const s of [-1, 1]) f.disc(WHITE, s * .07, -.03, -.006, -.01, .035, 14)
      add(WHITE, new TorusGeometry(.07, .011, 4, 14, Math.PI).translate(0, -.03, -.008).rotateY(Math.atan2(-n.x, -n.z)).translate(p.x, p.y, p.z))
    }
  }
  const line = (ax: number, bx: number, az: number, bz: number, y = F) => box(YELLOW, ax, bx, y, y + .006, az, bz)
  const solid = (x0: number, x1: number, z0: number, z1: number, y0 = F, y1 = F + 2): Box => ({ x0, x1, y0, y1, z0, z1 })

  /** Builds one item: its parts merged per finish into a group of a few meshes tagged with the item id. */
  function item(id: string, name: string, info: string, build: () => void,
    o: { at?: [number, number, number]; solid?: Box[]; shadow?: boolean } = {}) {
    if (only && !only.has(id)) return
    batch = new Map()
    build()
    const group = new Group(); group.name = id; group.userData.equipment = id
    const bounds = new Box3()
    for (const [key, list] of batch) {
      const geometry = mergeGeometries(list)
      if (!geometry) continue
      geometry.computeBoundingBox(); geometry.computeBoundingSphere()
      if (geometry.boundingBox) bounds.union(geometry.boundingBox)
      const mesh = new Mesh(geometry, mat[key]); mesh.name = `${id}:${key}`; mesh.userData.equipment = id
      mesh.receiveShadow = key !== 'lamp'
      group.add(mesh)
    }
    const size = bounds.getSize(new Vector3()), centre = bounds.getCenter(new Vector3())
    const cast = o.shadow ?? Math.max(size.x, size.y, size.z) >= 1
    for (const mesh of group.children) {
      const key = mesh.name.slice(id.length + 1) as Key
      mesh.castShadow = cast && key !== 'lamp' && key !== 'stain' && key !== 'marking'
    }
    root.add(group)
    items.push({ id, name, info, group, at: o.at ?? [centre.x, bounds.max.y + .5, centre.z] })
    colliders.push(...(o.solid ?? []))
  }

  // ======================= Zone A: governor station by the unit, upstream wall =======================
  // Oil pressure unit in its drip tray, sized for the guide-vane servomotors of a 60 MW unit (~3.7 m³ sump,
  // two 37 kW pumps, three bladder accumulators); its opening and closing lines drop into the floor at the
  // pit edge, where they run to the servomotors on the turbine floor.
  const a = 105.4, b = 67.55, ta = 2.6, tb = 1.3, lid = F + 1.22, front = b - tb / 2
  const blockAt = v(a + .6, lid + .6, b + .15), aa = a + ta / 2 + .5 // valve block, accumulator row
  item('governor-hpu', 'Regülatör basınçlı yağ ünitesi',
    'Damlama teknesinde 3,7 m³ yağ tankı, iki dikey motor pompa, dubleks basınç filtresi, solenoid ve oransal valfli valf bloğu, üç balonlu akümülatör, plakalı yağ soğutucusu ve el pompası. Açma ve kapama hatları kuyu kenarında döşemeden ayar halkası servomotorlarına iner.', () => {
      // Drip tray with lips, feet, tank, lid flange with bolts.
      box(GALV, a - 1.5, a + 1.55, F, F + .03, b - .9, b + .9)
      for (const s of [-1, 1]) {
        box(GALV, a - 1.5, a + 1.55, F + .03, F + .14, b + s * .9 - .01, b + s * .9 + .01)
        box(GALV, (s < 0 ? a - 1.5 : a + 1.55) - .01, (s < 0 ? a - 1.5 : a + 1.55) + .01, F + .03, F + .14, b - .9, b + .9)
      }
      for (const sa of [-1, 1]) for (const sb of [-1, 1]) box(DARK, a + sa * 1.1 - .07, a + sa * 1.1 + .07, F + .03, F + .12, b + sb * .45 - .07, b + sb * .45 + .07)
      box(GOV, a - ta / 2, a + ta / 2, F + .12, lid, b - tb / 2, b + tb / 2)
      box(GOV, a - ta / 2 - .03, a + ta / 2 + .03, lid, lid + .03, b - tb / 2 - .03, b + tb / 2 + .03)
      for (let k = 0; k < 11; k++) for (const s of [-1, 1]) {
        const x = a - ta / 2 + .1 + k * (ta - .2) / 10
        rod(STEEL, v(x, lid + .03, b + s * (tb / 2 + .015)), v(x, lid + .05, b + s * (tb / 2 + .015)), .012, 6)
      }
      rod(GOV, v(a - .75, lid + .03, b + .3), v(a - .75, lid + .055, b + .3), .24, 24) // inspection cover
      bolts(STEEL, v(a - .75, lid + .055, b + .3), Y, .21, 8, .013, .015)
      rod(STEEL, v(a - 1.0, lid + .03, b - .35), v(a - 1.0, lid + .18, b - .35), .025, 10) // breather
      rod(DARK, v(a - 1.0, lid + .18, b - .35), v(a - 1.0, lid + .31, b - .35), .065, 14)
      for (const s of [-1, 1]) blk(GOV, v(a + s * 1.1, lid + .09, b), .03, .1, .1) // lifting lugs
      // Aisle face: level glass with min/max marks, thermometer, heater box, drain valve, nameplate, sign.
      blk(DARK, v(a - .8, F + .62, front - .01), .1, .72, .02)
      rod(GLASS, v(a - .8, F + .3, front - .03), v(a - .8, F + .92, front - .03), .018, 10)
      rod(OILGLASS, v(a - .8, F + .29, front - .03), v(a - .8, F + .7, front - .03), .015, 10)
      for (const y of [F + .4, F + .85]) blk(LED_R, v(a - .74, y, front - .025), .03, .008, .01)
      gauge(v(a - .45, F + .75, front - .035), v(0, 0, -1), .055, 1.9)
      blk(STAINLESS, v(a - .45, F + .75, front - .012), .03, .03, .03)
      blk(CAB, v(a + .15, F + .5, front - .06), .24, .22, .12) // heater terminal box
      blk(WHITE, v(a + .15, F + .5, front - .122), .12, .03, .004)
      rod(DARK, v(a + .15, F + .39, front - .06), v(a + .15, F + .27, front - .06), .012, 6)
      rod(STEEL, v(a + 1.0, F + .24, front), v(a + 1.0, F + .24, front - .12), .022, 10)
      ballValve(v(a + 1.0, F + .24, front - .12), v(0, 0, -1), .02, v(1, 0, 0))
      blk(WHITE, v(a - .05, F + .98, front - .004), .34, .13, .008)
      for (let k = 0; k < 3; k++) blk(BLACK, v(a - .05, F + 1.005 - .027 * k, front - .009), .27, .008, .002)
      warn(v(a + .6, F + .82, front - .002), v(0, 0, -1), .2)
      // Two vertical motor pumps on the lid with delivery pipes and check valves to the valve block.
      for (const [k, pb] of [b - .3, b + .3].entries()) {
        const pa = a - .2
        rod(DARK, v(pa, lid + .03, pb), v(pa, lid + .06, pb), .2, 20)
        rod(GOV, v(pa, lid + .06, pb), v(pa, lid + .28, pb), .18, 16, .14) // lantern
        rod(MOTOR, v(pa, lid + .28, pb), v(pa, lid + .31, pb), .2, 20)
        rod(MOTOR, v(pa, lid + .31, pb), v(pa, lid + .82, pb), .18, 20)
        for (let j = 0; j < 12; j++) {
          const t = 2 * Math.PI * j / 12
          blk(MOTOR, v(pa + .185 * Math.cos(t), lid + .57, pb + .185 * Math.sin(t)), .024, .42, .024)
        }
        rod(DARK, v(pa, lid + .82, pb), v(pa, lid + .98, pb), .185, 20, .155) // fan cowl
        for (let j = 0; j < 5; j++) rod(GALV, v(pa, lid + .86 + .022 * j, pb), v(pa, lid + .868 + .022 * j, pb), .19, 20)
        const tz = pb + (k ? .23 : -.23)
        blk(MOTOR, v(pa, lid + .6, tz), .14, .14, .12) // terminal box
        rod(DARK, v(pa, lid + .53, tz), v(pa, lid + .45, tz), .016, 8) // cable gland
        blk(WHITE, v(pa - .19, lid + .45, pb), .012, .08, .15) // rating plate
        const out = v(pa + .2, lid + .17, pb)
        pipe(STEEL, [out, v(pa + .38, out.y, pb), v(blockAt.x - .25, out.y, blockAt.z + (pb - b) * .4), v(blockAt.x - .25, blockAt.y - .11, blockAt.z + (pb - b) * .4)], .025)
        rod(STEEL, v(pa + .25, out.y, pb), v(pa + .34, out.y, pb), .04, 10) // check valve
      }
      // Duplex pressure filter with change-over lever and clogging indicator.
      const fa = a + 1.05, fb = b - .3
      for (const s of [-.1, .1]) {
        rod(STEEL, v(fa + s, lid + .03, fb), v(fa + s, lid + .5, fb), .075, 16)
        rod(DARK, v(fa + s, lid + .5, fb), v(fa + s, lid + .55, fb), .08, 16)
      }
      blk(STEEL, v(fa, lid + .59, fb), .36, .08, .14)
      bar(RED, v(fa, lid + .64, fb), v(fa, lid + .64, fb - .22), .025)
      rod(LED_R, v(fa + .13, lid + .63, fb), v(fa + .13, lid + .67, fb), .013, 8)
      pipe(STEEL, [v(fa - .18, lid + .59, fb), v(blockAt.x + .18, lid + .59, fb), v(blockAt.x + .18, lid + .59, blockAt.z - .18)], .02)
      // Valve block on its stand: solenoid valves with coils and plugs, proportional valve, transmitter, relief.
      for (const s of [-1, 1]) box(STEEL, blockAt.x + s * .22 - .025, blockAt.x + s * .22 + .025, lid + .03, blockAt.y - .11, blockAt.z - .025, blockAt.z + .025)
      blk(STEEL, blockAt, .6, .22, .36)
      for (let k = 0; k < 3; k++) {
        const x = blockAt.x - .2 + .2 * k, top = blockAt.y + .11
        blk(STEEL, v(x, top + .035, blockAt.z), .07, .07, .24)
        for (const s of [-1, 1]) {
          blk(DARK, v(x, top + .07, blockAt.z + s * .085), .08, .08, .08) // coil
          blk(k === 0 ? RED : YELLOW, v(x, top + .07, blockAt.z + s * .14), .06, .06, .035) // plug
        }
      }
      rod(STEEL, v(blockAt.x - .17, blockAt.y, blockAt.z - .23), v(blockAt.x + .17, blockAt.y, blockAt.z - .23), .045, 14) // proportional valve
      rod(DARK, v(blockAt.x + .17, blockAt.y, blockAt.z - .23), v(blockAt.x + .29, blockAt.y, blockAt.z - .23), .05, 14)
      rod(STAINLESS, v(blockAt.x - .3, blockAt.y, blockAt.z), v(blockAt.x - .38, blockAt.y, blockAt.z), .028, 10) // transmitter
      rod(DARK, v(blockAt.x - .38, blockAt.y, blockAt.z), v(blockAt.x - .45, blockAt.y, blockAt.z), .034, 10)
      rod(YELLOW, v(blockAt.x + .2, blockAt.y + .11, blockAt.z + .12), v(blockAt.x + .2, blockAt.y + .26, blockAt.z + .12), .028, 10) // relief
      // Gauge board on two posts at the aisle: system, accumulator and pilot pressure; pressure switches; lamp.
      const ga = a + .95, gb = front - .2
      for (const s of [-1, 1]) box(STEEL, ga + s * .32 - .025, ga + s * .32 + .025, F, F + 1.75, gb, gb + .05)
      box(STEEL, ga - .375, ga + .375, F + 1.23, F + 1.67, gb + .005, gb + .025)
      box(STEEL, ga - .32, ga + .32, F + .98, F + 1.04, gb + .005, gb + .045)
      for (const [k, angle] of [1.0, 1.25, 2.2].entries()) {
        gauge(v(ga - .24 + .24 * k, F + 1.53, gb - .015), v(0, 0, -1), .075, angle)
        blk(WHITE, v(ga - .24 + .24 * k, F + 1.33, gb + .002), .16, .035, .006)
      }
      for (let k = 0; k < 2; k++) blk(DARK, v(ga - .12 + .24 * k, F + 1.1, gb + .025), .07, .12, .06)
      rod(LED_G, v(ga + .3, F + 1.3, gb + .005), v(ga + .3, F + 1.3, gb - .025), .025, 12)
      pipe(STAINLESS, [v(ga - .24, F + 1.53, gb + .03), v(ga - .24, F + 1.53, 67.05), v(blockAt.x + .32, F + 1.53, 67.05), v(blockAt.x + .32, blockAt.y, blockAt.z - .1)], .008)
      // Three bladder accumulators clamped to a frame, with safety blocks, gas valves and signs.
      for (const ab of [b - .6, b, b + .6]) {
        box(STEEL, aa - .16, aa + .16, F, F + .12, ab - .16, ab + .16)
        rod(STEEL, v(aa, F + .12, ab), v(aa, F + .32, ab), .09, 12)
        blk(STEEL, v(aa, F + .24, ab), .2, .16, .18) // safety block
        bar(RED, v(aa, F + .29, ab - .09), v(aa, F + .29, ab - .25), .02)
        rod(GOV, v(aa, F + .32, ab), v(aa, F + .46, ab), .14, 24, .24)
        rod(GOV, v(aa, F + .46, ab), v(aa, F + 1.96, ab), .24, 24)
        rod(GOV, v(aa, F + 1.96, ab), v(aa, F + 2.1, ab), .24, 24, .09)
        rod(STAINLESS, v(aa, F + 2.1, ab), v(aa, F + 2.19, ab), .03, 10) // gas valve
        rod(DARK, v(aa, F + 2.19, ab), v(aa, F + 2.23, ab), .035, 10)
        for (const y of [F + .8, F + 1.6]) rod(GALV, v(aa, y, ab), v(aa, y + .05, ab), .25, 24)
        pipe(STEEL, [v(aa, F + .24, ab), v(aa - .32, F + .24, ab), v(aa - .32, lid + .4, ab), blockAt.clone().add(v(.3, -.05, 0))], .02)
      }
      warn(v(aa, F + 1.25, b - .6 - .245), v(0, 0, -1), .15)
      for (const s of [-1, 1]) box(STEEL, aa + .3, aa + .36, F, F + 2.1, b + s * .9 - .03, b + s * .9 + .03)
      for (const y of [F + .8, F + 1.6]) {
        box(STEEL, aa + .3, aa + .35, y - .03, y + .03, b - .9, b + .9)
        for (const ab of [b - .6, b, b + .6]) box(STEEL, aa + .24, aa + .3, y - .015, y + .015, ab - .02, ab + .02) // clamp arms
      }
      // Plate oil cooler behind the tank with its cooling water (green) and oil (brown) lines.
      const oa = a - .3, ob = b + tb / 2 + .22
      blk(STEEL, v(oa, F + .6, ob), .55, .65, .22)
      for (let k = 0; k < 15; k++) blk(STAINLESS, v(oa - .21 + k * .03, F + .6, ob), .012, .56, .24)
      box(STEEL, oa - .3, oa + .3, F, F + .275, ob - .08, ob + .08)
      for (const [k, y] of [F + .8, F + .4].entries()) {
        const x = oa - .2 + .16 * k
        pipe(WATER, [v(x, y, ob + .11), v(x, y, ob + .38), v(x, F, ob + .38)], .03)
        pipe(OIL, [v(oa + .22, y, ob - .11), v(oa + .22, y, b + tb / 2)], .025)
      }
      // Hand pump with its lever, for stroking the guide vanes with the unit dead.
      const hp = v(a - ta / 2 - .17, F, b - .15)
      blk(GOV, hp.clone().add(v(0, .38, 0)), .14, .7, .14)
      rod(STEEL, hp.clone().add(v(0, .73, 0)), hp.clone().add(v(0, .81, 0)), .05, 12)
      bar(RED, hp.clone().add(v(0, .81, 0)), hp.clone().add(v(-.06, 1.08, -.45)), .025)
      pipe(STEEL, [hp.clone().add(v(.07, .5, 0)), hp.clone().add(v(.17, .5, 0))], .015)
      // Opening and closing lines (DN65) over the aisle to the pit edge, down into the floor to the
      // servomotors: flanged joints, isolating valves, a pipe support and the floor sleeve plate.
      for (let k = 0; k < 2; k++) {
        const z = 67.62 + .16 * k, x = 106.5 + .24 * k, p0 = v(blockAt.x + .3, blockAt.y - .05, z)
        pipe(OIL, [p0, v(x, p0.y, z), v(x, F + 2.65, z), v(x, F + 2.65, 64.8), v(x, F, 64.8)], .035, [3])
        ballValve(v(x, F + 1.15, 64.8), Y, .035, v(0, 0, k ? 1 : -1), YELLOW)
        rod(OIL, v(x, F + 2.65, 66.3), v(x, F + 2.65, 66.5), .045, 12) // pipe labels: oil, flow arrow
        blk(WHITE, v(x, F + 2.7, 66.0), .04, .03, .2)
      }
      box(STEEL, 106.58, 106.66, F, F + 2.6, 65.66, 65.74)
      box(STEEL, 106.35, 106.95, F + 2.56, F + 2.6, 65.64, 65.76)
      box(STEEL, 106.5, 106.74, F, F + .02, 65.58, 65.82)
      box(GALV, 106.31, 106.93, F, F + .02, 64.62, 64.98)
      for (const x of [106.36, 106.88]) for (const z of [64.67, 64.93]) rod(STEEL, v(x, F + .02, z), v(x, F + .035, z), .012, 6)
      // Floor marking round the station.
      line(a - ta / 2 - .4, aa + .55, b - tb / 2 - .5, b - tb / 2 - .42)
      for (const x of [a - ta / 2 - .4, aa + .47]) line(x, x + .08, b - tb / 2 - .5, 68.95)
    }, { at: [a + .4, F + 3.2, b], solid: [solid(a - ta / 2 - .3, aa + .4, b - .95, 69, F, F + 2.3), solid(106.3, 106.95, 64.6, 65.85, F, F + 2.7)] })

  // Digital governor cabinet beside the oil unit: HMI, mode selector, raise/lower, emergency stop, lamps.
  const cx = a - ta / 2 - .95, cz = b + .05, cf = cz - .3
  item('governor-cabinet', 'Dijital hız regülatörü panosu',
    'Hız ve güç regülatörü: ekranında ayar kanadı açıklığı, debi, net düşü ve aktif güç; otomatik/el seçici, artır/azalt butonları, acil stop. Kablolar tavadan iner, kumanda kablosu yağ ünitesinin pompalarına gider.', () => {
      box(DARK, cx - .4, cx + .4, F, F + .1, cf, cz + .3)
      box(CAB, cx - .4, cx + .4, F + .1, F + 2.3, cf, cz + .3)
      box(DARK, cx - .4, cx + .4, F + 2.3, F + 2.4, cf, cz + .3)
      blk(DARK, v(cx, F + 1.6, cf - .006), .56, .42, .012)
      blk(SCREEN, v(cx, F + 1.6, cf - .013), .5, .36, .004)
      for (let k = 0; k < 4; k++) blk(GLOW_W, v(cx - .12, F + 1.7 - .06 * k, cf - .016), .2, .012, .002)
      blk(LED_G, v(cx - .05, F + 1.46, cf - .016), .3, .03, .002)
      blk(WHITE, v(cx - .08, F + 2.1, cf - .004), .3, .06, .008)
      warn(v(cx + .24, F + 2.08, cf - .002), v(0, 0, -1), .13)
      blk(YELLOW, v(cx - .15, F + 1.25, cf - .02), .1, .1, .04) // emergency stop
      rod(RED, v(cx - .15, F + 1.25, cf - .04), v(cx - .15, F + 1.25, cf - .08), .035, 14)
      for (const [x, lamp] of [[.03, LED_G], [.13, LED_R]] as const) { // raise / lower
        rod(DARK, v(cx + x, F + 1.25, cf), v(cx + x, F + 1.25, cf - .025), .022, 12)
        rod(lamp, v(cx + x, F + 1.25, cf - .025), v(cx + x, F + 1.25, cf - .035), .018, 12)
      }
      rod(DARK, v(cx + .26, F + 1.25, cf), v(cx + .26, F + 1.25, cf - .02), .03, 14) // auto / manual
      blk(STAINLESS, v(cx + .26, F + 1.25, cf - .03), .012, .05, .02)
      for (const [i, lamp] of [LED_G, LED_A, LED_R].entries()) rod(lamp, v(cx - .2 + .2 * i, F + 1.07, cf), v(cx - .2 + .2 * i, F + 1.07, cf - .03), .026, 12)
      blk(DARK, v(cx + .3, F + .95, cf - .02), .03, .16, .03) // handle
      for (const y of [F + .4, F + .65]) {
        blk(DARK, v(cx, y, cf - .005), .5, .15, .01) // louvres
        for (let k = 0; k < 4; k++) blk(GALV, v(cx, y - .05 + .033 * k, cf - .012), .48, .008, .006)
      }
      blk(LED_G, v(cx, F + 1.85, cf - .004), .2, .03, .004)
      for (const dx of [-.25, -.1, .1, .25]) rod(DARK, v(cx + dx, F + 2.4, cz + .15), v(cx + dx, F + 2.46, cz + .15), .025, 8) // glands
      pipe(GALV, [v(cx + .25, F + 2.46, cz + .15), v(cx + .25, F + 2.55, cz + .15), v(a - .2, F + 2.55, cz + .15), v(a - .2, F + 2.55, b - .53), v(a - .2, lid + .67, b - .53)], .02)
      pipe(DARK, [v(cx - .1, F + 2.46, cz + .15), v(cx - .1, F + 3.4, cz + .15), v(cx - .1, F + 3.4, 68.55), v(cx - .1, F + 4.32, 68.55)], .045)
    }, { at: [cx, F + 3, cz], solid: [solid(cx - .45, cx + .45, cf - .1, cz + .35, F, F + 2.4)] })

  // ======================= Zone A: unit boards, upstream wall, fronts facing -z =======================
  // The valve pit (x 112.4–121) takes the wall in front of the unit, so the boards stand in two rows: the
  // unit control row east of it, the station services row west of it beside the governor.
  type Board = 'control' | 'protection' | 'sync' | 'avr' | 'metering' | 'mcc' | 'dc'
  const W = .9, BACK = 68.85, ZF = 68.05
  function boards(x0: number, kinds: Board[], dropAt: number) {
    const n = kinds.length, x1 = x0 + n * W
    box(DARK, x0, x1, F, F + .1, ZF, BACK)
    box(DARK, x0, x1, F + 2.3, F + 2.4, ZF, BACK)
    const led = (x: number, y: number, t: Tone, r = .009) => rod(t, v(x, y, ZF), v(x, y, ZF - .012), r, 10)
    const dial = (x: number, y: number, angle: number, r = .07) => {
      rod(WHITE, v(x, y, ZF), v(x, y, ZF - .012), r, 20)
      rod(BLACK, v(x, y, ZF - .012), v(x, y, ZF - .016), r * .12, 8)
      rod(LED_R, v(x, y, ZF - .015), v(x + .8 * r * Math.cos(angle), y + .8 * r * Math.sin(angle), ZF - .015), .0025, 4)
      blk(BLACK, v(x, y - r - .03, ZF - .003), .09, .02, .004)
    }
    const louvre = (x: number, y: number, w = .5, h = .18) => {
      blk(DARK, v(x, y, ZF - .005), w, h, .01)
      for (let k = 0; k < 5; k++) blk(GALV, v(x, y - h / 2 + .02 + k * (h - .04) / 4, ZF - .012), w - .02, .008, .006)
    }
    const selector = (x: number, y: number) => {
      rod(DARK, v(x, y, ZF), v(x, y, ZF - .02), .03, 14)
      blk(STAINLESS, v(x, y, ZF - .03), .012, .05, .02)
    }
    for (const [k, kind] of kinds.entries()) {
      const x = x0 + (k + .5) * W
      box(CAB, x - W / 2 + .006, x + W / 2 - .006, F + .1, F + 2.3, ZF, BACK)
      blk(DARK, v(x + .35, F + 1.1, ZF - .02), .03, .16, .03) // handle
      for (const y of [F + .45, F + 1.95]) blk(DARK, v(x - W / 2 + .03, y, ZF - .01), .02, .1, .02) // hinges
      blk(WHITE, v(x, F + 2.17, ZF - .004), .32, .06, .008) // tag
      blk(BLACK, v(x, F + 2.17, ZF - .009), .24, .012, .002)
      led(x - .36, F + 2.17, LED_G) // supply healthy
      louvre(x, F + .35)
      for (const dx of [-.25, 0, .25]) rod(DARK, v(x + dx, F + 2.4, 68.6), v(x + dx, F + 2.46, 68.6), .025, 8) // cable glands
      if (kind === 'control') { // live HMI, lamps, start/stop, local/remote, emergency stop, stack light
        blk(DARK, v(x, F + 1.57, ZF - .006), .62, .48, .012)
        blk(SCREEN, v(x, F + 1.57, ZF - .013), .56, .42, .004)
        for (let r = 0; r < 5; r++) blk(GLOW_W, v(x - .1, F + 1.7 - .055 * r, ZF - .016), .24, .012, .002)
        blk(LED_G, v(x - .05, F + 1.42, ZF - .016), .36, .03, .002)
        for (const [i, lamp] of [LED_G, LED_A, LED_R].entries()) rod(lamp, v(x - .15 + .15 * i, F + 1.25, ZF), v(x - .15 + .15 * i, F + 1.25, ZF - .03), .028, 12)
        for (const [dx, lamp] of [[-.22, LED_G], [-.12, LED_R]] as const) {
          rod(DARK, v(x + dx, F + 1.08, ZF), v(x + dx, F + 1.08, ZF - .025), .024, 12)
          rod(lamp, v(x + dx, F + 1.08, ZF - .025), v(x + dx, F + 1.08, ZF - .035), .02, 12)
        }
        selector(x + .2, F + 1.08)
        blk(YELLOW, v(x + .04, F + 1.08, ZF - .02), .14, .14, .04)
        rod(RED, v(x + .04, F + 1.08, ZF - .04), v(x + .04, F + 1.08, ZF - .08), .04, 14)
        rod(DARK, v(x - .3, F + 2.4, 68.45), v(x - .3, F + 2.48, 68.45), .025, 12) // stack light
        for (const [i, lamp] of [LED_G, LED_A, LED_R].entries()) rod(lamp, v(x - .3, F + 2.48 + .075 * i, 68.45), v(x - .3, F + 2.55 + .075 * i, 68.45), .035, 14)
        rod(DARK, v(x - .3, F + 2.705, 68.45), v(x - .3, F + 2.725, 68.45), .037, 14)
      } else if (kind === 'protection') { // main and back-up relays, each with display and LEDs; test blocks
        for (let row = 0; row < 4; row++) for (let col = 0; col < 2; col++) {
          const px = x - .15 + .3 * col, py = F + 1.85 - .27 * row
          blk(DARK, v(px, py, ZF - .01), .2, .22, .02)
          blk(SCREEN, v(px, py + .04, ZF - .021), .12, .06, .002)
          for (const [i, t] of [LED_G, LED_G, OFF, row === 2 && col === 1 ? LED_A : OFF].entries()) rod(t, v(px - .06 + .04 * i, py - .05, ZF - .02), v(px - .06 + .04 * i, py - .05, ZF - .03), .007, 8)
        }
        blk(DARK, v(x, F + .72, ZF - .006), .5, .26, .01)
        for (let i = 0; i < 8; i++) blk(STAINLESS, v(x - .21 + .06 * i, F + .72, ZF - .02), .035, .2, .02)
      } else if (kind === 'sync') { // synchroscope, double voltmeter, double frequency meter, selector, lamps
        dial(x, F + 1.75, 1.45, .1)
        dial(x - .2, F + 1.4, 1.2); dial(x + .2, F + 1.4, 1.25)
        dial(x - .2, F + 1.1, 1.6, .06); dial(x + .2, F + 1.1, 1.55, .06)
        selector(x, F + 1.2)
        for (const [i, lamp] of [LED_G, OFF].entries()) rod(lamp, v(x - .05 + .1 * i, F + .95, ZF), v(x - .05 + .1 * i, F + .95, ZF - .025), .02, 12)
      } else if (kind === 'avr') { // voltage regulator: meters, LEDs, selector, louvres
        dial(x - .14, F + 1.6, 1.66, .08); dial(x + .14, F + 1.6, 1.05, .08)
        for (const [i, t] of [LED_G, LED_G, LED_A, OFF, OFF].entries()) led(x - .16 + .08 * i, F + 1.3, t)
        selector(x, F + 1.1)
        louvre(x, F + 1.88)
      } else if (kind === 'metering') { // energy meters with displays, meters, test terminal block
        for (let i = 0; i < 3; i++) {
          blk(DARK, v(x - .24 + .24 * i, F + 1.6, ZF - .03), .18, .24, .06)
          blk(SCREEN, v(x - .24 + .24 * i, F + 1.65, ZF - .061), .12, .05, .002)
          led(x - .27 + .24 * i, F + 1.55, LED_R, .006)
        }
        for (let i = 0; i < 3; i++) dial(x - .24 + .24 * i, F + 1.2, 1.2 + .2 * i, .06)
        blk(DARK, v(x, F + .8, ZF - .006), .4, .12, .01)
      } else if (kind === 'mcc') { // motor control centre: drawers with handles and run / fault LEDs
        for (let row = 0; row < 6; row++) {
          const y = F + .62 + .25 * row
          blk(DARK, v(x, y + .12, ZF - .003), W - .06, .008, .006)
          blk(DARK, v(x + .25, y, ZF - .015), .08, .04, .03)
          led(x - .3, y + .03, row % 3 !== 2 ? LED_G : OFF)
          led(x - .26, y + .03, row === 4 ? LED_A : OFF)
          blk(WHITE, v(x - .05, y + .03, ZF - .004), .2, .04, .004)
        }
      } else { // battery charger and DC distribution: display, meters, LEDs
        blk(SCREEN, v(x, F + 1.62, ZF - .006), .2, .12, .012)
        dial(x - .14, F + 1.3, 1.4, .06); dial(x + .14, F + 1.3, 1.7, .06)
        for (const [i, t] of [LED_G, LED_G, OFF].entries()) led(x - .06 + .06 * i, F + 1.08, t)
        louvre(x, F + 1.9)
        warn(v(x + .22, F + .85, ZF - .002), v(0, 0, -1), .14)
      }
    }
    warn(v(x1 + .002, F + 1.6, (ZF + BACK) / 2), v(1, 0, 0), .2) // end panel: electrical hazard
    // Cables down from the tray to the row roof.
    for (const s of [-1, 1]) box(GALV, dropAt + s * .22 - .01, dropAt + s * .22 + .01, F + 2.4, F + 4.42, 68.88, 68.98)
    for (let y = F + 2.55; y < F + 4.3; y += .3) box(GALV, dropAt - .22, dropAt + .22, y, y + .02, 68.9, 68.96)
    for (let k = 0; k < 4; k++) rod(DARK, v(dropAt - .15 + .1 * k, F + 2.4, 68.85), v(dropAt - .15 + .1 * k, F + 4.35, 68.85), .022, 6)
  }
  item('unit-boards', 'Ünite kumanda panoları',
    'Ünite kumanda (canlı ekran, ışıklı kolon, start/stop, yerel/uzak seçici, acil stop), ana ve yedek koruma röleleri, senkronizasyon (senkronoskop, çift voltmetre, çift frekansmetre) ve gerilim regülatörü panoları.',
    () => boards(122.2, ['control', 'protection', 'sync', 'avr'], 124.0),
    { at: [124, F + 3.1, 68.4], solid: [solid(122.2, 125.8, ZF - .1, 69, F, F + 2.4)] })
  item('station-boards', 'İç ihtiyaç panoları',
    'Ölçü ve sayaç panosu, ünite yardımcılarının motor kontrol merkezi (pompa, kompresör ve fan çekmeceleri) ve akü şarj / DA dağıtım panosu.',
    () => boards(108.25, ['metering', 'mcc', 'dc'], 109.6),
    { at: [109.6, F + 3.1, 68.4], solid: [solid(108.25, 110.95, ZF - .1, 69, F, F + 2.4)] })

  // ======================= Zone C: excitation cubicles beside the bus riser =======================
  item('excitation', 'Uyartım kabinleri',
    'Uyartım trafosu, iki tristör köprüsü (çatı fanlı) ve alan kesicisi ile kontrol kabini; jeneratör rotoruna DA uyartım akımı verir.', () => {
      const x0 = 129.2, n = 4, top = F + 2.4
      box(DARK, x0, x0 + n * W, F, F + .1, ZF, BACK)
      box(DARK, x0, x0 + n * W, top, top + .08, ZF, BACK)
      const louvre = (x: number, y: number, h: number) => {
        blk(DARK, v(x, y, ZF - .005), .6, h, .01)
        for (let k = 0; k < Math.round(h / .045); k++) blk(GALV, v(x, y - h / 2 + .02 + k * .045, ZF - .012), .58, .01, .008)
      }
      for (let k = 0; k < n; k++) {
        const x = x0 + (k + .5) * W
        box(EXC, x - W / 2 + .006, x + W / 2 - .006, F + .1, top, ZF, BACK)
        blk(DARK, v(x + .35, F + 1.15, ZF - .02), .03, .16, .03)
        blk(WHITE, v(x, F + 2.25, ZF - .004), .32, .06, .008)
        blk(BLACK, v(x, F + 2.25, ZF - .009), .24, .012, .002)
        if (k === 0) { // excitation transformer: louvres, inspection window, hazard sign
          louvre(x, F + .55, .5); louvre(x, F + 1.8, .5)
          blk(DARK, v(x, F + 1.15, ZF - .006), .34, .24, .012)
          blk(GLASS, v(x, F + 1.15, ZF - .013), .3, .2, .004)
          warn(v(x, F + 1.48, ZF - .002), v(0, 0, -1), .18)
        } else if (k < 3) { // thyristor bridges: louvres, status LEDs, current meter, roof fan
          louvre(x, F + .5, .4); louvre(x, F + 1.95, .4)
          for (let i = 0; i < 6; i++) rod(i === 5 ? OFF : LED_G, v(x + .3, F + 1.6 - .06 * i, ZF), v(x + .3, F + 1.6 - .06 * i, ZF - .012), .009, 10)
          rod(WHITE, v(x - .1, F + 1.35, ZF), v(x - .1, F + 1.35, ZF - .012), .08, 20)
          rod(LED_R, v(x - .1, F + 1.35, ZF - .015), v(x - .1 + .055, F + 1.35 + .045, ZF - .015), .0025, 4)
          rod(GALV, v(x, top + .08, 68.45), v(x, top + .24, 68.45), .24, 24) // fan hood
          rod(DARK, v(x, top + .24, 68.45), v(x, top + .25, 68.45), .22, 24)
          for (let i = -2; i <= 2; i++) box(GALV, x - .22, x + .22, top + .25, top + .265, 68.45 + i * .08 - .008, 68.45 + i * .08 + .008)
        } else { // field breaker and control: HMI, field ammeter and voltmeter, breaker handle, lamps
          blk(DARK, v(x, F + 1.65, ZF - .006), .4, .28, .012)
          blk(SCREEN, v(x, F + 1.65, ZF - .013), .36, .24, .004)
          for (const [i, angle] of [1.3, 1.0].entries()) {
            rod(WHITE, v(x - .14 + .28 * i, F + 1.25, ZF), v(x - .14 + .28 * i, F + 1.25, ZF - .012), .07, 20)
            rod(LED_R, v(x - .14 + .28 * i, F + 1.25, ZF - .015), v(x - .14 + .28 * i + .056 * Math.cos(angle), F + 1.25 + .056 * Math.sin(angle), ZF - .015), .0025, 4)
          }
          blk(DARK, v(x, F + .95, ZF - .02), .16, .2, .04) // breaker operating handle
          bar(RED, v(x, F + .95, ZF - .04), v(x, F + 1.05, ZF - .1), .03)
          for (const [i, lamp] of [LED_G, LED_R].entries()) rod(lamp, v(x - .25 + .5 * i, F + .95, ZF), v(x - .25 + .5 * i, F + .95, ZF - .03), .025, 12)
          louvre(x, F + .45, .3)
        }
      }
      warn(v(x0 + n * W + .002, F + 1.6, (ZF + BACK) / 2), v(1, 0, 0), .2)
      // Cables down from the second tray run.
      for (const s of [-1, 1]) box(GALV, 131.0 + s * .22 - .01, 131.0 + s * .22 + .01, top + .08, F + 4.42, 68.88, 68.98)
      for (let y = top + .2; y < F + 4.3; y += .3) box(GALV, 130.78, 131.22, y, y + .02, 68.9, 68.96)
      for (let k = 0; k < 4; k++) rod(DARK, v(130.85 + .1 * k, top + .08, 68.85), v(130.85 + .1 * k, F + 4.35, 68.85), .03, 6)
    }, { at: [131, F + 3.3, 68.4], solid: [solid(129.2, 132.8, ZF - .1, 69, F, F + 2.7)] })

  // ======================= Zone B: river wall services =======================
  // Cooling water for the 60 MW unit (~1.2 MW of generator and bearing losses, ~250 m³/h): raw water from the
  // tailrace through a duplex strainer, two 45 kW pumps (duty / standby), a plate heat exchanger; the closed
  // circuit runs in DN250 headers along the wall and drops to the unit's air and oil coolers at the pit edge.
  const PS = 1.6, PY = F + .12, AY = PY + .1 + .16 * PS + .08 // pump size, skid top, pump axis height
  item('cooling-water', 'Soğutma suyu skidi',
    'Kuyruksuyundan alınan su dubleks süzgeçten geçer; iki pompa (biri yedek, 45 kW) suyu plakalı ısı eşanjörüne basar. Eşanjör, jeneratör hava soğutucularına ve yatak yağı soğutucusuna giden kapalı devre suyu soğutur; nehir suyu döşemeden kuyruksuyuna döner.', () => {
      box(SKID, 110.0, 117.0, F, PY, 45.8, 48.3)
      for (const x of [110.3, 116.7]) for (const z of [46.0, 48.1]) rod(STEEL, v(x, PY, z), v(x, PY + .03, z), .03, 6) // anchor bolts
      // Duplex strainer: two baskets with bolted, domed covers on one change-over body.
      for (const z of [46.7, 47.3]) {
        rod(STEEL, v(113.3, PY, z), v(113.3, F + .25, z), .14, 12)
        rod(WATER, v(113.3, F + .25, z), v(113.3, F + 1.2, z), .26, 24)
        rod(WATER, v(113.3, F + 1.2, z), v(113.3, F + 1.26, z), .3, 24)
        rod(WATER, v(113.3, F + 1.26, z), v(113.3, F + 1.4, z), .28, 24, .1)
        rod(STAINLESS, v(113.3, F + 1.4, z), v(113.3, F + 1.46, z), .02, 8) // vent plug
        bolts(STEEL, v(113.3, F + 1.26, z), Y, .28, 10, .016, .02)
        ballValve(v(113.3 + .29, F + .32, z), X, .02, v(0, 0, z < 47 ? -1 : 1)) // drain
      }
      pipe(WATER, [v(113.3, AY, 46.3), v(113.3, AY, 47.7)], .12)
      rod(STAINLESS, v(113.3, AY, 47.0), v(113.3, F + 1.5, 47.0), .03, 8) // change-over spindle and lever
      bar(RED, v(113.3, F + 1.5, 47.0), v(113.75, F + 1.62, 47.0), .03)
      gauge(v(113.3, F + .9, 47.0 + .04), Z, .07, 2.0) // differential pressure
      blk(WHITE, v(113.3, F + .65, 47.3 + .262), .16, .08, .004)
      pipe(WATER, [v(113.3, F, 48.1), v(113.3, AY, 48.1), v(113.3, AY, 47.7)], .12, [1])
      rod(STEEL, v(113.3, F, 48.1), v(113.3, F + .06, 48.1), .2, 16) // floor sleeve
      pipe(WATER, [v(113.3, AY, 46.3), v(113.3, AY, 46.0), v(112.75, AY, 46.0), v(112.75, AY, 47.6)], .12)
      // Duty and standby pump sets, suction butterfly valves, discharge check and gate valves.
      for (const z of [46.4, 47.6]) {
        const { out, suction } = pump(v(111.6, PY, z), X, PS)
        pipe(WATER, [v(112.75, AY, z), v(suction.x, AY, z)], .1)
        butterfly(v(112.58, AY, z), X, .1, WATER, Z)
        pipe(WATER, [out, v(out.x, F + 2.0, z)], .1)
        rod(WATER, v(out.x, F + 1.25, z), v(out.x, F + 1.35, z), .16, 20) // wafer check valve
        bolts(STEEL, v(out.x, F + 1.35, z), Y, .14, 8, .012, .015)
        gateValve(v(out.x, F + 1.65, z), Y, .1, v(-1, 0, 0))
        rod(STEEL, v(out.x + .1, F + 1.45, z), v(out.x + .16, F + 1.45, z), .012, 6)
        gauge(v(out.x + .19, F + 1.45, z), X, .06, 1.1)
      }
      pipe(WATER, [v(111.888, F + 2.0, 46.4), v(111.888, F + 2.0, 47.6)], .12)
      pipe(WATER, [v(111.888, F + 2.0, 46.75), v(113.95, F + 2.0, 46.75), v(113.95, F + 1.55, 46.75), v(114.1, F + 1.55, 46.75)], .12, [1])
      // Plate heat exchanger: fixed and pressure frame plates, plate pack, carrying and guide bars, tie bars.
      box(MOTOR, 114.3, 114.42, PY, F + 1.95, 46.35, 47.75)
      for (let k = 0; k < 40; k++) box(STAINLESS, 114.45 + k * .036, 114.472 + k * .036, F + .28, F + 1.78, 46.45, 47.65)
      box(MOTOR, 115.92, 116.06, PY, F + 1.95, 46.35, 47.75)
      box(STEEL, 114.42, 116.97, F + 1.95, F + 2.05, 46.96, 47.04)
      box(STEEL, 114.42, 116.97, PY, F + .22, 46.96, 47.04)
      box(STEEL, 116.85, 116.97, PY, F + 2.05, 46.94, 47.06)
      for (const y of [F + .35, F + 1.72]) for (const z of [46.38, 47.72]) {
        rod(STEEL, v(114.2, y, z), v(116.25, y, z), .025, 8)
        for (const x of [114.22, 116.1]) rod(DARK, v(x, y, z), v(x + .07, y, z), .045, 6)
      }
      blk(WHITE, v(116.065, F + 1.4, 47.05), .008, .14, .32)
      for (const [y, z] of [[F + 1.55, 46.75], [F + .5, 46.75], [F + .5, 47.35], [F + 1.55, 47.35]]) {
        rod(WATER, v(114.3, y, z), v(114.14, y, z), .12, 14)
        rod(WATER, v(114.14, y, z), v(114.1, y, z), .18, 16)
        bolts(STEEL, v(114.1, y, z), v(-1, 0, 0), .155, 8, .014, .015)
      }
      pipe(WATER, [v(114.1, F + .5, 46.75), v(113.85, F + .5, 46.75), v(113.85, F, 46.75)], .12) // raw water back to the tailrace
      rod(STEEL, v(113.85, F, 46.75), v(113.85, F + .06, 46.75), .2, 16)
      pipe(WATER, [v(114.1, F + 1.55, 47.35), v(113.8, F + 1.55, 47.35), v(113.8, F + 2.5, 47.35), v(113.8, F + 2.5, 45.6)], .137) // closed circuit out
      pipe(WATER, [v(114.1, F + .5, 47.35), v(113.95, F + .5, 47.35), v(113.95, F + .5, 47.95), v(113.95, F + 2.85, 47.95), v(113.95, F + 2.85, 45.6)], .137) // and back
      rod(STEEL, v(113.8, F + 2.1, 47.487), v(113.8, F + 2.1, 47.55), .012, 6)
      gauge(v(113.8, F + 2.1, 47.58), Z, .06, 1.6) // thermometers
      rod(STEEL, v(113.95, F + 1.8, 48.087), v(113.95, F + 1.8, 48.15), .012, 6)
      gauge(v(113.95, F + 1.8, 48.18), Z, .06, 1.2)
      // Local control station between the pump sets.
      box(STEEL, 110.27, 110.33, PY, F + 1.25, 46.97, 47.03)
      box(CAB, 110.2, 110.36, F + 1.25, F + 1.6, 46.85, 47.15)
      for (const [i, t] of [LED_G, LED_R].entries()) rod(t, v(110.2, F + 1.45, 46.92 + .08 * i), v(110.175, F + 1.45, 46.92 + .08 * i), .02, 12)
      rod(DARK, v(110.2, F + 1.45, 47.1), v(110.18, F + 1.45, 47.1), .025, 12)
      blk(STAINLESS, v(110.17, F + 1.45, 47.1), .02, .045, .012)
      rod(LED_G, v(110.2, F + 1.33, 47.0), v(110.18, F + 1.33, 47.0), .018, 10)
      blk(WHITE, v(110.198, F + 1.54, 47.0), .004, .04, .22)
    }, { at: [113.4, F + 3.4, 47.0], solid: [solid(110.0, 117.0, 45.8, 48.35, F, F + 2.6)] })

  item('cooling-headers', 'Soğutma suyu kolektörleri',
    'DN250 gidiş (2,5 m) ve dönüş (2,85 m) kolektörleri nehir duvarı boyunca skidden ünite inişlerine; DN200 inişlerde kelebek vana, gidiş hattında debimetre, döşeme geçişleri ve boru askısı.', () => {
      // Each header runs from the skid's riser (the closed circuit out and back) to its unit drop: welded elbows at
      // both ends, a reducing elbow onto the DN200 drop, a flanged joint mid-run, and hangers from the river wall.
      for (const [x0, x1, y] of [[113.8, 117.7, F + 2.5], [113.95, 118.3, F + 2.85]]) {
        pipe(WATER, [v(x0, y, 45.6), v((x0 + x1) / 2, y, 45.6), v(x1, y, 45.6)], .137, [1])
        for (const x of [x0, x1]) add(WATER, new SphereGeometry(.137, 14, 8).translate(x, y, 45.6))
        rod(WATER, v(x1, y, 45.6), v(x1, y, 45.95), .137, 14, .11) // reducer into the drop
        for (const x of [x0 + .9, x1 - .7]) {
          box(GALV, x - .03, x + .03, y - .2, y - .14, 45, 45.8)
          rod(GALV, v(x - .025, y, 45.6), v(x + .025, y, 45.6), .15, 16)
        }
        rod(WHITE, v(x0 + 1.5, y, 45.6), v(x0 + 1.75, y, 45.6), .141, 16) // pipe marker
      }
      for (const [x, y] of [[117.7, F + 2.5], [118.3, F + 2.85]]) {
        pipe(WATER, [v(x, y, 45.95), v(x, y, 49.25), v(x, F, 49.25)], .11, [1])
        butterfly(v(x, F + 1.35, 49.25), Y, .11, WATER)
        rod(STEEL, v(x, F, 49.25), v(x, F + .06, 49.25), .17, 16)
      }
      rod(STEEL, v(117.7, F + .7, 49.25), v(117.7, F + 1.0, 49.25), .16, 16) // flow meter
      bolts(STEEL, v(117.7, F + 1.0, 49.25), Y, .14, 8, .012, .015)
      blk(CAB, v(117.7, F + .85, 48.98), .12, .12, .1)
      blk(SCREEN, v(117.7, F + .87, 48.929), .07, .04, .002)
      box(STEEL, 117.96, 118.04, F, F + 2.74, 47.46, 47.54) // pipe support
      box(STEEL, 117.55, 118.04, F + 2.37, F + 2.39, 47.42, 47.58)
      box(STEEL, 117.96, 118.45, F + 2.72, F + 2.74, 47.42, 47.58)
      box(STEEL, 117.85, 118.15, F, F + .02, 47.35, 47.65)
    }, { at: [118, F + 3.5, 47.6], solid: [solid(117.5, 118.5, 47.3, 49.45, F, F + 2.9)] })

  item('bearing-oil', 'Yatak yağlama ünitesi',
    'Yağ tankı, iki motor pompa (biri yedek), dubleks filtre ve gövde-boru tipi yağ soğutucusu; basınç ve dönüş hatları kuyu kenarında döşemeden ünitenin itme ve kılavuz yataklarına iner.', () => {
      box(GALV, 119.8, 122.65, F, F + .03, 45.45, 46.75)
      for (const z of [45.45, 46.75]) box(GALV, 119.8, 122.65, F + .03, F + .12, z - .01, z + .01)
      box(GOV, 120.0, 122.4, F + .03, F + .95, 45.6, 46.5)
      box(DARK, 119.98, 122.42, F + .95, F + .99, 45.58, 46.52)
      box(DARK, 120.15, 120.25, F + .17, F + .83, 46.5, 46.52) // level glass
      box(GLASS, 120.18, 120.22, F + .2, F + .8, 46.52, 46.54)
      box(OILGLASS, 120.185, 120.215, F + .2, F + .58, 46.54, 46.545)
      rod(DARK, v(122.15, F + .99, 45.8), v(122.15, F + 1.25, 45.8), .07, 14) // breather
      for (const x of [120.5, 121.05]) {
        rod(MOTOR, v(x, F + .99, 46.05), v(x, F + 1.17, 46.05), .1, 14)
        rod(MOTOR, v(x, F + 1.17, 46.05), v(x, F + 1.59, 46.05), .14, 18)
        rod(MOTOR, v(x, F + 1.59, 46.05), v(x, F + 1.65, 46.05), .14, 18, .11)
        blk(MOTOR, v(x, F + 1.39, 46.23), .12, .12, .08)
        blk(WHITE, v(x, F + 1.3, 46.05 - .141), .1, .06, .004)
      }
      gauge(v(121.6, F + .75, 46.535), Z, .06, 1.7)
      blk(WHITE, v(121.0, F + .78, 46.504), .32, .12, .008)
      for (let k = 0; k < 3; k++) blk(BLACK, v(121.0, F + .8 - .025 * k, 46.509), .26, .008, .002)
      rod(STEEL, v(122.25, F + .14, 46.5), v(122.25, F + .14, 46.6), .02, 8)
      ballValve(v(122.25, F + .14, 46.62), Z, .02, X)
      warn(v(120.7, F + .6, 46.502), Z, .16)
      // Duplex filter with change-over and differential-pressure indicator.
      for (const z of [45.87, 46.23]) {
        rod(STEEL, v(122.95, F, z), v(122.95, F + .25, z), .04, 8)
        rod(GOV, v(122.95, F + .25, z), v(122.95, F + .95, z), .13, 18)
        rod(GOV, v(122.95, F + .95, z), v(122.95, F + 1.02, z), .16, 18)
      }
      rod(OIL, v(122.95, F + .6, 45.73), v(122.95, F + .6, 46.37), .05, 10)
      blk(DARK, v(122.95, F + 1.03, 46.05), .14, .1, .1)
      rod(WHITE, v(122.95, F + 1.03, 46.1), v(122.95, F + 1.03, 46.14), .04, 12)
      bar(RED, v(122.95, F + .6, 46.37), v(122.95, F + .75, 46.6), .025)
      // Shell-and-tube oil cooler on saddles, its water lines to the headers.
      rod(WATER, v(123.4, F + .85, 46.05), v(125.4, F + .85, 46.05), .2, 22)
      for (const x of [123.4, 125.4]) {
        rod(WATER, v(x - .04, F + .85, 46.05), v(x + .04, F + .85, 46.05), .26, 22)
        bolts(STEEL, v(x + (x < 124 ? -.04 : .04), F + .85, 46.05), x < 124 ? v(-1, 0, 0) : X, .23, 10, .014, .015)
      }
      for (const x of [123.6, 125.2]) box(STEEL, x - .04, x + .04, F, F + .68, 45.88, 46.22)
      for (const x of [123.7, 125.1]) rod(WATER, v(x, F + 1.03, 46.05), v(x, F + 1.12, 46.05), .06, 12)
      pipe(WATER, [v(123.7, F + 2.5, 45.6), v(123.7, F + 2.5, 46.05), v(123.7, F + 1.12, 46.05)], .057)
      pipe(WATER, [v(125.1, F + 1.12, 46.05), v(125.1, F + 2.85, 46.05), v(125.1, F + 2.85, 45.6)], .057)
      for (const x of [123.7, 125.1]) butterfly(v(x, F + 1.8, 46.05), Y, .057, WATER)
      // Oil: pumps to the filter, filter to the cooler, cooler to the bearings; return to the tank.
      pipe(OIL, [v(120.775, F + .99, 45.75), v(120.775, F + 1.8, 45.75), v(122.95, F + 1.8, 45.75), v(122.95, F + 1.02, 45.75)], .035)
      for (const x of [123.65, 125.15]) rod(OIL, v(x, F + .85, 46.2), v(x, F + .85, 46.45), .04, 10)
      pipe(OIL, [v(122.95, F + .6, 46.37), v(122.95, F + .6, 46.45), v(123.65, F + .6, 46.45), v(123.65, F + .85, 46.45)], .035)
      pipe(OIL, [v(125.15, F + .85, 46.45), v(125.15, F + .85, 46.6), v(125.15, F + 3.5, 46.6), v(120.1, F + 3.5, 46.6), v(120.1, F + 3.5, 49.4), v(120.1, F, 49.4)], .045, [3])
      pipe(OIL, [v(120.45, F, 49.4), v(120.45, F + 3.8, 49.4), v(120.45, F + 3.8, 46.3), v(121.9, F + 3.8, 46.3), v(121.9, F + .99, 46.3)], .055)
      for (const x of [120.1, 120.45]) gateValve(v(x, F + 1.5, 49.4), Y, x < 120.2 ? .045 : .055, v(0, 0, -1), OIL)
      box(GALV, 119.97, 120.58, F, F + .02, 49.31, 49.49)
      box(STEEL, 120.26, 120.34, F, F + 3.74, 48.16, 48.24) // pipe support
      box(STEEL, 119.95, 120.34, F + 3.435, F + 3.455, 48.14, 48.26)
      box(STEEL, 120.26, 120.6, F + 3.725, F + 3.745, 48.14, 48.26)
      box(STEEL, 120.15, 120.45, F, F + .02, 48.05, 48.35)
    }, { at: [122.6, F + 2.4, 46.1], solid: [solid(119.8, 125.45, 45.45, 46.75, F, F + 1.7), solid(119.9, 121.1, 48.0, 49.5, F, F + 3.9)] })

  item('compressed-air', 'Basınçlı hava istasyonu',
    'İki paket vidalı kompresör, hava kurutucu ve iki 1 m³ hava tankı (emniyet ventili, manometre, otomatik drenaj): jeneratör frenleri, mil sızdırmazlığı ve bakım havası. Fren hattı kuyu kenarında döşemeden üniteye iner.', () => {
      for (const x of [127.9, 129.0]) receiver(x, 46.1, .45, 1.5, Z)
      rod(AIR, v(128.35, F + .9, 46.1), v(128.55, F + .9, 46.1), .03, 10)
      ballValve(v(128.45, F + .9, 46.1), X, .02, Z)
      for (const c of [130.6, 132.2]) {
        box(DARK, c - .67, c + .67, F, F + .06, 45.48, 46.37)
        box(CAB, c - .65, c + .65, F + .06, F + 1.15, 45.5, 46.35)
        for (let k = 0; k < 6; k++) blk(DARK, v(c - .5 + .17 * k, F + .58, 46.355), .11, .32, .01)
        blk(DARK, v(c + .42, F + .88, 46.353), .28, .18, .008)
        blk(SCREEN, v(c + .42, F + .88, 46.358), .24, .14, .004)
        blk(YELLOW, v(c + .42, F + .62, 46.37), .1, .1, .04)
        rod(RED, v(c + .42, F + .62, 46.39), v(c + .42, F + .62, 46.43), .035, 14)
        blk(WHITE, v(c - .45, F + 1.0, 46.355), .2, .08, .006)
        box(DARK, c - .4, c + .4, F + 1.15, F + 1.17, 45.7, 46.15) // cooling-air grille
        for (let k = 0; k < 6; k++) box(GALV, c - .38, c + .38, F + 1.17, F + 1.18, 45.74 + k * .07, 45.76 + k * .07)
        pipe(AIR, [v(c - .45, F + 1.15, 45.7), v(c - .45, F + 1.6, 45.7)], .03)
      }
      box(CAB, 133.05, 133.6, F, F + .95, 45.55, 46.15) // refrigerant dryer
      for (let k = 0; k < 4; k++) blk(DARK, v(133.325, F + .25 + .1 * k, 46.155), .4, .05, .008)
      rod(LED_G, v(133.45, F + .8, 46.15), v(133.45, F + .8, 46.17), .015, 10)
      blk(SCREEN, v(133.25, F + .8, 46.155), .14, .06, .006)
      pipe(AIR, [v(130.15, F + 1.6, 45.7), v(133.32, F + 1.6, 45.7), v(133.32, F + .95, 45.7)], .03)
      pipe(AIR, [v(133.45, F + .95, 46.0), v(133.45, F + 2.4, 46.0), v(129.65, F + 2.4, 46.0), v(129.65, F + 1.2, 46.0), v(129.45, F + 1.2, 46.0)], .03)
      // Brake and seal air to the unit: along the wall over the oil unit, down at the pit edge.
      pipe(AIR, [v(127.45, F + 1.6, 46.1), v(127.3, F + 1.6, 46.1), v(127.3, F + 3.2, 46.1), v(127.3, F + 3.2, 45.35), v(121.0, F + 3.2, 45.35), v(121.0, F + 3.2, 49.4), v(121.0, F, 49.4)], .03)
      gateValve(v(127.3, F + 2.2, 46.1), Y, .03, v(0, 0, 1), AIR)
      gateValve(v(121.0, F + 1.55, 49.4), Y, .03, v(0, 0, -1), AIR)
      rod(GALV, v(121.0, F, 49.4), v(121.0, F + .04, 49.4), .07, 12)
      for (let x = 121.6; x < 127.1; x += 1.8) box(GALV, x - .025, x + .025, F + 3.12, F + 3.17, 45, 45.38)
      box(STEEL, 120.34, 121.05, F + 3.15, F + 3.17, 48.16, 48.24) // arm on the oil-line support
      warn(v(128.45, F + 2.0, 45.002), Z, .2)
    }, { at: [130.4, F + 2.9, 46.0], solid: [solid(127.3, 133.65, 45.4, 46.6, F, F + 2.3)] })

  // ======================= Zone C: spare runner on its stand =======================
  const rx = 128, rz = 52.6, ry = F + .72
  item('spare-runner', 'Yedek Francis çarkı',
    'Ø3,1 m paslanmaz yedek çark, taç yukarıda, taşıma sehpasındaki ahşap takozlar üzerinde; kaplin flanşında kaldırma mapaları. Vinçle montaj alanına ve kuyuya indirilir.', () => {
      for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
        box(STEEL, rx + sx * 1.3 - .06, rx + sx * 1.3 + .06, F, F + .5, rz + sz * 1.3 - .06, rz + sz * 1.3 + .06)
        box(DARK, rx + sx * 1.3 - .13, rx + sx * 1.3 + .13, F, F + .02, rz + sz * 1.3 - .13, rz + sz * 1.3 + .13)
        for (const dx of [-.08, .08]) for (const dz of [-.08, .08]) rod(STEEL, v(rx + sx * 1.3 + dx, F + .02, rz + sz * 1.3 + dz), v(rx + sx * 1.3 + dx, F + .04, rz + sz * 1.3 + dz), .012, 6)
      }
      for (const s of [-1, 1]) {
        box(STEEL, rx - 1.36, rx + 1.36, F + .5, F + .62, rz + s * 1.3 - .06, rz + s * 1.3 + .06)
        box(STEEL, rx + s * 1.3 - .06, rx + s * 1.3 + .06, F + .5, F + .62, rz - 1.36, rz + 1.36)
      }
      box(STEEL, rx - 1.3, rx + 1.3, F + .5, F + .62, rz - .05, rz + .05)
      box(STEEL, rx - .05, rx + .05, F + .5, F + .62, rz - 1.3, rz + 1.3)
      for (const [dx, dz] of [[1.14, 0], [-1.14, 0], [0, 1.14], [0, -1.14]]) box(TIMBER, rx + dx - .15, rx + dx + .15, F + .62, ry, rz + dz - .15, rz + dz + .15)
      const lathe = (points: [number, number][], seg = 56) => add(STAINLESS, new LatheGeometry(points.map(([r, y]) => new Vector2(r, y)), seg).translate(rx, ry, rz))
      lathe([[1.08, 0], [1.16, 0], [1.55, .38], [1.48, .4], [1.08, 0]]) // band
      lathe([[.32, .66], [1.56, .66], [1.56, .77], [.6, .98], [.32, .98], [.32, .66]]) // crown
      lathe([[.12, .1], [.35, .66], [.3, .66], [.1, .12], [.12, .1]], 32) // runner cone
      for (let k = 0; k < 15; k++) { // blades between band and crown
        const t = 2 * Math.PI * k / 15
        add(STAINLESS, new BoxGeometry(.62, .5, .03).rotateX(.55).rotateY(.5).translate(1.2, .42, 0).rotateY(t).translate(rx, ry, rz))
      }
      add(STAINLESS, new TorusGeometry(1.3, .03, 6, 48).rotateX(Math.PI / 2).translate(rx, ry + .74, rz)) // crown seal ring
      add(STAINLESS, new TorusGeometry(1.12, .03, 6, 48).rotateX(Math.PI / 2).translate(rx, ry + .03, rz)) // band seal ring
      rod(STAINLESS, v(rx, ry + .98, rz), v(rx, ry + 1.12, rz), .5, 32) // coupling flange
      bolts(STEEL, v(rx, ry + 1.12, rz), Y, .41, 16, .035, .05)
      rod(DARK, v(rx, ry + 1.12, rz), v(rx, ry + 1.125, rz), .16, 20)
      for (const s of [-1, 1]) {
        rod(STEEL, v(rx + s * .26, ry + 1.12, rz), v(rx + s * .26, ry + 1.17, rz), .03, 8)
        add(YELLOW, new TorusGeometry(.07, .018, 6, 14).translate(rx + s * .26, ry + 1.25, rz)) // lifting eyes
      }
      blk(WHITE, v(rx + 1.0, F + .56, rz + 1.37), .36, .1, .006) // stand plate facing the walkway
      for (let k = 0; k < 2; k++) blk(BLACK, v(rx + 1.0, F + .57 - .025 * k, rz + 1.374), .28, .008, .002)
      line(rx - 1.65, rx + 1.65, rz - 1.65, rz - 1.57); line(rx - 1.65, rx + 1.65, rz + 1.57, rz + 1.65)
      line(rx - 1.65, rx - 1.57, rz - 1.65, rz + 1.65); line(rx + 1.57, rx + 1.65, rz - 1.65, rz + 1.65)
    }, { at: [rx, F + 2.5, rz], solid: [solid(rx - 1.65, rx + 1.65, rz - 1.65, rz + 1.65, F, F + 1.9)] })

  // ======================= Zone D: erection bay at yard level =======================
  item('tool-cabinet', 'Takım dolabı',
    'Çekmeceli takım dolabı: tork anahtarları, lokma takımları, ölçü aletleri; üstü sac kaplı çalışma yüzeyi.', () => {
      box(RED, 137.2, 138.3, D, D + 1.02, 68.4, 68.95)
      box(GALV, 137.18, 138.32, D + 1.02, D + 1.05, 68.38, 68.97)
      for (let k = 0; k < 6; k++) {
        const y = D + .12 + .15 * k
        box(DARK, 137.25, 138.25, y, y + .006, 68.394, 68.4)
        box(STAINLESS, 137.55, 137.95, y + .07, y + .085, 68.37, 68.385)
        blk(WHITE, v(137.35, y + .075, 68.397), .1, .03, .004)
      }
      box(DARK, 137.2, 138.3, D, D + .06, 68.4, 68.95)
      rod(STAINLESS, v(138.05, D + 1.05, 68.6), v(138.05, D + 1.09, 68.6), .03, 6) // key
      blk(RED, v(137.6, D + 1.12, 68.7), .45, .14, .22) // tool box on top
      bar(DARK, v(137.43, D + 1.24, 68.7), v(137.77, D + 1.24, 68.7), .02)
    }, { at: [137.75, D + 1.8, 68.7], solid: [solid(137.15, 138.35, 68.35, 69, D, D + 1.3)] })

  item('workbench', 'Atölye tezgâhı',
    'Sac kaplı tezgâh, mengene, çekmeceli dolap, delikli takım panosu ve tezgâh lambası; yedek parçaların tezgâh başı bakımı için.', () => {
      box(GALV, 138.6, 140.8, D + .86, D + .91, 68.1, 68.95)
      for (const x of [138.65, 140.75]) for (const z of [68.15, 68.9]) box(STEEL, x - .03, x + .03, D, D + .86, z - .03, z + .03)
      box(STEEL, 138.65, 140.75, D + .17, D + .2, 68.15, 68.9)
      box(CAB, 140.05, 140.72, D + .2, D + .86, 68.15, 68.9)
      for (let k = 0; k < 3; k++) {
        box(DARK, 140.06, 140.71, D + .41 + .21 * k, D + .416 + .21 * k, 68.144, 68.15)
        box(STAINLESS, 140.25, 140.55, D + .31 + .21 * k, D + .325 + .21 * k, 68.12, 68.14)
      }
      // Vice with jaws and handle.
      blk(GOV, v(139.0, D + .97, 68.25), .14, .12, .28)
      for (const dz of [-.15, -.02]) blk(STEEL, v(139.0, D + 1.05, 68.25 + dz), .16, .06, .03)
      rod(STAINLESS, v(139.0, D + 1.0, 68.07), v(139.0, D + 1.0, 67.98), .012, 6)
      bar(STAINLESS, v(138.88, D + 1.0, 67.98), v(139.12, D + 1.0, 67.98), .015)
      // Pegboard with spanners, hammer and screwdrivers.
      box(CORK, 138.7, 140.7, D + 1.05, D + 1.85, 68.97, 69)
      for (let k = 0; k < 6; k++) bar(STAINLESS, v(138.85 + .12 * k, D + 1.75, 68.965), v(138.85 + .12 * k, D + 1.75 - .12 - .03 * k, 68.965), .02)
      bar(TIMBER, v(139.75, D + 1.75, 68.96), v(139.75, D + 1.45, 68.96), .03)
      blk(DARK, v(139.75, D + 1.76, 68.955), .12, .04, .04)
      for (let k = 0; k < 4; k++) {
        bar(RED, v(140.05 + .1 * k, D + 1.7, 68.96), v(140.05 + .1 * k, D + 1.6, 68.96), .025)
        bar(STAINLESS, v(140.05 + .1 * k, D + 1.6, 68.96), v(140.05 + .1 * k, D + 1.45, 68.96), .008)
      }
      // Bench lamp.
      rod(DARK, v(140.55, D + .91, 68.75), v(140.55, D + .93, 68.75), .07, 12)
      bar(STEEL, v(140.55, D + .93, 68.75), v(140.5, D + 1.35, 68.6), .02)
      bar(STEEL, v(140.5, D + 1.35, 68.6), v(140.35, D + 1.3, 68.35), .02)
      rod(DARK, v(140.35, D + 1.3, 68.35), v(140.35, D + 1.22, 68.35), .05, 14, .09)
      rod(LAMP, v(140.35, D + 1.22, 68.35), v(140.35, D + 1.215, 68.35), .085, 14)
      blk(WHITE, v(139.4, D + .88, 68.08), .3, .05, .004)
    }, { at: [139.7, D + 2.3, 68.5], solid: [solid(138.55, 140.85, 67.95, 69, D, D + 1.9)] })

  // Generator CO2 bottles: two rows of seven 45 kg bottles, collector, release station, line down to the unit.
  item('co2', 'Jeneratör CO2 söndürme tüpleri',
    'Jeneratör içindeki yangını boğan 14 adet 45 kg CO2 tüpü: tüp rafı, esnek hortumlar, kolektör, elle tetikleme kutusu ve döşemeden jeneratöre inen boşaltma hattı.', () => {
      box(GALV, 143.2, 145.5, D, D + .02, 68.15, 68.96)
      box(GALV, 143.2, 145.5, D, D + 2.0, 68.94, 68.98)
      for (const x of [143.2, 145.5]) box(GALV, x - .03, x + .03, D, D + 2.0, 68.15, 68.96)
      for (const y of [D + .6, D + 1.2]) box(GALV, 143.2, 145.5, y, y + .05, 68.11, 68.15)
      for (const z of [68.33, 68.68]) for (let k = 0; k < 7; k++) {
        const x = 143.45 + .3 * k
        rod(RED, v(x, D + .02, z), v(x, D + 1.42, z), .12, 16)
        rod(RED, v(x, D + 1.42, z), v(x, D + 1.52, z), .12, 16, .05)
        rod(STEEL, v(x, D + 1.52, z), v(x, D + 1.63, z), .03, 8)
        blk(DARK, v(x, D + 1.6, z - .04), .04, .04, .04) // valve head
        rod(DARK, v(x, D + 1.63, z), v(x, D + 1.74, z), .012, 6) // flexible hose
        blk(WHITE, v(x, D + 1.0, z - .121), .06, .1, .004)
      }
      for (const z of [68.33, 68.68]) rod(RED, v(143.3, D + 1.78, z), v(145.4, D + 1.78, z), .04, 10)
      pipe(RED, [v(145.4, D + 1.78, 68.33), v(145.62, D + 1.78, 68.33), v(145.62, D + 1.78, 68.68)], .04)
      pipe(RED, [v(145.4, D + 1.78, 68.68), v(145.62, D + 1.78, 68.68), v(145.62, D, 68.68)], .05)
      rod(GALV, v(145.62, D, 68.68), v(145.62, D + .04, 68.68), .1, 14)
      box(RED, 145.85, 146.3, D + 1.2, D + 1.7, 68.8, 69) // release station
      box(GLASS, 145.9, 146.25, D + 1.3, D + 1.6, 68.79, 68.8)
      bar(YELLOW, v(146.07, D + 1.35, 68.78), v(146.07, D + 1.55, 68.72), .03)
      warn(v(144.35, D + 2.3, 68.998), v(0, 0, -1), .3)
      blk(WHITE, v(144.35, D + 2.03, 68.995), .4, .1, .006)
    }, { at: [144.4, D + 2.9, 68.5], solid: [solid(143.15, 146.35, 68.05, 69, D, D + 2.0)] })

  // Spare-parts racks along the river wall: three pallet-rack bays with the unit's spares.
  item('spares-rack', 'Yedek parça rafları',
    'Palet rafları: yedek ayar kanadı, yatak pabuçları, sızdırmazlık halkaları, pompa motoru, sargı çubukları sandığı, yağ varilleri ve kutulu parçalar.', () => {
      const ux = [138.4, 141.07, 143.73, 146.4], z0 = 45.55, z1 = 46.55, top = D + 4.2
      for (const x of ux) {
        for (const z of [z0, z1]) {
          box(RACK, x - .04, x + .04, D, top, z - .04, z + .04)
          box(GALV, x - .08, x + .08, D, D + .01, z - .08, z + .08)
        }
        for (const y of [D + .3, D + 2.1, D + 3.9]) box(GALV, x - .015, x + .015, y, y + .03, z0, z1)
        for (const [ya, yb] of [[D + .3, D + 2.1], [D + 2.1, D + 3.9]]) bar(GALV, v(x, ya, z0 + .04), v(x, yb, z1 - .04), .025)
        box(YELLOW, x - .09, x + .09, D, D + .4, z1 + .05, z1 + .16) // column guard
      }
      for (let k = 0; k < 3; k++) {
        const xa = ux[k] + .04, xb = ux[k + 1] - .04
        for (const y of [D + 1.6, D + 3.1]) {
          for (const z of [z0, z1]) box(RACK, xa, xb, y - .12, y, z - .03, z + .03)
          box(GALV, xa, xb, y, y + .02, z0, z1) // mesh deck
          blk(WHITE, v((xa + xb) / 2, y - .06, z1 + .035), .3, .06, .004)
        }
      }
      const pallet = (x: number, w: number, y: number) => { box(TIMBER, x - w / 2, x + w / 2, y, y + .14, z0 + .1, z1 - .1) }
      // Bay 1: crate of guide-vane bushes, oil drums; bearing pads; cartons.
      pallet(139.2, 1.1, D); box(TIMBER, 138.7, 139.7, D + .14, D + .94, 45.68, 46.42)
      for (const x of [138.75, 139.65]) box(STEEL, x - .02, x + .02, D + .14, D + .94, 45.66, 46.44)
      for (const x of [140.18, 140.74]) {
        rod(DRUM, v(x, D, 46.05), v(x, D + .88, 46.05), .28, 20)
        for (const y of [D + .3, D + .6]) rod(DRUM, v(x, y, 46.05), v(x, y + .02, 46.05), .29, 20)
        rod(STEEL, v(x + .12, D + .88, 46.05), v(x + .12, D + .9, 46.05), .03, 8)
      }
      for (let k = 0; k < 4; k++) for (let j = 0; j < 4; j++) box(BRONZE, 138.7 + k * .55, 139.0 + k * .55, D + 1.62 + j * .065, D + 1.68 + j * .065, 45.8, 46.05)
      for (let k = 0; k < 3; k++) box(CARTON, 138.65 + k * .78, 139.35 + k * .78, D + 3.12, D + 3.62, 45.65, 46.4)
      // Bay 2: spare guide vane on timber cradles; seal rings; cartons.
      for (const x of [141.6, 143.2]) box(TIMBER, x - .1, x + .1, D, D + .2, 45.7, 46.4)
      box(STAINLESS, 141.3, 143.5, D + .2, D + .32, 45.75, 46.35)
      rod(STAINLESS, v(141.1, D + .26, 46.05), v(141.3, D + .26, 46.05), .06, 12)
      rod(STAINLESS, v(143.5, D + .26, 46.05), v(143.7, D + .26, 46.05), .06, 12)
      for (let j = 0; j < 3; j++) add(DARK, new TorusGeometry(.4, .03, 6, 32).rotateX(Math.PI / 2).translate(142.4, D + 1.65 + j * .06, 46.05))
      for (let k = 0; k < 3; k++) box(CARTON, 141.3 + k * .8, 141.95 + k * .8, D + 3.12, D + 3.5, 45.7, 46.35)
      // Bay 3: crate of stator bars, spare pump motor, cartons.
      pallet(145.05, 2.4, D); box(TIMBER, 143.9, 146.2, D + .14, D + .6, 45.7, 46.4)
      for (const x of [144.2, 145.05, 145.9]) box(STEEL, x - .02, x + .02, D + .14, D + .6, 45.68, 46.42)
      blk(WHITE, v(145.05, D + .45, 46.405), .5, .14, .006)
      pallet(145.05, 1.2, D + 1.62)
      rod(MOTOR, v(144.6, D + 2.05, 46.05), v(145.5, D + 2.05, 46.05), .25, 20)
      rod(DARK, v(144.45, D + 2.05, 46.05), v(144.6, D + 2.05, 46.05), .23, 20, .25)
      rod(STEEL, v(145.5, D + 2.05, 46.05), v(145.65, D + 2.05, 46.05), .04, 10)
      box(MOTOR, 144.8, 145.3, D + 1.76, D + 1.8, 45.85, 46.25)
      for (let k = 0; k < 3; k++) box(CARTON, 143.95 + k * .8, 144.6 + k * .8, D + 3.12, D + 3.55, 45.7, 46.35)
    }, { at: [142.4, D + 4.8, 46.05], solid: [solid(138.3, 146.5, 45.45, 46.75, D, D + 4.2)] })

  // ======================= Walls =======================
  const RIVER = v(0, 0, 1), UPSTREAM = v(0, 0, -1), WEST = v(1, 0, 0), EAST = v(-1, 0, 0) // face normals into the hall
  item('cable-tray', 'Kablo tavası',
    'Memba duvarında 4,3 m yükseklikte merdiven tipi kablo tavası, konsollar ve kablolar; panolara, regülatör panosuna ve uyartım kabinlerine dikey inişler.', () => {
      const y = F + 4.32
      for (const [xa, xb] of [[100.5, 125.9], [129.1, 135.4]]) {
        for (const z of [68.315, 68.765]) box(GALV, xa, xb, y, y + .1, z, z + .02)
        for (let x = xa + .15; x < xb; x += .3) box(GALV, x - .015, x + .015, y, y + .02, 68.335, 68.765)
        for (let x = xa + .4; x < xb; x += 1.5) {
          box(GALV, x - .03, x + .03, y - .06, y, 68.28, 69)
          box(GALV, x - .05, x + .05, y - .2, y + .02, 68.97, 69)
          bar(GALV, v(x, y - .55, 68.99), v(x, y - .06, 68.4), .03)
        }
        for (let k = 0; k < 7; k++) {
          const r = .018 + .006 * (k % 3)
          rod(DARK, v(xa + .05, y + .02 + r, 68.37 + .06 * k), v(xb - .05, y + .02 + r, 68.37 + .06 * k), r, 6)
        }
      }
    }, { at: [112, F + 5, 68.5] })

  item('ventilation', 'Havalandırma kanalı',
    'Nehir duvarı boyunca 6 m yükseklikte Ø700 galvaniz besleme kanalı: konsollar, bağlantı bantları ve menfez ızgaraları; doğu ucunda duvardan santral havalandırma santraline bağlanır.', () => {
      const y = F + 6, z = 45.6, r = .35
      rod(GALV, v(100.6, y, z), v(135.2, y, z), r, 24)
      rod(GALV, v(100.55, y, z), v(100.6, y, z), r + .015, 24) // end cap
      add(GALV, new SphereGeometry(r, 24, 8).translate(135.2, y, z))
      rod(GALV, v(135.2, y, z), v(135.2, y, 45.0), r, 24) // into the wall
      box(GALV, 134.75, 135.65, y - .45, y + .45, 45.0, 45.05)
      for (let x = 102; x < 135; x += 3) {
        rod(GALV, v(x - .05, y, z), v(x + .05, y, z), r + .012, 24)
        box(GALV, x - .03, x + .03, y - r - .06, y - r, 45, z + .3)
        bar(GALV, v(x, y - r - 1.0, 45.02), v(x, y - r - .06, z + .2), .04)
        box(GALV, x - .06, x + .06, y - r - 1.08, y - r - .9, 45, 45.02)
      }
      for (let x = 103.5; x < 134; x += 4) {
        blk(DARK, v(x, y, z + r - .01), .5, .22, .06)
        for (let k = 0; k < 4; k++) blk(GALV, v(x, y - .075 + .05 * k, z + r + .025), .48, .008, .01)
      }
    }, { at: [118, F + 6.8, 45.7] })

  // Wall fittings are built in the face frame of their wall (see frame()).
  const lights: [Vector3, Vector3][] = [
    ...[104, 110, 116, 122, 128, 134].map(x => [v(x, F + 5, 45), RIVER] as [Vector3, Vector3]),
    ...[104, 110, 124, 132.5].map(x => [v(x, F + 5, 69), UPSTREAM] as [Vector3, Vector3]),
    ...[54, 62].map(z => [v(100, F + 5, z), WEST] as [Vector3, Vector3]),
    ...[52, 62].map(z => [v(BAY, F + 5, z), EAST] as [Vector3, Vector3]),
    ...[139, 145.5].flatMap(x => [[v(x, D + 4.5, 69), UPSTREAM], [v(x, D + 4.5, 45), RIVER]] as [Vector3, Vector3][]),
    ...[50, 67.5].map(z => [v(148, D + 4.5, z), EAST] as [Vector3, Vector3]),
  ]
  item('wall-lights', 'Duvar armatürleri',
    'Makine salonu ve montaj alanı duvarlarında LED duvar armatürleri; tavan projektörlerinin altında yürüyüş yollarını aydınlatır.', () => {
      for (const [p, n] of lights) {
        const f = frame(p, n)
        f.box(STEEL, -.08, .08, -.12, .12, -.02, 0)
        f.box(DARK, -.25, .25, -.08, .08, -.28, -.02)
        f.box(LAMP, -.22, .22, -.09, -.08, -.26, -.04)
        f.box(DARK, -.25, .25, .08, .1, -.3, -.02) // visor
      }
    }, { at: [122, F + 5.6, 45.4], shadow: false })

  // Fire hose reel cabinets, extinguishers and their signs.
  const reels: [Vector3, Vector3][] = [[v(118.9, F + 1.35, 45), RIVER], [v(134.2, F + 1.35, 69), UPSTREAM], [v(142.4, D + 1.35, 69), UPSTREAM]]
  item('hose-reels', 'Yangın dolapları',
    'Hortum makaralı yangın dolapları: camlı kapak, makara ve vana; üstünde yangın dolabı işareti.', () => {
      for (const [p, n] of reels) {
        const f = frame(p, n)
        f.box(RED, -.375, .375, -.45, .45, -.26, 0)
        f.box(GLASS, -.28, .28, -.32, .32, -.265, -.26)
        add(RED, new TorusGeometry(.22, .05, 8, 24).translate(0, .05, -.13).rotateY(Math.atan2(-n.x, -n.z)).translate(p.x, p.y, p.z)) // reel behind the glass
        f.disc(DARK, 0, .05, -.06, -.2, .07, 12)
        f.box(STAINLESS, .3, .33, -.1, .1, -.28, -.26) // handle
        f.box(RED, -.15, .15, .55, .85, -.01, 0)
        f.box(WHITE, -.08, .08, .66, .74, -.013, -.01)
      }
    }, { at: [118.9, F + 2.6, 45.4], shadow: false })

  const extinguishers: [Vector3, Vector3][] = [
    [v(111.2, F, 69), UPSTREAM], [v(125.6, F, 69), UPSTREAM], [v(126.4, F, 45), RIVER], [v(BAY, F, 51.0), EAST],
    [v(148, D, 67.8), EAST], [v(147.3, D, 45), RIVER],
  ]
  item('extinguishers', 'Yangın söndürücüler',
    'Duvar askısında 6 kg kuru kimyevi tozlu ve panolar yanında 5 kg CO2 söndürücüler; her birinin üstünde işaret levhası.', () => {
      for (const [p, n] of extinguishers) {
        const f = frame(p, n)
        f.box(GALV, -.06, .06, .5, .9, -.02, 0) // wall bracket and hook
        f.box(GALV, -.03, .03, .78, .82, -.15, -.02)
        rod(RED, f.w(0, .3, -.14), f.w(0, .9, -.14), .09, 16)
        rod(RED, f.w(0, .9, -.14), f.w(0, .96, -.14), .09, 16, .04)
        rod(DARK, f.w(0, .96, -.14), f.w(0, 1.02, -.14), .03, 10)
        bar(DARK, f.w(-.02, 1.02, -.14), f.w(.1, 1.05, -.14), .02) // handle
        bar(DARK, f.w(.03, 1.0, -.14), f.w(.1, .7, -.24), .016) // hose
        bar(DARK, f.w(.1, .7, -.24), f.w(.1, .5, -.24), .022)
        f.box(WHITE, -.05, .05, .5, .62, -.231, -.229)
        f.box(RED, -.15, .15, 1.6, 1.9, -.01, 0)
        f.box(WHITE, -.03, .03, 1.66, 1.84, -.013, -.01)
      }
    }, { at: [126.4, F + 2.4, 45.4], shadow: false })

  const exits: [Vector3, Vector3][] = [[v(BAY, F + 2.6, 48.7), EAST], [v(BAY, F + 2.6, 65.3), EAST], [v(148, D + 2.6, 56.5), EAST]]
  item('exit-signs', 'Acil çıkış levhaları',
    'Kuyu kapıları ve montaj alanı kapısı üstünde ışıklı acil çıkış yönlendirmeleri.', () => {
      for (const [p, n] of exits) {
        const f = frame(p, n)
        f.box(WHITE, -.21, .21, -.08, .08, -.05, 0)
        f.box(EXIT, -.19, .19, -.06, .06, -.055, -.05)
        f.box(GLOW_W, -.12, -.06, -.04, .04, -.058, -.055)
        f.box(GLOW_W, -.02, .12, -.01, .01, -.058, -.055)
      }
    }, { at: [BAY - .3, F + 3.1, 48.7], shadow: false })

  const boxes: [Vector3, Vector3][] = [[v(100, F + 1.3, 53), WEST], [v(100, F + 1.3, 62), WEST], [v(133.3, F + 1.3, 69), UPSTREAM]]
  item('junction-boxes', 'Buat kutuları',
    'Duvarlarda klemens kutuları: etiket şeridi, kablo rakorları, kablo tavasına çıkan galvaniz boru ve elektrik tehlike işareti.', () => {
      for (const [p, n] of boxes) {
        const f = frame(p, n)
        f.box(CAB, -.15, .15, -.19, .19, -.14, 0)
        f.box(DARK, -.13, .13, -.16, -.14, -.145, -.14)
        for (const x of [-.08, 0, .08]) rod(DARK, f.w(x, -.19, -.07), f.w(x, -.25, -.07), .014, 8)
        for (const [x, y] of [[-.12, -.16], [.12, -.16], [-.12, .16], [.12, .16]]) f.disc(STAINLESS, x, y, -.14, -.146, .008, 6)
        warn(f.w(0, .05, -.142), n, .13)
      }
      // Conduits up to the cable tray.
      for (const z of [53.08, 62.08]) pipe(GALV, [v(100.07, F + 1.49, z), v(100.07, F + 4.37, z)], .016)
      pipe(GALV, [v(100.07, F + 4.37, 53.08), v(100.07, F + 4.37, 68.5), v(100.6, F + 4.37, 68.5)], .016)
      pipe(GALV, [v(133.38, F + 1.49, 68.93), v(133.38, F + 4.2, 68.93), v(133.38, F + 4.2, 68.6), v(133.38, F + 4.32, 68.6)], .016)
    }, { at: [100.4, F + 2, 57.5], shadow: false })

  item('safety-signs', 'Uyarı ve KKD levhaları',
    'Kuyu kapıları ve montaj alanı girişinde baret ve kulaklık zorunluluk levhaları; montaj alanında asılı yük uyarısı.', () => {
      for (const [z, kind] of [[50.0, 'helmet'], [50.45, 'ears'], [64.2, 'helmet'], [63.75, 'ears']] as const) mandatory(v(BAY - .001, F + 1.65, z), EAST, kind)
      for (const [z, kind] of [[55.9, 'helmet'], [55.45, 'ears']] as const) mandatory(v(148 - .001, D + 1.65, z), EAST, kind)
      warn(v(137.6, D + 2.0, 69 - .001), UPSTREAM, .3)
      blk(WHITE, v(137.6, D + 1.73, 68.996), .4, .1, .006)
    }, { at: [BAY - .3, F + 2.3, 50.2], shadow: false })

  item('first-aid', 'İlk yardım dolabı',
    'Duvara asılı ilk yardım dolabı; yanında göz duşu işareti, kuyu kapısının yakınında.', () => {
      const f = frame(v(BAY, F + 1.45, 52.2), EAST)
      f.box(WHITE, -.25, .25, -.3, .3, -.22, 0)
      f.box(GREEN, -.16, .16, -.16, .16, -.225, -.22)
      f.box(WHITE, -.12, .12, -.035, .035, -.229, -.225)
      f.box(WHITE, -.035, .035, -.12, .12, -.229, -.225)
      f.box(STAINLESS, .2, .22, -.08, .08, -.24, -.22)
      f.box(GREEN, -.15, .15, .4, .62, -.006, 0)
      f.box(WHITE, -.03, .03, .45, .57, -.009, -.006)
    }, { at: [BAY - .4, F + 2.4, 52.2], shadow: false })

  item('notice-board', 'Duyuru panosu',
    'Mantar duyuru panosu: iş izinleri, vardiya listesi, acil durum planı ve tehlikeli madde bilgileri.', () => {
      const f = frame(v(BAY, F + 1.6, 54.0), EAST)
      f.box(GALV, -.63, .63, -.43, .43, -.02, 0)
      f.box(CORK, -.6, .6, -.4, .4, -.04, -.02)
      for (const [k, [du, dv, w, h]] of [[-.35, .12, .21, .3], [-.08, .15, .21, .3], [.25, .08, .3, .21], [-.2, -.22, .3, .21], [.22, -.2, .21, .28]].entries()) {
        f.box(k === 2 ? SIGN : WHITE, du - w / 2, du + w / 2, dv - h / 2, dv + h / 2, -.044, -.04)
        f.disc(k % 2 ? LED_R : BLUE, du, dv + h / 2 - .02, -.044, -.05, .008, 6) // pins
      }
    }, { at: [BAY - .4, F + 2.6, 54.0], shadow: false })

  item('clock', 'Saat',
    'Kuyu duvarında, jeneratör katından görülen duvar saati.', () => {
      const f = frame(v(BAY, F + 4.2, 57.5), EAST)
      f.disc(BLACK, 0, 0, 0, -.06, .24, 32)
      f.disc(WHITE, 0, 0, -.06, -.065, .21, 32)
      for (let k = 0; k < 12; k++) {
        const t = 2 * Math.PI * k / 12
        f.box(BLACK, .18 * Math.cos(t) - .008, .18 * Math.cos(t) + .008, .18 * Math.sin(t) - .015, .18 * Math.sin(t) + .015, -.069, -.065)
      }
      bar(BLACK, f.w(0, 0, -.07), f.w(.06, .09, -.07), .012)
      bar(BLACK, f.w(0, 0, -.072), f.w(-.14, .02, -.072), .008)
    }, { at: [BAY - .4, F + 4.8, 57.5], shadow: false })

  // ======================= Floor marking and wear =======================
  item('floor-marking', 'Zemin işaretleri',
    'Jeneratör katında yaya yolu kenar çizgileri; montaj alanında parça indirme alanı ve kapıya giden araç yolu.', () => {
      for (const z of [55, 60]) for (let x = 120; x < 135.3; x += 1.5) line(x, Math.min(x + 1, 135.4), z - .04, z + .04)
      line(137.2, 142.6, 50.0, 50.1, D); line(137.2, 142.6, 63.9, 64.0, D)
      line(137.2, 137.3, 50.0, 64.0, D); line(142.5, 142.6, 50.0, 64.0, D)
      for (let k = 0; k < 9; k++) { // hatched corners of the lay-down area
        const z = 50.4 + k * .3
        bar(YELLOW, v(137.4, D + .003, z), v(137.7, D + .003, z + .25), .06)
        bar(YELLOW, v(142.1, D + .003, 63.6 - k * .3), v(142.4, D + .003, 63.35 - k * .3), .06)
      }
      line(143.0, 147.9, 57.2, 57.3, D); line(143.0, 147.9, 64.7, 64.8, D)
    }, { at: [140, D + .6, 57], shadow: false })

  item('wear', 'Yağ ve su lekeleri',
    'Yağ ünitelerinin altında yağ, pompaların ve süzgecin altında su izleri; montaj alanında forklift izleri.', () => {
      let seed = 7
      const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 }
      const spots: [number, number, number, number][] = [
        [105.0, 66.3, .5, F], [106.6, 65.3, .3, F], [121.3, 47.1, .45, F], [123.0, 47.0, .3, F],
        [112.0, 48.6, .4, F], [113.5, 48.5, .35, F], [128.4, 46.8, .3, F], [139.7, 67.7, .45, D],
      ]
      for (const [x, z, r, y] of spots) for (let k = 0; k < 3; k++) {
        const cxs = x + (rand() - .5) * r * 1.2, czs = z + (rand() - .5) * r * 1.2
        rod(STAIN, v(cxs, y + .002, czs), v(cxs, y + .003, czs), r * (.35 + .45 * rand()), 18)
      }
      for (const s of [-1, 1]) box(STAIN, 141.5, 147.8, D + .002, D + .003, 61 + s * .55 - .1, 61 + s * .55 + .1)
    }, { at: [121.3, F + .8, 47.6], shadow: false })

  return { root, items, colliders }
}
