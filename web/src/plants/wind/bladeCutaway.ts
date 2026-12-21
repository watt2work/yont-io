import {
  BufferGeometry, CylinderGeometry, DataTexture, DoubleSide, ExtrudeGeometry, Float32BufferAttribute, Group, LinearFilter, LinearMipmapLinearFilter,
  MeshPhysicalMaterial, MeshStandardMaterial, Path, RepeatWrapping, RingGeometry, Shape, SRGBColorSpace, Vector3,
} from 'three'
import { BLADE_COLOURS, chordNode, profileAt, sectionFor, type BladeSectionId } from './bladeProfile'
import { addSolid, instances, pipe } from './machining'

type Point = (u:number,t:number)=>Vector3

// A stitched surface has its own normals at a sawn edge, while the moulded sides stay smooth.
function surface(cols:number, rows:number, point:Point, flip=false) {
  const xyz:number[]=[], uv:number[]=[], triangles:number[]=[]
  for(let row=0;row<=rows;row++) for(let col=0;col<=cols;col++) {
    const u=col/cols, v=row/rows, p=point(u,v)
    xyz.push(p.x,p.y,p.z); uv.push(p.x*2.4+p.y*.47, p.z*2.4+p.y*2.1)
    if(!row || !col)continue
    const d=row*(cols+1)+col, a=d-cols-2, b=a+1, c=d-1
    if(flip)triangles.push(a,c,b,b,c,d)
    else triangles.push(a,b,c,b,d,c)
  }
  const geo=new BufferGeometry()
  geo.setAttribute('position',new Float32BufferAttribute(xyz,3))
  geo.setAttribute('uv',new Float32BufferAttribute(uv,2))
  geo.setIndex(triangles);geo.computeVertexNormals()
  return geo
}

function compositeFinish(core:boolean) {
  const size=64, pixels=new Uint8Array(size*size*4)
  for(let y=0;y<size;y++) for(let x=0;x<size;x++) {
    const fibre=core ? Math.sin(x*1.2+Math.sin(y*.63)*1.9)*4+Math.cos(x*.4-y*.5)*4 :
      Math.cos((x+y)*Math.PI/4)*3+Math.cos((x-y)*Math.PI/4)*3
    const seam=core && (x%32<1 || (y+(x>=32 ? 16 : 0))%32<1) ? 15 : 0
    const n=(y*size+x)*4, gray=Math.round(239+fibre-seam)
    pixels.set([gray,gray,gray,255],n)
  }
  const map=new DataTexture(pixels,size,size)
  map.wrapS=map.wrapT=RepeatWrapping;map.colorSpace=SRGBColorSpace
  map.minFilter=LinearMipmapLinearFilter;map.magFilter=LinearFilter;map.generateMipmaps=true;map.needsUpdate=true
  return map
}

export function buildBladeCutaway(id:BladeSectionId) {
  // The hull (both shells, the upper's lid apart) in a group of its own: the layers control shows the structure alone.
  const station=sectionFor(id)!, root=new Group(), lid=new Group(), hull=new Group()
  root.name='blade-section-'+id; lid.name='removable-suction-shell'; hull.name='blade-skin';root.add(lid,hull)
  const gel=new MeshPhysicalMaterial({color:'#e7eae3',roughness:.31,clearcoat:.57,clearcoatRoughness:.23,side:DoubleSide})
  const fibre=new MeshStandardMaterial({color:BLADE_COLOURS.laminate,roughness:.65,map:compositeFinish(false),side:DoubleSide})
  const core=new MeshStandardMaterial({color:id==='root' ? BLADE_COLOURS.rootCore : BLADE_COLOURS.core,roughness:.76,map:id==='root' ? fibre.map : compositeFinish(true),side:DoubleSide})
  const spar=new MeshStandardMaterial({color:BLADE_COLOURS.spar,roughness:.39,map:fibre.map,side:DoubleSide})
  const web=new MeshStandardMaterial({color:BLADE_COLOURS.web,roughness:.6,map:fibre.map,side:DoubleSide})
  const flangeSteel=new MeshStandardMaterial({color:BLADE_COLOURS.flange,metalness:.8,roughness:.34,side:DoubleSide})
  const adhesive=new MeshStandardMaterial({color:'#ad7848',roughness:.50,side:DoubleSide})
  const steel=new MeshStandardMaterial({color:BLADE_COLOURS.insert,metalness:.82,roughness:.28,side:DoubleSide})
  const darkSteel=new MeshStandardMaterial({color:'#4e595d',metalness:.78,roughness:.41,side:DoubleSide})
  const copper=new MeshStandardMaterial({color:BLADE_COLOURS.copper,metalness:.71,roughness:.28})
  const front=profileAt(station.span), rear=profileAt(station.span+station.length)
  const z0=station.length*.47
  const isRoot=id==='root'
  // Sections are chord-aligned for inspection. The aft rim retains the local taper and twist.
  function skin(u:number, upper:boolean, t:number, depth:number) {
    const chord=front.chord+(rear.chord-front.chord)*t
    const axis=front.axis+(rear.axis-front.axis)*t
    const raw=front.height(u,upper)*(1-t)+rear.height(u,upper)*t
    const x=(u-.5)*chord*(1-(isRoot ? .13 : .027)*depth), y=raw*(1-(isRoot ? .13 : .18)*depth)
    const twist=(rear.twist-front.twist)*Math.PI/180*t, pivot=(axis-.5)*chord
    return new Vector3(pivot+(x-pivot)*Math.cos(twist)-y*Math.sin(twist), (x-pivot)*Math.sin(twist)+y*Math.cos(twist),z0-station.length*t)
  }
  function shell(parent:Group,upper:boolean,start:number,end:number,left=0,right=1) {
    const span=(t:number)=>start+(end-start)*t
    const edge=(u:number)=>left+(right-left)*chordNode(u*40,40)
    addSolid(parent,surface(40,4,(u,t)=>skin(edge(u),upper,span(t),0),!upper),gel)
    addSolid(parent,surface(40,4,(u,t)=>skin(edge(u),upper,span(t),1),upper),fibre)
    const layers:readonly (readonly [number,number,MeshStandardMaterial])[]=isRoot
      ? [[0,.14,fibre],[.14,.32,core],[.32,.42,fibre],[.42,.65,core],[.65,.74,fibre],[.74,.91,core],[.91,1,fibre]]
      : [[0,.24,fibre],[.24,.79,core],[.79,1,fibre]]
    for(const [a,b,finish] of layers) {
      for(const t of [start,end])
        addSolid(parent,surface(40,1,(u,d)=>skin(edge(u),upper,t,a+(b-a)*d),upper===(t===end)),finish)
    }
    for(const u of [left,right])
      addSolid(parent,surface(1,4,(depth,t)=>skin(u,upper,span(t),depth)),fibre)
  }
  shell(hull,false,0,1)
  const left=isRoot ? .05 : .125, right=isRoot ? .95 : .885
  shell(hull,true,0,.072)
  shell(hull,true,.072,.81,0,left)
  shell(hull,true,.072,.81,right,1)
  shell(lid,true,.072,.81,left,right)
  shell(hull,true,.81,1)
  const frontPoint=(u:number,upper:boolean,depth=0)=>skin(u,upper,0,depth)
  let anchors:Vector3[]
  if(isRoot) {
    const radius=front.chord/2, boltRadius=radius*.934, count=40
    const flange=new Shape();flange.absarc(0,0,radius*1.012,0,Math.PI*2,false)
    const aperture=new Path();aperture.absarc(0,0,radius*.851,0,Math.PI*2,true);flange.holes.push(aperture)
    const center=(a:number)=>[boltRadius*Math.cos(a),boltRadius*Math.sin(a)] as const
    for(let i=0;i<count;i++) {
      const [x,y]=center(i*Math.PI*2/count),hole=new Path()
      hole.absarc(x,y,.060,0,Math.PI*2,true);flange.holes.push(hole)
    }
    addSolid(root,new ExtrudeGeometry(flange,{depth:.072,bevelEnabled:false,curveSegments:16}),flangeSteel,0,0,z0+.008)
    const sleeve=new CylinderGeometry(.071,.088,.59,16,1,true).rotateX(Math.PI/2)
    instances(root,sleeve,steel,count,(p,a)=>p.position.set(...center(a),z0-.28))
    const bore=new CylinderGeometry(.052,.052,.42,16,1,true).rotateX(Math.PI/2)
    instances(root,bore,darkSteel,count,(p,a)=>p.position.set(...center(a),z0-.13))
    instances(root,new RingGeometry(.054,.092,20),steel,count,(p,a)=>p.position.set(...center(a),z0+.082))
    const studs=16
    const studCenter=(i:number)=>center((i+22)*2*Math.PI/count)
    instances(root,new CylinderGeometry(.046,.046,.21,16).rotateX(Math.PI/2),steel,studs,(p,_a,i)=>p.position.set(...studCenter(i),z0+.16))
    instances(root,new CylinderGeometry(.082,.082,.063,6).rotateX(Math.PI/2),darkSteel,studs,(p,_a,i)=>p.position.set(...studCenter(i),z0+.13))
    instances(root,new RingGeometry(.042,.050,16),darkSteel,studs*4,(p,_a,i)=>p.position.set(...studCenter(Math.floor(i/4)),z0+.19+.015*(i%4)))
    anchors=[new Vector3(...center(7*Math.PI*2/count),z0-.18),skin(.38,false,.18,.82),new Vector3(...center(35*Math.PI*2/count),z0+.14)]
  } else {
    // The shear webs bridge the two spar caps. Each panel exposes its core between bonded skins.
    const atHeight=(u:number,t:number,h:number)=>skin(u,false,t,1).lerp(skin(u,true,t,1),h)
    for(const u of [.31,.53]) {
      const width=.009
      for(const dx of [-width,width]) addSolid(root,surface(1,5,(h,t)=>atHeight(u+dx,t,.065+h*.87)),web)
      for(const t of [0,1]) addSolid(root,surface(2,1,(x,h)=>atHeight(u+(2*x-1)*width,t,.065+h*.87)),core)
      for(const h of [.067,.933]) for(const dx of [-width,width]) {
        const ends=[0,.5,1].map(t=>atHeight(u+dx,t,h).toArray())
        addSolid(root,pipe(ends,.019),adhesive)
      }
    }
    for(const top of [false,true]) {
      const h=top ? .936 : .064, outer=top ? 1 : 0
      const cap=(u:number,t:number,d:number)=>atHeight(.273+.298*u,t,h+(outer-h)*d)
      addSolid(root,surface(14,5,(u,t)=>cap(u,t,0),top),spar)
      addSolid(root,surface(14,5,(u,t)=>cap(u,t,1),!top),spar)
      for(const t of [0,1])addSolid(root,surface(14,2,(u,d)=>cap(u,t,d)),spar)
      for(const u of [0,1])addSolid(root,surface(2,5,(d,t)=>cap(u,t,d)),spar)
      for(const d of [.32,.66])addSolid(root,surface(12,1,(u,dy)=>cap(u,-.0008,d+dy*.037)),fibre)
    }
    const wirePath=[0,.26,.52,.78,1].map(t=>atHeight(.682,t,.13))
    addSolid(root,pipe(wirePath.map(v=>v.toArray()),.020),copper)
    // Strands follow the cable centreline and the crimp ferrules enclose its ends.
    for(let strand=0;strand<4;strand++) {
      const points=Array.from({length:47},(_,i)=>{
        const t=i/46, a=2*Math.PI*(strand/4+6*t), v=atHeight(.682,t,.13)
        return v.add(new Vector3(.017*Math.cos(a),.017*Math.sin(a),0)).toArray()
      })
      addSolid(root,pipe(points,.005,46),copper)
    }
    for(const t of [.026,.965]) {
      const a=atHeight(.682,t,.13), b=atHeight(.682,t+.028,.13)
      addSolid(root,pipe([a.toArray(),a.clone().lerp(b,.5).toArray(),b.toArray()],.029,4),steel)
    }
    for(const t of [.09,.46,.81]) {
      const foot=atHeight(.682,t,0),wire=atHeight(.682,t,.13)
      addSolid(root,pipe([foot.clone().add(new Vector3(-.057,0,0)).toArray(),wire.clone().add(new Vector3(0,.025,0)).toArray(),foot.clone().add(new Vector3(.057,0,0)).toArray()],.014,10),steel)
    }
    anchors=[atHeight(.31,0,.47),atHeight(.45,0,.962),id==='outer' ? atHeight(.682,.17,.13) : frontPoint(.78,false,.53)]
  }
  const outline:Vector3[]=[]
  for(const t of [0,1]) for(const upper of [true,false])
    for(let i=0;i<=32;i++)outline.push(skin(chordNode(i),upper,t,0))
  if(isRoot)for(let i=0;i<40;i++) {
    const a=i*Math.PI/20
    outline.push(new Vector3(front.chord*.506*Math.cos(a),front.chord*.506*Math.sin(a),z0+.26))
  }
  const pitchAxis=(front.axis-.5)*front.chord
  function setPitch(degrees:number) {
    const angle=degrees*Math.PI/180, c=Math.cos(angle), s=Math.sin(angle)
    root.rotation.z=angle
    root.position.set(pitchAxis*(1-c),-pitchAxis*s,0)
    const bottom=outline.reduce((min,p)=>Math.min(min,(p.x-pitchAxis)*s+p.y*c),Infinity)
    return bottom-(isRoot ? .09 : .055)
  }
  const cameraRight=new Vector3(),cameraUp=new Vector3(),delta=new Vector3()
  // Fit the full perimeter in perspective, including the nearest rim of the section.
  function viewDistance(target:Vector3,back:Vector3,aspect:number,fov:number) {
    root.updateWorldMatrix(true,false)
    cameraRight.set(back.z,0,-back.x).normalize()
    if(cameraRight.lengthSq()===0)cameraRight.set(1,0,0)
    cameraUp.crossVectors(back,cameraRight).normalize()
    const tan=Math.tan(fov*Math.PI/360)*.84
    let distance=0
    for(const point of outline) {
      delta.copy(point).applyMatrix4(root.matrixWorld).sub(target)
      const halfView=Math.max(Math.abs(delta.dot(cameraRight))/aspect,Math.abs(delta.dot(cameraUp)))
      distance=Math.max(distance,delta.dot(back)+halfView/tan)
    }
    return distance
  }
  return {root,lid,hull,anchors,setPitch,viewDistance,outline,pitchAxis,center:new Vector3(0,0,-.12),chord:front.chord}
}
