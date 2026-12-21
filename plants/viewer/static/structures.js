// Structure materials (TSL): concrete, plaster, sheet and steel from the shared structure library
// (plants/assets/structures.py), weathered by where each face sits.
//
// Scenes built with plants/core/kit.py name a `surface` in the glTF material extras, carry UVs in
// metres and a `_weather` attribute (ground, top, water line; scene y). The glTF base colour
// tints the layer (painted surfaces are neutral grey in the library), so the plant's colour
// binds (heat, selection) keep working through materialColor and emissive.
import * as THREE from 'three/webgpu'
import {
  attribute, dFdx, dFdy, float, materialColor, materialMetalness, materialRoughness, mix, normalMap,
  positionWorld, smoothstep, texture, uv, vec2, vec3,
} from 'three/tsl'

const GRIME = vec3(0.16, 0.15, 0.13) // soil splash and dust at the foot of walls
const ALGAE = vec3(0.10, 0.12, 0.08) // the wet band below a water line

function weatheredNodes(library, surface) {
  const scale = uv().div(surface.tile)
  const albedo = texture(library.albedo, scale).depth(surface.layer)
  const arm = texture(library.arm, scale).depth(surface.layer)
  const weather = attribute('_weather', 'vec3')
  const y = positionWorld.y
  const strength = float(surface.weathering)
  // Flat face normal from the position: streaks only run down walls.
  const face = dFdx(positionWorld).cross(dFdy(positionWorld)).normalize()
  const wall = float(1).sub(face.y.abs()).clamp(0, 1)

  // Noise comes from a small tileable texture read in the face's own metres (u level, v up on
  // walls): computing it per pixel cost ~20 ms on an integrated GPU with a wall filling the view.
  const metres = uv()
  // Large, slow variation breaks the repeat of the tile over a long wall.
  const macro = texture(library.noise, metres.mul(0.05)).r
  // Grime: darkest at the ground line, ragged upper edge.
  const above = y.sub(weather.x)
  const ragged = texture(library.noise, metres.mul(0.35)).g.sub(0.5).mul(1.2)
  const grime = float(1).sub(smoothstep(0, 1.6, above.add(ragged))).mul(strength)
  // Streaks: rain washing dirt down from the top edge, stretched vertically, fading downwards.
  const below = weather.y.sub(y)
  const streakNoise = texture(library.noise, vec2(metres.x.mul(0.12), metres.y.mul(0.012))).b.sub(0.5).mul(2.2)
  const streak = smoothstep(0.1, 0.65, streakNoise).mul(smoothstep(0, 0.25, below)).mul(float(1).sub(smoothstep(0.8, 7, below)))
    .mul(wall).mul(strength).mul(0.55)
  // Wet band: dark and green below the water line, a thin stain just above it.
  const wet = float(1).sub(smoothstep(-0.05, 0.35, y.sub(weather.z)))
  const stain = smoothstep(0.0, 0.08, y.sub(weather.z)).mul(float(1).sub(smoothstep(0.08, 0.6, y.sub(weather.z)))).mul(0.35)

  let colour = albedo.rgb.mul(materialColor).mul(macro.sub(0.5).mul(0.5).add(1))
  colour = mix(colour, colour.mul(GRIME).mul(3.2), grime.mul(0.55))
  colour = colour.mul(float(1).sub(streak.mul(0.32)))
  colour = mix(colour, colour.mul(ALGAE).mul(4.5), wet.add(stain).clamp(0, 1).mul(strength.min(1)))
  const roughness = arm.g.mul(materialRoughness).mul(float(1).sub(wet.mul(0.45))).clamp(0.04, 1)
  return {
    colorNode: colour,
    normalNode: normalMap(texture(library.normal, scale).depth(surface.layer).xyz),
    roughnessNode: roughness,
    metalnessNode: arm.b.mul(materialMetalness),
    aoNode: mix(float(1), arm.r, 0.6),
  }
}

// Load the library; returns upgrade(mesh), which swaps a kit material for its weathered twin.
export async function loadStructures(ktx2, base, path, quality = {}) {
  const library = await (await fetch(base + path)).json()
  const folder = base + path.replace(/[^/]+$/, '')
  const load = async (file, data) => {
    const tex = await ktx2.loadAsync(folder + file)
    if (data) tex.colorSpace = THREE.NoColorSpace
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping
    tex.anisotropy = quality.anisotropy ?? 8
    tex.needsUpdate = true
    return tex
  }
  const [albedo, normal, arm, noise] = await Promise.all([
    load(library.albedo, false), load(library.normal, true), load(library.arm, true), load(library.noise, true),
  ])
  const maps = { albedo, normal, arm, noise }
  const surfaces = Object.fromEntries(library.surfaces.map(s => [s.id, s]))
  const nodes = new Map() // surface id -> node set, shared by every material of that surface
  const made = new Map() // glTF material -> its weathered twin

  return function upgrade(object) {
    const source = object.material
    const id = source?.userData?.surface
    if (!object.isMesh || !id || !surfaces[id]) return
    if (!made.has(source)) {
      if (!nodes.has(id)) nodes.set(id, weatheredNodes(maps, surfaces[id]))
      const material = new THREE.MeshStandardNodeMaterial({ name: source.name })
      material.color.copy(source.color)
      material.roughness = source.roughness
      material.metalness = source.metalness
      Object.assign(material, nodes.get(id))
      made.set(source, material)
    }
    object.material = made.get(source)
  }
}
