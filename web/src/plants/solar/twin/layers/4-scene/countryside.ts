import { grade } from './graded-site'
import * as THREE from 'three'
import type { Rect } from '../2-site'

/** Context beyond the surveyed footprint is illustrative; it never moves plant equipment. */
export function countryside(fence: Rect) {
  const surroundings = new THREE.Group()
  let seed = 76171
  const sample = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
    return seed / 4294967296
  }
  const shrubs: THREE.Matrix4[] = [], tints: THREE.Color[] = []
  const dummy = new THREE.Object3D()
  // Occasional scrub along field margins; keep the grid exit clear.
  for (let side = 0; side < 4; side++) {
    const alongX = side % 2 === 0, sign = side < 2 ? -1 : 1
    const length = alongX ? fence.w : fence.d
    const outer = (alongX ? fence.d : fence.w) / 2
    const world = (u: number, v: number) => new THREE.Vector3(
      fence.x + (alongX ? u : sign * (outer + v)), .045,
      fence.z + (alongX ? sign * (outer + v) : u),
    )
    for (let start = -length / 2; start < length / 2 - 12;) {
      const end = Math.min(length / 2, start + 72 + sample() * 140)
      if (sample() > .48 && !(alongX && sign > 0 && start < 18 && end > -20)) {
        const offset = 25 + sample() * 45
        for (let u=start+3;u<end-4;u+=4+sample()*20) {
          const base=world(u,offset-3+sample()*2)
          for(let lobe=0;lobe<4;lobe++){
            const r=.65+sample()*1.15
            dummy.position.set(base.x+(sample()-.5)*2.2,grade(base.z)+.55*r,base.z+(sample()-.5)*2.2)
            dummy.rotation.set(.12*sample(),6*sample(),.13*sample())
            dummy.scale.set(r*1.45,r,r*1.18);dummy.updateMatrix()
            shrubs.push(dummy.matrix.clone())
            tints.push(new THREE.Color().setHSL(.19+sample()*.035,.18+sample()*.1,.24+sample()*.12))
          }
        }
      }
      start=end
    }
  }
  const scrub=new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1,1),new THREE.MeshLambertMaterial(),shrubs.length)
  shrubs.forEach((m,i)=>{scrub.setMatrixAt(i,m);scrub.setColorAt(i,tints[i])})
  scrub.castShadow=true;surroundings.add(scrub)

  return surroundings
}
