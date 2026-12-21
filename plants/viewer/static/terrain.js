// Terrain material: the generated ground maps blended with the CC0 detail library (TSL).
//
// Close up, each pixel takes the two strongest of the eight ground materials from the splat
// weights and blends them by their own relief, so stones and roots break through the
// borders. Further away the detail fades into the generated far-field image and is not
// sampled at all (a real branch, not a zero weight). Shading uses the terrain normal map,
// finer than the mesh, with the detail normals on top.
//
// Steep ground (gorge walls, cuts) would stretch a top-down projection, so there the library
// is projected sideways on the dominant horizontal axis instead; a band of slopes blends both.
//
// Cost per detailed pixel: 4 map samples + 2 materials x (two colour scales + normal) per
// projection; the low profile drops the second colour scale.
import * as THREE from 'three/webgpu'
import {
  Fn, If, abs, cameraPosition, cameraViewMatrix, dFdx, dFdy, float, int, luminance, min, mix, normalGeometry, positionWorld, select,
  smoothstep, struct, texture, uniform, uniformArray, vec2, vec3, vec4,
} from 'three/tsl'

export const terrainSettings = {
  detailNear: uniform(120), // metres: full detail up to here
  detailFar: uniform(480), // and none beyond
  blendDepth: uniform(0.12), // relief blend: smaller is crisper
  steep: uniform(new THREE.Vector2(0.93, 0.8)), // ground normal y: side projection starts / is full
  smoothSlope: uniform(new THREE.Vector3(0.95, 0.75, 0.8)), // normal y: mesh normal starts / is full, its share
}

// Wet valley: the stream bed shines a little, soil and litter stay matt.
const ROUGHNESS = { forest_floor: 0.95, meadow: 0.9, mossy_rock: 0.85, bare_rock: 0.78, river_bed: 0.55, gravel: 0.88, cut_soil: 0.93, bank: 0.8 }
// How much of a material's hue comes from the far map instead of its own texture: the forest
// is seen from above, so its texture only adds crown relief to the canopy colours there.
const TINT = { forest_floor: 1, meadow: 0.5, gravel: 1 } // gravel takes the far map's hue: yards stay gravel, roads turn asphalt

// The context ring's look at a world position: what the near terrain fades into at its edge.
// (Its colour map carries the crown clumps, painted in plants.hes.rings.)
function ringLook(edge, world) {
  const [x0, z0, x1, z1] = edge.extent
  const uv = vec2(world.x.sub(x0).div(x1 - x0), world.z.sub(z0).div(z1 - z0))
  const map = texture(edge.colour, uv)
  return {
    albedo: map.rgb,
    normal: texture(edge.normal, uv).xyz.mul(2).sub(1).normalize(),
    sea: map.a,
  }
}

const TerrainOut = struct({ albedo: 'vec3', normal: 'vec3', roughness: 'float' }, 'TerrainOut')

// quality.wide: second, larger colour repeat that hides tiling (off on the low profile).
// quality.edge: the context ring's maps ({ extent, colour, normal }); the last ~800 m of the
// near terrain fade into them, so its border does not show against the coarser ring.
export const EDGE_FADE = [120, 900] // metres in from the border: ring look / own look

export function terrainMaterial({ extent, maps, library, quality = {} }) {
  const wideTiling = quality.wide ?? true
  const [x0, z0, x1, z1] = extent
  const world = positionWorld
  const inverseTile = uniformArray(library.materials.map(m => 1 / m.tile), 'float')
  const averages = uniformArray(library.materials.map(m => new THREE.Vector3(...m.average)), 'vec3')
  // The library may set each material's roughness; the valley table is the fallback.
  const roughness = uniformArray(library.materials.map(m => m.roughness ?? ROUGHNESS[m.id] ?? 0.9), 'float')
  const tint = uniformArray(library.materials.map(m => m.tint ?? TINT[m.id] ?? 0), 'float')

  const shade = Fn(() => {
    const mapUv = vec2(world.x.sub(x0).div(x1 - x0), world.z.sub(z0).div(z1 - z0)).toVar('terrainUv')
    const macro = texture(maps.macro, mapUv).toVar('terrainFar')
    // The normal map's texels (about 3 m) stretch down steep slopes into streaks; there the
    // mesh's own smooth normal takes over most of the shading (its scale is uniform, so the
    // geometry normal is already the world direction).
    const mapped = texture(maps.normal, mapUv).xyz.mul(2).sub(1).normalize().toVar('terrainMapped')
    const smooth = smoothstep(terrainSettings.smoothSlope.x, terrainSettings.smoothSlope.y, mapped.y).mul(terrainSettings.smoothSlope.z)
    const ground = mix(mapped, normalGeometry.normalize(), smooth).normalize().toVar('terrainGround')
    const detail = float(1).sub(smoothstep(terrainSettings.detailNear, terrainSettings.detailFar, world.sub(cameraPosition).length())).toVar('terrainDetail')
    // Screen-space gradients must be taken outside the branches (uniform control flow).
    const top = vec2(world.x, world.z.negate())
    const sideX = vec2(world.z, world.y) // walls facing +-x
    const sideZ = vec2(world.x, world.y) // walls facing +-z
    const gTop = [dFdx(top).toVar('terrainDxTop'), dFdy(top).toVar('terrainDyTop')]
    const gSideX = [dFdx(sideX).toVar('terrainDxSideX'), dFdy(sideX).toVar('terrainDySideX')]
    const gSideZ = [dFdx(sideZ).toVar('terrainDxSideZ'), dFdy(sideZ).toVar('terrainDySideZ')]

    const albedo = macro.rgb.toVar('terrainAlbedo')
    const normal = ground.toVar('terrainNormal')
    const rough = float(0.92).toVar('terrainRough')

    If(detail.greaterThan(0.002), () => {
      const s0 = texture(maps.splat[0], mapUv)
      const s1 = texture(maps.splat[1], mapUv)
      // The two strongest materials and their weights.
      const weights = [s0.x, s0.y, s0.z, s0.w, s1.x, s1.y, s1.z, s1.w]
      let i1 = int(0), w1 = weights[0], i2 = int(0), w2 = float(-1)
      for (let k = 1; k < weights.length; k++) {
        const wk = weights[k]
        const best = wk.greaterThan(w1)
        const second = wk.greaterThan(w2)
        const n2 = select(best, i1, select(second, int(k), i2)).toVar(`pickB${k}`)
        const v2 = select(best, w1, select(second, wk, w2)).toVar(`weightB${k}`)
        i1 = select(best, int(k), i1).toVar(`pickA${k}`)
        w1 = select(best, wk, w1).toVar(`weightA${k}`)
        i2 = n2
        w2 = v2
      }
      // The far map's hue, blurred: its crown clumps are drawn top-down and would smear down
      // steep slopes; the detail texture brings the fine pattern back.
      const hue = texture(maps.macro, mapUv).level(3).rgb.toVar('terrainHue')
      const total = w1.add(w2.max(0)).max(1e-4)
      const share1 = w1.div(total).toVar('terrainShare1')
      const share2 = w2.max(0).div(total).toVar('terrainShare2')

      const sample = (index, uvBase, [gx, gy]) => {
        const inv = inverseTile.element(index)
        const uv = uvBase.mul(inv)
        const average = averages.element(index)
        const near = texture(library.albedo, uv).depth(index).grad(gx.mul(inv), gy.mul(inv)).rgb
        let colour = near
        if (wideTiling) {
          // Repetition breaker: a second, larger and shifted repeat; the mix keeps one sample's contrast.
          const wideInv = inv.mul(0.317)
          const wide = texture(library.albedo, uv.mul(0.317).add(vec2(0.37, 0.71))).depth(index).grad(gx.mul(wideInv), gy.mul(wideInv)).rgb
          colour = near.add(wide).mul(0.5).sub(average).mul(1.35).add(average)
        }
        // Hue from the far map, brightness pattern from the texture.
        const tinted = hue.mul(luminance(colour).div(luminance(average).max(1e-3)))
        colour = mix(colour, tinted, tint.element(index))
        const tangent = texture(library.normal, uv).depth(index).grad(gx.mul(inv), gy.mul(inv)).xyz.mul(2).sub(1)
        // Brighter than the material's mean counts as higher (stones, roots, tufts).
        const relief = luminance(near).div(luminance(average).max(1e-3)).sub(1).mul(0.25)
        return { albedo: colour.max(0), tangent, relief }
      }
      // One projection: relief blend of the two materials; the detail normal is laid on the
      // ground normal along the projection's world axes u, v (whiteout-style).
      const project = (uvBase, grads, u, v) => {
        const a = sample(i1, uvBase, grads)
        const b = sample(i2, uvBase, grads)
        const ha = a.relief.add(share1)
        const hb = b.relief.add(share2)
        const peak = ha.max(hb).sub(terrainSettings.blendDepth)
        const ka = ha.sub(peak).max(0)
        const kb = hb.sub(peak).max(0)
        const t = kb.div(ka.add(kb).max(1e-4))
        const tn = mix(a.tangent, b.tangent, t).mul(detail)
        return {
          albedo: mix(a.albedo, b.albedo, t),
          normal: ground.add(u.mul(tn.x)).add(v.mul(tn.y)),
          roughness: mix(roughness.element(i1), roughness.element(i2), t),
        }
      }

      const side = smoothstep(terrainSettings.steep.x, terrainSettings.steep.y, ground.y).toVar('terrainSide')
      const sumAlbedo = vec3(0).toVar('terrainSumAlbedo')
      const sumNormal = vec3(0).toVar('terrainSumNormal')
      const sumRough = float(0).toVar('terrainSumRough')
      const add = (layer, weight) => {
        sumAlbedo.addAssign(layer.albedo.mul(weight))
        sumNormal.addAssign(layer.normal.mul(weight))
        sumRough.addAssign(layer.roughness.mul(weight))
      }
      If(side.lessThan(0.999), () => {
        add(project(top, gTop, vec3(1, 0, 0), vec3(0, 0, -1)), float(1).sub(side))
      })
      If(side.greaterThan(0.001), () => {
        If(abs(ground.x).greaterThan(abs(ground.z)), () => {
          add(project(sideX, gSideX, vec3(0, 0, 1), vec3(0, 1, 0)), side)
        }).Else(() => {
          add(project(sideZ, gSideZ, vec3(1, 0, 0), vec3(0, 1, 0)), side)
        })
      })
      const nearAlbedo = sumAlbedo.mul(macro.w.mul(0.4).add(0.8))
      albedo.assign(mix(macro.rgb, nearAlbedo, detail))
      normal.assign(sumNormal.normalize())
      rough.assign(mix(float(0.92), sumRough, detail))
    })
    if (quality.edge) {
      const border = min(min(world.x.sub(x0), float(x1).sub(world.x)), min(world.z.sub(z0), float(z1).sub(world.z)))
      const own = smoothstep(EDGE_FADE[0], EDGE_FADE[1], border).toVar('terrainOwn')
      const ring = ringLook(quality.edge, world)
      albedo.assign(mix(ring.albedo, albedo, own))
      normal.assign(mix(ring.normal, normal, own).normalize())
      rough.assign(mix(float(0.95), rough, own))
    }
    return TerrainOut(albedo, normal, rough)
  })
  const out = shade().toVar('terrainOut')

  const material = new THREE.MeshStandardNodeMaterial({ name: 'terrain' })
  material.colorNode = out.get('albedo')
  material.normalNode = cameraViewMatrix.mul(vec4(out.get('normal'), 0)).xyz.normalize()
  material.roughnessNode = out.get('roughness')
  material.metalnessNode = float(0)
  return material
}

// quality: { anisotropy, wide } from the viewer's profile.
export async function loadTerrain(ktx2, base, extras, quality = {}) {
  const library = await (await fetch(base + extras.library)).json()
  const libraryBase = base + extras.library.replace(/[^/]+$/, '')
  const anisotropy = quality.anisotropy ?? 8
  const load = async (url, data, repeat) => {
    const tex = await ktx2.loadAsync(url)
    if (data) tex.colorSpace = THREE.NoColorSpace
    tex.wrapS = tex.wrapT = repeat ? THREE.RepeatWrapping : THREE.ClampToEdgeWrapping
    tex.anisotropy = repeat ? anisotropy : Math.min(anisotropy, 4)
    tex.needsUpdate = true
    return tex
  }
  const [splat0, splat1, macro, normal, albedo, detailNormal] = await Promise.all([
    load(base + extras.maps.splat[0], true, false),
    load(base + extras.maps.splat[1], true, false),
    load(base + extras.maps.macro, false, false),
    load(base + extras.maps.normal, true, false),
    load(libraryBase + library.albedo, false, true),
    load(libraryBase + library.normal, true, true),
  ])
  return {
    material: terrainMaterial({
      extent: extras.extent,
      maps: { splat: [splat0, splat1], macro, normal },
      library: { ...library, albedo, normal: detailNormal },
      quality,
    }),
    library,
    sky: libraryBase + library.sky,
  }
}

// -- rings ---------------------------------------------------------------------------------
// The land round the detailed valley: height grids turned into meshes here, with their colour
// and normal maps. Vertices inside a ring's hole sink below the finer terrain, so the seam
// never shows. `heightAt` answers the true ground height (scene y) for the camera clamp.
const SINK = 25

function ringMaterial(extent, colour, normal) {
  const look = ringLook({ extent, colour, normal }, positionWorld)
  const material = new THREE.MeshStandardNodeMaterial()
  material.colorNode = look.albedo
  material.normalNode = cameraViewMatrix.mul(vec4(look.normal, 0)).xyz.normalize()
  material.roughnessNode = mix(float(0.95), float(0.3), look.sea) // the sea is smoother
  material.metalnessNode = float(0)
  return material
}

export async function loadRings(ktx2, base, rings, datum) {
  const grids = []
  const meshes = []
  let edge = null
  for (const [name, ring] of Object.entries(rings)) {
    const [buffer, colour, normal] = await Promise.all([
      fetch(base + ring.heights).then(r => r.arrayBuffer()),
      ktx2.loadAsync(base + ring.colour),
      ktx2.loadAsync(base + ring.normal),
    ])
    normal.colorSpace = THREE.NoColorSpace
    for (const tex of [colour, normal]) { tex.anisotropy = 8; tex.needsUpdate = true }
    const raw = new Uint16Array(buffer)
    const [cols, rows] = ring.size
    const [x0, z0, x1, z1] = ring.extent
    const [hx0, hz0, hx1, hz1] = ring.hole
    const dx = (x1 - x0) / (cols - 1), dz = (z1 - z0) / (rows - 1)
    const heights = new Float32Array(cols * rows)
    const inside = new Uint8Array(cols * rows)
    const positions = new Float32Array(cols * rows * 3)
    for (let k = 0; k < rows; k++) {
      const z = z0 + k * dz
      for (let i = 0; i < cols; i++) {
        const v = k * cols + i
        const x = x0 + i * dx
        heights[v] = raw[v] * ring.scale + ring.offset - datum
        inside[v] = x > hx0 && x < hx1 && z > hz0 && z < hz1 ? 1 : 0
        positions.set([x, heights[v] - (inside[v] ? SINK : 0), z], v * 3)
      }
    }
    const indices = []
    for (let k = 0; k < rows - 1; k++) {
      for (let i = 0; i < cols - 1; i++) {
        const a = k * cols + i, b = a + 1, c = a + cols, d = c + 1
        if (inside[a] && inside[b] && inside[c] && inside[d]) continue
        indices.push(a, c, b, b, c, d)
      }
    }
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    geometry.setIndex(new THREE.BufferAttribute(new Uint32Array(indices), 1))
    geometry.computeVertexNormals()
    geometry.computeBoundingSphere()
    const mesh = new THREE.Mesh(geometry, ringMaterial(ring.extent, colour, normal))
    if (name === 'context') edge = { extent: ring.extent, colour, normal }
    mesh.name = name
    mesh.userData.role = 'ring'
    meshes.push(mesh)
    grids.push({ x0, z0, dx, dz, cols, rows, heights })
  }
  // Finest grid first.
  grids.sort((a, b) => a.dx - b.dx)
  function heightAt(x, z) {
    for (const g of grids) {
      const fx = (x - g.x0) / g.dx, fz = (z - g.z0) / g.dz
      if (fx < 0 || fz < 0 || fx > g.cols - 1 || fz > g.rows - 1) continue
      const i = Math.min(Math.floor(fx), g.cols - 2), k = Math.min(Math.floor(fz), g.rows - 2)
      const u = fx - i, w = fz - k, h = g.heights, v = k * g.cols + i
      return (h[v] * (1 - u) + h[v + 1] * u) * (1 - w) + (h[v + g.cols] * (1 - u) + h[v + g.cols + 1] * u) * w
    }
    return 0
  }
  return { meshes, heightAt, edge }
}

// The detailed terrain as a height grid for the camera: its graded mesh (4 m in the valley,
// 20 m at the edge) is not a regular grid, so its triangles are rasterised once into `cell` m
// cells. Where triangles overlap (basin wall patches) the higher one wins. Returns null outside.
export function meshHeights(mesh, cell = 4) {
  mesh.updateMatrixWorld()
  const pos = mesh.geometry.attributes.position, index = mesh.geometry.index
  const box = new THREE.Box3().setFromObject(mesh)
  const x0 = box.min.x, z0 = box.min.z
  const cols = Math.ceil((box.max.x - x0) / cell) + 1, rows = Math.ceil((box.max.z - z0) / cell) + 1
  const h = new Float32Array(cols * rows).fill(NaN)
  const P = new Float32Array(pos.count * 3)
  const v = new THREE.Vector3()
  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i).applyMatrix4(mesh.matrixWorld)
    P[3 * i] = v.x; P[3 * i + 1] = v.y; P[3 * i + 2] = v.z
  }
  const n = index ? index.count : pos.count
  for (let t = 0; t < n; t += 3) {
    const a = 3 * (index ? index.getX(t) : t), b = 3 * (index ? index.getX(t + 1) : t + 1), c = 3 * (index ? index.getX(t + 2) : t + 2)
    const ax = P[a], ay = P[a + 1], az = P[a + 2], bx = P[b], by = P[b + 1], bz = P[b + 2], cx = P[c], cy = P[c + 1], cz = P[c + 2]
    const det = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz)
    if (Math.abs(det) < 1e-9) continue // a vertical wall: no ground of its own
    const i0 = Math.max(0, Math.ceil((Math.min(ax, bx, cx) - x0) / cell)), i1 = Math.min(cols - 1, Math.floor((Math.max(ax, bx, cx) - x0) / cell))
    const k0 = Math.max(0, Math.ceil((Math.min(az, bz, cz) - z0) / cell)), k1 = Math.min(rows - 1, Math.floor((Math.max(az, bz, cz) - z0) / cell))
    for (let k = k0; k <= k1; k++) {
      const z = z0 + k * cell
      for (let i = i0; i <= i1; i++) {
        const x = x0 + i * cell
        const l1 = ((bz - cz) * (x - cx) + (cx - bx) * (z - cz)) / det
        const l2 = ((cz - az) * (x - cx) + (ax - cx) * (z - cz)) / det
        const l3 = 1 - l1 - l2
        if (l1 < -1e-6 || l2 < -1e-6 || l3 < -1e-6) continue
        const y = l1 * ay + l2 * by + l3 * cy, j = k * cols + i
        if (!(h[j] >= y)) h[j] = y
      }
    }
  }
  return function heightAt(x, z) {
    const fx = (x - x0) / cell, fz = (z - z0) / cell
    if (fx < 0 || fz < 0 || fx > cols - 1 || fz > rows - 1) return null
    const i = Math.min(Math.floor(fx), cols - 2), k = Math.min(Math.floor(fz), rows - 2)
    const u = fx - i, w = fz - k, j = k * cols + i
    const y = (h[j] * (1 - u) + h[j + 1] * u) * (1 - w) + (h[j + cols] * (1 - u) + h[j + cols + 1] * u) * w
    return Number.isNaN(y) ? null : y
  }
}
