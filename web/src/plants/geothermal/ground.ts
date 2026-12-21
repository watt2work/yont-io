import { Box3, type Material, type Mesh, MirroredRepeatWrapping, SRGBColorSpace, TextureLoader, Vector3 } from 'three'
import soil from '../solar/media/soil.webp'

// The ground of the Gediz JES site, shared by Plants, the plant tour and Atlas. The terrain colour
// (vineyards, stubble, maquis, roads) is baked into the GLB at about a metre a pixel; close up it
// blurs, so a dry-soil detail breaks it up within a few metres, as the Yeşilırmak ground does with
// its woodland floor. The detail only modulates brightness: the baked land cover keeps its colour.

/** Adds the soil detail to the terrain material(s); `repaint` runs once the texture has loaded. */
export function dressGround(mesh: Mesh, repaint?: () => void) {
  const detail = new TextureLoader().load(soil, () => repaint?.())
  detail.colorSpace = SRGBColorSpace; detail.wrapS = detail.wrapT = MirroredRepeatWrapping; detail.anisotropy = 4
  for (const material of [mesh.material].flat() as Material[]) {
    const key = material.customProgramCacheKey()
    material.addEventListener('dispose', () => detail.dispose())
    material.onBeforeCompile = shader => {
      shader.uniforms.soilDetail = { value: detail }
      shader.vertexShader = 'varying vec3 groundPoint;\n' + shader.vertexShader.replace('#include <worldpos_vertex>',
        '#include <worldpos_vertex>\ngroundPoint = (modelMatrix * vec4(transformed, 1.0)).xyz;')
      shader.fragmentShader = 'uniform sampler2D soilDetail; varying vec3 groundPoint;\n' + shader.fragmentShader.replace('#include <map_fragment>',
        `#include <map_fragment>
        // Two scales against visible tiling; the soil averages about 0.54 in luminance.
        vec3 near = texture2D(soilDetail, groundPoint.xz * .25).rgb, far = texture2D(soilDetail, groundPoint.xz * .031).rgb;
        float grain = dot(near * .65 + far * .35, vec3(.333)) * 1.85;
        diffuseColor.rgb *= mix(1., grain, .55);`)
    }
    material.customProgramCacheKey = () => `${key}|jes-ground-v1`
    material.needsUpdate = true
  }
}

/**
 * Terrain height on a regular grid, rasterised once from the terrain triangles (world frame), for the
 * walk and the camera floor: a ray per step against 240 000 triangles would cost far more.
 */
export function heightField(mesh: Mesh, step = 4) {
  mesh.updateWorldMatrix(true, false)
  const geometry = mesh.geometry, position = geometry.attributes.position, index = geometry.index
  const box = new Box3().setFromObject(mesh)
  const x0 = box.min.x, z0 = box.min.z, nx = Math.ceil((box.max.x - x0) / step) + 1, nz = Math.ceil((box.max.z - z0) / step) + 1
  const heights = new Float32Array(nx * nz).fill(Number.NaN)
  const a = new Vector3(), b = new Vector3(), c = new Vector3()
  const count = index ? index.count : position.count
  for (let t = 0; t < count; t += 3) {
    const [ia, ib, ic] = index ? [index.getX(t), index.getX(t + 1), index.getX(t + 2)] : [t, t + 1, t + 2]
    a.fromBufferAttribute(position, ia).applyMatrix4(mesh.matrixWorld)
    b.fromBufferAttribute(position, ib).applyMatrix4(mesh.matrixWorld)
    c.fromBufferAttribute(position, ic).applyMatrix4(mesh.matrixWorld)
    const det = (b.z - c.z) * (a.x - c.x) + (c.x - b.x) * (a.z - c.z)
    if (Math.abs(det) < 1e-6) continue // a vertical skirt face
    const i0 = Math.max(0, Math.ceil((Math.min(a.x, b.x, c.x) - x0) / step)), i1 = Math.min(nx - 1, Math.floor((Math.max(a.x, b.x, c.x) - x0) / step))
    const j0 = Math.max(0, Math.ceil((Math.min(a.z, b.z, c.z) - z0) / step)), j1 = Math.min(nz - 1, Math.floor((Math.max(a.z, b.z, c.z) - z0) / step))
    for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
      const x = x0 + i * step, z = z0 + j * step
      const u = ((b.z - c.z) * (x - c.x) + (c.x - b.x) * (z - c.z)) / det
      const v = ((c.z - a.z) * (x - c.x) + (a.x - c.x) * (z - c.z)) / det, w = 1 - u - v
      if (u < -1e-4 || v < -1e-4 || w < -1e-4) continue
      const y = u * a.y + v * b.y + w * c.y
      const k = j * nx + i
      if (!(heights[k] >= y)) heights[k] = y // the top surface where faces overlap
    }
  }
  const low = box.min.y
  const at = (i: number, j: number) => { const h = heights[Math.min(nz - 1, Math.max(0, j)) * nx + Math.min(nx - 1, Math.max(0, i))]; return Number.isNaN(h) ? low : h }
  return {
    bounds: { x0, x1: box.max.x, z0, z1: box.max.z },
    /** Bilinear height at (x, z), clamped at the edges. */
    height(x: number, z: number) {
      const fx = (x - x0) / step, fz = (z - z0) / step, i = Math.floor(fx), j = Math.floor(fz), u = fx - i, w = fz - j
      return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - w) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * w
    },
  }
}
export type HeightField = ReturnType<typeof heightField>
