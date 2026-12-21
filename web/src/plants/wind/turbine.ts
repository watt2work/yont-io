import {
  BoxGeometry, BufferGeometry, CatmullRomCurve3, Color, CylinderGeometry, DoubleSide, Float32BufferAttribute, Group, Matrix4, Mesh, MeshStandardMaterial,
  SphereGeometry, TorusGeometry, TubeGeometry, Vector3,
} from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import reference from './reference.json' with { type: 'json' }
import { bladeLength, chordNode, profileAt } from './bladeProfile'
import { bladeNodes } from './bladeData'

function exteriorBlade(hubRadius:number) {
  const pos:number[]=[], rgb:number[]=[], indices:number[]=[]
  const white=new Color('#eeefeb'), tip=new Color('#bc604b'), seal=new Color('#b5bab5'), tint=new Color()
  const mark=bladeLength*.928
  const spans=[...bladeNodes.map(node=>node[0]),mark-.015,mark].sort((a,b)=>a-b)
  const sides=65
  for(const [i,span] of spans.entries()) {
    const section=profileAt(span), angle=section.twist*Math.PI/180
    for(let j=0;j<sides;j++) {
      const u=chordNode(j<=32 ? j : 64-j), x=(section.axis-u)*section.chord
      const z=section.height(u,j<=32)
      pos.push(x*Math.cos(angle)+z*Math.sin(angle)+section.sweep,span+hubRadius,
        z*Math.cos(angle)-x*Math.sin(angle)+section.curve)
      tint.copy(span>=mark ? tip : white)
      if(span<.2)tint.lerp(seal,.35)
      rgb.push(tint.r,tint.g,tint.b)
      if(i && j) {
        const b=i*sides+j,a=b-sides
        indices.push(a-1,b-1,a,a,b-1,b)
      }
    }
    if(i) {
      const b=i*sides, a=b-sides
      indices.push(a+sides-1,b+sides-1,a,a,b+sides-1,b)
    }
  }
  // Close the tip with chordwise triangles so even a blunt trailing edge is watertight.
  const end=(spans.length-1)*sides
  for(let i=0;i<32;i++) indices.push(end+i,end+i+1,end+64-i,end+64-i,end+i+1,end+63-i)
  const mesh=new BufferGeometry()
  mesh.setAttribute('position',new Float32BufferAttribute(pos,3))
  mesh.setAttribute('color',new Float32BufferAttribute(rgb,3))
  mesh.setIndex(indices);mesh.computeVertexNormals()
  return mesh
}

// Cross-sections of the illustrative moulded nacelle shell, in metres along the shaft.
const hood = [
  [-7.1,1.68,-1.17,2.18],[-6.92,1.93,-1.44,2.42],[-6.30,2.15,-1.56,2.57],
  [-5.65,2.26,-1.59,2.65],[-3.3,2.35,-1.60,2.70],[-.4,2.32,-1.57,2.65],
  [1.7,2.22,-1.52,2.46],[3.26,1.98,-1.39,2.12],[4.10,1.75,-1.29,1.75],[4.57,1.53,-1.18,1.49],
]
function nacelleShell(stations:number[][], gap=0) {
  const points:number[]=[], indices:number[]=[], count=40
  const corner=(v:number)=>Math.sign(v)*Math.abs(v)**.46
  for(const [i,[z,width,base,top]] of stations.entries()) {
    for(let k=0;k<count;k++) {
      const a=k*2*Math.PI/count, y=(top+base)/2+corner(Math.sin(a))*((top-base)/2+gap)
      points.push(corner(Math.cos(a))*(width+gap),y,z)
      if(i) {
        const lo=(i-1)*count+k, next=(i-1)*count+(k+1)%count
        indices.push(lo,next,lo+count,next,next+count,lo+count)
      }
    }
  }
  const end=(stations.length-1)*count
  for(let i=1;i<count-1;i++)indices.push(0,i+1,i,end,end+i,end+i+1)
  const geo=new BufferGeometry()
  geo.setAttribute('position',new Float32BufferAttribute(points,3));geo.setIndex(indices);geo.computeVertexNormals()
  return geo
}

// A swept axial fan blade; its pitch and increasing chord are visible through the wire guard.
function fanBlade() {
  const positions:number[]=[], triangles:number[]=[]
  for(let i=0;i<=6;i++) {
    const f=i/6, r=.14+.40*f, twist=.57-.32*f, chord=.11+.105*f
    for(const side of [-.5,.5]) {
      const sweep=.115*f*f+side*chord
      positions.push(r,side*chord*Math.sin(twist),sweep*Math.cos(twist))
    }
    if(i) {const a=(i-1)*2;triangles.push(a,a+1,a+2,a+1,a+3,a+2)}
  }
  const geo=new BufferGeometry()
  geo.setAttribute('position',new Float32BufferAttribute(positions,3));geo.setIndex(triangles);geo.computeVertexNormals()
  return geo
}

// Consolidate static surfaces before the first upload. Moving groups retain their own axes and sensor anchors.
export function batchExteriorMeshes(group:Group, moving:Group[] = []) {
  group.updateWorldMatrix(true,true)
  const inverse=group.matrixWorld.clone().invert(), transform=new Matrix4()
  const byMaterial=new Map<MeshStandardMaterial,BufferGeometry[]>(), originals=new Set<BufferGeometry>()
  for(const child of [...group.children]) {
    if(moving.some(part=>part===child))continue
    child.traverse(object=>{
      if(!(object instanceof Mesh))return
      const geometry=object.geometry.index ? object.geometry.toNonIndexed() : object.geometry.clone()
      geometry.deleteAttribute('uv') // Exterior finishes use solid colours or per-vertex paint.
      geometry.applyMatrix4(transform.multiplyMatrices(inverse,object.matrixWorld))
      const list=byMaterial.get(object.material)
      if(list)list.push(geometry);else byMaterial.set(object.material,[geometry])
      originals.add(object.geometry)
    })
    group.remove(child)
  }
  group.traverse(object=>{if(object instanceof Mesh)originals.delete(object.geometry)})
  for(const [material,parts] of byMaterial) {
    const mesh=new Mesh(mergeGeometries(parts)!,material)
    mesh.castShadow=mesh.receiveShadow=true;group.add(mesh)
    parts.forEach(part=>{ part.dispose() })
  }
  originals.forEach(geometry=>{ geometry.dispose() })
}

export function buildTurbine(options:{movingExterior?:boolean}={}) {
  const root = new Group(), nacelle = new Group(), rotor = new Group()
  const paint = new MeshStandardMaterial({ color: '#e6e9e6', roughness: .44, metalness: .2, side: DoubleSide })
  const dark = new MeshStandardMaterial({ color: '#40505a', roughness: .55, metalness: .45 })
  const alloy = new MeshStandardMaterial({ color: '#a6b4ba', roughness: .38, metalness: .65 })
  const concrete = new MeshStandardMaterial({ color: '#a7a39c', roughness: .93 })
  const safety = new MeshStandardMaterial({ color: '#dca750', roughness: .55, metalness: .2 })
  function part(parent: Group, geometry: BufferGeometry, material: MeshStandardMaterial, x: number, y: number, z: number) {
    const mesh = new Mesh(geometry, material)
    mesh.position.set(x,y,z)
    mesh.castShadow = mesh.receiveShadow = true
    parent.add(mesh)
    return mesh
  }
  function rail(parent:Group, start:Vector3, end:Vector3, radius=.044) {
    const delta=end.clone().sub(start), middle=start.clone().add(end).multiplyScalar(.5)
    const rod=part(parent,new CylinderGeometry(radius,radius,delta.length(),8),alloy,middle.x,middle.y,middle.z)
    rod.quaternion.setFromUnitVectors(new Vector3(0,1,0),delta.normalize())
  }
  const { hubHeight } = reference
  part(root,new CylinderGeometry(7.6,8.4,1.1,64),concrete,0,.55,0)
  part(root,new CylinderGeometry(1.95,3,hubHeight-2,64),paint,0,hubHeight/2,0)
  for (const y of [2,23,45,67,87.9]) {
    const r = 3.03 - 1.05 * y / hubHeight
    part(root,new CylinderGeometry(r,r,.11,64),alloy,0,y,0)
  }
  const door = part(root,new RoundedBoxGeometry(1.2,2.6,.22,3,.1),dark,0,2.55,2.91)
  door.rotation.x = -.015
  for(let i=0;i<3;i++) part(root,new RoundedBoxGeometry(1.75,.22,.42,1,.04),alloy,0,1.35-i*.19,3.24+i*.35)
  for(const side of [-1,1]) {
    rail(root,new Vector3(side*.87,1.18,4.21),new Vector3(side*.87,2.31,4.21))
    rail(root,new Vector3(side*.87,2.31,4.21),new Vector3(side*.87,2.72,3.13))
    rail(root,new Vector3(side*.87,2.72,3.13),new Vector3(side*.87,1.48,3.13))
  }
  part(root,new BoxGeometry(.29,.07,.12),alloy,.40,2.63,3.06)
  const doorSeal=part(root,new RoundedBoxGeometry(1.40,2.81,.12,3,.14),alloy,0,2.55,2.85)
  doorSeal.rotation.x=door.rotation.x
  const hinge=new CylinderGeometry(.043,.043,.22,12)
  for(const y of [1.84,2.58,3.24]) part(root,hinge,alloy,-.55,y,3.035)
  const tread=new BoxGeometry(.032,.032,.36)
  for(let i=0;i<3;i++) for(let j=-7;j<=7;j++) part(root,tread,dark,j*.107,1.472-i*.19,3.24+i*.35)
  const bolt = new CylinderGeometry(.1,.11,.16,6)
  for(let i=0;i<32;i++) part(root,bolt,alloy,3.12*Math.cos(i*Math.PI/16),1.16,3.12*Math.sin(i*Math.PI/16))

  root.add(nacelle)
  nacelle.position.y = hubHeight
  const yawHousing = part(nacelle,new CylinderGeometry(2.11,2.13,1.5,48),dark,0,-1.2,0)
  const cover = new Group()
  nacelle.add(cover)
  part(cover,nacelleShell(hood),paint,0,0,0)
  for(const index of [2,4,6,8]) {
    const [z,w,base,top]=hood[index]
    part(cover,nacelleShell([[z-.022,w,base,top],[z+.022,w,base,top]],.016),alloy,0,0,0)
  }
  part(cover,new RoundedBoxGeometry(4.2,.55,6.4,3,.2),alloy,0,2.74,-2.8)
  const vent=new RoundedBoxGeometry(.15,.075,1.77,2,.027)
  const panel=new RoundedBoxGeometry(.085,1.24,1.91,3,.04)
  for(const side of [-1,1]) {
    for(const z of [-4.92,-2.89]) {
      const x=side*(z< -4 ? 2.3 : 2.35)
      part(cover,panel,dark,x,.58,z)
      for(let i=0;i<8;i++)part(cover,vent,alloy,x+side*.054,.08+i*.145,z).rotation.z=side*.24
      for(const end of [-1,1])part(cover,new BoxGeometry(.13,1.23,.048),alloy,x,.58,z+end*.93)
    }
    for(const z of [-5.67,-3.28,.45,1.7]) {
      const x=side*(z>0 ? 2.24 : 2.30)
      part(cover,new RoundedBoxGeometry(.09,.22,.12,2,.025),dark,x,-.28,z)
      part(cover,new BoxGeometry(.09,.12,.05),alloy,x+side*.025,-.27,z)
    }
  }
  part(cover,new RoundedBoxGeometry(1.6,.12,2.3,2,.09),dark,.35,2.99,-1.1)
  part(cover,new RoundedBoxGeometry(1.46,.14,2.15,2,.09),paint,.35,3.07,-1.1)
  for(const z of [-1.72,-.48]) {
    part(cover,hinge,alloy,-.39,3.15,z).rotation.x=Math.PI/2
    rail(cover,new Vector3(.78,3.15,z),new Vector3(.78,3.30,z),.033)
  }
  rail(cover,new Vector3(.78,3.30,-1.72),new Vector3(.78,3.30,-.48),.033)
  for(const side of [-1,1]) {
    for(const z of [-5.1,-3.65,-2.2]) rail(cover,new Vector3(side*1.79,2.90,z),new Vector3(side*1.79,3.74,z))
    for(const y of [3.28,3.74]) rail(cover,new Vector3(side*1.79,y,-5.1),new Vector3(side*1.79,y,-2.2))
  }
  for(const z of [-5.1,-2.2]) rail(cover,new Vector3(-1.79,3.74,z),new Vector3(1.79,3.74,z))
  const fan=new Group(), impeller=fanBlade()
  const finMetal=new MeshStandardMaterial({color:'#87979c',roughness:.38,metalness:.7,side:DoubleSide})
  part(fan,new CylinderGeometry(.65,.67,.13,36),dark,0,0,0)
  for(let i=0;i<7;i++)part(fan,impeller,finMetal,0,.12,0).rotation.y=i*2*Math.PI/7
  part(fan,new SphereGeometry(.145,18,12),alloy,0,.13,0).scale.y=.58
  for(const r of [.21,.34,.47,.60,.655]) {
    const hoop=part(fan,new TorusGeometry(r,r>.64 ? .026 : .012,6,40),alloy,0,.205,0)
    hoop.rotation.x=Math.PI/2
  }
  for(let i=0;i<4;i++) {
    const a=i*Math.PI/4
    rail(fan,new Vector3(-.65*Math.cos(a),.216,-.65*Math.sin(a)),new Vector3(.65*Math.cos(a),.216,.65*Math.sin(a)),.014)
  }
  fan.position.set(-.81,3.052,-3.86);cover.add(fan)
  const secondFan=fan.clone();secondFan.position.x=.81;cover.add(secondFan)
  const vane=new Group();vane.position.set(1.1,3.11,-5.38);cover.add(vane)
  part(vane,new CylinderGeometry(.045,.07,1.24,10),alloy,0,.51,0)
  part(vane,new BoxGeometry(.035,.25,.46),dark,0,1.14,-.35)
  part(vane,new CylinderGeometry(.026,.026,1.12,8),alloy,0,1.1,0).rotation.x=Math.PI/2
  const mast = part(cover,new CylinderGeometry(.075,.12,1.8,12),alloy,0,3.82,-4.9)
  const cups = new Group()
  cups.position.set(mast.position.x,4.72,mast.position.z)
  cover.add(cups)
  for(let i=0;i<3;i++){
    const arm = new Group()
    arm.rotation.y = i * 2*Math.PI/3
    cups.add(arm)
    part(arm,new CylinderGeometry(.025,.025,.66,8),alloy,.33,0,0).rotation.z = Math.PI/2
    part(arm,new SphereGeometry(.17,12,8,0,Math.PI),dark,.65,0,0)
  }
  part(cover,new CylinderGeometry(.14,.16,.28,12),safety,0,3.1,1.8)
  rotor.position.set(0,0,5.25)
  const tilt = new Group()
  tilt.rotation.x = -5 * Math.PI/180
  nacelle.add(tilt)
  tilt.add(rotor)
  const hub = part(rotor,new SphereGeometry(2,36,24),paint,0,0,.5)
  hub.scale.set(1,1,1.5)
  const bladePaint = new MeshStandardMaterial({vertexColors:true,metalness:.15,roughness:.46,side:DoubleSide})
  const blade = exteriorBlade(reference.rotorDiameter/2-bladeLength), blades: Group[] = []
  for(let i=0;i<3;i++) {
    const rootJoint = new Group(), pitchJoint = new Group()
    rootJoint.rotation.z = i*2*Math.PI/3
    const coned=new Group()
    coned.rotation.x=reference.precone*Math.PI/180
    rootJoint.add(coned);coned.add(pitchJoint)
    rotor.add(rootJoint)
    part(pitchJoint,blade,bladePaint,0,0,0)
    part(pitchJoint,new CylinderGeometry(1.805,1.805,.16,54),dark,0,2.08,0)
    for(const y of [1.98,2.18])part(pitchJoint,new CylinderGeometry(1.823,1.823,.046,54),alloy,0,y,0)
    const azimuth=Math.PI/6+i*2*Math.PI/3
    const seam=Array.from({length:12},(_,k)=>{
      const phi=.12+1.25*k/11, r=2.006*Math.sin(phi)
      return new Vector3(r*Math.cos(azimuth),r*Math.sin(azimuth),.5+3.009*Math.cos(phi))
    })
    part(rotor,new TubeGeometry(new CatmullRomCurve3(seam),15,.016,6,false),alloy,0,0,0)
    blades.push(pitchJoint)
  }
  const anchors = {
    wind_speed: { parent: nacelle, point: new Vector3(0,4.72,-4.9) },
    rotor_speed: { parent: rotor, point: new Vector3(0,0,3.3) },
    blade_pitch: { parent: blades[0], point: new Vector3(0,3.2,0) },
    active_power: { parent: root, point: new Vector3(0,2.5,3) },
  }
  if(options.movingExterior) {
    batchExteriorMeshes(root,[nacelle]);batchExteriorMeshes(cover,[cups])
  }
  return { root, nacelle, rotor, blades, cups, anchors, cover, yawHousing }
}
