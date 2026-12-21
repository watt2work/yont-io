// Original cutaways, in metres. Named layers live inside their parent instrument in the equipment GLB.
import { BufferGeometry, Float32BufferAttribute } from 'three'

const pi = Math.PI
const face = [pi / 2, 0, 0]

// A rectangular winding strip. Its open front exposes the successive radial layers of the central leg.
export function windingStrip(inner, outer, gap, rise) {
  const points = [],
    uvs = [],
    indices = []
  const steps = 36
  for (let step = 0; step <= steps; step++) {
    const t = step / steps,
      angle = gap / 2 + t * (2 * pi - gap)
    for (const [r, y] of [
      [outer, -0.43],
      [outer, 0.43],
      [inner, 0.43],
      [inner, -0.43],
    ]) {
      points.push(Math.sin(angle) * r, y + rise * (t - 0.5), Math.cos(angle) * r)
      uvs.push(t, y + 0.5)
    }
    if (!step) continue
    const a = (step - 1) * 4,
      b = step * 4
    for (let edge = 0; edge < 4; edge++) {
      const next = (edge + 1) % 4
      indices.push(a + edge, b + edge, a + next, b + edge, b + next, a + next)
    }
  }
  const end = steps * 4
  indices.push(0, 1, 2, 0, 2, 3, end + 2, end + 1, end, end + 3, end + 2, end)
  const geom = new BufferGeometry()
  geom.setAttribute('position', new Float32BufferAttribute(points, 3))
  geom.setAttribute('uv', new Float32BufferAttribute(uvs, 2))
  geom.setIndex(indices)
  const flat = geom.toNonIndexed()
  flat.computeVertexNormals()
  return flat
}

export function panelModule(s, owner, x, inspect) {
  const tilt = 0.37
  const origin = [x, 1.08, -0.22]
  const panel = inspect
    ? s.section(owner, 'PV modül laminatı', origin, [0.96, 0.4, 1], { rotation: [tilt, 0, 0] })
    : s.node(owner, 'panel_A', origin, [tilt, 0, 0])
  const layer = (id, title, travel, point) => (inspect ? s.layer(panel, id, title, travel, point) : panel)
  const frame = layer('frame', 'Alüminyum profil', [0, -0.45, 0], [-0.91, 0.032, 0.42])
  const back = layer('back', 'Arka tabaka ve bağlantı kutusu', [0, 0.09, 0], [-0.38, 0.006, 0.79])
  const cells = layer('cells', 'Silisyum hücreler ve şeritler', [0, 0.83, 0], [-0.66, 0.027, -0.18])
  const glass = layer('glass', 'Ön cam ve kapsülleyici film', [0, 1.48, 0], [-0.54, 0.042, -0.43])

  for (const side of [-1, 1]) {
    s.box(frame, 'edge', [side * 0.92, 0, 0], [0.027, 0.077, 1.79])
    s.box(frame, 'chrome', [side * 0.899, 0.031, 0], [0.046, 0.012, 1.79])
    s.box(frame, 'edge', [0, 0, side * 0.882], [1.82, 0.077, 0.025])
    s.box(frame, 'steel', [0, -0.034, side * 0.862], [1.82, 0.012, 0.056])
    for (const z of [-0.52, 0.53]) {
      s.box(frame, 'chrome', [side * 0.934, 0.034, z], [0.055, 0.019, 0.095])
      s.piece(frame, 'hex', 'steel', [side * 0.949, 0.054, z], [0.026, 0.016, 0.026])
    }
  }
  s.box(back, 'backsheet', [0, 0.001, 0], [1.805, 0.007, 1.727])
  if (inspect) back.userData.layer.direction = [-0.45, -0.85, 1]
  s.round(back, 'rubber', [0, -0.021, 0.52], [0.32, 0.036, 0.19])
  s.box(back, 'pcb', [0, -0.043, 0.52], [0.275, 0.009, 0.151])
  for (const side of [-1, 1]) {
    s.box(back, 'dark', [0, -0.052, 0.52 + side * 0.091], [0.32, 0.054, 0.012])
    s.box(back, 'dark', [side * 0.154, -0.052, 0.52], [0.012, 0.054, 0.17])
    s.piece(back, 'hex', 'dark', [side * 0.182, -0.039, 0.52], [0.056, 0.057, 0.056], [0, 0, pi / 2])
    s.cyl(back, 'rubber', [side * 0.223, -0.039, 0.52], [0.04, 0.054, 0.04], [0, 0, pi / 2])
  }
  for (let i = -1; i <= 1; i++) {
    const x = i * 0.085
    s.box(back, 'copper', [x, -0.05, 0.52], [0.022, 0.007, 0.137])
    s.cyl(back, 'die', [x, -0.064, 0.52], [0.035, 0.064, 0.035], face)
    s.cyl(back, 'chrome', [x, -0.064, 0.539], [0.036, 0.007, 0.036], face)
    for (const side of [-1, 1])
      s.rod(back, 'buswire', [x, -0.063, 0.52 + side * 0.032], [x, -0.052, 0.52 + side * 0.065], 0.007)
  }
  s.box(cells, 'encapsulant', [0, 0.012, 0], [1.798, 0.007, 1.719])
  for (let col = 0; col < 8; col++)
    for (let row = 0; row < 10; row++) {
      const cx = (col - 3.5) * 0.219,
        z = (row - 4.5) * 0.167
      s.piece(cells, 'cell', 'cell', [cx, 0.024, z], [0.21, 0.004, 0.157])
    }
  for (let col = 0; col < 16; col++) s.box(cells, 'buswire', [(col - 7.5) * 0.1095, 0.027, 0], [0.003, 0.0018, 1.664])
  for (const end of [-1, 1]) s.box(cells, 'buswire', [0, 0.026, end * 0.836], [1.69, 0.002, 0.008])
  s.box(glass, 'encapsulant', [0, 0.032, 0], [1.793, 0.004, 1.713])
  s.box(glass, 'pvGlass', [0, 0.038, 0], [1.8, 0.006, 1.72])
  if (inspect) s.referencePoint(cells, [0.12, 0.032, -0.14])
}

export function inverterBridge(s, owner) {
  const root = s.section(owner, 'İnvertör güç modülü', [0, 1.49, 0.13], [1.15, 0.64, 1])
  const plate = s.layer(root, 'plate', 'Isı yayıcı taban', [0, 0, -0.32], [-0.37, 0.26, -0.022])
  const substrate = s.layer(root, 'substrate', 'Seramik altlık ve bakır adalar', [0, 0, 0.07], [-0.2, 0.12, 0.029])
  const dies = s.layer(root, 'dies', 'Yarı iletkenler ve bağ telleri', [0, 0, 0.5], [-0.013, 0.12, 0.072])
  const casework = s.layer(root, 'terminals', 'Gövde ve güç terminalleri', [0, 0, 0.94], [-0.27, -0.31, 0.085])
  s.round(plate, 'copper', [0, 0, -0.055], [0.798, 0.65, 0.056])
  s.round(plate, 'steel', [0, 0, -0.089], [0.82, 0.68, 0.023])
  s.screws(plate, 0, 0, -0.014, 0.735, 0.586)
  s.round(substrate, 'ceramic', [0, 0, -0.004], [0.65, 0.48, 0.032])
  for (const x of [-0.205, 0, 0.205]) {
    for (const y of [-0.12, 0.12]) s.box(substrate, 'copper', [x, y, 0.022], [0.178, 0.185, 0.016])
    s.box(substrate, 'buswire', [x, -0.005, 0.026], [0.034, 0.074, 0.012])
    for (const y of [-0.12, 0.12]) {
      s.box(dies, 'die', [x - 0.017, y, 0.041], [0.085, 0.087, 0.014])
      s.box(dies, 'die', [x + 0.056, y + 0.018, 0.04], [0.035, 0.046, 0.012])
      for (const dy of [-0.024, 0, 0.024])
        s.piece(dies, 'bond', 'chrome', [x - 0.075, y + dy, 0.044], [0.127, 0.053, 0.044])
    }
  }
  for (const side of [-1, 1]) {
    s.box(casework, 'dark', [0, side * 0.256, 0.057], [0.734, 0.032, 0.121])
    s.box(casework, 'dark', [side * 0.351, 0, 0.057], [0.033, 0.49, 0.121])
    for (const x of [-0.26, 0, 0.26]) {
      s.box(casework, 'copper', [x, side * 0.305, 0.063], [0.088, 0.095, 0.037])
      s.piece(casework, 'hex', 'steel', [x, side * 0.313, 0.092], [0.044, 0.019, 0.044], face)
    }
  }
  for (let i = 0; i < 7; i++)
    s.rod(casework, 'bronze', [-0.34, -0.16 + i * 0.047, 0.026], [-0.397, -0.16 + i * 0.047, 0.09], 0.009)
  s.referencePoint(casework, [0.26, 0.31, 0.104])
}

export function batteryDrawer(s, owner, y) {
  const root = s.section(owner, 'Prizmatik hücre çekmecesi', [-0.32, y, 0], [0.48, 0.77, 1], {
    service: [0, 0, 0.45],
  })
  const tray = s.layer(root, 'tray', 'Çekmece ve kılavuz raylar', [0, -0.17, -0.08], [-0.68, -0.034, 0.3])
  const cells = s.layer(root, 'cells', 'Prizmatik hücre bankası', [0, 0.15, 0], [-0.45, 0.073, 0.12])
  const bus = s.layer(root, 'links', 'Hücreler arası baralar', [0, 0.4, 0], [-0.37, 0.1, 0.119])
  const sense = s.layer(root, 'harness', 'Ölçüm kartı ve sıcaklık probu', [0, 0.64, 0.05], [-0.2, 0.119, -0.23])
  s.box(tray, 'steel', [0, -0.082, 0], [1.6, 0.02, 0.58])
  for (const side of [-1, 1]) {
    s.box(tray, 'edge', [side * 0.787, -0.018, 0], [0.021, 0.145, 0.58])
    s.box(tray, 'steel', [side * 0.808, -0.067, -0.016], [0.026, 0.031, 0.62])
    s.box(tray, 'shell', [0, -0.055, side * 0.281], [1.59, 0.074, 0.025])
    s.round(tray, 'dark', [side * 0.689, -0.032, 0.3], [0.13, 0.062, 0.042])
    s.screws(tray, side * 0.68, -0.052, 0.298, 0.12, 0.027)
  }
  for (let row = 0; row < 2; row++)
    for (let col = 0; col < 8; col++) {
      const x = (col - 3.5) * 0.183,
        z = (row - 0.5) * 0.239
      s.round(cells, 'cellWrap', [x, -0.004, z], [0.174, 0.141, 0.223])
      s.box(cells, 'steel', [x, 0.07, z], [0.17, 0.012, 0.218])
      s.round(cells, 'dark', [x, 0.078, z], [0.073, 0.006, 0.04])
      const positiveSide = row === 0 ? 1 : -1
      for (const side of [-1, 1]) {
        s.cyl(cells, side === positiveSide ? 'red' : 'rubber', [x + side * 0.055, 0.082, z], [0.042, 0.021, 0.042])
        s.piece(bus, 'hex', 'chrome', [x + side * 0.055, 0.105, z], [0.028, 0.017, 0.028])
      }
      if (col < 7) s.round(bus, 'copper', [x + 0.0915, 0.095, z], [0.104, 0.011, 0.037])
      s.cyl(bus, 'bronze', [x, 0.112, z + 0.076], [0.012, 0.015, 0.012])
    }
  s.round(bus, 'copper', [0.694, 0.097, 0], [0.037, 0.011, 0.259])
  s.box(sense, 'pcb', [-0.03, 0.111, -0.232], [0.95, 0.014, 0.054])
  for (let i = 0; i < 10; i++) {
    const x = -0.438 + i * 0.086
    s.box(sense, 'die', [x, 0.124, -0.229], [0.038, 0.01, 0.026])
    s.box(sense, 'bronze', [x, 0.124, -0.207], [0.021, 0.004, 0.009])
  }
  for (const side of [-1, 1]) {
    s.rod(sense, 'ochre', [side * 0.69, 0.113, 0.185], [side * 0.69, 0.113, -0.172], 0.009)
    s.rod(sense, 'rubber', [side * 0.69, 0.113, -0.172], [side * 0.43, 0.117, -0.218], 0.014)
  }
  for (let col = 0; col < 8; col++) {
    const x = (col - 3.5) * 0.183 + 0.055
    for (const [row, z] of [-0.119, 0.119].entries()) {
      const lead = x - 0.019 - row * 0.017
      s.rod(sense, 'bronze', [x, 0.106, z], [lead, 0.124, z - 0.019], 0.006)
      s.rod(sense, row ? 'blue' : 'rubber', [lead, 0.124, z - 0.019], [lead, 0.124, -0.18], 0.005)
    }
  }
  s.rod(sense, 'rubber', [-0.67, 0.124, -0.18], [0.68, 0.124, -0.18], 0.018)
  s.box(sense, 'ochre', [0.34, 0.089, 0.156], [0.077, 0.011, 0.055])
  s.wire(
    sense,
    'rubber',
    [
      [0.35, 0.093, 0.156],
      [0.43, 0.119, 0.166],
      [0.61, 0.116, 0.18],
      [0.69, 0.115, 0.173],
    ],
    0.006
  )
  s.referencePoint(sense, [0.34, 0.1, 0.156])
}

export function transformerLeg(s, owner) {
  const root = s.section(owner, 'Trafo sargı kesiti', [0, 0.96, 0.033], [0.46, 0.41, 1])
  const core = s.layer(root, 'core', 'Kademeli sac nüve', [-0.67, 0, 0], [-0.06, 0.39, 0.089])
  const inner = s.layer(root, 'lv', 'Alçak gerilim sargısı', [-0.22, 0.04, 0], [0.13, 0.25, 0.1])
  const paper = s.layer(root, 'insulation', 'Yalıtım ve yağ kanalları', [0.24, 0.06, 0], [0.143, 0.03, 0.142])
  const outer = s.layer(root, 'hv', 'Orta gerilim sargısı', [0.69, 0.09, 0], [0.188, -0.21, 0.155])
  for (let i = -5; i <= 5; i++) {
    const width = 0.124 + 0.095 * Math.sqrt(1 - (i / 5.5) ** 2)
    s.box(core, 'laminate', [0, 0, i * 0.018], [width, 1.02, 0.0168])
  }
  for (const y of [-0.47, 0.47]) s.box(core, 'dark', [0, y, 0.003], [0.277, 0.055, 0.242])
  for (const side of [-1, 1]) {
    s.rod(core, 'steel', [side * 0.093, -0.49, -0.09], [side * 0.093, 0.49, -0.09], 0.017)
    for (const y of [-0.507, 0.507]) s.piece(core, 'hex', 'chrome', [side * 0.093, y, -0.09], [0.031, 0.019, 0.031])
  }
  for (let i = 0; i < 23; i++)
    s.piece(inner, 'innerWinding', 'copper', [0, -0.4 + i * 0.0365, 0], [0.348, 0.0365, 0.348])
  for (let i = 0; i < 37; i++)
    s.piece(
      outer,
      'outerWinding',
      i % 9 === 8 ? 'windingTape' : 'varnish',
      [0, -0.408 + i * 0.0226, 0],
      [0.54, 0.0226, 0.54]
    )
  for (let i = 0; i < 7; i++) {
    const a = 0.74 + i * 0.8
    s.box(paper, 'paper', [Math.sin(a) * 0.2, 0, Math.cos(a) * 0.2], [0.034, 0.835, 0.026], [0, a, 0])
  }
  for (const y of [-0.407, -0.21, 0, 0.21, 0.407])
    s.piece(paper, 'insulatingRing', 'paper', [0, y, 0], [0.422, 0.013, 0.422])
  for (const side of [-1, 1]) {
    s.rod(outer, 'copper', [side * 0.19, side * 0.41, 0.15], [side * 0.2, side * 0.464, 0.156], 0.023)
    s.box(outer, 'copper', [side * 0.2, side * 0.47, 0.176], [0.041, 0.031, 0.074])
  }
  s.referencePoint(outer, [0.2, 0.38, 0.172])
}

export function pyranometer(s, owner) {
  const root = s.section(owner, 'Piranometre optik kesiti', [-0.77, 1.48, 0.008], [0.59, 0.28, 1], {
    rotation: [0.24, 0, 0],
  })
  const body = s.layer(root, 'body', 'Gövde ve tesviye ayakları', [-0.075, -0.15, -0.02], [-0.11, 0.035, 0.041])
  const receiver = s.layer(root, 'detector', 'Soğurucu disk ve termopil', [-0.022, 0.018, 0], [-0.031, 0.081, 0])
  const inner = s.layer(root, 'inner', 'İç cam kubbe', [0.037, 0.177, 0.01], [-0.043, 0.108, 0.025])
  const outer = s.layer(root, 'outer', 'Dış cam kubbe ve siper', [0.11, 0.345, 0.017], [-0.064, 0.137, 0.03])
  s.cyl(body, 'edge', [0, 0.019, 0], [0.237, 0.052, 0.237])
  s.piece(body, 'dish', 'ceramic', [0, 0.05, 0], [0.311, 0.023, 0.311])
  for (const a of [0, 2.09, 4.19]) {
    const x = 0.125 * Math.sin(a),
      z = 0.125 * Math.cos(a)
    s.cyl(body, 'steel', [x, -0.014, z], [0.018, 0.076, 0.018])
    s.piece(body, 'hex', 'dark', [x, -0.047, z], [0.035, 0.013, 0.035])
  }
  for (const y of [0.003, 0.014, 0.026, 0.038]) s.ring(body, 'steel', [0, y, 0], [0.24, 0.24, 0.07], face)
  s.piece(body, 'hex', 'edge', [-0.121, 0.017, 0.023], [0.059, 0.048, 0.059], [0, 0, pi / 2])
  s.cyl(body, 'dark', [-0.154, 0.017, 0.023], [0.036, 0.051, 0.036], [0, 0, pi / 2])
  s.wire(
    body,
    'rubber',
    [
      [-0.17, 0.017, 0.023],
      [-0.188, 0.009, 0.023],
      [-0.205, -0.011, 0.005],
      [-0.218, -0.019, -0.037],
    ],
    0.007
  )
  s.cyl(body, 'ochre', [0.113, 0.063, 0.025], [0.034, 0.006, 0.034])
  s.cyl(body, 'ceramic', [0.113, 0.066, 0.025], [0.011, 0.005, 0.011])
  s.cyl(receiver, 'copper', [0, 0.064, 0], [0.132, 0.014, 0.132])
  s.cyl(receiver, 'ceramic', [0, 0.075, 0], [0.107, 0.009, 0.107])
  for (let i = 0; i < 30; i++) {
    const a = (2 * pi * i) / 30
    s.box(receiver, 'bronze', [0.036 * Math.sin(a), 0.081, 0.036 * Math.cos(a)], [0.0016, 0.001, 0.023], [0, a, 0])
  }
  s.cyl(receiver, 'absorber', [0, 0.083, 0], [0.055, 0.004, 0.055])
  s.ring(inner, 'rubber', [0, 0.067, 0], [0.137, 0.137, 0.09], face)
  s.piece(inner, 'lens', 'optical', [0, 0.069, 0], [0.136, 0.124, 0.136])
  s.piece(outer, 'opticalRing', 'ceramic', [0, 0.061, 0], [0.32, 0.021, 0.32])
  s.ring(outer, 'chrome', [0, 0.072, 0], [0.206, 0.206, 0.11], face)
  s.piece(outer, 'lens', 'glass', [0, 0.073, 0], [0.198, 0.183, 0.198])
  for (const a of [0.75, 2.845, 4.94]) {
    const x = 0.132 * Math.sin(a),
      z = 0.132 * Math.cos(a)
    s.cyl(outer, 'steel', [x, 0.0725, z], [0.022, 0.006, 0.022])
    s.box(outer, 'dark', [x, 0.076, z], [0.013, 0.002, 0.003], [0, a, 0])
  }
  s.referencePoint(receiver, [0, 0.087, 0])
}
