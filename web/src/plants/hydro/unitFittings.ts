import {
  BoxGeometry, CatmullRomCurve3, CylinderGeometry, ExtrudeGeometry, Group, InstancedMesh, LatheGeometry, Matrix4, Mesh, Object3D, Quaternion,
  Shape, SphereGeometry, TorusGeometry, TubeGeometry, Vector2, Vector3,
  type BufferGeometry, type Material, type MeshStandardMaterial,
} from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import type { MachinePart } from './parts'
import type { ComponentId } from './components'

type Paint = (color: string) => MeshStandardMaterial
const tau = 2 * Math.PI
const up = new Vector3(0, 1, 0)
export const fittingPaints = ['#d3a72c', '#6d7678']
/** Main inlet valve body half-length and the dismantling joint's length, along the inlet pipe (m). */
export const valveHalf = .6, jointLength = .82

/** One geometry from several: made non-indexed and reduced to position, normal and uv so they merge. */
export function joined(list: BufferGeometry[]) {
  return mergeGeometries(list.map(g => {
    const flat = g.index ? g.toNonIndexed() : g
    for (const name of Object.keys(flat.attributes)) if (!['position', 'normal', 'uv'].includes(name)) flat.deleteAttribute(name)
    return flat
  }))!
}
/** A geometry built centred on the y axis, turned and moved to run from a to b. */
export function spanning(g: BufferGeometry, a: Vector3, b: Vector3) {
  const d = b.clone().sub(a)
  return g.applyMatrix4(new Matrix4().compose(a.clone().add(b).multiplyScalar(.5), new Quaternion().setFromUnitVectors(up, d.normalize()), new Vector3(1, 1, 1)))
}
/** Round bar from a to b. */
export function bar(a: Vector3, b: Vector3, r: number, sides = 12) { return spanning(new CylinderGeometry(r, r, a.distanceTo(b), sides), a, b) }
/** Hex nut or bolt head of width across corners 2r and height h, its axis along y. */
export const hex = (r: number, h: number) => new CylinderGeometry(r, r, h, 6)
/** Rounded rectangle w × h (corner radius c) centred on the origin, for extrusion. */
export function roundedRect(w: number, h: number, c: number) {
  const s = new Shape(), x = w / 2, y = h / 2
  s.moveTo(-x + c, -y); s.lineTo(x - c, -y); s.quadraticCurveTo(x, -y, x, -y + c); s.lineTo(x, y - c); s.quadraticCurveTo(x, y, x - c, y)
  s.lineTo(-x + c, y); s.quadraticCurveTo(-x, y, -x, y - c); s.lineTo(-x, -y + c); s.quadraticCurveTo(-x, -y, -x + c, -y)
  return s
}
/** Plate of a shape, `depth` thick along z and centred on z 0, with a small edge radius. */
export function plate(shape: Shape, depth: number, edge = .004, curves = 8) {
  return new ExtrudeGeometry(shape, { depth: depth - 2 * edge, bevelEnabled: edge > 0, bevelSize: edge, bevelThickness: edge, bevelSegments: 1, curveSegments: curves })
    .translate(0, 0, -depth / 2 + edge)
}
/**
 * Collects detail geometry by component and paint and adds one merged mesh per component and paint: an assembly
 * of many small parts costs one draw call per colour, and each mesh still belongs to one named component
 * (userData.component). `as` sets the component for what is added next.
 */
export function kit(metal: (color: string) => Material, component?: ComponentId) {
  const lists = new Map<string, { component?: ComponentId; color: string; list: BufferGeometry[] }>()
  let current = component
  const entry = (color: string) => {
    const key = `${current ?? ''}|${color}`
    if (!lists.has(key)) lists.set(key, { component: current, color, list: [] })
    return lists.get(key)!
  }
  return {
    as(id: ComponentId) { current = id },
    add(color: string, ...geometry: BufferGeometry[]) { entry(color).list.push(...geometry) },
    /** The geometries collected for a paint (current component), merged (and forgotten). */
    take(color: string) { const { list } = entry(color); lists.delete(`${current ?? ''}|${color}`); return joined(list) },
    flush(parent: Object3D) {
      for (const { component, color, list } of lists.values()) {
        const mesh = new Mesh(joined(list), metal(color))
        if (component) mesh.userData.component = component
        parent.add(mesh)
      }
      lists.clear()
    },
  }
}

/**
 * Where the fittings go: the inlet pipe (bore radius, axis height and offset, valve centre along x), the stator
 * frame's outer radius, the hall floor level and whether the generator is drawn closed (360°) or cut open.
 */
export type FittingLayout = {
  inlet: { r: number; y: number; z: number; valve: number }
  frame: number; floor: number; closed: boolean
}

// Plant fittings around the unit in its hall: the main inlet valve on the penstock and the generator's
// top deck with its railing, access ladder, slip-ring enclosure and terminal box. The hall floor
// (foundation) carries the ladder, so these come only with it. Returns the floor marking.
export function buildUnitFittings(groups: Record<MachinePart, Group>, body: Group, metal: Paint, layout: FittingLayout) {
  const blue = '#5b6d79', steel = '#bfcacb', dark = '#394d57', pipe = '#4f7a5a', yellow = '#d3a72c', frame = '#6b7c84'
  const grey = '#4a4f52', red = '#b5413a', plateColor = '#c9d1d1', actuator = '#3d4a52'
  // Each mesh carries its named component (components.ts); `component` sets it for the pieces that follow.
  let current: ComponentId | undefined
  const component = (id: ComponentId | undefined) => { current = id }
  function put(geometry: BufferGeometry, color: string, parent: Group, x = 0, y = 0, z = 0) {
    const mesh = new Mesh(geometry, metal(color)); mesh.position.set(x, y, z); parent.add(mesh)
    if (current) mesh.userData.component = current
    return mesh
  }
  function lathe(profile: [number, number][], color: string, parent: Group, start = 0, arc = tau, segments = 64) {
    return put(new LatheGeometry(profile.map(([r, y]) => new Vector2(r, y)), segments, start, arc), color, parent)
  }
  function array(parent: Group, geometry: BufferGeometry, color: string, count: number, place: (pose: Object3D, i: number) => void) {
    const pieces = new InstancedMesh(geometry, metal(color), count), pose = new Object3D()
    if (current) pieces.userData.component = current
    for (let i = 0; i < count; i++) { place(pose, i); pose.updateMatrix(); pieces.setMatrixAt(i, pose.matrix) }
    parent.add(pieces); return pieces
  }
  const v = (x: number, y: number, z: number) => new Vector3(x, y, z)

  // Main inlet valve: a butterfly valve bolted between pipe flanges, closed by its counterweight and opened
  // by an oil servomotor; a dismantling joint takes up the gap to the next flange so the valve can be lifted
  // out. A bypass fills the casing before it opens. The pipe runs along +x; its outer side (+z) faces the hall.
  const penstock = groups.penstock, { r: R, y: Y, z: Z, valve: X0 } = layout.inlet
  const L = valveHalf, F = R + .38, down0 = X0 + L
  const miv = kit(metal) // static valve detail, one mesh per component and paint
  component('inlet-valve')
  const valve = lathe([[R, -L], [F, -L], [F, -L + .12], [R + .24, -L + .16], [R + .28, -.28], [R + .3, 0], [R + .28, .28], [R + .24, L - .16],
    [F, L - .12], [F, L], [R, L], [R, -L]], blue, penstock, 0, tau, 96)
  valve.position.set(X0, Y, Z); valve.rotation.z = Math.PI / 2
  for (const side of [-1, 1]) array(penstock, new CylinderGeometry(.05, .05, .08, 6), dark, 32, (p, i) => {
    const a = tau * (i + .5) / 32
    p.position.set(X0 + side * (L - .16), Y + (R + .3) * Math.sin(a), Z + (R + .3) * Math.cos(a)); p.rotation.set(0, 0, Math.PI / 2)
  })
  miv.as('valve-trunnions')
  // Trunnion bearings on the horizontal shaft (the drive side faces the hall): housing, end cover held by cap
  // screws, grease nipple on top.
  for (const side of [-1, 1]) {
    miv.add(blue, bar(v(X0, Y, Z + side * (R + .2)), v(X0, Y, Z + side * (R + .55)), .34, 24))
    miv.add(steel, bar(v(X0, Y, Z + side * (R + .55)), v(X0, Y, Z + side * (R + .6)), .37, 24))
    for (let k = 0; k < 10; k++) {
      const a = tau * (k + .5) / 10
      miv.add(dark, hex(.022, .03).rotateX(Math.PI / 2).translate(X0 + .325 * Math.cos(a), Y + .325 * Math.sin(a), Z + side * (R + .615)))
    }
    miv.add(steel, new CylinderGeometry(.012, .012, .06, 8).translate(X0, Y + .36, Z + side * (R + .38)),
      hex(.02, .02).translate(X0, Y + .35, Z + side * (R + .38)))
  }
  miv.add(dark, bar(v(X0, Y, Z + R + .6), v(X0, Y, Z + R + .95), .28, 24))
  // Lever and counterweight: a cast lever tapering from its hub boss, the weight built from bolted plates with a
  // lifting eye; the servomotor's forked rod end grips the lever pin.
  const leverDir = new Vector3(-Math.sin(.61), Math.cos(.61), 0), hub = new Vector3(X0, Y, Z + R + .78)
  const lever = new Group(); lever.position.copy(hub); lever.rotation.z = .61; penstock.add(lever)
  const arm = kit(metal, 'counterweight')
  const outline = new Shape(); outline.moveTo(.3, 0); outline.lineTo(.16, 2.05); outline.lineTo(-.16, 2.05); outline.lineTo(-.3, 0)
  outline.absarc(0, 0, .3, Math.PI, tau, false)
  arm.add(dark, plate(outline, .22, .012, 16))
  const slab = roundedRect(.8, .62, .06)
  for (let k = 0; k < 5; k++) arm.add(dark, plate(slab, .092, .005).translate(0, 2, -.184 + k * .092))
  for (const [x, y] of [[-.3, -.21], [.3, -.21], [-.3, .21], [.3, .21]]) {
    arm.add(steel, new CylinderGeometry(.022, .022, .52, 10).rotateX(Math.PI / 2).translate(x, 2 + y, 0))
    for (const z of [-.248, .248]) arm.add(steel, hex(.042, .035).rotateX(Math.PI / 2).translate(x, 2 + y, z))
  }
  arm.add(steel, new CylinderGeometry(.035, .04, .04, 12).translate(0, 2.325, 0), new TorusGeometry(.055, .014, 8, 20).translate(0, 2.395, 0))
  arm.flush(lever)
  miv.as('valve-servomotor')
  // Servomotor: barrel with end covers drawn together by four tie rods, oil ports at both ends; its rear eye turns
  // on a pin in a fork bracket welded to the downstream body flange.
  const anchor = new Vector3(down0 - .06, Y + .5, Z + R + .78), pin = hub.clone().addScaledVector(leverDir, .85)
  const rodStart = anchor.clone().lerp(pin, .62), axis = rodStart.clone().sub(anchor), length = axis.length(); axis.normalize()
  const side = new Vector3(0, 0, 1), top = axis.clone().cross(side)
  miv.add(frame, bar(anchor, rodStart, .14, 24))
  for (const f of [.04, .96]) {
    const at = anchor.clone().lerp(rodStart, f)
    miv.add(frame, bar(at.clone().addScaledVector(axis, -.04), at.clone().addScaledVector(axis, .04), .17, 24))
  }
  for (const [s, t] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) {
    const off = side.clone().multiplyScalar(s * .11).addScaledVector(top, t * .11)
    const a = anchor.clone().add(off).addScaledVector(axis, -.035), b = anchor.clone().add(off).addScaledVector(axis, length + .035)
    miv.add(steel, bar(a, b, .016, 8), spanning(hex(.03, .03), a.clone().addScaledVector(axis, -.015), a.clone().addScaledVector(axis, .015)),
      spanning(hex(.03, .03), b.clone().addScaledVector(axis, -.015), b.clone().addScaledVector(axis, .015)))
  }
  for (const f of [.17, .83]) {
    const at = anchor.clone().addScaledVector(axis, length * f)
    miv.add(steel, bar(at.clone().addScaledVector(top, .12), at.clone().addScaledVector(top, .2), .035, 12),
      spanning(hex(.045, .04), at.clone().addScaledVector(top, .2), at.clone().addScaledVector(top, .24)))
  }
  // Rear eye, its pin, and the fork bracket: a web plate from the flange rim and two cheeks round the pin.
  miv.add(frame, bar(anchor.clone().setZ(anchor.z - .19), anchor.clone().setZ(anchor.z + .19), .085, 20))
  miv.add(steel, bar(anchor.clone().setZ(anchor.z - .25), anchor.clone().setZ(anchor.z + .25), .04, 12))
  for (const s of [-1, 1]) miv.add(steel, hex(.06, .03).rotateX(Math.PI / 2).translate(anchor.x, anchor.y, anchor.z + s * .235))
  const webZ0 = Z + 1.6, webZ1 = anchor.z - .2
  const web = new Shape([new Vector2(webZ0, anchor.y - .21), new Vector2(webZ1, anchor.y - .21), new Vector2(webZ1, anchor.y + .06), new Vector2(webZ0, anchor.y - .04)])
  miv.add(blue, plate(web, .1, .006).rotateY(-Math.PI / 2).translate(anchor.x, 0, 0))
  const cheek = new Shape(); cheek.moveTo(.12, 0); cheek.lineTo(.12, -.21); cheek.lineTo(-.12, -.21); cheek.lineTo(-.12, 0); cheek.absarc(0, 0, .12, Math.PI, 0, true)
  for (const s of [-1, 1]) miv.add(blue, plate(cheek, .025, .004, 12).translate(anchor.x, anchor.y, anchor.z + s * .2025))
  miv.add(blue, new BoxGeometry(.24, .03, .43).translate(anchor.x, anchor.y - .195, anchor.z))
  // Rod end: piston rod to a fork whose cheeks straddle the lever, pinned through it.
  const rodDir = pin.clone().sub(rodStart).normalize(), forkBase = pin.clone().addScaledVector(rodDir, -.2)
  miv.add(steel, bar(rodStart, forkBase, .055, 16))
  const fy = rodDir.clone().negate(), fz = new Vector3(0, 0, 1), fx = fy.clone().cross(fz)
  const fork = new Matrix4().makeBasis(fx, fy, fz).setPosition(pin)
  const prong = new Shape(); prong.moveTo(.085, 0); prong.lineTo(.085, .2); prong.lineTo(-.085, .2); prong.lineTo(-.085, 0); prong.absarc(0, 0, .085, Math.PI, tau, false)
  for (const s of [-1, 1]) miv.add(frame, plate(prong, .025, .004, 12).translate(0, 0, s * .1475).applyMatrix4(fork))
  miv.add(frame, new BoxGeometry(.17, .07, .32).translate(0, .235, 0).applyMatrix4(fork))
  miv.add(steel, new CylinderGeometry(.04, .04, .38, 12).rotateX(Math.PI / 2).applyMatrix4(fork))
  for (const s of [-1, 1]) miv.add(steel, hex(.06, .03).rotateX(Math.PI / 2).translate(0, 0, s * .175).applyMatrix4(fork))
  miv.as('limit-switch')
  // Limit switch box on the far trunnion's end, driven off the shaft end through a coupling: die-cast case on
  // four standoffs, gasketed cover with screws, position dial, cable gland and the conduit along the valve body.
  const end = Z - R - .6, sw = new Vector3(X0, Y, end - .23)
  miv.add(steel, bar(v(X0, Y, end), v(X0, Y, end - .14), .035, 12), bar(v(X0, Y, end - .04), v(X0, Y, end - .1), .065, 16))
  for (const [x, y] of [[-.1, -.09], [.1, -.09], [-.1, .09], [.1, .09]]) miv.add(steel, bar(v(X0 + x, Y + y, end), v(X0 + x, Y + y, end - .14), .016, 8))
  miv.add(grey, plate(roundedRect(.3, .28, .03), .16, .01).translate(sw.x, sw.y, sw.z + .01),
    plate(roundedRect(.32, .3, .035), .02, .004).translate(sw.x, sw.y, sw.z - .08))
  for (const [x, y] of [[-.13, -.12], [.13, -.12], [-.13, .12], [.13, .12]]) miv.add(steel, new CylinderGeometry(.012, .012, .012, 10).rotateX(Math.PI / 2).translate(sw.x + x, sw.y + y, sw.z - .095))
  miv.add(plateColor, new CylinderGeometry(.06, .06, .02, 24).rotateX(Math.PI / 2).translate(sw.x, sw.y + .02, sw.z - .095))
  miv.add(red, new BoxGeometry(.008, .05, .006).translate(sw.x, sw.y + .035, sw.z - .107))
  miv.add(plateColor, new BoxGeometry(.12, .04, .004).translate(sw.x, sw.y - .085, sw.z - .092))
  const gland = v(sw.x + .08, sw.y - .14, sw.z + .01)
  miv.add(steel, hex(.026, .03).translate(gland.x, gland.y - .015, gland.z), new CylinderGeometry(.02, .02, .04, 10).translate(gland.x, gland.y - .045, gland.z))
  const toward = v(0, -.6, -.8), entry = v(X0 + .3, Y, Z).addScaledVector(toward, R + .27)
  const conduit = new CatmullRomCurve3([v(gland.x, gland.y - .06, gland.z), v(gland.x, gland.y - .3, gland.z + .03), v(X0 + .18, Y - .82, sw.z + .32),
    v(X0 + .27, entry.y - .08, entry.z - .14), entry.clone().addScaledVector(toward, .02)])
  miv.add(dark, new TubeGeometry(conduit, 32, .018, 8, false), bar(entry.clone().addScaledVector(toward, -.01), entry.clone().addScaledVector(toward, .05), .032, 12))
  component('dismantling-joint'); miv.as('dismantling-joint')
  // Dismantling joint: flanged sleeve, sliding gland and the tie rods that carry the thrust.
  const J = jointLength
  const joint = lathe([[R, 0], [F, 0], [F, .1], [R + .1, .1], [R + .1, .58], [R + .22, .58], [R + .22, .68], [R + .1, .68], [R + .1, J - .1],
    [F, J - .1], [F, J], [R, J], [R, 0]], '#5f6f6c', penstock, 0, tau, 96)
  joint.position.set(down0, Y, Z); joint.rotation.z = -Math.PI / 2
  for (let i = 0; i < 10; i++) {
    const a = tau * (i + .5) / 10, y = Y + (R + .31) * Math.sin(a), z = Z + (R + .31) * Math.cos(a)
    miv.add(steel, bar(v(down0 - .04, y, z), v(down0 + J + .04, y, z), .03, 8))
    for (const x of [down0 - .04, down0 + J + .04]) miv.add(dark, bar(v(x - .03, y, z), v(x + .03, y, z), .05, 6))
  }
  miv.as('bypass')
  // Bypass over the back of the valve: hand isolating valve upstream, motorised filling valve downstream.
  // Nozzles leave the pipe radially at 120 degrees and rise to long-radius elbows onto the run along the pipe.
  const n = new Vector3(0, Math.sin(2 * Math.PI / 3), Math.cos(2 * Math.PI / 3)), yb = Y + R + .45
  const xa = X0 - L - .5, xb = down0 + J + .45, bend = .2
  const reach = (yb - Y) / n.y - (R + .002), zb = Z + n.z * (R + .002 + reach)
  for (const [x, e] of [[xa, 1], [xb, -1]]) {
    const s0 = new Vector3(x, Y, Z).addScaledVector(n, R + .002), corner = v(x, yb, zb), run = v(e, 0, 0)
    miv.add(pipe, bar(s0, s0.clone().addScaledVector(n, reach - bend), .09))
    miv.add(steel, bar(s0.clone().addScaledVector(n, .08), s0.clone().addScaledVector(n, .16), .14, 14))
    const centre = corner.clone().addScaledVector(n, -bend).addScaledVector(run, bend), lx = run.clone().negate()
    miv.add(pipe, new TorusGeometry(bend, .09, 10, 12, Math.PI / 2).applyMatrix4(new Matrix4().makeBasis(lx, n, lx.clone().cross(n)).setPosition(centre)))
  }
  miv.add(pipe, bar(v(xa + bend, yb, zb), v(xb - bend, yb, zb), .09))
  const hand = xa + .5, motor = xb - .6
  // Flanged globe valve bodies with bolted bonnets.
  const valveBody = new LatheGeometry([[.09, -.17], [.17, -.17], [.17, -.14], [.12, -.13], [.15, -.06], [.155, 0], [.15, .06], [.12, .13],
    [.17, .14], [.17, .17], [.09, .17]].map(([r, y]) => new Vector2(r, y)), 24).rotateZ(-Math.PI / 2)
  for (const x of [hand, motor]) {
    miv.add(actuator, valveBody.clone().translate(x, yb, zb), new CylinderGeometry(.075, .085, .12, 18).translate(x, yb + .2, zb),
      new CylinderGeometry(.105, .105, .03, 18).translate(x, yb + .155, zb))
    for (let k = 0; k < 6; k++) {
      const a = tau * (k + .5) / 6
      for (const s of [-1, 1]) miv.add(steel, hex(.016, .02).rotateZ(Math.PI / 2).translate(x + s * .18, yb + .14 * Math.sin(a), zb + .14 * Math.cos(a)))
      miv.add(steel, hex(.012, .018).translate(x + .093 * Math.cos(a), yb + .179, zb + .093 * Math.sin(a)))
    }
    miv.add(steel, bar(v(x, yb + .26, zb), v(x, yb + .36, zb), .05, 8))
  }
  miv.add(red, new TorusGeometry(.16, .02, 6, 24).rotateX(Math.PI / 2).translate(hand, yb + .37, zb))
  for (const turn of [0, Math.PI / 2]) miv.add(red, new BoxGeometry(.32, .02, .02).rotateY(turn).translate(hand, yb + .37, zb))
  miv.add(red, new CylinderGeometry(.03, .03, .03, 12).translate(hand, yb + .37, zb))
  // Electric actuator on the filling valve: mounting flange, gearbox with bolted cover and position dome, finned
  // motor with fan cowl and terminal box, emergency handwheel.
  const ax = motor, ay = yb, az = zb
  miv.add(actuator, new CylinderGeometry(.1, .1, .03, 20).translate(ax, ay + .375, az), new CylinderGeometry(.13, .13, .19, 24).translate(ax, ay + .485, az),
    new CylinderGeometry(.14, .14, .03, 24).translate(ax, ay + .595, az))
  miv.add(plateColor, new SphereGeometry(.05, 16, 8, 0, tau, 0, Math.PI / 2).translate(ax, ay + .61, az))
  for (let k = 0; k < 8; k++) { const a = tau * k / 8; miv.add(steel, hex(.012, .015).translate(ax + .12 * Math.cos(a), ay + .617, az + .12 * Math.sin(a))) }
  miv.add(actuator, bar(v(ax + .12, ay + .47, az), v(ax + .4, ay + .47, az), .085, 20), bar(v(ax + .4, ay + .47, az), v(ax + .44, ay + .47, az), .075, 20))
  for (let k = 0; k < 5; k++) miv.add(actuator, new TorusGeometry(.086, .009, 6, 20).rotateY(Math.PI / 2).translate(ax + .17 + k * .05, ay + .47, az))
  miv.add(actuator, plate(roundedRect(.1, .09, .01), .06, .004).rotateX(Math.PI / 2).translate(ax + .27, ay + .585, az))
  miv.add(steel, bar(v(ax + .27, ay + .585, az + .045), v(ax + .27, ay + .585, az + .075), .014, 8))
  miv.add(plateColor, new BoxGeometry(.08, .05, .004).translate(ax, ay + .49, az - .132))
  miv.add(steel, bar(v(ax - .12, ay + .47, az), v(ax - .2, ay + .47, az), .014, 8))
  miv.add(red, new TorusGeometry(.09, .01, 6, 20).rotateY(Math.PI / 2).translate(ax - .2, ay + .47, az))
  for (const turn of [0, Math.PI / 2]) miv.add(red, new BoxGeometry(.01, .18, .012).rotateX(turn).translate(ax - .2, ay + .47, az))
  miv.flush(penstock)

  // Generator top: chequer-plate deck on the bracket arms, yellow railing with a gap at the ladder,
  // and a sheet-metal hood over the slip rings. Unless closed, all of it is cut with the stator over the front quadrant.
  const gen = groups.generator, closed = layout.closed, open = closed ? 0 : Math.PI * .42, arc = closed ? tau : Math.PI * 1.38
  const rim = layout.frame, rail = rim - .08, floor = layout.floor
  component('top-deck')
  lathe([[.72, 6.74], [rim, 6.74], [rim, 6.78], [.72, 6.78], [.72, 6.74]], '#6d7678', gen, open, arc, 96)
  const ladder = closed ? Math.PI * 1.25 : Math.PI * 1.34, gap = .045 * Math.PI
  const runs = closed ? [[ladder + gap, ladder - gap + tau]] : [[open, ladder - gap], [ladder + gap, open + arc]]
  for (const [from, to] of runs) for (const y of [7.3, 7.8]) {
    const bar = put(new TorusGeometry(rail, .022, 6, 64, to - from), yellow, gen, 0, y, 0)
    bar.rotation.set(Math.PI / 2, 0, Math.PI / 2 - to)
  }
  const stations = closed ? 12 : 8
  const posts = [...Array(closed ? 12 : 9)].map((_, k) => open + arc * k / stations).filter(a => Math.abs(a - ladder) > gap)
  posts.push(ladder - gap, ladder + gap)
  array(gen, new CylinderGeometry(.025, .025, 1.04, 8), yellow, posts.length, (p, i) => {
    p.position.set(rail * Math.sin(posts[i]), 7.3, rail * Math.cos(posts[i]))
  })
  component('slip-ring-hood')
  lathe([[.64, 6.78], [.68, 6.78], [.68, 7.76], [.001, 7.76], [.001, 7.72], [.64, 7.72], [.64, 6.78]], frame, gen, open, arc, 48)
  // Hood details: base flange bolted to the deck, rolled top edge and lifting eye, a hinged inspection door with
  // handle and nameplate, and a louvred vent panel on the far side.
  const hood = kit(metal, 'slip-ring-hood'), door = closed ? Math.PI * 1.05 : Math.PI * 1.1, vent = door + Math.PI * .55
  const ring = (profile: [number, number][], from = open, sweep = arc, segments = 48) =>
    new LatheGeometry(profile.map(([r, y]) => new Vector2(r, y)), segments, from, sweep)
  const radialAt = (g: BufferGeometry, a: number, r: number, y: number) => g.rotateY(a).translate(r * Math.sin(a), y, r * Math.cos(a))
  hood.add(frame, ring([[.68, 6.78], [.75, 6.78], [.75, 6.8], [.68, 6.8], [.68, 6.78]]), ring([[.68, 7.69], [.695, 7.69], [.695, 7.76], [.68, 7.76], [.68, 7.69]]),
    ring([[.68, 6.92], [.692, 6.92], [.692, 7.6], [.68, 7.6], [.68, 6.92]], door - .36, .72, 12))
  for (let k = 0; k < 14; k++) hood.add(steel, radialAt(hex(.012, .02), open + arc * (k + .5) / 14, .718, 6.81))
  hood.add(steel, new CylinderGeometry(.03, .035, .03, 12).translate(0, 7.775, 0), new TorusGeometry(.045, .012, 8, 16).translate(0, 7.835, 0))
  for (const y of [7.05, 7.47]) hood.add(steel, radialAt(new CylinderGeometry(.013, .013, .1, 10), door - .37, .695, y))
  hood.add(steel, radialAt(new CylinderGeometry(.01, .01, .14, 8), door + .3, .715, 7.26),
    ...[-.06, .06].map(dy => radialAt(new CylinderGeometry(.008, .008, .03, 6).rotateX(Math.PI / 2), door + .3, .702, 7.26 + dy)))
  hood.add(plateColor, radialAt(new BoxGeometry(.16, .08, .004), door, .694, 7.47))
  for (let k = 0; k < 6; k++) hood.add(frame, radialAt(new BoxGeometry(.34, .016, .045).rotateX(-.5), vent, .69, 7.0 + k * .09))
  hood.add(frame, ...[-1, 1].map(s => radialAt(new BoxGeometry(.02, .56, .03), vent + s * .26, .685, 7.22)))
  hood.flush(gen)
  component('terminal-box')
  // Main-lead terminal box on the frame: flanged case, cover held by a ring of bolts, two handles, nameplate,
  // drip hood and earthing boss; the leads leave through a gland plate into a conduit down to the floor.
  // (Placed between two coolers and clear of the stator feet, so the conduit reaches the floor beside a sole plate.)
  const ta = closed ? Math.PI * .735 : Math.PI * .65, tx = Math.sin(ta), tz = Math.cos(ta), tr = rim + .2, gx = -.14
  const cx = tr * tx + gx * Math.cos(ta), cz = tr * tz - gx * Math.sin(ta)
  const leads = kit(metal, 'terminal-box'), box = new Group(); box.userData.component = 'terminal-box'; box.position.set(tr * tx, 5.5, tr * tz); box.rotation.y = ta; gen.add(box)
  leads.add(frame, plate(roundedRect(.5, .9, .03), .36, .008).translate(0, 0, -.02), plate(roundedRect(.56, .96, .04), .03, .004).translate(0, 0, .175),
    plate(roundedRect(.54, .94, .035), .02, .005).translate(0, 0, .2))
  leads.add(frame, new BoxGeometry(.58, .015, .46).rotateX(.12).translate(0, .465, .02))
  for (let k = 0; k < 18; k++) {
    const t = k / 18, [x, y] = t < .25 ? [-.24 + 1.92 * t, .44] : t < .5 ? [.24, .44 - 3.52 * (t - .25)] : t < .75 ? [.24 - 1.92 * (t - .5), -.44] : [-.24, -.44 + 3.52 * (t - .75)]
    leads.add(steel, hex(.014, .016).rotateX(Math.PI / 2).translate(x, y, .218))
  }
  for (const y of [-.25, .25]) {
    leads.add(steel, new TorusGeometry(.06, .009, 6, 12, Math.PI).rotateX(Math.PI / 2).translate(0, y, .21))
    for (const s of [-1, 1]) leads.add(steel, new CylinderGeometry(.016, .016, .012, 10).rotateX(Math.PI / 2).translate(s * .06, y, .216))
  }
  leads.add(plateColor, new BoxGeometry(.18, .1, .004).translate(0, .06, .212))
  leads.add(steel, new CylinderGeometry(.022, .022, .03, 10).rotateZ(Math.PI / 2).translate(.265, -.35, -.05))
  leads.add(frame, new BoxGeometry(.32, .02, .26).translate(0, -.46, -.02))
  leads.add(steel, new CylinderGeometry(.1, .1, .06, 20).translate(gx, -.5, 0), hex(.115, .03).translate(gx, -.485, 0))
  leads.flush(box)
  put(new CylinderGeometry(.08, .08, 5.0 - .03 - floor, 12).translate(0, (floor + 4.97) / 2, 0), dark, gen, cx, 0, cz)
  put(new CylinderGeometry(.14, .14, .02, 20), steel, gen, cx, floor + .01, cz)

  // Access ladder from the hall floor to the deck, braced to the stator frame; it is lifted out with
  // the generator when the unit is taken apart.
  const out = new Vector3(Math.sin(ladder), 0, Math.cos(ladder)), along = new Vector3(Math.cos(ladder), 0, -Math.sin(ladder))
  const at = (r: number, y: number, s: number) => out.clone().multiplyScalar(r).addScaledVector(along, s).setY(y)
  const foot = rim + .53, steps = kit(metal, 'access-ladder')
  for (const s of [-.22, .22]) {
    steps.add(yellow, bar(at(foot, floor, s), at(foot, 7.78, s), .025, 8), bar(at(foot, 7.78, s), at(rim - .02, 7.78, s), .025, 8),
      bar(at(rim - .02, 7.78, s), at(rim - .02, 6.78, s), .025, 8), bar(at(foot - .02, 5.2, s), at(rim, 5.2, s), .02, 8))
  }
  for (let y = floor + .3; y < 7.7; y += .3) steps.add(yellow, bar(at(foot, y, -.22), at(foot, y, .22), .016, 6))
  steps.flush(gen)
  // The floor's yellow keep-clear line around the generator, outside the coolers and the ladder.
  const line = rim + .63
  component(undefined) // floor marking, not part of the machine
  return lathe([[line, floor + .003], [line + .08, floor + .003]], yellow, body, closed ? 0 : Math.PI / 2, closed ? tau : Math.PI * .9, 96)
}
