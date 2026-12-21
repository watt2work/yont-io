import {
  BufferGeometry, Color, DoubleSide, Float32BufferAttribute, type Group, IcosahedronGeometry, InstancedMesh,
  Mesh, MeshLambertMaterial, MirroredRepeatWrapping, Object3D, type PlaneGeometry, SRGBColorSpace, TextureLoader,
} from 'three'
import forest from './media/valley-ground.webp'
import pineCrown from './media/surfaces/pine-crown.webp'
import groundCover from './media/surfaces/woodland-ground.webp'
import gravel from './media/surfaces/bank-gravel.webp'
import { rockMaterial } from './civilMaterials'
import { waterRibbon, type WaterTime } from './stationWater'

export const riverCentre = (z: number) => -49 + Math.sin(z*.012)*22
function bankWidth(z: number) {
  if(z < -43)return 58 + 10*Math.sin((z+43)*.022)
  // The three spill bays feed a common stilling basin before the valley narrows.
  return 12 + 2*Math.sin(z*.043) + 24*Math.exp(-(((z+30)/24)**2))
}
const clamp = (v: number) => Math.min(1,Math.max(0,v))
export function valleyHeight(x: number,z: number) {
  const bank = Math.abs(x-riverCentre(z)) - bankWidth(z)
  const edge = clamp(Math.min((380-Math.abs(x))/45,(275-Math.abs(z))/40))
  const apron = Math.hypot((x-15)/81,(z+8)/72)
  const hill = clamp((bank-3)/92)*clamp((apron-1)/1.4)
  const shore = z < -43 ? 8.6*clamp((bank+8)/12) : 1.2*clamp((bank+2)/7)
  return -.7 + edge*(shore + hill*(45+22*Math.sin(x*.018+z*.012)+14*Math.cos(z*.027)))
}

function texture(material:MeshLambertMaterial, url:string, repaint?:()=>void) {
  let disposed=false
  material.addEventListener('dispose',()=>{disposed=true})
  const map=new TextureLoader().load(url,()=>{if(!disposed) repaint?.()})
  map.colorSpace=SRGBColorSpace;map.anisotropy=4
  map.wrapS=map.wrapT=MirroredRepeatWrapping;material.map=map
}

function addForest(group:Group, random:()=>number, repaint?:()=>void) {
  // Two orthographic views of the same scanned pine keep individual branches visible at Atlas scale.
  const positions:number[]=[],uv:number[]=[],indices:number[]=[]
  for(let side=0;side<3;side++){
    const a=side*Math.PI/3, dx=.32*Math.cos(a), dz=.32*Math.sin(a), k=side*4
    positions.push(-dx,0,-dz,dx,0,dz,dx,1,dz,-dx,1,-dz)
    const left=.002+(side%2)*.5, right=left+.496
    uv.push(left,0,right,0,right,1,left,1);indices.push(k,k+1,k+2,k,k+2,k+3)
  }
  const geometry=new BufferGeometry()
  geometry.setAttribute('position',new Float32BufferAttribute(positions,3))
  geometry.setAttribute('uv',new Float32BufferAttribute(uv,2));geometry.setIndex(indices);geometry.computeVertexNormals()
  const canopy=new MeshLambertMaterial({side:DoubleSide,alphaTest:.32,alphaToCoverage:true})
  let disposed=false
  canopy.addEventListener('dispose',()=>{disposed=true})
  const crown=new TextureLoader().load(pineCrown,()=>{if(!disposed)repaint?.()})
  crown.colorSpace=SRGBColorSpace;crown.anisotropy=4;canopy.map=crown
  const trees=new InstancedMesh(geometry,canopy,670),pose=new Object3D(),tint=new Color()
  let count=0
  for(let i=0;i<1700 && count<trees.count;i++){
    const x=random()*600-300,z=random()*460-230
    if(Math.abs(x-riverCentre(z))<bankWidth(z)+3 || Math.hypot((x-9)/94,(z+3)/66)<1 ||
      (Math.abs(z+42)<11 && Math.abs(x-riverCentre(-43))<63))continue
    const h=7+random()*11, width=h*(.84+.28*random())
    pose.position.set(x,valleyHeight(x,z)-.26,z);pose.rotation.y=random()*Math.PI*2
    pose.scale.set(width,h,width);pose.updateMatrix()
    trees.setMatrixAt(count,pose.matrix);tint.setScalar(.86+.16*random());trees.setColorAt(count++,tint)
  }
  trees.count=count;trees.castShadow=true;trees.receiveShadow=true;group.add(trees)
}

export function dressValley(ground:Mesh<PlaneGeometry,MeshLambertMaterial>, boundary:Group, repaint?:()=>void) {
  const attr=ground.geometry.attributes.position, tint:number[]=[]
  for(let i=0;i<attr.count;i++){
    const x=attr.getX(i),z=attr.getZ(i),edge=clamp(Math.min((380-Math.abs(x))/35,(275-Math.abs(z))/35))
    tint.push(1,1,1,edge*edge*(3-2*edge))
  }
  ground.geometry.setAttribute('color',new Float32BufferAttribute(tint,4))
  ground.material.transparent=true;ground.renderOrder=-1
  texture(ground.material,forest,repaint)
  // Shore boulders follow the same meandering banks as the water mesh.
  const detailTextures=[groundCover,gravel].map(url=>{
    const tex=new TextureLoader().load(url,repaint);tex.colorSpace=SRGBColorSpace
    tex.wrapS=tex.wrapT=MirroredRepeatWrapping;tex.anisotropy=4;return tex
  })
  ground.material.addEventListener('dispose',()=>{for(const tex of detailTextures)tex.dispose()})
  const bank=new Float32Array(attr.count)
  for(let i=0;i<attr.count;i++)bank[i]=Math.abs(attr.getX(i)-riverCentre(attr.getZ(i)))-bankWidth(attr.getZ(i))
  ground.geometry.setAttribute('bankDistance',new Float32BufferAttribute(bank,1))
  ground.material.onBeforeCompile=s=>{
    s.uniforms.floorDetail={value:detailTextures[0]};s.uniforms.shoreDetail={value:detailTextures[1]}
    s.vertexShader='attribute float bankDistance; varying float shore; varying vec2 terrainXZ;\n'+s.vertexShader
    s.vertexShader=s.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nshore=bankDistance;terrainXZ=position.xz;')
    s.fragmentShader='uniform sampler2D floorDetail,shoreDetail; varying float shore; varying vec2 terrainXZ;\n'+s.fragmentShader
    s.fragmentShader=s.fragmentShader.replace('#include <map_fragment>',`#include <map_fragment>
      vec3 woodland=texture2D(floorDetail,terrainXZ*.24).rgb;
      vec3 shorebed=texture2D(shoreDetail,terrainXZ*.17).rgb;
      vec3 detail=mix(shorebed,woodland,smoothstep(3.,17.,shore+1.5*sin(terrainXZ.y*.13)));
      diffuseColor.rgb=mix(diffuseColor.rgb,detail*(.69+diffuseColor.rgb*.86),.72);`)
  }
  const stoneGeometry=new IcosahedronGeometry(1,2),stonePoints=stoneGeometry.attributes.position
  for(let i=0;i<stonePoints.count;i++){
    const x=stonePoints.getX(i),y=stonePoints.getY(i),z=stonePoints.getZ(i)
    const s=.83+.12*Math.sin(2.7*x+2.5*z)+.12*Math.cos(4.1*y-2.1*x)+.055*Math.sin(6.1*z+3.*y)
    stonePoints.setXYZ(i,x*s,y*s,z*s)
  }
  stoneGeometry.computeVertexNormals()
  const stone=new InstancedMesh(stoneGeometry,rockMaterial(()=>repaint?.()),520)
  const pose=new Object3D(), color=new Color()
  let seed=1307
  const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
  for(let i=0;i<stone.count;i++) {
    const z=rand()*494-247, side=i%2?1:-1
    const x=riverCentre(z)+side*(bankWidth(z)+rand()*6-1)
    const size=.19+Math.pow(rand(),2.0)*1.43
    pose.position.set(x,valleyHeight(x,z)+size*.3,z);pose.scale.set(size*1.25,size*.66,size)
    pose.rotation.set(rand()*.5,rand()*Math.PI,rand()*.4);pose.updateMatrix()
    stone.setMatrixAt(i,pose.matrix);stone.setColorAt(i,color.setHex(i%3===0?0xc6bdb0:0xb4bab0))
  }
  stone.receiveShadow=true;boundary.add(stone)
  addForest(boundary,rand,repaint)
}

export function addRiver(group:Group,time:WaterTime,repaint?:()=>void) {
  for(const upstream of [true,false]){
    const start=upstream?-274:-42,end=upstream?-45:274
    waterRibbon(group,upstream?'reservoir':'river',time,98,18,(along,cross)=>{
      const z=start+(end-start)*along
      return [riverCentre(z)+cross*bankWidth(z),upstream?6.8:.35,z]
    },repaint,true)
  }
}
