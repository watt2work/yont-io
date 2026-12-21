import {
  BoxGeometry, BufferGeometry, CatmullRomCurve3, Color, Float32BufferAttribute, Group, IcosahedronGeometry,
  CircleGeometry, InstancedMesh, type Material, Mesh, MeshLambertMaterial, Object3D, PlaneGeometry,
  SRGBColorSpace, TextureLoader, Vector3,
} from 'three'
import { batchExteriorMeshes, buildTurbine } from './turbine'
import groundImage from './media/ridge-ground.webp'

// Illustrative ridge layout in metres. The site coordinate comes from Atlas.
// The structures are scenery, while the authorized equipment list comes from the API.
const positions = [[-22,16],[258,-183],[-339,138],[485,-239]]
function ridge(x: number, z: number) {
  const edge=Math.max(0,Math.min(1,(640-Math.abs(x))/100,(440-Math.abs(z))/95))
  const crest=z+Math.sin(x/215)*65+.32*x
  return edge*(6+39*Math.exp(-((crest/124)**2)) + 6*Math.cos(x/115+z/97) + 3*Math.sin(x/51-z/61))
}
function height(x: number,z: number) {
  for (const [tx,tz] of positions) {
    const d=Math.hypot(x-tx,z-tz)
    if (d<22) {
      const mix=Math.min(1,Math.max(0,(d-9)/13))
      return ridge(tx,tz)*(1-mix)+ridge(x,z)*mix
    }
  }
  return ridge(x,z)
}
function serviceRoad(points: number[][], material: Material, width: number) {
  const path=new CatmullRomCurve3(points.map(([x,z])=>new Vector3(x,0,z)))
  const vertices:number[]=[], indices:number[]=[]
  for (let i=0;i<=160;i++) {
    const center=path.getPoint(i/160), tangent=path.getTangent(i/160)
    for (const sign of [-1,1]) {
      const x=center.x+sign*tangent.z*width/2, z=center.z-sign*tangent.x*width/2
      vertices.push(x,height(x,z)+.55,z)
    }
    if (i) { const n=i*2; indices.push(n-2,n,n-1,n,n+1,n-1) }
  }
  const geometry=new BufferGeometry()
  geometry.setAttribute('position',new Float32BufferAttribute(vertices,3)); geometry.setIndex(indices); geometry.computeVertexNormals()
  const road=new Mesh(geometry,material); road.receiveShadow=true
  return {road, path}
}
function addTurbines(equipment: Group, firstIndex: number) {
  const sites = positions.slice(firstIndex)
  const turbine=buildTurbine()
  turbine.rotor.rotation.z=.12
  batchExteriorMeshes(turbine.root)
  const transform=new Object3D()
  for(const surface of turbine.root.children) {
    if(!(surface instanceof Mesh))continue
    const mesh=new InstancedMesh(surface.geometry,surface.material,sites.length)
    mesh.castShadow=mesh.receiveShadow=true
    sites.forEach(([x,z],i)=>{
      transform.position.set(x,height(x,z),z)
      transform.rotation.y=-.33+.06*(i+firstIndex)
      transform.updateMatrix()
      mesh.setMatrixAt(i,transform.matrix)
    })
    equipment.add(mesh)
  }
}
export function windFarmExterior(options: { inspectPrimary?: boolean; repaint?: () => void } = {}) {
  const root=new Group(), equipment=new Group(), boundary=new Group(), buildings=new Group()
  equipment.name='equipment'; boundary.name='boundary'; buildings.name='buildings'
  root.add(boundary,buildings,equipment)
  const terrain=new PlaneGeometry(1280,880,112,88)
  terrain.rotateX(-Math.PI/2)
  const vertices=terrain.attributes.position, colors:number[]=[], tone=new Color()
  const grass=new Color('#7e815e'), stone=new Color('#afa286')
  for (let i=0;i<vertices.count;i++) {
    const x=vertices.getX(i), z=vertices.getZ(i)
    vertices.setY(i,height(x,z))
    const patch=.46+.2*Math.sin(x/41+z/33)+.13*Math.cos(x/15-z/19)+.1*Math.sin(x/6+z/14)
    tone.copy(grass).lerp(stone,patch)
    const edge = Math.max(0,Math.min(1,(640-Math.abs(x))/92,(440-Math.abs(z))/80))
    colors.push(tone.r,tone.g,tone.b,edge*edge*(3-2*edge))
  }
  const tint = new Float32BufferAttribute(colors,4)
  terrain.setAttribute('color',tint); terrain.computeVertexNormals()
  const soil = new MeshLambertMaterial({vertexColors:true,transparent:true})
  let disposed = false
  soil.addEventListener('dispose', () => { disposed = true })
  new TextureLoader().load(groundImage, texture => {
    if (disposed) { texture.dispose(); return }
    texture.colorSpace = SRGBColorSpace
    texture.anisotropy = 4
    for (let i=0;i<tint.count;i++) tint.setXYZ(i,1,1,1)
    tint.needsUpdate = true
    soil.map = texture
    soil.needsUpdate = true
    options.repaint?.()
  })
  const ground=new Mesh(terrain,soil)
  ground.renderOrder = -1
  ground.receiveShadow=true; root.add(ground)
  const { road, path }=serviceRoad([[-625,245],[-470,162],[-339,138],[-178,40],[-83,62],[-22,16],
    [82,-28],[139,-119],[206,-132],[258,-183],[363,-163],[429,-224],[485,-239],[605,-259]],
    new MeshLambertMaterial({color:'#c6b99b'}),7)
  boundary.add(road)
  const gravel = road.material
  const pad = new CircleGeometry(1, 32).rotateX(-Math.PI/2)
  for (const [x,z] of positions) {
    const apron = new Mesh(pad, gravel)
    apron.scale.set(19,1,13)
    apron.position.set(x,height(x,z)+.63,z)
    apron.receiveShadow = true
    boundary.add(apron)
  }
  const verge=path.getPoints(150)
  let seed=37
  const random=()=>{seed=(1664525*seed+1013904223)>>>0;return seed/4294967296}
  const scrub=new InstancedMesh(new IcosahedronGeometry(1,1),new MeshLambertMaterial({color:'white'}),680)
  const transform=new Object3D()
  let count=0
  for(let i=0;i<1750 && count<scrub.count;i++) {
    const x=(random()-.5)*1210,z=(random()-.5)*804
    if(positions.some(([tx,tz])=>Math.hypot(x-tx,z-tz)<14) || verge.some(v=>Math.hypot(x-v.x,z-v.z)<9)) continue
    const size=.7+random()*1.8
    transform.position.set(x,height(x,z)+size*.3,z); transform.scale.set(size*1.6,size*.7,size*1.15)
    transform.rotation.set(.14,random()*Math.PI,.09); transform.updateMatrix()
    scrub.setMatrixAt(count,transform.matrix)
    scrub.setColorAt(count++,tone.set(random()>.55 ? '#4f5940' : '#686a45'))
  }
  scrub.count=count; boundary.add(scrub)
  const building=new Mesh(new BoxGeometry(14,4.2,8),new MeshLambertMaterial({color:'#c7c4b4'}))
  building.position.set(-61,height(-61,49)+2.1,49); building.castShadow=true; buildings.add(building)
  addTurbines(equipment,options.inspectPrimary ? 1 : 0)
  if (options.inspectPrimary) {
    const [x,z] = positions[0]
    root.position.set(-x,-height(x,z),-z)
  }
  return root
}
