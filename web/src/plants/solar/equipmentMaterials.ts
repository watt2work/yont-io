import {
  DataTexture,
  LinearFilter,
  LinearMipmapLinearFilter,
  RepeatWrapping,
  SRGBColorSpace,
  type MeshStandardMaterial,
} from 'three'

type Finish = 'brushed' | 'paint' | 'silicon' | 'laminated'
const finishes: Record<string, Finish> = {
  chrome: 'brushed',
  steel: 'brushed',
  edge: 'brushed',
  copper: 'brushed',
  sink: 'brushed',
  bronze: 'brushed',
  oil: 'paint',
  shell: 'paint',
  cellWrap: 'paint',
  cell: 'silicon',
  laminate: 'laminated',
}

// Tileable original microfinishes. Mipmapping filters the bus fingers and machining marks at yard scale.
function surfaceMap(finish: Finish, anisotropy: number) {
  const size = 128,
    pixels = new Uint8Array(size * size * 4)
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const hash = (Math.imul(x + 31, 73856093) ^ Math.imul(y + 17, 19349663)) >>> 0
      const grain = (hash % 251) / 250
      const line = 0.5 + 0.5 * Math.sin((y * 2 * Math.PI * 39) / size + 0.35 * Math.sin((x * 2 * Math.PI) / size))
      let value: number
      switch (finish) {
        case 'silicon':
          value = y % 8 === 0 ? 253 : 185 + 7 * grain + 8 * line
          break
        case 'brushed':
          value = 157 + 69 * line + 20 * grain
          break
        case 'laminated':
          value = y % 5 === 0 ? 119 : 202 + 18 * grain
          break
        case 'paint':
          value = 181 + 53 * grain
          break
      }
      const index = 4 * (y * size + x)
      pixels[index] = pixels[index + 1] = pixels[index + 2] = value
      pixels[index + 3] = 255
    }
  }
  const texture = new DataTexture(pixels, size, size)
  texture.wrapS = texture.wrapT = RepeatWrapping
  texture.magFilter = LinearFilter
  texture.minFilter = LinearMipmapLinearFilter
  texture.generateMipmaps = true
  texture.anisotropy = Math.min(4, anisotropy)
  if (finish === 'silicon') texture.colorSpace = SRGBColorSpace
  texture.needsUpdate = true
  return texture
}

// A loaded assembly owns its textures. The normal mesh disposal path releases these with the last model.
export function equipmentFinishes(anisotropy: number) {
  const textures = new Map<Finish, DataTexture>()
  return (material: MeshStandardMaterial) => {
    const finish = finishes[material.name]
    if (!finish) return
    let texture = textures.get(finish)
    if (!texture) {
      texture = surfaceMap(finish, anisotropy)
      textures.set(finish, texture)
    }
    if (finish === 'silicon') material.map = texture
    else {
      material.roughnessMap = texture
      material.bumpMap = texture
      material.bumpScale = finish === 'paint' ? 0.00028 : 0.00012
    }
  }
}
