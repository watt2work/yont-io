// The station transformer's 3D model: a hermetic, oil-filled ONAN unit, ported from the transformer twin's own page.
// Generic and representative; the size follows the rating. Colours show the twin's temperatures.
import { BoxGeometry, Box3, CylinderGeometry, DoubleSide, Group, Mesh, MeshStandardMaterial, type MeshStandardMaterialParameters, Vector3 } from 'three'
import { heatColor, type Part } from './scene'

const material = (color: number, extra: MeshStandardMaterialParameters = {}) =>
  new MeshStandardMaterial({ color, roughness: .55, metalness: .25, ...extra })
const colours = { tank: 0x8e979d, fins: 0x8e979d, cover: 0x7c858b, core: 0x3c4146, lv: 0xb86a2e, hv: 0xc8894f, oil: 0xd8a32a }

export type Model = {
  root: Group
  meshes: Mesh[]
  /** Where each part's label sits, in the model's coordinates. */
  anchors: Partial<Record<Part, Vector3>>
  height: number
  size: number
  paint(state: { oil: number | null; hot: number | null; part: Part | null; inside: boolean }): void
  dispose(): void
}

export function transformerModel(kva = 2500): Model {
  const m = {
    ...Object.fromEntries(Object.entries(colours).map(([k, c]) => [k, material(c)])),
    core: material(colours.core, { metalness: .6 }), lv: material(colours.lv, { metalness: .5, side: DoubleSide }),
    oil: material(colours.oil, { transparent: true, opacity: .22, depthWrite: false }),
    porc: material(0x6b3b22, { roughness: .3 }), cu: material(0xc07a3a, { metalness: .7 }), dark: material(0x2b2f33),
    glass: material(0xdfe7ec, { transparent: true, opacity: .6 }), plate: material(0xd9dde0, { metalness: .7 }), red: material(0xb3261e),
  } as Record<string, MeshStandardMaterial>
  const highlight = material(0xe8251a, { emissive: 0x8a1510 })
  const root = new Group()
  const groups: Partial<Record<Part, Group>> = {}
  const meshes: Mesh[] = []
  const geometries = new Set<BoxGeometry | CylinderGeometry>()
  const box = (w: number, h: number, d: number) => { const g = new BoxGeometry(w, h, d); geometries.add(g); return g }
  const cyl = (r: number, h: number, s = 24) => { const g = new CylinderGeometry(r, r, h, s); geometries.add(g); return g }
  const group = (id: Part) => { const g = new Group(); g.name = id; groups[id] = g; root.add(g); return g }
  const put = (g: Group, geometry: BoxGeometry | CylinderGeometry, mat: string, x: number, y: number, z: number) => {
    const mesh = new Mesh(geometry, m[mat]); mesh.position.set(x, y, z)
    mesh.userData = { part: g.name, material: mat }; g.add(mesh); meshes.push(mesh); return mesh
  }

  const f = (kva / 1000) ** .28, L = 1.6 * f, W = .95 * f, H = 1.4 * f, b = .16 * f, top = b + H
  const sp = L * .31, rC = .085 * f, rL = .15 * f, rH = .225 * f, wh = H * .62, wy = b + H * .46
  const B = group('base'); put(B, box(L * 1.02, .05 * f, W * .9), 'dark', 0, b - .06 * f, 0)
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) put(B, cyl(.06 * f, .05 * f, 16), 'dark', sx * L * .38, .06 * f, sz * W * .36).rotation.x = Math.PI / 2
  const T = group('tank'); put(T, box(L, H, W), 'tank', 0, b + H / 2, 0)
  const F = group('fins')
  const n = Math.round(L / (.06 * f)), side = box(.012 * f, H * .86, .17 * f)
  for (const sz of [-1, 1]) for (let i = 0; i < n; i++) put(F, side, 'fins', -L / 2 + L * (i + .5) / n, b + H * .47, sz * (W / 2 + .085 * f))
  const ne = Math.round(W / (.07 * f)), end = box(.13 * f, H * .86, .012 * f)
  for (const sx of [-1, 1]) for (let i = 1; i < ne - 1; i++) put(F, end, 'fins', sx * (L / 2 + .065 * f), b + H * .47, -W / 2 + W * (i + .5) / ne)
  const O = group('oil'); put(O, box(L * .97, H * .96, W * .95), 'oil', 0, b + H * .48, 0)
  const Co = group('core'); for (const i of [-1, 0, 1]) put(Co, cyl(rC, wh * 1.12), 'core', i * sp, wy, 0)
  for (const y of [wy - wh * .56 - .05 * f, wy + wh * .56 + .05 * f]) put(Co, box(2 * sp + 2 * rC, .1 * f, rC * 1.9), 'core', 0, y, 0)
  const Lv = group('lv'), Hv = group('hv')
  for (const i of [-1, 0, 1]) {
    const shell = new CylinderGeometry(rL, rL, wh * .98, 32, 1, true); geometries.add(shell)
    put(Lv, shell, 'lv', i * sp, wy, 0); put(Hv, cyl(rH, wh * .9, 40), 'hv', i * sp, wy, 0)
    for (let k = 0; k < 6; k++) put(Hv, cyl(rH * 1.01, .006 * f, 40), 'dark', i * sp, wy - wh * .42 + k * wh * .168, 0)
  }
  const Cv = group('cover'); put(Cv, box(L * 1.04, .05 * f, W * 1.04), 'cover', 0, top + .025 * f, 0)
  const Hb = group('hvb'), hbh = .34 * f * (.8 + 34.5 / 90), sheds = Math.round(4 + 34.5 / 8)
  for (const i of [-1, 0, 1]) {
    const x = i * sp, z = W * .2
    put(Hb, cyl(.05 * f, hbh, 20), 'porc', x, top + .05 * f + hbh / 2, z)
    for (let k = 0; k < sheds; k++) put(Hb, cyl(.085 * f, .012 * f, 20), 'porc', x, top + .1 * f + k * hbh * .8 / sheds, z)
    put(Hb, cyl(.012 * f, .07 * f, 10), 'cu', x, top + .05 * f + hbh + .035 * f, z)
  }
  const Lb = group('lvb')
  for (const i of [-1.5, -.5, .5, 1.5]) { const x = i * sp * .62, z = -W * .26; put(Lb, cyl(.035 * f, .14 * f, 16), 'porc', x, top + .12 * f, z); put(Lb, box(.05 * f, .07 * f, .012 * f), 'cu', x, top + .22 * f, z) }
  const Tp = group('tap'); put(Tp, cyl(.055 * f, .06 * f, 20), 'dark', -L * .4, top + .08 * f, -W * .02); put(Tp, box(.12 * f, .018 * f, .025 * f), 'red', -L * .4 + .03 * f, top + .12 * f, -W * .02)
  const Th = group('thermo'); put(Th, cyl(.04 * f, .02 * f, 20), 'glass', L * .42, top + .1 * f, -W * .3).rotation.x = Math.PI / 2; put(Th, cyl(.01 * f, .06 * f, 8), 'dark', L * .42, top + .06 * f, -W * .3)
  const Pr = group('prv'); put(Pr, cyl(.045 * f, .06 * f, 16), 'dark', L * .42, top + .08 * f, W * .3); put(Pr, cyl(.06 * f, .015 * f, 16), 'red', L * .42, top + .115 * f, W * .3)
  const Re = group('relay'); put(Re, cyl(.045 * f, .12 * f, 16), 'dark', L * .42, top + .11 * f, W * .02); put(Re, box(.09 * f, .06 * f, .09 * f), 'tank', L * .42, top + .2 * f, W * .02)
  const Pl = group('plate'); put(Pl, box(.006 * f, .16 * f, .24 * f), 'plate', L / 2 + .135 * f, b + H * .62, 0)
  const Va = group('valve'); put(Va, cyl(.025 * f, .08 * f, 12), 'dark', -L / 2 - .04 * f, b + .12 * f, W * .25).rotation.z = Math.PI / 2; put(Va, box(.015 * f, .06 * f, .06 * f), 'red', -L / 2 - .08 * f, b + .12 * f, W * .25)

  const anchors: Partial<Record<Part, Vector3>> = {}
  for (const [id, g] of Object.entries(groups) as [Part, Group][]) {
    const bb = new Box3().setFromObject(g)
    anchors[id] = new Vector3((bb.min.x + bb.max.x) / 2, bb.max.y, (bb.min.z + bb.max.z) / 2)
  }

  return {
    root, meshes, anchors, height: H, size: Math.max(L, H),
    paint({ oil, hot, part, inside }) {
      for (const [k, c] of Object.entries(colours)) m[k].color.set(c)
      if (oil !== null) {
        m.core.color.set(heatColor(oil - 5)); m.oil.color.set(heatColor(oil))
        m.tank.color.set(heatColor(oil - 8)); m.fins.color.set(heatColor(oil - 15))
      }
      if (hot !== null) { m.hv.color.set(heatColor(hot)); m.lv.color.set(heatColor(hot - 6)) }
      // Inside: the tank, its fins and its cover turn to glass, and the oil shows.
      for (const k of ['tank', 'fins', 'cover']) Object.assign(m[k], { transparent: inside, opacity: inside ? .13 : 1, depthWrite: !inside })
      for (const k of ['tank', 'fins', 'cover']) m[k].needsUpdate = true
      if (groups.oil) groups.oil.visible = inside
      // The part the verdict points to is painted red; it stays solid, so it shows from outside and inside.
      for (const mesh of meshes) mesh.material = mesh.userData.part === part && part !== null ? highlight : m[mesh.userData.material]
    },
    dispose() {
      for (const g of geometries) g.dispose()
      for (const mat of [...Object.values(m), highlight]) mat.dispose()
    },
  }
}
