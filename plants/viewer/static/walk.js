// Walking on foot, as an operator does a round: eyes 1.7 m over the floor, W A S D to walk, Shift
// to hurry, C to crouch (look under a board, into a pit), the mouse to look (pointer lock; without
// it a drag looks), Esc to stop.
//
// It moves like a person, not a camera on rails: it gathers speed over a few steps and stops in
// one, the eyes rise and fall once a step and the head sways once a stride (more when hurrying,
// nothing standing), steps and stairs are climbed smoothly, a drop ends with a small dip.
//
// The floor is found by a ray down from knee height, so steps and stairs up to STEP_UP are walked
// up and anything higher is a wall, and a drop deeper than DROP is an edge; walls are found by rays along the way at knee, chest and head
// height, closed on smoothly and slid along (never a dead stop or a stutter). Outdoors the terrain
// comes from groundAt (the mesh is too big to cast against); structures standing on it are cast
// against.
//
// Ray casting is kept cheap: on entry the solid triangles are taken once into world space and filed
// in a grid of CELL squares over the floor plan (the scenes do not move, explode is off), so a ray
// tries only the triangles of the few cells it crosses, not every triangle of the merged meshes.
import * as THREE from 'three/webgpu'

const EYE = 1.7, CROUCH = 1.15, STEP_UP = 0.45, RADIUS = 0.3, GRAVITY = 9.81, CELL = 1
const WALK = 1.4, HURRY = 3.2, SNEAK = 0.6 // m/s: a plant round, a hurried walk, crouched
const ACCEL = 4.5, BRAKE = 9 // m/s²: a few steps to get going, about one to stop
const STRIDE = 0.72 // m a step at walking pace (longer when hurrying)
const BOB = 0.03, SWAY = 0.016, ROLL = 0.005 // m up and down a step, m and rad side to side a stride
const SETTLE = 0.09, KNEES = 0.18 // s: the eyes follow a step up, crouching and rising
const LOOK = 0.0022 // rad per pixel
const AHEAD = 0.45, CLOSE = 0.12 // m a wall is seen before it is reached, s to close the gap to it
const DROP = 1.0 // m: a deeper drop is an edge not walked off

export function makeWalker({ camera, controls, dom, root, groundAt, onChange }) {
  const keys = new Set()
  const down = new THREE.Vector3(0, -1, 0)
  const body = new THREE.Vector3() // eyes of the standing walker over the floor, before the gait
  const velocity = new THREE.Vector3()
  let active = false, crouched = false
  let yaw = 0, pitch = 0, fall = 0
  let eyeY = 0, height = EYE, phase = 0, gait = 0, dip = 0
  let grid = null, filed = null // the solid triangles, filed by floor-plan cell (fileTriangles); the meshes they came from
  let drag = null

  function solid(o) {
    if (!o.isMesh || !o.visible || o.userData.role === 'terrain' || o.userData.overlay || o.userData.isWater) return false // wading, not walking on water
    const m = o.material
    return !(m.transparent && m.opacity < 0.5) && !o.userData.isolated
  }

  // World-space triangles of the solid meshes, and for each CELL square of the floor plan the
  // triangles over it (a triangle goes in every cell its plan box touches).
  function fileTriangles(meshes) {
    let count = 0
    const parts = []
    const m4 = new THREE.Matrix4()
    for (const mesh of meshes) {
      const g = mesh.geometry
      const n = Math.floor((g.index ? g.index.count : g.attributes.position.count) / 3)
      const copies = mesh.isInstancedMesh ? mesh.count : 1
      for (let k = 0; k < copies; k++) {
        let matrix = mesh.matrixWorld
        if (mesh.isInstancedMesh) {
          mesh.getMatrixAt(k, m4)
          matrix = new THREE.Matrix4().multiplyMatrices(mesh.matrixWorld, m4)
        }
        parts.push({ g, n, matrix })
        count += n
      }
    }
    const tri = new Float32Array(count * 9)
    const cells = new Map()
    const v = new THREE.Vector3()
    let t = 0
    for (const { g, n, matrix } of parts) {
      const pos = g.attributes.position, index = g.index
      for (let i = 0; i < n; i++, t++) {
        let x0 = Infinity, z0 = Infinity, x1 = -Infinity, z1 = -Infinity
        for (let c = 0; c < 3; c++) {
          v.fromBufferAttribute(pos, index ? index.getX(3 * i + c) : 3 * i + c).applyMatrix4(matrix)
          tri[9 * t + 3 * c] = v.x; tri[9 * t + 3 * c + 1] = v.y; tri[9 * t + 3 * c + 2] = v.z
          x0 = Math.min(x0, v.x); x1 = Math.max(x1, v.x); z0 = Math.min(z0, v.z); z1 = Math.max(z1, v.z)
        }
        for (let cx = Math.floor(x0 / CELL); cx <= Math.floor(x1 / CELL); cx++) {
          for (let cz = Math.floor(z0 / CELL); cz <= Math.floor(z1 / CELL); cz++) {
            const key = cellKey(cx, cz)
            let list = cells.get(key)
            if (!list) cells.set(key, (list = []))
            list.push(t)
          }
        }
      }
    }
    return { tri, cells, seen: new Uint32Array(count), mark: 0 }
  }
  const cellKey = (cx, cz) => (cx + 32768) * 65536 + (cz + 32768)

  // The nearest triangle hit by a ray of length `far` (walls: only steep faces count), or null:
  // { distance, point, normal } with the normal unoriented.
  const ray = new THREE.Ray(), a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), at = new THREE.Vector3()
  const ab = new THREE.Vector3(), ac = new THREE.Vector3()
  function cast(from, dir, far, wall) {
    if (!grid) return null
    ray.set(from, dir)
    const tx = from.x + dir.x * far, ty = from.y + dir.y * far, tz = from.z + dir.z * far
    const x0 = Math.min(from.x, tx), x1 = Math.max(from.x, tx), y0 = Math.min(from.y, ty), y1 = Math.max(from.y, ty)
    const z0 = Math.min(from.z, tz), z1 = Math.max(from.z, tz)
    const tri = grid.tri
    const mark = ++grid.mark
    let best = null
    for (let cx = Math.floor(Math.min(from.x, tx) / CELL); cx <= Math.floor(Math.max(from.x, tx) / CELL); cx++) {
      for (let cz = Math.floor(Math.min(from.z, tz) / CELL); cz <= Math.floor(Math.max(from.z, tz) / CELL); cz++) {
        const list = grid.cells.get(cellKey(cx, cz))
        if (!list) continue
        for (const t of list) {
          if (grid.seen[t] === mark) continue
          grid.seen[t] = mark
          const o = 9 * t // first the triangle's box against the ray's: most triangles end here
          if (Math.max(tri[o], tri[o + 3], tri[o + 6]) < x0 || Math.min(tri[o], tri[o + 3], tri[o + 6]) > x1) continue
          if (Math.max(tri[o + 1], tri[o + 4], tri[o + 7]) < y0 || Math.min(tri[o + 1], tri[o + 4], tri[o + 7]) > y1) continue
          if (Math.max(tri[o + 2], tri[o + 5], tri[o + 8]) < z0 || Math.min(tri[o + 2], tri[o + 5], tri[o + 8]) > z1) continue
          a.fromArray(tri, o); b.fromArray(tri, o + 3); c.fromArray(tri, o + 6)
          if (!ray.intersectTriangle(a, b, c, false, at)) continue
          const distance = at.distanceTo(from)
          if (distance > far || (best && distance >= best.distance)) continue
          const normal = ab.subVectors(b, a).cross(ac.subVectors(c, a)).normalize()
          if (wall && Math.abs(normal.y) >= 0.7) continue
          best = { distance, point: at.clone(), normal: normal.clone() }
        }
      }
    }
    return best
  }

  function floorAt(x, z, from) { // highest floor under (x, z) no higher than `from`
    const hit = cast(new THREE.Vector3(x, from, z), down, 60, false)
    const ground = groundAt?.() ? groundAt()(x, z) : null
    const mesh = hit ? hit.point.y : null
    if (mesh == null) return ground
    return ground == null ? mesh : Math.max(mesh, ground)
  }

  const blocked = (from, dir, length) => cast(from, dir, length, true) // the nearest wall along dir, or null

  // Move the body by `move` (horizontal) over `dt`, sliding along walls; `move` is left as the
  // part actually walked. A wall ahead is closed on smoothly (the step towards it shrinks with the
  // gap, as a person slows before a wall) rather than met at full pace and stopped dead in a
  // frame; what runs along the wall is kept, so the walk slides on at the angle met.
  let floorHere = null // the floor found under the body by the last step, for settle()
  function advance(move, dt) {
    const feet = body.y - EYE
    const heights = [STEP_UP + 0.05, Math.min(1.2, height - 0.1), height + 0.08] // knee, chest, head
    const ease = Math.min(1, dt / CLOSE)
    for (let pass = 0; pass < 3 && move.lengthSq() > 1e-10; pass++) {
      const dir = move.clone().normalize()
      let hit = null
      for (const h of heights) {
        const found = blocked(new THREE.Vector3(body.x, feet + h, body.z), dir, move.length() + RADIUS + AHEAD)
        if (found && (!hit || found.distance < hit.distance)) hit = found
      }
      if (!hit) break
      const normal = hit.normal
      normal.y = 0
      normal.normalize()
      if (normal.dot(dir) > 0) normal.negate() // a face seen from behind: the wall still faces us
      const facing = -normal.dot(dir)
      if (facing < 1e-3) break // running along it
      const gap = hit.distance * facing - RADIUS // m from the body's edge to the wall
      const into = -move.dot(normal)
      const allowed = Math.max(0, gap) * ease
      if (into <= allowed) break
      move.addScaledVector(normal, into - allowed) // keep the part along the wall, close the gap gently
    }
    floorHere = null
    if (move.lengthSq() < 1e-12) { move.set(0, 0, 0); return 0 }
    // An edge with a drop deeper than DROP (a pit, an opening, a platform's side) is closed on the
    // same way and not walked off: a fall of metres is a jolt, not a walk (stairs lead down).
    const dir = move.clone().normalize()
    const sheer = f => {
      const floor = floorAt(body.x + dir.x * f, body.z + dir.z * f, feet + STEP_UP)
      return floor == null || floor < feet - DROP
    }
    const probe = move.length() + RADIUS + AHEAD
    if (sheer(probe)) {
      let lo = 0, hi = probe
      for (let k = 0; k < 7; k++) { const mid = (lo + hi) / 2; if (sheer(mid)) hi = mid; else lo = mid }
      const allowed = Math.max(0, lo - RADIUS) * ease
      if (move.length() > allowed) move.setLength(allowed)
      if (move.lengthSq() < 1e-12) { move.set(0, 0, 0); return 0 }
    }
    const next = body.clone().add(move)
    const floor = floorAt(next.x, next.z, feet + STEP_UP)
    if (floor == null || floor > feet + STEP_UP || floor < feet - DROP) { move.set(0, 0, 0); return 0 }
    body.x = next.x
    body.z = next.z
    floorHere = floor
    return move.length()
  }

  // Stand on the floor: a step up at once (the eyes follow smoothly), down by falling.
  function settle(dt) {
    const floor = floorHere ?? floorAt(body.x, body.z, body.y - EYE + STEP_UP)
    floorHere = null
    if (floor == null) return
    const eye = floor + EYE
    if (eye >= body.y) { body.y = eye; fall = 0; return }
    fall += GRAVITY * dt
    body.y = Math.max(eye, body.y - fall * dt)
    if (body.y === eye) {
      dip = Math.min(0.14, dip + fall * 0.025) // the knees take a drop
      fall = 0
    }
  }

  // Where to stand when the walk starts from the orbiting camera: on the floor most of the ground
  // around under the camera belongs to (not on the top of a machine or a crane beam the camera
  // happens to be over, from where the walk could not go on), at the sample nearest the camera.
  function landing(p) {
    const samples = [[0, 0]]
    for (let k = 0; k < 8; k++) samples.push([1.5 * Math.cos(k * Math.PI / 4), 1.5 * Math.sin(k * Math.PI / 4)])
    const found = samples.map(([dx, dz]) => ({ x: p.x + dx, z: p.z + dz, y: floorAt(p.x + dx, p.z + dz, p.y) })).filter(s => s.y != null)
    if (!found.length) return p
    const level = y => found.filter(s => Math.abs(s.y - y) < 0.2).length
    const best = found.reduce((a, s) => (level(s.y) > level(a.y) ? s : a)) // first is nearest: wins ties
    return new THREE.Vector3(best.x, p.y, best.z)
  }

  function enter({ at, heading } = {}) {
    if (active) return
    active = true
    const meshes = []
    root().traverse(o => { if (solid(o)) meshes.push(o) })
    const same = filed && filed.length === meshes.length && meshes.every((m, k) => m === filed[k])
    if (!same) { grid = fileTriangles(meshes); filed = meshes } // the same solids as last time: kept
    const p = at ? new THREE.Vector3(...at) : camera.position.clone()
    const look = new THREE.Vector3().subVectors(controls.target, camera.position)
    yaw = heading != null ? THREE.MathUtils.degToRad(heading) : Math.atan2(-look.x, -look.z)
    pitch = 0
    body.copy(at ? p : landing(p))
    const floor = floorAt(body.x, body.z, body.y + (at ? 0.5 : 0))
    if (floor != null) body.y = floor + EYE
    velocity.set(0, 0, 0)
    fall = gait = dip = 0
    crouched = false
    height = EYE
    eyeY = body.y
    controls.enabled = false
    place()
    dom.requestPointerLock?.()?.catch?.(() => {}) // an agent's call has no gesture: a drag looks instead
    onChange(true)
  }

  function leave() {
    if (!active) return
    active = false
    keys.clear()
    if (document.pointerLockElement === dom) document.exitPointerLock()
    camera.position.set(body.x, eyeY + height - EYE, body.z)
    camera.rotation.set(pitch, yaw, 0, 'YXZ')
    const forward = new THREE.Vector3()
    camera.getWorldDirection(forward)
    controls.target.copy(camera.position).addScaledVector(forward, 4)
    controls.enabled = true
    controls.update()
    onChange(false)
  }

  // The camera: the body's eyes, lowered when crouched, with the gait's bob, sway and roll.
  function place() {
    const right = new THREE.Vector3(Math.cos(yaw), 0, -Math.sin(yaw))
    const bob = BOB * gait * (Math.cos(2 * phase) - 1) / 2 // lowest as the weight comes on a foot
    const sway = SWAY * gait * Math.sin(phase)
    camera.position.set(body.x, eyeY + height - EYE + bob - dip, body.z).addScaledVector(right, sway)
    camera.rotation.set(pitch, yaw, -ROLL * gait * Math.sin(phase), 'YXZ')
  }

  const look = (dx, dy) => {
    yaw -= dx * LOOK
    pitch = THREE.MathUtils.clamp(pitch - dy * LOOK, -1.45, 1.45)
    if (active) place()
  }

  function update(dt) {
    if (!active) return
    dt = Math.min(dt, 0.05)
    const forward = new THREE.Vector3(-Math.sin(yaw), 0, -Math.cos(yaw))
    const right = new THREE.Vector3(-forward.z, 0, forward.x)
    const wish = new THREE.Vector3()
    if (keys.has('KeyW') || keys.has('ArrowUp')) wish.add(forward)
    if (keys.has('KeyS') || keys.has('ArrowDown')) wish.sub(forward)
    if (keys.has('KeyD') || keys.has('ArrowRight')) wish.add(right)
    if (keys.has('KeyA') || keys.has('ArrowLeft')) wish.sub(right)
    const hurry = keys.has('ShiftLeft') || keys.has('ShiftRight')
    const pace = crouched ? SNEAK : hurry ? HURRY : WALK
    if (wish.lengthSq() > 0) wish.normalize().multiplyScalar(pace)
    // Gather speed, or stop: the change per frame is held to what legs can do.
    const change = wish.clone().sub(velocity)
    const most = (wish.lengthSq() >= velocity.lengthSq() ? ACCEL : BRAKE) * dt
    if (change.length() > most) change.setLength(most)
    velocity.add(change)
    let moved = 0
    if (velocity.lengthSq() > 1e-8) {
      const step = velocity.clone().multiplyScalar(dt)
      moved = advance(step, dt)
      velocity.copy(step).divideScalar(dt) // what a wall took is gone: the walk slides on from here
    }
    settle(dt)
    // Gait: a step every stride (longer strides when hurrying); the motion fades in and out.
    const speed = moved / dt
    phase += moved / (STRIDE * (1 + 0.25 * Math.max(0, speed - WALK) / (HURRY - WALK))) * Math.PI
    gait += (Math.min(speed / WALK, 1.6) - gait) * (1 - Math.exp(-dt / 0.2))
    // Eyes: follow the floor smoothly up steps, lower or raise for crouching, recover from a dip.
    eyeY += (body.y - eyeY) * (1 - Math.exp(-dt / SETTLE))
    if (Math.abs(body.y - eyeY) > 1.5) eyeY = body.y // a scripted move: no slow climb (a fall is followed)
    height += ((crouched ? CROUCH : EYE) - height) * (1 - Math.exp(-dt / KNEES))
    dip *= Math.exp(-dt / 0.12)
    place()
  }

  addEventListener('keydown', event => {
    if (/INPUT|TEXTAREA/.test(document.activeElement?.tagName)) return
    if (event.code === 'KeyV' && !event.repeat) { active ? leave() : enter(); return }
    if (!active) return
    if (event.code === 'Escape') { leave(); return }
    if (event.code === 'KeyC' && !event.repeat) { crouched = !crouched; return }
    keys.add(event.code)
    if (/^(Arrow|Key[WASD]|Space)/.test(event.code)) event.preventDefault()
  })
  addEventListener('keyup', event => keys.delete(event.code))
  addEventListener('blur', () => keys.clear())
  document.addEventListener('pointerlockchange', () => { if (active && document.pointerLockElement !== dom && !drag) leave() })
  document.addEventListener('mousemove', event => { if (active && document.pointerLockElement === dom) look(event.movementX, event.movementY) })
  dom.addEventListener('pointerdown', event => { if (active && document.pointerLockElement !== dom) drag = [event.clientX, event.clientY] })
  addEventListener('pointermove', event => {
    if (!drag) return
    look(event.clientX - drag[0], event.clientY - drag[1])
    drag = [event.clientX, event.clientY]
  })
  addEventListener('pointerup', () => { drag = null })

  return {
    enter, leave, update,
    get active() { return active },
    // For the API: stand at `at` facing `heading` (degrees, 0 = -z), crouch, or take a step of `metres`.
    state: () => ({
      walking: active,
      crouched,
      at: [body.x, body.y, body.z].map(v => +v.toFixed(2)),
      heading: +THREE.MathUtils.radToDeg(yaw).toFixed(1),
    }),
    face: (heading, tilt = 0) => { yaw = THREE.MathUtils.degToRad(heading); pitch = THREE.MathUtils.degToRad(tilt); if (active) place() },
    crouch: on => { crouched = !!on; height = crouched ? CROUCH : EYE; if (active) place() },
    step: (metres, turn = 0) => {
      // A scripted walk: the same collision as the keys, in small steps, then standing still.
      yaw += THREE.MathUtils.degToRad(turn)
      const n = Math.ceil(Math.abs(metres) / 0.05)
      const forward = new THREE.Vector3(-Math.sin(yaw), 0, -Math.cos(yaw)).multiplyScalar(Math.sign(metres) * Math.abs(metres) / Math.max(n, 1))
      for (let k = 0; k < n; k++) { advance(forward.clone(), 1); settle(0.05) } // dt 1: up to the wall at once
      velocity.set(0, 0, 0)
      fall = gait = dip = 0
      eyeY = body.y
      place()
      return [body.x, body.y, body.z].map(v => +v.toFixed(2))
    },
  }
}
