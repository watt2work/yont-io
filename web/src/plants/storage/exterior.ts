import { CanvasTexture, type Group, Mesh, MeshLambertMaterial, PlaneGeometry, RepeatWrapping, SRGBColorSpace } from 'three'
import { representativePlant, transformersOf } from './layers/1-equipment/plant'
import { yardSurface } from './layers/4-scene/ground'
import { compactYard, containerLength as L, containerWidth as W } from './layers/4-scene/yard'

type Shape = (layer: 'equipment' | 'buildings' | 'boundary', kind: 'box' | 'cylinder', color: string,
  x: number, y: number, z: number, w: number, h: number, d: number) => void

function groundTexture(kind: 'grass' | 'stones', width: number, depth: number) {
  const texture = new CanvasTexture(yardSurface(kind))
  texture.wrapS = texture.wrapT = RepeatWrapping
  const size = kind === 'grass' ? 6 : 1.6
  texture.repeat.set(width / size, depth / size)
  texture.colorSpace = SRGBColorSpace
  texture.anisotropy = 4
  return texture
}

// Closed, instanced version of the representative Plants yard. No internal racks,
// scenario indicators or simulation state are needed for the Atlas map.
export function addBatteryYard(terrain: Mesh<PlaneGeometry, MeshLambertMaterial>, boundary: Group, shape: Shape) {
  const plant = representativePlant()
  const { xmin, xmax, zmax, xc, kx, spots, lines } = compactYard(plant.blocks, transformersOf(plant))
  const width = xmax - xmin, depth = 2 * zmax, centre = (xmin + xmax) / 2
  const shell = '#ecebe7', trim = '#c6cbcc', grille = '#536775', dark = '#27323b', concrete = '#bdb9b0'
  const box = (x: number, y: number, z: number, w: number, h: number, d: number, color: string) =>
    shape('equipment', 'box', color, x - centre, y, z, w, h, d)
  const fan = (x: number, y: number, z: number, size: number) => {
    shape('equipment', 'cylinder', dark, x - centre, y, z, size, .07, size)
    shape('equipment', 'cylinder', trim, x - centre, y + .05, z, size * .28, .05, size * .28)
  }

  const ground = terrain.geometry.parameters
  terrain.material.vertexColors = false
  terrain.material.map = groundTexture('grass', ground.width, ground.height)
  terrain.position.y = .65
  const pad = new Mesh(new PlaneGeometry(width, depth), new MeshLambertMaterial({ map: groundTexture('stones', width, depth) }))
  pad.rotation.x = -Math.PI / 2
  pad.position.y = .02
  pad.receiveShadow = true
  boundary.add(pad)
  const roadX = (xc + 1.5 + xmax - 2) / 2 - centre, roadLength = xmax - 2 - (xc + 1.5)
  shape('boundary', 'box', '#787f85', roadX, .05, 0, roadLength, .06, 5)
  for (const side of [-1, 1]) {
    shape('boundary', 'box', '#ebcf8e', roadX, .09, side * 2.23, roadLength, .02, .12)
    shape('boundary', 'box', concrete, roadX, .1, side * 2.58, roadLength, .15, .16)
    for (const y of [.15, 2.12]) {
      shape('boundary', 'box', trim, 0, y, side * zmax, width, .06, .06)
      shape('boundary', 'box', trim, side * width / 2, y, 0, .06, .06, depth)
    }
    for (let x = -width / 2; x < width / 2; x += 3)
      shape('boundary', 'cylinder', grille, x, 1.15, side * zmax, .11, 2.3, .11)
    for (let z = -zmax; z < zmax; z += 3)
      shape('boundary', 'cylinder', grille, side * width / 2, 1.15, z, .11, 2.3, .11)
  }

  // Substation, two oil transformers and the dividing wall at the end of the road.
  shape('buildings', 'box', concrete, kx - centre, 1.8, 0, 3.4, 3.6, 9.4)
  shape('buildings', 'box', shell, kx - centre, 3.68, 0, 3.7, .18, 9.7)
  for (const z of [-3, -1, 1, 3]) shape('buildings', 'box', grille, kx - centre + 1.74, 1.5, z, .1, 2.3, 1.35)
  shape('buildings', 'cylinder', grille, kx - centre - .9, 4.7, -4, .09, 2.6, .09)
  for (const { x, z } of spots) {
    box(x, .16, z, 4.8, .32, 6, concrete)
    box(x, 1.75, z, 2.2, 2.6, 2.8, '#71877d')
    box(x, 3.1, z, 2.4, .13, 3, '#91a39b')
    for (const side of [-1, 1]) for (let i = 0; i < 8; i++)
      box(x - .9 + i * .26, 1.7, z + side * 1.75, .12, 2, .65, '#485b54')
    for (const dz of [-.7, 0, .7]) shape('equipment', 'cylinder', '#835734', x - centre - .3, 3.5, z + dz, .24, .8, .24)
    box((x + xc) / 2, .08, z, xc - x, .1, .5, trim)
  }
  shape('buildings', 'box', concrete, spots[0].x - centre, 2.45, 0, 5.2, 4.9, .3)
  box(xc, .08, 0, .72, .1, 7, trim)

  const bays = Math.ceil(plant.racksPerBlock / 2), pitch = (L - .5) / bays
  for (const { cx, px, zr: z, f } of lines) {
    // Opposite rows face the road. Each block has a twin-fan chiller and a converter.
    box(cx, .16, z, L + .5, .32, W, concrete)
    box(cx, 1.75, z, L, 2.9, W, shell)
    box(cx, 3.24, z, L + .08, .1, W + .08, trim)
    for (const side of [-1, 1]) {
      for (let i = 0; i < bays; i++) {
        const x = cx + (i - (bays - 1) / 2) * pitch
        box(x, 1.75, z + side * 1.23, pitch - .04, 2.5, .04, grille)
        box(x, 1.75, z + side * 1.27, pitch - .12, 2.41, .05, shell)
        box(x, 2.3, z + side * 1.31, pitch * .57, .88, .04, '#82949e')
        box(x + side * .29, 1.36, z + side * 1.32, .075, .45, .05, dark)
        box(x - side * .15, .95, z + side * 1.32, .21, .28, .05, '#ee9144')
      }
      box(cx + side * (L / 2 + .02), 2.4, z, .05, 1.1, 1.7, '#82949e')
    }
    const cooler = cx - f * (L / 2 - .95)
    box(cooler, 3.77, z, 1.4, .92, 2, shell)
    for (const dz of [-.5, .5]) fan(cooler, 4.25, z + dz, .82)
    for (const dx of [.4, 1.5]) box(cx + f * dx, 3.32, z, .9, .06, .9, '#929da3')
    box(cx + f * (L / 2 - .35), 3.4, z + f * .8, .2, .22, .2, '#d04132')
    box(px, .16, z, 2.9, .32, 2.8, concrete)
    box(px, 1.55, z, 2.4, 2.5, 2.3, shell)
    box(px, 2.84, z, 2.56, .1, 2.46, trim)
    for (const dx of [-.6, .6]) {
      fan(px + dx, 2.94, z, .65)
      box(px + dx, 2, z + f * 1.16, .7, .62, .04, grille)
    }
    box(px, .08, z + f * 1.8, .32, .1, 1.25, trim)
  }
  for (const f of [-1, 1]) {
    const end = Math.max(...lines.filter(line => line.f === f).map(line => line.px))
    box((xc + end) / 2, .08, f * 3.35, end - xc, .1, .56, trim)
  }
}
