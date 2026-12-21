// Rebuild the original metre-scale, illustrative Plants assemblies with the web lockfile's Three.js.
import { mkdir, writeFile } from 'node:fs/promises'
import {
  BoxGeometry,
  CatmullRomCurve3,
  CylinderGeometry,
  DoubleSide,
  ExtrudeGeometry,
  Group,
  InstancedMesh,
  LatheGeometry,
  Mesh,
  MeshStandardMaterial,
  MeshPhysicalMaterial,
  Object3D,
  Shape,
  SphereGeometry,
  TorusGeometry,
  TubeGeometry,
  Vector3,
  Vector2,
} from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'

import {
  batteryDrawer,
  inverterBridge,
  panelModule,
  pyranometer,
  transformerLeg,
  windingStrip,
} from './solar-section-geometry.mjs'

// GLTFExporter uses the browser FileReader contract when it serializes binary buffers.
globalThis.FileReader = class {
  async readAsArrayBuffer(blob) {
    this.result = await blob.arrayBuffer()
    this.onloadend?.()
  }
}
const palette = {
  shell: [0xc9d2ce, 0.28, 0.46],
  edge: [0x798e93, 0.54, 0.35],
  steel: [0xa8b7b9, 0.74, 0.29],
  chrome: [0xd5dede, 0.82, 0.23],
  dark: [0x2b3941, 0.36, 0.45],
  rubber: [0x19242b, 0.05, 0.73],
  ceramic: [0xddd9ce, 0.12, 0.35],
  copper: [0xc47e49, 0.64, 0.33],
  orange: [0xe89342, 0.18, 0.45],
  red: [0xa7463a, 0.18, 0.5],
  blue: [0x42778f, 0.2, 0.48],
  ochre: [0xe3b75b, 0.17, 0.46],
  pcb: [0x355c50, 0.12, 0.57],
  screen: [0x254453, 0.35, 0.25],
  light: [0x6dd3af, 0.12, 0.36],
  cell: [0x223f61, 0.34, 0.32],
  buswire: [0x93a9bc, 0.45, 0.39],
  sink: [0xb4c1c4, 0.7, 0.27],
  oil: [0x7e9389, 0.34, 0.5],
  enamel: [0x815448, 0.19, 0.22],
  cup: [0x38454b, 0.16, 0.47],
  socbar: [0xffffff, 0.08, 0.48],
  glass: [0xa7cdda, 0.08, 0.12],
  blackglass: [0x273d48, 0.56, 0.16],
  laminate: [0x48505a, 0.66, 0.38],
  varnish: [0xbb642f, 0.58, 0.27],
  windingTape: [0x855033, 0.15, 0.53],
  bronze: [0xdbab60, 0.78, 0.31],
  paper: [0xb99160, 0.02, 0.78],
  cellWrap: [0x426879, 0.21, 0.39],
  backsheet: [0xafbdc4, 0.04, 0.61],
  die: [0x27333e, 0.49, 0.22],
  absorber: [0x10171b, 0.01, 0.87],
}
const materials = Object.fromEntries(
  Object.entries(palette).map(([name, [color, metalness, roughness]]) => {
    const m = new MeshStandardMaterial({ name, color, metalness, roughness })
    return [name, m]
  })
)
materials.cup.side = DoubleSide
function opticalMaterial(name, color, opacity, roughness) {
  return new MeshPhysicalMaterial({
    name,
    color,
    metalness: 0.04,
    roughness,
    transparent: true,
    opacity,
    depthWrite: false,
    clearcoat: 1,
    clearcoatRoughness: roughness,
    ior: 1.51,
  })
}
materials.glass = opticalMaterial('glass', 0xc0dfeb, 0.23, 0.08)
materials.optical = opticalMaterial('optical', 0x9cc3d6, 0.39, 0.09)
for (const [name, thickness] of [
  ['optical', 0.002],
  ['glass', 0.0032],
]) {
  const lens = materials[name]
  lens.transparent = false
  lens.opacity = 1
  lens.depthWrite = true
  lens.transmission = 0.89
  lens.thickness = thickness
  lens.attenuationColor.setHex(0x9ec4d6)
  lens.attenuationDistance = 0.16
}
const glassProfile = []
for (let i = 0; i <= 16; i++) {
  const a = (Math.PI * i) / 32
  glassProfile.push(new Vector2(0.5 * Math.cos(a), 0.5 * Math.sin(a)))
}
for (let i = 16; i >= 0; i--) {
  const a = (Math.PI * i) / 32
  glassProfile.push(new Vector2(0.475 * Math.cos(a), 0.475 * Math.sin(a)))
}
glassProfile.push(glassProfile[0].clone())
materials.pvGlass = opticalMaterial('pvGlass', 0x8db3c2, 0.16, 0.1)
materials.encapsulant = opticalMaterial('encapsulant', 0xe4ebe2, 0.055, 0.27)
const lens = new LatheGeometry(glassProfile, 48)
lens.normalizeNormals()
const cellShape = new Shape()
  .moveTo(-0.43, -0.5)
  .lineTo(0.43, -0.5)
  .lineTo(0.5, -0.43)
  .lineTo(0.5, 0.43)
  .lineTo(0.43, 0.5)
  .lineTo(-0.43, 0.5)
  .lineTo(-0.5, 0.43)
  .lineTo(-0.5, -0.43)
  .closePath()
const blade = new Shape()
  .moveTo(0.03, 0.025)
  .bezierCurveTo(0.12, 0.11, 0.27, 0.11, 0.35, 0.03)
  .bezierCurveTo(0.29, -0.045, 0.16, -0.07, 0.06, -0.035)
  .closePath()
const shapes = {
  box: new BoxGeometry(1, 1, 1),
  round: new RoundedBoxGeometry(1, 1, 1, 2, 0.07),
  cyl: new CylinderGeometry(0.5, 0.5, 1, 24),
  hex: new CylinderGeometry(0.5, 0.5, 1, 6),
  dish: new CylinderGeometry(0.42, 0.5, 1, 32),
  sphere: new SphereGeometry(0.5, 24, 16),
  cell: new ExtrudeGeometry(cellShape, { depth: 1, bevelEnabled: false }).translate(0, 0, -0.5).rotateX(-Math.PI / 2),
  dome: new SphereGeometry(0.5, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2),
  ring: new TorusGeometry(0.475, 0.025, 8, 40),
  innerWinding: windingStrip(0.371, 0.5, 1.68, 0.96),
  outerWinding: windingStrip(0.407, 0.5, 1.42, 0.95),
  insulatingRing: windingStrip(0.407, 0.5, 1.52, 0),
  opticalRing: windingStrip(0.307, 0.5, 0, 0),
  lens,
  bond: new TubeGeometry(
    new CatmullRomCurve3([
      new Vector3(0, 0, 0),
      new Vector3(0.25, 0, 0.76),
      new Vector3(0.57, 0, 1),
      new Vector3(1, 0, 0),
    ]),
    9,
    0.04,
    6,
    false
  ),
  blade: new ExtrudeGeometry(blade, { depth: 0.024, bevelEnabled: false, curveSegments: 8 }),
}
const target = new URL('../src/plants/solar/media/models/', import.meta.url)
const pi = Math.PI,
  v = (a) => new Vector3(...a)

function assembly(zone) {
  const root = new Group()
  root.name = zone
  const batches = new Map()
  function group(name, explode = [0, 0, 0], anchor) {
    const g = new Group()
    g.name = name
    g.userData.explode = explode
    root.add(g)
    batches.set(g, new Map())
    if (anchor) {
      g.userData.sensor = name
      const a = new Object3D()
      a.name = 'anchor_' + name
      a.position.set(...anchor)
      g.add(a)
    }
    return g
  }
  function node(parent, name, at = [0, 0, 0], angles = [0, 0, 0]) {
    const child = new Group()
    child.name = name
    child.position.set(...at)
    child.rotation.set(...angles)
    parent.add(child)
    batches.set(child, new Map())
    return child
  }
  function section(parent, title, at, direction, { rotation = [0, 0, 0], service = [0, 0, 0] } = {}) {
    const child = node(parent, 'inner_section', at, rotation)
    child.userData.section = { title, direction, service }
    return child
  }
  function layer(section, id, label, travel, point) {
    const child = node(section, 'layer_' + id)
    child.userData.layer = { id, label, travel, point }
    return child
  }
  function referencePoint(layer, at) {
    const anchor = new Object3D()
    anchor.name = 'section_anchor'
    anchor.position.set(...at)
    layer.add(anchor)
  }
  function piece(g, form, material, at, size, angles = [0, 0, 0], quat) {
    const key = form + '-' + material,
      map = batches.get(g)
    if (!map.has(key)) map.set(key, { form, material, poses: [] })
    const p = new Object3D()
    p.position.set(...at)
    p.scale.set(...size)
    if (quat) p.quaternion.copy(quat)
    else p.rotation.set(...angles)
    p.updateMatrix()
    map.get(key).poses.push(p.matrix)
  }
  const box = (g, m, p, s, r) => piece(g, 'box', m, p, s, r)
  const round = (g, m, p, s, r) => piece(g, 'round', m, p, s, r)
  const cyl = (g, m, p, s, r) => piece(g, 'cyl', m, p, s, r)
  const ring = (g, m, p, s, r) => piece(g, 'ring', m, p, s, r)
  const sphere = (g, m, p, s, r) => piece(g, 'sphere', m, p, s, r)
  function rod(g, m, a, b, diameter) {
    const d = v(b).sub(v(a)),
      p = new Object3D()
    p.quaternion.setFromUnitVectors(new Vector3(0, 1, 0), d.clone().normalize())
    piece(g, 'cyl', m, v(a).lerp(v(b), 0.5).toArray(), [diameter, d.length(), diameter], undefined, p.quaternion)
  }
  function wire(g, m, points, radius) {
    const curve = new CatmullRomCurve3(points.map(v), false, 'centripetal')
    g.add(new Mesh(new TubeGeometry(curve, Math.max(12, points.length * 4), radius, 8, false), materials[m]))
  }
  function screws(g, x, y, z, w, h) {
    for (const dx of [-w / 2, w / 2])
      for (const dy of [-h / 2, h / 2])
        piece(g, 'hex', 'chrome', [x + dx, y + dy, z], [0.032, 0.018, 0.032], [pi / 2, 0, 0])
  }
  function vent(g, x, y, z, w, n) {
    round(g, 'dark', [x, y, z], [w, 0.036 * n + 0.045, 0.026])
    for (let i = 0; i < n; i++)
      box(g, 'edge', [x, y + (i - (n - 1) / 2) * 0.036, z + 0.02], [w - 0.038, 0.014, 0.03], [-0.24, 0, 0])
  }
  function plate(g, x, y, z, w, h) {
    box(g, 'ceramic', [x, y, z], [w, h, 0.009])
    for (let i = 0; i < 3; i++)
      box(
        g,
        'dark',
        [x - w * 0.06, y + h * (0.22 - i * 0.22), z + 0.006],
        [w * (i === 0 ? 0.72 : 0.51), h * 0.075, 0.003]
      )
  }
  function rackFrame(g, w, h, d) {
    round(g, 'dark', [0, 0.085, 0], [w + 0.12, 0.17, d + 0.1])
    box(g, 'shell', [0, h / 2 + 0.08, -d / 2], [w, h, 0.06])
    for (const side of [-1, 1]) {
      box(g, 'edge', [(side * w) / 2, h / 2 + 0.08, 0], [0.055, h, d])
      for (const z of [-d / 2, d / 2]) box(g, 'steel', [(side * w) / 2, h / 2 + 0.08, z], [0.065, h + 0.08, 0.065])
    }
    for (const y of [0.16, h + 0.06]) box(g, 'steel', [0, y, d / 2], [w, 0.055, 0.06])
    box(g, 'shell', [0, h + 0.1, 0], [w + 0.11, 0.085, d + 0.1])
  }
  function door(g, x, y, z, w, h) {
    round(g, 'shell', [x, y, z], [w, h, 0.055])
    for (const dy of [-0.35, 0.35]) box(g, 'steel', [x - w * 0.47, y + dy * h, z + 0.042], [0.045, 0.12, 0.035])
    round(g, 'dark', [x + w * 0.4, y, z + 0.05], [0.055, 0.185, 0.045])
    plate(g, x - w * 0.22, y + h * 0.3, z + 0.033, w * 0.32, h * 0.065)
    vent(g, x, y - h * 0.3, z + 0.042, w * 0.65, 5)
  }
  function fan(g, x, y, z, d) {
    round(g, 'dark', [x, y, z], [d, d, 0.12])
    cyl(g, 'rubber', [x, y, z + 0.068], [d * 0.86, 0.04, d * 0.86], [pi / 2, 0, 0])
    for (let i = 0; i < 7; i++)
      piece(g, 'blade', 'edge', [x, y, z + 0.104], [d * 1.12, d * 1.12, d * 0.7], [0, 0, (i * 2 * pi) / 7 + 0.13])
    cyl(g, 'dark', [x, y, z + 0.135], [d * 0.28, 0.055, d * 0.28], [pi / 2, 0, 0])
    for (const s of [0.36, 0.59, 0.81]) ring(g, 'steel', [x, y, z + 0.15], [d * s, d * s, d * 0.32])
    for (const a of [0, pi / 3, -pi / 3]) box(g, 'steel', [x, y, z + 0.15], [0.009, d * 0.83, 0.01], [0, 0, a])
    screws(g, x, y, z + 0.075, d * 0.87, d * 0.87)
  }
  function finish() {
    for (const [g, map] of batches)
      for (const { form, material, poses } of map.values()) {
        const geo = shapes[form],
          mat = materials[material]
        let mesh
        if (poses.length === 1) {
          mesh = new Mesh(geo, mat)
          poses[0].decompose(mesh.position, mesh.quaternion, mesh.scale)
        } else {
          mesh = new InstancedMesh(geo, mat, poses.length)
          poses.forEach((matrix, i) => { mesh.setMatrixAt(i, matrix) })
        }
        mesh.name = g.name + '_' + form + '_' + material
        g.add(mesh)
      }
    return root
  }
  return {
    group,
    node,
    section,
    layer,
    referencePoint,
    box,
    round,
    cyl,
    ring,
    sphere,
    piece,
    rod,
    wire,
    screws,
    vent,
    plate,
    rackFrame,
    door,
    fan,
    finish,
  }
}

function inverter(s) {
  const { group, box, round, cyl, rod, wire, screws, plate, rackFrame, door, fan } = s
  const base = group('chassis'),
    cover = group('cover', [2.48, 0.12, 0.72])
  rackFrame(base, 3.02, 2.02, 0.92)
  for (const x of [-0.52, 0.53]) box(base, 'edge', [x, 1.1, 0], [0.034, 1.91, 0.9])
  for (const x of [-1, 0, 1]) door(cover, x, 1.09, 0.5, 0.95, 1.84)
  const input = group('busV', [-0.75, 0.1, 0.22], [-1.02, 1.1, 0.32])
  for (const y of [0.63, 1.45]) box(input, 'steel', [-1, y, -0.23], [0.82, 0.07, 0.15])
  for (let i = 0; i < 4; i++) {
    const x = -1.34 + i * 0.22
    for (const y of [0.85, 1.36]) round(input, 'dark', [x, y, 0.02], [0.15, 0.22, 0.27])
    cyl(input, 'ceramic', [x, 1.1, 0.1], [0.106, 0.4, 0.106])
    for (const y of [0.91, 1.28]) cyl(input, 'chrome', [x, y, 0.1], [0.115, 0.068, 0.115])
    wire(
      input,
      i % 2 ? 'rubber' : 'red',
      [
        [x, 1.47, 0.09],
        [x, 1.7, 0.035],
        [x + 0.06, 1.77, -0.16],
        [x + 0.085, 1.82, -0.2],
      ],
      0.024
    )
    wire(
      input,
      'rubber',
      [
        [x, 0.73, 0.08],
        [x, 0.47, 0.1],
        [x - 0.035, 0.34, 0.29],
        [x - 0.035, 0.22, 0.31],
      ],
      0.033
    )
  }
  plate(input, -1.02, 1.57, 0.12, 0.51, 0.09)
  const drive = group('pv', [0, 0.35, 0.65], [0, 1.5, 0.38])
  box(drive, 'dark', [0.01, 1.28, -0.1], [0.92, 1.34, 0.23])
  for (const x of [-0.29, 0, 0.29]) {
    box(drive, 'copper', [x, 0.88, 0.16], [0.095, 0.68, 0.085])
    screws(drive, x, 0.91, 0.214, 0.045, 0.4)
    cyl(drive, 'rubber', [x, 0.48, -0.01], [0.22, 0.34, 0.22])
    cyl(drive, 'chrome', [x, 0.66, -0.01], [0.21, 0.027, 0.21])
    box(drive, 'copper', [x, 1.95, -0.1], [0.11, 0.17, 0.1])
  }
  inverterBridge(s, drive)
  const cooling = group('sink', [0.82, 0.08, 0.24], [0.97, 1.14, 0.4])
  box(cooling, 'sink', [0.78, 1.14, -0.14], [0.39, 1.62, 0.21])
  for (let i = 0; i < 14; i++) box(cooling, 'sink', [0.57 + i * 0.031, 1.14, 0.025], [0.015, 1.58, 0.26])
  for (const y of [0.7, 1.47]) fan(cooling, 1.18, y, 0.1, 0.57)
  for (const y of [0.32, 1.93]) rod(cooling, 'chrome', [0.6, y, -0.1], [1.34, y, -0.1], 0.055)
}

function array(s) {
  const { group, box, round, cyl, rod, wire, screws, plate } = s
  const base = group('chassis'),
    lid = group('cover', [1.0, 0.2, 0.6]),
    tilt = 0.37
  const at = (x, z, h = 0) => [
    x,
    1.08 - z * Math.sin(tilt) + h * Math.cos(tilt),
    z * Math.cos(tilt) + h * Math.sin(tilt) - 0.22,
  ]
  for (const x of [-1.62, -0.43, 0.43, 1.62]) {
    for (const z of [-0.73, 0.55]) {
      const top = at(x, z)
      box(base, 'edge', [x, top[1] / 2, top[2]], [0.064, top[1], 0.065])
      box(base, 'dark', [x, 0.036, top[2]], [0.25, 0.072, 0.22])
    }
    rod(base, 'steel', [x, 0.19, -0.9], at(x, 0.58), 0.04)
  }
  for (const z of [-0.56, 0.56]) box(base, 'steel', at(0, z, -0.075), [3.78, 0.09, 0.1], [tilt, 0, 0])
  for (const [id, x, dx] of [
    ['stringA', -0.97, -0.55],
    ['stringB', 0.97, 0.55],
  ]) {
    const g = group(id, [dx, 0.38, -0.16], at(x, -0.18, 0.07))
    panelModule(s, g, x, id === 'stringB')
    wire(
      g,
      id === 'stringA' ? 'rubber' : 'red',
      [at(x, 0.55, -0.12), [x, 0.68, 0.55], [x * 0.42, 0.4, 0.7], [x * 0.26, 0.42, 0.93]],
      0.019
    )
  }
  // The thermoprobe contacts the backsheet. Its visible edge clip carries the same sensor cable.
  const temp = group('module', [0, 0.1, 0.81], at(-0.51, 0.89, -0.015))
  cyl(temp, 'chrome', at(-0.97, 0.02, -0.016), [0.118, 0.028, 0.118], [tilt, 0, 0])
  round(temp, 'dark', at(-0.97, 0.02, -0.033), [0.15, 0.032, 0.075], [tilt, 0, 0])
  box(temp, 'steel', at(-0.51, 0.886, -0.012), [0.064, 0.068, 0.055], [tilt, 0, 0])
  wire(
    temp,
    'blue',
    [
      at(-0.93, 0.02, -0.035),
      at(-0.68, 0.3, -0.04),
      at(-0.56, 0.62, -0.08),
      at(-0.51, 0.88, -0.045),
      [-0.51, 0.59, 0.7],
      [-0.45, 0.42, 0.8],
      [-0.32, 0.4, 0.92],
    ],
    0.012
  )
  const combiner = group('dc', [0, 0.1, 0.77], [0, 0.68, 1.04])
  for (const x of [-0.42, 0.42]) box(base, 'steel', [x, 0.31, 0.9], [0.055, 0.62, 0.055])
  round(combiner, 'shell', [0, 0.62, 0.85], [1.06, 0.69, 0.15])
  box(combiner, 'dark', [0, 0.62, 0.939], [0.98, 0.6, 0.026])
  for (let i = 0; i < 6; i++) {
    const x = (i - 2.5) * 0.145
    round(combiner, 'ceramic', [x, 0.69, 0.99], [0.105, 0.28, 0.09])
    box(combiner, 'red', [x, 0.7, 1.045], [0.067, 0.065, 0.025])
    cyl(combiner, 'rubber', [x, 0.35, 0.91], [0.06, 0.105, 0.06])
  }
  box(combiner, 'copper', [0, 0.48, 0.98], [0.87, 0.037, 0.046])
  screws(combiner, 0, 0.62, 0.96, 0.91, 0.5)
  round(lid, 'shell', [0, 0.62, 1.075], [1.02, 0.68, 0.045])
  plate(lid, -0.18, 0.66, 1.1, 0.35, 0.14)
}

function storage(s) {
  const { group, box, round, cyl, wire, screws, vent, plate, rackFrame, door } = s
  const base = group('chassis'),
    cover = group('cover', [2.02, 0.15, 0.68])
  rackFrame(base, 2.54, 2.2, 0.84)
  for (const x of [-0.63, 0.63]) door(cover, x, 1.2, 0.46, 1.18, 2.0)
  const cells = group('rack', [-0.42, 0.08, 0.63], [-0.35, 1.06, 0.43])
  for (const x of [-1.16, 0.0, 0.51]) box(cells, 'steel', [x, 1.08, 0.24], [0.055, 1.56, 0.11])
  for (let row = 0; row < 6; row++) {
    const y = 0.38 + row * 0.219
    round(cells, 'dark', [-0.32, y, -0.015], [1.63, 0.195, 0.58])
    round(cells, 'shell', [-0.32, y, 0.297], [1.6, 0.177, 0.045])
    for (const x of [-0.99, 0.34]) round(cells, 'dark', [x, y, 0.338], [0.089, 0.116, 0.065])
    for (const x of [-0.86, 0.21]) {
      cyl(cells, 'orange', [x, y, 0.346], [0.085, 0.074, 0.085], [pi / 2, 0, 0])
      wire(
        cells,
        'orange',
        [
          [x, y, 0.381],
          [x, y - 0.045, 0.413],
          [x + 0.055, y - 0.084, 0.438],
          [x + 0.085, y - 0.084, 0.422],
        ],
        0.016
      )
    }
    vent(cells, -0.49, y, 0.334, 0.45, 3)
    box(cells, 'light', [0.03, y + 0.036, 0.337], [0.034, 0.023, 0.012])
    screws(cells, -0.32, y, 0.329, 1.5, 0.117)
  }
  batteryDrawer(s, cells, 0.38 + 6 * 0.219)
  const bms = group('soc', [0, 0.59, 0.18], [-0.41, 1.94, 0.41])
  round(bms, 'dark', [-0.3, 1.94, 0.02], [1.7, 0.34, 0.62])
  box(bms, 'shell', [-0.3, 1.94, 0.35], [1.64, 0.3, 0.039])
  round(bms, 'rubber', [-0.51, 1.95, 0.382], [0.58, 0.19, 0.032])
  box(bms, 'screen', [-0.51, 1.95, 0.402], [0.5, 0.13, 0.012])
  for (let i = 0; i < 5; i++) box(bms, 'socbar', [-0.68 + i * 0.081, 1.95, 0.412], [0.058, 0.067, 0.006])
  for (let i = 0; i < 3; i++)
    cyl(bms, i === 2 ? 'ochre' : 'dark', [0.02 + i * 0.13, 1.96, 0.39], [0.077, 0.034, 0.077], [pi / 2, 0, 0])
  const output = group('battery', [0.66, 0.03, 0.28], [0.85, 1.25, 0.39])
  box(output, 'edge', [0.86, 1.12, -0.12], [0.58, 1.62, 0.16])
  for (const [x, m] of [
    [0.71, 'red'],
    [1, 'rubber'],
  ]) {
    box(output, 'copper', [x, 1.22, 0.025], [0.105, 1.1, 0.073])
    for (const y of [0.83, 1.34]) {
      round(output, 'dark', [x, y, 0.15], [0.215, 0.33, 0.2])
      round(output, 'orange', [x, y, 0.27], [0.138, 0.165, 0.09])
    }
    wire(
      output,
      m,
      [
        [x, 0.8, 0.28],
        [x, 0.6, 0.35],
        [x + 0.046, 0.46, 0.32],
        [x + 0.046, 0.22, 0.14],
      ],
      0.035
    )
  }
  plate(output, 0.86, 1.85, 0.03, 0.45, 0.12)
}

function grid(s) {
  const { group, box, round, cyl, rod, wire, screws, plate, ring } = s
  const base = group('chassis'),
    cover = group('cover', [3.17, 0.17, 0.75])
  box(base, 'edge', [0, 0.09, 0], [2.78, 0.18, 1.7])
  for (const x of [-0.94, 0.94]) box(base, 'dark', [x, 0.17, 0], [0.21, 0.19, 1.76])
  const oil = group('oil', [-0.55, 0.12, 0.03], [-0.93, 1.97, 0.794])
  box(oil, 'oil', [0, 0.32, 0], [2.4, 0.18, 1.35])
  box(oil, 'oil', [0, 0.98, -0.65], [2.4, 1.25, 0.085])
  for (const x of [-1.17, 1.17]) box(oil, 'oil', [x, 0.97, 0], [0.075, 1.26, 1.35])
  for (const side of [-1, 1]) {
    for (let i = 0; i < 15; i++) box(oil, 'oil', [side * 1.36, 0.98, -0.51 + i * 0.075], [0.35, 1.02, 0.029])
    for (const y of [0.47, 1.46]) rod(oil, 'edge', [side * 1.38, y, -0.55], [side * 1.38, y, 0.56], 0.072)
  }
  cyl(oil, 'oil', [-0.93, 1.97, 0], [0.43, 1.5, 0.43], [pi / 2, 0, 0])
  ring(oil, 'chrome', [-0.93, 1.97, 0.747], [0.39, 0.39, 0.3])
  cyl(oil, 'ceramic', [-0.93, 1.97, 0.764], [0.29, 0.023, 0.29], [pi / 2, 0, 0])
  const dial = { min: 0, max: 120, sweep: pi * 1.5 }
  for (let mark = 0; mark <= 12; mark++) {
    const angle = (mark / 12 - 0.5) * dial.sweep
    box(
      oil,
      'dark',
      [-0.93 + Math.sin(angle) * 0.112, 1.97 + Math.cos(angle) * 0.112, 0.78],
      [0.009, 0.022, 0.006],
      [0, 0, -angle]
    )
  }
  const pointer = new Group()
  pointer.name = 'oil_pointer'
  pointer.position.set(-0.93, 1.97, 0.787)
  pointer.userData.dial = dial
  const needle = new Mesh(shapes.box, materials.red)
  needle.scale.set(0.012, 0.103, 0.009)
  needle.position.y = 0.045
  pointer.add(needle)
  oil.add(pointer)
  cyl(oil, 'chrome', [-0.93, 1.97, 0.795], [0.027, 0.012, 0.027], [pi / 2, 0, 0])
  wire(
    oil,
    'edge',
    [
      [-0.93, 1.76, -0.41],
      [-0.95, 1.6, -0.51],
      [-1.12, 1.52, -0.51],
    ],
    0.054
  )
  cyl(oil, 'ceramic', [-1.12, 1.59, 0.44], [0.143, 0.05, 0.143], [pi / 2, 0, 0])
  rod(oil, 'copper', [-1.12, 1.52, 0.4], [-1.12, 1.38, 0.38], 0.035)
  round(cover, 'oil', [0, 0.95, 0.671], [2.33, 1.22, 0.07])
  plate(cover, 0.59, 1.13, 0.716, 0.49, 0.27)
  for (const x of [-0.9, -0.6, -0.3, 0, 0.3, 0.6, 0.9]) box(cover, 'edge', [x, 0.93, 0.716], [0.037, 1.06, 0.046])
  const mv = group('mv', [0.42, 1.28, 0.14], [0.68, 2.2, -0.03])
  box(mv, 'oil', [0, 1.62, 0], [2.4, 0.09, 1.38])
  for (const x of [-0.65, 0, 0.65]) {
    if (x === 0) transformerLeg(s, mv)
    else {
      round(mv, 'laminate', [x, 0.94, 0], [0.23, 1.1, 0.25])
      for (let i = 0; i < 33; i++)
        cyl(mv, i % 8 ? 'varnish' : 'windingTape', [x, 0.542 + i * 0.025, 0.035], [0.5, 0.023, 0.52])
    }
    cyl(mv, 'chrome', [x, 1.7, 0], [0.29, 0.07, 0.29])
    cyl(mv, 'enamel', [x, 1.99, 0], [0.147, 0.6, 0.147])
    for (let i = 0; i < 6; i++)
      s.piece(mv, 'dish', 'enamel', [x, 1.78 + i * 0.079, 0], [0.292 - i * 0.012, 0.052, 0.292 - i * 0.012])
    cyl(mv, 'chrome', [x, 2.3, 0], [0.11, 0.13, 0.11])
    box(mv, 'copper', [x, 2.33, 0.085], [0.097, 0.058, 0.22])
  }
  for (const y of [0.41, 1.46]) box(mv, 'dark', [0, y, -0.02], [1.95, 0.13, 0.24])
  screws(mv, 0, 1.63, 0.716, 2.1, 0.048)
}

function weather(s) {
  const { group, box, round, cyl, rod, wire, piece, plate } = s
  const base = group('chassis'),
    cover = group('cover', [0.62, 0.04, 0.36])
  round(base, 'edge', [0, 0.05, 0], [0.68, 0.1, 0.68])
  cyl(base, 'steel', [0, 1.05, 0], [0.087, 2.0, 0.087])
  for (const x of [-0.2, 0.2])
    for (const z of [-0.2, 0.2]) piece(base, 'hex', 'chrome', [x, 0.111, z], [0.069, 0.04, 0.069])
  rod(base, 'steel', [-0.98, 1.38, 0], [0.84, 1.38, 0], 0.067)
  rod(base, 'steel', [-0.81, 1.39, 0], [0, 0.99, 0], 0.039)
  for (let i = 0; i < 3; i++) {
    const a = (i * 2 * pi) / 3,
      x = 0.22 * Math.cos(a),
      z = 0.22 * Math.sin(a)
    rod(base, 'dark', [0, 2.05, 0], [x, 2.05, z], 0.02)
    const pose = new Object3D()
    pose.quaternion.setFromUnitVectors(new Vector3(0, -1, 0), new Vector3(-Math.sin(a), 0, Math.cos(a)))
    piece(base, 'dome', 'cup', [x, 2.05, z], [0.142, 0.142, 0.142], undefined, pose.quaternion)
  }
  for (const y of [0.95, 1.38, 1.84]) {
    cyl(base, 'edge', [0, y, 0], [0.106, 0.067, 0.106])
    box(base, 'steel', [0.06, y, 0.02], [0.045, 0.027, 0.047])
  }
  cyl(base, 'dark', [0, 1.99, 0], [0.085, 0.18, 0.085])
  round(base, 'shell', [0, 0.65, 0.09], [0.45, 0.43, 0.22])
  box(base, 'pcb', [0, 0.65, 0.213], [0.38, 0.34, 0.025])
  for (let i = 0; i < 5; i++) box(base, 'ceramic', [-0.14 + i * 0.072, 0.68, 0.234], [0.052, 0.12, 0.035])
  round(cover, 'shell', [0, 0.65, 0.245], [0.43, 0.408, 0.035])
  plate(cover, -0.017, 0.67, 0.266, 0.25, 0.091)
  const sun = group('poa', [-0.19, 0.39, 0.12], [-0.77, 1.6, 0.025])
  const p = [-0.77, 1.46, 0]
  box(sun, 'steel', p, [0.53, 0.043, 0.45], [0.24, 0, 0])
  pyranometer(s, sun)
  wire(
    sun,
    'rubber',
    [
      [-0.64, 1.5, 0.026],
      [-0.58, 1.39, 0.09],
      [-0.32, 1.35, 0.067],
      [-0.06, 1.35, 0.05],
    ],
    0.014
  )
  const temp = group('ambient', [0.24, 0.11, 0.24], [0.69, 1.18, 0.035])
  rod(temp, 'steel', [0.69, 1.37, 0], [0.69, 1.03, 0], 0.045)
  for (let i = 0; i < 8; i++) piece(temp, 'dish', 'ceramic', [0.69, 1.01 + i * 0.047, 0], [0.33, 0.036, 0.33])
  cyl(temp, 'ceramic', [0.69, 1.37, 0], [0.35, 0.035, 0.35])
  rod(temp, 'copper', [0.69, 0.97, 0], [0.69, 0.89, 0], 0.04)
  wire(
    temp,
    'rubber',
    [
      [0.69, 0.91, 0],
      [0.64, 0.86, 0.045],
      [0.43, 1.08, 0.055],
      [0.18, 1.36, 0.06],
    ],
    0.013
  )
}

await mkdir(target, { recursive: true })
for (const [zone, build] of Object.entries({ array, inverter, grid, storage, weather })) {
  const studio = assembly(zone)
  build(studio)
  const bytes = await new GLTFExporter().parseAsync(studio.finish(), { binary: true })
  await writeFile(new URL(zone + '.glb', target), new Uint8Array(bytes))
  console.log(zone, Math.round(bytes.byteLength / 1024) + ' KiB')
}
