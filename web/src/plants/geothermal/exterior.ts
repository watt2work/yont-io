import { Box3, type BufferAttribute, type BufferGeometry, Float32BufferAttribute, Group, type Material, Matrix3, Mesh, type Object3D, Vector3 } from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import { dressGround } from './ground'
import { modelUrl } from './model'

// Gediz JES in Atlas: the same site GLB that Plants shows (plants/jes/yont_io.py), on its measured
// terrain (GLO-30) with the plant, the three production wells, the reinjection well, the field
// pipelines and the 154 kV tie. Atlas draws its own map around it, so the context and horizon
// rings are dropped and the terrain settles to the map plane at its border. Local axes are
// east/up/south in metres from the plant centre, which is the catalogue point.
const SETTLE = 450 // m over which the terrain's relief settles to the map plane at its border
const FADE = 240 // m over which the terrain's border fades into the map
const FLOOR_QUANTILE = .05 // relief below this height share is laid flat on the map plane
const BIN = 30 // m, height lookup for draping long objects over the settled border

type Relief = { floor: number; settle: (x: number, z: number) => number; height: (x: number, z: number) => number }
const smooth = (t: number) => { const c = Math.max(0, Math.min(1, t)); return c * c * (3 - 2 * c) }

// World-space float copy of a (possibly quantised) geometry; normals follow, other attributes are kept.
function bake(mesh: Mesh) {
  const source = mesh.geometry as BufferGeometry, geometry = source.clone()
  const position = source.getAttribute('position'), out = new Float32Array(position.count * 3), v = new Vector3()
  for (let i = 0; i < position.count; i++) v.fromBufferAttribute(position, i).applyMatrix4(mesh.matrixWorld).toArray(out, i * 3)
  geometry.setAttribute('position', new Float32BufferAttribute(out, 3))
  const normal = source.getAttribute('normal')
  if (normal) {
    const normals = new Float32Array(normal.count * 3), matrix = new Matrix3().getNormalMatrix(mesh.matrixWorld)
    for (let i = 0; i < normal.count; i++) v.fromBufferAttribute(normal, i).applyMatrix3(matrix).normalize().toArray(normals, i * 3)
    geometry.setAttribute('normal', new Float32BufferAttribute(normals, 3))
  }
  return geometry
}

function relief(terrain: BufferGeometry): Relief {
  const position = terrain.getAttribute('position'), box = new Box3().setFromBufferAttribute(position as BufferAttribute)
  const cx = (box.min.x + box.max.x) / 2, cz = (box.min.z + box.max.z) / 2
  const halfX = (box.max.x - box.min.x) / 2, halfZ = (box.max.z - box.min.z) / 2
  const heights = Float32Array.from({ length: position.count }, (_, i) => position.getY(i)).sort()
  const floor = heights[Math.floor(FLOOR_QUANTILE * (heights.length - 1))]
  // Mean height per BIN cell, read bilinearly between cell centres.
  const nx = Math.ceil(2 * halfX / BIN) + 1, nz = Math.ceil(2 * halfZ / BIN) + 1
  const sum = new Float64Array(nx * nz), count = new Uint32Array(nx * nz)
  for (let i = 0; i < position.count; i++) {
    const c = Math.round((position.getZ(i) - box.min.z) / BIN) * nx + Math.round((position.getX(i) - box.min.x) / BIN)
    sum[c] += position.getY(i); count[c]++
  }
  const cell = (i: number, k: number) => {
    const c = Math.min(nz - 1, Math.max(0, k)) * nx + Math.min(nx - 1, Math.max(0, i))
    return count[c] ? sum[c] / count[c] : floor
  }
  return {
    floor,
    settle: (x, z) => smooth(Math.min(halfX - Math.abs(x - cx), halfZ - Math.abs(z - cz)) / SETTLE),
    height: (x, z) => {
      const fx = (x - box.min.x) / BIN, fz = (z - box.min.z) / BIN, i = Math.floor(fx), k = Math.floor(fz), u = fx - i, w = fz - k
      return (cell(i, k) * (1 - u) + cell(i + 1, k) * u) * (1 - w) + (cell(i, k + 1) * (1 - u) + cell(i + 1, k + 1) * u) * w
    },
  }
}

// How far the settled terrain lies below the measured terrain at (x, z).
const sink = (r: Relief, x: number, z: number, h = r.height(x, z)) => h - (r.floor + Math.max(0, h - r.floor) * r.settle(x, z))

function settleTerrain(mesh: Mesh, r: Relief) {
  const geometry = mesh.geometry, position = geometry.getAttribute('position')
  const box = new Box3().setFromBufferAttribute(position as BufferAttribute), colours = new Float32Array(position.count * 4)
  for (let i = 0; i < position.count; i++) {
    const x = position.getX(i), z = position.getZ(i)
    position.setY(i, position.getY(i) - sink(r, x, z, position.getY(i)))
    const edge = Math.min(x - box.min.x, box.max.x - x, z - box.min.z, box.max.z - z)
    colours.set([1, 1, 1, smooth(edge / FADE)], i * 4)
  }
  position.needsUpdate = true
  geometry.setAttribute('color', new Float32BufferAttribute(colours, 4))
  geometry.computeVertexNormals(); geometry.computeBoundingBox(); geometry.computeBoundingSphere()
  for (const material of [mesh.material].flat() as (Material & { vertexColors: boolean })[]) {
    material.vertexColors = true; material.transparent = true; material.needsUpdate = true
  }
  mesh.receiveShadow = true; mesh.castShadow = false; mesh.renderOrder = -1
}

// Long runs (the 154 kV line, field pipelines) follow the settled border vertex by vertex;
// everything else moves as a rigid body with the ground under its centre.
function drape(node: Object3D, r: Relief) {
  const box = new Box3().setFromObject(node), size = box.getSize(new Vector3()), centre = box.getCenter(new Vector3())
  if (Math.hypot(size.x, size.z) < 120) { node.position.y -= sink(r, centre.x, centre.z); return }
  const meshes: Mesh[] = []
  node.traverse(object => { if (object instanceof Mesh) meshes.push(object) })
  const baked = meshes.map(bake)
  meshes.forEach((mesh, n) => {
    const geometry = baked[n], position = geometry.getAttribute('position')
    for (let i = 0; i < position.count; i++) position.setY(i, position.getY(i) - sink(r, position.getX(i), position.getZ(i)))
    geometry.computeBoundingSphere()
    mesh.geometry.dispose()
    mesh.geometry = geometry
  })
  // The baked vertices are in site metres already.
  node.traverse(object => { object.position.set(0, 0, 0); object.quaternion.identity(); object.scale.set(1, 1, 1) })
  node.updateMatrixWorld(true)
}

async function place(layers: Record<'buildings' | 'equipment', Group>, context: Group, signal: AbortSignal, repaint?: () => void) {
  const response = await fetch(modelUrl, { signal })
  if (!response.ok) return
  const gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(await response.arrayBuffer(), '')
  const site = gltf.scene
  site.updateMatrixWorld(true)
  const nodes = [...site.children]
  const terrainNode = nodes.find(node => node.userData?.role === 'terrain')
  if (!(terrainNode instanceof Mesh) || signal.aborted) { disposeTree(site); return }
  const terrain = new Mesh(bake(terrainNode), terrainNode.material)
  terrainNode.geometry.dispose()
  const r = relief(terrain.geometry)
  settleTerrain(terrain, r)
  dressGround(terrain, repaint)
  for (const node of nodes) {
    site.remove(node)
    if (node === terrainNode) continue
    if (node.userData?.role === 'ring') { disposeTree(node); continue }
    node.traverse(object => { if (object instanceof Mesh) object.castShadow = object.receiveShadow = true })
    drape(node, r)
    const target = typeof node.userData?.equipmentId === 'string' ? layers.equipment :
      node.name.startsWith('ENH') ? context : layers.buildings
    target.add(node)
  }
  context.add(terrain)
  // The lowest relief share sits on the map plane.
  for (const group of [context, layers.buildings, layers.equipment]) group.position.y = -r.floor
  repaint?.()
}

function disposeTree(node: Object3D) {
  node.traverse(object => {
    if (!(object instanceof Mesh)) return
    object.geometry.dispose()
    for (const material of [object.material].flat() as Material[]) material.dispose()
  })
}

export function gedizJesExterior(options: { repaint?: () => void } = {}) {
  // Named children are Atlas layers; the unnamed context (terrain, 154 kV line) is always drawn.
  const root = new Group(), context = new Group(), buildings = new Group(), equipment = new Group()
  buildings.name = 'buildings'; equipment.name = 'equipment'
  root.add(context, buildings, equipment)
  const abort = new AbortController()
  root.userData.abort = abort
  void place({ buildings, equipment }, context, abort.signal, options.repaint).catch(() => undefined)
  return root
}

/**
 * Atlas cameras for the inspection views of Gediz JES (atlas/modelledShots.ts): the point looked at, east and
 * south of the catalogue point in metres, which is the plant centre.
 */
export const gedizJesViews = {
  site: { at: [0, -50], zoom: 16.4, pitch: 56, bearing: -26 },
  plant: { at: [-15, -10], zoom: 18, pitch: 58, bearing: -26 },
  substation: { at: [20, -92], zoom: 18.6, pitch: 55, bearing: -26 },
} as const
export const gedizJesShot = (view?: string) => gedizJesViews[view === 'plant' || view === 'substation' ? view : 'site']
