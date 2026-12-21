// Compact container yard in metres. Plants uses these positions for picking and cable
// runs, Atlas for the closed exterior, centred on the catalogue point.
export const containerLength = 6.06, containerWidth = 2.44

export function compactYard(blocks: number, transformers: number) {
  const L = containerLength, rowZ = 5.75, pitch = 2 * L + 6.8 + 4
  const pairs = Math.ceil(blocks / 2), rowA = Math.ceil(pairs / 2)
  const rowLen = rowA * pitch - 4
  const stack = Math.min(transformers, 3), cols = Math.ceil(transformers / 3)
  const left = -rowLen / 2, tx = left - 9, xc = tx + 4.5, kx = tx - cols * 6 - .5
  const xmin = kx - 4.5, xmax = left + rowLen + 6, zmax = rowZ + containerWidth / 2 + 4
  const spots = Array.from({ length: transformers }, (_, i) => ({
    x: tx - Math.floor(i / 3) * 6, z: ((i % 3) - (stack - 1) / 2) * 7,
  }))
  const lines = Array.from({ length: blocks }, (_, i) => {
    const pair = Math.floor(i / 2), second = pair >= rowA, f = second ? -1 : 1
    const x = left + (second ? pair - rowA : pair) * pitch
    const cx = x + L / 2 + (i % 2 ? L + 6.6 : 0)
    const px = x + L + (i % 2 ? 4.4 : 2)
    const ex = cx + (i % 2 ? -1 : 1) * (L / 2 - .5)
    return { n: i + 1, cx, px, ex, zr: -f * rowZ, f }
  })
  return { xmin, xmax, zmax, xc, kx, cols, spots, lines }
}
