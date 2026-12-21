import {
  BoxGeometry, CatmullRomCurve3, CylinderGeometry, ExtrudeGeometry, Group, InstancedMesh, LatheGeometry, Matrix4, Mesh,
  Object3D, Shape, TubeGeometry, Vector2, Vector3, type BufferGeometry, type Material,
} from 'three'
import { hex, joined, plate } from './unitFittings'
import type { ComponentId } from './components'

const pivotRadius = 1.56, ringRadius = 1.85, crankLength = .30, linkLength = .36
const tau = 2 * Math.PI

// Solve the triangle formed by the fixed vane spindle, crank tip and moving ring pin.
// Both links retain their length throughout the travel of the regulating ring.
export function guideMechanism(opening: number) {
  const ringAngle = -.145 + .27 * Math.min(100, Math.max(0, opening)) / 100
  const pinX = ringRadius * Math.sin(ringAngle), pinZ = ringRadius * Math.cos(ringAngle) - pivotRadius
  const reach = Math.hypot(pinX, pinZ)
  const cosine = (reach * reach + crankLength ** 2 - linkLength ** 2) / (2 * reach * crankLength)
  const crankAngle = Math.atan2(pinX, pinZ) + Math.acos(Math.min(1, Math.max(-1, cosine)))
  return {ringAngle, crankAngle, crankX: crankLength * Math.sin(crankAngle), crankZ: crankLength * Math.cos(crankAngle), pinX, pinZ}
}

/**
 * Plant layout of the operating gear. `lift` raises the regulating ring, cranks, links and servomotors above the
 * spiral casing (longer vane stems, the ring on a support ring on the head cover); `floor` is the turbine pit floor
 * the servomotor brackets stand on; `mirror` turns the whole gear so the vanes swirl the water the way the runner
 * turns; `servos` are the two servomotor stations; `closed` keeps every vane and the whole ring (no cut quadrant).
 */
export type DistributorLayout = { lift?: number; floor?: number; mirror?: boolean; servos?: readonly [number, number]; closed?: boolean }

export function buildDistributor(parent: Group, metal: (color: string) => Material, layout: DistributorLayout = {}) {
  const whole = !!layout.closed, open = whole ? 0 : .71, arc = whole ? tau : tau - 1.42
  const lift = layout.lift ?? 0, servos = layout.servos ?? [-.4, 1.86], floor = layout.floor
  const plant = lift > 0 // plant proportions: detailed levers, servomotors and their brackets
  const tagged = (mesh: Mesh, id: ComponentId) => { mesh.userData.component = id; return mesh }
  const host = layout.mirror ? new Group() : parent
  if (host !== parent) { host.scale.x = -1; parent.add(host) }
  const ring = new Group()
  ring.position.y = lift
  host.add(ring)
  const flange = new LatheGeometry([
    new Vector2(1.75, 1.83), new Vector2(1.92, 1.83), new Vector2(1.92, 1.89),
    new Vector2(1.88, 1.92), new Vector2(1.75, 1.92), new Vector2(1.75, 1.83),
  ], 96, open, arc)
  ring.add(tagged(new Mesh(flange, metal('#786149')), 'regulating-ring'))
  // The raised ring slides on a support ring bolted to the head cover rim.
  if (lift > 0) host.add(tagged(new Mesh(new LatheGeometry([[1.72, 1.83], [1.92, 1.83], [1.92, 1.83 + lift], [1.72, 1.83 + lift], [1.72, 1.83]]
    .map(([r, y]) => new Vector2(r, y)), 96, open, arc), metal('#4f606b')), 'regulating-ring'))
  const stations = Array.from({length:20}, (_, i) => tau * i / 20).filter(a => whole || Math.cos(a) < .75)
  function instances(geometry: BufferGeometry, color: string, count = stations.length) {
    const mesh = new InstancedMesh(geometry, metal(color), count)
    mesh.frustumCulled = false
    host.add(mesh)
    return mesh
  }
  const airfoil = new Shape()
  airfoil.moveTo(0,-.16)
  airfoil.bezierCurveTo(.097,-.16,.099,.14,.014,.43)
  airfoil.bezierCurveTo(-.012,.48,-.060,.16,-.065,-.045)
  airfoil.quadraticCurveTo(-.064,-.16,0,-.16)
  const vaneGeometry = new ExtrudeGeometry(airfoil, {depth:.56, bevelEnabled:true, bevelSize:.013, bevelThickness:.012, bevelSegments:2, curveSegments:8})
  vaneGeometry.rotateX(-Math.PI / 2).translate(0,-.28,0)
  const vanes = instances(vaneGeometry, '#82989e')
  const spindles = instances(new CylinderGeometry(.055,.066,.94+lift,18), '#53646b')
  // Plant: each crank is a flat forged lever, wide at the vane stem and tapering to the link pin (unit length, scaled).
  const lever = new Shape([new Vector2(-.075,-.5), new Vector2(.075,-.5), new Vector2(.055,.5), new Vector2(-.055,.5)])
  const cranks = instances(plant ? new ExtrudeGeometry(lever, {depth:.06, bevelEnabled:false}).rotateY(Math.PI/2).translate(-.03,0,0)
    : new CylinderGeometry(.054,.079,1,10), '#a48a60')
  const links = instances(new CylinderGeometry(.043,.043,1,10), '#93a5a7')
  const bushes = instances(new CylinderGeometry(.076,.078,.073,24), '#775e40', stations.length*3)
  const nuts = instances(new CylinderGeometry(.045,.046,.037,6), '#c1c8bc', stations.length*3)
  const barrels = instances(new CylinderGeometry(.137,.137,1,32), '#5b6d79', 2)
  const rods = instances(new CylinderGeometry(.068,.068,1,24), '#b4c5c8', 2)
  barrels.name='Guide servomotor barrels';rods.name='Guide servomotor rods'
  const clevises = instances(new CylinderGeometry(.12,.12,.11,22), '#817669', 4)
  const collars = instances(new CylinderGeometry(.15,.15,.08,32), '#baa380', 2)
  // Plant servomotor barrels (.85 m): head and rear covers drawn together by four tie rods with nuts.
  const dressing = plant ? instances(joined([
    ...[-1, 1].map(s => new CylinderGeometry(.17, .17, .07, 32).translate(0, s * .39, 0)),
    ...[[1, 1], [1, -1], [-1, 1], [-1, -1]].flatMap(([x, z]) => [new CylinderGeometry(.014, .014, .9, 8).translate(x * .112, 0, z * .112),
      ...[-1, 1].map(s => hex(.026, .025).translate(x * .112, s * .4375, z * .112))]),
  ]), '#5b6d79', 2) : null
  const pose = new Object3D(), up = new Vector3(0,1,0)
  const pivot = new Vector3(), tip = new Vector3(), pin = new Vector3(), end = new Vector3(), axis = new Vector3()
  function place(batch: InstancedMesh, i: number, point: Vector3, yaw = 0) {
    pose.position.copy(point); pose.rotation.set(0,yaw,0); pose.scale.set(1,1,1)
    pose.updateMatrix(); batch.setMatrixAt(i,pose.matrix)
  }
  function span(batch: InstancedMesh, i: number, a: Vector3, b: Vector3) {
    axis.subVectors(b,a)
    pose.scale.set(1,axis.length(),1); pose.position.copy(a).lerp(b,.5)
    pose.quaternion.setFromUnitVectors(up,axis.normalize())
    pose.updateMatrix(); batch.setMatrixAt(i,pose.matrix)
  }
  function radial(out: Vector3, angle: number, x: number, y: number, z: number) {
    return out.set(x*Math.cos(angle)+z*Math.sin(angle),y,-x*Math.sin(angle)+z*Math.cos(angle))
  }
  const brackets=instances(new BoxGeometry(1,1,1),'#4f606b',plant?2:6)
  const footBolts=instances(new CylinderGeometry(.045,.047,.072,6),'#aaa28c',8)
  for (const [id, list] of [['guide-vanes', [vanes, spindles]], ['gate-linkage', [cranks, links, bushes, nuts]],
    ['guide-vane-servomotors', [barrels, rods, clevises, collars, brackets, footBolts, ...(dressing ? [dressing] : [])]]] as const)
    for (const mesh of list) tagged(mesh, id)
  const fork: BufferGeometry[] = [], pins: BufferGeometry[] = []
  for(let i=0;i<2;i++){
    const a=servos[i]
    function support(j:number,x:number,y:number,z:number,w:number,h:number,d:number){
      radial(pose.position,a,x,y,z);pose.rotation.set(0,a,0);pose.scale.set(w,h,d)
      pose.updateMatrix();brackets.setMatrixAt(plant?i:i*3+j,pose.matrix)
    }
    // Compact unit: brackets on the casing beside the stay ring. Plant: a base plate on the pit floor carrying a
    // fork pedestal whose upper and lower plates take the servomotor's vertical trunnion pin.
    const base=floor===undefined ? 1.51 : floor+.065, lugFoot=floor===undefined ? 1.525 : floor+.08, lugTop=1.915+lift
    support(0,-1.32,base,2.05,1.13,.13,.42)
    if(plant){
      const top=base+.065, px=-1.65, py=1.925+lift, pz=2.05, turn=new Matrix4().makeRotationY(a)
      const tongue=new Shape();tongue.moveTo(0,-.1);tongue.lineTo(-.235,-.1);tongue.lineTo(-.235,.1);tongue.lineTo(0,.1);tongue.absarc(0,0,.1,Math.PI/2,-Math.PI/2,true)
      const web=new Shape([new Vector2(-1.855,top),new Vector2(-1.855,py-.06),new Vector2(-1.7,py-.06)])
      fork.push(...[py-.075,py+.075].map(y=>plate(tongue,.03,.004,12).rotateX(Math.PI/2).translate(px,y,pz)),
        new BoxGeometry(.03,py+.09-top,.2).translate(-1.87,(top+py+.09)/2,pz),
        ...[-1,1].map(s=>plate(web,.02,0).translate(0,0,pz+s*.085)))
      pins.push(new CylinderGeometry(.04,.04,.22,12).translate(px,py,pz),...[-1,1].map(s=>hex(.06,.025).translate(px,py+s*.1025,pz)))
      for(const g of fork.slice(-5))g.applyMatrix4(turn)
      for(const g of pins.slice(-3))g.applyMatrix4(turn)
    } else for(const [j,z] of [1.89,2.21].entries())support(j+1,-1.65,(lugFoot+lugTop)/2,z,.27,lugTop-lugFoot,.10)
    for(let j=0;j<4;j++){
      radial(pin,a,-1.32+(j%2?.45:-.45),base+.09,2.05+(j<2?.14:-.14))
      place(footBolts,i*4+j,pin,a)
    }
    const drop=floor===undefined ? [1.66,1.42,1.37] : [floor+.1,floor+.04,floor-.03]
    for(let j=0;j<2;j++){
      const offset=j*.081
      const points=[[-1.50,2.04+lift,2.02+offset],[-1.63,2.18+lift,1.9+offset],[-1.92,2.09+lift,1.88+offset],
        [-1.99,drop[0],1.94+offset],[-1.91,drop[1],2.06+offset],[-.91,drop[2],2.15+offset]]
      const hose=new CatmullRomCurve3(points.map(([x,y,z])=>radial(new Vector3(),a,x,y,z)))
      host.add(tagged(new Mesh(new TubeGeometry(hose,22,.022,8,false),metal('#353e40')),'guide-vane-servomotors'))
    }
  }
  if (plant) {
    host.add(tagged(new Mesh(joined(fork), metal('#4f606b')), 'guide-vane-servomotors'))
    host.add(tagged(new Mesh(joined(pins), metal('#aaa28c')), 'guide-vane-servomotors'))
  }
  // Plant cranks lie flat: their thickness stays vertical whichever way they point.
  const flat = new Matrix4(), side = new Vector3(), mid = new Vector3()
  function spanFlat(batch: InstancedMesh, i: number, a: Vector3, b: Vector3) {
    axis.subVectors(b,a); const length = axis.length(); axis.normalize()
    side.crossVectors(up,axis)
    flat.makeBasis(up, axis.multiplyScalar(length), side).setPosition(mid.copy(a).lerp(b,.5))
    batch.setMatrixAt(i,flat)
  }
  let lastOpening = NaN
  return function setOpening(measured: number|null) {
    const opening = measured ?? 50
    if (opening === lastOpening) return
    lastOpening = opening
    const {ringAngle,crankAngle,crankX,crankZ,pinX,pinZ} = guideMechanism(opening)
    ring.rotation.y = ringAngle
    const top = 1.99 + lift
    stations.forEach((a,i) => {
      radial(pivot,a,0,1.32,pivotRadius)
      place(vanes,i,pivot,a+crankAngle-.05)
      pivot.y=1.52+lift/2; place(spindles,i,pivot)
      pivot.y=top
      radial(tip,a,crankX,top,pivotRadius+crankZ)
      radial(pin,a,pinX,top,pivotRadius+pinZ)
      if (plant) spanFlat(cranks,i,pivot,tip); else span(cranks,i,pivot,tip)
      span(links,i,tip,pin)
      const joints=[pivot,tip,pin]
      joints.forEach((joint,j) => {
        place(bushes,3*i+j,joint)
        joint.y+=.052; place(nuts,3*i+j,joint,a); joint.y-=.052
      })
    })
    for (let i=0;i<2;i++) {
      const a = servos[i]
      radial(pivot,a,-1.65,1.925+lift,2.05)
      radial(pin,a,pinX,1.925+lift,pivotRadius+pinZ)
      end.subVectors(pin,pivot).normalize().multiplyScalar(.85).add(pivot)
      span(barrels,i,pivot,end); span(rods,i,end,pin)
      place(clevises,2*i,pivot,a); place(clevises,2*i+1,pin,a)
      pose.position.copy(end);pose.scale.set(1,1,1)
      pose.quaternion.setFromUnitVectors(up,axis.subVectors(pin,pivot).normalize())
      pose.updateMatrix();collars.setMatrixAt(i,pose.matrix)
      if (dressing) { pose.position.copy(pivot).lerp(end,.5); pose.updateMatrix(); dressing.setMatrixAt(i,pose.matrix) }
    }
    for (const batch of [vanes,spindles,cranks,links,bushes,nuts,barrels,rods,clevises,collars,...(dressing?[dressing]:[])]) batch.instanceMatrix.needsUpdate=true
  }
}
