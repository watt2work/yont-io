import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import type { Plant } from '../1-equipment'

/** Generic cutaways with a common normalized envelope for the inspection camera. */
export function equipmentView(canvas: HTMLCanvasElement, plant: Plant, station: boolean) {
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true })
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  const scene = new THREE.Scene()
  const studio = new RoomEnvironment()
  const generator = new THREE.PMREMGenerator(renderer)
  const reflection = generator.fromScene(studio)
  studio.dispose()
  generator.dispose()
  scene.environment = reflection.texture
  const camera = new THREE.PerspectiveCamera(33, 1, .025, 50)
  const controls = new OrbitControls(camera, canvas)
  controls.mouseButtons = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.ROTATE, RIGHT: THREE.MOUSE.ROTATE }
  controls.minDistance = .4
  controls.maxDistance = 9
  const shell = new THREE.Group()
  scene.add(shell)
  const cube = new THREE.BoxGeometry()
  const cylinder = new THREE.CylinderGeometry(.5,.5,1,24)
  const tones = new Map<number, THREE.MeshStandardMaterial>()
  let zone = -1
  function part(x:number,y:number,z:number,w:number,h:number,d:number,color:number,round=false,parent=shell) {
    if (!tones.has(color)) tones.set(color,new THREE.MeshStandardMaterial({color, metalness:.48, roughness:.38}))
    const mesh=new THREE.Mesh(round?cylinder:cube,tones.get(color))
    mesh.userData.zone=zone
    mesh.position.set(x,y,z); mesh.scale.set(w,h,d); parent.add(mesh)
    return mesh
  }
  const metal=0xabb9c1, graphite=0x202e39, copper=0xba744c, porcelain=0x8e6859, teal=0x297966
  const door=new THREE.Group()
  door.position.set(-1,0,.36)
  shell.add(door)
  part(0,0,-.34,2,1.58,.06,metal)
  for(const side of [-1,1]){
    part(side,0,0,.045,1.62,.72,metal)
    part(0,side*.8,0,2.04,.045,.72,metal)
    part(side*.82,-.92,0,.14,.23,.45,graphite)
  }
  part(1,0,0,2,1.58,.045,0xafc0c3,false,door)
  part(1.88,.02,.049,.042,.32,.065,graphite,false,door)
  for(let i=0;i<13;i++)part(.55+i*.075,-.48,.026,.042,.24,.012,graphite,false,door)
  const plates: THREE.Mesh<THREE.PlaneGeometry, THREE.MeshBasicMaterial>[] = []
  function plate(text: string, x: number, y: number, z: number, width: number) {
    const sheet=document.createElement('canvas')
    sheet.width=512;sheet.height=80
    const ink=sheet.getContext('2d')
    if(!ink)return
    ink.fillStyle='#20343b';ink.fillRect(0,0,512,80)
    ink.fillStyle='#9fe1ce';ink.fillRect(0,0,8,80)
    ink.fillStyle='#f3f5f3';ink.font='bold 45px Consolas, monospace';ink.fillText(text,20,55)
    const map=new THREE.CanvasTexture(sheet)
    map.colorSpace=THREE.SRGBColorSpace
    const label=new THREE.Mesh(new THREE.PlaneGeometry(width,width*80/512),new THREE.MeshBasicMaterial({map}))
    label.userData.zone=zone
    label.position.set(x,y,z);shell.add(label);plates.push(label)
  }
  const centers: THREE.Vector3[]=[]
  if(!station){
    // MPPT input terminal bank, power stage and three-phase output.
    centers.push(new THREE.Vector3(-.58,-.25,0),new THREE.Vector3(.12,.28,0),new THREE.Vector3(.67,-.38,0))
    zone=0
    plate('DC / MPPT',-.58,.21,-.045,.57)
    zone=1
    plate('DC / AC',.33,.705,-.29,.61)
    zone=2
    plate('L1   L2   L3',.65,-.72,.13,.53)
    zone=0
    for(let i=0;i<6;i++){
      const x=-.85+i*.103
      part(x,.02,-.045,.05,.09,.035,graphite)
      for(let k=0;k<3;k++)part(x+.032,-.01+k*.028,-.046,.017,.008,.012,metal)
    }
    for(let i=0;i<3;i++){
      zone=2
      const x=.5+i*.15
      part(x,-.67,-.05,.059,.25,.059,graphite,true)
    }
    zone=0
    part(-.58,-.2,-.12,.68,.98,.12,teal)
    for(let i=0;i<plant.inverter.mppts;i++){
      const x=-.84+(i%5)*.126, y=-.55+Math.floor(i/5)*.24
      part(x,y,.01,.1,.13,.14,graphite)
      part(x,y,.09,.054,.056,.014,copper)
    }
    zone=1
    part(.35,.36,-.09,1.04,.63,.29,metal)
    for(let i=0;i<24;i++)part(-.13+i*.041,.36,.095,.016,.58,.12,graphite)
    for(let i=0;i<4;i++){
      const x=-.14+i*.15
      part(x,-.25,-.02,.115,.38,.115,graphite,true)
      part(x,-.053,-.02,.112,.016,.112,metal,true)
    }
    for(let i=0;i<3;i++){
      zone=2
      const x=.50+i*.15
      part(x,-.38,.01,.084,.55,.05,copper)
      part(x,-.55,.054,.12,.16,.09,graphite)
      part(x,-.55,.11,.054,.054,.015,metal)
    }
  }else{
    centers.push(new THREE.Vector3(-.61,.2,0),new THREE.Vector3(-.35,-.34,0),new THREE.Vector3(.56,.02,0))
    zone=0
    plate(plant.transformer.hvKV+' kV',-.44,.61,-.29,.73)
    zone=1
    plate(plant.transformer.ratedKVA+' kVA',-.43,-.63,.23,.67)
    part(-.43,-.26,-.06,.96,.74,.45,0x60746f)
    for(let i=0;i<17;i++)part(-.87+i*.055,-.29,.19,.021,.59,.19,metal)
    for(let i=0;i<3;i++){
      zone=0
      const x=-.73+i*.27
      part(x,.25,-.06,.085,.34,.085,copper,true)
      for(let j=0;j<4;j++)part(x,.14+j*.065,-.06,.15,.029,.15,porcelain,true)
    }
    for(let i=0;i<3;i++){
      zone=2
      const x=.24+i*.265
      part(x,0,0,.255,1.32,.48,0x667e83)
      part(x,.31,.251,.19,.21,.028,graphite)
      part(x,-.16,.27,.048,.22,.045,metal)
    }
  }
  zone=-1
  for(const x of [-.94,.94])for(const y of [-.72,.72]){
    const screw=part(x,y,-.28,.052,.028,.052,metal,true)
    screw.rotation.x=Math.PI/2
    part(x,y,-.262,.027,.006,.005,graphite)
  }
  door.rotation.y=-1.85
  const draw=()=>renderer.render(scene,camera)
  controls.addEventListener('change',draw)
  let active=-1
  function focus(index:number){
    active=index
    const center=centers[index]??new THREE.Vector3(-.31,0,.15)
    controls.target.copy(center)
    const distance=index<0?4.85:1.45
    camera.position.copy(center).addScaledVector(new THREE.Vector3(.24,.17,1),distance/Math.min(1,camera.aspect/1.35))
    controls.update();draw()
  }
  const resize=()=>{
    const w=canvas.clientWidth,h=canvas.clientHeight
    if(!w||!h)return
    renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();focus(active)
  }
  const observer=new ResizeObserver(resize)
  observer.observe(canvas);resize()
  function zoneAt(event:MouseEvent){
    const rect=canvas.getBoundingClientRect()
    const ray=new THREE.Raycaster()
    ray.setFromCamera(new THREE.Vector2(2*(event.clientX-rect.left)/rect.width-1,1-2*(event.clientY-rect.top)/rect.height),camera)
    return ray.intersectObject(shell,true)[0]?.object.userData.zone as number | undefined
  }
  return {focus, zoneAt, setOpen(open:boolean){door.rotation.y=open?-1.85:0;focus(-1)},dispose(){
    observer.disconnect();controls.dispose();cube.dispose();cylinder.dispose();for(const material of tones.values()) material.dispose()
    for(const label of plates){label.material.map?.dispose();label.material.dispose();label.geometry.dispose()}
    reflection.dispose();renderer.dispose();renderer.forceContextLoss()
  }}
}
