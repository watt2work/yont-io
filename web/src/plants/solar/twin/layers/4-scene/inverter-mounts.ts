import * as THREE from 'three'
import type { SiteLayout } from '../2-site'
import { grade } from './graded-site'
import { yardGeometry } from './yard-geometry'

export function inverterMounts(layout: SiteLayout) {
  const {box,drum,finish} = yardGeometry()
  for(const side of [-1,1]) {
    const x = side*.36
    box(x,.097,-.13,.16,.024,.17,0x707c7b)
    for(const dx of [-.055,.055]) for(const dz of [-.06,.06])
      drum(x+dx,.115,-.13+dz,.013,.018,0x676e69)
    box(side*.524,1.19,-.015,.024,.54,.23,0x738183)
    for(let i=0;i<10;i++) box(side*.548,1.19,-.114+i*.022,.047,.51,.006,0x849291)
  }
  for(const x of [-.22,.22]) {
    drum(x,.12,0,.078,.07,0x505858)
    drum(x,.831,0,.072,.066,0x495657)
  }
  const model=finish()
  const racks=new THREE.InstancedMesh(model.geometry,model.material,layout.inverters.length)
  const matrix=new THREE.Matrix4()
  for (const [i,{box}] of layout.inverters.entries()) {
    racks.setMatrixAt(i,matrix.makeTranslation(box.x,grade(box.z),box.z))
  }
  racks.castShadow=racks.receiveShadow=true
  return racks
}
