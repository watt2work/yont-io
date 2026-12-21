import {
  BoxGeometry, BufferGeometry, CatmullRomCurve3, Color, ConeGeometry, CylinderGeometry, DodecahedronGeometry, DoubleSide,
  ExtrudeGeometry, Float32BufferAttribute, Group, InstancedMesh, Mesh, MeshStandardMaterial, Object3D,
  ShaderMaterial, Shape, TorusGeometry, TubeGeometry, Vector3,
  type Curve, type Material,
} from 'three'
import { civilMaterials, projectSurface } from './civilMaterials'
import { buildIntakeDetails } from './intake'
import { buildBasin } from './basinWater'
import { reference, type Channel } from './model'
import type { WaterwayPose } from './flowMotion'
import { waterwayRoutes } from './waterwayPath'
import type { francisUnit } from './francis'

type XYZ = [number,number,number]
export const waterwayStations = {
  intake: {label:'Su alma ızgarası',target:[-15.95,7.52,0],offset:[-7.45,3.10,6.83],channel:'headwater_level'},
  penstock: {label:'Cebri boru',target:[-10.6,3.65,0],offset:[3.1,4.2,13],channel:'penstock_pressure'},
  distributor: {label:'Ayar çemberi ve servomotor',target:[.05,1.82,0],offset:[2.5,4.3,5.2],channel:'guide_vane_position'},
  generator: {label:'Jeneratör sargıları',target:[0,5.46,0],offset:[2.4,2.0,6.1],channel:'active_power'},
  runner: {label:'Francis çarkı',target:[0,.98,0],offset:[2.65,1.37,5.55],channel:'guide_vane_position'},
  outlet: {label:'Emme borusu ve mansap',target:[5.8,-1.57,-.85],offset:[4.3,5.45,9.2],channel:'tailwater_level'},
  spillway: {label:'Dolusavak',target:[-12.3,7,-4.4],offset:[5.8,5,-12.8],channel:'spillway_flow'},
} satisfies Record<string,{label:string;target:XYZ;offset:XYZ;channel:Channel}>
export type WaterwayStation = keyof typeof waterwayStations
export const waterwayTags: Record<Channel,XYZ> = {
  headwater_level:[-19.8,8.4,1.25],turbine_flow:[-12.1,4.85,.65],penstock_pressure:[-8.2,3.75,-.3],
  net_head:[-3.5,2.1,.7],guide_vane_position:[1,1.7,1.2],active_power:[1.3,6,.4],
  bearing_temperature:[.6,3.8,.45],tailwater_level:[8.3,-.85,1.2],spillway_flow:[-11.6,7.6,-5.1],
}
const tau=2*Math.PI
const clamp=(v:number,lo:number,hi:number)=>Math.min(hi,Math.max(lo,v))

// Railings, ribs and supports share geometry. Batch only the stationary civil meshes;
// machine parts and water surfaces keep their independent transforms.
function instanceCivilMeshes(root:Group){
  const batches=new Map<string,Mesh[]>()
  for(const mesh of root.children){
    if(!(mesh instanceof Mesh) || mesh instanceof InstancedMesh || Array.isArray(mesh.material))continue
    const key=mesh.geometry.uuid+mesh.material.uuid
    const group=batches.get(key)
    if(group)group.push(mesh)
    else batches.set(key,[mesh])
  }
  for(const batch of batches.values()){
    if(batch.length<3)continue
    const combined=new InstancedMesh(batch[0].geometry,batch[0].material,batch.length)
    batch.forEach((mesh,i)=>{mesh.updateMatrix();combined.setMatrixAt(i,mesh.matrix);root.remove(mesh)})
    combined.computeBoundingSphere();root.add(combined)
  }
}
// An open sheet follows the spillway crest and the chute floor, broadening as bypass discharge rises.
function spillSheet(path:Curve<Vector3>){
  const positions:number[]=[],offsets:number[]=[],uv:number[]=[],index:number[]=[]
  const up=new Vector3(0,1,0),across=new Vector3(),normal=new Vector3(),offset=new Vector3()
  const rows=120,columns=8
  for(let i=0;i<=rows;i++){
    const u=i/rows,p=path.getPointAt(u),tangent=path.getTangentAt(u)
    across.crossVectors(tangent,up).normalize();normal.crossVectors(across,tangent).normalize()
    for(let j=0;j<=columns;j++){
      const v=j/columns
      offset.copy(across).multiplyScalar((v-.5)*.99).addScaledVector(normal,.045*Math.sin(Math.PI*v))
      offsets.push(offset.x,offset.y,offset.z);positions.push(p.x+offset.x,p.y+offset.y,p.z+offset.z);uv.push(u,v)
      if(i<rows && j<columns){const n=i*(columns+1)+j;index.push(n,n+1,n+columns+1,n+1,n+columns+2,n+columns+1)}
    }
  }
  const g=new BufferGeometry()
  g.setAttribute('position',new Float32BufferAttribute(positions,3));g.setAttribute('across',new Float32BufferAttribute(offsets,3))
  g.setAttribute('uv',new Float32BufferAttribute(uv,2));g.setIndex(index);g.computeVertexNormals()
  return g
}

// The distance coordinate never resets at the screen, casing or draft tube.
function current(path:Curve<Vector3>,radius:number,spill:boolean){
  const geometry=spill?spillSheet(path):new TubeGeometry(path,240,radius,20,false)
  const material=new ShaderMaterial({
    defines:spill ? {SPILL:1} : {},
    uniforms:{phase:{value:0},tubeRadius:{value:radius},widthScale:{value:1},headSurface:{value:-1000},tailSurface:{value:-1000},lengthWorld:{value:path.getLength()},
      base:{value:new Color(spill?'#168cab':'#079cb0')},crest:{value:new Color(spill?'#e2f7fa':'#96fff5')}},
    vertexShader:`varying vec2 coord;varying float edgeLight;uniform float tubeRadius,phase;
      #ifdef SPILL
      attribute vec3 across; uniform float widthScale; varying vec2 worldXY;
      #endif
      void main(){coord=uv;vec3 p=position;
        #ifdef SPILL
        p+=across*(widthScale-1.)+normal*.025*sin(uv.x*184.-phase*2.4+uv.y*3.5);
        worldXY=(modelMatrix*vec4(p,1.)).xy;
        #else
        float openWater=(1.-smoothstep(.08,.20,coord.x))+.79*smoothstep(.80,.96,coord.x);
        p-=normal*tubeRadius*.63*openWater;
        #endif
        vec4 eye=modelViewMatrix*vec4(p,1.);
        edgeLight=1.-abs(dot(normalize(normalMatrix*normal),normalize(-eye.xyz)));
        gl_Position=projectionMatrix*eye;}`,
    fragmentShader:`varying vec2 coord; varying float edgeLight; uniform float phase,lengthWorld; uniform vec3 base,crest;
      #ifdef SPILL
      varying vec2 worldXY;uniform float headSurface,tailSurface;
      #endif
      void main(){
        float s=coord.x*lengthWorld, a=coord.y*6.2831853, adv=s*.72-phase;
        float threads=.5+.5*cos(a*8.+.75*sin(adv*1.55+a)+.35*sin(adv*3.7-a));
        float pulse=.5+.5*cos(adv*4.+.7*sin(a*3.+s*.9));
        float foam=pow(threads,3.)*(.20+.80*pow(pulse,2.));
        float opacity=.105+.22*edgeLight+.53*foam;
        opacity*=1.-.68*smoothstep(.78,.97,coord.x);
        #ifdef SPILL
        foam+=.32*pow(.5+.5*sin(adv*9.+3.*sin(a*4.+adv*.9)),4.);
        opacity=.67+.29*foam;
        opacity*=mix(smoothstep(-.24,.09,worldXY.y-headSurface),1.,smoothstep(-16.5,-14.1,worldXY.x));
        opacity*=mix(1.,smoothstep(-.24,.09,worldXY.y-tailSurface),smoothstep(.6,5.7,worldXY.x));
        #endif
        float fade=smoothstep(0.,.058,coord.x)*smoothstep(0.,.072,1.-coord.x);
        gl_FragColor=vec4(mix(base,crest,clamp(.1+.95*foam,0.,1.)),opacity*fade);
        #include <colorspace_fragment>
      }`,transparent:true,depthWrite:false,side:DoubleSide,
  })
  const mesh=new Mesh(geometry,material);mesh.renderOrder=4
  return {mesh,material}
}

export function buildWaterway(unit:ReturnType<typeof francisUnit>,repaint:()=>void){
  const root=new Group(),routes=waterwayRoutes(unit)
  root.add(unit.body)
  const standard=(color:string,metalness=0,roughness=.66)=>new MeshStandardMaterial({color,metalness,roughness,side:DoubleSide})
  const {concrete,rock}=civilMaterials(repaint)
  const steel=standard('#647d86',.64,.35),
    dark=standard('#374e56',.43,.46),brass=standard('#cc9861',.38,.42),rail=standard('#dfad59',.36,.4), pale=standard('#c6d5d6',.54,.3)
  const concreteBlocks=new Map<string,BoxGeometry>()
  const cube=new BoxGeometry(1,1,1)
  function piece(geometry:BufferGeometry,material:Material,x=0,y=0,z=0){
    const mesh=new Mesh(geometry,material);mesh.position.set(x,y,z);root.add(mesh);return mesh
  }
  function box(m:Material,x:number,y:number,z:number,w:number,h:number,d:number){
    if(m===concrete){
      const key=[w,h,d].join('/')
      let block=concreteBlocks.get(key)
      if(!block){block=new BoxGeometry(w,h,d);projectSurface(block,3.5);concreteBlocks.set(key,block)}
      return piece(block,m,x,y,z)
    }
    const mesh=piece(cube,m,x,y,z);mesh.scale.set(w,h,d);return mesh
  }
  function section(points:number[][],z0:number,z1:number,m:Material){
    const shape=new Shape();points.forEach(([x,y],i)=>{ if(i) shape.lineTo(x,y); else shape.moveTo(x,y) });shape.closePath()
    const geometry=new ExtrudeGeometry(shape,{depth:z1-z0,bevelEnabled:false})
    projectSurface(geometry,m===rock?6.8:3.5)
    return piece(geometry,m,0,0,z0)
  }
  const direction=new Vector3(),up=new Vector3(0,1,0),forward=new Vector3(0,0,1)
  function beam(a:XYZ,b:XYZ,width:number,depth:number,material:Material){
    const start=new Vector3(...a),end=new Vector3(...b),mid=start.clone().lerp(end,.5)
    const mesh=box(material,mid.x,mid.y,mid.z,width,start.distanceTo(end),depth)
    mesh.quaternion.setFromUnitVectors(up,direction.subVectors(end,start).normalize())
    return mesh
  }
  function conduit(points:XYZ[],radius:number,material:Material){
    const path=new CatmullRomCurve3(points.map(p=>new Vector3(...p)))
    return piece(new TubeGeometry(path,24,radius,8,false),material)
  }
  function handrail(x1:number,x2:number,y:number,z:number){
    for(const h of [.38,.72]) box(rail,(x1+x2)/2,y+h,z,x2-x1,.047,.047)
    const n=Math.ceil((x2-x1)/1.35)
    for(let i=0;i<=n;i++) box(steel,x1+(x2-x1)*i/n,y+.36,z,.07,.76,.07)
  }
  const bed=[[-23,-4.3],[13,-4.3],[13,-3.18],[5,-3.18],[2.3,-3.58],[-1.7,-3.58],[-3.2,-1.08],[-7,-.75],[-9,.15],[-12.7,3.7],[-15,4.82],[-16.5,4.98],[-23,4.98]]
  section(bed,-7,1.9,rock)
  box(concrete,-19.5,5.04,-2.4,7,.15,8.4)
  box(concrete,8.9,-3.12,-2.35,8.2,.18,8.45)
  // Two headwalls surround the open intake. Bars, cross ties and the lifting deck expose the screen.
  section([[-16.6,4.94],[-14.3,4.94],[-14,8.72],[-14.6,9.04],[-16.3,9.04]],-1.21,-.95,concrete)
  section([[-16.6,4.94],[-14.3,4.94],[-14.24,5.58],[-16.52,5.58]],.95,1.21,concrete)
  beam([-16.38,5.13,1.0],[-15.84,8.74,1.0],.115,.11,steel)
  for(let i=0;i<16;i++){
    const z=-.92+i*.122
    beam([-16.38,5.14,z],[-15.84,8.73,z],.052,.052,dark)
  }
  for(const h of [5.65,6.6,7.6,8.65])box(steel,-16.38+(h-5.14)*.15,h,0,.083,.067,2.03)
  box(concrete,-15.08,9.0,-.02,2.95,.22,2.52)
  handrail(-16.54,-13.62,9.13,-1.18);handrail(-16.54,-13.62,9.13,1.18)
  for(const z of [-.96,.96])box(dark,-14.85,9.85,z,.16,1.55,.15)
  box(rail,-14.85,10.64,0,.31,.23,2.35)
  const updateScreen=buildIntakeDetails(root,steel,dark,brass,rail)
  // An open half-shell follows the descending centreline and leaves the pressure conduit visible.
  const shellPos:number[]=[],ix:number[]=[]
  for(let i=0;i<=56;i++){
    const p=routes.penstock.getPointAt(i/56),v=routes.penstock.getTangentAt(i/56),normal=new Vector3(-v.y,v.x,0).normalize()
    for(let j=0;j<=24;j++){
      const a=.28+3.98*j/24,r=.74
      shellPos.push(p.x+normal.x*Math.cos(a)*r,p.y+normal.y*Math.cos(a)*r,p.z-Math.sin(a)*r)
      if(i<56&&j<24){const n=i*25+j;ix.push(n,n+1,n+25,n+1,n+26,n+25)}
    }
  }
  const wall=new BufferGeometry();wall.setAttribute('position',new Float32BufferAttribute(shellPos,3));wall.setIndex(ix);wall.computeVertexNormals();piece(wall,steel)
  const shellFrom=.28, shellTo=4.26, bore=.74
  // Shell coordinates: u along the penstock, a around it (a=0 top, pi bottom, the cut faces +z), r from the axis.
  const axisPoint=new Vector3(),axisTangent=new Vector3(),axisNormal=new Vector3()
  function onShell(u:number,a:number,r:number,out=new Vector3()){
    routes.penstock.getPointAt(u,axisPoint);routes.penstock.getTangentAt(u,axisTangent)
    axisNormal.set(-axisTangent.y,axisTangent.x,0).normalize()
    return out.copy(axisPoint).addScaledVector(axisNormal,Math.cos(a)*r).add(new Vector3(0,0,-Math.sin(a)*r))
  }
  // A closed annular band around the shell: flanges, stiffeners and saddle plates.
  function band(u:number,rIn:number,rOut:number,half:number,a0:number,a1:number,material:Material){
    const len=routes.penstock.getLength(),columns=40,position:number[]=[],index:number[]=[],ring:Vector3[][]=[]
    for(const [du,r] of [[-half,rIn],[-half,rOut],[half,rOut],[half,rIn]] as const){
      const row:Vector3[]=[]
      for(let j=0;j<=columns;j++)row.push(onShell(clamp(u+du/len,0,1),a0+(a1-a0)*j/columns,r))
      ring.push(row)
    }
    const add=(v:Vector3)=>{position.push(v.x,v.y,v.z);return position.length/3-1}
    for(let k=0;k<4;k++){
      const a=ring[k],b=ring[(k+1)%4]
      for(let j=0;j<columns;j++){const n=[add(a[j]),add(a[j+1]),add(b[j+1]),add(b[j])];index.push(n[0],n[1],n[2],n[0],n[2],n[3])}
    }
    for(const j of [0,columns]){const n=ring.map(row=>add(row[j]));index.push(n[0],n[1],n[2],n[0],n[2],n[3])}
    const g=new BufferGeometry();g.setAttribute('position',new Float32BufferAttribute(position,3));g.setIndex(index);g.computeVertexNormals()
    return piece(g,material)
  }
  const bolts=new InstancedMesh(new CylinderGeometry(.034,.034,.16,6),pale,8*12),pose=new Object3D()
  for(let i=0;i<8;i++){
    const u=i/7
    band(u,bore,.86,.05,shellFrom,shellTo,i===0||i===7?brass:steel)
    routes.penstock.getTangentAt(u,axisTangent)
    for(let j=0;j<12;j++){
      onShell(u,shellFrom+(shellTo-shellFrom)*(j+.5)/12,.80,pose.position)
      pose.quaternion.setFromUnitVectors(up,axisTangent);pose.updateMatrix();bolts.setMatrixAt(i*12+j,pose.matrix)
    }
  }
  root.add(bolts)
  // Concrete piers carry the penstock on 120 degree steel saddles; their feet are cast into the rock.
  const rockTop=(x:number)=>{
    const top=bed.slice(2)
    for(let k=0;k<top.length-1;k++){const [x0,y0]=top[k],[x1,y1]=top[k+1];if((x-x0)*(x-x1)<=0)return y0+(y1-y0)*(x-x0)/(x1-x0)}
    return -4.3
  }
  function pier(u:number){
    const centre=routes.penstock.getPointAt(u),tangent=routes.penstock.getTangentAt(u),slope=tangent.y/tangent.x
    const seat=bore+.05,cos=1/Math.sqrt(1+slope*slope),halfX=.34,halfZ=.92,cradle=seat*Math.sin(Math.PI/3)
    const top=(x:number,z:number)=>centre.y+slope*(x-centre.x)-Math.sqrt(seat*seat-Math.min(z*z,cradle*cradle))/cos
    const foot=(x:number)=>rockTop(x)-.25
    const position:number[]=[],index:number[]=[],nx=6,nz=18
    const grid=(f:(i:number,j:number)=>XYZ,ni:number,nj:number)=>{
      const base=position.length/3
      for(let i=0;i<=ni;i++)for(let j=0;j<=nj;j++)position.push(...f(i,j))
      for(let i=0;i<ni;i++)for(let j=0;j<nj;j++){const n=base+i*(nj+1)+j;index.push(n,n+1,n+nj+2,n,n+nj+2,n+nj+1)}
    }
    const X=(i:number)=>centre.x-halfX+2*halfX*i/nx,Z=(j:number)=>-halfZ+2*halfZ*j/nz
    grid((i,j)=>[X(i),top(X(i),Z(j)),Z(j)],nx,nz)
    grid((i,j)=>[X(i),foot(X(i)),Z(nz-j)],nx,nz)
    for(const side of [0,nz])grid((i,k)=>{const x=X(i),z=Z(side);return [x,k?foot(x):top(x,z),z]},nx,1)
    for(const side of [0,nx])grid((j,k)=>{const x=X(side),z=Z(j);return [x,k?foot(x):top(x,z),z]},nz,1)
    const g=new BufferGeometry();g.setAttribute('position',new Float32BufferAttribute(position,3));g.setIndex(index)
    const flat=g.toNonIndexed();flat.computeVertexNormals()
    flat.setAttribute('uv',new Float32BufferAttribute(new Float32Array(flat.attributes.position.count*2),2))
    projectSurface(flat,3.5);piece(flat,concrete)
    band(u,bore,seat,.27,Math.PI*2/3,Math.PI*4/3,dark)
  }
  for(const u of [2/7+.07,4/7+.07,6/7-.07])pier(u)
  // Pressure take-off on the shell crown behind the cut, impulse line, transmitter and armoured lead clipped to the pipe.
  const tapU=.72,tapA=.42,tap=onShell(tapU,tapA,bore)
  const outward=onShell(tapU,tapA,1).sub(onShell(tapU,tapA,0)).normalize()
  const bossAt=tap.clone().addScaledVector(outward,.05)
  piece(new CylinderGeometry(.06,.07,.12,16),brass,bossAt.x,bossAt.y,bossAt.z).quaternion.setFromUnitVectors(up,outward)
  const head=new Vector3(tap.x,tap.y+.62,tap.z),bossTop=tap.clone().addScaledVector(outward,.1)
  conduit([[bossTop.x,bossTop.y,bossTop.z],[tap.x,tap.y+.3,tap.z],[head.x,head.y-.17,head.z]],.035,pale)
  for(const y of [tap.y+.24,tap.y+.32])piece(new CylinderGeometry(.062,.062,.05,6),brass,tap.x,y,tap.z)
  const housing=piece(new CylinderGeometry(.15,.16,.22,30),steel,head.x,head.y,head.z)
  housing.rotation.x=Math.PI/2
  const lid=piece(new CylinderGeometry(.13,.13,.035,30),dark,head.x,head.y,head.z+.125)
  lid.rotation.x=Math.PI/2
  box(pale,head.x,head.y,head.z+.146,.113,.052,.012)
  const leadAt=(u:number)=>onShell(u,tapA,.9).toArray() as XYZ
  conduit([[head.x+.14,head.y-.06,head.z],[head.x+.24,head.y-.3,head.z],leadAt(tapU+.05),leadAt(.8),leadAt(.87),leadAt(.93)],.021,dark)
  for(const u of [.8,.9]){
    const clip=onShell(u,tapA,.82),toward=onShell(u,tapA,1).sub(onShell(u,tapA,0)).normalize()
    beam(clip.clone().addScaledVector(toward,-.09).toArray() as XYZ,clip.clone().addScaledVector(toward,.1).toArray() as XYZ,.05,.05,dark)
  }
  const junction=onShell(.945,tapA,.86),facing=onShell(.945,tapA,1).sub(onShell(.945,tapA,0)).normalize()
  const jbox=box(steel,junction.x,junction.y,junction.z,.24,.24,.18);jbox.quaternion.setFromUnitVectors(up,facing)
  // Cut turbine hall: rear gallery, high clerestory, crane runway, and accessible bearing deck.
  // The superstructure stands .6 behind the substructure face so the generator frame and its feet clear it.
  box(concrete,.15,-.37,-2.37,8.55,6.12,1.16)
  for(const x of [-4,-1.9,.25,2.4,4.35]){
    box(concrete,x,2.85,-2.73,.22,11.4,.35)
    box(steel,x,6.83,-2.7,.095,2.16,.45)
  }
  const glass=standard('#608a9b',.34,.26)
  for(let i=0;i<8;i++){
    box(glass,-3.47+1.02*i,6.59,-2.77,.92,1.3,.12)
    box(pale,-3.47+1.02*i,6.61,-2.68,.92,.04,.06)
    box(dark,-3.98+1.02*i,6.59,-2.77,.1,1.3,.16)
  }
  box(dark,4.18,6.59,-2.77,.1,1.3,.16)
  box(concrete,.15,5.79,-2.78,8.7,.3,.48)
  box(concrete,.15,7.42,-2.78,8.7,.36,.51)
  box(steel,.15,8.46,-2.72,9.05,.25,.52)
  box(steel,.14,4.73,-2.9,8.45,1.83,.17)
  for(let i=0;i<28;i++)box(dark,-3.97+i*.304,4.73,-2.795,.032,1.79,.062)
  for(const z of [-3.41,-1.76]){
    box(rail,.15,7.90,z,8.65,.26,.09)
    for(const y of [7.73,8.08])box(rail,.15,y,z,8.72,.069,.30)
  }
  for(const x of [-3.95,-1.91,.23,2.38,4.23]){
    box(steel,x,8.43,-2.53,.11,.15,2.08)
    beam([x,8.38,-3.42],[x,7.47,-2.78],.08,.09,dark)
  }
  box(brass,-2.42,8.08,-2.57,.94,.24,2.16)
  const drum=piece(new CylinderGeometry(.19,.19,.79,32),dark,-2.42,7.89,-2.53)
  drum.rotation.x=Math.PI/2
  for(const z of [-2.77,-2.28])box(steel,-2.43,7.13,z,.029,1.43,.029)
  box(brass,-2.43,6.37,-2.52,.21,.21,.62)
  conduit([[-2.43,6.32,-2.52],[-2.43,6.12,-2.54],[-2.37,6.01,-2.53],[-2.22,6.04,-2.53],[-2.19,6.15,-2.53]],.041,dark)
  box(concrete,.16,3.13,-2.2,8.8,.22,1.5);handrail(-4.05,4.37,3.25,-1.49)
  for(const x of [-3.6,3.85])box(concrete,x,-.03,-1.7,.34,6.3,.36)
  for(let y=-2.25;y<3;y+=1.2)box(dark,.1,y,-1.781,8.4,.016,.022)
  for(const x of [-2.8,-.7,1.4,3.5])box(dark,x,-.28,-1.778,.017,5.9,.021)
  for(const x of [2.62,3.04])box(steel,x,1.02,-1.5,.06,4.23,.08)
  for(let i=0;i<13;i++)box(pale,2.83,-1.03+i*.33,-1.49,.45,.045,.065)
  for(const y of [.24,.49])beam([-3.55,y,-1.47],[-1.17,y,-1.47],.095,.095,steel)
  box(dark,-1.25,.63,-1.48,.36,.64,.36)
  const valve=piece(new TorusGeometry(.19,.032,8,22),brass,-1.25,.7,-1.22)
  for(const a of [0,Math.PI/3,-Math.PI/3])box(brass,valve.position.x,valve.position.y,-1.22,.36,.027,.032).rotation.z=a
  for(const x of [-3,-.9,1.2,3.32])box(pale,x,5.61,-2.5,.49,.065,.2)
  // The three spill bays bypass the runner and discharge into the same downstream pool.
  const crest=[[-16.25,4.9],[-16.25,8.41],[-13.85,8.45],[-12.78,8.06],[-10.20,5.45],[-5.60,.9],[-3.8,-.69],[-1.7,-1.17],[4.5,-1.29],[6.8,-1.75],[6.8,-3.18],[-3.5,-3.18],[-14.4,4.9]]
  section(crest,-6.65,-3.14,concrete)
  for(let j=0;j<4;j++){
    const z=-6.6+j*1.14
    box(concrete,-14.65,8.52,z,2.55,2.32,.17)
  }
  for(let j=0;j<3;j++)box(steel,-14.48,8.72,-6.03+j*1.14,.12,.56,.98)
  box(concrete,-14.96,9.71,-4.89,1.05,.21,3.82)
  // The submerged elbow emerges between splayed wing walls into an armoured tailrace.
  box(concrete,4.78,-1.23,0,.45,.29,3.8)
  box(concrete,4.78,-2.14,-1.76,.45,1.91,.28)
  box(concrete,4.78,-2.76,1.76,.45,.73,.28)
  const farWing=box(concrete,6.12,-2.02,-2.25,2.92,1.75,.25)
  farWing.rotation.y=.33
  const nearWing=box(concrete,5.77,-2.82,1.79,2.3,.51,.19)
  nearWing.rotation.y=-.13
  const draftPath=unit.draft,draftPoint=new Vector3()
  for(const u of [.66,.8,.93]){
    draftPath.getPointAt(u,draftPoint)
    const flare=u*u*(3-2*u),underside=draftPoint.y-(1.16-.31*flare)-.05,floor=rockTop(draftPoint.x)-.2
    box(concrete,draftPoint.x,(underside+floor)/2,0,.5,underside-floor,1.6+.6*flare)
  }
  const stone=new DodecahedronGeometry(1,0)
  projectSurface(stone,1.65)
  const riprap=new InstancedMesh(stone,rock,68)
  let seed=283
  const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
  for(let i=0;i<riprap.count;i++){
    const near=i%4===0, x=(near?7.3:5)+random()*(near?5.3:7.5)
    pose.position.set(x,-3.02+random()*.22,near?1.23+random()*.43:-6.4+random()*.91)
    pose.rotation.set(random(),random()*5,random())
    pose.scale.set(.18+random()*.48,.12+random()*.35,.14+random()*.36)
    pose.updateMatrix();riprap.setMatrixAt(i,pose.matrix)
  }
  root.add(riprap)
  instanceCivilMeshes(root)
  const reservoir=buildBasin(root,false,repaint),tailrace=buildBasin(root,true,repaint)
  const primary=current(routes.main,.43,false)
  root.add(primary.mesh)
  // A thin inspection trace remains legible where a rack bar, flange or runner blade crosses the cut.
  const trace=current(routes.main,.06,false)
  trace.material.depthTest=false
  trace.mesh.renderOrder=5
  root.add(trace.mesh)
  const arrows=new InstancedMesh(new ConeGeometry(.14,.47,10),new MeshStandardMaterial({
    color:'#c7fff2',emissive:'#56cfc0',emissiveIntensity:.65,roughness:.45,
  }),15)
  arrows.frustumCulled=false
  root.add(arrows)
  const routeLength=routes.main.getLength(),arrow=new Object3D(),tangent=new Vector3()
  // Each lane shares a spill ribbon and phase. Width and velocity follow bypass discharge alone.
  const bypass=current(routes.bypass,.21,true)
  const lanes=new Group();root.add(lanes)
  for(const z of [-1.12,0,1.12]){
    const mesh=bypass.mesh.clone();mesh.position.z=z;lanes.add(mesh)
  }
  function update(state:WaterwayPose,design:number,traces:boolean,cutFace:boolean){
    const h=state.head===null?null:8.48+clamp((state.head-reference.headwater)*.39,-2.4,2.7)
    const t=state.tail===null?null:-1.08+clamp((state.tail-reference.tailwater)*.44,-.4,3.4)
    reservoir(h,state,design);tailrace(t,state,design);updateScreen(state.rackLoss,h)
    primary.mesh.visible=traces && state.flow!==null && state.flow>0
    trace.mesh.visible=primary.mesh.visible && cutFace
    arrows.visible=primary.mesh.visible
    primary.material.uniforms.phase.value=trace.material.uniforms.phase.value=state.turbineTravel*2.1
    if(arrows.visible){
      const travel=state.turbineTravel*2.1/(.72*routeLength)
      for(let i=0;i<arrows.count;i++){
        const u=(i/arrows.count+travel)%1
        routes.main.getPointAt(u,arrow.position);routes.main.getTangentAt(u,tangent)
        arrow.quaternion.setFromUnitVectors(up,tangent)
        arrow.scale.setScalar(Math.min(1,u*30,(1-u)*25))
        arrow.updateMatrix();arrows.setMatrixAt(i,arrow.matrix)
      }
      arrows.instanceMatrix.needsUpdate=true
    }
    lanes.visible=traces && state.spill!==null && state.spill>0
    bypass.material.uniforms.phase.value=state.spillTravel*2.1
    bypass.material.uniforms.headSurface.value=h??-1000
    bypass.material.uniforms.tailSurface.value=t??-1000
    bypass.material.uniforms.widthScale.value=clamp(Math.sqrt((state.spill??0)/design),.22,1.5)
    unit.update(state.turbineTravel,state.gate,state.flow,false)
  }
  return {root,update}
}
