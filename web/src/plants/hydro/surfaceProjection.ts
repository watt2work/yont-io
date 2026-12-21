import type { BufferGeometry } from 'three'

// Project in model units so a long retaining wall does not stretch a single square of concrete.
export function projectSurface(geometry: BufferGeometry, tileWidth: number) {
  const position = geometry.getAttribute('position'), normal = geometry.getAttribute('normal')
  const uv = geometry.getAttribute('uv')
  for (let i = 0; i < position.count; i++) {
    const x = position.getX(i), y = position.getY(i), z = position.getZ(i)
    const nx = Math.abs(normal.getX(i)), ny = Math.abs(normal.getY(i)), nz = Math.abs(normal.getZ(i))
    if (ny >= nx && ny >= nz) uv.setXY(i, x / tileWidth, -z / tileWidth)
    else if (nx > nz) uv.setXY(i, z / tileWidth, y / tileWidth)
    else uv.setXY(i, x / tileWidth, y / tileWidth)
  }
  return geometry
}
