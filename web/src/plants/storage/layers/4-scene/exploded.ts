import { ExtrudeGeometry, Mesh, type MeshStandardMaterial, Shape, TorusGeometry, Vector3 } from 'three'
import { fanBlade, type Kit } from './equipment'
import type { Mechanism } from './inspection'

// Local units and gaps are illustrative. A layer is built once, then translated as a rigid assembly.
export function buildInspection(k: Kit, model: Mechanism, register: (start: number, offset: number) => void) {
  const steel = k.mat('#acbbc6', .32, .72, 'brushed', [2, 1], .04)
  const iron = k.mat('#455965', .42, .56, 'brushed', [1, 2], .04)
  const dark = k.mat('#1c3243', .45, .28, 'powder', [2, 2], .05)
  const copper = k.mat('#d88145', .29, .74, 'brushed', [2, 1], .04)
  const ivory = k.mat('#e5ebec', .38, .12)
  const red = k.mat('#ad3834', .39, .22)
  const teal = k.mat('#137574', .45, .22)
  const y = 1.4
  const { box, cylinder: cyl } = k
  k.ground(90, k.mat('#91a3b2', .7, .04, 'grain', [20, 20], .03))
  function ring(m: MeshStandardMaterial, r: number, tube: number, z: number, x = 0, cy = y) {
    const mesh = new Mesh(k.shape('ring/' + r + '/' + tube, () => new TorusGeometry(r, tube, 10, 72)), m)
    mesh.position.set(x, cy, z)
    mesh.castShadow = mesh.receiveShadow = true
    k.add(mesh)
    return mesh
  }
  function disc(m: MeshStandardMaterial, r: number, z: number, depth: number) {
    return cyl(m, 0, y, z, r, depth, 'x')
  }
  function radial(n: number, r: number, draw: (x: number, cy: number, angle: number) => void) {
    for (let i = 0; i < n; i++) {
      const a = i * Math.PI * 2 / n
      draw(r * Math.cos(a), y + r * Math.sin(a), a)
    }
  }
  // A thick circular section with cut faces, open towards the camera.
  function sleeve(m: MeshStandardMaterial, r: number, inner: number, depth: number, z: number, gap = 1.55) {
    const geometry = k.shape(['sleeve', r, inner, depth, gap].join('/'), () => {
      const path = new Shape()
      path.absarc(0, 0, r, gap, 2 * Math.PI, false)
      path.absarc(0, 0, inner, 2 * Math.PI, gap, true)
      path.closePath()
      return new ExtrudeGeometry(path, { depth, curveSegments: 40, bevelSize: .005, bevelThickness: .005, bevelSegments: 2 })
    })
    const mesh = new Mesh(geometry, m)
    mesh.position.set(0, y, z - depth / 2)
    mesh.castShadow = mesh.receiveShadow = true
    k.add(mesh)
    return mesh
  }
  function motor() {
    disc(iron, .61, -.38, .14)
    radial(12, .46, (x, cy, a) => {
      box(copper, x, cy, -.17, .24, .19, .43).rotation.z = a
      box(steel, x, cy, .05, .15, .105, .035).rotation.z = a
    })
    disc(dark, .29, -.15, .46)
    disc(steel, .132, .09, .94)
    ring(steel, .254, .035, .1)
  }
  function board(z: number, power = false) {
    box(teal, 0, y, z, 1.53, 1.69, .055)
    for (const x of [-.68, .68]) for (const dy of [-.76, .76]) cyl(steel, x, y + dy, z + .04, .035, .045, 'x')
    for (const x of [-.43, 0, .43]) {
      for (const dy of [-.37, .15]) {
        box(dark, x, y + dy, z + .09, .315, .35, .12)
        box(power ? copper : iron, x, y + dy, z + .16, .24, .255, .025)
        for (const dx of [-.1, 0, .1]) box(steel, x + dx, y + dy - .2, z + .045, .034, .092, .035)
      }
      box(ivory, x, y + .61, z + .07, .33, .16, .095)
      for (const dx of [-.09, 0, .09]) cyl(copper, x + dx, y + .61, z + .13, .026, .06, 'x')
    }
  }
  function heatsink() {
    box(iron, 0, y, -.28, 1.74, 1.94, .16)
    for (let i = 0; i < 14; i++) box(steel, -.78 + i * .12, y, -.51, .048, 1.88, .32)
    for (const x of [-.79, .79]) box(steel, x, y, .01, .06, 1.94, .48)
  }
  function face() {
    box(ivory, 0, y, .4, 1.73, 1.94, .13)
    box(dark, 0, y + .38, .48, 1.48, .8, .055)
    box(teal, -.13, y + .38, .515, 1, .56, .03)
    for (const dy of [.26, .5]) cyl(steel, .52, y + dy, .53, .059, .065, 'x')
    for (let i = 0; i < 6; i++) {
      const x = -.6 + i * .24
      box(iron, x, y - .36, .48, .193, .23, .08)
      box(copper, x, y - .4, .525, .123, .037, .014)
    }
    for (let i = 0; i < 4; i++) box(dark, 0, y - .58 - i * .073, .47, 1.34, .027, .02)
  }
  function coils() {
    for (const x of [-.55, 0, .55]) {
      cyl(iron, x, y, 0, .16, 1.68)
      for (let i = 0; i < 15; i++) cyl(copper, x, y - .69 + i * .098, 0, .237, .087)
    }
  }
  function vessel() {
    const paint = model === 'tank' ? red : dark
    const shell = sleeve(paint, .72, .64, 1.87, 0, 2.7)
    shell.rotation.x = -Math.PI / 2
    shell.rotation.z = Math.PI + .22
    shell.position.y = y - .935
    cyl(iron, 0, y - .96, 0, .74, .09)
    for (const dy of [-.84, .83]) ring(steel, .719, .029, 0, 0, y + dy).rotation.x = Math.PI / 2
  }
  function spiral(turn: number, z: number) {
    const geometry = k.shape('scroll/spiral', () => {
      const path = new Shape()
      for (const side of [1, -1]) for (let i = 0; i <= 150; i++) {
        const a = (side === 1 ? i : 150 - i) * Math.PI * 4 / 150
        const r = .057 + a * .038 + side * .032
        const x = r * Math.cos(a), cy = r * Math.sin(a)
        if (side === 1 && !i) path.moveTo(x, cy)
        else path.lineTo(x, cy)
      }
      path.closePath()
      return new ExtrudeGeometry(path, { depth: .142, bevelSize: .004, bevelThickness: .004, bevelSegments: 2 })
    })
    const mesh = new Mesh(geometry, turn ? iron : copper)
    mesh.rotation.z = turn
    mesh.position.set(0, y, z)
    mesh.castShadow = mesh.receiveShadow = true
    k.add(mesh)
  }
  const layers: Record<Mechanism, (() => void)[]> = {
    compressor: [
      () => {
        sleeve(dark, .88, .79, 1.66, 0, 1.22)
        disc(iron, .88, -.86, .09)
        for (const z of [-.77, .77]) ring(steel, .84, .043, z)
        for (const z of [-.46, .16]) {
          cyl(copper, -.285, y + 1, z, .082, .41)
          cyl(steel, -.285, y + 1.19, z, .104, .08)
        }
        box(dark, 0, .42, 0, 1.35, .2, 1.64)
      },
      motor,
      () => {
        disc(steel, .72, .59, .1)
        ring(iron, .695, .045, .67)
        radial(10, .621, (x, cy) => cyl(dark, x, cy, .658, .03, .04, 'x'))
        spiral(0, .65)
        spiral(Math.PI, .65)
      },
    ],
    exchanger: [
      () => {
        for (let i = 0; i < 21; i++) box(steel, -.78 + i * .078, y, -.23, .028, 1.96, .47)
        for (const dy of [-1, 1]) box(iron, 0, y + dy, -.23, 1.76, .07, .55)
      },
      () => {
        for (let i = 0; i < 10; i++) {
          const cy = y - .85 + i * .19
          cyl(copper, 0, cy, .068, .054, 1.86, 'z')
          for (const x of [-.835, .835]) cyl(steel, x, cy, .068, .071, .096, 'z')
        }
      },
      () => {
        for (const x of [-.94, .94]) {
          cyl(copper, x, y, .068, .094, 2.19)
          for (const dy of [-.94, .94]) cyl(steel, x, y + dy, .068, .122, .095)
          cyl(iron, x, y + 1.1, .068, .073, .025)
        }
      },
    ],
    fan: [
      motor,
      () => {
        radial(7, 0, (_x, _cy, a) => {
          const blade = new Mesh(fanBlade(k), iron)
          blade.scale.setScalar(2.33)
          blade.position.set(0, y, .3)
          blade.rotation.z = a
          blade.rotateX(.31)
          blade.castShadow = true
          k.add(blade)
        })
        disc(dark, .29, .33, .29)
        disc(steel, .19, .49, .046)
      },
      () => {
        for (let i = 1; i <= 7; i++) ring(i === 7 ? steel : dark, i * .143, i === 7 ? .044 : .015, .61)
        for (let i = 0; i < 4; i++) box(iron, 0, y, .64, 2, .026, .027).rotation.z = i * Math.PI / 4
        disc(steel, .135, .66, .036)
      },
    ],
    electronics: [heatsink, () => board(0), face],
    power: [heatsink, () => board(-.157, true), () => board(.25)],
    ups: [
      () => {
        for (const x of [-.54, 0, .54]) {
          box(dark, x, y, -.47, .49, 1.68, .7)
          for (const dx of [-.13, .13]) cyl(dx > 0 ? red : steel, x + dx, y + .89, -.47, .062, .12)
        }
      }, () => board(0, true), face,
    ],
    meter: [
      () => {
        for (const x of [-.57, 0, .57]) {
          box(copper, x, y, -.39, .18, 1.91, .085)
          ring(iron, .176, .09, -.39, x).rotation.x = Math.PI / 2
        }
      }, () => board(0), face,
    ],
    switchgear: [
      () => {
        for (const x of [-.55, 0, .55]) {
          box(copper, x, y, -.33, .19, 1.84, .095)
          for (const dy of [-.67, .67]) cyl(ivory, x, y + dy, -.46, .16, .18, 'x')
        }
      },
      () => {
        for (const x of [-.55, 0, .55]) {
          for (const dy of [-.56, .56]) cyl(iron, x, y + dy, -.11, .124, .37, 'x')
          box(copper, x, y, .12, .14, 1.23, .085)
          cyl(steel, x, y - .56, .17, .075, .08, 'x')
        }
        box(dark, 0, y, .202, 1.52, .133, .092)
      }, face,
    ],
    magnet: [
      () => {
        for (const x of [-.67, 0, .67]) box(iron, x, y, 0, .225, 1.84, .225)
        for (const dy of [-.96, .96]) box(steel, 0, y + dy, 0, 1.74, .24, .36)
      },
      () => {
        for (const x of [-.67, 0, .67]) for (let i = 0; i < 16; i++) ring(copper, .204, .04, 0, x, y - .675 + i * .09).rotation.x = Math.PI / 2
      },
      () => {
        for (const x of [-.67, 0, .67]) {
          for (let i = 0; i < 11; i++) ring(red, .294, .036, 0, x, y - .63 + i * .125).rotation.x = Math.PI / 2
          cyl(copper, x, y + .78, .295, .027, .34)
        }
      },
    ],
    filter: [
      () => {
        box(iron, 0, y - .92, 0, 1.8, .18, .86)
        for (const x of [-.55, 0, .55]) box(steel, x, y, -.239, .22, 1.68, .12)
      }, coils,
      () => {
        for (const x of [-.55, 0, .55]) {
          cyl(teal, x, y, .51, .217, 1.17)
          cyl(steel, x, y + .59, .51, .214, .044)
          for (const dx of [-.09, .09]) cyl(copper, x + dx, y + .68, .51, .036, .16)
        }
      },
    ],
    terminal: [
      () => cyl(copper, 0, y, 0, .13, 2.22),
      () => {
        cyl(ivory, 0, y, 0, .236, 1.77)
        for (let i = 0; i < 9; i++) cyl(ivory, 0, y - .72 + i * .18, 0, .43, .066)
      },
      () => {
        for (const dy of [-.96, .96]) {
          cyl(steel, 0, y + dy, 0, .29, .13)
          box(copper, .245, y + dy, 0, .92, .084, .19)
          cyl(iron, .58, y + dy, 0, .061, .167)
        }
      },
    ],
    horn: [
      () => { disc(red, .84, -.37, .46); ring(iron, .78, .059, -.1) },
      () => { disc(dark, .659, .012, .15); ring(steel, .51, .059, .11); disc(iron, .21, .126, .106) },
      () => { ring(red, .77, .096, .29); radial(16, .77, (x, cy) => cyl(ivory, x, cy, .38, .046, .036, 'x')) },
    ],
    tank: [
      vessel, () => cyl(steel, 0, y, 0, .066, 1.8),
      () => {
        cyl(red, 0, y + .96, 0, .725, .14)
        cyl(steel, 0, y + 1.124, 0, .198, .2)
        cyl(copper, .21, y + 1.13, 0, .077, .72, 'z')
      },
    ],
    expansion: [
      vessel,
      () => { cyl(steel, 0, y + .285, 0, .035, 1.37); cyl(teal, 0, y - .35, 0, .43, .212) },
      () => {
        cyl(iron, 0, y + .96, 0, .723, .11)
        cyl(steel, 0, y + 1.14, 0, .202, .22, 'x')
        cyl(ivory, 0, y + 1.14, .12, .167, .031, 'x')
        box(dark, .04, y + 1.18, .142, .13, .017, .022).rotation.z = .75
      },
    ],
    cable: [
      () => {
        disc(copper, .058, 0, 1.72)
        radial(6, .12, (x, cy) => cyl(copper, x, cy, 0, .058, 1.72, 'x'))
      },
      ...[ivory, iron, dark, steel, dark].map((m, i) => () => {
        sleeve(m, .25 + i * .07, .189 + i * .07, 1.54 - i * .14, 0, .96)
        if (i === 3) for (let j = 0; j < 36; j++) {
          const a = 1 + j * .147
          cyl(steel, .474 * Math.cos(a), y + .474 * Math.sin(a), 0, .027, 1.09, 'x')
        }
      }),
    ],
  }
  const parts = layers[model]
  const cable = model === 'cable'
  parts.forEach((draw, index) => {
    const start = k.count()
    draw()
    k.claim('layer:' + (index + 1), start)
    k.label(String(index + 1), 0, cable ? 2.43 : 2.98, 0, cable ? .39 : .44)
    register(start, (index - (parts.length - 1) / 2) * (cable ? 1.56 : 2.44))
  })
  return { span: cable ? 9.3 : 7.1, focus: new Vector3(0, y, 0) }
}
