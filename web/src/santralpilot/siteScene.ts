import {
  BoxGeometry, Color, CanvasTexture, DoubleSide, PlaneGeometry, TextureLoader, RepeatWrapping, SRGBColorSpace, PCFSoftShadowMap, TorusGeometry, CylinderGeometry, DirectionalLight, Group,
  HemisphereLight, Mesh, MeshStandardMaterial, PerspectiveCamera, Scene, Vector3,
  WebGLRenderer, type BufferGeometry,
} from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import pineCrown from '../plants/hydro/media/surfaces/pine-crown.webp'
import grass from '../plants/hydro/media/surfaces/woodland-ground.webp'
import cement from '../plants/hydro/media/surfaces/concrete-color.webp'
import gravel from '../plants/hydro/media/surfaces/bank-gravel.webp'
import rock from '../plants/hydro/media/surfaces/bedrock-color.webp'
import water from '../plants/hydro/media/reservoir-water.webp'
import type { SiteId } from './caseSites'

type Point = [number, number, number]
const steel = '#b9c9cf', frame = '#364957', blue = '#3078ab', gold = '#ffa925'
const concrete = '#b6b7ab', teal = '#139893', road = '#505d66'

// Sectioned teaching models, in arbitrary units. No surveyed dimensions.
function build(site: SiteId, repaint:()=>void) {
  const root = new Group()
  const observation = new Group()
  root.add(observation)
  const materials = new Map<string,MeshStandardMaterial>()
  function surface(key:string,url:string,repeat:number,tint:string) {
    const map = new TextureLoader().load(url,repaint)
    map.wrapS=map.wrapT=RepeatWrapping
    map.repeat.set(repeat,repeat)
    map.colorSpace=SRGBColorSpace
    map.anisotropy=4
    materials.set(key,new MeshStandardMaterial({map,color:tint,roughness:.85}))
  }
  surface('#74906a',grass,9,'#96b98d')
  surface(concrete,cement,3,'#dedfdf')
  surface(road,gravel,1,'#656874')
  surface('#a38465',rock,1,'#e5c9a5')
  if(site==='basin'||site==='upstream') surface('#348eb4',water,2,'#7fc7e4')
  const wheel = new TorusGeometry(.4,.045,8,24)
  const cube = new BoxGeometry()
  const tube = new CylinderGeometry(1,1,1,28)
  const plane = new PlaneGeometry()
  const foliage = new TextureLoader().load(pineCrown,repaint)
  foliage.colorSpace=SRGBColorSpace
  foliage.repeat.x=.5
  materials.set('crown',new MeshStandardMaterial({map:foliage,alphaTest:.34,side:DoubleSide,roughness:1}))
  materials.set(steel,new MeshStandardMaterial({color:steel,metalness:.28,roughness:.38}))
  function plate(text:string,x:number,y:number,z:number,w:number) {
    const canvas=document.createElement('canvas')
    canvas.width=384
    canvas.height=112
    const pen=canvas.getContext('2d')!
    pen.fillStyle='#142839'
    pen.fillRect(0,0,384,112)
    pen.strokeStyle='#afbdc1'
    pen.lineWidth=8
    pen.strokeRect(4,4,376,104)
    pen.fillStyle='#effcff'
    pen.font='bold 72px sans-serif'
    pen.textAlign='center'
    pen.fillText(text,192,82,350)
    const map=new CanvasTexture(canvas)
    map.colorSpace=SRGBColorSpace
    map.anisotropy=4
    materials.set(text,new MeshStandardMaterial({map,roughness:.68}))
    return part(plane,text,x,y,z,w,w*112/384,1)
  }
  function part(geo: BufferGeometry, color:string, x:number,y:number,z:number,w:number,h:number,d:number) {
    if (!materials.has(color)) materials.set(color, new MeshStandardMaterial({color,roughness:.76}))
    const mesh = new Mesh(geo,materials.get(color))
    mesh.scale.set(w,h,d)
    mesh.position.set(x,y,z)
    mesh.castShadow = mesh.receiveShadow = true
    root.add(mesh)
    return mesh
  }
  function box(c:string,x:number,y:number,z:number,w:number,h:number,d:number) {
    return part(cube,c,x,y,z,w,h,d)
  }
  function drum(c:string,x:number,y:number,z:number,r:number,h:number) {
    return part(tube,c,x,y,z,r,h,r)
  }
  function pipe(c:string,from:Point,to:Point,r:number) {
    const a = new Vector3(...from), b = new Vector3(...to)
    const mid = a.clone().lerp(b,.5)
    const mesh = drum(c,mid.x,mid.y,mid.z,r,a.distanceTo(b))
    mesh.quaternion.setFromUnitVectors(new Vector3(0,1,0),b.sub(a).normalize())
    return mesh
  }
  function building(x:number,z:number) {
    box('#d3d6cd',x,1.4,z,5,2.8,3.6)
    box(blue,x,2.9,z,5.4,.22,4)
    for(let i=-2;i<=2;i++) box(frame,x+i,1.7,z+1.81,.7,1,.08)
    for(let i=-2;i<=2;i+=.5) box(steel,x+i,3.03,z,.045,.05,3.96)
  }
  function rail(x:number,y:number,z:number,width:number) {
    for(let j=0;j<=width;j++) drum(gold,x+j,y+.45,z,.035,.9)
    for(const dy of [.45,.9]) pipe(gold,[x,y+dy,z],[x+width,y+dy,z],.035)
  }
  box('#445966',0,-.68,0,28,1,19)
  box('#74906a',0,-.1,0,28,.2,19)
  for(let i=0;i<110;i++){
    const x = (i*17.7 % 26)-13, z = (i*11.3 % 17)-8.5
    if(site==='route') {
      if(Math.abs(x)<11 && z>-5.5 && !(z>3 && Math.abs(x)<2.5)) continue
      if(x>3 && z<0) continue
    } else if(Math.abs(x)<10 && Math.abs(z)<7) continue
    if((site==='basin'||site==='upstream') && (Math.abs(x)<9 || (x<-7 && Math.abs(z+1)<3))) continue
    const h = 1.6+(i%7)*.34
    for(let tier=0;tier<3;tier++) {
      part(plane,'crown',x,h*.49,z,h*.67,h,1).rotation.y=tier*Math.PI/3+i
    }
  }
  let target:Point
  if (site==='well') {
    box(concrete,0,.09,0,19,.18,12)
    building(-5,-3)
    for (const x of [-1,2,5]) {
      drum(steel,x,2.3,-3,1.1,4.2)
      for (const y of [.6,3.9,4.4]) drum(frame,x,y,-3,1.13,.13)
      pipe(steel,[x,4.4,-3],[x,5,-3],.17)
      pipe(steel,[x,5,-3],[x,5,-1],.17)
    }
    pipe(steel,[-1,5,-1],[7,5,-1],.2)
    pipe(steel,[7,5,-1],[7,1.85,-1],.2)
    pipe(steel,[7,1.85,-1],[7,1.85,3],.2)
    pipe(steel,[-4,1.85,3],[7,1.85,3],.26)
    for(let i=-3;i<=7;i+=2){
      box(frame,i,.92,3,.18,1.55,.66)
      pipe(frame,[i-.08,1.85,3],[i+.08,1.85,3],.32)
    }
    drum(blue,-4,1.55,3,.43,2.8)
    for (const y of [.5,1.2,2.28,2.8]) drum(frame,-4,y,3,.57,.15)
    drum(gold,-4,3,3,.58,.13)
    pipe(gold,[-2.5,1.85,3],[-1.5,1.85,3],.44)
    drum(frame,-2,2.55,3,.12,.65)
    pipe(frame,[-2,2.98,2.85],[-2,2.98,3.15],.48)
    pipe('#f3f2df',[-2,2.98,3.15],[-2,2.98,3.17],.41)
    for(let i=0;i<=10;i++){
      const a=(i-5)*.42
      pipe(frame,[-2+.3*Math.sin(a),2.98+.3*Math.cos(a),3.19],[-2+.37*Math.sin(a),2.98+.37*Math.cos(a),3.19],.013)
    }
    plate('119 t/h',-2,2.83,3.19,.51)
    plate('J-01',-2,1.85,3.45,.8)
    pipe('#d1432f',[-2,2.98,3.2],[-1.8,3.14,3.2],.026)
    for(const x of [-2.53,-1.47]){
      pipe(frame,[x-.06,1.85,3],[x+.06,1.85,3],.49)
      for(let j=0;j<10;j++){
        const a=j*Math.PI/5, y=1.85+.415*Math.cos(a),z=3+.415*Math.sin(a)
        pipe(steel,[x-.09,y,z],[x+.09,y,z],.045)
      }
    }
    for(const x of [-4,4]) {
      drum(frame,x,2.53,3,.085,1.35)
      part(wheel,'#bd3522',x,3.24,3,1,1,1).rotation.x=Math.PI/2
      for(let j=0;j<3;j++) box('#bd3522',x,3.24,3,.82,.045,.04).rotation.y=j*Math.PI/3
    }
    for(const x of [-1,2,5]) {
      for(let k=0;k<9;k++) box(steel,x, .55+k*.41,-1.79,.52,.045,.06)
      for(const dx of [-.26,.26]) drum(steel,x+dx,2.25,-1.79,.045,4.1)
    }
    box(frame,2,.38,.2,10,.25,1.7)
    rail(-3,.51,-.55,10)
    rail(-3,.51,.94,10)
    for(let j=0;j<4;j++) box(steel,-3.15-j*.29,.48-j*.09,.2,.29,.08,1.62)
    target=[-2,2.54,3.2]
  } else if (site==='route') {
    building(7,-5)
    const bend = (a:number, radius:number):Point => [radius*Math.sin(a),.085,3-radius*Math.cos(a)]
    // Straight approaches are tangent to the arc at both ends.
    const end = .95
    function edge(a: number,r:number):Point {
      const angle=Math.max(-end,Math.min(end,a))
      const [x,,z]=bend(angle,r)
      return [x+5*(a-angle)*Math.cos(angle),.13,z+5*Math.abs(a-angle)*Math.sin(end)]
    }
    for(let j=-55;j<=55;j++) {
      const a=j*.05, angle=Math.max(-end,Math.min(end,a))
      const [x,,z]=edge(a,5)
      const segment=box(road,x,.07,z,Math.abs(a)<=end?.334:.26,.12,2.45)
      segment.rotation.y=-angle
      if(j%5===0) box('#faefc7',x,.145,z,.64,.02,.075).rotation.y=-angle
      for (const r of [3.91,6.09]) {
        const [rx,,rz]=edge(a,r)
        box('#eee9cc',rx,.141,rz,.33,.018,.042).rotation.y=-angle
      }
      if(Math.abs(j)<14) {
        const [wx,,wz]=edge(a,3.63)
        const first=root.children.length
        box('#a38465',wx,.8,wz,.2,1.6,.32).rotation.y=-a
        for(const level of [.4,.8,1.2]) box('#928570',wx,level,wz,.205,.024,.34).rotation.y=-a
        box(concrete,wx,1.61,wz,.2,.09,.38).rotation.y=-a
        if(j%5===0) box('#d5c3a2',wx,.85,wz,.16,1.7,.42).rotation.y=-a
        observation.add(...root.children.slice(first))
      }
      const [rx,,rz]=edge(a,6.3)
      if(j%4===0) drum(steel,rx,.4,rz,.045,.78)
      box(steel,rx,.65,rz,.34,.16,.07).rotation.y=-angle
      if(j%10===0) box('#ffb245',rx,.76,rz,.1,.1,.1)
    }
    for(const x of [-3,0,3]) {
      const [sx,,sz]=edge(x*.17,6.5)
      drum(frame,sx,.99,sz,.04,1.95)
      box('#ffd055',sx,1.85,sz,.78,.65,.08)
      for(const d of [-1,1]) box(frame,sx,1.85+.12*d,sz+.055,.42,.11,.025).rotation.z=.6*d
    }
    // Survey span with no invented distance. Only the field layer shows it.
    const marks=root.children.length
    for(const z of [-.86,-3.18]) {
      drum('#ffbc2b',0,.49,z,.035,.72)
      drum('#fff4c6',0,.78,z,.06,.09)
    }
    for(let j=0;j<10;j++) box('#ffd350',0,.78,-.94-j*.23,.044,.044,.15)
    plate('? m',0,1.01,-2.04,1.1).rotation.y=Math.PI
    observation.add(...root.children.slice(marks))
    // The service compound sits beyond the bend, outside the carriageway.
    box(concrete,8,.04,-5,7,.08,5.5)
    target=[0,1.55,-.64]
  } else {
    const secondary=site==='basin'
    box('#348eb4',0,.03,-6.9,18,.15,5.1)
    box('#348eb4',0,.03,6.4,9,.15,6)
    box(concrete,0,1.05,-4.5,18,2.1,.9)
    box(concrete,0,.24,1.5,14,.48,6)
    for(const x of [-3,3]) {
      pipe(steel,[x,1.6,-4.3],[x,.68,.9],.73)
      for(let j=0;j<4;j++) pipe(frame,[x,1.53-j*.21,-4+j*1.2],[x,1.5-j*.21,-3.86+j*1.2],.79)
      drum(frame,x,.77,1.9,1.69,.55)
      drum(blue,x,1.65,1.9,1.48,1.38)
      drum(steel,x,2.36,1.9,1.59,.17)
      drum(x>0&&secondary?gold:teal,x,2.65,1.9,1.18,.47)
      drum(frame,x,3,1.9,.55,.26)
      for(let j=0;j<16;j++) {
        const a=j*Math.PI/8
        drum(frame,x+1.36*Math.cos(a),2.49,1.9+1.36*Math.sin(a),.065,.1)
      }
    }
    for(const x of [-6.7,6.7]) for(const z of [-1,4.2]) box(frame,x,2.7,z,.24,4.6,.24)
    for(const z of [-1,4.2]) box(steel,0,5,z,13.8,.22,.24)
    box(gold,-5,5.2,1.6,.54,.4,5.6)
    building(-10,-1)
    for(const x of [-3,3]) {
      for(let j=0;j<24;j++){
        const a=j*Math.PI/12
        box(steel,x+1.48*Math.cos(a),1.68,1.9+1.48*Math.sin(a),.085,1.15,.055).rotation.y=-a
      }
      pipe(steel,[x,1.1,2.9],[x,1.1,4.7],.44)
      pipe(steel,[x,1.1,4.7],[x,.1,5.4],.44)
      for(const side of [-1,1]) {
        const sx=x+side*1.98
        for(let j=0;j<5;j++) drum(gold,sx,1, j+.1,.033,1.1)
        for(const y of [.98,1.53]) pipe(gold,[sx,y,.1],[sx,y,4.1],.036)
      }
    }
    for(const x of [-6,0,6]) {
      box(frame,x,2.9,-4.5,.28,1.8,.54)
      box(blue,x,3.89,-4.5,.82,.42,.75)
    }
    rail(-8,2.1,-4.1,16)
    for(let j=-16;j<=16;j++) box(steel,j*.5,1.1,-3.99,.06,1.9,.12)
    for(const z of [-1,4.2]) {
      for(let j=-6;j<7;j++) box(frame,j,4.72,z,1.19,.064,.09).rotation.z=j%2?.46:-.46
      box(frame,0,4.45,z,13.6,.08,.13)
    }
    box('#6b8395',0,5.46,-.94,14,.14,1.95)
    box(concrete,0,2.45,-1,13.6,3.95,.18)
    for(let j=-6;j<=6;j++) box('#456875',j,3.56,-.89,.86,1.48,.06)
    for(const x of [-5.2,5.2]) rail(x-1,.5,4,2)
    plate(secondary?'B-01':'A-01',-3,1.88,3.48,1.36)
    plate(secondary?'B-02':'A-02',3,1.88,3.48,1.36)
    target=secondary?[3,2,1.9]:[-3,2,1.9]
  }
  return { root, target, observation, dispose() {
    for(const geometry of [cube,tube,plane,wheel]) geometry.dispose()
    materials.forEach(material => {material.map?.dispose();material.dispose()})
  } }
}

export function mountSiteScene(host:HTMLElement, site:SiteId, mark:(x:number,y:number)=>void) {
  const renderer = new WebGLRenderer({antialias:true})
  renderer.setPixelRatio(Math.min(1.6,devicePixelRatio))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type=PCFSoftShadowMap
  const scene = new Scene()
  scene.background = new Color('#172b41')
  let disposed=false
  const model = build(site,()=>{if(!disposed) render()})
  const focus = new Vector3(...model.target)
  const camera = new PerspectiveCamera(36,1,.1,160)
  const sun = new DirectionalLight('#ffedcf',2.5)
  sun.position.set(-10,24,12)
  sun.castShadow=true
  Object.assign(sun.shadow.camera,{left:-19,right:19,top:19,bottom:-19})
  sun.shadow.mapSize.set(1024,1024)
  sun.shadow.bias=-.0004
  scene.add(new HemisphereLight('#e3f2ff','#b6bfcc',1.8),sun,model.root)
  const controls=new OrbitControls(camera,renderer.domElement)
  controls.enablePan=false
  controls.maxPolarAngle=1.47
  controls.minDistance=3
  controls.maxDistance=72
  host.appendChild(renderer.domElement)
  let close=false
  function render() {
    renderer.render(scene,camera)
    const p=focus.clone().project(camera)
    mark((p.x+1)*50,(1-p.y)*50)
  }
  function frame(detail:boolean) {
    close=detail
    controls.target.copy(detail?focus:new Vector3(0,1,0))
    const distance= Math.max(1,1.45/camera.aspect)
    const offset=detail ? site==='well'?new Vector3(2,1.4,5):site==='route'?new Vector3(4.5,4.6,-6.8):new Vector3(site==='basin'?2.8:-2.8,3.2,7.2)
      : new Vector3(10,21,32)
    camera.position.copy(controls.target).addScaledVector(offset,distance)
    controls.update()
    render()
  }
  function resize() {
    if(!host.clientWidth || !host.clientHeight) return
    camera.aspect=host.clientWidth/host.clientHeight
    camera.updateProjectionMatrix()
    renderer.setSize(host.clientWidth,host.clientHeight)
    frame(close)
  }
  const observer = new ResizeObserver(resize)
  observer.observe(host)
  controls.addEventListener('change',render)
  resize()
  return { frame, setField(enabled:boolean) { model.observation.visible=enabled; render() }, rotate() {
    const offset=camera.position.clone().sub(controls.target).applyAxisAngle(new Vector3(0,1,0),.5)
    camera.position.copy(controls.target).add(offset)
    controls.update()
  }, dispose() {
    disposed=true
    observer.disconnect()
    controls.dispose()
    model.dispose()
    sun.shadow.dispose()
    renderer.dispose()
    renderer.domElement.remove()
  } }
}
