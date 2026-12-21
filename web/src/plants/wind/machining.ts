import { BufferGeometry, CatmullRomCurve3, CylinderGeometry, Float32BufferAttribute, type Group, InstancedMesh,
  Mesh, type MeshStandardMaterial, Object3D, TubeGeometry, Vector3 } from 'three'

export function addSolid(group: Group, geometry: BufferGeometry, material: MeshStandardMaterial, x=0, y=0, z=0) {
  const item = new Mesh(geometry,material)
  item.position.set(x,y,z)
  item.castShadow=item.receiveShadow=true
  group.add(item)
  return item
}

// A ring section around local Z. Outer and internal gears have a bore, tooth flanks,
// a small end chamfer and a helix which reverses on the mating parallel wheel.
export function toothedRing(radius: number, teeth: number, depth: number, bore: number, helix=0, internal=false) {
  const angles=[0,.12,.33,.57,.78], heights=[-1,-1,1,1,-1]
  const count=teeth*angles.length, pos:number[]=[], indices:number[]=[]
  const module=2*radius/teeth, edge=Math.min(.014,depth*.06)
  for (const [z,chamfer] of [[-depth/2,edge],[-depth/2+edge,0],[depth/2-edge,0],[depth/2,edge]]) {
    for (let j=0;j<count;j++) {
      const k=j%angles.length, a=2*Math.PI*(Math.floor(j/angles.length)+angles[k])/teeth + helix*z/depth
      const tooth=radius+module*(heights[k]===1 ? 1 : -1.18)
      const outer=(internal ? radius+module*4.2 : tooth)-chamfer
      const inner=(internal ? 2*radius-tooth : bore)+chamfer*.5
      for(const r of [outer,inner]) pos.push(r*Math.cos(a),r*Math.sin(a),z)
    }
  }
  const quad=(a:number,b:number,c:number,d:number)=>indices.push(a,b,c,a,c,d)
  for (let j=0;j<count;j++) {
    const a=j*2,b=((j+1)%count)*2, back=count*6
    quad(a+1,b+1,b,a)
    quad(a+back,b+back,b+back+1,a+back+1)
    for(let k=0;k<3;k++) {
      const lo=k*count*2,hi=lo+count*2
      quad(a+lo,b+lo,b+hi,a+hi)
      quad(a+lo+1,a+hi+1,b+hi+1,b+lo+1)
    }
  }
  const geometry=new BufferGeometry()
  geometry.setAttribute('position',new Float32BufferAttribute(pos,3))
  geometry.setIndex(indices)
  // Separate the milled faces from the flanks instead of blending normals across the front face.
  const milled=geometry.toNonIndexed()
  milled.computeVertexNormals();geometry.dispose()
  return milled
}

export function instances(parent: Group, geometry: BufferGeometry, material: MeshStandardMaterial,
  count: number, place: (pose:Object3D,angle:number,index:number)=>void) {
  const item=new InstancedMesh(geometry,material,count), pose=new Object3D()
  for(let i=0;i<count;i++) {
    pose.position.set(0,0,0); pose.rotation.set(0,0,0); pose.scale.set(1,1,1)
    place(pose,i*2*Math.PI/count,i)
    pose.updateMatrix(); item.setMatrixAt(i,pose.matrix)
  }
  item.castShadow=item.receiveShadow=true
  parent.add(item)
  return item
}

export function boltCircle(group: Group, radius: number, z: number, count: number, size: number, material: MeshStandardMaterial) {
  return instances(group,new CylinderGeometry(size,size*.94,size*.7,6),material,count,(p,a)=>{
    p.position.set(radius*Math.cos(a),radius*Math.sin(a),z); p.rotation.x=Math.PI/2
  })
}

export function pipe(points: number[][], radius: number, steps=20) {
  const path=new CatmullRomCurve3(points.map(p=>new Vector3(...p as [number,number,number])),false,'centripetal')
  return new TubeGeometry(path,steps,radius,8,false)
}
