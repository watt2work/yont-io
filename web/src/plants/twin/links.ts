import { type Box3, CanvasTexture, Color, Group, Mesh, MeshBasicMaterial, QuadraticBezierCurve3, RepeatWrapping, SphereGeometry, type Texture, TubeGeometry, Vector3 } from 'three'
import type { LinkMedium, MachineLink } from './machine'
import type { TwinValues } from './view'

/** Each medium's colour: the plant's pipe colours (DIN 2403) brightened for a dark view, power yellow, signals blue. */
export const MEDIUM_COLOURS: Record<LinkMedium, string> = { oil: '#d0883a', water: '#4fc37f', air: '#b9c4c8', power: '#f0c43a', signal: '#78a8ff' }
const HOT = new Color('#ff5a3c')

let stripes: Texture | undefined
/** Chevrons pointing along the line (u), dark between them: the flow's direction. */
function stripeTexture() {
  if (stripes) return stripes
  const canvas = document.createElement('canvas')
  canvas.width = 64; canvas.height = 16
  const g = canvas.getContext('2d')!
  g.fillStyle = '#7a7a7a'; g.fillRect(0, 0, 64, 16)
  g.fillStyle = '#ffffff'
  g.beginPath(); g.moveTo(14, 0); g.lineTo(34, 8); g.lineTo(14, 16); g.lineTo(26, 16); g.lineTo(46, 8); g.lineTo(26, 0); g.closePath(); g.fill()
  stripes = new CanvasTexture(canvas)
  stripes.wrapS = stripes.wrapT = RepeatWrapping
  return stripes
}

/**
 * The functional links of a machine's auxiliaries (twin/machine.ts MachineAux), the same for every plant: an arc
 * from each auxiliary to the part it serves, in its medium's colour, chevrons moving along it with the live flow,
 * a heat the values give reddening it; faintly seen through what stands in front. Which system feeds what, not the
 * real pipe or cable route. `bounds` gives a part's box as it stands.
 */
export function machineLinks(links: readonly MachineLink[], bounds: (id: string) => Box3, size = 1) {
  const group = new Group()
  group.name = 'auxiliary links'
  // Stripe length along a line (metres): the chevrons move along it with the flow.
  const STRIPE = .7 * size
  const end = new SphereGeometry(.16 * size, 16, 10)
  const drawn = links.map(link => {
    const from = bounds(link.from), to = bounds(link.to)
    if (from.isEmpty() || to.isEmpty()) return undefined
    const start = from.getCenter(new Vector3()).setY(from.max.y + .05 * size)
    const stop = to.clampPoint(start, new Vector3())
    const middle = start.clone().lerp(stop, .5)
    middle.y = Math.max(start.y, stop.y) + size * 1.2 + .3 * size * start.distanceTo(stop)
    const curve = new QuadraticBezierCurve3(start, middle, stop), length = curve.getLength()
    const geometry = new TubeGeometry(curve, Math.max(24, Math.round(length * 4 / size)), .07 * size, 8)
    const map = stripeTexture().clone()
    map.repeat.set(length / STRIPE, 1); map.needsUpdate = true
    const colour = new Color(MEDIUM_COLOURS[link.medium])
    const solid = new MeshBasicMaterial({ color: colour, map, transparent: true, toneMapped: false })
    // Seen through what stands in front of it (concrete, a casing): faint, drawn last.
    const faint = new MeshBasicMaterial({ color: colour, map, transparent: true, opacity: .28, depthTest: false, depthWrite: false, toneMapped: false })
    const tube = new Mesh(geometry, solid), ghost = new Mesh(geometry, faint), tip = new Mesh(end, solid)
    ghost.renderOrder = 10
    tip.position.copy(stop)
    for (const m of [tube, ghost, tip]) { m.userData.noPick = true; m.raycast = () => {} }
    group.add(tube, ghost, tip)
    return { link, map, solid, faint, colour, level: 0, shown: 1, aim: 1 }
  })
  const lines = drawn.filter(d => !!d)
  return {
    group,
    /** Each frame: the flow eased toward the values, the chevrons moved, the heat and the highlight applied. */
    update(dt: number, values: TwinValues) {
      const ease = 1 - Math.exp(-dt / 1.2), fade = 1 - Math.exp(-dt / .25)
      for (const d of lines) {
        d.level += ((d.link.flow ? d.link.flow(values) : .4) - d.level) * ease
        d.map.offset.x -= dt * 1.6 * size * d.level / STRIPE
        d.shown += (d.aim - d.shown) * fade
        const heat = d.link.heat?.(values) ?? 0
        d.solid.color.copy(d.colour).lerp(HOT, Math.min(1, Math.max(0, heat)))
        d.faint.color.copy(d.solid.color)
        d.solid.opacity = d.shown
        d.faint.opacity = .28 * d.shown
      }
    },
    /** Brings these links (indices into `links`) forward and fades the rest; undefined shows all alike. */
    highlight(related?: ReadonlySet<number>) { lines.forEach(d => { d.aim = !related || related.has(links.indexOf(d.link)) ? 1 : .12 }) },
    /** The media drawn (for the legend). */
    media: () => [...new Set(lines.map(d => d.link.medium))],
    dispose() {
      group.removeFromParent()
      end.dispose()
      for (const d of lines) { d.map.dispose(); d.solid.dispose(); d.faint.dispose() }
      group.traverse(o => { if (o instanceof Mesh && o.geometry !== end) o.geometry.dispose() })
    },
  }
}
export type MachineLinks = ReturnType<typeof machineLinks>

/**
 * A link's flow that a step in a reading sets going and that dies away (a governor's or a pitch system's oil moves
 * while the vanes or blades move): a step of `full` or more moves it fully.
 */
export function stepFlow(channel: string, full: number) {
  let last: number | undefined, level = 0, at = 0
  return (values: TwinValues) => {
    const value = values[channel], now = performance.now() / 1000
    if (typeof value === 'number') {
      if (last !== undefined && Math.abs(value - last) > full / 80) { level = Math.min(1, .3 + Math.abs(value - last) / full); at = now }
      last = value
    }
    return level * Math.exp(-(now - at) / 3)
  }
}
