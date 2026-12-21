import {
  Box3, BoxGeometry, type BufferGeometry, CatmullRomCurve3, CylinderGeometry, DoubleSide, Euler, ExtrudeGeometry,
  Group, InstancedMesh, LatheGeometry, type Material, Matrix4, Mesh, MeshStandardMaterial, PlaneGeometry, Quaternion,
  Shape, SphereGeometry, TorusGeometry, TubeGeometry, Vector2, Vector3,
} from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { concreteMaterial } from '../civilMaterials'
import { projectSurface } from '../surfaceProjection'

/*
 * Yeşilırmak HES: 154 kV outdoor air-insulated switchyard and the 10.5/154 kV main step-up transformer.
 * Dam frame, metres: x downstream, z toward the right bank, y up (0 = 318 m a.s.l.).
 *
 * Transformer yard (y 25): 75 MVA ONAF, YNd11, centre x 133 z 80, long axis along x, standing on rails
 * (withdrawal toward +z) in a stone-filled oil pit between two fire walls (x 126 and x 140). The LV side
 * faces the powerhouse wall (z 69): three isolated-phase bus ducts at y 32.7 drop onto the LV turrets.
 * HV bushings stand on the north edge of the cover (z 81), conservator on brackets over the centre line,
 * five radiator elements with fans underneath on the north side, OLTC and its motor drive on the west end,
 * marshalling cabinet on the east end. Every enclosure is drawn as a real one: door in its seam with hinges,
 * handle and nameplate, rain hood, gland plate and conduit (see cabinet()).
 *
 * Switchyard pad (y 27, x 164–234, z 50–110). Single tubular aluminium busbar along z at x 196 / 199.5 /
 * 203, y 35.5, on post insulators. Bays run along x at 18 m pitch, phases 3.5 m apart (154 kV practice is
 * 3–3.5 m for equipment, so the given spacing is kept):
 *   z 62 transformer bay, west of the bus:
 *     gantry 167.5 → arrester 171 → disconnector + earthing switch 174/177 → CT 181 → breaker 186 → bus DS
 *   z 80 spare bay: gantry span only
 *   z 98 line bay, east of the bus:
 *     bus DS → breaker 210.5 → CT 215.5 → disconnector + earthing switch 219/222.2 → CVT 225.3 →
 *     arrester 228.2 → gantry 231.2 (dead-end strings on the east face, toward the first tower)
 * Each bus disconnector pole stands under its own bus phase (staggered along x) and reaches the tube with
 * a flexible riser and a T-clamp.
 * Clearances (Um 170 kV, LIWL 750 kV, IEC 61936-1: N = 1.5 m, live-part height over the pad ≥ 3.75 m):
 * insulator bases ≥ 2.9 m above the pad, equipment terminals 4.7–6.2 m, bay conductors pass 3.1 m under
 * the bus, gantry conductors 11.6 m, transformer leads ≥ 1.7 m over the fire wall.
 */

const PAD = 27, YARD = 25
const SY = { x0: 164, x1: 234, z0: 50, z1: 110 }
const HALL_WALL = 69, IPB_Y = 32.7
const PHASES = [-3.5, 0, 3.5]
const BAY_T = 62, BAY_S = 80, BAY_L = 98
const BUS_X = [196, 199.5, 203], BUS_Y = 35.5, BUS_Z0 = 52.6, BUS_Z1 = 107.4
const GANTRY_W = 167.5, GANTRY_E = 231.2, BEAM_Y0 = 38.7, BEAM_Y1 = 39.4, BEAM_W = .7, PEAK = 3.2
const LINE_HEADING = new Vector3(330 - GANTRY_E, 0, 150 - BAY_L).normalize()
const TANK = { x0: 129.25, x1: 136.75, z0: 78.4, z1: 81.6, y0: 26.05, y1: 30.25 }
const COVER = TANK.y1 + .15
const HV_X = [131.3, 133.3, 135.3], HV_Z = 81, HV_TOP = 35
const LV_X = [132, 133, 134], LV_Z = 78.8
const RAILS = [131, 135]
const SIGNS: [number, number][] = [[-1, -1], [1, -1], [1, 1], [-1, 1]]
const UP = new Vector3(0, 1, 0), DOWN = new Vector3(0, -1, 0), X = new Vector3(1, 0, 0)
const v = (x: number, y: number, z: number) => new Vector3(x, y, z)

const NOISE_GLSL = `
float syH(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
vec2 syH2(vec2 p) { return fract(sin(vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)))) * 43758.5453); }
float syN(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(syH(i), syH(i + vec2(1.0, 0.0)), f.x), mix(syH(i + vec2(0.0, 1.0)), syH(i + vec2(1.0, 1.0)), f.x), f.y);
}
vec3 gravelShade(vec2 w) {
  vec2 p = w * 24.0;
  float px = length(fwidth(p));
  vec2 i = floor(p), f = fract(p), id = i;
  float d1 = 8.0, d2 = 8.0;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
    vec2 g = vec2(float(x), float(y));
    vec2 r = g + syH2(i + g) * 0.9 - f;
    float d = dot(r, r);
    if (d < d1) { d2 = d1; d1 = d; id = i + g; } else if (d < d2) d2 = d;
  }
  float edge = sqrt(d2) - sqrt(d1);
  float fine = smoothstep(0.3, 1.1, px);
  float h = syH(id), t = syH(id + 17.0);
  vec3 stone = mix(vec3(0.74), vec3(1.2, 1.15, 1.06), h) * mix(vec3(1.0), vec3(0.9, 0.95, 1.05), t);
  stone *= mix(0.5, 1.0, smoothstep(0.02, 0.17, edge));
  vec3 base = mix(stone, vec3(0.93), fine);
  return base * (0.84 + 0.22 * syN(w * 0.45) + 0.1 * syN(w * 2.3));
}
float chainLink(vec3 w) {
  vec2 p = vec2(w.x + w.z, w.y) / 0.05;
  vec2 q = vec2(p.x + p.y, p.x - p.y) * 0.5;
  vec2 g = abs(fract(q) - 0.5);
  float d = 0.5 - max(g.x, g.y);
  float px = length(fwidth(q));
  float wire = 1.0 - smoothstep(0.06 - px * 0.5, 0.06 + px * 0.5, d);
  return mix(wire, 0.26, smoothstep(0.2, 0.6, px));
}
`

/** Standard material with the world position passed to the fragment shader for procedural patterns. */
function patterned(name: string, color: string, metalness: number, roughness: number, fragment: string) {
  const material = new MeshStandardMaterial({ name, color, metalness, roughness })
  material.onBeforeCompile = shader => {
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vSyWorld;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvSyWorld = (modelMatrix * vec4(transformed, 1.0)).xyz;')
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>\nvarying vec3 vSyWorld;\n${NOISE_GLSL}`)
      .replace('#include <color_fragment>', `#include <color_fragment>\n${fragment}`)
  }
  material.customProgramCacheKey = () => `switchyard-${name}`
  return material
}

/** Equal-leg steel angle, heel on the local y axis, legs along +x and +z, length 1 along y. */
function angleGeometry() {
  const t = .16, s = new Shape()
  s.moveTo(0, 0); s.lineTo(1, 0); s.lineTo(1, t); s.lineTo(t, t); s.lineTo(t, 1); s.lineTo(0, 1); s.closePath()
  const g = new ExtrudeGeometry(s, { depth: 1, bevelEnabled: false })
  g.rotateX(Math.PI / 2)
  g.translate(0, .5, 0)
  return g
}

/** Porcelain with alternating sheds (big/small), drip edge drooping at the rim; origin at the bottom. */
function shedGeometry(h: number, core: number, big: number, small: number, pitch: number, segments = 16) {
  const pts = [new Vector2(0, 0), new Vector2(core, 0)]
  const n = Math.max(2, Math.floor((h - .06) / pitch)), start = (h - n * pitch) / 2
  for (let i = 0; i < n; i++) {
    const y = start + i * pitch, r = i % 2 ? small : big
    pts.push(new Vector2(core, y + pitch * .3), new Vector2(r, y + pitch * .1), new Vector2(r, y + pitch * .22), new Vector2(core, y + pitch * .72))
  }
  pts.push(new Vector2(core, h), new Vector2(0, h))
  return new LatheGeometry(pts, segments)
}

export function buildSwitchyard(repaint?: () => void): { group: Group; lineAttach: Vector3[] } {
  const group = new Group()
  group.name = 'switchyard-154kV'

  // ---------- materials ----------
  const std = (name: string, color: string, metalness: number, roughness: number) => new MeshStandardMaterial({ name, color, metalness, roughness })
  const M = {
    galv: std('galvanised', '#aab1b1', .6, .45),
    lattice: std('galvanised-angle', '#9fa7a6', .6, .5),
    steel: std('rail-steel', '#5f6362', .7, .5),
    porcelain: std('porcelain-brown', '#5a2e21', 0, .16),
    porcelainGrey: std('porcelain-grey', '#9da19e', 0, .2),
    glass: std('cap-pin-glass', '#58776f', .1, .08),
    alu: std('aluminium', '#c4c9cb', .7, .35),
    conductor: std('acsr', '#b2b6b5', .75, .42),
    tank: std('transformer-paint', '#8c958f', .3, .5),
    equipment: std('equipment-paint', '#b7bcb7', .35, .45),
    cabinet: std('cabinet', '#c9ccc6', .25, .45),
    dark: std('black', '#2a2e30', .3, .6),
    silica: std('silica-gel', '#c98a3c', 0, .3),
    kiosk: std('kiosk-panel', '#d6d4ca', .2, .55),
    roof: std('kiosk-roof', '#7f8584', .4, .5),
    sign: std('danger-sign', '#e0b324', 0, .5),
    plate: std('nameplate', '#eceee8', .1, .4),
    lamp: new MeshStandardMaterial({ name: 'flood-glass', color: '#f2efe4', roughness: .15, emissive: '#fff4d6', emissiveIntensity: .3 }),
    concrete: concreteMaterial(() => repaint?.()),
    gravel: patterned('gravel', '#8f8b83', 0, .96, 'diffuseColor.rgb *= gravelShade(vSyWorld.xz);'),
    fence: patterned('chain-link', '#b4bab9', .55, .45, 'diffuseColor.a *= chainLink(vSyWorld);'),
  }
  M.fence.side = DoubleSide
  M.fence.alphaHash = true

  // ---------- geometry kit ----------
  const unitBox = new BoxGeometry(1, 1, 1)
  const cyl = (n: number) => new CylinderGeometry(.5, .5, 1, n)
  const CYL6 = cyl(6), CYL10 = cyl(10), CYL16 = cyl(16), CYL24 = cyl(24)
  const SPHERE = new SphereGeometry(.5, 16, 10)
  const ANGLE = angleGeometry()
  const MAST = new CylinderGeometry(.5 * .45, .5, 1, 8)
  const DISC = new LatheGeometry([
    [0, 0], [.016, 0], [.016, .035], [.05, .03], [.075, .046], [.1, .03], [.1275, .05], [.1275, .062], [.09, .088],
    [.05, .11], [.045, .146], [0, .146],
  ].map(([r, y]) => new Vector2(r, y)), 14)
  const INS = {
    bushing: shedGeometry(3.1, .15, .27, .225, .12),
    neutral: shedGeometry(1, .08, .15, .125, .09),
    busPost: shedGeometry(1.75, .115, .2, .17, .11),
    dsPost: shedGeometry(1.5, .075, .15, .125, .1),
    cbSupport: shedGeometry(1.6, .13, .24, .2, .11),
    cbChamber: shedGeometry(1.1, .14, .23, .19, .1),
    capacitor: shedGeometry(.95, .045, .085, .07, .07, 10),
    ct: shedGeometry(2, .15, .26, .22, .11),
    cvt: shedGeometry(1.3, .13, .22, .19, .1),
    arrester: shedGeometry(.95, .085, .16, .135, .08),
  }
  const rings = new Map<string, BufferGeometry>()
  const ring = (radius: number, tube: number) => {
    const key = `${radius}/${tube}`
    let g = rings.get(key)
    if (!g) {
      g = new TorusGeometry(radius, tube, 6, 28).rotateX(Math.PI / 2)
      rings.set(key, g)
    }
    return g
  }

  const batches = new Map<BufferGeometry, Map<Material, Matrix4[]>>()
  const m = new Matrix4(), q = new Quaternion(), dq = new Quaternion(), pos = new Vector3(), scl = new Vector3()
  const dv = new Vector3(), ax = new Vector3(), ay = new Vector3(), az = new Vector3(), tmp = new Vector3()
  function add(geometry: BufferGeometry, material: Material, matrix: Matrix4) {
    let byMaterial = batches.get(geometry)
    if (!byMaterial) {
      byMaterial = new Map()
      batches.set(geometry, byMaterial)
    }
    let list = byMaterial.get(material)
    if (!list) {
      list = []
      byMaterial.set(material, list)
    }
    list.push(matrix.clone())
  }
  function place(geometry: BufferGeometry, material: Material, x: number, y: number, z: number, sx = 1, sy = 1, sz = 1, rotation: Quaternion | null = null) {
    m.compose(pos.set(x, y, z), rotation ?? q.identity(), scl.set(sx, sy, sz))
    add(geometry, material, m)
  }
  /** Axis-aligned box from its extents (order of each pair does not matter). */
  function box(material: Material, xa: number, xb: number, ya: number, yb: number, za: number, zb: number) {
    place(unitBox, material, (xa + xb) / 2, (ya + yb) / 2, (za + zb) / 2, Math.abs(xb - xa), Math.abs(yb - ya), Math.abs(zb - za))
  }
  function vcyl(material: Material, x: number, y0: number, y1: number, z: number, r: number, geometry = CYL16) {
    place(geometry, material, x, (y0 + y1) / 2, z, 2 * r, y1 - y0, 2 * r)
  }
  function rod(material: Material, a: Vector3, b: Vector3, r: number, geometry = CYL10) {
    dv.subVectors(b, a)
    const len = dv.length()
    dq.setFromUnitVectors(UP, dv.divideScalar(len))
    place(geometry, material, (a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2, 2 * r, len, 2 * r, dq)
  }
  /** A lathe-type part with its local +y along `dir`, origin at `base`. */
  function along(geometry: BufferGeometry, material: Material, base: Vector3, dir: Vector3) {
    dq.setFromUnitVectors(UP, dv.copy(dir).normalize())
    place(geometry, material, base.x, base.y, base.z, 1, 1, 1, dq)
  }
  /** Steel angle from a to b; l1/l2 are the wanted leg directions (orthogonalised against the member). */
  function angle(a: Vector3, b: Vector3, size: number, l1: Vector3, l2: Vector3, material: Material = M.lattice) {
    ay.subVectors(b, a)
    const len = ay.length()
    if (len < 1e-4) return
    ay.divideScalar(len)
    ax.copy(l1).addScaledVector(ay, -l1.dot(ay)).normalize()
    az.copy(l2).addScaledVector(ay, -l2.dot(ay)).addScaledVector(ax, -l2.dot(ax))
    if (az.lengthSq() < 1e-6) az.crossVectors(ax, ay)
    az.normalize()
    if (tmp.crossVectors(ax, ay).dot(az) < 0) {
      tmp.copy(ax)
      ax.copy(az)
      az.copy(tmp)
    }
    const cx = (a.x + b.x) / 2, cy = (a.y + b.y) / 2, cz = (a.z + b.z) / 2
    m.set(
      ax.x * size, ay.x * len, az.x * size, cx,
      ax.y * size, ay.y * len, az.y * size, cy,
      ax.z * size, ay.z * len, az.z * size, cz,
      0, 0, 0, 1,
    )
    add(ANGLE, material, m)
  }

  // Merged static geometry (concrete, gravel, fence fabric, conductors); part boxes kept for inspection.
  const concreteParts: BufferGeometry[] = [], gravelParts: BufferGeometry[] = [], fabricParts: BufferGeometry[] = []
  const concreteBoxes: Box3[] = [], gravelBoxes: Box3[] = [], fabricBoxes: Box3[] = []
  function slab(list: BufferGeometry[], boxes: Box3[], x0: number, x1: number, y0: number, y1: number, z0: number, z1: number, tile: number) {
    const g = new BoxGeometry(Math.abs(x1 - x0), Math.abs(y1 - y0), Math.abs(z1 - z0))
    g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    list.push(projectSurface(g, tile))
    boxes.push(new Box3(v(Math.min(x0, x1), Math.min(y0, y1), Math.min(z0, z1)), v(Math.max(x0, x1), Math.max(y0, y1), Math.max(z0, z1))))
  }
  const concrete = (x0: number, x1: number, y0: number, y1: number, z0: number, z1: number) => slab(concreteParts, concreteBoxes, x0, x1, y0, y1, z0, z1, 2.5)
  const gravel = (x0: number, x1: number, y0: number, y1: number, z0: number, z1: number) => slab(gravelParts, gravelBoxes, x0, x1, y0, y1, z0, z1, 4)
  /** Vertical fabric panel along x or z between two plan points. */
  function fabric(xa: number, za: number, xb: number, zb: number, y0: number, y1: number) {
    const len = Math.hypot(xb - xa, zb - za)
    const g = new PlaneGeometry(len, y1 - y0)
    if (Math.abs(zb - za) > Math.abs(xb - xa)) g.rotateY(-Math.PI / 2)
    g.translate((xa + xb) / 2, (y0 + y1) / 2, (za + zb) / 2)
    fabricParts.push(g)
    fabricBoxes.push(new Box3(v(Math.min(xa, xb), y0, Math.min(za, zb)), v(Math.max(xa, xb), y1, Math.max(za, zb))))
  }

  const wires: BufferGeometry[] = [], wireEnds: [Vector3, Vector3][] = []
  /** Flexible conductor between two terminals with a parabolic sag (or a sideways bow for risers). */
  function wire(a: Vector3, b: Vector3, sag: number, r = .016, bow: Vector3 = DOWN) {
    const n = 14, pts: Vector3[] = []
    for (let i = 0; i <= n; i++) {
      const t = i / n
      pts.push(a.clone().lerp(b, t).addScaledVector(bow, 4 * t * (1 - t) * sag))
    }
    const segments = Math.max(8, Math.min(40, Math.ceil(a.distanceTo(b) / 1.1)))
    wires.push(new TubeGeometry(new CatmullRomCurve3(pts), segments, r, 6, false))
    wireEnds.push([a.clone(), b.clone()])
  }

  // ---------- common supports ----------
  function pedestal(x: number, z: number, size: number, ground = PAD, rise = .3) {
    concrete(x - size / 2, x + size / 2, ground - .4, ground + rise, z - size / 2, z + size / 2)
    return ground + rise
  }
  function basePlate(x: number, z: number, half: number, y: number) {
    box(M.galv, x - half, x + half, y, y + .03, z - half, z + half)
    for (const [sx, sz] of SIGNS) vcyl(M.galv, x + sx * (half - .06), y + .03, y + .09, z + sz * (half - .06), .02, CYL6)
    return y + .03
  }
  /** Galvanised pipe column on a concrete pedestal with base plate, gussets and a top plate. */
  function pipeSupport(x: number, z: number, top: number, r: number, ped: number, ground = PAD) {
    const y0 = basePlate(x, z, ped / 2 - .07, pedestal(x, z, ped, ground))
    for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const cx = x + dx * (r + .055), cz = z + dz * (r + .055)
      box(M.galv, cx - (dx ? .075 : .006), cx + (dx ? .075 : .006), y0, y0 + .22, cz - (dz ? .075 : .006), cz + (dz ? .075 : .006))
    }
    vcyl(M.galv, x, y0, top - .025, z, r)
    box(M.galv, x - .22, x + .22, top - .025, top, z - .22, z + .22)
  }
  type Side = '+x' | '-x' | '+z' | '-z'
  /** Outdoor steel enclosure: body, door leaf in a dark seam with two hinges, handle and nameplate, rain hood
   *  over the door, gland plate underneath and (unless null) a conduit down to `conduit`. */
  function cabinet(x0: number, x1: number, y0: number, y1: number, z0: number, z1: number, door: Side, conduit: number | null = PAD) {
    box(M.cabinet, x0, x1, y0, y1, z0, z1)
    const s = door[0] === '+' ? 1 : -1, onX = door[1] === 'x', f = onX ? (s > 0 ? x1 : x0) : (s > 0 ? z1 : z0)
    const ua = onX ? z0 : x0, ub = onX ? z1 : x1, h = y1 - y0
    const pane = (u0: number, u1: number, v0: number, v1: number, o0: number, o1: number, material: Material) =>
      onX ? box(material, f + s * o0, f + s * o1, v0, v1, u0, u1) : box(material, u0, u1, v0, v1, f + s * o0, f + s * o1)
    pane(ua + .012, ub - .012, y0 + .012, y1 - .012, 0, .004, M.dark)
    pane(ua + .025, ub - .025, y0 + .025, y1 - .025, .004, .014, M.cabinet)
    for (const k of [.2, .8]) pane(ua + .004, ua + .03, y0 + h * k - .035, y0 + h * k + .035, 0, .028, M.galv)
    pane(ub - .07, ub - .045, y0 + h * .5 - .06, y0 + h * .5 + .06, .014, .04, M.dark)
    const um = (ua + ub) / 2, pw = Math.min(.08, (ub - ua) * .3)
    pane(um - pw, um + pw, y0 + h * .8, y0 + h * .8 + Math.min(.05, h * .12), .014, .017, M.plate)
    const o = (side: Side) => (door === side ? .05 : .02)
    box(M.cabinet, x0 - o('-x'), x1 + o('+x'), y1, y1 + .025, z0 - o('-z'), z1 + o('+z'))
    box(M.galv, x0 + .02, x1 - .02, y0 - .015, y0, z0 + .02, z1 - .02)
    if (conduit !== null) vcyl(M.galv, (x0 + x1) / 2, conduit, y0 - .015, (z0 + z1) / 2, .025, CYL10)
  }

  // ---------- lattice steel ----------
  function latticeColumn(cx: number, cz: number, y0: number, y1: number, w0: number, w1: number) {
    const chord = .1, brace = .06, inset = .04
    const at = (sx: number, sz: number, y: number, k = 0) => {
      const w = (w0 + (w1 - w0) * (y - y0) / (y1 - y0)) / 2 - k
      return v(cx + sx * w, y, cz + sz * w)
    }
    for (const [sx, sz] of SIGNS) angle(at(sx, sz, y0), at(sx, sz, y1), chord, v(-sx, 0, 0), v(0, 0, -sz))
    const n = Math.max(2, Math.round((y1 - y0) / 1.15))
    for (let f = 0; f < 4; f++) {
      const [ax0, az0] = SIGNS[f], [bx0, bz0] = SIGNS[(f + 1) % 4]
      const inward = v(-(ax0 + bx0) / 2, 0, -(az0 + bz0) / 2)
      for (let i = 0; i <= n; i++) {
        const ya = y0 + (y1 - y0) * i / n, yb = y0 + (y1 - y0) * (i + 1) / n
        const pa = at(ax0, az0, ya, inset), pb = at(bx0, bz0, ya, inset)
        if (i > 0) angle(pa, pb, brace, inward, UP)
        if (i < n) {
          angle(pa, at(bx0, bz0, yb, inset), brace, inward, UP)
          angle(pb, at(ax0, az0, yb, inset), brace, inward, UP)
        }
      }
    }
  }
  /** Rectangular lattice truss along z (four chords, Warren webs on every face). */
  function latticeBeam(x: number, yb: number, yt: number, z0: number, z1: number, w: number) {
    const chord = .09, brace = .055, k = .035, Z = v(0, 0, 1)
    for (const sx of [-1, 1]) for (const top of [false, true]) {
      angle(v(x + sx * w / 2, top ? yt : yb, z0), v(x + sx * w / 2, top ? yt : yb, z1), chord, v(-sx, 0, 0), v(0, top ? -1 : 1, 0))
    }
    const n = Math.max(2, Math.round((z1 - z0) / 1.05))
    const xl = x - w / 2 + k, xr = x + w / 2 - k, lo = yb + k, hi = yt - k
    for (let i = 0; i <= n; i++) {
      const z = z0 + (z1 - z0) * i / n, zn = z0 + (z1 - z0) * (i + 1) / n
      for (const sx of [-1, 1]) angle(v(x + sx * (w / 2 - k), lo, z), v(x + sx * (w / 2 - k), hi, z), brace, v(-sx, 0, 0), Z)
      angle(v(xl, lo, z), v(xr, lo, z), brace, UP, Z)
      angle(v(xl, hi, z), v(xr, hi, z), brace, DOWN, Z)
      if (i === n) continue
      const flip = i % 2 === 0
      for (const sx of [-1, 1]) {
        const xs = x + sx * (w / 2 - k)
        angle(v(xs, flip ? lo : hi, z), v(xs, flip ? hi : lo, zn), brace, v(-sx, 0, 0), Z)
      }
      angle(v(flip ? xl : xr, lo, z), v(flip ? xr : xl, lo, zn), brace, UP, X)
      angle(v(flip ? xl : xr, hi, z), v(flip ? xr : xl, hi, zn), brace, DOWN, X)
    }
  }
  /** Earth-wire peak on a column top; returns the clamp point. */
  function earthPeak(cx: number, cz: number, y0: number, w: number) {
    const top = y0 + PEAK
    for (const [sx, sz] of SIGNS) angle(v(cx + sx * w / 2, y0, cz + sz * w / 2), v(cx + sx * .06, top, cz + sz * .06), .08, v(-sx, 0, 0), v(0, 0, -sz))
    for (const f of [.33, .66]) {
      const y = y0 + PEAK * f, h = w / 2 + (.06 - w / 2) * f - .03
      for (let i = 0; i < 4; i++) {
        const [sx, sz] = SIGNS[i], [tx, tz] = SIGNS[(i + 1) % 4]
        angle(v(cx + sx * h, y, cz + sz * h), v(cx + tx * h, y, cz + tz * h), .05, v(-(sx + tx) / 2, 0, -(sz + tz) / 2), UP)
      }
    }
    box(M.galv, cx - .1, cx + .1, top - .06, top + .1, cz - .1, cz + .1)
    vcyl(M.galv, cx, top + .1, top + .5, cz, .015, CYL6)
    return v(cx, top + .1, cz)
  }
  /** Lattice gantry along z at x: columns at `legs`, continuous beam on top, earth-wire peaks. */
  function gantry(x: number, legs: number[]) {
    const peaks: Vector3[] = []
    for (const z of legs) {
      const y0 = basePlate(x, z, .65, pedestal(x, z, 1.5))
      latticeColumn(x, z, y0, BEAM_Y1, 1.1, BEAM_W)
      peaks.push(earthPeak(x, z, BEAM_Y1, BEAM_W))
    }
    latticeBeam(x, BEAM_Y0, BEAM_Y1, legs[0], legs[legs.length - 1], BEAM_W)
    for (let i = 1; i < peaks.length; i++) wire(peaks[i - 1], peaks[i], .25, .006)
  }
  /** Tension string (11 cap-and-pin discs) from a plate on the beam face toward `toward`; returns the clamp end. */
  function deadEnd(face: number, z: number, side: number, toward: Vector3) {
    box(M.galv, face, face + side * .02, BEAM_Y0 + .02, BEAM_Y0 + .22, z - .08, z + .08)
    const a = v(face + side * .02, BEAM_Y0 + .12, z)
    const dir = toward.clone().sub(a).normalize(), back = dir.clone().negate()
    const at = (s: number) => a.clone().addScaledVector(dir, s)
    rod(M.galv, a, at(.18), .018)
    for (let i = 0; i < 11; i++) along(DISC, M.glass, at(.18 + (i + 1) * .146), back)
    const c0 = at(.18 + 11 * .146), end = at(.18 + 11 * .146 + .38)
    rod(M.alu, c0, end, .045)
    return end
  }

  // ---------- switchyard equipment ----------
  /** Surge arrester (two porcelain units, grading ring, insulating base, surge counter). */
  function arrester(x: number, z: number) {
    const top = 29.75
    pipeSupport(x, z, top, .12, .6)
    vcyl(M.dark, x, top, top + .1, z, .12)
    vcyl(M.alu, x, top + .1, top + .15, z, .14)
    place(INS.arrester, M.porcelainGrey, x, 29.9, z)
    vcyl(M.alu, x, 30.85, 30.9, z, .12)
    place(INS.arrester, M.porcelainGrey, x, 30.9, z)
    vcyl(M.alu, x, 31.85, 31.93, z, .12)
    place(ring(.36, .02), M.alu, x, 31.62, z)
    for (let k = 0; k < 3; k++) {
      const c = Math.cos(k * 2.094), s = Math.sin(k * 2.094)
      rod(M.alu, v(x + .1 * c, 31.88, z + .1 * s), v(x + .36 * c, 31.62, z + .36 * s), .01, CYL6)
    }
    box(M.alu, x - .05, x + .05, 31.93, 32, z - .05, z + .05)
    // Surge counter: round meter on a bracket clamped to the support, glass dial, earth lead in and out.
    box(M.galv, x - .03, x + .03, 28.42, 28.82, z - .14, z - .12)
    rod(M.cabinet, v(x, 28.62, z - .14), v(x, 28.62, z - .22), .08, CYL16)
    rod(M.glass, v(x, 28.62, z - .22), v(x, 28.62, z - .228), .062, CYL16)
    rod(M.dark, v(x, 28.62, z - .228), v(x + .04, 28.66, z - .232), .004, CYL6)
    rod(M.alu, v(x, 29.87, z - .14), v(x, 28.75, z - .17), .008, CYL6)
    rod(M.alu, v(x, 28.5, z - .17), v(x, PAD + .3, z - .17), .008, CYL6)
    return v(x, 32, z)
  }
  /** Oil-paper current transformer, head type, primary pads P1/P2 along x. */
  function currentTransformer(x: number, z: number) {
    const top = 29.55, hy = 32.52
    pipeSupport(x, z, top, .14, .7)
    vcyl(M.equipment, x, top, 30.1, z, .3, CYL24)
    cabinet(x - .18, x + .18, 29.62, 29.98, z - .5, z - .3, '-z')
    vcyl(M.alu, x, 30.1, 30.15, z, .22)
    place(INS.ct, M.porcelain, x, 30.15, z)
    vcyl(M.alu, x, 32.15, 32.2, z, .22)
    rod(M.equipment, v(x - .5, hy, z), v(x + .5, hy, z), .32, CYL24)
    for (const s of [-1, 1]) {
      place(SPHERE, M.equipment, x + s * .5, hy, z, .24, .64, .64)
      box(M.alu, x + s * .61, x + s * .68, hy - .07, hy + .07, z - .07, z + .07)
    }
    vcyl(M.alu, x, 32.8, 33.04, z, .2, CYL24)
    place(SPHERE, M.alu, x, 33.04, z, .4, .14, .4)
    return [v(x - .68, hy, z), v(x + .68, hy, z)]
  }
  /** SF6 live-tank breaker: three T-head poles, grading capacitors, one spring mechanism for all poles. */
  function breaker(x: number, zs: number[]) {
    const ends: Vector3[][] = []
    const hy = 32.13
    for (const z of zs) {
      const y0 = basePlate(x, z, .33, pedestal(x, z, .8))
      box(M.galv, x - .14, x + .14, y0, 29.87, z - .14, z + .14)
      box(M.galv, x - .25, x + .25, 29.87, 29.9, z - .25, z + .25)
      box(M.alu, x - .21, x + .21, 29.9, 30.22, z - .21, z + .21)
      box(M.alu, x - .06, x + .06, 29.98, 30.12, z + .21, z + .28)
      vcyl(M.alu, x, 30.22, 30.27, z, .2)
      place(INS.cbSupport, M.porcelain, x, 30.27, z)
      vcyl(M.alu, x, 31.87, 31.92, z, .2)
      box(M.alu, x - .25, x + .25, 31.92, 32.34, z - .21, z + .21)
      for (const s of [-1, 1]) {
        along(INS.cbChamber, M.porcelain, v(x + s * .25, hy, z), v(s, 0, 0))
        rod(M.alu, v(x + s * 1.35, hy, z), v(x + s * 1.49, hy, z), .17, CYL24)
        box(M.alu, x + s * 1.36, x + s * 1.48, 32.29, 32.38, z - .05, z + .05)
        along(INS.capacitor, M.porcelain, v(x + s * .28, 31.8, z), v(s, 0, 0))
        rod(M.alu, v(x + s * 1.23, 31.8, z), v(x + s * 1.4, 31.8, z), .05)
        rod(M.alu, v(x + s * .27, 31.75, z), v(x + s * .27, 31.93, z), .02, CYL6)
        rod(M.alu, v(x + s * 1.38, 31.8, z), v(x + s * 1.38, 31.97, z), .02, CYL6)
      }
      ends.push([v(x - 1.42, 32.38, z), v(x + 1.42, 32.38, z)])
    }
    for (let i = 1; i < zs.length; i++) rod(M.galv, v(x, 30.06, zs[i - 1] + .21), v(x, 30.06, zs[i] - .21), .03)
    const zm = zs[1]
    // Spring operating mechanism: cabinet with a viewing window on the charge indicator and the counter.
    cabinet(x + .14, x + .74, 28, 29.5, zm - .45, zm + .45, '+x')
    box(M.dark, x + .754, x + .758, 29, 29.22, zm - .2, zm + .05)
    box(M.glass, x + .758, x + .762, 29.03, 29.19, zm - .17, zm + .02)
    for (let k = 0; k < 5; k++) box(M.dark, x + .754, x + .76, 28.2 + k * .06, 28.22 + k * .06, zm - .25, zm + .1)
    vcyl(M.galv, x + .2, 29.5, 29.9, zm, .03)
    return ends
  }
  /** Centre-break disconnector pole: two rotating posts on a frame, blades closed; optional earthing switch. */
  function disconnector(xa: number, xb: number, z: number, earth: 'a' | 'b' | null, mech: boolean) {
    const top = 29.55
    for (const x of [xa, xb]) pipeSupport(x, z, top, .11, .6)
    box(M.galv, xa - .3, xb + .3, top, top + .2, z - .22, z + .22)
    const heads: Vector3[] = []
    for (const x of [xa, xb]) {
      vcyl(M.galv, x, 29.75, 29.9, z, .13)
      vcyl(M.alu, x, 29.9, 29.95, z, .11)
      place(INS.dsPost, M.porcelain, x, 29.95, z)
      vcyl(M.alu, x, 31.45, 31.5, z, .11)
      box(M.alu, x - .14, x + .14, 31.5, 31.66, z - .11, z + .11)
      box(M.alu, x - .05, x + .05, 31.66, 31.74, z - .05, z + .05)
      heads.push(v(x, 31.74, z))
    }
    const mid = (xa + xb) / 2
    rod(M.alu, v(xa, 31.6, z), v(mid - .1, 31.6, z), .035)
    rod(M.alu, v(xb, 31.6, z), v(mid + .1, 31.6, z), .035)
    box(M.alu, mid - .14, mid + .14, 31.55, 31.66, z - .06, z + .06)
    if (earth) {
      const xe = earth === 'a' ? xa : xb, se = earth === 'a' ? -1 : 1, hx = xe + se * .3
      box(M.galv, hx - .07, hx + .07, 29.75, 29.9, z + .15, z + .3)
      rod(M.alu, v(hx, 29.84, z + .28), v(hx - se * 1.55, 29.84, z + .28), .03)
      box(M.galv, hx - se * 1.55 - .05, hx - se * 1.55 + .05, 29.75, 29.82, z + .22, z + .34)
      box(M.alu, xe - .04, xe + .04, 31.52, 31.6, z + .11, z + .25)
      cabinet(xe - .2, xe + .2, 28.2, 28.75, z + .11, z + .35, '+z')
    }
    if (mech) {
      cabinet(xa - .22, xa + .22, 28.2, 28.95, z - .45, z - .11, '-z')
      vcyl(M.galv, xa, 28.95, top, z - .2, .025)
      // Manual operating handle on the drive (crank stowed in its clips).
      rod(M.dark, v(xa + .23, 28.5, z - .3), v(xa + .33, 28.5, z - .3), .012, CYL6)
      rod(M.dark, v(xa + .33, 28.42, z - .3), v(xa + .33, 28.62, z - .3), .015, CYL6)
    }
    return heads
  }
  /** Capacitive voltage transformer: EMU tank, two capacitor units, grading ring. */
  function cvt(x: number, z: number) {
    const top = 29.45
    pipeSupport(x, z, top, .14, .75)
    // Electromagnetic unit tank: bolted top flange, oil sight glass, nameplate, drain valve, earth stud.
    box(M.equipment, x - .35, x + .35, top, 30.2, z - .3, z + .3)
    box(M.equipment, x - .38, x + .38, 30.2, 30.25, z - .33, z + .33)
    for (let k = -3; k <= 3; k++) for (const s of [-1, 1]) {
      vcyl(M.dark, x + k * .11, 30.25, 30.27, z + s * .31, .012, CYL6)
      vcyl(M.dark, x + s * .36, 30.25, 30.27, z + k * .09, .012, CYL6)
    }
    box(M.dark, x + .35, x + .36, 29.92, 30.12, z - .06, z + .06)
    box(M.glass, x + .36, x + .365, 29.95, 30.09, z - .04, z + .04)
    box(M.plate, x - .36, x - .35, 29.75, 29.9, z - .12, z + .12)
    rod(M.galv, v(x + .35, 29.56, z + .18), v(x + .45, 29.56, z + .18), .02, CYL10)
    box(M.dark, x + .45, x + .47, 29.52, 29.6, z + .15, z + .21)
    rod(M.galv, v(x - .35, 29.55, z - .2), v(x - .42, 29.55, z - .2), .015, CYL6)
    cabinet(x - .15, x + .15, 29.6, 29.95, z - .48, z - .3, '-z')
    vcyl(M.alu, x, 30.25, 30.3, z, .2)
    place(INS.cvt, M.porcelainGrey, x, 30.3, z)
    vcyl(M.alu, x, 31.6, 31.66, z, .2)
    place(INS.cvt, M.porcelainGrey, x, 31.66, z)
    vcyl(M.alu, x, 32.96, 33.12, z, .18)
    place(ring(.32, .025), M.alu, x, 32.98, z)
    for (let k = 0; k < 3; k++) {
      const c = Math.cos(k * 2.094 + .5), s = Math.sin(k * 2.094 + .5)
      rod(M.alu, v(x + .17 * c, 33.04, z + .17 * s), v(x + .32 * c, 32.98, z + .32 * s), .012, CYL6)
    }
    box(M.alu, x - .05, x + .05, 33.12, 33.2, z - .05, z + .05)
    return v(x, 33.2, z)
  }
  function busSupport(x: number, z: number) {
    pipeSupport(x, z, 33.5, .17, .9)
    vcyl(M.alu, x, 33.5, 33.55, z, .16)
    place(INS.busPost, M.porcelain, x, 33.55, z)
    vcyl(M.alu, x, 35.3, 35.35, z, .16)
    box(M.alu, x - .12, x + .12, 35.35, BUS_Y, z - .12, z + .12)
  }
  /** T-clamp on the bus tube; returns the riser end under it. */
  function busTee(x: number, z: number) {
    box(M.alu, x - .1, x + .1, BUS_Y - .1, BUS_Y + .09, z - .08, z + .08)
    return v(x, BUS_Y - .1, z)
  }

  // ---------- transformer yard: oil pit, rails, fire walls ----------
  const pit = { x0: 126.4, x1: 139.6, z0: 74.5, z1: 85.5 }
  concrete(125.6, pit.x0, YARD - 1, 33.6, 74.25, 85.75)
  concrete(pit.x1, 140.4, YARD - 1, 33.6, 74.25, 85.75)
  for (const [za, zb] of [[74.25, pit.z0], [pit.z1, 85.75]]) concrete(pit.x0, pit.x1, YARD - 1, YARD + .15, za, zb)
  gravel(pit.x0, pit.x1, YARD - 1, YARD - .05, pit.z0, pit.z1)
  for (const x of RAILS) {
    concrete(x - .3, x + .3, YARD - .8, YARD + .6, pit.z0, pit.z1)
    box(M.steel, x - .035, x + .035, YARD + .6, YARD + .75, pit.z0 + .2, pit.z1 - .2)
    for (const z of [pit.z0 + .3, pit.z1 - .3]) box(M.steel, x - .12, x + .12, YARD + .6, YARD + .95, z - .1, z + .1)
  }

  // ---------- main transformer ----------
  const T = TANK
  for (const x of RAILS) box(M.steel, x - .16, x + .16, YARD + .75, T.y0, T.z0 - .1, T.z1 + .1)
  for (const z of [T.z0, T.z1 - .25]) box(M.tank, T.x0 + .1, T.x1 - .1, YARD + .85, T.y0, z, z + .25)
  box(M.tank, T.x0, T.x1, T.y0, T.y1, T.z0, T.z1)
  box(M.tank, T.x0 - .08, T.x1 + .08, T.y0, T.y0 + .14, T.z0 - .08, T.z1 + .08)
  box(M.tank, T.x0 - .1, T.x1 + .1, T.y1 - .1, T.y1 + .05, T.z0 - .1, T.z1 + .1)
  box(M.tank, T.x0 - .02, T.x1 + .02, T.y1 + .05, COVER, T.z0 - .02, T.z1 + .02)
  for (let x = T.x0 - .05; x <= T.x1 + .05; x += .18) for (const z of [T.z0 - .05, T.z1 + .05]) vcyl(M.galv, x, T.y1 + .05, T.y1 + .09, z, .016, CYL6)
  for (let z = T.z0 + .13; z <= T.z1 - .1; z += .18) for (const x of [T.x0 - .05, T.x1 + .05]) vcyl(M.galv, x, T.y1 + .05, T.y1 + .09, z, .016, CYL6)
  for (const [sx, sz] of SIGNS) {
    const x = sx < 0 ? T.x0 + .3 : T.x1 - .3, z = sz < 0 ? T.z0 + .2 : T.z1 - .2
    box(M.tank, x - .06, x + .06, COVER, COVER + .2, z - .02, z + .02)
    box(M.tank, sx < 0 ? T.x0 - .2 : T.x1, sx < 0 ? T.x0 : T.x1 + .2, T.y0 + .14, T.y0 + .3, z - .15, z + .15)
  }
  // Vertical stiffeners: south face regularly, north face between radiator elements, east end.
  for (let x = T.x0 + .45; x < T.x1 - .2; x += .83) box(M.tank, x - .07, x + .07, T.y0 + .14, T.y1 - .1, T.z0 - .13, T.z0)
  const RAD_X = [129.95, 131.35, 132.75, 134.15, 135.55]
  for (const x of [130.65, 132.05, 133.45, 134.85, 136.4]) box(M.tank, x - .07, x + .07, T.y0 + .14, T.y1 - .1, T.z1, T.z1 + .13)
  for (const z of [78.9, 81.1]) box(M.tank, T.x1, T.x1 + .13, T.y0 + .14, T.y1 - .1, z - .07, z + .07)
  // Radiator elements (24 fins each) on top/bottom headers, ONAF fans hung underneath.
  const FIN = { z0: 82, z1: 82.52, y0: 26.95, y1: 29.75 }
  for (const xc of RAD_X) {
    for (let i = 0; i < 24; i++) {
      const x = xc + (i - 11.5) * .048
      box(M.tank, x - .006, x + .006, FIN.y0, FIN.y1, FIN.z0, FIN.z1)
    }
    for (const y of [29.79, 26.91]) {
      rod(M.tank, v(xc - .58, y, 82.08), v(xc + .58, y, 82.08), .045)
      rod(M.tank, v(xc, y, T.z1), v(xc, y, 82.08), .07, CYL16)
      box(M.galv, xc - .09, xc + .09, y - .09, y + .09, 81.76, 81.88)
    }
    vcyl(M.tank, xc, 26.43, 26.65, 82.28, .38, CYL24)
    vcyl(M.dark, xc, 26.41, 26.43, 82.28, .36, CYL24)
    vcyl(M.dark, xc, 26.3, 26.41, 82.28, .1)
    for (let k = -2; k <= 2; k++) { // wire fan guard
      const c = Math.sqrt(.36 ** 2 - (k * .14) ** 2)
      box(M.galv, xc + k * .14 - .005, xc + k * .14 + .005, 26.395, 26.405, 82.28 - c, 82.28 + c)
      box(M.galv, xc - c, xc + c, 26.385, 26.395, 82.28 + k * .14 - .005, 82.28 + k * .14 + .005)
    }
    for (const s of [-1, 1]) box(M.galv, xc + s * .3 - .015, xc + s * .3 + .015, 26.65, 26.87, 82.04, 82.12)
  }
  // HV bushings (170 kV OIP, porcelain) with arcing horns, and the neutral bushing.
  const hvTerminals: Vector3[] = []
  for (const x of HV_X) {
    vcyl(M.tank, x, COVER, COVER + .55, HV_Z, .28, CYL24)
    vcyl(M.tank, x, COVER + .55, COVER + .6, HV_Z, .33, CYL24)
    vcyl(M.alu, x, 31, 31.35, HV_Z, .19, CYL24)
    place(INS.bushing, M.porcelain, x, 31.35, HV_Z)
    vcyl(M.alu, x, 34.45, 34.8, HV_Z, .17, CYL24)
    place(SPHERE, M.alu, x, 34.8, HV_Z, .34, .16, .34)
    vcyl(M.alu, x, 34.86, HV_TOP, HV_Z, .045)
    hvTerminals.push(v(x, HV_TOP, HV_Z))
    const lo = [v(x, 31.25, HV_Z + .19), v(x, 31.25, HV_Z + .55), v(x, 32.25, HV_Z + .55)]
    const hi = [v(x, 34.6, HV_Z + .17), v(x, 34.6, HV_Z + .55), v(x, 33.25, HV_Z + .55)]
    for (const horn of [lo, hi]) for (let i = 1; i < 3; i++) rod(M.galv, horn[i - 1], horn[i], .012, CYL6)
  }
  vcyl(M.tank, 136.3, COVER, 30.7, HV_Z, .16)
  place(INS.neutral, M.porcelain, 136.3, 30.7, HV_Z)
  vcyl(M.alu, 136.3, 31.7, 31.82, HV_Z, .1)
  vcyl(M.alu, 136.3, 31.82, 31.92, HV_Z, .035)
  // Conservator on two A-brackets, oil gauge, Buchholz relay pipe, breather down the west end.
  const CON = { x0: 130, x1: 135.2, y: 33.05, z: 80, r: .45 }
  rod(M.tank, v(CON.x0, CON.y, CON.z), v(CON.x1, CON.y, CON.z), CON.r, CYL24)
  for (const x of [CON.x0, CON.x1]) place(SPHERE, M.tank, x, CON.y, CON.z, .3, CON.r * 2, CON.r * 2)
  rod(M.cabinet, v(CON.x1 + .13, CON.y, CON.z), v(CON.x1 + .19, CON.y, CON.z), .12)
  for (const x of [130.7, 134.5]) {
    box(M.tank, x - .08, x + .08, 32.52, 32.66, CON.z - .3, CON.z + .3)
    for (const s of [-1, 1]) {
      rod(M.tank, v(x, COVER, CON.z + s * .55), v(x, 32.53, CON.z + s * .2), .04)
      box(M.tank, x - .08, x + .08, COVER, COVER + .02, CON.z + s * .55 - .08, CON.z + s * .55 + .08)
    }
  }
  vcyl(M.tank, 131.8, COVER, 31.46, 79.65, .045)
  // Buchholz relay: flanged body, inspection window, terminal box lid, test cock.
  vcyl(M.tank, 131.8, 31.46, 31.5, 79.65, .075)
  box(M.equipment, 131.69, 131.91, 31.5, 31.66, 79.55, 79.75)
  box(M.dark, 131.68, 131.69, 31.53, 31.63, 79.6, 79.7)
  box(M.glass, 131.675, 131.68, 31.545, 31.615, 79.615, 79.685)
  box(M.dark, 131.71, 131.89, 31.66, 31.69, 79.57, 79.73)
  vcyl(M.galv, 131.86, 31.69, 31.76, 79.6, .012, CYL6)
  rod(M.tank, v(131.8, 31.6, 79.65), v(132.6, 32.64, 79.85), .045)
  const breather = [v(130.25, 32.66, 80.38), v(130.25, 32.66, 81.25), v(129.08, 32.66, 81.25), v(129.08, 28.3, 81.25)]
  for (let i = 1; i < breather.length; i++) rod(M.tank, breather[i - 1], breather[i], .025, CYL6)
  vcyl(M.silica, 129.08, 27.6, 28.3, 81.25, .09)
  box(M.tank, 129.08, T.x0, 27.9, 28, 81.2, 81.3)
  // OLTC compartment, motor drive unit and its shaft, OLTC pipe to the conservator.
  box(M.tank, 128.5, T.x0, 26.6, 29.9, 79, 80.6)
  box(M.tank, 128.45, T.x0, 29.9, 30, 78.95, 80.65)
  // Bolted inspection cover on the OLTC compartment's north face, lifting lugs on its lid.
  box(M.tank, 128.58, 129.17, 26.85, 29.6, 80.6, 80.63)
  for (let y = 26.95; y < 29.55; y += .2) for (const x of [128.62, 129.13]) rod(M.dark, v(x, y, 80.63), v(x, y, 80.65), .012, CYL6)
  for (const x of [128.75, 129]) for (const y of [26.89, 29.56]) rod(M.dark, v(x, y, 80.63), v(x, y, 80.65), .012, CYL6)
  for (const z of [79.2, 80.4]) box(M.tank, 128.7, 128.74, 30, 30.12, z - .05, z + .05)
  cabinet(128.2, 128.5, 27.1, 28.5, 79.3, 80.3, '-x', YARD - .05)
  box(M.galv, 128.3, 128.5, 29.82, 30, 79.72, 79.88)
  vcyl(M.galv, 128.38, 28.5, 29.82, 79.8, .02)
  rod(M.tank, v(128.9, 30, 79.8), v(130.1, 32.66, 79.8), .04)
  // Marshalling cabinet on the east end, conduit into the pit; tank earthing straps.
  cabinet(T.x1, T.x1 + .45, 26.9, 28.5, 79.4, 80.6, '+x', null)
  vcyl(M.galv, T.x1 + .25, YARD - .05, 26.885, 80, .05)
  box(M.galv, T.x0 - .13, T.x0 - .08, YARD - .05, T.y0 + .15, 78.55, 78.62)
  box(M.galv, T.x1 + .08, T.x1 + .13, YARD - .05, T.y0 + .15, 81.38, 81.45)

  // ---------- isolated-phase bus ducts from the hall wall onto the LV turrets ----------
  box(M.galv, 131.2, 134.8, 31.9, 33.5, HALL_WALL, HALL_WALL + .04)
  for (let x = 131.32; x < 134.75; x += .3) for (const y of [31.98, 33.42]) rod(M.dark, v(x, y, HALL_WALL + .04), v(x, y, HALL_WALL + .065), .014, CYL6)
  for (let y = 32.2; y < 33.3; y += .3) for (const x of [131.28, 134.72]) rod(M.dark, v(x, y, HALL_WALL + .04), v(x, y, HALL_WALL + .065), .014, CYL6)
  for (const x of LV_X) {
    vcyl(M.tank, x, COVER, COVER + .15, LV_Z, .36, CYL24)
    vcyl(M.alu, x, COVER + .15, 30.83, LV_Z, .3, CYL24)
    for (const y of [30.6, 30.7, 30.8]) vcyl(M.alu, x, y - .02, y + .02, LV_Z, .34, CYL24)
    vcyl(M.alu, x, 30.83, IPB_Y, LV_Z, .31, CYL24)
    place(SPHERE, M.alu, x, IPB_Y, LV_Z, .62, .62, .62)
    rod(M.alu, v(x, IPB_Y, HALL_WALL + .04), v(x, IPB_Y, LV_Z), .31, CYL24)
    for (const z of [70.5, 73.5, 76.5]) rod(M.alu, v(x, IPB_Y, z - .03), v(x, IPB_Y, z + .03), .35, CYL24)
  }
  for (const z of [71, 73.7]) {
    for (const x of [131.1, 134.9]) {
      const y0 = pedestal(x, z, .6, YARD, .2)
      box(M.galv, x - .1, x + .1, y0, IPB_Y - .51, z - .1, z + .1)
    }
    box(M.galv, 130.9, 135.1, IPB_Y - .51, IPB_Y - .31, z - .1, z + .1)
  }

  // ---------- pad, kerb, trenches, kiosk ----------
  const kerb = [[SY.x0, SY.x1, SY.z0, SY.z0 + .3], [SY.x0, SY.x1, SY.z1 - .3, SY.z1], [SY.x0, SY.x0 + .3, SY.z0 + .3, SY.z1 - .3], [SY.x1 - .3, SY.x1, SY.z0 + .3, SY.z1 - .3]]
  for (const [x0, x1, z0, z1] of kerb) concrete(x0, x1, YARD - .2, PAD + .12, z0, z1)
  gravel(SY.x0 + .3, SY.x1 - .3, PAD - .6, PAD, SY.z0 + .3, SY.z1 - .3)
  /** Cable trench along x or z: two walls and loose cover slabs. */
  function trench(xa: number, za: number, xb: number, zb: number) {
    const alongX = Math.abs(xb - xa) > Math.abs(zb - za), len = alongX ? xb - xa : zb - za
    const c = alongX ? za : xa
    for (const s of [-1, 1]) {
      if (alongX) concrete(xa, xb, PAD - .7, PAD + .1, c + s * .45 - .1, c + s * .45)
      else concrete(c + s * .45 - .1, c + s * .45, PAD - .7, PAD + .1, za, zb)
    }
    const n = Math.round(len / .6), from = alongX ? xa : za
    for (let i = 0; i < n; i++) {
      const a = from + len * i / n + .006, b = from + len * (i + 1) / n - .006
      if (alongX) concrete(a, b, PAD + .1, PAD + .16, c - .45, c + .45)
      else concrete(c - .45, c + .45, PAD + .1, PAD + .16, a, b)
    }
  }
  trench(179, 55.2, 179, 103.15)
  trench(170, 66.6, 178.45, 66.6)
  trench(179.55, 66.6, 187, 66.6)
  trench(179.55, 102.7, 228.5, 102.7)
  // Relay kiosk: sandwich-panel walls with cover strips on a plinth, roof with fascia, gutter and downpipe,
  // steel door in its frame (hinges, lever, danger sign), framed window with sill, bulkhead lamp, name board,
  // two louvres on the west end, a split air-conditioner on wall brackets on the east end, cable gland box over
  // the trench and an earthing bar.
  const K = { x0: 175, x1: 183, z0: 51, z1: 55, y0: PAD + .25, y1: 30.05 }
  concrete(174.8, 183.2, PAD - .3, PAD + .25, 50.8, 55.2)
  box(M.kiosk, K.x0, K.x1, K.y0, K.y1, K.z0, K.z1)
  box(M.roof, 174.85, 183.15, K.y1, 30.2, 50.85, 55.15)
  box(M.roof, 174.82, 183.18, 30.0, 30.25, 55.15, 55.19)
  box(M.roof, 174.85, 183.15, 29.98, 30.08, 55.19, 55.32)
  vcyl(M.roof, 182.95, K.y0, 29.98, 55.26, .04, CYL10)
  for (const y of [28, 29.2]) box(M.roof, 182.92, 182.98, y - .02, y + .02, 55.15, 55.3)
  for (const x of [176, 182]) box(M.roof, x - .02, x + .02, K.y0, K.y1, K.z1, K.z1 + .012)
  for (let x = 176; x < 183; x += 1) box(M.roof, x - .02, x + .02, K.y0, K.y1, K.z0 - .012, K.z0)
  box(M.roof, 176.92, 178.08, K.y0, 29.48, K.z1, K.z1 + .04)
  box(M.equipment, 177, 178, PAD + .3, 29.4, K.z1 + .04, K.z1 + .07)
  for (const y of [27.6, 28.95]) box(M.galv, 177.0, 177.03, y - .05, y + .05, K.z1 + .07, K.z1 + .1)
  box(M.dark, 177.84, 177.9, 28.18, 28.32, K.z1 + .07, K.z1 + .09)
  box(M.dark, 177.74, 177.9, 28.27, 28.3, K.z1 + .09, K.z1 + .12)
  box(M.sign, 177.3, 177.7, 28.75, 29.05, K.z1 + .07, K.z1 + .075)
  box(M.glass, 180.2, 181.6, 28.8, 29.5, K.z1, K.z1 + .02)
  for (const [xa, xb, ya, yb] of [[180.14, 181.66, 29.5, 29.56], [180.14, 181.66, 28.74, 28.8], [180.14, 180.2, 28.8, 29.5], [181.6, 181.66, 28.8, 29.5], [180.88, 180.92, 28.8, 29.5]]) box(M.roof, xa, xb, ya, yb, K.z1, K.z1 + .05)
  box(M.roof, 180.08, 181.72, 28.7, 28.74, K.z1, K.z1 + .1)
  box(M.dark, 177.35, 177.65, 29.58, 29.8, K.z1, K.z1 + .1)
  box(M.lamp, 177.39, 177.61, 29.61, 29.75, K.z1 + .1, K.z1 + .115)
  box(M.plate, 178.35, 179.85, 29.5, 29.82, K.z1, K.z1 + .015)
  for (const [xa, xb, y] of [[178.45, 179.75, 29.72], [178.45, 179.4, 29.6]]) box(M.dark, xa, xb, y - .025, y + .025, K.z1 + .015, K.z1 + .018)
  for (const z of [52.2, 53.8]) {
    box(M.dark, K.x0 - .005, K.x0, 28.3, 29.1, z - .4, z + .4)
    for (const s of [-1, 1]) {
      box(M.roof, K.x0 - .05, K.x0, s > 0 ? 29.06 : 28.3, s > 0 ? 29.1 : 28.34, z - .4, z + .4)
      box(M.roof, K.x0 - .05, K.x0, 28.3, 29.1, s > 0 ? z + .36 : z - .4, s > 0 ? z + .4 : z - .36)
    }
    for (let k = 0; k < 6; k++) box(M.roof, K.x0 - .045, K.x0 - .005, 28.39 + k * .12, 28.42 + k * .12, z - .36, z + .36)
  }
  // Split air-conditioner: casing on brackets, fan behind a wire guard, coil grille, insulated pipes into the wall.
  box(M.kiosk, 183.1, 183.4, 28.6, 29.3, 52.2, 53.2)
  for (const z of [52.35, 53.05]) {
    box(M.galv, K.x1, 183.45, 28.55, 28.6, z - .02, z + .02)
    rod(M.galv, v(K.x1, 28.2, z), v(183.42, 28.56, z), .015, CYL6)
  }
  rod(M.dark, v(183.4, 28.95, 52.55), v(183.41, 28.95, 52.55), .27, CYL24)
  for (let k = -2; k <= 2; k++) {
    const c = Math.sqrt(.27 ** 2 - (k * .1) ** 2)
    box(M.galv, 183.41, 183.416, 28.95 + k * .1 - .004, 28.95 + k * .1 + .004, 52.55 - c, 52.55 + c)
  }
  for (let k = 0; k < 5; k++) box(M.galv, 183.4, 183.406, 28.68, 29.22, 52.9 + k * .06 - .006, 52.9 + k * .06 + .006)
  for (const [y, r] of [[28.7, .025], [28.8, .018]]) rod(M.dark, v(183.1, y, 53.1), v(K.x1, y, 53.1), r, CYL10)
  // Cable gland box over the trench mouth, earthing bar on stand-offs.
  box(M.galv, 178.7, 179.3, K.y0, K.y0 + .22, K.z1, K.z1 + .1)
  for (let k = 0; k < 4; k++) rod(M.dark, v(178.8 + k * .13, K.y0 + .11, K.z1 + .1), v(178.8 + k * .13, K.y0 + .11, K.z1 + .14), .025, CYL10)
  box(M.alu, 175.3, 175.95, K.y0 + .3, K.y0 + .35, K.z1 + .03, K.z1 + .05)
  for (const x of [175.35, 175.9]) box(M.dark, x - .02, x + .02, K.y0 + .29, K.y0 + .36, K.z1, K.z1 + .03)

  // ---------- gantries, busbar ----------
  gantry(GANTRY_W, [BAY_T - 6.5, BAY_T + 6.5])
  gantry(GANTRY_E, [BAY_S - 9, BAY_L - 9, BAY_L + 9])
  for (const x of BUS_X) {
    for (const z of [54, 71, 89, 106]) busSupport(x, z)
    rod(M.alu, v(x, BUS_Y, BUS_Z0), v(x, BUS_Y, BUS_Z1), .06, CYL16)
    for (const z of [BUS_Z0, BUS_Z1]) place(SPHERE, M.alu, x, BUS_Y, z, .2, .2, .2)
  }

  // ---------- transformer bay (z 62): gantry → SA → DS/ES → CT → CB → bus DS ----------
  const tbZ = PHASES.map(dz => BAY_T + dz)
  const tbCb = breaker(186, tbZ)
  tbZ.forEach((z, p) => {
    const clamp = deadEnd(GANTRY_W - BEAM_W / 2, z, -1, hvTerminals[p])
    wire(hvTerminals[p], clamp, .7, .017)
    const sa = arrester(171, z)
    const ds = disconnector(174, 177, z, 'a', p === 1)
    const ct = currentTransformer(181, z)
    const bb = disconnector(BUS_X[p] - 3.2, BUS_X[p], z, null, true)
    wire(clamp, sa, .45)
    wire(sa, ds[0], .12)
    wire(ds[1], ct[0], .2)
    wire(ct[1], tbCb[p][0], .2)
    wire(tbCb[p][1], bb[0], .3)
    wire(bb[1], busTee(BUS_X[p], z), .3, .016, X)
  })
  for (let p = 1; p < 3; p++) rod(M.galv, v(174.2, 29.65, tbZ[p - 1] + .22), v(174.2, 29.65, tbZ[p] - .22), .025)

  // ---------- line bay (z 98): bus DS → CB → CT → DS/ES → CVT → SA → gantry ----------
  const lbZ = PHASES.map(dz => BAY_L + dz)
  const lbCb = breaker(210.5, lbZ)
  const lineAttach: Vector3[] = []
  lbZ.forEach((z, p) => {
    const bb = disconnector(BUS_X[p], BUS_X[p] + 3.2, z, null, true)
    const ct = currentTransformer(215.5, z)
    const ds = disconnector(219, 222.2, z, 'b', p === 1)
    const vt = cvt(225.3, z)
    const sa = arrester(228.2, z)
    const face = GANTRY_E + BEAM_W / 2
    const clamp = deadEnd(face, z, 1, v(face, BEAM_Y0 + .12, z).addScaledVector(LINE_HEADING, 40).add(v(0, -2, 0)))
    lineAttach.push(clamp)
    wire(busTee(BUS_X[p], z), bb[0], .3, .016, X.clone().negate())
    wire(bb[1], lbCb[p][0], .3)
    wire(lbCb[p][1], ct[0], .2)
    wire(ct[1], ds[0], .2)
    wire(ds[1], vt, .2)
    wire(vt, sa, .2)
    wire(sa, clamp, .45)
  })
  for (let p = 1; p < 3; p++) rod(M.galv, v(219.2, 29.65, lbZ[p - 1] + .22), v(219.2, 29.65, lbZ[p] - .22), .025)

  // ---------- fence with gate, outriggers and barbed wire ----------
  const F = { x0: SY.x0 + .15, x1: SY.x1 - .15, z0: SY.z0 + .15, z1: SY.z1 - .15, y0: PAD + .12, top: 29.6 }
  const GATE = { z0: 87, z1: 93 }
  const sides: { a: [number, number]; b: [number, number]; out: [number, number] }[] = [
    { a: [F.x0, F.z0], b: [F.x1, F.z0], out: [0, -1] },
    { a: [F.x1, F.z0], b: [F.x1, F.z1], out: [1, 0] },
    { a: [F.x1, F.z1], b: [F.x0, F.z1], out: [0, 1] },
    { a: [F.x0, F.z1], b: [F.x0, F.z0], out: [-1, 0] },
  ]
  for (const { a, b, out } of sides) {
    const west = out[0] < 0
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.ceil(len / 3)
    const ux = (b[0] - a[0]) / len, uz = (b[1] - a[1]) / len
    for (let i = 0; i < n; i++) {
      const x = a[0] + ux * len * i / n, z = a[1] + uz * len * i / n
      if (west && z > GATE.z0 - .3 && z < GATE.z1 + .3) continue
      const corner = i === 0
      vcyl(M.galv, x, F.y0, F.top, z, corner ? .045 : .03, CYL10)
      rod(M.galv, v(x, F.top - .05, z), v(x + out[0] * .32, F.top + .32, z + out[1] * .32), .012, CYL6)
      if (corner) rod(M.galv, v(x, 29.1, z), v(x + ux * 2.4, F.y0, z + uz * 2.4), .02, CYL6)
      if (i % 8 === 4) {
        const cx = x + out[0] * .04, cz = z + out[1] * .04
        const hx = Math.abs(ux) * .2 + Math.abs(out[0]) * .005, hz = Math.abs(uz) * .2 + Math.abs(out[1]) * .005
        box(M.sign, cx - hx, cx + hx, 28.4, 28.7, cz - hz, cz + hz)
      }
    }
    for (const k of [1, 2, 3]) {
      const o = .32 * k / 3
      rod(M.galv, v(a[0] + out[0] * o, F.top - .05 + o, a[1] + out[1] * o), v(b[0] + out[0] * o, F.top - .05 + o, b[1] + out[1] * o), .004, CYL6)
    }
    const runs: [number, number][][] = west ? [[a, [a[0], GATE.z1]], [[a[0], GATE.z0], b]] : [[a, b]]
    for (const [pa, pb] of runs) {
      fabric(pa[0], pa[1], pb[0], pb[1], F.y0 + .05, 29.45)
      rod(M.galv, v(pa[0], 29.45, pa[1]), v(pb[0], 29.45, pb[1]), .021)
      rod(M.galv, v(pa[0], F.y0 + .08, pa[1]), v(pb[0], F.y0 + .08, pb[1]), .004, CYL6)
    }
  }
  // Double swing gate in the west fence.
  for (const z of [GATE.z0, GATE.z1]) vcyl(M.galv, F.x0, F.y0, 29.75, z, .06)
  for (const [z0, z1] of [[GATE.z0 + .06, 89.97], [90.03, GATE.z1 - .06]]) {
    const corners = [v(F.x0, 27.3, z0), v(F.x0, 27.3, z1), v(F.x0, 29.35, z1), v(F.x0, 29.35, z0)]
    for (let i = 0; i < 4; i++) rod(M.galv, corners[i], corners[(i + 1) % 4], .024)
    rod(M.galv, v(F.x0, 28.3, z0), v(F.x0, 28.3, z1), .016)
    fabric(F.x0, z0, F.x0, z1, 27.3, 29.35)
    box(M.dark, F.x0 - .05, F.x0 + .05, 28.9, 29.05, z0 - .04, z0 + .04)
  }
  box(M.sign, F.x0 - .03, F.x0 - .017, 28.22, 28.52, 88.6, 89)

  // ---------- lighting masts ----------
  for (const [x, z] of [[166.4, 52.4], [166.4, 107.6], [231.8, 52.4], [213, 108.6]]) {
    const y0 = basePlate(x, z, .5, pedestal(x, z, 1.2, PAD, .35))
    place(MAST, M.galv, x, (y0 + 41.8) / 2, z, .32, 41.8 - y0, .32)
    box(M.galv, x - .9, x + .9, 41.6, 41.75, z - .06, z + .06)
    vcyl(M.galv, x, 41.75, 43.8, z, .02, CYL6)
    const yaw = Math.atan2(199 - x, 80 - z)
    const aim = new Quaternion().setFromEuler(new Euler(.55, yaw, 0, 'YXZ'))
    // Floodlights: yoke from the arm, die-cast body with heat-sink fins, front glass, visor, trunnion knobs.
    const sideways = aim.clone().multiply(new Quaternion().setFromEuler(new Euler(0, 0, Math.PI / 2)))
    for (const s of [-.75, .75]) {
      const c = v(x + s, 41.15, z), at = (lx: number, ly: number, lz: number) => v(lx, ly, lz).applyQuaternion(aim).add(c)
      rod(M.galv, v(x + s, 41.6, z), v(x + s, 41.4, z), .025, CYL6)
      box(M.galv, x + s - .31, x + s + .31, 41.37, 41.4, z - .025, z + .025)
      for (const k of [-1, 1]) {
        const p = at(k * .29, 0, 0)
        rod(M.galv, v(x + s + k * .29, 41.38, z), p, .015, CYL6)
        place(CYL10, M.dark, p.x, p.y, p.z, .07, .05, .07, sideways)
      }
      place(unitBox, M.roof, c.x, c.y, c.z, .5, .3, .34, aim)
      for (let k = -2; k <= 2; k++) { const f = at(k * .1, 0, -.2); place(unitBox, M.roof, f.x, f.y, f.z, .015, .26, .08, aim) }
      const lens = at(0, 0, .175), visor = at(0, .16, .22)
      place(unitBox, M.lamp, lens.x, lens.y, lens.z, .44, .24, .02, aim)
      place(unitBox, M.roof, visor.x, visor.y, visor.z, .52, .02, .16, aim)
    }
  }

  // ---------- assemble ----------
  for (const [geometry, byMaterial] of batches) {
    for (const [material, list] of byMaterial) {
      const mesh = new InstancedMesh(geometry, material, list.length)
      for (let i = 0; i < list.length; i++) mesh.setMatrixAt(i, list[i])
      mesh.instanceMatrix.needsUpdate = true
      mesh.castShadow = true
      mesh.receiveShadow = true
      mesh.computeBoundingBox()
      mesh.computeBoundingSphere()
      group.add(mesh)
    }
  }
  const merged = (parts: BufferGeometry[], material: Material, boxes: Box3[] | null, shadow: boolean) => {
    const mesh = new Mesh(mergeGeometries(parts), material)
    mesh.castShadow = shadow
    mesh.receiveShadow = true
    if (boxes) mesh.userData.parts = boxes
    for (const g of parts) g.dispose()
    group.add(mesh)
    return mesh
  }
  merged(concreteParts, M.concrete, concreteBoxes, true)
  merged(gravelParts, M.gravel, gravelBoxes, false)
  merged(fabricParts, M.fence, fabricBoxes, false)
  merged(wires, M.conductor, null, true).userData.wires = wireEnds
  return { group, lineAttach }
}
