import soilTexture from './media/soil.webp'
import { BoxGeometry, BufferGeometry, CanvasTexture, Float32BufferAttribute, type Group, InstancedMesh, LineBasicMaterial,
  LineSegments, Mesh, MeshLambertMaterial, MeshStandardMaterial, Object3D, PlaneGeometry, RepeatWrapping, SRGBColorSpace, TextureLoader } from 'three'
import type { Zone } from './sensors'

export const worldAnchors: Record<Zone, [number, number, number]> = {
  array: [-55, 4, -16], weather: [-60, 6.5, 49], inverter: [12, 5, 28],
  storage: [66.5, 3.6, 53], grid: [77, 9, -34],
}
type Shape = (layer: 'equipment' | 'buildings' | 'boundary', kind: 'box' | 'cylinder', color: string,
  x: number, y: number, z: number, w: number, h: number, d: number, rx?: number, ry?: number, rz?: number) => void

function panelGlass() {
  const sheet = document.createElement('canvas')
  sheet.width = 1024; sheet.height = 512
  const ctx = sheet.getContext('2d')!
  ctx.fillStyle = '#75828c'
  ctx.fillRect(0, 0, sheet.width, sheet.height)
  for (let row = 0; row < 2; row++) for (let col = 0; col < 8; col++) {
    const x = 128 * col, y = 256 * row
    ctx.fillStyle = '#bbcad2'
    ctx.fillRect(x + 1, y + 2, 126, 252)
    for (let cell = 0; cell < 6; cell++) for (let line = 0; line < 12; line++) {
      ctx.fillStyle = ['#233e5a', '#25435f', '#2a4866'][(cell + col + line) % 3]
      ctx.fillRect(x + 3 + cell * 20.5, y + 5 + line * 20.5, 20, 20)
    }
  }
  const texture = new CanvasTexture(sheet)
  texture.colorSpace = SRGBColorSpace
  texture.anisotropy = 4
  return new MeshStandardMaterial({ map: texture, metalness: .22, roughness: .32 })
}

export function addSolarGround(terrain: Mesh<PlaneGeometry, MeshLambertMaterial>, boundary: Group, shape: Shape, repaint?: () => void) {
  const soil = new TextureLoader().load(soilTexture, repaint)
  soil.wrapS = soil.wrapT = RepeatWrapping
  soil.colorSpace = SRGBColorSpace; soil.anisotropy = 8
  function mapSoil(geometry: PlaneGeometry, x: number, z: number) {
    const points = geometry.attributes.position, uv = geometry.attributes.uv
    for (let i = 0; i < points.count; i++) uv.setXY(i, (x + points.getX(i)) / 14, (z + points.getZ(i)) / 14)
  }
  mapSoil(terrain.geometry, 0, 0)
  terrain.material.map = soil
  function pad(x: number, z: number, w: number, d: number, y: number, color: string) {
    const ground = new PlaneGeometry(w, d).rotateX(-Math.PI / 2)
    mapSoil(ground, x, z)
    const mesh = new Mesh(ground, new MeshLambertMaterial({ map: soil, color }))
    mesh.position.set(x, y, z); mesh.receiveShadow = true; boundary.add(mesh)
  }
  pad(0, 0, 205, 137, .30, '#e6d9b8')
  pad(0, 38, 205, 7, .36, '#fcf4e9'); pad(53, -14, 6, 100, .37, '#fcf4e9')
  pad(-55, 54, 5, 30, .37, '#f5ede3')
  for (const x of [-102, 102]) {
    for (let z = -68; z <= 68; z += 4) shape('boundary', 'box', '#818b85', x, 1.6, z, .13, 2.6, .13)
    for (const y of [1, 2.4]) shape('boundary', 'box', '#969b8c', x, y, 0, .065, .08, 136)
  }
  for (const z of [-68, 68]) {
    for (let x = -102; x <= 102; x += 4) shape('boundary', 'box', '#818b85', x, 1.6, z, .13, 2.6, .13)
    for (const y of [1, 2.4]) shape('boundary', 'box', '#969b8c', 0, y, z, 204, .08, .065)
  }
}

function gridLines(group: Group) {
  const segments: number[] = []
  type Point = [number, number, number]
  const line = (a: Point, b: Point) => segments.push(...a, ...b)
  for (const [x, z] of [[96, -83], [46, -155]]) {
    const level = (y: number, dx: number, dz: number): Point =>
      [x + dx * (3.4 - y / 13), y, z + dz * (3.4 - y / 13)]
    for (let y = 0; y < 24; y += 4) for (const side of [-1, 1]) {
      line(level(y, side, -1), level(y + 4, side, -1)); line(level(y, side, 1), level(y + 4, side, 1))
      line(level(y, side, -1), level(y + 4, side, 1)); line(level(y, side, 1), level(y + 4, side, -1))
      line(level(y, -1, side), level(y + 4, 1, side)); line(level(y, 1, side), level(y + 4, -1, side))
    }
    for (const y of [16, 22]) {
      line([x - 8, y, z], [x + 8, y, z])
      for (const side of [-1, 1]) line([x, y - 4, z], [x + 8 * side, y, z])
    }
  }
  for (const dx of [-8, 0, 8]) for (let n = 0; n < 16; n++) {
    const wire = (f: number): Point => [96 + dx - 50 * f, 21.5 - 3 * Math.sin(f * Math.PI), -83 - 72 * f]
    line(wire(n / 16), wire((n + 1) / 16))
  }
  const geometry = new BufferGeometry().setAttribute('position', new Float32BufferAttribute(segments, 3))
  group.add(new LineSegments(geometry, new LineBasicMaterial({ color: '#68716b' })))
}

// Shared by the Atlas exterior and the Plants inspection cameras (metres, east/up/south).
export function addSolarYard(group: Group, shape: Shape, storage: boolean, inspection: boolean) {
  const steel = '#a5b2b6', concrete = '#b8b5a9', shell = '#d7dbd6', vent = '#55616a'
  const details:number[]=[]
  const wire=(x:number,y:number,z:number,ex:number,ey:number,ez:number)=>details.push(x,y,z,ex,ey,ez)
  const rows = new InstancedMesh(new BoxGeometry(12.8, .18, 6.1), panelGlass(), 80)
  const part = new Object3D()
  let index = 0
  for (let col = 0; col < 10; col++) for (let row = 0; row < 8; row++) {
    const x = -91 + col * 14.7, z = -56 + row * 10
    part.position.set(x, 2.85, z); part.rotation.x = .38; part.updateMatrix()
    rows.setMatrixAt(index++, part.matrix)
    if (inspection) {
      for (const dx of [-4, 4]) shape('equipment', 'box', steel, x + dx, 1.4, z, .18, 2.2, .24)
      shape('equipment', 'box', steel, x, 2.58, z, 11, .22, .36)
      for(const dx of [-4,4]){
        wire(x+dx,.57,z,x+dx,3.73,z-2.41)
        wire(x+dx,.57,z,x+dx,1.74,z+2.43)
      }
      wire(x-6,2.52,z+.57,x+6,2.52,z+.57)
    }
  }
  rows.castShadow = true; rows.receiveShadow = true
  group.add(rows)
  gridLines(group)

  function enclosure(x: number, z: number, w: number, d: number) {
    shape('buildings', 'box', concrete, x, .6, z, w + 1.3, .9, d + 1.3)
    shape('equipment', 'box', shell, x, 2.7, z, w, 3.8, d)
    for (let dx = -w / 2 + 1.4; dx < w / 2; dx += 2.4) {
      shape('equipment', 'box', '#74838b', x + dx, 2.65, z + d / 2, 1.85, 2.7, .13)
      if (inspection) for (let n = 0; n < 6; n++)
        shape('equipment', 'box', vent, x + dx, 1.85 + n * .28, z + d / 2 + .09, 1.58, .09, .1)
    }
    for (const dx of [-w / 4, w / 4]) {
      shape('equipment', 'box', '#b9c4c4', x + dx, 4.75, z, 2.1, .4, 2.1)
      shape('equipment', 'cylinder', vent, x + dx, 4.99, z, 1.65, .11, 1.65)
      if(inspection){
        for(let slat=-3;slat<=3;slat++){
          const offset=slat*.18, reach=Math.sqrt(.77**2-offset**2)
          wire(x+dx-reach,5.065,z+offset,x+dx+reach,5.065,z+offset)
        }
        shape('equipment','box',steel,x+dx,2.42,z-d/2-.16,1.75,2.3,.31)
        for(let louvre=0;louvre<9;louvre++)
          shape('equipment','box',vent,x+dx,1.63+louvre*.19,z-d/2-.34,1.44,.06,.08)
      }
    }
  }
  enclosure(12, 28, 14, 5)
  if (storage) batteryYard()

  // The battery yard as the BESS twin lays out its representative 10 MW / 20 MWh plant (plants/storage): four
  // 2.5 MW / 5 MWh blocks in two rows facing a service aisle, each pair of 20 ft containers with its two converter
  // skids between them. Block 1 and 2 stand in the north row, 3 and 4 in the south row.
  function batteryYard() {
    const L = 6.06, W = 2.44, PAIR = 2 * L + 6.8, x0 = 66.5 - PAIR / 2
    for (const [z, facing] of [[47, 1], [59, -1]] as const) {
      container(x0 + L / 2, z, facing)
      converter(x0 + L + 2, z, facing)
      converter(x0 + L + 4.4, z, facing)
      container(x0 + L + 6.6 + L / 2, z, facing)
    }
    shape('buildings', 'box', concrete, 66.5, .16, 53, PAIR + 2, .02, 3.2)
    function container(x: number, z: number, facing: number) {
      const front = z + facing * W / 2
      shape('buildings', 'box', concrete, x, .45, z, L + .5, .6, W - .4)
      shape('equipment', 'box', shell, x, 2.2, z, L, 2.9, W)
      shape('equipment', 'box', '#c2c7c3', x, 3.68, z, L + .04, .07, W + .04)
      // Rack bay doors along the aisle side and the cooling unit on the east end.
      for (let bay = 0; bay < 6; bay++) {
        const dx = -L / 2 + .55 + bay * .99
        shape('equipment', 'box', '#74838b', x + dx, 2.1, front + facing * .02, .9, 2.5, .04)
        if (inspection) shape('equipment', 'box', vent, x + dx, 2.95, front + facing * .05, .6, .3, .02)
      }
      shape('equipment', 'box', '#b9c4c4', x + L / 2 + .25, 2.05, z, .5, 2.2, 1.9)
      if (inspection) for (let n = 0; n < 5; n++)
        shape('equipment', 'box', vent, x + L / 2 + .51, 1.35 + n * .3, z, .02, .12, 1.6)
    }
    function converter(x: number, z: number, facing: number) {
      const front = z + facing * 1.15
      shape('buildings', 'box', concrete, x, .45, z, 2.9, .6, 2.8)
      shape('equipment', 'box', shell, x, 2.0, z, 2.4, 2.5, 2.3)
      shape('equipment', 'box', '#c2c7c3', x, 3.29, z, 2.56, .08, 2.46)
      for (const side of [-1, 1]) {
        shape('equipment', 'box', '#74838b', x + side * .58, 2.0, front + facing * .02, 1.1, 2.3, .03)
        if (inspection) shape('equipment', 'box', vent, x + side * .58, 1.4, front + facing * .05, .8, .75, .02)
      }
    }
  }

  // Transformer cooling fins, porcelain bushings, gantries and three busbars.
  shape('buildings', 'box', concrete, 76, .6, -32, 35, .8, 39)
  shape('equipment', 'box', '#879589', 76, 3.3, -32, 10, 5.4, 6)
  for (let x = 70; x < 82; x++)
    shape('equipment', 'box', '#66776e', x, 3.3, -32, .35, 4.1, 8)
  for (const x of [65, 86]) {
    for (const z of [-49, -17]) shape('equipment', 'box', steel, x, 6, z, .55, 12, .55)
    shape('equipment', 'box', steel, x, 12, -33, .65, .65, 33)
  }
  // Bushings rise from the tank lid. Flexible jumpers connect them to the three overhead busbars.
  shape('equipment','cylinder','#879589',70.8,6.2,-32,1.75,5.6,1.75,Math.PI/2)
  for(const dz of [-2,2]) shape('equipment','box',steel,70.8,4.5,-32+dz,.25,2.4,.3)
  for(let phase=0;phase<3;phase++){
    const x=72.6+phase*3.4, z=-40+phase*6
    shape('equipment','cylinder','#735d4e',x,7.3,-32,.73,2.88,.73)
    shape('equipment','box',steel,75.5,11.6,z,21,.16,.16)
    for(let segment=0;segment<8;segment++){
      const a=segment/8,b=(segment+1)/8
      const y=(t:number)=>8.79+2.8*t-.56*Math.sin(Math.PI*t)
      wire(x,y(a),-32+(z+32)*a,x,y(b),-32+(z+32)*b)
    }
    if(inspection)for(let ring=0;ring<7;ring++)
      shape('equipment','cylinder','#956d56',x,6.18+ring*.36,-32,1.23-ring*.043,.13,1.23-ring*.043)
  }
  const [x,, z] = worldAnchors.weather
  shape('equipment', 'box', concrete, x, .65, z, 3.1, .8, 3.1)
  shape('equipment', 'cylinder', steel, x, 3.8, z, .23, 6.4, .23)
  shape('equipment', 'box', steel, x, 6.6, z, 3.2, .18, .18)
  shape('equipment', 'cylinder', '#f4f6f1', x - 1.4, 6.9, z, .9, .35, .9)
  if (inspection) for (let ring = 0; ring < 5; ring++)
    shape('equipment', 'cylinder', '#edf1eb', x + 1, 5.4 + ring * .17, z, .65, .1, .65)
  shape('equipment', 'box', '#eff1ea', x, 2.8, z + .4, 1.1, 1.35, .75)
  if(inspection){
    for(const dx of [-1,1])wire(x,5.12,z,x+dx*1.36,.98,z+.85)
    wire(x-1.4,6.69,z,x,6.52,z+.14)
    wire(x,6.52,z+.14,x,3,z+.19)
  }
  const wireGeometry=new BufferGeometry().setAttribute('position',new Float32BufferAttribute(details,3))
  group.add(new LineSegments(wireGeometry,new LineBasicMaterial({color:'#59636a'})))

}
