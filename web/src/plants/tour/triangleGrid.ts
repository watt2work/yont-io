import { BackSide, DoubleSide, InstancedMesh, Matrix4, Mesh, Ray, Vector3, type Material, type Object3D } from 'three'

/**
 * The structures' triangles in world space, bucketed on a horizontal grid, for the walk's short rays. Testing
 * the meshes themselves meant every step walked the instances and merged batches of the whole site (some
 * 400 000 triangles in 180 meshes, most of them instanced) up to nine times a frame; the grid tests only the
 * few cells a step crosses.
 */
export type TriangleGrid = { hit(origin: Vector3, direction: Vector3, far: number): number | undefined }
const grids = new WeakMap<Object3D, TriangleGrid>()
export function triangleGrid(objects: Object3D[], cell = 4): TriangleGrid {
  const cached = objects[0] && grids.get(objects[0])
  if (cached) return cached
  const tri: number[] = [], cull: boolean[] = [], cells = new Map<number, number[]>()
  const key = (i: number, j: number) => i * 8192 + j
  const a = new Vector3(), b = new Vector3(), c = new Vector3(), world = new Matrix4(), one = new Matrix4()
  for (const root of objects) {
    root.updateWorldMatrix(true, true)
    root.traverse(o => {
      if (!(o instanceof Mesh)) return
      const position = o.geometry.attributes.position, index = o.geometry.index
      if (!position) return
      const side = (o.material as Material).side, count = index ? index.count : position.count
      const copies = o instanceof InstancedMesh ? o.count : 1
      for (let k = 0; k < copies; k++) {
        world.copy(o.matrixWorld)
        if (o instanceof InstancedMesh) { o.getMatrixAt(k, one); world.multiply(one) }
        for (let t = 0; t < count; t += 3) {
          const [ia, ib, ic] = index ? [index.getX(t), index.getX(t + 1), index.getX(t + 2)] : [t, t + 1, t + 2]
          a.fromBufferAttribute(position, ia).applyMatrix4(world); b.fromBufferAttribute(position, ib).applyMatrix4(world); c.fromBufferAttribute(position, ic).applyMatrix4(world)
          if (side === BackSide) tri.push(c.x, c.y, c.z, b.x, b.y, b.z, a.x, a.y, a.z)
          else tri.push(a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z)
          const n = cull.push(side !== DoubleSide) - 1
          const i0 = Math.floor(Math.min(a.x, b.x, c.x) / cell), i1 = Math.floor(Math.max(a.x, b.x, c.x) / cell)
          const j0 = Math.floor(Math.min(a.z, b.z, c.z) / cell), j1 = Math.floor(Math.max(a.z, b.z, c.z) / cell)
          for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) {
            const list = cells.get(key(i, j)); if (list) list.push(n); else cells.set(key(i, j), [n])
          }
        }
      }
    })
  }
  const data = new Float32Array(tri), seen = new Uint32Array(cull.length), r = new Ray(), point = new Vector3()
  let stamp = 0
  const grid: TriangleGrid = {
    /** Distance to the nearest triangle along the ray within far (faces culled as their materials cull them). */
    hit(origin, direction, far) {
      r.set(origin, direction); stamp++
      const ex = origin.x + direction.x * far, ez = origin.z + direction.z * far
      let best: number | undefined
      for (let i = Math.floor(Math.min(origin.x, ex) / cell); i <= Math.floor(Math.max(origin.x, ex) / cell); i++)
        for (let j = Math.floor(Math.min(origin.z, ez) / cell); j <= Math.floor(Math.max(origin.z, ez) / cell); j++)
          for (const n of cells.get(key(i, j)) ?? []) {
            if (seen[n] === stamp) continue
            seen[n] = stamp
            const o = n * 9
            a.set(data[o], data[o + 1], data[o + 2]); b.set(data[o + 3], data[o + 4], data[o + 5]); c.set(data[o + 6], data[o + 7], data[o + 8])
            if (!r.intersectTriangle(a, b, c, cull[n], point)) continue
            const d = point.distanceTo(origin)
            if (d <= far && (best == null || d < best)) best = d
          }
      return best
    },
  }
  if (objects[0]) grids.set(objects[0], grid)
  return grid
}
