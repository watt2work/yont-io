import { type BufferGeometry, DoubleSide, ExtrudeGeometry, Mesh, Shape, TorusGeometry, MeshBasicMaterial, type MeshStandardMaterial, type Object3D, Vector3 } from 'three'
import type { BosPart } from './navigation'

// Inside views of the yard's power equipment. Every part is representative and numbered to match the side panel.
export type Pattern = 'grain' | 'gravel' | 'slab' | 'ribs' | 'brushed' | 'tread' | 'fence' | 'perf' | 'hex' | 'grid' | 'louver' | 'stones' | 'grass' | 'galv' | 'powder' | 'asphalt'
export type Kit = {
  shape: (key: string, make: () => BufferGeometry) => BufferGeometry
  box: (material: MeshStandardMaterial | MeshBasicMaterial, x: number, y: number, z: number, w: number, h: number, d: number) => Mesh
  cylinder: (material: MeshStandardMaterial, x: number, y: number, z: number, r: number, h: number, turn?: 'y' | 'x' | 'z', arc?: number) => Mesh
  mat: (color: string, roughness?: number, metalness?: number, kind?: Pattern, repeat?: [number, number], bump?: number) => MeshStandardMaterial
  ground: (size: number, material: MeshStandardMaterial, y?: number) => void
  label: (text: string, x: number, y: number, z: number, size?: number) => void
  claim: (key: string, start: number) => void
  add: (item: Object3D) => void
  count: () => number
  decal: (kind: string) => MeshStandardMaterial
}
type View = { span: number; focus: Vector3 }
const studio = (k: Kit) => k.ground(60, k.mat('#8d9fae', .69, .05, 'grain', [15, 15], .045))
const screen = () => new MeshBasicMaterial({ color: '#1d4d7a' })

export function fanBlade(k: Kit) {
  return k.shape('fan/blade', () => {
    const outline = new Shape()
    outline.moveTo(.07, -.035)
    outline.bezierCurveTo(.19, -.125, .36, -.115, .392, -.045)
    outline.quadraticCurveTo(.406, .026, .356, .143)
    outline.bezierCurveTo(.264, .047, .195, .039, .07, .035)
    outline.closePath()
    return new ExtrudeGeometry(outline, { depth: .013, bevelSize: .005, bevelThickness: .005, bevelSegments: 2, curveSegments: 10 })
  })
}

/** Representative inspection models with an open front and individually selectable assemblies. */
export function buildAuxiliary(k: Kit, kind: BosPart): View {
  studio(k)
  const shell = k.mat('#dce2e6', .48, .2, 'powder')
  const steel = k.mat('#8d9ba5', .32, .68, 'brushed')
  const dark = k.mat('#283842', .59, .22)
  const blue = k.mat('#30738d', .47, .25)
  const copper = k.mat('#ad744b', .36, .7, 'brushed')
  const red = k.mat('#b94039', .44, .25)
  const green = k.mat('#38a876', .42, .1)
  const graphite = k.mat('#243847', .38, .46, 'powder', [2, 2], .04)
  const panel = k.mat('#a4b3bb', .6, .24, 'powder', [3, 4], .05)
  const grille = k.mat('#475764', .55, .4, 'perf', [4, 6], .12)
  const bolt = (x: number, y: number, z: number) => k.cylinder(steel, x, y, z, .026, .024, 'x')
  k.box(graphite, 0, .11, 0, 4.78, .2, 1.76)
  k.box(steel, 0, .235, 0, 4.82, .065, 1.8)
  k.box(shell, 0, 1.43, -.8, 4.8, 2.45, .13)
  k.box(shell, 0, 2.69, -.18, 4.86, .12, 1.45)
  k.box(graphite, 0, 2.61, .51, 4.77, .055, .06)
  for (const x of [-2.36, 2.36]) k.box(shell, x, 1.44, -.11, .085, 2.4, 1.48)
  for (const x of [-1.56, 0, 1.56]) {
    k.box(panel, x, 1.44, -.7, 1.46, 2.23, .085)
    k.box(graphite, x, .12, .88, 1.42, .12, .025)
    for (const dx of [-.64, .64]) bolt(x + dx, .12, .9)
    for (const y of [.52, 2.19]) k.box(steel, x, y, -.6, 1.46, .095, .12)
  }
  for (const x of [-2.33, -.78, .78, 2.33]) {
    k.box(steel, x, 1.45, -.65, .07, 2.45, .35)
    k.box(shell, x, 1.44, .55, .075, 2.35, .09)
    for (const y of [.37, 2.51]) bolt(x, y, .603)
  }

  const equipment = [
    () => {
      k.box(graphite, -1.56, .32, .05, 1.08, .12, 1.06)
      for (const y of [.49, 1.49]) k.cylinder(steel, -1.56, y, .05, .445, .065)
      k.cylinder(dark, -1.56, .98, .05, .43, 1.25)
      k.cylinder(steel, -1.56, 1.63, .05, .31, .13)
      k.box(blue, -1.56, 1.12, .47, .34, .43, .11)
      k.box(k.decal('plate'), -1.56, 1.12, .53, .27, .31, .01)
      for (const x of [-1.71, -1.41]) {
        k.cylinder(copper, x, 1.89, .05, .045, .47)
        k.cylinder(copper, x, 2.09, -.26, .045, .64, 'x')
        k.cylinder(steel, x, 2.09, .05, .07, .10)
      }
    },
    () => {
      k.box(steel, 0, 1.43, -.12, 1.23, 1.85, .91)
      k.box(grille, 0, 1.43, .345, 1.11, 1.72, .036)
      for (let i = 0; i < 16; i++) k.box(graphite, 0, .64 + i * .105, .38, 1.07, .038, .09).rotation.x = .38
      for (const x of [-.59, .59]) {
        k.cylinder(copper, x, 1.43, .39, .034, 1.76)
        for (const y of [.67, 2.19]) k.cylinder(steel, x, y, .39, .047, .093)
      }
    },
    () => {
      k.box(graphite, 1.56, 1.44, -.15, 1.16, 2.04, .8)
      for (const y of [.95, 1.91]) {
        k.box(panel, 1.56, y, .262, 1.09, .94, .06)
        for (const dx of [-.47, .47]) for (const dy of [-.39, .39]) bolt(1.56 + dx, y + dy, .3)
        k.cylinder(steel, 1.56, y, .31, .454, .075, 'x')
        k.cylinder(dark, 1.56, y, .35, .421, .023, 'x')
        // Swept blades share one bevelled profile across both impellers.
        const profile = fanBlade(k)
        for (let i = 0; i < 7; i++) {
          const blade = new Mesh(profile, steel)
          blade.position.set(1.56, y, .406)
          blade.rotation.z = i * (2 * Math.PI / 7)
          blade.rotateX(.24)
          blade.castShadow = true
          k.add(blade)
        }
        for (const radius of [.19, .26, .33, .4]) {
          const guard = new Mesh(k.shape('fan/ring/' + radius, () => new TorusGeometry(radius, .006, 6, 64)), graphite)
          guard.position.set(1.56, y, .504)
          k.add(guard)
        }
        for (const angle of [0, Math.PI / 2]) k.box(graphite, 1.56, y, .511, .88, .014, .014).rotation.z = angle
        k.cylinder(graphite, 1.56, y, .422, .134, .09, 'x')
        k.cylinder(steel, 1.56, y, .473, .089, .02, 'x')
        bolt(1.56, y, .49)
      }
    },
  ]
  const electronics = (x: number, shelves: number) => {
    k.box(graphite, x, 1.39, -.18, 1.23, 1.99, .91)
    k.box(grille, x, 1.39, .28, 1.09, 1.86, .024)
    for (const dx of [-.56, .56]) {
      k.box(steel, x + dx, 1.39, .32, .066, 1.94, .095)
      for (const y of [.49, 1.39, 2.29]) bolt(x + dx, y, .38)
    }
    k.box(dark, x, 2.05, .35, 1, .38, .16)
    k.box(blue, x - .1, 2.05, .44, .62, .25, .021)
    for (const y of [1.99, 2.09]) k.cylinder(green, x + .35, y, .45, .028, .02, 'x')
    for (let i = 0; i < shelves; i++) {
      const y = .64 + i * (1.22 / shelves)
      k.box(panel, x, y, .34, 1.02, .218, .21)
      for (let j = 0; j < 6; j++) {
        const px = x - .403 + j * .121
        k.box(graphite, px, y, .45, .097, .088, .023)
        k.box(steel, px, y - .022, .465, .062, .018, .009)
      }
      k.cylinder(green, x + .395, y, .454, .026, .02, 'x')
    }
  }
  const assemblies: Record<BosPart, (() => void)[]> = {
    hvac: equipment,
    fire: [
      () => {
        for (const x of [-1.82, -1.31]) {
          k.cylinder(red, x, 1.01, .07, .22, 1.37)
          k.cylinder(graphite, x, .31, .07, .23, .09)
          for (const y of [.59, 1.46]) k.cylinder(steel, x, y, .07, .227, .055)
          k.box(k.decal('plate'), x, 1.05, .293, .22, .28, .01)
          k.cylinder(steel, x, 1.78, .07, .12, .18)
        }
      },
      () => electronics(0, 3),
      () => {
        k.box(red, 1.56, 1.72, .12, .74, .63, .37)
        k.cylinder(red, 1.56, 1.72, .34, .23, .15, 'x')
        k.cylinder(graphite, 1.56, 1.72, .42, .17, .025, 'x')
        k.cylinder(red, 1.56, 1.72, .45, .124, .056, 'x')
        k.box(panel, 1.56, 1.34, -.32, 1.08, 1.79, .56)
        k.box(steel, 1.56, .88, .14, .72, .22, .45)
      },
    ],
    scada: [() => electronics(-1.56, 3), () => electronics(0, 5), () => electronics(1.56, 2)],
    aux: [
      () => {
        k.box(dark, -1.56, 1.36, .02, 1.22, 1.61, .66)
        for (const x of [-1.92, -1.56, -1.2]) {
          k.cylinder(graphite, x, 1.35, .35, .144, 1.25)
          for (let i = 0; i < 12; i++) k.cylinder(copper, x, .8 + i * .099, .35, .159, .089)
        }
        k.box(steel, -1.56, 2.05, .25, 1.2, .13, .61)
      },
      () => electronics(0, 4),
      () => electronics(1.56, 5),
    ],
  }
  assemblies[kind].forEach((assemble, i) => {
    const start = k.count()
    assemble()
    k.claim(`part:${i + 1}`, start)
    k.label(String(i + 1), (i - 1) * 1.56, 2.49, .64, .4)
  })
  return { span: 5.7, focus: new Vector3(0, 1.39, 0) }
}

// Converter (PCS) cabinet, front open: DC disconnector, four power modules, AC filter, controller and roof fans.
export function buildPcs(k: Kit, string = false): View {
  if (string) return stringPcs(k)
  studio(k)
  const body = k.mat('#e9e7e0', .52, .05, 'powder', [2, 2], .06), steel = k.mat('#b9c0c5', .35, .7, 'brushed')
  const dark = k.mat('#2f383f', .55, .35, 'grain', [1, 2], .1), copper = k.mat('#c98b4b', .3, .85, 'brushed')
  k.box(k.mat('#9aa1a4', .55, .6, 'tread', [5, 2], 1.2), 0, .05, 0, 5.6, .1, 2.4)
  k.box(body, 0, 1.3, -1.1, 5.4, 2.5, .06)
  for (const x of [-2.7, 2.7]) k.box(body, x, 1.3, 0, .06, 2.5, 2.26)
  k.box(body, 0, 2.4, -.75, 5.4, .3, .7)

  let start = k.count()
  k.box(k.mat('#5a646b', .5, .4), -2.2, 1.15, -.45, .7, 2, 1.1)
  k.cylinder(k.mat('#b8392b', .5, .2), -2.2, 1.35, .14, .12, .06, 'x')
  k.box(k.mat('#cfb35e', .6, .1), -2.2, 1.8, .105, .16, .12, .01)
  k.claim('part:1', start)
  k.label('1', -2.2, 2.3, .3, .3)

  for (let i = 0; i < 4; i++) {
    const x = -1.45 + i * .62
    start = k.count()
    k.box(steel, x, 1.1, -.45, .55, 1.9, 1.1)
    k.box(dark, x, 1.1, .11, .5, 1.8, .02)
    for (let f = 0; f < 10; f++) k.box(k.mat('#59636b', .5, .5), x, .4 + f * .14, .125, .44, .03, .02)
    k.box(new MeshBasicMaterial({ color: '#16a34a' }), x + .18, 1.95, .125, .05, .05, .01)
    k.claim(`part:${i + 2}`, start)
    k.label(String(i + 2), x, 2.3, .3, .3)
  }
  k.box(copper, -.5, 2.1, -.05, 3.7, .04, .08)

  start = k.count()
  k.box(k.mat('#3d464d', .6, .3), 1.35, .15, -.45, 1, .1, 1)
  for (let c = 0; c < 3; c++) {
    k.cylinder(copper, 1.05 + c * .3, .7, -.45, .13, .75)
    k.box(dark, 1.05 + c * .3, .7, -.45, .08, .95, .08)
  }
  k.box(k.mat('#3d464d', .6, .3), 1.35, 1.2, -.45, 1, .08, .25)
  k.claim('part:6', start)
  k.label('6', 1.35, 1.55, .3, .3)

  start = k.count()
  k.box(dark, 2.2, 1.5, -.6, .55, .9, .55)
  k.box(screen(), 2.2, 1.65, -.32, .38, .22, .01)
  for (const [dx, color] of [[-.1, '#16a34a'], [.1, '#b8392b']] as const) k.box(k.mat(color, .4, .1), 2.2 + dx, 1.35, -.32, .07, .07, .02)
  k.claim('part:7', start)
  k.label('7', 2.2, 2.15, -.3, .3)

  start = k.count()
  for (let f = 0; f < 3; f++) {
    k.cylinder(k.mat('#2b3137', .5, .4), -1.6 + f * 1.6, 2.62, -.75, .28, .14)
    k.cylinder(k.mat('#9aa3a8', .35, .7), -1.6 + f * 1.6, 2.7, -.75, .3, .02)
  }
  k.claim('part:8', start)
  k.label('8', 0, 3, -.75, .3)
  return { span: 7, focus: new Vector3(0, 1.2, 0) }
}

// String converters on their frame: the DC combiner box along the bottom, five converters above it, each with its
// own fans and heat-sink fins, the AC combiner box at the right end and the communication box at the left.
function stringPcs(k: Kit): View {
  studio(k)
  const shell = k.mat('#dfe3e5', .5, .15, 'powder', [1, 1], .05), steel = k.mat('#c3c8cb', .38, .8, 'galv', [1, 4], .05)
  const dark = k.mat('#2f383f', .55, .35, 'grain', [1, 2], .1), cable = k.mat('#1f2226', .55, .05)
  k.box(k.mat('#bdb9b0', .9, 0, 'slab', [3, 1], .3), 0, .1, 0, 5.4, .2, 2)
  for (const x of [-2.45, 2.45]) for (const z of [-.45, .05]) k.box(steel, x, 1.5, z, .08, 2.6, .08)
  for (const y of [1.2, 2.1, 2.75]) k.box(steel, 0, y, -.45, 4.9, .07, .06)
  k.box(steel, 0, 2.85, -.1, 5.2, .04, 1.3)

  let start = k.count()
  k.box(shell, 0, .7, .05, 4.2, .7, .5)
  k.box(dark, 0, .7, .302, .006, .64, .004)
  for (let f = 0; f < 6; f++) k.cylinder(k.mat('#202326', .5, .2), -1.6 + f * .64, .5, .31, .035, .04, 'z')
  k.claim('part:1', start)
  k.label('1', 0, .3, .5, .3)

  for (let i = 0; i < 5; i++) {
    const x = -1.6 + i * .8
    start = k.count()
    k.box(shell, x, 1.7, -.2, .66, .95, .42)
    for (let f = 0; f < 6; f++) k.box(dark, x - .34, 1.35 + f * .14, -.2, .02, .04, .36)
    k.box(k.mat('#475764', .55, .4, 'perf', [2, 1], .12), x, 2.07, .012, .5, .14, .006)
    for (const dx of [-.15, .15]) k.cylinder(k.mat('#2b3137', .5, .4), x + dx, 1.35, .02, .1, .02, 'z')
    k.box(new MeshBasicMaterial({ color: '#16a34a' }), x + .22, 1.75, .014, .04, .04, .006)
    k.cylinder(cable, x, 1.14, -.15, .022, .18)
    k.claim(`part:${i + 2}`, start)
    k.label(String(i + 2), x, 2.45, .2, .3)
  }

  start = k.count()
  k.box(shell, 2.05, 1.7, -.15, .5, 1.1, .5)
  k.box(k.decal('shock'), 2.05, 1.95, .103, .2, .18, .002)
  k.box(k.mat('#c98b4b', .3, .85, 'brushed'), 2.05, 1.3, .105, .3, .06, .01)
  k.claim('part:7', start)
  k.label('7', 2.05, 2.45, .2, .3)

  start = k.count()
  k.box(shell, -2.05, 1.85, -.2, .42, .6, .36)
  k.box(screen(), -2.05, 1.95, -.018, .26, .16, .006)
  k.cylinder(dark, -2.05, 2.5, -.3, .015, .5)
  k.claim('part:8', start)
  k.label('8', -2.05, 2.45, .2, .3)
  return { span: 6.6, focus: new Vector3(0, 1.4, 0) }
}

// Outdoor yard for an oil transformer: a slab with a kerb round the oil pit and a fire wall behind it.
function oilYard(k: Kit) {
  k.ground(80, k.mat('#ffffff', .95, 0, 'stones', [30, 30], .6))
  const concrete = k.mat('#bdb9b0', .9, 0, 'slab', [3, 1], .3)
  k.box(concrete, .3, .15, 0, 7.6, .3, 4.9)
  for (const s of [-1, 1]) {
    k.box(concrete, .3, .45, s * 2.35, 7.6, .3, .2)
    k.box(concrete, .3 + s * 3.7, .45, 0, .2, .3, 4.9)
  }
  k.box(k.mat('#cdc9c0', .92, 0, 'grain', [4, 2], .2), .3, 2.6, -2.75, 8, 5.2, .3)
}

// Transformer room, cut away: back and left walls, louvres, a steel door, cable tray, lamps and an extinguisher.
function trafoRoom(k: Kit) {
  k.ground(80, k.mat('#c9c6bf', .9, 0, 'slab', [16, 16], .2))
  const wall = k.mat('#ebe8e1', .92, 0, 'grain', [3, 2], .12), floor = k.mat('#c4c1b9', .85, 0, 'slab', [4, 3], .25)
  const steel = k.mat('#5d656b', .45, .6, 'brushed'), louvre = k.mat('#e4e2dc', .55, .1, 'louver', [1, 1.4], .9)
  k.box(floor, 0, .15, .2, 10.6, .3, 7)
  k.box(wall, 0, 3.05, -3.42, 10.6, 5.5, .24)
  k.box(wall, -5.42, 3.05, .2, .24, 5.5, 7.48)
  k.box(k.mat('#a9a6a0', .9, 0), 0, .42, -3.28, 10.6, .24, .04)
  k.box(louvre, 2.4, 4.75, -3.29, 2.4, 1, .04)
  k.box(louvre, -5.29, 1, -1.9, .04, .9, 1.8)
  // Steel double door with its frame, a push bar and the warning signs.
  k.box(k.mat('#8d969b', .45, .5), -5.29, 1.75, 1.9, .05, 2.9, 2.3)
  for (const dz of [-.56, .56]) k.box(k.mat('#a3abb0', .42, .55, 'brushed'), -5.26, 1.72, 1.9 + dz, .04, 2.75, 1.08)
  k.box(steel, -5.22, 1.5, 1.9, .06, .06, 1.6)
  k.box(k.decal('danger'), -5.23, 2.5, 1.45, .01, .5, .32)
  k.box(k.decal('shock'), -5.23, 2.6, 2.35, .01, .38, .38)
  k.box(k.decal('shock'), -1.8, 3.4, -3.29, .5, .5, .01)
  for (const x of [-3, 3]) {
    k.box(k.mat('#e9e9e4', .5, .1), x, 4.3, -3.22, .9, .18, .16)
    k.box(new MeshBasicMaterial({ color: '#fff6e0' }), x, 4.22, -3.17, .82, .03, .1)
  }
  k.cylinder(k.mat('#c0281e', .45, .2), -5.12, .75, .2, .13, .7)
  k.cylinder(k.mat('#202326', .5, .2), -5.12, 1.16, .2, .05, .14)
  k.box(k.mat('#c98b4b', .3, .85, 'brushed'), -3.4, .9, -3.27, 1.4, .1, .02)
}

// A dry transformer is indoors, in its kiosk room; an oil one stands in the open over its pit.
export function buildTrafo(k: Kit, kind: 'oil' | 'dry' = 'oil'): View {
  if (kind === 'dry') { trafoRoom(k); return dryTrafo(k) }
  oilYard(k)
  return oilTrafo(k)
}

// Oil transformer: core, windings (outer windings cut open), radiators, conservator and bushings. The tank stands on
// wheels and rails over a gravel-filled oil pit with a grating.
function oilTrafo(k: Kit): View {
  const Y = .45
  const steel = k.mat('#5d656b', .45, .6, 'brushed'), galv = k.mat('#c3c8cb', .38, .8, 'galv', [1, 4], .05)
  const cable = k.mat('#1f2226', .55, .05), copper = k.mat('#c98b4b', .3, .85, 'brushed'), earth = k.mat('#4c9a3c', .5, .1)
  // Oil pit: gravel under a galvanised grating, rails across it and the tank on its wheels.
  k.box(k.mat('#ffffff', .95, 0, 'stones', [4, 3], .6), .3, .305, 0, 6.6, .01, 3.9)
  for (let x = -2.95; x <= 3.55; x += .26) k.box(galv, x, .33, 0, .03, .05, 3.9)
  for (const z of [-1.95, 1.95]) k.box(galv, .3, .34, z, 6.6, .06, .06)
  for (const z of [-.9, .9]) {
    k.box(steel, .3, .37, z, 6.4, .03, .22)
    k.box(steel, .3, .42, z, 6.4, .1, .04)
  }
  for (const x of [-1.7, 1.7]) for (const z of [-.9, .9]) k.cylinder(k.mat('#2f3438', .5, .5), x, .58, z, .12, .1, 'x')
  k.box(steel, 0, .66, 0, 4.5, .1, 2.3)

  const tank = k.mat('#93a098', .5, .35, 'powder', [1, 1], .05), core = k.mat('#4a5157', .45, .55, 'brushed')
  k.box(tank, 0, 2 + Y, -1.3, 4.6, 3.4, .06)
  k.box(tank, -2.3, 2 + Y, 0, .06, 3.4, 2.6)
  k.box(tank, 0, .35 + Y, 0, 4.6, .1, 2.6)
  k.box(tank, 0, 3.7 + Y, -.85, 4.6, .06, .9)
  for (const x of [-2.1, 2.1]) k.box(tank, x, 3.85 + Y, -1.15, .14, .3, .06)
  k.box(k.decal('plate'), -1.6, 1.4 + Y, -1.26, .55, .55, .01)
  const legs = [-1.4, 0, 1.4]

  let start = k.count()
  for (const x of legs) k.box(core, x, 2 + Y, 0, .36, 2.6, .36)
  for (const y of [.6, 3.4]) k.box(core, 0, y + Y, 0, 3.3, .3, .36)
  k.claim('part:1', start)
  k.label('1', -.7, 3.4 + Y, .35, .4)

  start = k.count()
  const outer = k.mat('#8c5a32', .55, .2)
  outer.side = DoubleSide
  for (const x of legs) k.cylinder(outer, x, 2 + Y, 0, .58, 1.9, 'y', Math.PI * 1.35).rotation.y = Math.PI * .5
  k.claim('part:2', start)
  k.label('2', 1.4 + .75, 2.6 + Y, .3, .4)

  start = k.count()
  for (const x of legs) k.cylinder(copper, x, 2 + Y, 0, .36, 2.1)
  k.claim('part:3', start)
  k.label('3', 0, 3.05 + Y, .55, .4)

  start = k.count()
  const fin = k.mat('#869389', .5, .35)
  for (let f = 0; f < 10; f++) k.box(fin, 2.62, 2 + Y, -1.1 + f * .245, .6, 2.6, .045)
  for (const y of [.8, 3.2]) k.cylinder(tank, 2.42, y + Y, 0, .07, 2.4, 'x')
  k.claim('part:4', start)
  k.label('4', 3.1, 3.6 + Y, 0, .4)

  start = k.count()
  k.cylinder(tank, .6, 4.45 + Y, -1.6, .35, 2.4, 'z')
  k.cylinder(tank, 1.4, 4 + Y, -1.45, .05, .6)
  k.box(k.mat('#5d656b', .45, .5), 1.4, 4.05 + Y, -1.45, .22, .2, .18)
  k.cylinder(k.mat('#f4f4f0', .3, .1), 1.83, 4.45 + Y, -1.6, .15, .04, 'z')
  k.cylinder(k.mat('#e8913a', .5, .05), -.4, 3.95 + Y, -1.6, .09, .34)
  k.claim('part:5', start)
  k.label('5', .6, 5.1 + Y, -1.6, .4)

  start = k.count()
  const porcelain = k.mat('#8b6f52', .35, .1)
  for (const x of [-1.2, 0, 1.2]) {
    k.cylinder(porcelain, x, 4.15 + Y, -.95, .09, .9)
    for (let d = 0; d < 5; d++) k.cylinder(porcelain, x, 3.85 + d * .15 + Y, -.95, .16, .03)
    k.cylinder(k.mat('#c7ccd0', .3, .85), x, 4.65 + Y, -.95, .05, .12)
  }
  for (const x of [-1.5, -.5, .5]) k.cylinder(porcelain, x, 3.9 + Y, -.5, .07, .35)
  k.claim('part:6', start)
  k.label('6', -1.2, 5.1 + Y, -.95, .4)

  // Dial thermometer and the off-circuit tap changer on the cover.
  k.cylinder(k.mat('#f4f4f0', .3, .1), 1.6, 3.8 + Y, -.6, .16, .05)
  k.cylinder(steel, -1.9, 3.82 + Y, -.55, .05, .2)
  k.box(steel, -1.9, 3.93 + Y, -.55, .3, .04, .05)
  // HV cables rise from the bushings into the tray on the back wall; LV copper bars run back under them.
  const tray = 5.55
  k.box(galv, 0, tray, -3.1, 6, .08, .5)
  for (const x of [-1.2, 0, 1.2]) {
    k.cylinder(cable, x, (4.72 + Y + tray) / 2, -.95, .05, tray - 4.72 - Y)
    k.cylinder(cable, x, tray + .05, -2.03, .05, 2.16, 'x')
  }
  for (const x of [-1.5, -.5, .5]) {
    k.box(copper, x, (4.08 + Y + 4.95) / 2, -.5, .1, 4.95 - 4.08 - Y, .02)
    k.box(copper, x, 4.95, -1.8, .1, .02, 2.6)
  }
  k.box(k.mat('#9aa1a5', .45, .4), -.5, 4.95, -3.15, 2.2, .45, .3)
  // Bond from the tank to the earth bar on the back wall.
  k.box(earth, -2.85, .62 + Y / 2, -2.3, .04, .04, 2)
  return { span: 10, focus: new Vector3(0, 2.4, 0) }
}

// Dry-type (cast resin) transformer on its base: core, resin-cast HV windings, LV foil windings, cross-flow fans under
// the coils, the winding temperature relay and the HV delta bars and LV terminals.
function dryTrafo(k: Kit): View {
  const core = k.mat('#4a5157', .45, .55, 'brushed'), resin = k.mat('#5d6f80', .35, .1), foil = k.mat('#9aa1a5', .4, .6, 'brushed')
  const frame = k.mat('#3d4449', .5, .5), copper = k.mat('#c98b4b', .3, .85, 'brushed'), steel = k.mat('#5d656b', .45, .6, 'brushed')
  const legs = [-1.2, 0, 1.2], Y = .3
  k.box(frame, 0, Y + .15, 0, 3.8, .3, 1.4)
  for (const z of [-.5, .5]) for (const x of [-1.6, 1.6]) k.cylinder(k.mat('#2f3438', .5, .5), x, Y - .1, z, .1, .08, 'x')
  for (const z of [-.42, .42]) for (const y of [Y + .5, Y + 3.1]) k.box(frame, 0, y, z, 3.8, .22, .08)
  let start = k.count()
  for (const x of legs) k.box(core, x, Y + 1.8, 0, .32, 2.6, .32)
  for (const y of [Y + .5, Y + 3.1]) k.box(core, 0, y, 0, 3, .26, .32)
  k.claim('part:1', start)
  k.label('1', -.6, Y + 3.5, .3, .4)
  start = k.count()
  for (const x of legs) {
    const coil = k.cylinder(resin, x, Y + 1.8, 0, .55, 2, 'y', Math.PI * 1.4)
    coil.rotation.y = Math.PI * .45
    resin.side = DoubleSide
    for (const y of [Y + .85, Y + 2.75]) k.cylinder(k.mat('#2b2f33', .6, .1), x, y, 0, .56, .06)
  }
  k.claim('part:2', start)
  k.label('2', 1.2 + .7, Y + 2.4, .3, .4)
  start = k.count()
  for (const x of legs) k.cylinder(foil, x, Y + 1.8, 0, .36, 2.1)
  k.claim('part:3', start)
  k.label('3', 0, Y + 2.9, .5, .4)
  start = k.count()
  for (const x of [-.6, .6]) for (const z of [-.62, .62]) {
    k.box(k.mat('#2b3137', .5, .3), x, Y + .42, z, 1, .22, .2)
    k.box(k.mat('#7d868c', .45, .5, 'perf', [3, 1], .3), x, Y + .42, z + Math.sign(z) * .101, .9, .16, .005)
  }
  k.claim('part:4', start)
  k.label('4', .6, Y + .9, .9, .4)
  start = k.count()
  k.box(k.mat('#e4e3de', .5, .1), 2.3, Y + 2.2, -.3, .5, .6, .25)
  k.box(new MeshBasicMaterial({ color: '#1d4d7a' }), 2.3, Y + 2.3, -.17, .32, .18, .01)
  for (const [dx, color] of [[-.1, '#16a34a'], [.1, '#d97706']] as const) k.box(new MeshBasicMaterial({ color }), 2.3 + dx, Y + 2.05, -.17, .06, .06, .01)
  k.claim('part:5', start)
  k.label('5', 2.3, Y + 2.8, -.3, .4)
  start = k.count()
  for (const x of legs) {
    k.box(copper, x, Y + 3.45, -.35, .08, .5, .06)
    k.box(copper, x, Y + 2.3, .62, .1, .3, .04)
  }
  k.box(copper, 0, Y + 3.7, -.35, 2.6, .06, .06)
  k.claim('part:6', start)
  k.label('6', -1.2, Y + 4.1, -.35, .4)
  // HV cables drop from the wall tray to the delta bars.
  k.box(k.mat('#c3c8cb', .38, .8, 'galv', [1, 4], .05), 0, 5.55, -3.1, 6, .08, .5)
  for (const x of [-1.2, 0, 1.2]) {
    k.cylinder(k.mat('#1f2226', .55, .05), x, (Y + 3.7 + 5.55) / 2, -.6, .05, 5.55 - Y - 3.7)
    k.cylinder(k.mat('#1f2226', .55, .05), x, 5.6, -1.85, .05, 2.5, 'x')
  }
  k.box(steel, -2.85, .5, -2.1, .04, .04, 2.2)
  return { span: 9, focus: new Vector3(0, 2.1, 0) }
}

// Medium-voltage switchgear room: four metal-clad cubicles under a busbar compartment.
export function buildMv(k: Kit): View {
  studio(k)
  const body = k.mat('#d9dde0', .4, .45, 'brushed'), door = k.mat('#e4e7e9', .35, .4, 'brushed')
  const dark = k.mat('#2b2f33', .6, .2)
  k.box(k.mat('#9aa1a4', .5, .2, 'grain', [6, 4], .1), 0, .05, 0, 6, .1, 4)
  k.box(k.mat('#e9ecea', .8, .05, 'grain', [4, 2], .1), 0, 1.6, -1.2, 6, 3, .08)
  k.box(dark, 0, .11, .75, 3.8, .02, .45)
  k.box(k.mat('#c5cacd', .4, .45, 'brushed'), 0, 2.45, -.55, 3.6, .3, .7)
  for (let i = 0; i < 4; i++) {
    const x = -1.35 + i * .9
    const start = k.count()
    k.box(body, x, 1.2, -.3, .86, 2.2, 1.2)
    k.box(door, x, 1.95, .305, .8, .55, .01)
    k.box(screen(), x - .15, 2.02, .312, .22, .14, .005)
    k.box(k.mat('#16a34a', .4, .1), x + .15, 2.05, .315, .05, .05, .01)
    k.box(k.mat('#b8392b', .4, .1), x + .25, 2.05, .315, .05, .05, .01)
    k.box(door, x, 1.2, .305, .8, .9, .01)
    k.box(dark, x, 1.25, .312, .03, .7, .004)
    k.box(k.mat('#b8392b', .5, .1), x, 1.35, .314, .12, .12, .004)
    k.cylinder(dark, x, 1, .315, .09, .01, 'x')
    k.box(k.mat('#7d868c', .3, .8), x + .32, 1.2, .325, .03, .22, .03)
    k.box(door, x, .42, .305, .8, .55, .01)
    k.claim(`part:${i + 1}`, start)
    k.label(String(i + 1), x, 2.62, .35, .26)
  }
  return { span: 6, focus: new Vector3(0, 1.2, 0) }
}

// A low-voltage armoured power cable cut back layer by layer, from the copper conductor to the outer sheath.
export function buildLine(k: Kit): View {
  studio(k)
  k.box(k.mat('#7f878b', .5, .3, 'grain', [3, 1], .1), 0, .05, 0, 6, .1, 2)
  for (const x of [-1.2, 1.6]) k.box(k.mat('#3d464d', .6, .3), x, .4, 0, .3, .6, .9)
  const end = 2.4, y = 1.4
  const layers: [number, number, string, number, number, Pattern?][] = [
    [.3, -2.3, '#c98b4b', .3, .85, 'brushed'],
    [.42, -1.85, '#eef0ea', .35, 0],
    [.5, -1.4, '#8a8f94', .8, 0, 'grain'],
    [.55, -.9, '#2b2f33', .6, .1],
    [.6, -.4, '#a9b0b5', .35, .8, 'ribs'],
    [.7, .2, '#1f2226', .55, .05],
  ]
  layers.forEach(([r, x0, color, roughness, metalness, kind], i) => {
    const start = k.count()
    k.cylinder(k.mat(color, roughness, metalness, kind, kind === 'ribs' ? [40, 1] : [2, 1], .4), (x0 + end) / 2, y, 0, r, end - x0, 'z')
    k.claim(`part:${i + 1}`, start)
    k.label(String(i + 1), x0 + .15, y + r + .3, 0, .3)
  })
  return { span: 6, focus: new Vector3(0, 1.2, 0) }
}
