import {
  BoxGeometry, CylinderGeometry, DoubleSide, Group, InstancedMesh, type Matrix4, Mesh,
  MeshStandardMaterial, Object3D, SphereGeometry, Vector3,
} from 'three'
import type { EquipmentId } from './equipment'
import type { Position } from './layout'

// Shared local frame: Y up, front of the power block at positive Z.
export function buildPowerBlock(view: 'cutaway' | 'exterior' = 'cutaway') {
  const enclosed = view === 'exterior'
  const root = new Group()
  const buildings = new Group(), equipment = new Group()
  root.add(buildings, equipment)
  const shapes = {
    box: new BoxGeometry(1, 1, 1), cylinder: new CylinderGeometry(1, 1, 1, 36),
    sphere: new SphereGeometry(1, 16, 10),
    shell: new CylinderGeometry(1, 1, 1, 40, 1, true, Math.PI / 2, Math.PI),
  }
  function finish(color: string, metalness: number, roughness: number) {
    return new MeshStandardMaterial({ color, metalness: enclosed ? Math.min(.32, metalness) : metalness, roughness, side: DoubleSide })
  }
  const materials = {
    concrete: finish('#899294', .03, .94), footing: finish('#4b575a', .12, .85),
    dark: finish('#26323a', .63, .48), steel: finish('#7f9299', .77, .39),
    alloy: finish('#c6cdca', .85, .29), insulated: finish('#d7d9d3', .76, .34),
    copper: finish('#b88055', .76, .42), blue: finish('#346486', .57, .34),
    water: finish('#4b96ac', .54, .37), rail: finish('#e4ad44', .52, .43),
  }
  type Material = keyof typeof materials
  type Shape = keyof typeof shapes
  const dummy = new Object3D(), up = new Vector3(0, 1, 0)
  let layer = equipment
  function equipmentLayer(parent: Group, id: EquipmentId) {
    if (enclosed) return parent
    const group = new Group()
    group.userData.assembly = id
    parent.add(group)
    return group
  }
  const batches = new Map<string, { kind: Shape; mat: Material; layer: Group; matrices: Matrix4[] }>()
  function instance(kind: Shape, mat: Material) {
    const key = layer.id + '/' + kind + '/' + mat
    if (!batches.has(key)) batches.set(key, { kind, mat, layer, matrices: [] })
    dummy.updateMatrix()
    batches.get(key)!.matrices.push(dummy.matrix.clone())
  }
  function solid(kind: Shape, mat: Material, x: number, y: number, z: number,
    a: number, b: number, c: number, rx = 0, ry = 0, rz = 0) {
    dummy.position.set(x, y, z); dummy.rotation.set(rx, ry, rz); dummy.scale.set(a, b, c)
    instance(kind, mat)
  }
  function box(mat: Material, x: number, y: number, z: number, w: number, h: number, d: number) {
    solid('box', mat, x, y, z, w, h, d)
  }
  function alongX(mat: Material, x: number, y: number, z: number, r: number, length: number) {
    solid('cylinder', mat, x, y, z, r, length, r, 0, 0, Math.PI / 2)
  }
  function rod(mat: Material, a: Position, b: Position, radius: number) {
    const direction = new Vector3(b[0]-a[0], b[1]-a[1], b[2]-a[2])
    dummy.position.set((a[0]+b[0])/2, (a[1]+b[1])/2, (a[2]+b[2])/2)
    dummy.scale.set(radius, direction.length(), radius)
    dummy.quaternion.setFromUnitVectors(up, direction.normalize())
    instance('cylinder', mat)
  }
  function pipe(mat: Material, radius: number, points: Position[]) {
    points.slice(1).forEach((b, index) => {
      rod(mat, points[index], b, radius)
      if (index < points.length - 2) solid('sphere', mat, ...b, radius, radius, radius)
    })
  }
  function platform(x: number, z: number, width: number, depth: number, y: number) {
    box('steel', x, y, z, width, .22, depth)
    for (const col of [x - width/2 + .3, x + width/2 - .3]) {
      for (const row of [z - depth/2 + .3, z + depth/2 - .3]) {
        box('dark', col, y/2, row, .23, y, .23)
        box('footing', col, .19, row, .7, .36, .7)
      }
    }
    const front = z + depth/2
    for (let col = x-width/2; col <= x+width/2+.01; col += 1.6) {
      box('rail', col, y+.54, front, .055, 1.08, .055)
    }
    for (const h of [.56, 1.04]) box('rail', x, y+h, front, width, .065, .065)
  }
  function stairs(x: number, z: number, y: number, steps: number) {
    for (let i = 0; i < steps; i++) box('steel', x, y + i*.22, z-i*.27, 1.22, .09, .34)
    for (const side of [-.59, .59]) {
      rod('rail', [x+side, y+1, z], [x+side, y+(steps-1)*.22+1, z-(steps-1)*.27], .045)
      for (const i of [0, steps-1]) box('rail', x+side, y+i*.22+.5, z-i*.27, .05, 1.03, .05)
    }
  }
  layer = buildings
  box('concrete', 0, -.35, 0, 54, .7, 28.5)
  for (let x = -25; x <= 25; x += 5) box('footing', x, .007, 0, .028, .014, 28.4)
  for (const z of [-9, -3, 3, 9]) box('footing', 0, .007, z, 54, .014, .028)

  // Air intake, gas path and open rotor casings.
  platform(-13.5, 5, 20, 5.8, 1.75)
  platform(12, 5, 20, 5.8, 1.75)
  stairs(-4.9, 10.1, .15, 8); stairs(3.1, 10.1, .15, 8)
  // The cutaway removes the front and most of the roof on these same acoustic enclosures.
  for (const [x, width] of [[-12.7,13],[8.3,9]]) {
    box('steel', x, 3.85, 2.9, width, 3.85, .18)
    box('alloy', x, 5.88, enclosed ? 5 : 3.25, width+.25, .19, enclosed ? 4.9 : .9)
    for (let col = x-width/2; col <= x+width/2; col += 2) {
      box('dark', col, 3.8, 2.77, .11, 3.8, .13)
      if (enclosed) box('steel', col, 3.9, 7.45, .10, 3.7, .14)
    }
    if (enclosed) {
      box('alloy', x, 3.88, 7.32, width, 3.83, .16)
      for (const end of [-1,1]) box('steel', x+end*width/2, 3.88, 5, .16, 3.82, 4.6)
      for (const vent of [-2,2]) box('dark', x+vent, 6.04, 4.7, 1.65, .12, .95)
    }
  }
  // Acoustic enclosure service doors, rainwater pipes and the trays along the
  // back wall are visible on the same buildings in the Atlas and Plants scenes.
  for (const [x,width] of [[-12.7,13],[8.3,9]]) {
    const back=2.74
    for(const dx of [-width*.29,width*.29]) {
      box('dark',x+dx,3.56,back,1.26,2.42,.085)
      box('steel',x+dx,3.55,back-.058,1.10,2.30,.078)
      box('dark',x+dx+.36,3.47,back-.12,.16,.045,.06)
      for(const h of [3.36,4.30]) box('alloy',x+dx-.50,h,back-.11,.075,.24,.055)
    }
    box('alloy',x,5.86,back-.16,width+.36,.13,.21)
    const drainX=x-width/2+.16
    pipe('steel',.092,[[drainX,5.85,back-.18],[drainX,5.52,back-.32],[drainX,.53,back-.32],[drainX,.36,back-.53]])
    for (const h of [2.0,3.9]) box('dark',drainX,h,back-.22,.26,.075,.32)
  }
  layer = equipmentLayer(equipment,'gas')
  box('steel', -22, 4.1, 5, 3.3, 5.2, 4.5)
  for (let y = 2; y < 6.5; y += .29) {
    solid('box', 'alloy', -22, y, 7.29, 3.18, .105, .33, -.26)
  }
  alongX('insulated', -19.2, 3.55, 5, 1.18, 2.5)
  function blading(start: number, end: number, count: number, r1: number, r2: number, alloy: Material) {
    for (let i = 0; i < count; i++) {
      const p = i/(count-1), x = start+(end-start)*p, r = r1+(r2-r1)*p
      alongX('dark', x, 3.62, 5, r*.69, .13)
      for (let j = 0; j < 26; j++) {
        const theta = 2*Math.PI*j/26 + i*.08
        solid('box', alloy, x, 3.62+Math.cos(theta)*r*.78, 5+Math.sin(theta)*r*.78,
          .14, r*.44, .12, theta, .26, -.19)
      }
    }
  }
  if (!enclosed) {
    alongX('alloy', -12.7, 3.62, 5, .45, 12.4)
    blading(-18.15, -13.2, 15, 1.22, .77, 'alloy')
    alongX('copper', -12, 3.62, 5, 1.02, 2)
    for (const x of [-12.8, -12.15, -11.3]) alongX('alloy', x, 3.62, 5, 1.09, .13)
    blading(-10.6, -7.1, 9, .87, 1.3, 'copper')
    solid('shell', 'steel', -12.6, 3.62, 5, 1.49, 12.3, 1.49, 0, 0, Math.PI/2)
    for (const x of [-12.85, -11.2]) {
      for (let bolt = 0; bolt < 18; bolt++) {
        const angle = 2*Math.PI*bolt/18
        alongX('dark', x, 3.62+1.035*Math.cos(angle), 5+1.035*Math.sin(angle), .055, .18)
      }
    }
    pipe('steel', .095, [[-15.2,4.8,4.3],[-13.1,4.8,4.3],[-13.1,5.1,5.4],[-11.7,5.1,5.4],[-11.7,4.4,5.5]])
  }
  pipe('steel', 1.13, [[-6.5,3.6,5],[-5.8,3.6,5],[-5.8,3.6,-4],[-3.5,3.6,-4]])
  // Heat recovery steam generator: framing, tube banks, headers, passages and stack.
  layer = equipmentLayer(buildings,'hrsg')
  box('footing', -.9, .24, -5.6, 10, .48, 7.7)
  box('steel', -.9, 6.65, -8.7, 9, 8.2, .33)
  for (const x of [-5.3, 3.4]) {
    box('steel', x, 6.6, -5.6, .24, 8.5, 6.2)
    for (const z of [-8.6,-2.6]) {
      box('dark', x, 5.45, z, .26, 10.8, .32)
      box('alloy', x, 5.45, z+.19, .4, 10.8, .08)
    }
  }
  for(const x of [-5.55,3.62]) {
    for(const bottom of [1.65,4.55,7.45]) {
      rod('steel',[x,bottom,-8.72],[x,bottom+2.78,-2.63],.096)
      rod('steel',[x,bottom,-2.63],[x,bottom+2.78,-8.72],.096)
    }
  }
  for (let level = 0; level < 3; level++) {
    const y = 3.4 + level * 2.65
    for (let tube = 0; !enclosed && tube < 33; tube++) {
      const x = -4.9+tube*.246
      rod(level === 2 ? 'copper' : 'alloy', [x,y,-3.2], [x,y+1.96,-3.2], .058)
    }
    for (const h of [y-.06, y+2.02]) alongX('steel', -.95, h, -3.2, .14, 8.45)
    platform(-1, -2.5, 9.9, 1.1, y-.26)
  }
  box('steel', -.9, 10.95, -5.65, 9.5, .2, 6.8)
  if (enclosed) {
    box('steel', -.95, 6.9, -2.8, 8.7, 7.9, .18)
    for (let x = -5.1; x < 3.4; x += .43) box('alloy', x, 6.9, -2.66, .09, 7.85, .10)
  }
  layer = equipmentLayer(equipment,'hrsg')
  alongX('alloy', -.9, 11.48, -5.8, .52, 7.7)
  for (let y = 1; y < 14.5; y += .85) {
    solid('cylinder', 'insulated', -9.4, y, -6, .86, .86, .86)
    solid('cylinder', 'steel', -9.4, y+.405, -6, .887, .06, .887)
  }
  // The annular stack platforms are open in the middle and stand off the shell.
  for(const y of [7.45,12.10]) {
    const sectors=14
    for(let n=0;n<sectors;n++) {
      const a=n*Math.PI*2/sectors, b=(n+1)*Math.PI*2/sectors
      const x=-9.4+1.45*Math.cos(a), z=-6+1.45*Math.sin(a)
      const endX=-9.4+1.45*Math.cos(b), endZ=-6+1.45*Math.sin(b)
      solid('box','steel',-9.4+1.17*Math.cos(a),y,-6+1.17*Math.sin(a),.62,.11,.64,0,-a)
      rod('rail',[x,y,z],[x,y+.81,z],.035)
      for(const h of [.44,.81]) rod('rail',[x,y+h,z],[endX,y+h,endZ],.038)
    }
  }
  for(const x of [-9.64,-9.16]) rod('steel',[x,1.12,-4.99],[x,12.95,-4.99],.043)
  for(let h=1.38;h<12.93;h+=.40) rod('rail',[-9.64,h,-4.99],[-9.16,h,-4.99],.030)
  solid('cylinder', 'dark', -9.4, 14.19, -6, .79, .035, .79)
  pipe('steel', .77, [[-5.35,4,-6],[-9.4,4,-6]])
  // Right-hand steam turbine, electrical generator and insulated steam header.
  layer = equipmentLayer(equipment,'steam')
  if (!enclosed) {
    alongX('alloy', 9.7, 3.62, 5, .46, 12)
    blading(5.1, 11, 13, .71, 1.53, 'alloy')
    solid('shell', 'steel', 8.2, 3.61, 5, 1.71, 7.1, 1.71, 0, 0, Math.PI/2)
    for (const x of [4.25, 12.3]) {
      box('steel', x, 2.58, 5, 1.15, 1.45, 1.5)
      alongX('alloy', x, 3.58, 5, .69, .75)
    }
  }
  if (enclosed) {
    alongX('blue', 17.6, 3.63, 5, 1.65, 7)
  } else {
    // Section the generator housing at the same plane as the turbine to expose the rotor and end windings.
    solid('shell', 'blue', 17.6, 3.63, 5, 1.65, 7, 1.65, 0, 0, Math.PI/2)
    alongX('alloy', 17.6, 3.63, 5, .64, 6.8)
    for (let slot = 0; slot < 28; slot++) {
      const theta = 2 * Math.PI * slot / 28
      const y = Math.cos(theta), z = Math.sin(theta)
      rod('steel', [15.5, 3.63 + .69*y, 5 + .69*z], [19.65, 3.63 + .69*y, 5 + .69*z], .073)
      if (z > .05) continue
      rod('copper', [15.3, 3.63 + 1.22*y, 5 + 1.22*z], [19.9, 3.63 + 1.22*y, 5 + 1.22*z], .095)
      for (const [x, direction] of [[15.3, -1], [19.9, 1]]) {
        pipe('copper', .085, [[x, 3.63 + 1.22*y, 5 + 1.22*z],
          [x + direction*.38, 3.63 + 1.12*y, 5 + 1.12*z],
          [x + direction*.53, 3.63 + .88*Math.cos(theta+.42), 5 + .88*Math.sin(theta+.42)]])
      }
    }
  }
  for (let x = 19.45; x < 21; x += .17) alongX('blue', x, 3.62, 5, 1.71, .085)
  for (const x of [14.12, 21.08]) alongX('steel', x, 3.63, 5, 1.71, .19)
  box('blue', 17.6, 5.44, 5, 4.4, .55, 1.7)
  for (const x of [15.1, 18.4]) {
    box('steel', x, 2.1, 5, .7, .6, 3.1)
    for (const z of [3.65,6.35]) solid('cylinder', 'dark', x, 2.44, z, .10, .12, .10)
  }
  pipe('insulated', .38, [[1,11.5,-5.8],[1,12.35,-5.8],[5.5,12.35,-5.8],[5.5,5.75,-5.8],[5.5,5.75,5],[5.5,4.18,5]])
  // Cooling tower with louvres and four individually animated axial fans.
  layer = equipment
  platform(15.8, -8, 15.4, 5.9, 1.2)
  box('dark', 15.8, 3.48, -8, 15.2, 4.45, 5.6)
  for (let y = 1.6; y <= 5.55; y += .23) {
    for (const z of [-10.83, -5.17]) solid('box', 'steel', 15.8, y, z, 15.1, .095, .26, -.3)
  }
  for (const x of [8.25,12,15.8,19.6,23.35]) box('alloy', x, 3.55, -5, .14, 4.7, .22)
  const fans: Group[] = []
  for (const x of [10.1, 13.9, 17.7, 21.5]) {
    solid('cylinder', 'steel', x, 5.85, -8, 1.68, .5, 1.68)
    solid('cylinder', 'dark', x, 6.12, -8, 1.48, .05, 1.48)
    const fan = new Group()
    fan.position.set(x, 6.22, -8)
    for (let blade = 0; blade < 7; blade++) {
      const mesh = new Mesh(shapes.box, materials.alloy), theta = blade*2*Math.PI/7
      mesh.rotation.set(.15, -theta, 0); mesh.position.set(.76*Math.cos(theta), 0, .76*Math.sin(theta))
      mesh.scale.set(1.2, .07, .19); fan.add(mesh)
    }
    equipment.add(fan); fans.push(fan)
  }
  layer = equipmentLayer(equipment,'cooling')
  if (enclosed) {
    alongX('alloy', 16, 2.36, -.9, 1.28, 7.4)
  } else {
    solid('shell', 'alloy', 16, 2.36, -.9, 1.28, 7.4, 1.28, 0, 0, Math.PI/2)
    // Several staggered rows of straight tubes terminate at the water boxes.
    for (let row = -3; row <= 3; row++) {
      for (let col = -3; col <= 3; col++) {
        const y = row * .26, z = (col + (row % 2) * .5) * .26
        if (Math.hypot(y,z) > .91) continue
        alongX('alloy', 16, 2.36+y, -.9+z, .054, 7.15)
      }
    }
    for (const x of [12.45,19.55]) alongX('steel', x, 2.36, -.9, 1.07, .18)
    box('steel', 16, .95, -.9, 4.5, .67, 1.4)
    pipe('water', .18, [[16,.75,-.2],[16,.55,.65],[12,.55,.65]])
  }
  for (const x of [12.2, 15, 17.6, 19.8]) {
    if (enclosed) alongX('steel', x, 2.36, -.9, 1.33, .14)
    else solid('shell', 'steel', x, 2.36, -.9, 1.33, .14, 1.33, 0, 0, Math.PI/2)
  }
  pipe('steel', .64, [[10,3.6,5],[10,2.4,-.9],[12.4,2.4,-.9]])
  for (const z of [-.3,-1.55]) {
    pipe('water', .32, [[19.8,2.35,z],[24.4,2.35,z],[24.4,1.2,z],[24.4,1.2,-6.8+z],[22,1.2,-6.8+z]])
  }
  layer = equipmentLayer(equipment,'hrsg')
  for (const x of [-3.1, .2]) {
    box('footing', x, .19, 10, 2.7, .38, 1.16)
    alongX('blue', x+.25, .84, 10, .48, 1.65)
    alongX('steel', x-.83, .84, 10, .52, .4)
    pipe('water', .15, [[x-.83,1.23,10],[x-.83,2.15,10],[x-.83,2.15,8.35]])
  }
  pipe('insulated', .2, [[-.6,1.1,10],[-.6,2.15,10],[-.6,2.15,8.35],[1.6,2.15,8.35],[1.6,2.15,-4]])
  for (const {kind,mat,layer,matrices} of batches.values()) {
    const batch = new InstancedMesh(shapes[kind], materials[mat], matrices.length)
    matrices.forEach((matrix, index) => { batch.setMatrixAt(index, matrix) })
    batch.castShadow = true; batch.receiveShadow = true
    batch.computeBoundingSphere(); layer.add(batch)
  }
  return { root, buildings, equipment, fans, dispose() {
    root.traverse(object => { if (object instanceof InstancedMesh) object.dispose() })
    Object.values(shapes).forEach(shape => { shape.dispose() })
    Object.values(materials).forEach(material => { material.dispose() })
  } }
}
