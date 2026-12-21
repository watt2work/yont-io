import {
  ACESFilmicToneMapping, AmbientLight, BoxGeometry, Color, CubeUVReflectionMapping, DirectionalLight, Group, HemisphereLight,
  Mesh, MeshLambertMaterial, MeshStandardMaterial, PCFSoftShadowMap, PerspectiveCamera, Scene, SphereGeometry,
  TorusGeometry, type Texture, Vector3, WebGLRenderer,
} from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RGBELoader } from 'three/addons/loaders/RGBELoader.js'
import foundryUrl from '../plants/hydro/media/surfaces/foundry-ggx.hdr?url'
import { illustrativeExterior, disposeExterior } from '../atlas/exterior'
import { francisUnit, inspectionPoints } from '../plants/hydro/francis'
import { hydroHall } from '../plants/hydro/exterior'
import { exteriorWaterMotion } from '../plants/hydro/exteriorWaterMotion'
import { concreteMaterial, deckMaterial, hallFloor, projectSurface } from '../plants/hydro/civilMaterials'

export type TwinLevel = 'facility'|'hall'|'unit'|'bearing'
type Triple = [number, number, number]
const levels: Record<TwinLevel,{target:Triple; offset:Triple}> = {
  facility:{target:[-18,4,-18],offset:[97,74,127]}, hall:{target:[1,8.6,0],offset:[18,3.2,12.8]},
  unit:{target:[4,9.1,2],offset:[8,3.4,11.5]}, bearing:{target:[4,0,2],offset:[4.7,2.8,5.9]},
}
const scale=1.55, machineBase=3.9
const currentPoint=()=>new Vector3(hydroHall.x,machineBase,hydroHall.z)
function interior(repaint:()=>void) {
  const room=new Group()
  const steel=new MeshStandardMaterial({color:'#73838a',metalness:.40,roughness:.48})
  const concrete=concreteMaterial(repaint),deck=deckMaterial(repaint),floor=hallFloor(repaint)
  const frame=new MeshStandardMaterial({color:'#364d57',metalness:.50,roughness:.5})
  const crane=new MeshStandardMaterial({color:'#af8637',metalness:.31,roughness:.55})
  function beam(x:number,y:number,z:number,w:number,h:number,d:number,material:MeshStandardMaterial|MeshLambertMaterial=steel) {
    const geo=new BoxGeometry(w,h,d)
    const solid=new Mesh([concrete,deck,floor].some(m=>m===material)?projectSurface(geo,material===deck?.7:material===floor?3.1:4.8):geo,material)
    solid.castShadow=solid.receiveShadow=true;solid.position.set(x,y,z);room.add(solid);return solid
  }
  // Cutaway keeps the far wall, structural bays, crane rails and the unit foundation visible.
  const {x,z,width,depth}=hydroHall
  beam(x,.84,z,width,1,depth,concrete)
  beam(x,1.36,z,width,.035,depth,floor)
  const glass=new MeshStandardMaterial({color:'#738d91',metalness:.11,roughness:.19,emissive:'#68797a',emissiveIntensity:.16,transparent:true,opacity:.57,depthWrite:false})
  const lamp=new MeshStandardMaterial({color:'#d5ddd8',emissive:'#f9ebc9',emissiveIntensity:1.2})
  function brace(ax:number,ay:number,az:number,bx:number,by:number,bz:number,width:number,material=frame){
    const direction=new Vector3(bx-ax,by-ay,bz-az)
    const bar=beam((ax+bx)/2,(ay+by)/2,(az+bz)/2,width,direction.length(),width,material)
    bar.quaternion.setFromUnitVectors(new Vector3(0,1,0),direction.normalize())
  }
  const rear=z-depth/2
  beam(x,4.22,rear,width,6.3,.38,concrete)
  beam(x,13.55,rear,width,3.65,.38,concrete)
  for(let col=x-width/2+1;col<x+width/2;col+=8) {
    beam(col,8.1,rear+.36,.24,14.2,.55,frame)
    for(const side of [-1,1])beam(col,8.1,rear+.36+side*.26,.56,14.2,.075,steel)
    const opening=Math.min(7.55,x+width/2-col-.16)
    const middle=col+opening/2
    beam(middle,9.57,rear,opening,4.29,.12,glass)
    for(const y of [7.45,8.88,10.32,11.73])beam(middle,y,rear+.135,opening,.065,.14,frame)
    for(let k=0;k<=5;k++)beam(col+opening*k/5,9.59,rear+.135,.063,4.26,.14,frame)
  }
  const west=x-width/2
  beam(west,8.31,z,.33,14.0,depth,concrete)
  const sidePanel=new MeshStandardMaterial({color:'#879092',metalness:.30,roughness:.64})
  for(let dx=-20;dx<=20;dx+=8){
    const sx=x+dx
    // A roof section above the far service gallery shows the truss depth while preserving the cutaway.
    beam(sx,15.2,z,.16,.20,depth-.6,frame)
    for(let j=0;j<6;j++){
      const z1=z-12+j*4,z2=z1+4, mid=(z1+z2)/2
      const top=17.05+2.0*(1-Math.abs(mid-z)/13)
      brace(sx,15.25,z1,sx,top,mid,.12);brace(sx,top,mid,sx,15.25,z2,.12)
      beam(sx,top,mid,.18,.15,4.1,steel)
    }
    beam(sx,17.75,z-6.4,7.98,.13,12.7,sidePanel).rotation.x=-.15
    beam(sx,14.82,z-4,2.3,.17,.32,frame)
    beam(sx,14.72,z-4,2.1,.06,.24,lamp)
  }
  for(const dz of [-9,9]){
    beam(x,13.6,z+dz,width-1,.55,.64)
    for(const dx of [-20,20])beam(x+dx,6.9,z+dz,.6,13.4,.62)
  }
  for(const dx of [-.72,.72]){
    beam(x-10+dx,14.23,z,.17,.95,19.5,crane)
    for(const y of [13.78,14.67])beam(x-10+dx,y,z,.48,.13,19.5,crane)
  }
  beam(x-11.14,13.92,z,.64,.13,19.1,deck)
  for(const y of [14.50,15.03])beam(x-11.44,y,z,.052,.052,19.1,crane)
  for(let dz=-9;dz<=9;dz+=1.8)beam(x-11.44,14.47,z+dz,.052,1.1,.052,crane)
  beam(x-10,13.63,z,2.24,.45,2.1,frame)
  for(const side of [-1,1])beam(x-10+side*.22,11.55,z,.028,3.82,.028,steel)
  beam(x-10,9.65,z,.62,.40,.24,crane)
  // The front is sectioned to expose the turbine pit. Supports carry the unit and service deck.
  for(const dx of [-3.2,3.2]){
    beam(x+dx,2.6,z-1.5,1.5,3.2,6.4,concrete)
    beam(x+dx,6.5,z-3.5,.55,5,.55,frame)
  }
  beam(x,4.1,z-3.9,7.9,1.1,1.5,concrete)
  beam(x,8.2,z-4.25,12,.38,2.6,frame)
  beam(x,8.41,z-4.25,12,.065,2.6,deck)
  for(const y of [9.00,9.56])beam(x,y,z-5.5,12,.055,.055,crane)
  beam(x,8.53,z-5.5,12,.17,.025,crane)
  for(let i=-6;i<=6;i+=2)beam(x+i,8.93,z-5.5,.10,1.45,.10,crane)
  // Two flights with a mid-landing reach the service gallery from the hall floor.
  const start=x-17.8
  for(let i=0;i<37;i++){
    const landing=i>=18?.95:0,sx=start+i*.296+landing,sy=1.54+i*.189
    beam(sx,sy,z-4.25,.31,.068,1.50,deck)
    if(i%5===0||i===36)beam(sx,sy+.53,z-3.49,.046,1.06,.046,crane)
  }
  beam(start+5.52,4.78,z-4.25,1.15,.11,1.5,deck)
  for(const side of [-.77,.77]){
    const sz=z-4.25+side
    brace(start-.14,1.40,sz,start+5.05,4.65,sz,.14)
    brace(start+6.20,4.66,sz,start+11.8,8.29,sz,.14)
    for(const h of [.56,1.04]){
      brace(start,1.54+h,sz,start+5.04,4.76+h,sz,.049,crane)
      beam(start+5.65,4.76+h,sz,1.2,.051,.051,crane)
      brace(start+6.19,4.76+h,sz,start+11.62,8.35+h,sz,.049,crane)
    }
  }
  for(const dx of [-1.3,1.3]){
    beam(x+dx,9.04,z-1.75,.30,.38,3.55,frame)
    brace(x+dx,8.25,z-3.05,x+dx,9.01,z-.7,.16)
  }
  for(let i=0;i<6;i++){
    const sx=x+9+i*1.5
    beam(sx,2.55,z-9.4,1.38,2.8,1.0,frame)
    beam(sx,2.61,z-8.88,1.25,2.47,.055,steel)
    beam(sx+.46,2.64,z-8.824,.045,.22,.048,frame)
    for(let slot=0;slot<6;slot++)beam(sx,1.88+slot*.075,z-8.843,.68,.027,.036,frame)
  }
  for(let i=-2;i<3;i++)beam(x+i*8,1.365,z,.035,.025,23,frame)
  // Group stationary steelwork by finish. Each tread and mullion keeps its metre-scale geometry
  // and UVs, while the hall and its shadow pass take one draw call per material.
  const batches=new Map<MeshStandardMaterial|MeshLambertMaterial,Mesh<BoxGeometry,MeshStandardMaterial|MeshLambertMaterial>[]>()
  for(const item of room.children){
    if(!(item instanceof Mesh))continue
    item.updateMatrix();item.geometry.applyMatrix4(item.matrix)
    const batch=batches.get(item.material)||[]
    batch.push(item);batches.set(item.material,batch)
  }
  for(const [material,items] of batches){
    const merged=mergeGeometries(items.map(item=>item.geometry))!
    const mesh=new Mesh(merged,material);mesh.castShadow=mesh.receiveShadow=true
    for(const item of items){room.remove(item);item.geometry.dispose()}
    room.add(mesh)
  }
  return room
}
function drawHallPlan(context:CanvasRenderingContext2D,eye:Vector3){
  const {x,z,width,depth}=hydroHall,canvas=context.canvas
  const scale=(canvas.width-18)/width,left=9,top=(canvas.height-depth*scale)/2
  const projected=(worldX:number,worldZ:number)=>[left+(worldX-x+width/2)*scale,top+(worldZ-z+depth/2)*scale]
  context.clearRect(0,0,canvas.width,canvas.height)
  context.fillStyle='#233a50';context.strokeStyle='#a9b9d2';context.lineWidth=1.5
  context.fillRect(left,top,width*scale,depth*scale);context.strokeRect(left,top,width*scale,depth*scale)
  for(let col=x-width/2+1;col<x+width/2;col+=8){const [px]=projected(col,z);context.fillStyle='#8aa0ae';context.fillRect(px-1,top,2,4);context.fillRect(px-1,top+depth*scale-4,2,4)}
  const [cx,cy]=projected(currentPoint().x,currentPoint().z),angle=Math.atan2(eye.z-z,eye.x-x)
  context.beginPath();context.moveTo(cx,cy);context.arc(cx,cy,16,angle-.40,angle+.40);context.closePath();context.fillStyle='#5485a7';context.fill()
  context.beginPath();context.arc(cx,cy,4.7,0,Math.PI*2);context.fillStyle='#f0bd70';context.fill();context.strokeStyle='#101e34';context.stroke()
}

export function mountCaseTwin(host:HTMLElement,plan:HTMLCanvasElement|undefined,onReady:()=>void,onLost:()=>void,onMarker:(x:number,y:number,visible:boolean)=>void,onFocus:(level:TwinLevel)=>void) {
  const renderer=new WebGLRenderer({antialias:true,alpha:false,powerPreference:'low-power'})
  renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.6));renderer.toneMapping=ACESFilmicToneMapping
  renderer.toneMappingExposure=.96
  renderer.shadowMap.enabled=true;renderer.shadowMap.type=PCFSoftShadowMap;renderer.shadowMap.autoUpdate=false
  const canvas=renderer.domElement;canvas.className='twin-renderer';host.prepend(canvas)
  const overview=plan?.getContext('2d')
  const scene=new Scene(), camera=new PerspectiveCamera(42,1,.18,1200)
  scene.background=new Color('#172e41')
  const controls=new OrbitControls(camera,canvas)
  controls.enablePan=false;controls.minDistance=2.2;controls.maxDistance=350;controls.maxPolarAngle=Math.PI*.482
  const sun=new DirectionalLight('#fff1d8',2.0);sun.position.set(60,115,58)
  sun.castShadow=true;sun.shadow.mapSize.set(1024,1024);sun.shadow.normalBias=.08
  Object.assign(sun.shadow.camera,{left:-58,right:58,top:56,bottom:-55,far:255});sun.shadow.camera.updateProjectionMatrix()
  const skylight=new HemisphereLight('#e3f1ff','#56504a',.96)
  const sideLight=new DirectionalLight('#e5f0ff',.72);sideLight.position.set(-12,15,6)
  scene.add(skylight,new AmbientLight('#ccdae9',.10),sun,sun.target,sideLight)
  // The shipped environment already contains the roughness mip levels. Direct lights cover its download.
  let disposed=false,frame=0,dirty=true,level:TwinLevel='facility',spread=false,firstFrame=true
  let foundry:Texture|undefined
  new RGBELoader().load(foundryUrl,texture=>{
    if(disposed){texture.dispose();return}
    foundry=texture;texture.mapping=CubeUVReflectionMapping
    scene.environment=texture;scene.environmentRotation.y=.76;scene.environmentIntensity=level==='facility'?.52:.91
    invalidate()
  },undefined,()=>{})
  let focusPending=true
  let transition:{start:number;from:Vector3;fromTarget:Vector3;to:Vector3;toTarget:Vector3}|null=null
  const motion=exteriorWaterMotion(host,invalidate)
  const site=illustrativeExterior('hydro',{repaint:invalidate,waterTime:motion.time})
  const shell=site.getObjectByName('powerhouse-shell')
  const inside=new Group()
  let unit:ReturnType<typeof francisUnit>|undefined
  function buildInterior(){
    unit=francisUnit()
    unit.body.traverse(o=>{if(o instanceof Mesh)o.castShadow=o.receiveShadow=true})
    unit.body.scale.setScalar(scale);unit.body.position.copy(currentPoint());unit.update(0,null,null,false)
    inside.add(interior(invalidate),unit.body)
  }
  const glow=new MeshStandardMaterial({color:'#73cfff',emissive:'#288ec0',emissiveIntensity:.72,roughness:.45})
  const ring=new Mesh(new TorusGeometry(1,.0095,8,96),glow)
  ring.rotation.x=Math.PI/2
  const locator=new Mesh(new SphereGeometry(.24,14,10),glow)
  const emphasis=new Group();emphasis.add(ring,locator)
  scene.add(site,inside,emphasis)
  const target=new Vector3(),overlay=new Vector3()
  function invalidate(){if(!disposed){dirty=true;if(!frame)frame=requestAnimationFrame(draw)}}
  function draw(ts:number){
    frame=0;if(disposed)return
    if(transition){
      const f=Math.min(1,(ts-transition.start)/750),ease=f*f*(3-2*f)
      controls.target.lerpVectors(transition.fromTarget,transition.toTarget,ease)
      camera.position.lerpVectors(transition.from,transition.to,ease);controls.update();dirty=true
      if(f===1)transition=null
    }
    if(dirty){
      motion.update(level==='facility'||level==='hall')
      dirty=false;renderer.render(scene,camera)
      if(overview && level!=='facility')drawHallPlan(overview,camera.position)
      overlay.copy(locator.position).project(camera)
      const x=(overlay.x+1)*50,y=(1-overlay.y)*50
      onMarker(x,y,overlay.z>=-1&&overlay.z<=1&&x>4&&x<96&&y>4&&y<92)
      if(firstFrame){firstFrame=false;onReady()}
      if(!transition&&focusPending){focusPending=false;onFocus(level)}
    }
    if(transition)invalidate()
  }
  function focus(next:TwinLevel,explode=false,animate=true){
    focusPending=true;level=next;spread=explode && next==='bearing'
    if(shell)shell.visible=next==='facility'
    const outside=next==='facility', close=next==='bearing'||next==='unit'
    if(!outside&&!unit)buildInterior()
    inside.visible=!outside
    if(foundry)scene.environmentIntensity=outside?.52:.91
    skylight.intensity=outside?.96:.47;sun.intensity=outside?2.0:1.12;sideLight.visible=!outside
    sun.target.position.set(hydroHall.x,close?8:2,hydroHall.z)
    const shadowReach=close?14:58
    Object.assign(sun.shadow.camera,{left:-shadowReach,right:shadowReach,top:shadowReach,bottom:-shadowReach})
    sun.shadow.normalBias=close?.017:.08;sun.shadow.camera.updateProjectionMatrix()
    ring.visible=next!=='bearing';locator.scale.setScalar(next==='bearing'?.32:.65)
    unit?.separate(spread);renderer.shadowMap.needsUpdate=true
    const bearing=currentPoint()
    if(close&&unit)bearing.addScaledVector(new Vector3(...inspectionPoints.bearing.target).add(unit.groups.bearing.position),scale)
    const point=levels[next]
    target.set(...point.target)
    if(next==='bearing')target.copy(bearing)
    if(next==='facility'){ring.position.set(hydroHall.x,21.8,hydroHall.z);ring.scale.set(24,13,1);locator.position.set(hydroHall.x,22,hydroHall.z)}
    else if(next==='hall'){ring.position.set(hydroHall.x,1.48,hydroHall.z);ring.scale.set(13,10,1);locator.position.copy(currentPoint()).add(new Vector3(0,11,0))}
    else if(next==='unit'){ring.position.copy(bearing);ring.scale.setScalar(2);locator.position.copy(bearing).add(new Vector3(1.5,0,0))}
    else{ring.position.copy(bearing);ring.scale.setScalar(2.05);locator.position.copy(bearing).add(new Vector3(1.6,0,0))}
    const offset=new Vector3(...point.offset).multiplyScalar(Math.max(1,1.35/camera.aspect))
    const end=target.clone().add(offset)
    if(!animate||firstFrame||matchMedia('(prefers-reduced-motion: reduce)').matches){
      transition=null;controls.target.copy(target);camera.position.copy(end);controls.update()
    }else transition={start:performance.now(),from:camera.position.clone(),fromTarget:controls.target.clone(),to:end,toTarget:target.clone()}
    invalidate()
  }
  function zoom(factor:number){
    transition=null;const offset=camera.position.clone().sub(controls.target)
    offset.setLength(Math.max(controls.minDistance,Math.min(controls.maxDistance,offset.length()*factor)))
    camera.position.copy(controls.target).add(offset);controls.update();invalidate()
  }
  function orbit(delta:number){
    transition=null;const offset=camera.position.clone().sub(controls.target).applyAxisAngle(new Vector3(0,1,0),delta)
    camera.position.copy(controls.target).add(offset);controls.update();invalidate()
  }
  function resize(){
    const w=host.clientWidth,h=host.clientHeight;if(!w||!h)return
    camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h,false);invalidate()
  }
  function interrupt(){transition=null}
  function lost(e:Event){e.preventDefault();onLost()}
  controls.addEventListener('start',interrupt);controls.addEventListener('change',invalidate)
  canvas.addEventListener('webglcontextlost',lost)
  const observer=new ResizeObserver(resize);observer.observe(host);resize();focus(level,spread,false)
  return {focus,zoom,orbit,dispose(){
    disposed=true;motion.dispose();sun.shadow.dispose();cancelAnimationFrame(frame);observer.disconnect();canvas.removeEventListener('webglcontextlost',lost)
    controls.removeEventListener('start',interrupt);controls.removeEventListener('change',invalidate);controls.dispose()
    for(const root of [site,inside,emphasis])disposeExterior(root)
    foundry?.dispose();renderer.dispose();renderer.forceContextLoss();canvas.remove()
  }}
}
