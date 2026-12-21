import { BoxGeometry, CylinderGeometry, DoubleSide, ExtrudeGeometry, Group, LatheGeometry, MeshStandardMaterial,
  Shape, SphereGeometry, TorusGeometry, Vector2, Vector3 } from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import type { AssemblyId } from './assemblies'
import { gearPose, parallelStage, planetStages, planetTeeth, type StageId } from './gearing'
import { addSolid, boltCircle, instances, pipe, toothedRing } from './machining'

const tau=2*Math.PI
// Metres in the nacelle coordinate system. Each inspection target owns its movable parts and instrument fittings.
export function buildDrivetrain() {
  const root=new Group(), base=new Group()
  const parts: Record<AssemblyId,Group>={rotor:new Group(), bearing:new Group(),gearbox:new Group(),generator:new Group(),yaw:new Group()}
  for (const [id,group] of Object.entries(parts)) { group.name=id; root.add(group) }
  root.add(base)
  const {rotor,bearing,gearbox,generator,yaw}=parts
  const mat=(color:string,roughness:number,metalness=.72)=>new MeshStandardMaterial({color,roughness,metalness,side:DoubleSide})
  const steel=mat('#c8cdd0',.31,.82), machined=mat('#acb7bc',.24), teeth=mat('#9e9b90',.34,.84)
  const blue=mat('#315776',.42,.47), edge=mat('#7a95a3',.38), dark=mat('#35414b',.42), polished=mat('#e1daca',.24)
  const copper=mat('#ce824b',.32), brass=mat('#e0ae53',.29), iron=mat('#52606c',.47)
  const insulator=mat('#555751',.63,.15), sensor=mat('#407e94',.44,.35)
  function axis(parent:Group,r:number,length:number,material:MeshStandardMaterial,x=0,y=0,z=0) {
    const solid=addSolid(parent,new CylinderGeometry(r,r,length,40),material,x,y,z)
    solid.rotation.x=Math.PI/2
    return solid
  }
  function ring(parent:Group,r:number,t:number,material:MeshStandardMaterial,z:number) {
    return addSolid(parent,new TorusGeometry(r,t,10,60),material,0,0,z)
  }
  function casting(parent:Group,outer:number,inner:number,depth:number,z:number) {
    const face=new Shape(),start=Math.PI*.37,end=Math.PI*1.60
    face.absarc(0,0,outer,start,end,false);face.absarc(0,0,inner,end,start,true);face.closePath()
    const geometry=new ExtrudeGeometry(face,{depth,bevelEnabled:true,bevelSegments:1,bevelThickness:.025,bevelSize:.022,curveSegments:26})
    return addSolid(parent,geometry,blue,0,0,z-depth/2)
  }
  function foot(parent:Group,w:number,l:number,y:number) {
    addSolid(parent,new RoundedBoxGeometry(w,.28,l,2,.07),blue,0,y,0)
    for(const x of [-1,1]) for(const z of [-1,1]) {
      addSolid(parent,new CylinderGeometry(.085,.09,.075,6),steel,x*(w/2-.18),y+.17,z*(l/2-.17))
    }
  }
  function instrument(parent:Group,x:number,y:number,z:number) {
    addSolid(parent,new CylinderGeometry(.095,.085,.12,6),brass,x,y,z)
    addSolid(parent,new CylinderGeometry(.065,.068,.23,12),sensor,x,y+.15,z)
  }

  // Three truncated blade roots keep the pitch bearings visible in the nacelle inspection.
  const hub=new Group(), pitchRoots:Group[]=[]
  rotor.add(hub)
  const hubShell=addSolid(hub,new SphereGeometry(.94,40,24,0,tau,.08,Math.PI*.78),mat('#c7c9bf',.43,.45),0,0,.28)
  hubShell.scale.set(1,1,1.1)
  axis(hub,.46,1.35,machined,0,0,-.51)
  boltCircle(hub,.51,-.7,14,.058,steel)
  for(let i=0;i<3;i++) {
    const joint=new Group(), pitched=new Group();joint.rotation.z=tau*i/3
    hub.add(joint);joint.add(pitched);pitched.position.y=.76;pitchRoots.push(pitched)
    const rootRace=addSolid(joint,new TorusGeometry(.48,.075,10,40),steel,0,.74,0);rootRace.rotation.x=Math.PI/2
    instances(joint,new CylinderGeometry(.042,.042,.08,6),dark,16,(p,a)=>p.position.set(.48*Math.cos(a),.817,.48*Math.sin(a)))
    const cuff=addSolid(pitched,new CylinderGeometry(.42,.48,.48,32),edge,0,.23,0); cuff.scale.z=.93
    const rootSkin=addSolid(pitched,new LatheGeometry([new Vector2(.415,0),new Vector2(.43,.17),new Vector2(.31,.50)],32),mat('#d4d5cd',.52,.18),0,.45,0)
    rootSkin.scale.z=.68
    addSolid(joint,new CylinderGeometry(.10,.10,.52,16),dark,.52,.55,.21)
    addSolid(joint,new CylinderGeometry(.07,.07,.30,12),brass,.52,.86,.21)
  }

  const shaft=new Group(), rollerCage=new Group()
  bearing.add(shaft,rollerCage); foot(bearing,2.25,1.7,-1.01)
  casting(bearing,1.08,.91,1.21,0)
  axis(shaft,.43,2.05,machined);axis(shaft,.63,.13,steel,0,0,.93)
  boltCircle(shaft,.51,1.015,14,.054,dark)
  for(const z of [-.51,0,.51]) ring(bearing,.84,.074,machined,z)
  for(const side of [-1,1]) {
    const rollers=new LatheGeometry([new Vector2(.095,-.19),new Vector2(.132,-.10),new Vector2(.145,0),new Vector2(.132,.10),new Vector2(.095,.19)],16)
    instances(rollerCage,rollers,polished,18,(p,a)=>{
      const phase=a+(side>0?Math.PI/18:0)
      p.position.set(.67*Math.cos(phase),.67*Math.sin(phase),side*.26)
      p.rotation.set(Math.PI/2,0,0);p.rotateOnWorldAxis(new Vector3(-Math.sin(phase),Math.cos(phase),0),side*.17)
    })
  }
  instrument(bearing,.78,-.29,.53)
  addSolid(bearing,pipe([[.78,-.10,.53],[.99,-.18,.62],[1.02,-.65,.76],[.74,-.91,.78]],.027),dark)

  foot(gearbox,2.96,3.45,-1.25)
  casting(gearbox,1.34,1.24,1.28,.83)
  addSolid(gearbox,new BoxGeometry(.18,.92,3.15),blue,-1.31,-.58,0)
  const stages=planetStages.map((stage,index)=>{
    const layer=new Group(), carrier=new Group(), sun=new Group(), planets:Group[]=[]
    layer.position.z=index===0?.93:.03;gearbox.add(layer);layer.add(carrier,sun)
    const n=planetTeeth(stage), planetR=stage.radius*n/stage.ring, sunR=stage.radius*stage.sun/stage.ring
    const gear=toothedRing(planetR,n,.30,.095), ringGear=toothedRing(stage.radius,stage.ring,.34,0,0,true)
    addSolid(layer,ringGear,iron);addSolid(sun,toothedRing(sunR,stage.sun,.34,.095),teeth)
    axis(sun,.10,.52,polished)
    for(let k=0;k<3;k++) {
      const a=k*tau/3, planet=new Group(), center=sunR+planetR
      planet.position.set(center*Math.cos(a),center*Math.sin(a),0);carrier.add(planet);planets.push(planet)
      addSolid(planet,gear,teeth).rotation.z=Math.PI/n
      ring(planet,planetR*.61,.013,iron,.157)
      ring(planet,planetR*.78,.009,machined,.154)
      boltCircle(planet,planetR*.47,.168,6,.023,dark)
      axis(carrier,.083,.44,machined,planet.position.x,planet.position.y,0)
      const arm=addSolid(carrier,new RoundedBoxGeometry(center+.09,.12,.08,1,.035),edge,planet.position.x/2,planet.position.y/2,-.22)
      arm.rotation.z=a
    }
    ring(sun,sunR*.65,.014,iron,.18)
    boltCircle(sun,sunR*.61,.19,6,.024,dark)
    boltCircle(layer,stage.radius+.085,.20,18,.036,polished)
    return {layer,carrier,sun,planets}
  })
  const wheel=new Group(), pinion=new Group()
  const smallR=parallelStage.wheelRadius*parallelStage.pinion/parallelStage.wheel
  const offset=parallelStage.wheelRadius+smallR
  gearbox.add(wheel,pinion);wheel.position.z=-.93;pinion.position.set(0,offset,-.93)
  addSolid(wheel,toothedRing(parallelStage.wheelRadius,parallelStage.wheel,.47,.23,.045),teeth)
  addSolid(pinion,toothedRing(smallR,parallelStage.pinion,.47,.072,-.045*parallelStage.wheel/parallelStage.pinion),polished).rotation.z=Math.PI/parallelStage.pinion
  ring(wheel,.69,.018,iron,.245);ring(wheel,.36,.02,machined,.248);boltCircle(wheel,.51,.251,10,.048,dark)
  ring(pinion,.105,.014,dark,.244)
  axis(wheel,.23,1.36,machined);axis(pinion,.084,1.08,steel,0,0,-.18)
  // The high-speed shaft sits above the planetary axis. Its brake and flexible flange join the generator.
  axis(pinion,.34,.055,machined,0,0,-.59);ring(pinion,.28,.012,iron,-.555)
  axis(pinion,.25,.18,dark,0,0,-.76);boltCircle(pinion,.17,-.65,8,.034,polished)
  addSolid(gearbox,new RoundedBoxGeometry(.18,.23,.19,2,.035),blue,.31,offset+.04,-1.52)
  instrument(gearbox,1.14,-.44,.36);instrument(gearbox,1.14,-.44,-1.17)
  addSolid(gearbox,pipe([[1.14,-.58,.36],[1.28,-.64,.31],[1.31,-.69,-1.12],[1.14,-.58,-1.17]],.046),brass)
  axis(gearbox,.28,.73,blue,.85,-.91,-.61)
  for(let i=0;i<5;i++) axis(gearbox,.29,.036,edge,.85,-.91,-.88+i*.13)

  const armature=new Group(), windings=new Group()
  generator.add(armature,windings);foot(generator,2.52,3.26,-1.17)
  // Two bedplate pedestals support the generator at the final pinion's shaft height.
  for(const z of [-.97,.97]) {
    addSolid(generator,new RoundedBoxGeometry(2.45,.13,.48,2,.035),iron,0,-2.42,z)
    for(const x of [-.85,.85]) {
      addSolid(generator,new BoxGeometry(.19,.92,.34),edge,x,-1.91,z)
      addSolid(generator,new CylinderGeometry(.195,.21,.12,20),insulator,x,-1.39,z)
    }
    addSolid(generator,new RoundedBoxGeometry(2.25,.11,.42,2,.025),dark,0,-1.48,z)
  }
  casting(generator,1.11,.98,2.5,0)
  axis(armature,.58,2.48,dark);axis(armature,.18,3.97,machined)
  axis(armature,.36,.15,steel,0,0,1.87);boltCircle(armature,.27,1.96,8,.045,dark)
  for (const z of [-1.14,1.14]) ring(generator,.91,.065,edge,z)
  instances(generator,new TorusGeometry(.89,.023,6,52),iron,28,(p,_a,i)=>p.position.z=-1.04+i*.078)
  const coil=pipe([[.68,-.16,-1.13],[.7,-.19,-1.34],[.81,-.05,-1.53],[.89,.15,-1.35],[.88,.19,-1.10],[.88,.19,1.10],[.88,.15,1.35],[.8,.01,1.48],[.69,-.16,1.31],[.68,-.16,1.11],[.68,-.16,-1.13]],.054,52)
  instances(windings,coil,copper,22,(p,a)=>p.rotation.z=a)
  // Longitudinal rotor grooves remain visible through the stator cut.
  instances(armature,new BoxGeometry(.09,.035,2.35),steel,18,(p,a)=>{p.position.set(.58*Math.cos(a),.58*Math.sin(a),0);p.rotation.z=a})
  const terminal=addSolid(generator,new RoundedBoxGeometry(.42,.63,.76,2,.055),blue,.91,-.63,-.57)
  for(const dz of [-.23,0,.23]) addSolid(generator,pipe([[1.08,-.50,-.57+dz],[1.24,-.52,-.57+dz],[1.20,-.83,-.58+dz],[.98,-1,-.72+dz]],.043),insulator)
  instrument(generator,.80,.22,1.18)

  const slew=addSolid(yaw,toothedRing(2.03,72,.27,1.55),teeth)
  slew.rotation.x=-Math.PI/2
  const axial=new Group();axial.rotation.x=-Math.PI/2;yaw.add(axial)
  ring(axial,1.72,.075,steel,.14);boltCircle(axial,1.72,.215,36,.066,dark)
  for(const x of [-1,1]) {
    const motor=new Group();motor.position.set(x*1.93,.38,-1);yaw.add(motor)
    addSolid(motor,new CylinderGeometry(.235,.26,.78,28),blue,0,.2,0)
    instances(motor,new BoxGeometry(.03,.53,.10),edge,12,(p,a)=>{p.position.set(.234*Math.cos(a),.23,.234*Math.sin(a));p.rotation.y=-a})
    const sprocket=addSolid(motor,toothedRing(.25,9,.25,.07),machined,0,-.37,0);sprocket.rotation.x=-Math.PI/2
  }
  addSolid(base,new RoundedBoxGeometry(3.34,.20,11.1,2,.08),iron,0,-1.51,-.60)
  for(const x of [-1.48,1.48]) addSolid(base,new BoxGeometry(.19,.31,10.1),edge,x,-1.59,-.6)
  const anchors={
    rotor_speed:{parent:rotor,point:new Vector3(.21,.41,-.56)},blade_pitch:{parent:pitchRoots[0],point:new Vector3(.40,.12,.03)},
    bearing_vibration:{parent:bearing,point:new Vector3(.78,-.08,.53)},main_bearing_temperature:{parent:bearing,point:new Vector3(.74,.19,.43)},
    gearbox_oil_temperature:{parent:gearbox,point:new Vector3(1.14,-.22,.36)},gearbox_oil_pressure:{parent:gearbox,point:new Vector3(1.14,-.22,-1.17)},
    generator_temperature:{parent:generator,point:new Vector3(.80,.43,1.18)},generator_speed:{parent:generator,point:new Vector3(.13,.08,1.9)},
    active_power:{parent:generator,point:terminal.position.clone()},yaw_error:{parent:yaw,point:new Vector3(1.66,.20,-.42)},
  }
  function separate(f:number) {
    rotor.position.set(0,0,4.10+f*2.10);bearing.position.set(0,0,2.38+f*.65)
    gearbox.position.z=-.18;generator.position.set(0,offset,-3.65-f*1.70)
    yaw.position.y=-1.95-f*.38
    stages[0].layer.position.z=.93+f*.28;stages[1].layer.position.z=.03-f*.12
  }
  function rotate(angle:number,pitch=0) {
    const pose=gearPose(angle)
    hub.rotation.z=shaft.rotation.z=angle;rollerCage.rotation.z=angle*.44
    for(const cuff of pitchRoots)cuff.rotation.y=pitch*Math.PI/180
    stages.forEach((stage,index)=>{
      const p=index===0?pose.first:pose.second
      stage.carrier.rotation.z=p.carrier;stage.sun.rotation.z=p.sun
      for(const planet of stage.planets)planet.rotation.z=p.planet
    })
    wheel.rotation.z=pose.wheel;pinion.rotation.z=armature.rotation.z=pose.output
  }
  const systems={first:[stages[0].layer],second:[stages[1].layer],parallel:[wheel,pinion]}
  const parallelCenter=new Vector3(0,offset*.36,-.93)
  function stageCenter(id:StageId) {
    return id==='parallel' ? gearbox.localToWorld(parallelCenter.clone()) : systems[id][0].getWorldPosition(new Vector3())
  }
  const stageMarks=(id:StageId)=>{
    if(id==='parallel')return [{parent:wheel,point:new Vector3(.2,.20,.26)},{parent:pinion,point:new Vector3(.04,0,.26)}]
    const stage=stages[id==='first'?0:1]
    return [{parent:stage.sun,point:new Vector3(0,0,.2)},{parent:stage.planets[0],point:new Vector3(0,0,.22)},{parent:stage.layer,point:new Vector3(-.45,.88,.16)}]
  }
  function isolate(id:AssemblyId|null, sub:StageId|null=null) {
    for(const [name,part] of Object.entries(parts))part.visible=!id||name===id
    base.visible=!id
    const pieces:readonly Group[]|undefined=sub ? systems[sub] : undefined
    for(const child of gearbox.children) child.visible=!pieces || pieces.some(item=>item===child)
  }
  separate(0)
  return {root,parts,anchors,separate,rotate,isolate,stageCenter,stageMarks}
}
