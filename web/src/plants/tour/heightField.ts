import { type Mesh, Vector3 } from 'three'

/**
 * The height of a ground mesh under a point, on its own triangles (as a ray straight down would find it), from
 * the triangles bucketed once on a coarse horizontal grid. A ray through the whole mesh (Ege RES's ridge is
 * about a million triangles) cost some 100 ms a frame in the tour, and a walking step casts several.
 */
export type HeightField = (x: number, z: number) => number | undefined
export function heightField(mesh: Mesh, cells = 256): HeightField {
  mesh.updateWorldMatrix(true, false)
  const position = mesh.geometry.attributes.position, index = mesh.geometry.index?.array
  const n = position.count, xs = new Float32Array(n), ys = new Float32Array(n), zs = new Float32Array(n), v = new Vector3()
  let x0 = Infinity, z0 = Infinity, x1 = -Infinity, z1 = -Infinity
  for (let i = 0; i < n; i++) {
    v.fromBufferAttribute(position, i).applyMatrix4(mesh.matrixWorld)
    xs[i] = v.x; ys[i] = v.y; zs[i] = v.z
    x0 = Math.min(x0, v.x); x1 = Math.max(x1, v.x); z0 = Math.min(z0, v.z); z1 = Math.max(z1, v.z)
  }
  const corner = index ? (k: number) => index[k] : (k: number) => k
  const triangles = Math.floor((index ? index.length : n) / 3)
  const cell = Math.max(1e-3, Math.max(x1 - x0, z1 - z0) / cells)
  const columns = Math.floor((x1 - x0) / cell) + 1, rows = Math.floor((z1 - z0) / cell) + 1
  const column = (x: number) => Math.floor((x - x0) / cell), row = (z: number) => Math.floor((z - z0) / cell)
  // Every triangle goes into each cell its footprint's box touches: counted, then laid out in one array.
  const span = (t: number) => {
    const a = corner(3 * t), b = corner(3 * t + 1), c = corner(3 * t + 2)
    return [column(Math.min(xs[a], xs[b], xs[c])), column(Math.max(xs[a], xs[b], xs[c])), row(Math.min(zs[a], zs[b], zs[c])), row(Math.max(zs[a], zs[b], zs[c]))]
  }
  const start = new Uint32Array(columns * rows + 1)
  for (let t = 0; t < triangles; t++) {
    const [c0, c1, r0, r1] = span(t)
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) start[r * columns + c + 1]++
  }
  for (let k = 1; k < start.length; k++) start[k] += start[k - 1]
  const list = new Uint32Array(start[start.length - 1]), fill = start.slice(0, -1)
  for (let t = 0; t < triangles; t++) {
    const [c0, c1, r0, r1] = span(t)
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) list[fill[r * columns + c]++] = t
  }
  return (x, z) => {
    const c = column(x), r = row(z)
    if (c < 0 || r < 0 || c >= columns || r >= rows) return undefined
    let top: number | undefined
    for (let k = start[r * columns + c], end = start[r * columns + c + 1]; k < end; k++) {
      const t = list[k], a = corner(3 * t), b = corner(3 * t + 1), d = corner(3 * t + 2)
      const det = (zs[b] - zs[d]) * (xs[a] - xs[d]) + (xs[d] - xs[b]) * (zs[a] - zs[d])
      if (Math.abs(det) < 1e-12) continue
      const u = ((zs[b] - zs[d]) * (x - xs[d]) + (xs[d] - xs[b]) * (z - zs[d])) / det
      const w = ((zs[d] - zs[a]) * (x - xs[d]) + (xs[a] - xs[d]) * (z - zs[d])) / det
      if (u < -1e-6 || w < -1e-6 || u + w > 1 + 1e-6) continue
      const y = u * ys[a] + w * ys[b] + (1 - u - w) * ys[d]
      if (top === undefined || y > top) top = y
    }
    return top
  }
}
