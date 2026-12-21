import {
  BoxGeometry, BufferGeometry, CircleGeometry, Color, Float32BufferAttribute, Group, IcosahedronGeometry, InstancedMesh, Mesh,
  MeshLambertMaterial, MirroredRepeatWrapping, type Object3D, Object3D as Pose, SRGBColorSpace, TextureLoader,
} from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import aerialImage from '../media/ridge-ground.webp'
import { roads, substation, terrainGrid, turbines } from './terrainData'

// Ege RES in Atlas: the reference farm's real ridge (GLO-30) under yont.io's aerial maquis
// photograph, its OSM roads, crane pads and substation, and the plant's own V90-2.0 turbine
// (exported from the plants pipeline) on every mapped position. Local axes are east/up/south in
// metres from the turbine row's centre, which is the catalogue point.
const EDGE = 700 // m over which the ridge settles to the map plane at the terrain's border
const PREVAILING_DEG = 20 // ASSUMPTION: rotors face the farm's mean wind (plants/res/calibration.py)
export const turbineUrl = `${import.meta.env.BASE_URL}plants/wind/ege/turbine.glb`
// Atlas camera for the site. The ridge stands about 700 m above the map plane, so the generic close
// site zoom would put the camera inside it. Frame the row from farther out, looking north-east across it;
// the map point sits 1.2 km beyond the row so the line of sight meets the ridge top at the screen centre.
export const egeResViews = { site: { at: [857, -857] as [number, number], zoom: 13.6, pitch: 60, bearing: 45 } }
export type EgeResShot = { at: [number, number]; zoom: number; pitch: number; bearing: number }
let heightAt: ((x: number, z: number) => number) | undefined
/**
 * Atlas camera on one turbine (Plants → "Atlas’ta aç", or the RES view list) or on the substation. The map
 * plane is the ridge's foot, so as for the site the map point is set beyond the target along the line of sight
 * (height / tan of the look-down angle), and the zoom is chosen from the map's height in pixels so the camera
 * stands a few hundred metres short of the target (MapLibre: eye 1.5 viewport heights from the map point).
 */
export function egeResShot(view: string | undefined, unit: number, pixels: number): EgeResShot {
  if (view !== 'turbine' && view !== 'substation') return egeResViews.site
  let x: number, z: number, h: number, pitch: number, spare: number
  if (view === 'turbine') {
    const [tx, tz, base] = turbines[Math.min(turbines.length, Math.max(1, unit)) - 1]
    x = tx; z = tz; h = base + 45; pitch = 50; spare = 430 // aim half-way up the 80 m tower
  } else {
    const xs = substation.map(p => p[0]), zs = substation.map(p => p[1])
    x = (Math.min(...xs) + Math.max(...xs)) / 2; z = (Math.min(...zs) + Math.max(...zs)) / 2
    heightAt ??= makeHeight()
    h = heightAt(x, z) + 4; pitch = 55; spare = 240
  }
  const bearing = 45, down = (90 - pitch) * Math.PI / 180, beyond = h / Math.tan(down), along = beyond / Math.cos(down)
  const b = bearing * Math.PI / 180, metresPerPixel = 78271.517 * Math.cos(37.4538 * Math.PI / 180)
  const zoom = Math.log2(1.5 * Math.max(300, pixels) * metresPerPixel / (along + spare))
  return { at: [x + beyond * Math.sin(b), z - beyond * Math.cos(b)], zoom, pitch, bearing }
}

function decode() {
  const bytes = Uint8Array.from(atob(terrainGrid.heights), c => c.charCodeAt(0))
  return new Int16Array(bytes.buffer)
}
// Heights in metres above the lowest sample, settling to 0 at the border so the ridge stands on the map.
export function makeHeight() {
  const raw = decode(), { step, halfX, halfZ, nx, nz } = terrainGrid
  const sample = (i: number, k: number) => raw[Math.min(nz - 1, Math.max(0, k)) * nx + Math.min(nx - 1, Math.max(0, i))] / 10
  return (x: number, z: number) => {
    const fx = (x + halfX) / step, fz = (z + halfZ) / step
    const i = Math.floor(fx), k = Math.floor(fz), u = fx - i, w = fz - k
    const h = (sample(i, k) * (1 - u) + sample(i + 1, k) * u) * (1 - w) + (sample(i, k + 1) * (1 - u) + sample(i + 1, k + 1) * u) * w
    const edge = Math.max(0, Math.min(1, (halfX - Math.abs(x)) / EDGE, (halfZ - Math.abs(z)) / EDGE))
    return h * edge * edge * (3 - 2 * edge)
  }
}

function ground(height: (x: number, z: number) => number, repaint?: () => void) {
  const { step, halfX, halfZ, nx, nz } = terrainGrid
  const positions: number[] = [], uvs: number[] = [], colours: number[] = [], index: number[] = []
  for (let k = 0; k < nz; k++) for (let i = 0; i < nx; i++) {
    const x = -halfX + i * step, z = -halfZ + k * step
    positions.push(x, height(x, z), z); uvs.push(x / 640, z / 640)
    const edge = Math.max(0, Math.min(1, (halfX - Math.abs(x)) / 260, (halfZ - Math.abs(z)) / 260))
    colours.push(1, 1, 1, edge * edge * (3 - 2 * edge))
  }
  for (let k = 0; k < nz - 1; k++) for (let i = 0; i < nx - 1; i++) {
    const a = k * nx + i
    index.push(a, a + nx, a + 1, a + 1, a + nx, a + nx + 1)
  }
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new Float32BufferAttribute(positions, 3))
  geometry.setAttribute('uv', new Float32BufferAttribute(uvs, 2))
  geometry.setAttribute('color', new Float32BufferAttribute(colours, 4))
  geometry.setIndex(index); geometry.computeVertexNormals()
  const material = new MeshLambertMaterial({ vertexColors: true, transparent: true })
  let disposed = false
  material.addEventListener('dispose', () => { disposed = true })
  new TextureLoader().load(aerialImage, texture => {
    if (disposed) { texture.dispose(); return }
    texture.colorSpace = SRGBColorSpace; texture.wrapS = texture.wrapT = MirroredRepeatWrapping; texture.anisotropy = 8
    material.map = texture
    // A second, coarser read of the same photograph breaks the repeat across the 5 km ridge.
    material.onBeforeCompile = shader => {
      shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
        vec3 broad = texture2D(map, vMapUv * .137 + .41).rgb;
        diffuseColor.rgb *= clamp(dot(broad, vec3(.299, .587, .114)) / .2, .7, 1.3);`)
    }
    material.needsUpdate = true
    repaint?.()
  })
  const mesh = new Mesh(geometry, material)
  mesh.receiveShadow = true; mesh.renderOrder = -1
  return mesh
}

function ribbon(points: [number, number][], width: number, lift: number, height: (x: number, z: number) => number) {
  const vertices: number[] = [], index: number[] = []
  const dense: [number, number][] = []
  for (let p = 0; p < points.length - 1; p++) {
    const [x0, z0] = points[p], [x1, z1] = points[p + 1], n = Math.max(1, Math.ceil(Math.hypot(x1 - x0, z1 - z0) / 8))
    for (let s = 0; s < n; s++) dense.push([x0 + (x1 - x0) * s / n, z0 + (z1 - z0) * s / n])
  }
  dense.push(points[points.length - 1])
  dense.forEach(([x, z], i) => {
    const [ax, az] = dense[Math.max(0, i - 1)], [bx, bz] = dense[Math.min(dense.length - 1, i + 1)]
    const length = Math.hypot(bx - ax, bz - az) || 1, nx = -(bz - az) / length * width / 2, nz = (bx - ax) / length * width / 2
    for (const sign of [-1, 1]) { const px = x + sign * nx, pz = z + sign * nz; vertices.push(px, height(px, pz) + lift, pz) }
    if (i) { const n = i * 2; index.push(n - 2, n, n - 1, n, n + 1, n - 1) }
  })
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new Float32BufferAttribute(vertices, 3)); geometry.setIndex(index); geometry.computeVertexNormals()
  return geometry
}

async function placeTurbines(equipment: Group, height: (x: number, z: number) => number, signal: AbortSignal, repaint?: () => void) {
  const response = await fetch(turbineUrl, { signal })
  if (!response.ok) return
  const gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(await response.arrayBuffer(), '')
  const model = gltf.scene
  model.traverse(object => {
    if (object instanceof Mesh) object.castShadow = object.receiveShadow = true
    if (object.userData?.bind?.effect === 'yaw') object.rotation.y = (90 - PREVAILING_DEG) * Math.PI / 180
    if (object.userData?.bind?.effect === 'rotor') object.rotation.x = .4
  })
  turbines.forEach(([x, z], n) => {
    const copy: Object3D = n ? model.clone(true) : model
    copy.position.set(x, height(x, z) - .3, z)
    copy.name = `WTG-${n + 1}`
    copy.userData.equipmentId = `generator-${n + 1}`
    equipment.add(copy)
  })
  repaint?.()
}

export function egeResExterior(options: { repaint?: () => void } = {}) {
  const root = new Group(), boundary = new Group(), buildings = new Group(), equipment = new Group()
  boundary.name = 'boundary'; buildings.name = 'buildings'; equipment.name = 'equipment'
  root.add(boundary, buildings, equipment)
  const height = makeHeight()
  root.add(ground(height, options.repaint))
  const gravel = new MeshLambertMaterial({ color: '#c6b99b' })
  for (const road of roads) boundary.add(new Mesh(ribbon(road.points, road.kind === 'track' ? 4 : 6, .5, height), gravel))
  const pad = new CircleGeometry(1, 28).rotateX(-Math.PI / 2)
  for (const [x, z] of turbines) {
    const apron = new Mesh(pad, gravel)
    apron.scale.set(22, 1, 15); apron.position.set(x, height(x, z) + .45, z); apron.receiveShadow = true
    boundary.add(apron)
  }
  // Substation: the mapped yard outline, a gravel yard, a control building and a transformer.
  const xs = substation.map(p => p[0]), zs = substation.map(p => p[1])
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cz = (Math.min(...zs) + Math.max(...zs)) / 2
  const w = Math.max(...xs) - Math.min(...xs) + 16, d = Math.max(...zs) - Math.min(...zs) + 16, y = height(cx, cz)
  const yard = new Mesh(new BoxGeometry(w, .4, d), gravel)
  yard.position.set(cx, y + .1, cz); yard.receiveShadow = true; boundary.add(yard)
  const fence = new MeshLambertMaterial({ color: '#798f8a' })
  for (const [fx, fz, fw, fd] of [[cx, cz - d / 2, w, .2], [cx, cz + d / 2, w, .2], [cx - w / 2, cz, .2, d], [cx + w / 2, cz, .2, d]]) {
    const post = new Mesh(new BoxGeometry(fw, 2.2, fd), fence); post.position.set(fx, y + 1.2, fz); boundary.add(post)
  }
  const house = new Mesh(new BoxGeometry(14, 4.2, 8), new MeshLambertMaterial({ color: '#d8d9c6' }))
  house.position.set(cx - w / 4, y + 2.2, cz); house.castShadow = true; buildings.add(house)
  const transformer = new Mesh(new BoxGeometry(4.5, 4, 3.2), new MeshLambertMaterial({ color: '#5f7366' }))
  transformer.position.set(cx + w / 5, y + 2.2, cz); transformer.castShadow = true; equipment.add(transformer)
  // Maquis shrubs scattered on the slopes, as in Atlas's representative ridge.
  let seed = 53
  const random = () => { seed = (1664525 * seed + 1013904223) >>> 0; return seed / 4294967296 }
  const shrubs = new InstancedMesh(new IcosahedronGeometry(1, 1), new MeshLambertMaterial({ color: 'white' }), 2400)
  const pose = new Pose(), tint = new Color()
  let count = 0
  for (let i = 0; i < 9000 && count < shrubs.count; i++) {
    const x = (random() - .5) * 2 * (terrainGrid.halfX - EDGE), z = (random() - .5) * 2 * (terrainGrid.halfZ - EDGE)
    if (turbines.some(([tx, tz]) => Math.hypot(x - tx, z - tz) < 26)) continue
    if (roads.some(road => road.points.some(([rx, rz]) => Math.hypot(x - rx, z - rz) < 12))) continue
    const size = 1.2 + random() * 2.6
    pose.position.set(x, height(x, z) + size * .3, z); pose.scale.set(size * 1.6, size * .7, size * 1.15)
    pose.rotation.set(.14, random() * Math.PI, .09); pose.updateMatrix()
    shrubs.setMatrixAt(count, pose.matrix)
    shrubs.setColorAt(count++, tint.set(random() > .55 ? '#4f5940' : '#686a45'))
  }
  shrubs.count = count; shrubs.castShadow = true; boundary.add(shrubs)
  const abort = new AbortController()
  root.userData.abort = abort
  void placeTurbines(equipment, height, abort.signal, options.repaint).catch(() => undefined)
  return root
}
