import { BoxGeometry, BufferGeometry, CylinderGeometry, DoubleSide, Float32BufferAttribute, Group, Mesh, MeshLambertMaterial, MeshStandardMaterial, SRGBColorSpace, TextureLoader, Vector3 } from 'three'
import exterior from './media/exterior.webp'
import { concreteMaterial, projectSurface } from './civilMaterials'
import { channel, spillBayOffsets } from './stationWater'

type Shape = (layer: 'water' | 'buildings' | 'equipment', kind: 'box' | 'cylinder', color: string,
  x: number, y: number, z: number, w: number, h: number, d: number, rx?: number, ry?: number, rz?: number) => void

type Point = [number,number,number]
type Pixel = [number,number]

// Model coordinates of the illustrative turbine hall, shared by Atlas and the C01 cutaway.
export const hydroHall = { x: 4, z: 2, width: 50, depth: 26, height: 16.9 }

// Register exterior-photo corners on the physical faces. A small subdivided grid follows
// perspective in the source photograph without adding a second set of wall textures.
function surface(group: Group, material: MeshLambertMaterial, corners: Point[], photo: Pixel[]) {
  const positions:number[]=[], uv:number[]=[], indices:number[]=[]
  const columns=8, rows=4
  for(let j=0;j<=rows;j++) {
    const v=j/rows
    for(let i=0;i<=columns;i++) {
      const u=i/columns, weights=[(1-u)*(1-v),u*(1-v),u*v,(1-u)*v]
      for(let axis=0;axis<3;axis++) positions.push(corners.reduce((sum,p,k)=>sum+p[axis]*weights[k],0))
      uv.push(photo.reduce((sum,p,k)=>sum+p[0]*weights[k],0)/1050,1-photo.reduce((sum,p,k)=>sum+p[1]*weights[k],0)/591)
      if(i<columns && j<rows){const a=j*(columns+1)+i;indices.push(a,a+columns+1,a+1,a+1,a+columns+1,a+columns+2)}
    }
  }
  const geometry=new BufferGeometry()
  geometry.setAttribute('position',new Float32BufferAttribute(positions,3));geometry.setAttribute('uv',new Float32BufferAttribute(uv,2))
  geometry.setIndex(indices);geometry.computeVertexNormals()
  const mesh=new Mesh(geometry,material)
  mesh.receiveShadow=true;mesh.castShadow=true;group.add(mesh)
}

function addFacade(group:Group,repaint?:()=>void) {
  const material=new MeshLambertMaterial({color:'#ffffff',side:DoubleSide})
  let disposed=false
  material.addEventListener('dispose',()=>{disposed=true})
  const map=new TextureLoader().load(exterior,()=>{if(!disposed) repaint?.()})
  map.colorSpace=SRGBColorSpace;map.anisotropy=4;material.map=map
  const front:Pixel[]=[[508,213],[803,212],[802,363],[508,401]]
  const end:Pixel[]=[[351,213],[498,214],[498,395],[351,361]]
  const roof:Pixel[]=[[413,151],[706,169],[805,202],[508,202]]
  const frontZ=15.12, backZ=-11.12, west=-21.12, east=29.12, top=17, base=.75, ridge=21.2
  surface(group,material,[[west,top,frontZ],[east,top,frontZ],[east,base,frontZ],[west,base,frontZ]],front)
  surface(group,material,[[east,top,backZ],[west,top,backZ],[west,base,backZ],[east,base,backZ]],front)
  surface(group,material,[[west,top,backZ],[west,top,frontZ],[west,base,frontZ],[west,base,backZ]],end)
  surface(group,material,[[east,top,frontZ],[east,top,backZ],[east,base,backZ],[east,base,frontZ]],end)
  for(const eave of [frontZ+.65,backZ-.65]) {
    surface(group,material,[[west-.65,ridge,2],[east+.65,ridge,2],[east+.65,top+.16,eave],[west-.65,top+.16,eave]],roof)
  }
  const gable:Pixel[]=[[408,156],[408,156],[493,207],[354,207]]
  for(const x of [west,east]) surface(group,material,[[x,ridge,2],[x,ridge,2],[x,top,frontZ],[x,top,backZ]],gable)
}

// Atlas exterior in the site's local east/up/south frame. All plant internals live in Plants.
export function addHydroStation(shape: Shape, damCentre: number, buildings:Group, equipment:Group, repaint?:()=>void) {
  const concrete = '#c2bdb1', steel = '#718a8e', rail = '#d4aa4c'
  const cast=concreteMaterial(()=>repaint?.())
  function wall(x:number,y:number,z:number,w:number,h:number,d:number,rx=0) {
    const block=new Mesh(projectSurface(new BoxGeometry(w,h,d),4),cast)
    block.position.set(x,y,z);block.rotation.x=rx;block.castShadow=block.receiveShadow=true;buildings.add(block)
  }
  function pierNose(x:number,y:number,z:number,diameter:number,height:number){
    const mesh=new Mesh(projectSurface(new CylinderGeometry(diameter/2,diameter/2,height,32),4),cast)
    mesh.position.set(x,y,z);mesh.castShadow=mesh.receiveShadow=true;buildings.add(mesh)
  }
  // Pier noses and bridge hoists stand above each open demonstration spill bay.
  wall(damCentre,3.5,-43,119,7.4,5)
  wall(damCentre,2.7,-38.9,119,5,8)
  wall(damCentre,7.6,-43,120,.7,7.3)
  // Three spillway bays, gate piers, operating bridge and downstream chutes.
  for (const dx of [-30,-16,-2,12]) {
    wall(damCentre+dx,5.5,-38,2.3,11,12)
    pierNose(damCentre+dx,5.5,-32,2.3,10.9)
    shape('equipment','box',rail,damCentre+dx,9.2,-44.8,1.5,2,.12)
  }
  for (const dx of spillBayOffsets) {
    const x=damCentre+dx
    shape('equipment','box','#405b62',x,8.9,-40.6,11.2,3.7,.8)
    for(const side of [-1,1]) {
      shape('equipment','box',steel,x+side*4.6,10.35,-40.6,.32,4.1,.45)
      const drumX=x+side*3.9
      shape('equipment','cylinder','#596265',drumX,11.9,-40.6,.87,1.55,.87,0,0,Math.PI/2)
      for(const end of [-.71,.71])shape('equipment','cylinder','#465453',drumX+end,11.9,-40.6,1.03,.12,1.03,0,0,Math.PI/2)
      for(const dz of [-.32,.32])shape('equipment','cylinder','#515759',drumX,10.0,-40.6+dz,.046,3.45,.046)
    }
    shape('equipment','box',steel,x,12.48,-40.6,12,.26,1.45)
    for(const y of [13.05,13.59])shape('equipment','box',rail,x,y,-39.91,12,.07,.07)
    for(let i=-5.8;i<=5.9;i+=1.95)shape('equipment','box',rail,x+i,13.04,-39.91,.065,1.11,.065)
    wall(x,2.65,-29.7,11.3,1.1,20,.23)
    for(const side of [-1,1])wall(x+side*5.65,3.3,-29.7,.4,1.3,20,.23)
  }
  shape('equipment','box',rail,damCentre,9,-46,119,.25,.25)
  for (let dx=-56;dx<=56;dx+=7) shape('equipment','box',steel,damCentre+dx,8.45,-46,.25,1.3,.25)

  // Screened intake and a single descending penstock with flanged joints.
  wall(-39,4.45,-46,10,8.9,8)
  for (let x=-42.6;x<-35.2;x+=.65) shape('equipment','box','#465c60',x,5,-41.9,.25,6.8,.38,.06)
  shape('equipment','box',rail,-39,9.8,-45,10,.22,.22)
  for (const x of [-43.5,-34.5]) shape('equipment','box',steel,x,9.8,-45,.4,3.8,.4)
  shape('equipment','box',steel,-39,11.6,-45,9.4,.5,.55)
  const dx=19, dy=-4.6, dz=42, length=Math.hypot(dx,dy,dz)
  const rx=Math.atan2(dz,dy), rz=-Math.asin(dx/length)
  const paint=new MeshStandardMaterial({color:'#607374',roughness:.66,metalness:.24})
  paint.onBeforeCompile=shader=>{
    shader.vertexShader='varying vec3 pipePoint;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\npipePoint=position;')
    shader.fragmentShader='varying vec3 pipePoint;\n'+shader.fragmentShader.replace('#include <color_fragment>',`#include <color_fragment>
      float circum=atan(pipePoint.z,pipePoint.x),course=pipePoint.y;
      float weather=.5+.5*sin(circum*7.0+.32*sin(course*.29))*cos(course*.62+circum*2.);
      float seam=abs(fract(course/3.9+.25)-.5);
      diffuseColor.rgb*=.84+.21*weather;
      diffuseColor.rgb*=mix(.73,1.,smoothstep(.002,.011+fwidth(seam),seam));`)
  }
  const pipe=new Mesh(new CylinderGeometry(2.1,2.1,length,64),paint)
  pipe.castShadow=pipe.receiveShadow=true;pipe.position.set(-39+dx/2,8+dy/2,-42+dz/2);pipe.rotation.set(rx,0,rz);equipment.add(pipe)
  const axis=new Vector3(dx,dy,dz).normalize(), across=new Vector3(dz,0,-dx).normalize()
  const up=new Vector3().crossVectors(axis,across).normalize()
  for (const t of [.13,.37,.61,.85]) {
    const x=-39+dx*t, y=8+dy*t, z=-42+dz*t
    for(const gap of [-.10,.10])
      shape('equipment','cylinder','#5d7476',x+axis.x*gap,y+axis.y*gap,z+axis.z*gap,4.62,.15,4.62,rx,0,rz)
    for(let i=0;i<16;i++){
      const a=i*Math.PI/8, r=2.20, b=Math.cos(a)*r, c=Math.sin(a)*r
      shape('equipment','cylinder','#747b76',x+b*across.x+c*up.x,y+b*across.y+c*up.y,z+b*across.z+c*up.z,.105,.48,.105,rx,0,rz)
    }
    shape('buildings','box',concrete,x,(y-1.8)/2,z,5,y-1.8,2.2,0,.42)
  }

  // An enclosed turbine hall with the pitched roof and clerestory of the inspection plates.
  const shell = new Group()
  shell.name = 'powerhouse-shell'
  const hall = new Mesh(new BoxGeometry(hydroHall.width, hydroHall.height, hydroHall.depth), new MeshLambertMaterial({color:concrete}))
  hall.position.set(hydroHall.x,8.55,hydroHall.z)
  hall.castShadow = hall.receiveShadow = true
  shell.add(hall)
  addFacade(shell,repaint)
  buildings.add(shell)
  for(const x of [-9,14]) {
    const vent=new Mesh(new CylinderGeometry(.36,.36,1.5,12),new MeshLambertMaterial({color:'#7f8681'}))
    vent.position.set(x,21.25,2);shell.add(vent)
  }
  for(const y of [1.65,2.2]) shape('equipment','box',rail,4,y,18.6,49,.11,.11)
  for(let x=-20;x<30;x+=3.5) shape('equipment','box',rail,x,1.62,18.6,.09,1.24,.09)
  // The tailrace leaves the powerhouse and rejoins the downstream river to the southwest.
  for (const side of [-1,1])
    shape('buildings','box',concrete,channel.x+side*4.2,.94,channel.z+side*2.6,.8,1.8,channel.length,0,channel.angle)
}
