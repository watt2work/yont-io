export function seeded(seed: number) {
  let s = seed
  return () => {
    s = (s * 16807) % 2147483647
    return s / 2147483647
  }
}

export function tileEdges(size: number) {
  // Shapes near an edge are drawn again on the opposite side so the tile repeats without a seam.
  return (x: number, y: number, r: number, draw: (x: number, y: number) => void) => {
    for (const dx of [0, x < r ? size : x > size - r ? -size : 0].filter((v, i) => i === 0 || v !== 0))
      for (const dy of [0, y < r ? size : y > size - r ? -size : 0].filter((v, i) => i === 0 || v !== 0)) draw(x + dx, y + dy)
  }
}

// The same procedural meadow and crushed stone in the Plants twin and Atlas.
export function yardSurface(kind: 'grass' | 'stones') {
  const size = 512, sheet = document.createElement('canvas')
  sheet.width = size; sheet.height = size
  const ctx = sheet.getContext('2d')!
  const rand = seeded(kind.length * 977 + 13), tiled = tileEdges(size)
  if (kind === 'stones') {
    // Crushed stone in mixed tones, each stone with a contact shadow and a highlight.
    ctx.fillStyle = '#6f675c'; ctx.fillRect(0, 0, size, size)
    const tones = ['#c4baa9', '#b2a897', '#a89d8b', '#cfc6b6', '#9a8f7e', '#bcb19f', '#8e8474', '#c9bfae', '#b5ad9f', '#857b6c', '#d6cfc2']
    for (let i = 0; i < 9000; i++) {
      const x = rand() * size, y = rand() * size, r = 2 + rand() * 4.5, turn = rand() * Math.PI, squash = .55 + rand() * .45
      const tone = tones[Math.floor(rand() * tones.length)]
      tiled(x, y, r + 2, (px, py) => {
        ctx.fillStyle = 'rgba(30,26,22,.55)'; ctx.beginPath(); ctx.ellipse(px + 1.2, py + 1.4, r, r * squash, turn, 0, Math.PI * 2); ctx.fill()
        ctx.fillStyle = tone; ctx.beginPath(); ctx.ellipse(px, py, r, r * squash, turn, 0, Math.PI * 2); ctx.fill()
        ctx.fillStyle = 'rgba(255,255,255,.16)'; ctx.beginPath(); ctx.ellipse(px - r * .25, py - r * .25, r * .45, r * .3 * squash, turn, 0, Math.PI * 2); ctx.fill()
      })
    }
  } else {
    // Meadow: soft darker and drier patches first, then short blades in mixed greens.
    ctx.fillStyle = '#637d65'; ctx.fillRect(0, 0, size, size)
    for (let i = 0; i < 70; i++) {
      const x = rand() * size, y = rand() * size, r = 30 + rand() * 90, tone = rand() < .5 ? '74,98,77' : '126,150,115'
      tiled(x, y, r, (px, py) => {
        const glow = ctx.createRadialGradient(px, py, 0, px, py, r)
        glow.addColorStop(0, `rgba(${tone},.45)`); glow.addColorStop(1, `rgba(${tone},0)`)
        ctx.fillStyle = glow; ctx.fillRect(px - r, py - r, r * 2, r * 2)
      })
    }
    const tones = ['#799579', '#5a775e', '#8ea786', '#70866a', '#a1b18a', '#4b684f', '#859978']
    for (let i = 0; i < 26000; i++) {
      const x = rand() * size, y = rand() * size, length = 2 + rand() * 5, lean = (rand() - .5) * 1.1
      ctx.strokeStyle = tones[Math.floor(rand() * tones.length)]; ctx.lineWidth = 1 + rand() * .8
      tiled(x, y, 10, (px, py) => { ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px + Math.sin(lean) * length, py - Math.cos(lean) * length); ctx.stroke() })
    }
  }
  return sheet
}
