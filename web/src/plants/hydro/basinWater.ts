import {
  BufferGeometry, DoubleSide, Float32BufferAttribute, type Group, InstancedMesh, Mesh, MeshStandardMaterial, Object3D, PlaneGeometry,
  RepeatWrapping, SphereGeometry, SRGBColorSpace, TextureLoader, Vector2,
} from 'three'
import lakeImage from './media/reservoir-water.webp'
import riverImage from './media/tailrace-water.webp'
import type { WaterwayPose } from './flowMotion'

// x/z are scene coordinates. The two discharge zones coincide with the submerged draft
// outlet and spill chute. Each wake advects with the volume through its own route.
const waterFunctions = `
  uniform vec2 discharge, travel, basinCentre;
  varying vec2 waterXZ;
  float dischargeZone(vec2 p, float x, float z, float slope, float spread) {
    float d=max(0.,p.x-x), bank=p.y-z-slope*d;
    return smoothstep(-.25,.6,p.x-x)*exp(-d*.22-bank*bank/(spread+.18*d));
  }
  vec2 wakes(vec2 p) {
    #ifdef TAILRACE
    return vec2(dischargeZone(p,4.67,.02,.015,.28),dischargeZone(p,4.85,-4.25,.45,.36))*discharge;
    #else
    vec2 delta=p-vec2(-16.1,0.);
    return vec2(exp(-dot(delta,delta*vec2(.23,.64)))*discharge.x,0.);
    #endif
  }`
const foamFunctions = `
  #ifdef TAILRACE
  uniform sampler2D foamPattern;
  #endif
  float basinHash(vec2 i){return fract(sin(dot(i,vec2(127.1,311.7)))*43758.5453);}
  float basinNoise(vec2 p){
    vec2 i=floor(p),u=fract(p);u=u*u*(3.-2.*u);
    return mix(mix(basinHash(i),basinHash(i+vec2(1,0)),u.x),mix(basinHash(i+vec2(0,1)),basinHash(i+vec2(1,1)),u.x),u.y);
  }
  float whitewater(vec2 p,float phase){
    p.x-=phase*.78;
    vec2 q=p*vec2(1.35,2.8);q.y+=.76*sin(p.x*1.32+basinNoise(p));
    float f=.64*basinNoise(q)+.24*basinNoise(q*2.4)+.12*basinNoise(q*5.1);
    return .82*(1.-smoothstep(.012,.12,abs(f-.52)))+.40*smoothstep(.56,.76,f);
  }`

export function buildBasin(root:Group, tailrace:boolean, repaint:()=>void) {
  const [left,right,back,front,floor] = tailrace ? [4.8,13,-6.75,1.72,-3.03] : [-23,-16.18,-6.78,1.73,5.13]
  const width=right-left,depth=front-back,cx=(left+right)/2,cz=(back+front)/2
  const loader=new TextureLoader()
  const texture=loader.load(lakeImage,repaint)
  const foam=tailrace?loader.load(riverImage,repaint):null
  if(foam){foam.wrapS=foam.wrapT=RepeatWrapping;foam.colorSpace=SRGBColorSpace}
  texture.colorSpace=SRGBColorSpace;texture.wrapS=texture.wrapT=RepeatWrapping;texture.repeat.set(2.2,1.85)
  const discharge={value:new Vector2()}, travel={value:new Vector2()}
  const surface=new MeshStandardMaterial({map:texture,color:tailrace?'#498489':'#4c8385',roughness:.25,metalness:.18,
    transparent:true,opacity:.87,depthWrite:false,side:DoubleSide})
  surface.customProgramCacheKey=()=>tailrace?'hydro-tailrace':'hydro-forebay'
  if(foam)surface.addEventListener('dispose',()=>foam.dispose())
  surface.onBeforeCompile=shader=>{
    shader.uniforms.discharge=discharge;shader.uniforms.travel=travel;shader.uniforms.basinCentre={value:new Vector2(cx,cz)}
    if(foam)shader.uniforms.foamPattern={value:foam}
    const common=(tailrace?'#define TAILRACE\n':'')+waterFunctions+'\n'
    shader.vertexShader=common+shader.vertexShader
    shader.fragmentShader=common+foamFunctions+'\n'+shader.fragmentShader
    shader.vertexShader=shader.vertexShader.replace('#include <beginnormal_vertex>',`#include <beginnormal_vertex>
      waterXZ=basinCentre+vec2(position.x,-position.y);
      vec2 zone=wakes(waterXZ);
      float clock=travel.x+travel.y;
      vec2 a=waterXZ*vec2(2.3,2.7)+vec2(-clock,clock*.7);
      float churn=dot(zone,cos(vec2(waterXZ.x*4.8,waterXZ.x*3.8)-travel*2.2+waterXZ.y*3.3));
      objectNormal=normalize(vec3(-.061*cos(a.x)-.30*churn,.052*sin(a.y)+.16*churn,1.));`)
    shader.vertexShader=shader.vertexShader.replace('#include <begin_vertex>',`#include <begin_vertex>
      transformed.z+=.025*sin(a.x)+.022*cos(a.y)+.064*churn;`)
    shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>',`#include <map_fragment>
      vec2 zone=wakes(waterXZ);
      float foam=zone.x*whitewater(waterXZ,travel.x);
      #ifdef TAILRACE
      foam+=zone.y*whitewater(waterXZ+vec2(1.4,-.8),travel.y);
      foam+=.68*dot(zone,vec2(
        texture2D(foamPattern,waterXZ*vec2(.16,.33)-vec2(travel.x*.043,0.)).g,
        texture2D(foamPattern,waterXZ*vec2(.19,.41)-vec2(travel.y*.049,.24)).g));
      #else
      foam*=.37;
      #endif
      diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.78,.89,.85),clamp(foam,0.,.91));`)
  }
  const top=new Mesh(new PlaneGeometry(width,depth,72,52),surface)
  top.rotation.x=-Math.PI/2;top.position.set(cx,floor,cz);top.renderOrder=3
  // Vertical cut faces have no lid. The actual wave surface stays exposed along the waterline.
  const pos:number[]=[],colors:number[]=[],indices:number[]=[]
  const corners=[[left,front],[right,front],[right,back],[left,back]]
  for(let i=0;i<4;i++){
    const [x,z]=corners[i],[xx,zz]=corners[(i+1)%4],n=i*4
    pos.push(x,0,z,xx,0,zz,xx,1,zz,x,1,z)
    colors.push(.014,.10,.12,.014,.10,.12,.07,.32,.34,.07,.32,.34)
    indices.push(n,n+1,n+2,n,n+2,n+3)
  }
  const wall=new BufferGeometry()
  wall.setAttribute('position',new Float32BufferAttribute(pos,3));wall.setAttribute('color',new Float32BufferAttribute(colors,3))
  wall.setIndex(indices);wall.computeVertexNormals()
  const faces=new Mesh(wall,new MeshStandardMaterial({vertexColors:true,side:DoubleSide,roughness:.38,transparent:true,opacity:.57,depthWrite:false}))
  faces.position.y=floor;faces.renderOrder=2
  root.add(faces,top)
  const bubbles=tailrace?new InstancedMesh(new SphereGeometry(1,7,5),new MeshStandardMaterial({
    color:'#bbded7',roughness:.17,emissive:'#19494d',transparent:true,opacity:.62,depthWrite:false,
  }),84):null
  const bubble=new Object3D()
  if(bubbles){bubbles.frustumCulled=false;bubbles.renderOrder=4;root.add(bubbles)}
  return (level:number|null,state:WaterwayPose,design:number)=>{
    faces.visible=top.visible=level!==null
    if(bubbles)bubbles.visible=level!==null && ((state.flow??0)>0 || (state.spill??0)>0)
    if(level===null)return
    faces.scale.y=Math.max(.02,level-floor);top.position.y=floor+faces.scale.y
    discharge.value.set(Math.min(1.35,(state.flow??0)/design),Math.min(1.5,(state.spill??0)/design))
    travel.value.set(state.turbineTravel,state.spillTravel)
    texture.offset.x=-((state.turbineTravel+state.spillTravel)*.019%1)
    if(bubbles?.visible){
      for(let i=0;i<bubbles.count;i++){
        const turbine=i<54, strength=turbine?discharge.value.x:discharge.value.y
        const distance=turbine?state.turbineTravel:state.spillTravel
        const u=(i*.618034+distance*.36)%1, spread=(i*.754878%1)-.5
        const z=turbine?spread*(.83+2*u):-4.12+1.72*u+spread*(.91+u)
        const depth=(turbine?-2.24:-2.1)+.16*Math.sin(i*4.3)
        const surfaceY=level-.035-.08*(i*.41421%1)
        bubble.position.set((turbine?4.82:5.35)+u*3.8,Math.min(surfaceY,depth+(surfaceY-depth)*Math.sqrt(u)),z)
        const radius=(.019+.037*(i*.732%1))*Math.sin(Math.PI*u)*Math.sqrt(strength)
        bubble.scale.set(radius*1.45,radius*.81,radius);bubble.updateMatrix();bubbles.setMatrixAt(i,bubble.matrix)
      }
      bubbles.instanceMatrix.needsUpdate=true
    }
  }
}
