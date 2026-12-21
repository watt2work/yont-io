// Water material (TSL): grey-green mountain water with moving ripples and, on flowing reaches,
// white water drifting downstream. Replaces the plain glTF "water" material in the viewer.
//
// Flowing ribbons carry UVs from the scene: u across the ribbon (0..1), v along the flow in
// metres of chainage; their width comes in the node extras. Still water (ponds, basins) uses
// world x/z and has no foam. The material's opacity stays bound to plant signals, so the
// shader scales it instead of replacing it.
import * as THREE from 'three/webgpu'
import {
  abs, cameraViewMatrix, float, materialOpacity, mix, mx_noise_float, mx_noise_vec3, positionWorld, smoothstep,
  time, uv, vec3, vec4,
} from 'three/tsl'

const DEEP = new THREE.Color().setRGB(0.035, 0.075, 0.068) // linear
const FOAM = new THREE.Color().setRGB(0.62, 0.66, 0.65)

export function waterMaterial(source, { flowing = false, width = 10, speed = 1.8, foam = 0.7 } = {}) {
  const material = new THREE.MeshStandardNodeMaterial({ name: source.name, transparent: true, depthWrite: false })
  material.opacity = source.opacity
  material.side = THREE.DoubleSide

  // Metres across and along the flow; still water just uses the ground plan.
  const across = flowing ? uv().x.sub(0.5).mul(width) : positionWorld.x
  const along = flowing ? uv().y : positionWorld.z.negate()
  const drift = flowing ? time.mul(speed) : float(0)

  // Ripples: two scales of noise moving with the water; the slower one also churns in place.
  const p1 = vec3(across.mul(0.55), along.sub(drift).mul(0.32), time.mul(0.45))
  const p2 = vec3(across.mul(0.13), along.sub(drift.mul(0.8)).mul(0.09), time.mul(0.18))
  const chop = mx_noise_vec3(p1).mul(0.55).add(mx_noise_vec3(p2).mul(0.45))
  const strength = flowing ? 0.42 : 0.12
  const world = vec3(chop.x.mul(strength), 1, chop.y.mul(strength)).normalize()
  material.normalNode = cameraViewMatrix.mul(vec4(world, 0)).xyz.normalize()

  let white = float(0)
  if (flowing) {
    // White water: thin streaks stretched along the flow, broken up finely, more of it near
    // the banks where the current hits rock.
    const along2 = along.sub(drift.mul(1.1))
    const streak = mx_noise_float(vec3(across.mul(0.45), along2.mul(0.045), time.mul(0.1)))
      .add(mx_noise_float(vec3(across.mul(1.6), along2.mul(0.35), time.mul(0.35))).mul(0.5))
    const bank = smoothstep(0.3, 0.48, abs(uv().x.sub(0.5)))
    white = smoothstep(0.45, 0.95, streak.add(bank.mul(0.3))).mul(foam)
  }
  material.colorNode = mix(vec3(DEEP.r, DEEP.g, DEEP.b), vec3(FOAM.r, FOAM.g, FOAM.b), white)
  material.roughnessNode = mix(float(0.06), float(0.55), white)
  material.metalnessNode = float(0)
  // Soft edge where a ribbon runs out beyond the banks (narrow ribbons in a wide bed).
  const edge = flowing ? smoothstep(0, 1.5, uv().x.min(float(1).sub(uv().x)).mul(width)) : float(1)
  material.opacityNode = materialOpacity.mul(mix(float(1), float(1.15), white)).min(1).mul(edge)
  return material
}

// Swap the plain water of a loaded scene for the TSL material (call before any cloning).
export function upgradeWater(object) {
  const source = object.material
  if (!object.isMesh || source?.name !== 'water') return
  const info = object.userData.water || {}
  object.material = waterMaterial(source, { flowing: !!info.flowing, width: info.width ?? 10, foam: info.foam ?? 0.7, speed: info.speed ?? 1.8 })
}
