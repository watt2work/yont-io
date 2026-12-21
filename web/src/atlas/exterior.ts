import { BoxGeometry, type BufferGeometry, Color, ConeGeometry, CylinderGeometry, LineSegments, Float32BufferAttribute,
  Group, InstancedMesh, type Matrix4, Mesh, MeshLambertMaterial, Object3D, PlaneGeometry, Texture } from 'three'
import { addHydroStation } from '../plants/hydro/exterior'
import { addDischarge, type WaterTime } from '../plants/hydro/stationWater'
import { addRiver, dressValley, riverCentre, valleyHeight } from '../plants/hydro/valley'
import { addSolarGround, addSolarYard } from '../plants/solar/yard'
import { addBatteryYard } from '../plants/storage/exterior'
import { windFarmExterior } from '../plants/wind/exterior'
import { buildPowerBlock } from '../plants/thermal/geometry'

import { layerNames, type Layer } from './layers'

type ExteriorOptions = { storage?: boolean; inspection?: boolean; repaint?: () => void; waterTime?:WaterTime }

// Illustrative exteriors by technology, for sites without an installed exterior package or a modelled plant
// (modelledSites.ts). Site coordinates come from the catalogue. Local axes are east/up/south in metres.
export function illustrativeExterior(technology: string, options: ExteriorOptions = {}) {
  if (technology === 'wind') return windFarmExterior({repaint:options.repaint})
  const root = new Group(), transform = new Object3D()
  const groups = Object.fromEntries(Object.keys(layerNames).map(key => {
    const group = new Group()
    group.name = key
    root.add(group)
    return [key, group]
  })) as Record<Layer,Group>
  const shapes = { box:new BoxGeometry(1,1,1), cylinder:new CylinderGeometry(.5,.5,1,12),
    taper:new ConeGeometry(.5,1,7) }
  const materials = new Map<string,MeshLambertMaterial>()
  const batches = new Map<string,{ layer:Layer; geometry:BufferGeometry; material:MeshLambertMaterial; matrices:Matrix4[] }>()
  function material(color: string) {
    if (!materials.has(color)) materials.set(color,new MeshLambertMaterial({color}))
    return materials.get(color)!
  }
  function shape(layer: Layer, kind: keyof typeof shapes, color: string, x: number,y: number,z: number,
    w: number,h: number,d: number, rx = 0, ry = 0, rz = 0) {
    const id = [layer,kind,color].join('/')
    if (!batches.has(id)) batches.set(id,{layer,geometry:shapes[kind],material:material(color),matrices:[]})
    transform.position.set(x,y,z); transform.scale.set(w,h,d); transform.rotation.set(rx,ry,rz); transform.updateMatrix()
    batches.get(id)!.matrices.push(transform.matrix.clone())
  }
  function height(x: number, z: number) {
    if (technology==='hydro') return valleyHeight(x,z)
    const outside = Math.max(0,Math.min(1,(Math.max(Math.abs(x)-126,Math.abs(z)-90))/125))
    const edge = Math.max(0,Math.min(1,(380-Math.abs(x))/48,(275-Math.abs(z))/48))
    return -.65 + edge*outside*10*
      (.56+.24*Math.sin(x*.018+z*.015)+.2*Math.cos(z*.035))
  }
  const soil = new PlaneGeometry(760,550,64,48)
  soil.rotateX(-Math.PI/2)
  const vertices = soil.attributes.position, colors: number[] = [], tone = new Color()
  for (let i=0;i<vertices.count;i++) {
    const x = vertices.getX(i), z = vertices.getZ(i)
    vertices.setY(i,height(x,z))
    tone.set(technology === 'solar' ? '#f4eacc' : '#647b60')
      .multiplyScalar(.9+.09*Math.sin(x*.07+z*.11)+.05*Math.cos(x*.15-z*.09))
    colors.push(tone.r,tone.g,tone.b)
  }
  soil.setAttribute('color',new Float32BufferAttribute(colors,3)); soil.computeVertexNormals()
  const terrain = new Mesh(soil,new MeshLambertMaterial({vertexColors:true}))
  terrain.receiveShadow=true
  root.add(terrain)
  // Service road, perimeter and vegetation around the operating yard.
  if (technology === 'storage') {
    addBatteryYard(terrain, groups.boundary, shape)
  } else if (technology === 'solar') {
    addSolarGround(terrain, groups.boundary, shape, options.repaint)
  } else if (technology === 'hydro') {
    dressValley(terrain,groups.boundary,options.repaint)
    shape('boundary','box','#aeaea4',9,.65,3,60,.5,38)
    shape('boundary','box','#778181',45,.7,21,78,.45,5)
  } else {
    const westEdge = -102
    const yardWidth = 102-westEdge, yardCentre = (102+westEdge)/2
    shape('boundary','box','#aab3a6',yardCentre,.1,0,yardWidth,.35,136)
    shape('boundary','box','#556369',yardCentre,.4,38,yardWidth+5,.45,8)
    shape('boundary','box','#556369',65,.4,3,7,.45,72)
    for (const x of [westEdge,102]) shape('boundary','box','#798f8a',x,1.4,0,.65,2.4,136)
    for (const z of [-68,68]) shape('boundary','box','#798f8a',yardCentre,1.4,z,yardWidth,2.4,.65)
    for (let i=0;i<105;i++) {
      const x = ((i*137+79)%685)-342, z = ((i*83+37)%473)-236
      if (Math.abs(x)<115 && Math.abs(z)<83) continue
      const h=7+(i%7), y=height(x,z)
      shape('boundary','cylinder','#624f3c',x,y+h*.25,z,1,h*.5,1)
      shape('boundary','taper',i%3 ? '#3b6653' : '#507653',x,y+h*.66,z,h*.68,h,h*.68)
    }
  }
  function hall(x: number,z: number,w: number,d: number,h: number) {
    shape('buildings','box','#d8d9c6',x,.65+h/2,z,w,h,d)
    shape('buildings','box','#63878a',x,h+1,z,w+1.8,1.3,d+1.8)
    for (let dx=-w/2+3;dx<w/2-1;dx+=5)
      shape('buildings','box','#476b78',x+dx,h*.63,z+d/2+.12,3,h*.26,.3)
  }
  if (technology !== 'storage') hall(78,12,22,16,7)
  if (technology === 'combined-cycle') {
    const block = buildPowerBlock('exterior')
    for (const layer of ['buildings', 'equipment'] as const) {
      const group = block[layer]
      group.position.set(-9, 1, -4)
      group.scale.setScalar(2.1)
      groups[layer].add(group)
    }
  } else if (technology === 'solar') {
    addSolarYard(groups.equipment, shape, !!options.storage, !!options.inspection)
  } else if (technology === 'hydro') {
    const time=options.waterTime ?? {value:0}
    addRiver(groups.water,time,options.repaint)
    addDischarge(groups.water,riverCentre(-43),time,options.repaint)
    addHydroStation(shape,riverCentre(-43),groups.buildings,groups.equipment,options.repaint)
  } else if (technology !== 'storage') {
    hall(-15,-8,69,40,17)
    for (const x of [-65,-40]) {
      shape('equipment','cylinder','#b0b7b0',x,20,-40,5.5,39,5.5)
      shape('equipment','cylinder','#b96c53',x,34,-40,5.7,4,5.7)
    }
    for (const z of [-39,-14,12]) shape('equipment','cylinder','#d2dbd3',51,6,z,14,11,14)
  }
  for (const batch of batches.values()) {
    const mesh=new InstancedMesh(batch.geometry,batch.material,batch.matrices.length)
    mesh.castShadow=true;mesh.receiveShadow=true
    batch.matrices.forEach((matrix,i)=>{ mesh.setMatrixAt(i,matrix) })
    groups[batch.layer].add(mesh)
  }
  // A technology can leave an entire shape unused.
  for (const geometry of Object.values(shapes)) if (![...batches.values()].some(b => b.geometry === geometry)) geometry.dispose()
  return root
}

export function disposeExterior(body: Group) {
  body.traverse(object => {
    if (!(object instanceof Mesh || object instanceof LineSegments)) return
    if (object instanceof InstancedMesh) object.dispose()
    object.geometry.dispose()
    for (const mat of Array.isArray(object.material) ? object.material : [object.material]) {
      for (const value of Object.values(mat)) if (value instanceof Texture) value.dispose()
      mat.dispose()
    }
  })
}
