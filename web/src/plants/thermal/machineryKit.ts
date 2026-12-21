import {
  BoxGeometry, BufferGeometry, CatmullRomCurve3, CylinderGeometry, DataTexture, DoubleSide, Float32BufferAttribute,
  Group, InstancedMesh, LatheGeometry, type Matrix4, Mesh, MeshStandardMaterial, Object3D, RepeatWrapping, LinearFilter, LinearMipmapLinearFilter,
  SphereGeometry, TorusGeometry, TubeGeometry, Vector2, Vector3,
} from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import type { Position } from './layout'
import type { InspectionPart } from './inspection'

const finishes = {
  steel: ['#acb0aa', .86, .38], bright: ['#b2b9b6', .90, .33], iron: ['#565854', .67, .57],
  blue: ['#355b66', .30, .48], dark: ['#363a3a', .55, .55], bronze: ['#9c794e', .76, .41],
  copper: ['#ae603a', .81, .32], water: ['#367c7a', .32, .48], brass: ['#c4a166', .83, .34],
  gasket: ['#343834', .05, .87], base: ['#70746e', .07, .86],
  hotAlloy: ['#846e60', .80, .48], graphite: ['#464b4b', .75, .44],
  ivory: ['#c0ba92', .11, .69], safety: ['#be9041', .23, .56], varnish: ['#854429', .59, .36],
} as const
export type Finish = keyof typeof finishes
const full = Math.PI*2
const zero: Position = [0,0,0], unit: Position = [1,1,1]

function airfoil() {
  const vertices: number[] = [], colors: number[] = [], uv: number[] = [], indices: number[] = []
  const sides = 20, stations = 7
  for (let j = 0; j <= stations; j++) {
    const span = j / stations, chord = 1 - .38 * span, stagger = .38 + .55 * span
    for (let k = 0; k < sides; k++) {
      const theta = full * k / sides, u = .5 * (1 - Math.cos(theta))
      const axial = (u - .41) * chord
      const camber = .12 * Math.sin(Math.PI * u)
      const thickness = .085 * Math.sin(theta) * (1 - .68 * u)
      const tangent = (camber + thickness) * chord
      vertices.push(axial * Math.cos(stagger) - tangent * Math.sin(stagger) + .09 * span,
        span, axial * Math.sin(stagger) + tangent * Math.cos(stagger) + .075 * span * span)
      const shade=.43+.49*Math.sqrt(span)+.035*Math.sin(Math.PI*u)
      colors.push(shade,shade,shade)
      uv.push(u, span)
    }
  }
  for (let j = 0; j < stations; j++) for (let k = 0; k < sides; k++) {
    const a = j * sides + k, b = j * sides + (k + 1) % sides
    indices.push(a, b, a + sides, b, b + sides, a + sides)
  }
  for (let k = 1; k < sides - 1; k++) indices.push(0, k+1, k, stations*sides, stations*sides+k, stations*sides+k+1)
  const shape = new BufferGeometry()
  shape.setAttribute('position', new Float32BufferAttribute(vertices, 3))
  shape.setAttribute('uv', new Float32BufferAttribute(uv, 2))
  shape.setAttribute('color', new Float32BufferAttribute(colors, 3))
  shape.setIndex(indices)
  shape.computeVertexNormals()
  return shape
}

// Machined metal has directional tool marks. Cast housings use a more isotropic
// grain; the green channel drives roughness, the red channel supplies relief.
function surfaceFinish(cast:boolean) {
  const size=128, pixels=new Uint8Array(size*size*4)
  let seed=cast ? 1147 : 731
  const grain=()=>{seed=(1664525*seed+1013904223)>>>0;return seed/4294967296}
  for(let y=0;y<size;y++) {
    const toolPass=grain()
    for(let x=0;x<size;x++) {
      const i=(y*size+x)*4, speck=grain()
      const pits=(Math.sin(2*full*x/size+.5*Math.cos(full*y/size))+Math.sin(4*full*y/size))*.5
      pixels[i]=cast ? 122+55*pits+48*(speck-.5) : 124+63*(toolPass-.5)+14*(speck-.5)
      pixels[i+1]=cast ? 198+25*pits+25*speck : 183+54*toolPass+12*speck
      pixels[i+2]=pixels[i+1]; pixels[i+3]=255
    }
  }
  const texture=new DataTexture(pixels,size,size)
  texture.wrapS=texture.wrapT=RepeatWrapping; texture.repeat.set(3,3)
  texture.magFilter=LinearFilter; texture.minFilter=LinearMipmapLinearFilter
  texture.generateMipmaps=true; texture.needsUpdate=true
  return texture
}

export function machineryKit(specs: InspectionPart[]) {
  const root=new Group(), supports=new Group(), parts=new Map<string,Group>()
  root.add(supports)
  for(const spec of specs) {
    const group=new Group();group.userData.part=spec.id;root.add(group);parts.set(spec.id,group)
  }
  const box=new BoxGeometry(1,1,1), cyl=new CylinderGeometry(1,1,1,24), bolt=new CylinderGeometry(1,1,1,6)
  const ball=new SphereGeometry(1,16,10), blade=airfoil()
  const fixedBlade=blade.clone().scale(1,1,-1)
  const index=fixedBlade.getIndex()!
  for(let i=0;i<index.count;i+=3) {
    const a=index.getX(i)
    index.setX(i,index.getX(i+1)); index.setX(i+1,a)
  }
  const geometry=new Set<BufferGeometry>([box,cyl,bolt,ball,blade,fixedBlade])
  const machined=surfaceFinish(false), cast=surfaceFinish(true)
  const materials=new Map<string,MeshStandardMaterial>()
  type Batch = {group:Group; geo:BufferGeometry; mat:MeshStandardMaterial; matrices:Matrix4[]}
  const batches=new Map<string,Batch>()
  const covers: Group[]=[], rotors: Group[]=[]
  const pose=new Object3D(), up=new Vector3(0,1,0)
  let owner='', target=supports
  function part(id: string) {owner=id;target=parts.get(id)!}
  function frame() {owner='';target=supports}
  function material(name:Finish, vertexColors:boolean) {
    const key=owner+'/'+name+(vertexColors ? '/tinted' : '')
    let mat=materials.get(key)
    if (!mat) {
      const [color,metalness,roughness]=finishes[name]
      mat=new MeshStandardMaterial({color,metalness,roughness,vertexColors,side:DoubleSide})
      if (metalness>.2) {
        const finish=metalness>.7 ? machined : cast
        mat.roughnessMap=finish; mat.bumpMap=finish; mat.bumpScale=finish===machined ? .003 : .009
      }
      mat.userData.owner=owner;materials.set(key,mat)
    }
    return mat
  }
  function place(geo:BufferGeometry,finish:Finish, at:Position, size:Position=unit, rotation:Position=zero) {
    pose.position.set(...at);pose.rotation.set(...rotation);pose.scale.set(...size);pose.updateMatrix()
    append(geo,finish)
  }
  function append(geo:BufferGeometry,finish:Finish) {
    const mat=material(finish,geo.hasAttribute('color')),key=target.id+'/'+geo.id+'/'+mat.id
    if(!batches.has(key))batches.set(key,{group:target,geo,mat,matrices:[]})
    batches.get(key)!.matrices.push(pose.matrix.clone());geometry.add(geo)
  }
  function block(f:Finish,x:number,y:number,z:number,w:number,h:number,d:number,rot:Position=zero) {
    place(box,f,[x,y,z],[w,h,d],rot)
  }
  function cylinder(f:Finish,a:Position,b:Position,r:number,hex=false) {
    const direction=new Vector3(b[0]-a[0],b[1]-a[1],b[2]-a[2]);const len=direction.length()
    pose.position.set((a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2)
    pose.quaternion.setFromUnitVectors(up,direction.normalize());pose.scale.set(r,len,r);pose.updateMatrix()
    append(hex?bolt:cyl,f)
  }
  function axial(f:Finish,x:number,y:number,z:number,r:number,len:number) {
    place(cyl,f,[x,y,z],[r,len,r],[0,0,-Math.PI/2])
  }
  function elbow(f:Finish,route:Position[],r:number) {
    const curve=new CatmullRomCurve3(route.map(a=>new Vector3(...a)),false,'centripetal')
    place(new TubeGeometry(curve,Math.max(14,route.length*4),r,10,false),f,zero)
  }
  const rings=new Map<string,BufferGeometry>()
  function ring(f:Finish,x:number,y:number,z:number,r:number,t:number,arc=full) {
    const key=[r,t,arc].join(':')
    if(!rings.has(key))rings.set(key,new TorusGeometry(r,t,8,48,arc).rotateY(Math.PI/2))
    place(rings.get(key)!,f,[x,y,z])
  }
  function turn(f:Finish,profile:[number,number][],y=0,z=0,start=0,arc=full) {
    const geo=new LatheGeometry(profile.map(([x,r])=>new Vector2(r,x)),48,start,arc).rotateZ(-Math.PI/2)
    place(geo,f,[0,y,z])
  }
  function layer(collection:Group[], build:()=>void, pivot?:Position) {
    const previous=target, group=new Group()
    previous.add(group)
    collection.push(group)
    target=group
    if (pivot) {
      group.position.set(...pivot)
      const local=new Group()
      local.position.copy(group.position).multiplyScalar(-1)
      group.add(local)
      target=local
    }
    build()
    target=previous
  }
  function casing(f:Finish,profile:[number,number][],y=0,z=0) {
    // The front half lifts out in section view. The rear wall stays attached to the part.
    const wall=[...profile,...[...profile].reverse().map(([x,r]):[number,number]=>[x,Math.max(.01,r-.07)]),profile[0]]
    turn(f,wall,y,z,Math.PI/2,Math.PI)
    layer(covers,()=>turn(f,wall,y,z,-Math.PI/2,Math.PI))
  }
  function flange(f:Finish,x:number,y:number,z:number,r:number,thickness=.13,count=12) {
    const lo=x-thickness/2,hi=x+thickness/2,edge=Math.min(.025,thickness/5)
    turn(f,[[lo,r*.77],[lo,r-edge],[lo+edge,r],[hi-edge,r],[hi,r-edge],[hi,r*.77]],y,z)
    for(let i=0;i<count;i++) {
      const a=full*i/count,cy=y+Math.cos(a)*r*.89,cz=z+Math.sin(a)*r*.89
      const boltRadius=Math.min(.057,r*.095)
      cylinder('graphite',[hi,cy,cz],[hi+.012,cy,cz],boltRadius*1.25)
      cylinder('steel',[hi+.012,cy,cz],[hi+boltRadius*1.12,cy,cz],boltRadius,true)
    }
  }
  function vaneRow(x:number, rootRadius:number, tip:number, count:number, f:Finish, stationary=false, phase=0) {
    function add(j:number) {
      const angle=full*j/count+phase
      place(stationary ? fixedBlade : blade,f,[x,Math.cos(angle)*rootRadius,Math.sin(angle)*rootRadius],
        [.32,tip-rootRadius,stationary ? .34 : .39],[angle,0,0])
    }
    for(let j=0;j<count;j++) if(!stationary || Math.sin(full*j/count+phase)<=0) add(j)
    // The vanes mounted in the forward half of the casing come away with the cover.
    if(stationary) layer(covers,()=>{
      for(let j=0;j<count;j++) if(Math.sin(full*j/count+phase)>0) add(j)
    })
  }
  function wheels(from:number,to:number,rows:number,rootR:number,tip0:number,tip1:number,f:Finish,vanes=26) {
    for(let i=0;i<rows;i++) {
      const fraction=i/Math.max(1,rows-1), x=from+(to-from)*fraction, tip=tip0+(tip1-tip0)*fraction
      const hub=rootR*(.94+.06*fraction)
      axial('graphite',x,0,0,hub,.115)
      ring('steel',x,0,0,hub,.024)
      vaneRow(x,hub,tip,vanes,f,false,i*.074)
    }
  }
  function build() {
    const fixed=new Map<string,Batch[]>()
    function mount(mesh:Mesh, group:Group) {
      mesh.castShadow=true; mesh.receiveShadow=true; group.add(mesh)
    }
    for(const batch of batches.values()) {
      if (batch.matrices.length>1) {
        const mesh=new InstancedMesh(batch.geo,batch.mat,batch.matrices.length)
        batch.matrices.forEach((matrix,i)=>{ mesh.setMatrixAt(i,matrix) })
        mesh.computeBoundingSphere()
        mount(mesh,batch.group)
        continue
      }
      // Curved tubes have individual geometries. Coalesce fittings that share
      // the same material and moving parent while keeping all pick owners intact.
      const key=batch.group.id+'/'+batch.mat.id+'/'+Boolean(batch.geo.index)
      if (!fixed.has(key)) fixed.set(key,[])
      fixed.get(key)!.push(batch)
    }
    for(const list of fixed.values()) {
      const first=list[0]
      if (list.length===1) {
        const mesh=new Mesh(first.geo,first.mat)
        mesh.matrix.copy(first.matrices[0]); mesh.matrixAutoUpdate=false
        mount(mesh,first.group)
      } else {
        const transformed=list.map(batch=>batch.geo.clone().applyMatrix4(batch.matrices[0]))
        const joined=mergeGeometries(transformed)
        transformed.forEach(g=>{ g.dispose() })
        geometry.add(joined)
        mount(new Mesh(joined,first.mat),first.group)
      }
    }
    return {root,parts,covers,rotors,materials,
      dispose() {
        root.traverse(obj=>{if(obj instanceof InstancedMesh)obj.dispose()})
        geometry.forEach(g=>{ g.dispose() });materials.forEach(m=>{ m.dispose() });machined.dispose();cast.dispose()
      }}
  }
  return {part,frame,place,block,cylinder,axial,elbow,ring,turn,casing,flange,wheels,vaneRow,
    cover:(fn:()=>void)=>layer(covers,fn), rotor:(fn:()=>void,pivot?:Position)=>layer(rotors,fn,pivot),
    sphere:(f:Finish,at:Position,size:Position)=>place(ball,f,at,size),build}
}
export type MachineryKit = ReturnType<typeof machineryKit>
