import {
  BufferGeometry, Color, DoubleSide, Float32BufferAttribute, type Group, IcosahedronGeometry, InstancedMesh, Mesh,
  MeshLambertMaterial, MirroredRepeatWrapping, Object3D, SRGBColorSpace, TextureLoader,
} from 'three'
import forestFloor from '../plants/hydro/media/valley-ground.webp'
import pineCrown from '../plants/hydro/media/surfaces/pine-crown.webp'
import groundCover from '../plants/hydro/media/surfaces/woodland-ground.webp'
import gravel from '../plants/hydro/media/surfaces/bank-gravel.webp'
import { rockMaterial } from '../plants/hydro/civilMaterials'

// Atlas ground for exteriors built on a measured height grid (DEM) instead of the procedural valley.
// The surface blend and the card trees are the ones the illustrative hydro valley uses.

export type HeightGrid = { step:number; halfX:number; halfZ:number; nx:number; nz:number; heights:Float32Array }
export type Bounds = { halfX:number; halfZ:number; fade:number }

export function decodeGrid(src:{ step:number; halfX:number; halfZ:number; nx:number; nz:number; heights:string }):HeightGrid {
  const bytes=Uint8Array.from(atob(src.heights),c=>c.charCodeAt(0))
  const raw=new Int16Array(bytes.buffer,bytes.byteOffset,bytes.byteLength/2)
  return { ...src, heights:Float32Array.from(raw,v=>v/10) }
}

/** Bilinear height in the grid's east/south frame, clamped at the edges. */
export function gridHeight(g:HeightGrid) {
  return (x:number,z:number)=>{
    const j=Math.min(g.nx-1.001,Math.max(0,(x+g.halfX)/g.step)),i=Math.min(g.nz-1.001,Math.max(0,(z+g.halfZ)/g.step))
    const j0=Math.floor(j),i0=Math.floor(i),fj=j-j0,fi=i-i0,h=g.heights,n=g.nx
    return h[i0*n+j0]*(1-fi)*(1-fj)+h[(i0+1)*n+j0]*fi*(1-fj)+h[i0*n+j0+1]*(1-fi)*fj+h[(i0+1)*n+j0+1]*fi*fj
  }
}

export const clamp01=(v:number)=>Math.min(1,Math.max(0,v))
/** 1 inside, 0 at the edge of the modelled ground; smooth in between. */
export function edgeFade(b:Bounds,x:number,z:number) {
  const e=clamp01(Math.min((b.halfX-Math.abs(x))/b.fade,(b.halfZ-Math.abs(z))/b.fade))
  return e*e*(3-2*e)
}

function photo(url:string,repaint?:()=>void) {
  const tex=new TextureLoader().load(url,()=>repaint?.())
  tex.colorSpace=SRGBColorSpace;tex.wrapS=tex.wrapT=MirroredRepeatWrapping;tex.anisotropy=4
  return tex
}

/** A rectangle of the ground (world frame) meshed at a finer step, e.g. where walls meet cut ground. */
export type Refine = { x0:number; x1:number; z0:number; z1:number; step:number }

/**
 * Textured ground. `shore(x,z,y)` is the distance in metres from open water (≤0 at the waterline);
 * near water the bank gravel shows, further away the woodland floor. `refine` rectangles are snapped
 * outward to the coarse grid and meshed at their own step; their rim follows the coarse edges so the
 * two meshes meet without cracks.
 */
export function dressedTerrain(b:Bounds,step:number,height:(x:number,z:number)=>number,
  shore:(x:number,z:number,y:number)=>number,repaint?:()=>void,refine:Refine[]=[]) {
  const nx=Math.round(2*b.halfX/step),nz=Math.round(2*b.halfZ/step)
  const positions:number[]=[],uv:number[]=[],tint:number[]=[],bank:number[]=[],indices:number[]=[]
  const patches=refine.map(r=>({
    j0:Math.max(0,Math.floor((r.x0+b.halfX)/step)),j1:Math.min(nx,Math.ceil((r.x1+b.halfX)/step)),
    i0:Math.max(0,Math.floor((r.z0+b.halfZ)/step)),i1:Math.min(nz,Math.ceil((r.z1+b.halfZ)/step)),
    k:Math.max(1,Math.round(step/r.step)),
  }))
  const inPatch=(i:number,j:number)=>patches.some(p=>i>=p.i0 && i<p.i1 && j>=p.j0 && j<p.j1)
  const vertex=(x:number,z:number,y:number)=>{
    positions.push(x,y,z);uv.push((x+b.halfX)/(2*b.halfX)*3,1-(z+b.halfZ)/(2*b.halfZ)*3)
    tint.push(1,1,1,edgeFade(b,x,z));bank.push(shore(x,z,y))
  }
  const coarse:number[]=[]
  for(let i=0;i<=nz;i++)for(let j=0;j<=nx;j++){
    const x=-b.halfX+j*step,z=-b.halfZ+i*step,y=height(x,z)
    coarse.push(y);vertex(x,z,y)
    if(i<nz && j<nx && !inPatch(i,j)){const a=i*(nx+1)+j;indices.push(a,a+nx+1,a+1,a+1,a+nx+1,a+nx+2)}
  }
  for(const p of patches){
    const n=(p.j1-p.j0)*p.k,m=(p.i1-p.i0)*p.k,start=positions.length/3,fine=step/p.k
    for(let i=0;i<=m;i++)for(let j=0;j<=n;j++){
      const x=-b.halfX+p.j0*step+j*fine,z=-b.halfZ+p.i0*step+i*fine
      let y:number
      if(i===0||i===m){ // rim along x: linear between the coarse vertices
        const ci=p.i0+i/p.k,cj=p.j0+Math.floor(j/p.k),t=(j%p.k)/p.k
        y=coarse[ci*(nx+1)+cj]*(1-t)+(t>0?coarse[ci*(nx+1)+cj+1]*t:0)
      }else if(j===0||j===n){ // rim along z
        const cj=p.j0+j/p.k,ci=p.i0+Math.floor(i/p.k),t=(i%p.k)/p.k
        y=coarse[ci*(nx+1)+cj]*(1-t)+(t>0?coarse[(ci+1)*(nx+1)+cj]*t:0)
      }else y=height(x,z)
      vertex(x,z,y)
      if(i<m && j<n){const a=start+i*(n+1)+j;indices.push(a,a+n+1,a+1,a+1,a+n+1,a+n+2)}
    }
  }
  const geometry=new BufferGeometry()
  geometry.setAttribute('position',new Float32BufferAttribute(positions,3))
  geometry.setAttribute('uv',new Float32BufferAttribute(uv,2))
  geometry.setAttribute('color',new Float32BufferAttribute(tint,4))
  geometry.setAttribute('bankDistance',new Float32BufferAttribute(bank,1))
  geometry.setIndex(indices);geometry.computeVertexNormals()
  const material=new MeshLambertMaterial({vertexColors:true,transparent:true})
  material.map=photo(forestFloor,repaint)
  const detail=[photo(groundCover,repaint),photo(gravel,repaint)]
  material.addEventListener('dispose',()=>{for(const tex of detail)tex.dispose()})
  material.customProgramCacheKey=()=>'atlas-dem-ground-v1'
  material.onBeforeCompile=s=>{
    s.uniforms.floorDetail={value:detail[0]};s.uniforms.shoreDetail={value:detail[1]}
    s.vertexShader='attribute float bankDistance; varying float shore; varying vec3 terrainPoint; varying vec3 terrainNormal;\n'+s.vertexShader
    s.vertexShader=s.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nshore=bankDistance;terrainPoint=position;terrainNormal=normal;')
    s.fragmentShader='uniform sampler2D floorDetail,shoreDetail; varying float shore; varying vec3 terrainPoint; varying vec3 terrainNormal;\n'+s.fragmentShader
    s.fragmentShader=s.fragmentShader.replace('#include <map_fragment>',`#include <map_fragment>
      vec2 xz=terrainPoint.xz;
      vec3 woodland=texture2D(floorDetail,xz*.24).rgb;
      vec3 shorebed=texture2D(shoreDetail,xz*.17).rgb;
      // Steep faces read as rock and scree, as on the valley sides of the illustrative model.
      float steep=smoothstep(.62,.86,1.-normalize(terrainNormal).y);
      vec3 detail=mix(shorebed,woodland,smoothstep(3.,17.,shore+1.5*sin(xz.y*.13)));
      detail=mix(detail,shorebed*.92,steep*.55);
      diffuseColor.rgb=mix(diffuseColor.rgb,detail*(.69+diffuseColor.rgb*.86),.72);`)
  }
  const ground=new Mesh(geometry,material)
  ground.name='ground';ground.receiveShadow=true;ground.renderOrder=-1
  return ground
}

export function seeded(seed:number) {
  return ()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
}

/**
 * Crossed-card trees from a two-view crown texture (left/right halves). `place` returns the ground
 * height to plant on, or null to leave the spot open (water, structures, roads, rock).
 */
export function cardForest(group:Group,options:{ count:number; tries:number; area:Bounds; random:()=>number;
  place:(x:number,z:number)=>number|null; height:[number,number]; crown?:string }, repaint?:()=>void) {
  const positions:number[]=[],uv:number[]=[],indices:number[]=[]
  for(let side=0;side<3;side++){
    const a=side*Math.PI/3,dx=.32*Math.cos(a),dz=.32*Math.sin(a),k=side*4
    positions.push(-dx,0,-dz,dx,0,dz,dx,1,dz,-dx,1,-dz)
    const left=.002+(side%2)*.5,right=left+.496
    uv.push(left,0,right,0,right,1,left,1);indices.push(k,k+1,k+2,k,k+2,k+3)
  }
  const geometry=new BufferGeometry()
  geometry.setAttribute('position',new Float32BufferAttribute(positions,3))
  geometry.setAttribute('uv',new Float32BufferAttribute(uv,2));geometry.setIndex(indices);geometry.computeVertexNormals()
  const canopy=new MeshLambertMaterial({side:DoubleSide,alphaTest:.32,alphaToCoverage:true})
  canopy.map=photo(options.crown ?? pineCrown,repaint)
  const trees=new InstancedMesh(geometry,canopy,options.count),pose=new Object3D(),tint=new Color()
  const {random,area,place}=options
  let count=0
  for(let i=0;i<options.tries && count<trees.count;i++){
    const x=(random()*2-1)*area.halfX,z=(random()*2-1)*area.halfZ
    if(random()>edgeFade(area,x,z))continue
    const y=place(x,z)
    if(y===null)continue
    const h=options.height[0]+random()*(options.height[1]-options.height[0]),width=h*(.84+.28*random())
    pose.position.set(x,y-.26,z);pose.rotation.y=random()*Math.PI*2
    pose.scale.set(width,h,width);pose.updateMatrix()
    trees.setMatrixAt(count,pose.matrix);tint.setScalar(.82+.2*random());trees.setColorAt(count++,tint)
  }
  trees.count=count;trees.castShadow=true;trees.receiveShadow=true;trees.name='trees'
  group.add(trees)
  return trees
}

/** Rounded boulders from the illustrative valley, scattered by `spot` (returns [x,y,z,size] or null). */
export function boulders(group:Group,count:number,random:()=>number,
  spot:(i:number)=>[number,number,number,number]|null,repaint?:()=>void) {
  const stoneGeometry=new IcosahedronGeometry(1,2),p=stoneGeometry.attributes.position
  for(let i=0;i<p.count;i++){
    const x=p.getX(i),y=p.getY(i),z=p.getZ(i)
    const s=.83+.12*Math.sin(2.7*x+2.5*z)+.12*Math.cos(4.1*y-2.1*x)+.055*Math.sin(6.1*z+3.*y)
    p.setXYZ(i,x*s,y*s,z*s)
  }
  stoneGeometry.computeVertexNormals()
  const stone=new InstancedMesh(stoneGeometry,rockMaterial(()=>repaint?.()),count)
  const pose=new Object3D(),color=new Color()
  let n=0
  for(let i=0;i<count*3 && n<count;i++){
    const at=spot(i)
    if(!at)continue
    const [x,y,z,size]=at
    pose.position.set(x,y+size*.3,z);pose.scale.set(size*1.25,size*.66,size)
    pose.rotation.set(random()*.5,random()*Math.PI,random()*.4);pose.updateMatrix()
    stone.setMatrixAt(n,pose.matrix);stone.setColorAt(n++,color.setHex(n%3===0?0xc6bdb0:0xb4bab0))
  }
  stone.count=n;stone.receiveShadow=true;stone.castShadow=true;group.add(stone)
  return stone
}
