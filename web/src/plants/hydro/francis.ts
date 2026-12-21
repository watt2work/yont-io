import {
  BoxGeometry, BufferGeometry, CatmullRomCurve3, Color, CylinderGeometry, DoubleSide, ExtrudeGeometry, Float32BufferAttribute,
  Group, InstancedMesh, LatheGeometry, Mesh, MeshStandardMaterial, Object3D, Shape, ShapeGeometry, TorusGeometry, TubeGeometry, Vector2, Vector3,
  type Material,
} from 'three'
import type { Channel } from './model'
import { buildDistributor } from './distributor'
import { buildDraftTube } from './draftTube'
import { buildUnitWater } from './unitWater'
import { buildUnitFittings, fittingPaints, hex, joined, jointLength, plate, roundedRect, valveHalf } from './unitFittings'
import { projectSurface } from './surfaceProjection'
import { PAINT_LIFT, paintMaps } from './civilMaterials'
import { machineParts, type MachinePart } from './parts'
import type { ComponentId } from './components'

type Triple = [number,number,number]
type Inspection = Record<MachinePart,{target:Triple; camera:Triple; spread:Triple; channel:Channel}>
// Compact unit (SantralPilot twin, waterway course): camera targets, offsets and exploded spreads.
export const inspectionPoints: Inspection = {
  penstock: {target:[-4.1,1.2,0],camera:[2.2,2.3,7],spread:[-1.15,0,0],channel:'penstock_pressure'},
  distributor: {target:[0,1.35,0],camera:[2.6,5.1,5.2],spread:[0,.55,0],channel:'guide_vane_position'},
  runner: {target:[0,1,0],camera:[2.3,1.7,4.8],spread:[0,-.94,0],channel:'turbine_flow'},
  bearing: {target:[0,3.82,0],camera:[2.1,1.45,3.9],spread:[0,1.4,0],channel:'bearing_temperature'},
  generator: {target:[0,5.52,0],camera:[3.5,2.3,6.8],spread:[0,2.5,0],channel:'active_power'},
  draft: {target:[1.8,-1.62,0],camera:[3,2.7,6.6],spread:[0,-1.65,0],channel:'tailwater_level'},
}
// The plant unit (francisUnit with a foundation) at its real proportions: the inlet pipe and valve stand in
// front of the unit (z ≈ 3.4), the generator is 1.3 times wider. The inlet pipe rises with the casing (.55) when
// exploded, so it stays in line with it.
export const plantInspectionPoints: Inspection = {
  penstock: {target:[-4.1,1.5,3.4],camera:[3.6,3.3,9.8],spread:[-1.6,.55,0],channel:'penstock_pressure'},
  distributor: {target:[.3,1.6,.3],camera:[4.2,6.8,8.4],spread:[0,.55,0],channel:'guide_vane_position'},
  runner: {target:[0,1,0],camera:[2.7,1.9,5.5],spread:[0,-.94,0],channel:'turbine_flow'},
  bearing: {target:[0,3.82,0],camera:[2.3,1.6,4.3],spread:[0,1.4,0],channel:'bearing_temperature'},
  generator: {target:[0,5.52,0],camera:[4.6,2.9,8.9],spread:[0,2.5,0],channel:'active_power'},
  draft: {target:[1.8,-1.62,0],camera:[3.4,2.9,7.4],spread:[0,-1.65,0],channel:'tailwater_level'},
}

export const machineTags: Partial<Record<Channel, [number,number,number]>> = {
  active_power: [1,5.95,.65], bearing_temperature: [.62,3.8,.25], guide_vane_position: [.7,1.4,1.35],
  turbine_flow: [-5.3,1.25,0], penstock_pressure: [-3.45,1.85,0], tailwater_level: [4.4,-2.1,.1],
}
export const plantMachineTags: Partial<Record<Channel, [number,number,number]>> = {
  active_power: [1.3,5.95,.95], bearing_temperature: [.62,3.8,.25], guide_vane_position: [.7,1.4,1.35],
  turbine_flow: [-5.7,1.31,3.4], penstock_pressure: [-2.4,2.71,3.4], tailwater_level: [4.4,-2.1,.1],
}
const tau = 2*Math.PI

/*
 * Spiral casing of the plant unit (≈36 MW, Q ≈ 45 m³/s, H ≈ 90 m): circular sections welded to the outer corners
 * of the stay ring (r 2.06, y 1.31 ± .39). The section area falls linearly with the flow still to be delivered
 * over a 345° wrap, from the Ø2.8 m inlet (≈7.3 m/s) to the nose. The inlet is tangent to the casing and fed
 * along +x by a straight pipe at z = offset; the water swirls the way the runner turns (φ falling, x = r cos φ,
 * z = r sin φ). The front quadrant (φ 0–90°) is sawn away, and with it the start of the casing.
 */
const stay=2.06, half=.39, axisY=1.31, inletR=1.4, noseR=.42, wrap=tau*345/360
const section=(t:number)=>Math.sqrt(noseR**2+(inletR**2-noseR**2)*(1-t))
const centre=(t:number)=>stay+Math.sqrt(section(t)**2-half**2)
export const plantSpiral = {
  stay, half, y: axisY, inlet: inletR, wrap, section, centre, offset: centre(0), pipeFrom: -6.4,
  /** Casing position (0 inlet, 1 nose) to angle φ. */
  angle: (t:number)=>Math.PI/2-wrap*t,
  /** Half-angle of the section arc between the two weld points. */
  lip: (t:number)=>Math.atan2(half,stay-centre(t)),
  /** Casing position of the cut at φ 0. */
  cut: (Math.PI/2)/wrap,
  /** Push a point out of the inlet pipe's bore (radius) where the casing tail merges into the pipe. */
  clear(v:Vector3, radius:number){
    if(v.x>=0)return v
    const dy=v.y-axisY, dz=v.z-centre(0), d=Math.hypot(dy,dz)
    if(d<radius && d>1e-6){v.y=axisY+dy*radius/d;v.z=centre(0)+dz*radius/d}
    return v
  },
}
export type SpiralLaw = typeof plantSpiral

function runnerBlade() {
  const positions: number[] = [], index: number[] = []
  const along = 22, spans = 9, stride = spans + 1, faceSize = (along + 1) * stride
  // The high-radius edge accepts radial flow. The section twists down into the axial outlet.
  for (const side of [-1,1]) for (let i=0;i<=along;i++) for (let j=0;j<=spans;j++) {
    const u=i/along, v=j/spans, mid=Math.sin(Math.PI*u)
    const crownRadius=1.18-.88*u+.11*mid, bandRadius=1.37-.34*u+.045*mid
    const radius=crownRadius+(bandRadius-crownRadius)*v
    const crownY=.53-.87*u-.12*u*u, bandY=.12-.73*u
    const y=crownY+(bandY-crownY)*v
    const thickness=.008+.041*Math.sqrt(mid)*(1-.42*u)
    const angle=.26*v+(1.09-.31*v)*u+.13*mid*(1-v)+side*thickness/radius
    positions.push(radius*Math.cos(angle),y,radius*Math.sin(angle))
  }
  function quad(a:number,b:number,c:number,d:number){index.push(a,b,c,a,c,d)}
  for(let i=0;i<along;i++)for(let j=0;j<spans;j++){
    const n=i*stride+j
    quad(n,n+stride,n+stride+1,n+1)
    quad(faceSize+n+1,faceSize+n+stride+1,faceSize+n+stride,faceSize+n)
  }
  for(let i=0;i<along;i++){
    const a=i*stride,b=a+spans
    quad(a,a+faceSize,a+stride+faceSize,a+stride)
    quad(b+stride,b+stride+faceSize,b+faceSize,b)
  }
  for(let j=0;j<spans;j++){
    const a=j,b=along*stride+j
    quad(a+1,a+1+faceSize,a+faceSize,a)
    quad(b,b+faceSize,b+1+faceSize,b+1)
  }
  const blade = new BufferGeometry()
  blade.setAttribute('position',new Float32BufferAttribute(positions,3));blade.setIndex(index);blade.computeVertexNormals()
  return blade
}

function spiralCasing() {
  const coords: number[] = [], index: number[] = []
  for (let i=0;i<=72;i++) for (let j=0;j<=14;j++) {
    const t=i/72, phi=-Math.PI + tau*.88*t, centre=1.93-.27*t, section=.68-.45*t
    // The section opens onto the stay ring (r 1.80), outside the guide vane tips.
    const lip=Math.min(Math.PI*.92,Math.acos(Math.min(1,Math.max(-1,(1.8-centre)/section))))
    const cross=-Math.PI*.5 + (lip+Math.PI*.5)*j/14
    const r=centre + section*Math.cos(cross)
    coords.push(r*Math.cos(phi),1.2+(.68-.45*t)*Math.sin(cross),r*Math.sin(phi))
    if(i<72 && j<14 && !(Math.sin(phi)>.47 && Math.cos(phi)>-.8)){const n=i*15+j;index.push(n,n+1,n+15,n+1,n+16,n+15)}
  }
  const shell=new BufferGeometry()
  shell.setAttribute('position',new Float32BufferAttribute(coords,3));shell.setIndex(index);shell.computeVertexNormals()
  return shell
}

// Plant casing: from the cut at φ 0 (or, whole, from the inlet) round the back to the nose, its tail laid onto the inlet pipe it merges into.
function plantCasing(law:SpiralLaw, whole=false) {
  const coords: number[] = [], index: number[] = [], rows=whole?140:120, columns=28, v=new Vector3(), from=whole?0:law.cut
  for (let i=0;i<=rows;i++) {
    const t=from+(1-from)*i/rows, phi=law.angle(t), rho=law.section(t), c=law.centre(t), lip=law.lip(t)
    for (let j=0;j<=columns;j++) {
      const cross=-lip+2*lip*j/columns, r=c+rho*Math.cos(cross)
      law.clear(v.set(r*Math.cos(phi),law.y+rho*Math.sin(cross),r*Math.sin(phi)),law.inlet+.004)
      coords.push(v.x,v.y,v.z)
      if(i<rows && j<columns){const n=i*(columns+1)+j;index.push(n,n+1,n+columns+1,n+1,n+columns+2,n+columns+1)}
    }
  }
  const shell=new BufferGeometry()
  shell.setAttribute('position',new Float32BufferAttribute(coords,3));shell.setIndex(index);shell.computeVertexNormals()
  return shell
}
/** Section arc (r, y) of the plant casing at t, from the lower weld point round the outside to the upper one. */
function casingArc(law:SpiralLaw, t:number, steps=40):[number,number][] {
  const rho=law.section(t), c=law.centre(t), lip=law.lip(t)
  return Array.from({length:steps+1},(_,j)=>{const cross=-lip+2*lip*j/steps;return [c+rho*Math.cos(cross),law.y+rho*Math.sin(cross)]})
}

/**
 * The Francis unit. Without options it is the compact teaching model (SantralPilot twin, waterway course).
 * With a foundation it is the plant unit at real proportions in its concrete: Ø2.8 m spiral inlet with the main
 * inlet valve, operating gear above the casing in the turbine pit, a 24-pole generator with a Ø4.2 m bore on the
 * generator floor. `closed` draws the whole machine (casing, inlet pipe, covers, bearing, generator, deck, draft tube)
 * uncut, as it stands in the machine hall; only the concrete stays cut back, unless `encased` also closes the concrete
 * barrel and generator floor all round (the unit shown alone; the hall lays its own floor round the unit).
 */
export function francisUnit(options: { foundation?: Material; closed?: boolean; encased?: boolean; repaint?: () => void } = {}) {
  const plant=!!options.foundation, closed=plant && !!options.closed
  const body = new Group()
  const groups = {} as Record<MachinePart,Group>
  for (const id of machineParts) {
    const group = new Group()
    group.userData.part = id
    groups[id] = group
    body.add(group)
  }
  const shaftRotor=new Group(), electricRotor=new Group()
  groups.bearing.add(shaftRotor)
  groups.generator.add(electricRotor)
  const metals = new Map<string,MeshStandardMaterial>(), painted_ = new Set<Material>()
  // Every mesh carries the named component it belongs to (components.ts) in userData.component, so a tour can
  // pick, describe, isolate and explode real parts; `component` sets it for the pieces that follow.
  let current: ComponentId|undefined
  const component=(id:ComponentId)=>{current=id}
  function metal(color:string, translucency=1) {
    const key=color+translucency
    if(!metals.has(key)){
      const machined=color==='#bfcacb', painted=['#5b6d79','#5f6f6c','#4f606b','#4a5862','#7a2a22','#6b7c84','#596663','#76817f','#4f7a5a','#5e4330','#6e4b34',...fittingPaints].includes(color)
      const finish=new MeshStandardMaterial({color:new Color(color),metalness:machined?.93:painted?.27:.68,
        roughness:machined?.28:painted?.54:.39,side:DoubleSide,transparent:translucency<1,opacity:translucency,
        depthWrite:translucency===1})
      if(machined){
        finish.onBeforeCompile=s=>{
          s.vertexShader='varying vec3 machiningPoint;\n'+s.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nmachiningPoint=position;')
          s.fragmentShader='varying vec3 machiningPoint;\n'+s.fragmentShader.replace('#include <roughnessmap_fragment>',`#include <roughnessmap_fragment>
            float bands=machiningPoint.y*680.;
            float fine=sin(bands)*(1.-smoothstep(.3,3.0,fwidth(bands)));
            roughnessFactor+=fine*.037+.023*sin(machiningPoint.y*9.7);`)
        }
        finish.customProgramCacheKey=()=>'machined'
      } else {
        // Paint and cast surfaces: low-frequency mottling and orange-peel roughness in object space.
        finish.onBeforeCompile=s=>{
          s.vertexShader='varying vec3 paintPoint;\n'+s.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\npaintPoint=position;')
          s.fragmentShader=`varying vec3 paintPoint;
            float paintHash(vec3 p){return fract(sin(dot(p,vec3(127.1,311.7,74.7)))*43758.5453);}
            float paintNoise(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
              return mix(mix(mix(paintHash(i),paintHash(i+vec3(1,0,0)),f.x),mix(paintHash(i+vec3(0,1,0)),paintHash(i+vec3(1,1,0)),f.x),f.y),
                mix(mix(paintHash(i+vec3(0,0,1)),paintHash(i+vec3(1,0,1)),f.x),mix(paintHash(i+vec3(0,1,1)),paintHash(i+vec3(1,1,1)),f.x),f.y),f.z);}
            ${s.fragmentShader}`.replace('#include <color_fragment>',`#include <color_fragment>
            float mottle=paintNoise(paintPoint*2.1)*.6+paintNoise(paintPoint*8.3)*.4;
            diffuseColor.rgb*=.92+.13*mottle;`).replace('#include <roughnessmap_fragment>',`#include <roughnessmap_fragment>
            roughnessFactor=clamp(roughnessFactor+(paintNoise(paintPoint*23.)-.5)*.14+(mottle-.5)*.1,.06,1.);`)
        }
        finish.customProgramCacheKey=()=>'paint'
      }
      if(plant && painted){ // plant proportions: the shared paint layer (texture) under the procedural mottling
        Object.assign(finish,paintMaps(options.repaint));finish.color.multiplyScalar(PAINT_LIFT);finish.normalScale.setScalar(.5)
        finish.roughness=1.5;painted_.add(finish)
      }
      metals.set(key,finish)
    }
    return metals.get(key)!
  }
  function piece(geometry:BufferGeometry,color:string,x:number,y:number,z:number,parent:Group,opacity=1) {
    const mesh=new Mesh(geometry,metal(color,opacity))
    if(current)mesh.userData.component=current
    mesh.position.set(x,y,z);parent.add(mesh);return mesh
  }
  function cylinder(rt:number,rb:number,h:number,c:string,y:number,parent:Group) {
    return piece(new CylinderGeometry(rt,rb,h,64),c,0,y,0,parent)
  }
  function ring(radius:number,thickness:number,color:string,y:number,parent:Group) {
    const part=piece(new TorusGeometry(radius,thickness,10,88),color,0,y,0,parent)
    part.rotation.x=Math.PI/2;return part
  }
  function array(parent:Group,geometry:BufferGeometry,color:string,count:number,place:(pose:Object3D,i:number)=>void) {
    const pieces=new InstancedMesh(geometry,metal(color),count), pose=new Object3D()
    if(current)pieces.userData.component=current
    for(let i=0;i<count;i++){place(pose,i);pose.updateMatrix();pieces.setMatrixAt(i,pose.matrix)}
    parent.add(pieces);return pieces
  }
  const blue='#5b6d79', iron='#76817f', steel='#bfcacb', copper='#a8693f', dark='#394d57'
  const enamel0=()=>'#4f606b'
  const law=plantSpiral, valveAt=-4.3, pitFloor=2.62
  const pipeOpen=closed?0:Math.PI/2, pipeArc=closed?tau:Math.PI*1.45
  component('spiral-casing')
  if(plant){
    // Casing, its sawn edge, and the Ø2.8 m inlet pipe with the main inlet valve's flanges.
    piece(plantCasing(law,closed),'#5f6f6c',0,0,0,groups.distributor).userData.sheet=true // one plate, no wall: lit inside when cut (twin/inspect.ts)
    if(!closed){
      const edge=new CatmullRomCurve3(casingArc(law,law.cut).map(([r,y])=>new Vector3(r,y,0)))
      piece(new TubeGeometry(edge,48,.03,8,false),'#5f6f6c',0,0,0,groups.distributor)
    }
    component('inlet-pipe')
    const length=-law.pipeFrom
    const intake=piece(new CylinderGeometry(law.inlet,law.inlet,length,96,1,true,pipeOpen,pipeArc),'#5f6f6c',law.pipeFrom+length/2,law.y,law.offset,groups.penstock)
    intake.rotation.z=Math.PI/2; intake.userData.sheet=true
    const R=law.inlet
    const flangeBand=new LatheGeometry([[R,-.07],[R+.38,-.07],[R+.38,.07],[R,.07],[R,-.07]].map(([r,y])=>new Vector2(r,y)),64,pipeOpen,pipeArc)
    const flangeX=[law.pipeFrom+.07,valveAt-valveHalf-.07,valveAt+valveHalf+jointLength+.07]
    for(const x of flangeX) piece(flangeBand,steel,x,law.y,law.offset,groups.penstock).rotation.z=Math.PI/2
    array(groups.penstock,new CylinderGeometry(.045,.045,.22,6),dark,flangeX.length*24,(p,i)=>{
      const a=pipeOpen+pipeArc*((i%24)+.5)/24
      p.position.set(flangeX[Math.floor(i/24)],law.y+(R+.3)*Math.sin(a),law.offset+(R+.3)*Math.cos(a));p.rotation.set(0,0,Math.PI/2)
    })
  } else {
    piece(spiralCasing(),'#5f6f6c',0,0,0,groups.distributor).userData.sheet=true
    component('inlet-pipe')
    const intake=piece(new CylinderGeometry(.7,.7,4.65,48,1,true,Math.PI/2,Math.PI*1.45),iron,-4.1,1.2,0,groups.penstock)
    intake.rotation.z=Math.PI/2; intake.userData.sheet=true
    const flangeBand=new LatheGeometry([[.70,-.055],[.84,-.055],[.84,.055],[.70,.055],[.70,-.055]].map(([r,y])=>new Vector2(r,y)),40,pipeOpen,pipeArc)
    const flangeX=[-6.38,-5.2,-3.55,-2.05]
    for(const x of flangeX) piece(flangeBand,steel,x,1.2,0,groups.penstock).rotation.z=Math.PI/2
    array(groups.penstock,new CylinderGeometry(.03,.03,.17,6),dark,flangeX.length*12,(p,i)=>{
      const a=pipeOpen+pipeArc*((i%12)+.5)/12
      p.position.set(flangeX[Math.floor(i/12)],1.2+.775*Math.sin(a),.775*Math.cos(a));p.rotation.set(0,0,Math.PI/2)
    })
  }
  component('runner')
  const runner = new Group();runner.position.y=1;groups.runner.add(runner)
  array(runner,runnerBlade(),steel,13,(p,i)=>p.rotation.set(0,tau*i/13,0))
  function turned(points:[number,number][],color:string,parent:Group){
    return piece(new LatheGeometry(points.map(([r,y])=>new Vector2(r,y)),96),color,0,0,0,parent)
  }
  turned([[0,-.52],[.23,-.49],[.36,-.35],[.54,-.08],[.82,.27],[1.18,.50],[1.18,.55],[.7,.54],[.39,.45],[.27,.54],[0,.55]],steel,runner)
  turned([[1.31,.07],[1.37,.08],[1.39,.15],[1.37,.19],[1.32,.18],[1.31,.07]],iron,runner)
  turned([[1.01,-.60],[1.045,-.62],[1.10,-.57],[1.13,-.49],[1.08,-.48],[1.01,-.60]],steel,runner)
  array(runner,new CylinderGeometry(.04,.045,.055,6),dark,13,(p,i)=>{
    const a=tau*i/13;p.position.set(1.1*Math.sin(a),.56,1.1*Math.cos(a));p.rotation.set(0,a,0)
  })
  if(plant){
    // Balancing weight welded on the band's upper lip: an arc of plate with two locating studs.
    const weight=new Shape();weight.absarc(0,0,1.375,-.062,.062,false);weight.absarc(0,0,1.27,.062,-.062,true);weight.closePath()
    piece(new ExtrudeGeometry(weight,{depth:.036,bevelEnabled:true,bevelSize:.005,bevelThickness:.005,bevelSegments:1,curveSegments:6})
      .rotateX(-Math.PI/2).translate(0,.19,0),'#c79949',0,0,0,runner)
    piece(joined([-1,1].map(s=>hex(.014,.012).translate(1.32*Math.cos(.03*s),.237,1.32*Math.sin(.03*s)))),steel,0,0,0,runner)
  } else piece(new BoxGeometry(.13,.045,.17),'#c79949',1.32,.19,0,runner)
  // In the plant the operating gear stands in the turbine pit above the casing and is turned to swirl the
  // water the way the runner rotates; the servomotor brackets stand on the pit floor.
  const setGuideOpening=buildDistributor(groups.distributor,metal,plant ? {lift:1,floor:pitFloor,mirror:true,servos:[-1.25,-3.6],closed} : {})
  setGuideOpening(null)
  // One shaft carries the runner, thrust collar and generator rotor up to the upper guide bearing.
  component('main-shaft')
  cylinder(.22,.29,5.79,steel,3.865,shaftRotor)
  const bearing=groups.bearing
  const coverOpen=closed?0:.71, coverArc=closed?tau:tau-1.42, bearingOpen=closed?0:1.55, bearingArc=closed?tau:4.46
  function sector(profile:[number,number][],color:string,parent:Group,start=coverOpen,arc=coverArc){
    return piece(new LatheGeometry(profile.map(([r,y])=>new Vector2(r,y)),88,start,arc),color,0,0,0,parent)
  }
  component('head-cover')
  // Head cover over the runner, bolted to the stay ring; the regulating ring slides on its rim.
  sector([[.30,1.61],[1.98,1.61],[1.98,1.75],[1.93,1.83],[.62,1.83],[.52,1.90],[.30,1.90],[.30,1.61]],blue,groups.distributor)
  array(groups.distributor,new BoxGeometry(.07,.11,.82),blue,10,(p,i)=>{
    const a=coverOpen+coverArc*(i+.5)/10;p.position.set(1.02*Math.sin(a),1.88,1.02*Math.cos(a));p.rotation.set(0,a,0)
  })
  component('shaft-seal')
  // Shaft seal housing with its gland ring.
  sector([[.31,1.90],[.53,1.90],[.53,2.05],[.31,2.05],[.31,1.90]],iron,groups.distributor)
  ring(.44,.047,steel,2.09,groups.distributor)
  component('stay-ring')
  // Stay ring plates and fixed stay columns outside the guide vanes.
  sector([[1.78,1.61],[2.06,1.61],[2.06,1.70],[1.78,1.70],[1.78,1.61]],'#5f6f6c',groups.distributor,0,tau)
  sector([[1.42,.92],[2.06,.92],[2.06,1.03],[1.42,1.03],[1.42,.92]],'#5f6f6c',groups.distributor)
  if(plant){
    // Stay vanes: plates set along the casing's outflow, 26° off the tangent toward the axis.
    // Profiled plates: round nose to the casing, tapering to a thin trailing edge.
    const foil=new Shape();foil.moveTo(0,.17);foil.quadraticCurveTo(.036,.168,.036,.1);foil.quadraticCurveTo(.03,-.06,.006,-.17)
    foil.lineTo(-.006,-.17);foil.quadraticCurveTo(-.03,-.06,-.036,.1);foil.quadraticCurveTo(-.036,.168,0,.17)
    array(groups.distributor,new ExtrudeGeometry(foil,{depth:.58,bevelEnabled:false,curveSegments:6}).rotateX(-Math.PI/2).translate(0,-.29,0),'#5f6f6c',12,(p,i)=>{
      const a=tau*(i+.5)/12;p.position.set(1.92*Math.sin(a),1.32,1.92*Math.cos(a));p.rotation.set(0,a+Math.PI/2+.45,0)
    })
  } else array(groups.distributor,new CylinderGeometry(.055,.055,.58,12),'#5f6f6c',12,(p,i)=>{
    const a=tau*(i+.5)/12;p.position.set(1.92*Math.sin(a),1.32,1.92*Math.cos(a))
  })
  component('discharge-ring')
  // Discharge ring from the bottom ring to the draft tube throat around the runner outlet band.
  sector([[1.42,.92],[1.52,.92],[1.25,.36],[1.16,.36],[1.42,.92]],'#596663',groups.draft)
  component('bearing-bracket')
  // The thrust bearing stands on the head cover through a ribbed support cone.
  sector([[1.20,1.83],[1.31,1.83],[.81,3.40],[.70,3.40],[1.20,1.83]],enamel0(),bearing,bearingOpen,bearingArc)
  // Plant: the ribs sit between the long guide vane stems.
  array(bearing,new BoxGeometry(.05,1.62,.42),'#4f606b',6,(p,i)=>{
    const a=1.55+4.46*(i+.5)/6+(plant?.15:0);p.position.set(1.12*Math.sin(a),2.61,1.12*Math.cos(a));p.rotation.set(-.32,a,0,'YXZ')
  })
  component('oil-bath')
  // Split oil bath and exposed thrust shoes in a representative maintenance section.
  const from=bearingOpen, arc=bearingArc, graphite='#4a5862', enamel=enamel0()
  function splitCasting(profile:[number,number][],color:string) {
    return piece(new LatheGeometry(profile.map(([r,y])=>new Vector2(r,y)),80,from,arc),color,0,0,0,bearing)
  }
  splitCasting([[.37,3.40],[.70,3.36],[.89,3.43],[.96,3.51],[.96,3.58],[.88,3.60],[.88,3.82],
    [.96,3.85],[.96,3.91],[.79,3.91],[.77,3.83],[.76,3.57],[.41,3.51],[.37,3.40]],enamel)
  splitCasting([[.95,3.91],[.96,3.915],[.96,3.936],[.79,3.936],[.79,3.91]],'#302e2b')
  splitCasting([[.79,3.936],[.97,3.936],[.965,4.00],[.83,4.03],[.73,4.13],[.44,4.16],
    [.43,4.12],[.70,4.075],[.79,3.985],[.79,3.936]],graphite)
  component('thrust-bearing')
  for(const y of [3.54,3.585]) ring(.74,.015,steel,y,bearing)
  turned([[.30,3.50],[.74,3.50],[.77,3.55],[.76,3.59],[.30,3.59],[.30,3.50]],graphite,bearing)
  const segment=new Shape(), a=.335, ri=.37, ro=.73
  segment.absarc(0,0,ro,-a,a,false);segment.absarc(0,0,ri,a,-a,true);segment.closePath()
  const shoe=new ExtrudeGeometry(segment,{depth:.092,bevelEnabled:true,bevelSize:.013,bevelThickness:.009,bevelSegments:2,curveSegments:14})
  shoe.rotateX(-Math.PI/2)
  array(bearing,shoe,'#b4a384',8,(p,i)=>{p.position.set(0,3.67,0);p.rotation.set(0,tau*i/8,0)})
  array(bearing,new CylinderGeometry(.095,.13,.077,20),steel,8,(p,i)=>{
    const a=tau*i/8;p.position.set(.55*Math.cos(a),3.63,.55*Math.sin(a));p.rotation.set(0,0,0)
  })
  component('oil-bath')
  // Axial support, inspection flange, studs, washers and oil fittings are sized in unit metres.
  for(const [g,c,y] of [[new CylinderGeometry(.064,.064,.014,20),steel,4.007],
    [new CylinderGeometry(.050,.054,.046,6),'#758086',4.035],[new CylinderGeometry(.026,.026,.024,14),dark,4.070]] as const){
    array(bearing,g,c,14,(p,i)=>{const a=from+.07+(arc-.14)*i/13;p.position.set(.889*Math.sin(a),y,.889*Math.cos(a));p.rotation.set(0,a,0)})
  }
  component('shaft-coupling')
  // Bolted coupling between the turbine and generator shafts, below the thrust bearing.
  for(const y of [2.8,2.9]) piece(new CylinderGeometry(.47,.47,.1,48),steel,0,y,0,shaftRotor)
  array(shaftRotor,new CylinderGeometry(.034,.034,.3,8),dark,12,(p,i)=>{const a=tau*i/12;p.position.set(.39*Math.cos(a),2.85,.39*Math.sin(a))})
  component('turbine-guide-bearing')
  // Turbine guide bearing: oil pot on the seal housing, cut with the cover.
  splitCasting([[.31,2.15],[.6,2.15],[.6,2.5],[.52,2.56],[.31,2.56],[.31,2.15]],'#4f606b')
  ring(.6,.02,steel,2.33,bearing)
  component('thrust-bearing')
  const collar=new LatheGeometry([[.39,3.768],[.72,3.768],[.727,3.816],[.52,3.844],[.40,3.844],[.39,3.768]].map(([r,y])=>new Vector2(r,y)),80,from,arc)
  piece(collar,steel,0,0,0,shaftRotor)
  component('oil-bath')
  const oilLevel=turned([[.36,3.594],[.755,3.594],[.75,3.601],[.36,3.601]],'#755328',bearing)
  oilLevel.material.roughness=.20
  component('thrust-bearing')
  for(const [y,g,c] of [[3.86,new CylinderGeometry(.42,.47,.14,80),steel],
    [3.979,new CylinderGeometry(.379,.45,.076,72),dark],[4.072,new CylinderGeometry(.32,.344,.115,80),steel]] as const)
    piece(g,c,0,y,0,shaftRotor)
  for(const y of [3.887,3.90,4.106])ring(y<4?.429:.32,.006,iron,y,shaftRotor)
  component('bearing-bracket')
  if(plant){ // gusset plates from the support cone up under the oil bath's overhang
    const gusset=new Shape([new Vector2(.912,3.07),new Vector2(.95,3.49),new Vector2(.80,3.40)])
    array(bearing,new ExtrudeGeometry(gusset,{depth:.04,bevelEnabled:false}).rotateY(-Math.PI/2).translate(.02,0,0),graphite,7,(p,i)=>{
      p.rotation.set(0,from+.14+(arc-.28)*i/6,0)
    })
  } else array(bearing,new BoxGeometry(.135,.34,.54),graphite,7,(p,i)=>{
    const a=from+.14+(arc-.28)*i/6;p.position.set(.81*Math.sin(a),3.41,.81*Math.cos(a));p.rotation.set(-.35,a,0,'YXZ')
  })
  component('oil-bath')
  const oil=new CatmullRomCurve3([new Vector3(-.84,3.65,.19),new Vector3(-1.0,3.65,.20),
    new Vector3(-1.20,3.60,.17),new Vector3(-1.24,3.36,.05),new Vector3(-1.10,3.06,-.28),new Vector3(-.88,2.86,-.31)])
  piece(new TubeGeometry(oil,32,.047,12,false),'#747c72',0,0,0,bearing)
  for(const x of [-.94,-1.06]){
    const fitting=piece(new CylinderGeometry(.079,.079,.075,6),'#967740',x,3.65,.197,bearing);fitting.rotation.z=Math.PI/2
  }
  // Generator proportions. Compact: 12 poles in a Ø3.2 m bore. Plant: 40 MVA at 250 rpm and 50 Hz needs 24 salient
  // poles; a Ø4.2 m bore gives a 0.55 m pole pitch over a 1.3 m core, in a frame of 2.9 m radius.
  const G = plant ? {
    open:closed?0:Math.PI*.42, arc:closed?tau:Math.PI*1.38, bore:2.10, core:2.55, frame:2.90,
    coolers:closed?8:6, coolerWidth:1.0, spiderReach:1.1, spider:.85, poles:24,
    body:[.26,1.30,.32,1.85], coil:[.36,1.40,.24,1.85], shoe:[.44,1.30,.07,2.035], rim:1.70, plates:[1.25,1.70,4.855,6.245],
    bars:[closed?88:60,.07,.17,2.195], ribs:[closed?24:16,.29,2.695], feet:[closed?12:8,2.725], arms:[closed?8:6,2.2,1.8],
    turns:[closed?88:60,2.28], phase:2.30, bolts:[closed?52:36,2.725],
  } : {
    open:Math.PI*.42, arc:Math.PI*1.38, bore:1.60, core:2.12, frame:2.42,
    coolers:6, coolerWidth:.9, spiderReach:1.0, spider:.72, poles:12,
    body:[.34,1.2,.12,1.27], coil:[.46,1.06,.08,1.25], shoe:[.5,1.24,.04,1.35], rim:1.21, plates:[1.0,1.33,4.93,6.17],
    bars:[34,.12,.30,1.71], ribs:[16,.24,2.24], feet:[8,2.27], arms:[6,1.72,1.56],
    turns:[34,1.73], phase:1.76, bolts:[25,2.27],
  }
  const genOpen=G.open, genArc=G.arc, around=(i:number,n:number)=>genOpen+genArc*(i+.5)/n
  // The missing front quadrant exposes the stator windings, laminated rotor and common shaft.
  // Stator frame: a closed C-section barrel whose flanges clamp the core, louvred air outlets on the outside.
  const web=G.frame-.06
  const frame=new LatheGeometry([[G.core,4.57],[G.frame,4.57],[G.frame,6.62],[G.core,6.62],[G.core,6.56],[web,6.56],[web,4.63],[G.core,4.63],[G.core,4.57]]
    .map(([r,y])=>new Vector2(r,y)),plant?120:88,genOpen,genArc)
  component('stator-frame')
  piece(frame,'#6b7c84',0,0,0,groups.generator)
  component('air-coolers')
  // Closed-circuit air cooling: air-water coolers on the frame, each fed and drained through the floor.
  const coolers=G.coolers, coolerR=G.frame+.18, grilleR=G.frame+.373, pipeR=G.frame+.24
  array(groups.generator,new BoxGeometry(G.coolerWidth,1.4,.36),'#6b7c84',coolers,(p,i)=>{
    const a=around(i,coolers);p.position.set(coolerR*Math.sin(a),5.6,coolerR*Math.cos(a));p.rotation.set(0,a,0)
  })
  array(groups.generator,new BoxGeometry(G.coolerWidth-.12,1.2,.03),'#2b3a40',coolers,(p,i)=>{ // finned core behind its grille
    const a=around(i,coolers);p.position.set(grilleR*Math.sin(a),5.6,grilleR*Math.cos(a));p.rotation.set(0,a,0)
  })
  if(plant){
    array(groups.generator,new BoxGeometry(G.coolerWidth-.16,.04,.035),'#6b7c84',coolers*9,(p,i)=>{ // grille slats over the core
      const a=around(Math.floor(i/9),coolers),r=grilleR+.03;p.position.set(r*Math.sin(a),5.08+(i%9)*.13,r*Math.cos(a));p.rotation.set(-.5,a,0,'YXZ')
    })
    // Water boxes across the top and bottom of each cooler (inlet and outlet below, return above) with their end
    // flanges, vent and drain plugs; frame bars at the sides, lifting lugs on top and a nameplate on the side.
    const w=G.coolerWidth/2, lug=new Shape();lug.moveTo(-.05,0);lug.lineTo(.05,0);lug.lineTo(.05,.05);lug.absarc(0,.05,.05,0,Math.PI,false);lug.closePath()
    const eye=new Shape();eye.absarc(0,.05,.02,0,tau,true);lug.holes.push(eye)
    const cooler=(g:BufferGeometry,c:string)=>array(groups.generator,g,c,coolers,(p,i)=>{
      const a=around(i,coolers);p.position.set(coolerR*Math.sin(a),5.6,coolerR*Math.cos(a));p.rotation.set(0,a,0)
    })
    cooler(joined([-1,1].flatMap(s=>[new CylinderGeometry(.085,.085,2*w-.06,20).rotateZ(Math.PI/2).translate(0,s*.62,.2),
      ...[-1,1].map(e=>new CylinderGeometry(.1,.1,.025,20).rotateZ(Math.PI/2).translate(e*(w-.0175),s*.62,.2)),
      new CylinderGeometry(.018,.018,.04,8).translate(.3,s*.72,.2),
      new BoxGeometry(.04,1.4,.03).translate(s*(w-.02),0,.195),
      plate(lug,.02,0).translate(s*.3,.7,0)])),'#6b7c84')
    cooler(new BoxGeometry(.004,.12,.2).translate(w+.002,.3,0),'#c9d1d1')
  }
  for(const side of [-1,1]){
    array(groups.generator,new CylinderGeometry(.055,.055,.56,14),'#4f7a5a',coolers,(p,i)=>{
      const a=around(i,coolers)+side*.09*2.66/pipeR
      p.position.set(pipeR*Math.sin(a),4.62,pipeR*Math.cos(a))
    })
    array(groups.generator,new CylinderGeometry(.085,.085,.03,14),steel,coolers,(p,i)=>{ // flange at the cooler header
      const a=around(i,coolers)+side*.09*2.66/pipeR
      p.position.set(pipeR*Math.sin(a),4.885,pipeR*Math.cos(a))
    })
  }
  component('rotor-spider')
  for(const y of [4.91,6.32]){
    // Plant: fabricated I-section arms (two flanges and a web).
    const spiderArm=plant ? joined([new BoxGeometry(.17,.024,G.spiderReach).translate(0,.068,0),new BoxGeometry(.17,.024,G.spiderReach).translate(0,-.068,0),
      new BoxGeometry(.035,.12,G.spiderReach)]) : new BoxGeometry(.17,.16,G.spiderReach)
    array(electricRotor,spiderArm,iron,6,(p,i)=>{
      const a=tau*i/6;p.position.set(G.spider*Math.sin(a),y,G.spider*Math.cos(a));p.rotation.set(0,a,0)
    })
    cylinder(.44,.48,.19,iron,y,electricRotor)
  }
  component('rotor-poles')
  // Salient poles: laminated body, copper field coil and pole shoe facing the air gap.
  if(plant){
    // Field coil wound round the pole body between insulating frames, laminated shoe with chamfered tips; the damper
    // bars stand out of the shoe ends into their end segments, and a strap joins each coil to the next.
    const pole=(g:BufferGeometry,c:string,r:number)=>array(electricRotor,g,c,G.poles,(p,i)=>{
      const a=tau*i/G.poles;p.position.set(r*Math.sin(a),5.55,r*Math.cos(a));p.rotation.set(0,a,0)
    })
    const [bw,bh,bd,br]=G.body, [cw,ch,cd,cr]=G.coil, [sw,sh,,sr]=G.shoe
    pole(new BoxGeometry(bw,bh,bd),steel,br)
    const turn=()=>{const s=roundedRect(cw,ch,.05);s.holes.push(roundedRect(bw,bh+.004,.012));return s}
    const damper=[-.16,-.08,0,.08,.16].map(x=>new CylinderGeometry(.01,.01,sh+.07,8).translate(x,0,sr-cr+.012))
    pole(joined([plate(turn(),cd,.008),...damper,...[-1,1].map(s=>new BoxGeometry(sw-.02,.022,.026).translate(0,s*(sh/2+.035),sr-cr+.012)),
      new BoxGeometry(.15,.03,.05).translate(Math.PI*cr/G.poles,ch/2-.02,0)]),copper,cr)
    pole(joined([-1,1].map(s=>plate(turn(),.012,0).translate(0,0,s*(cd/2+.006)))),'#2d3134',cr)
    const tips=new Shape();tips.moveTo(-sw/2+.02,-.035);tips.lineTo(sw/2-.02,-.035);tips.lineTo(sw/2,-.01);tips.lineTo(sw/2,.012)
    tips.quadraticCurveTo(sw/4,.037,0,.037);tips.quadraticCurveTo(-sw/4,.037,-sw/2,.012);tips.lineTo(-sw/2,-.01);tips.closePath()
    pole(new ExtrudeGeometry(tips,{depth:sh,bevelEnabled:false,curveSegments:8}).rotateX(Math.PI/2).translate(0,sh/2,0),'#d7dcdc',sr)
  } else for(const [[w,h,d,r],c] of [[G.body,steel],[G.coil,copper],[G.shoe,'#d7dcdc']] as const)
    array(electricRotor,new BoxGeometry(w,h,d),c,G.poles,(p,i)=>{
      const a=tau*i/G.poles;p.position.set(r*Math.sin(a),5.55,r*Math.cos(a));p.rotation.set(0,a,0)
    })
  // Stator core of punched laminations with ventilation ducts; coil sides fill its slots.
  const core=new MeshStandardMaterial({color:'#8e989c',metalness:.72,roughness:.42,side:DoubleSide})
  core.onBeforeCompile=sh=>{
    sh.vertexShader='varying vec3 stackPoint;\n'+sh.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nstackPoint=position;')
    sh.fragmentShader='varying vec3 stackPoint;\n'+sh.fragmentShader.replace('#include <color_fragment>',`#include <color_fragment>
      float sheet=fract(stackPoint.y*90.);
      float duct=smoothstep(.0,.05,abs(fract(stackPoint.y*6.2)-.5)-.44);
      diffuseColor.rgb*=mix(.93,1.03,smoothstep(.1,.5,sheet))*mix(1.,.38,duct);`)
  }
  const coreMesh=new Mesh(new LatheGeometry([[G.bore,4.90],[G.core,4.90],[G.core,6.20],[G.bore,6.20],[G.bore,4.90]].map(([r,y])=>new Vector2(r,y)),plant?120:88,genOpen,genArc),core)
  coreMesh.position.y=0;coreMesh.userData.component='stator-core';groups.generator.add(coreMesh)
  // Rotor rim is stacked from the same punched sheet; painted end plates clamp it and the poles.
  component('rotor-rim')
  const rim=new Mesh(new CylinderGeometry(G.rim,G.rim,1.35,plant?96:72),core);rim.position.y=5.55;rim.userData.component=current;electricRotor.add(rim)
  const [plateIn,plateOut,...plateY]=G.plates
  for(const y of plateY)
    piece(new LatheGeometry([[plateIn,y-.02],[plateOut,y-.02],[plateOut,y+.02],[plateIn,y+.02],[plateIn,y-.02]].map(([r,h])=>new Vector2(r,h)),72),'#7a2a22',0,0,0,electricRotor)
  component('stator-winding')
  const [bars,barWidth,barDepth,barR]=G.bars
  array(groups.generator,new BoxGeometry(barWidth,1.55,barDepth),'#5e4330',bars,(p,i)=>{
    const a=around(i,bars);p.position.set(barR*Math.sin(a),5.55,barR*Math.cos(a));p.rotation.set(0,a,0)
  })
  component('stator-frame')
  // Stator frame ribs, feet on sole plates and the upper bracket that holds the top guide bearing.
  const [ribs,ribDepth,ribR]=G.ribs, [feet,footR]=G.feet, [arms,armLength,armR]=G.arms
  array(groups.generator,new BoxGeometry(.06,1.93,ribDepth),blue,ribs,(p,i)=>{
    const a=around(i,ribs);p.position.set(ribR*Math.sin(a),5.595,ribR*Math.cos(a));p.rotation.set(0,a,0)
  })
  component('stator-feet')
  if(!plant) array(groups.generator,new BoxGeometry(.3,.2,.62),blue,feet,(p,i)=>{
    const a=around(i,feet);p.position.set(footR*Math.sin(a),4.47,footR*Math.cos(a));p.rotation.set(0,a,0)
  })
  else {
    // Stator feet as built: each welded foot (base flange, web, two gussets up the frame wall) stands on a
    // shim pack on a machined sole plate grouted to the floor, held by four anchor bolts; a radial key at the
    // outer end of the sole plate lets the frame grow radially when warm and keeps it centred.
    const foot=(g:BufferGeometry,color:string)=>array(groups.generator,g,color,feet,(p,i)=>{
      const a=around(i,feet);p.position.set(footR*Math.sin(a),0,footR*Math.cos(a));p.rotation.set(0,a,0)
    })
    const grout=new InstancedMesh(new BoxGeometry(.62,.03,.94).translate(0,4.385,.03),options.foundation,feet),pose=new Object3D()
    for(let i=0;i<feet;i++){const a=around(i,feet);pose.position.set(footR*Math.sin(a),0,footR*Math.cos(a));pose.rotation.set(0,a,0);pose.updateMatrix();grout.setMatrixAt(i,pose.matrix)}
    grout.userData.component=current;groups.generator.add(grout)
    foot(new BoxGeometry(.5,.04,.82).translate(0,4.42,.03),iron) // sole plate
    for(const y of [4.446,4.459]) foot(new BoxGeometry(.4,.012,.56).translate(0,y,0),steel) // shims
    foot(new BoxGeometry(.44,.04,.66).translate(0,4.49,0),blue) // base flange
    foot(new BoxGeometry(.08,.06,.6).translate(0,4.54,-.01),blue) // web under the frame
    const web=new Shape([new Vector2(.175,4.51),new Vector2(.32,4.51),new Vector2(.175,4.92)])
    for(const x of [-.12,.12]) foot(new ExtrudeGeometry(web,{depth:.025,bevelEnabled:false}).rotateY(-Math.PI/2).translate(x+.0125,0,0),blue) // gussets
    for(const [x,z] of [[-.17,-.25],[.17,-.25],[-.17,.25],[.17,.25]]){ // anchor bolts: stud, washer, nut
      foot(new CylinderGeometry(.022,.022,.2,10).translate(x,4.5,z),steel)
      foot(new CylinderGeometry(.052,.052,.008,16).translate(x,4.514,z),steel)
      foot(new CylinderGeometry(.042,.042,.036,6).translate(x,4.536,z),steel)
    }
    foot(new BoxGeometry(.14,.07,.09).translate(0,4.475,.385),iron) // radial key
    foot(new CylinderGeometry(.014,.014,.1,8).rotateX(Math.PI/2).translate(0,4.49,.3),steel) // its jacking screw
  }
  component('upper-bracket')
  if(plant){
    // Upper bracket arms: welded I-beams, deep at the hub and shallow over the stator, with web stiffeners; the
    // outer ends sit on the frame's top flange, bolted down, and are closed by end plates.
    const half=armLength/2, web=new Shape([new Vector2(-half,.035),new Vector2(half,.035),new Vector2(half,-.035),new Vector2(.15,-.035),
      new Vector2(-.35,-.175),new Vector2(-half,-.175)])
    const beam=[
      new ExtrudeGeometry(web,{depth:.03,bevelEnabled:false}).rotateY(-Math.PI/2).translate(.015,0,0),
      new BoxGeometry(.2,.025,armLength).translate(0,.0475,0),
      new BoxGeometry(.2,.025,half-.15).translate(0,-.0475,(half+.15)/2),
      new BoxGeometry(.2,.025,Math.hypot(.5,.14)).rotateX(-Math.atan2(.14,.5)).translate(0,-.1175,-.1),
      new BoxGeometry(.2,.025,half-.35).translate(0,-.1875,-(half+.35)/2),
      new BoxGeometry(.2,.12,.015).translate(0,0,half-.0075),
      ...[[-.7,-.175],[0,-.09],[.6,-.035]].map(([z,b])=>new BoxGeometry(.17,.035-b,.015).translate(0,(.035+b)/2,z)),
      ...[.85,1.0].flatMap(z=>[-1,1].map(s=>hex(.022,.025).translate(s*.07,-.0225,z))),
    ]
    array(groups.generator,joined(beam),blue,arms,(p,i)=>{
      const a=around(i,arms);p.position.set(armR*Math.sin(a),6.68,armR*Math.cos(a));p.rotation.set(0,a,0)
    })
  } else array(groups.generator,new BoxGeometry(.2,.12,armLength),blue,arms,(p,i)=>{
    const a=around(i,arms);p.position.set(armR*Math.sin(a),6.68,armR*Math.cos(a));p.rotation.set(0,a,0)
  })
  const civil:Object3D[]=[]
  if(plant && options.foundation){
    // Generator barrel and floor, cut away over the front half. The spiral casing is embedded in the mass
    // concrete; the turbine pit above it is open to the operating gear (pit floor at 2.62, wall at r 3.0)
    // and the generator floor slab carries the stator feet. The concrete hugs the discharge ring and draft
    // tube throat below the stay ring. The profile leaves out the stay ring's opening, which the casing fills.
    const pit=3.0, outer=4.9
    const profile:[number,number][]=[[law.stay,law.y+law.half],[law.stay,pitFloor],[pit,pitFloor],[pit,4.17],[2.3,4.17],[2.3,4.37],
      [outer,4.37],[outer,-.45],[1.27,-.45],[1.27,.36],[1.54,.92],[law.stay,law.y-law.half]]
    const whole=closed && !!options.encased, start=whole?0:Math.PI*.5, end=whole?tau:Math.PI*1.5
    options.foundation.side=DoubleSide
    const barrel=new Mesh(projectSurface(new LatheGeometry(profile.map(([r,y])=>new Vector2(r,y)),96,start,end-start),3.5),options.foundation)
    barrel.name='foundation';body.add(barrel);civil.push(barrel)
    // Sawn faces at both ends of the cut, closed round the casing section where it passes through.
    for(const at of whole?[]:[start,end]){
      const face=new Shape([...profile,...casingArc(law,at/law.wrap).slice(1,-1)].map(([r,y])=>new Vector2(r,y)))
      const cut=new ShapeGeometry(face);cut.computeVertexNormals();projectSurface(cut,3.5)
      const cap=new Mesh(cut,options.foundation);cap.rotation.y=at-Math.PI/2;cap.name='foundation';body.add(cap);civil.push(cap)
    }
    civil.push(buildUnitFittings(groups,body,c=>metal(c),{inlet:{r:law.inlet,y:law.y,z:law.offset,valve:valveAt},frame:G.frame,floor:4.37,closed}))
  }
  component('stator-winding')
  const endTurn=new CatmullRomCurve3([
    new Vector3(-.057,-.54,0),new Vector3(-.072,.15,.005),new Vector3(-.01,.28,-.035),
    new Vector3(.13,.34,-.08),new Vector3(.245,.25,-.11),new Vector3(.27,-.51,-.12),
  ])
  const winding=new TubeGeometry(endTurn,24,.039,7,false), [turns,turnR]=G.turns
  for(const upper of [false,true]){
    array(groups.generator,winding,'#6e4b34',turns,(p,i)=>{
      const a=genOpen+genArc*i/(closed?turns:turns-1)
      p.position.set(turnR*Math.sin(a),upper?6.29:4.79,turnR*Math.cos(a))
      p.rotation.set(upper?0:Math.PI,a,0,'YXZ')
    })
  }
  for(const y of [4.72,6.38]) {
    const part=piece(new TorusGeometry(G.phase,.12,10,closed?120:70,genArc),'#8d5d3c',0,y,0,groups.generator)
    part.rotation.set(Math.PI/2,0,Math.PI*.7)
  }
  component('upper-bracket')
  if(plant){ // upper bracket hub (top guide bearing housing): bolted base flange, oil sight glass
    turned([[.3,6.48],[.86,6.48],[.86,6.52],[.8,6.53],[.68,6.76],[.72,6.76],[.72,6.79],[.3,6.79],[.3,6.48]],iron,groups.generator)
    const glass=.6, gx=Math.sin(glass), gz=Math.cos(glass)
    piece(joined([...Array.from({length:16},(_,k)=>hex(.018,.025).translate(.83*Math.sin(tau*(k+.5)/16),6.532,.83*Math.cos(tau*(k+.5)/16))),
      new CylinderGeometry(.045,.045,.03,16).rotateX(Math.PI/2).rotateY(glass).translate(.75*gx,6.62,.75*gz)]),steel,0,0,0,groups.generator)
    piece(new CylinderGeometry(.032,.032,.034,16).rotateX(Math.PI/2).rotateY(glass).translate(.755*gx,6.62,.755*gz),'#755328',0,0,0,groups.generator)
  } else cylinder(.66,.8,.28,iron,6.65,groups.generator)
  cylinder(.26,.3,.31,steel,6.9,electricRotor)
  component('slip-rings')
  // Excitation slip rings on an insulated hub at the shaft top, brushes on posts from the upper bracket hub.
  cylinder(.2,.2,.5,'#2d3134',7.305,electricRotor)
  for(const y of [7.17,7.4])cylinder(.3,.3,.09,copper,y,electricRotor)
  if(plant){
    // Brush gear: round studs in insulating sleeves, a holder per ring clamped on each, carbon brush on the ring.
    const rigging=(g:BufferGeometry,c:string)=>array(groups.generator,g,c,4,(p,i)=>p.rotation.set(0,tau*i/4+.4,0))
    rigging(joined([new CylinderGeometry(.03,.03,.86,12).translate(0,7.22,.52),...[7.17,7.4].flatMap(y=>[new BoxGeometry(.065,.065,.1).translate(0,y,.45),
      new CylinderGeometry(.045,.045,.07,12).translate(0,y,.52),new TorusGeometry(.022,.006,6,12).translate(0,y+.045,.43)])]),'#4a4f52')
    rigging(joined([...[6.88,7.56].map(y=>new CylinderGeometry(.042,.042,.08,12).translate(0,y,.52)),
      ...[7.17,7.4].map(y=>new BoxGeometry(.04,.05,.1).translate(0,y,.35))]),'#2d3134')
  } else {
    array(groups.generator,new BoxGeometry(.07,.86,.07),dark,4,(p,i)=>{
      const a=tau*i/4+.4;p.position.set(.52*Math.sin(a),7.22,.52*Math.cos(a));p.rotation.set(0,a,0)
    })
    for(const y of [7.17,7.4])array(groups.generator,new BoxGeometry(.06,.06,.185),'#4a4f52',4,(p,i)=>{
      const a=tau*i/4+.4;p.position.set(.39*Math.sin(a),y,.39*Math.cos(a));p.rotation.set(0,a,0)
    })
  }
  component('stator-frame')
  const [bolts,boltR]=G.bolts
  array(groups.generator,new CylinderGeometry(.07,.07,.12,6),steel,bolts,(p,i)=>{
    const a=around(i,bolts);p.position.set(boltR*Math.sin(a),4.69,boltR*Math.cos(a));p.rotation.set(0,a,0)
  })
  const draft=new CatmullRomCurve3([new Vector3(0,.38,0),new Vector3(0,-.7,0),new Vector3(.55,-1.68,0),new Vector3(2,-2.22,0),new Vector3(4.8,-2.22,0)])
  buildDraftTube(groups.draft,draft,metal,plant,closed)
  const along=(t:number)=>{const phi=law.angle(t),c=law.centre(t);return new Vector3(c*Math.cos(phi),law.y,c*Math.sin(phi))}
  const scroll=plant
    ? new CatmullRomCurve3([...[law.pipeFrom,-4.8,-3.2,-1.6,0].map(x=>new Vector3(x,law.y,law.offset)),
      along(.03),along(.09),along(.18),along(.27),along(.38),new Vector3(.75,1.28,-1.45),new Vector3(.45,.8,-.25),draft.points[0]])
    : new CatmullRomCurve3([new Vector3(-6.4,1.2,0),new Vector3(-3,1.2,0),new Vector3(-1.8,1.25,-.25),
      new Vector3(-.7,1.25,-1.48),new Vector3(.92,1.25,-.92),new Vector3(.66,.8,.23),draft.points[0]])
  const water=buildUnitWater(groups,draft,plant?law:undefined)
  const points=plant?plantInspectionPoints:inspectionPoints
  function separate(exploded:boolean) {
    for(const id of machineParts){
      if(exploded) groups[id].position.set(...points[id].spread)
      else groups[id].position.set(0,0,0)
    }
    // The casing is embedded in the concrete: the exploded view lifts the machine out of it.
    for(const part of civil) part.visible=!exploded
  }
  function update(travel:number, gate:number|null, flow:number|null, showFlow:boolean) {
    runner.rotation.y=shaftRotor.rotation.y=electricRotor.rotation.y=travel*5
    setGuideOpening(gate)
    water.update(travel,flow,showFlow)
  }
  if(plant){ // paint UVs in metres on every painted surface
    const done=new Set<BufferGeometry>()
    body.traverse(o=>{
      if(!(o instanceof Mesh) || done.has(o.geometry) || !painted_.has(o.material as Material))return
      const g=o.geometry as BufferGeometry;done.add(g)
      if(g.getAttribute('uv') && g.getAttribute('normal'))projectSurface(g,2)
    })
  }
  return {body,groups,separate,update,scroll,draft}
}
