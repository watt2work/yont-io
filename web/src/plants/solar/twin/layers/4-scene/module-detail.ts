import * as THREE from 'three'
import type { Plant } from '../1-equipment'
import type { SiteLayout } from '../2-site'
import { yardGeometry } from './yard-geometry'

/** Repeated at module pitch so cell lines average out in the overview and resolve at walking distance. */
export function moduleSurface(plant: Plant, rear = false) {
  const canvas = document.createElement('canvas')
  canvas.width = 512
  canvas.height = 256
  const ctx = canvas.getContext('2d')
  if (!ctx) return null
  ctx.fillStyle = '#929da1'
  ctx.fillRect(2,2,508,252)
  ctx.fillStyle = rear && !plant.module.bifacial ? '#cdd0c9' : rear ? '#718084' : '#526678'
  ctx.fillRect(4,4,504,248)
  if (!rear || plant.module.bifacial) {
    for (let row=0;row<6;row++) for (let col=0;col<24;col++) {
      const x=6+col*20.85+(col>=12 ? 1.6 : 0), y=5+row*41.1
      const tone=(row*7+col*3)%5
      ctx.fillStyle = rear ? `rgb(${43+tone},52,59)` : `rgb(${19+tone},${37+tone},${51+tone})`
      ctx.fillRect(x,y,20.1,40.15)
      ctx.fillStyle = rear ? '#616e73' : '#445666'
      for (let bus=1;bus<=5;bus++) ctx.fillRect(x,y+bus*6.8,20.1,.55)
    }
  }
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping
  texture.anisotropy = 8
  if (plant.structure.kind === 'tracker') texture.repeat.set(1,plant.structure.modules)
  else {
    texture.rotation = Math.PI/2
    texture.repeat.set(2,plant.structure.modules/2)
  }
  return texture
}

/** Small hardware follows the same tilt as the glass. Reuse a bounded pool around the observer. */
export class ModuleHardware {
  readonly mesh: THREE.InstancedMesh
  private lastEye = new THREE.Vector3(Infinity,Infinity,Infinity)
  private lastAngle = NaN
  private moduleMatrix = new THREE.Object3D()
  private combined = new THREE.Matrix4()
  constructor(private plant: Plant, private layout: SiteLayout) {
    const {box,rod,finish} = yardGeometry()
    const {widthM,lengthM} = plant.module
    const edge = widthM/2-.023
    for (const sign of [-1,1]) {
      const x = sign*lengthM*.27
      box(x,.036,edge,.062,.014,.044,0xb6bab6)
      box(x,-.037,0,.04,.014,widthM-.03,0x9da4a2)
      box(sign*.18,-.062,0,.125,.046,.082,0x292d2c)
      const path=[[sign*.23,-.073,0],[sign*.31,-.13,.07],[sign*.42,-.15,.15],[x,-.075,.21],[x,-.055,.34]]
      for (let j=1;j<path.length;j++) {
        const [a,b,c]=path[j-1], [d,e,f]=path[j]
        rod(a,b,c,d,e,f,.005,0x242827)
      }
    }
    const prototype = finish()
    this.mesh = new THREE.InstancedMesh(prototype.geometry,prototype.material,8*plant.structure.modules)
    this.mesh.count=0
    this.mesh.frustumCulled=false
    this.mesh.receiveShadow=true
  }
  update(eye: THREE.Vector3, angle: number, panels: THREE.InstancedMesh) {
    if (this.lastEye.distanceToSquared(eye)<.25 && this.lastAngle===angle) return
    this.lastEye.copy(eye)
    this.lastAngle=angle
    const {shape,structures}=this.layout
    const tracker=this.plant.structure.kind==='tracker'
    const closest: {index:number;distance:number}[]=[]
    const parent=new THREE.Matrix4(), rotation=new THREE.Quaternion(), centre=new THREE.Vector3(), scale=new THREE.Vector3()
    for (const [index,at] of structures.entries()) {
      const dx=Math.max(0,Math.abs(at.x-eye.x)-shape.w/2), dz=Math.max(0,Math.abs(at.z-eye.z)-shape.d/2)
      if (dx*dx+dz*dz>28**2) continue
      panels.getMatrixAt(index,parent)
      const dy=parent.elements[13]-eye.y, distance=dx*dx+dz*dz+dy*dy
      if(distance<28**2) closest.push({index,distance})
    }
    closest.sort((a,b)=>a.distance-b.distance)
    let count=0
    for(const {index} of closest.slice(0,8)) {
      panels.getMatrixAt(index,parent)
      parent.decompose(centre,rotation,scale)
      parent.compose(centre,rotation,scale.set(1,1,1))
      const n=this.plant.structure.modules
      const cols=tracker?1:n/2, rows=n/cols
      for(let row=0;row<rows;row++) for(let col=0;col<cols;col++) {
        this.moduleMatrix.position.set(((col+.5)/cols-.5)*shape.w,0,((row+.5)/rows-.5)*shape.slope)
        this.moduleMatrix.rotation.y=tracker?0:Math.PI/2
        this.moduleMatrix.updateMatrix()
        this.mesh.setMatrixAt(count++,this.combined.multiplyMatrices(parent,this.moduleMatrix.matrix))
      }
    }
    this.mesh.count=count
    this.mesh.instanceMatrix.needsUpdate=true
  }
}
