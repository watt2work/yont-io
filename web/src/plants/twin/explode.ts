import { type Box3, Vector3 } from 'three'

/** The axis a machine part is built round: its index (0 x, 1 y, 2 z) and the way pieces come out along it. */
export type ExplodeAxis = { index: 0 | 1 | 2; direction: Vector3 }
export const VERTICAL: ExplodeAxis = { index: 1, direction: new Vector3(0, 1, 0) }

/**
 * How far each piece of a machine part moves when the part is taken apart: world metres at full spread, to be
 * scaled by the amount. Shared by every plant's pick panel (HES turbine section and components, RES nacelle).
 * Pieces off the axis move out from the part centre. Round an axis (HES generator, distributor and bearing; RES
 * shaft line and yaw ring), the rings round it come out one inside the other, as a crane takes a unit apart (the
 * rotor out of the stator, the vanes out of the stay ring), and what sits beyond them goes with them.
 */
export function explodeOffsets(pieces: Box3[], whole: Box3, axis?: ExplodeAxis): Vector3[] {
  const centre = whole.getCenter(new Vector3())
  const k = axis?.index ?? 1, direction = axis?.direction ?? VERTICAL.direction
  const [a, b] = ([0, 1, 2] as const).filter(i => i !== k)
  // Along the axis, measured the way the pieces come out (a direction against the axis turns the boxes round).
  const s = direction.getComponent(k) < 0 ? -1 : 1
  const along = (p: Vector3) => s * p.getComponent(k), c = (i: number) => centre.getComponent(i), ck = s * centre.getComponent(k)
  const low = (box: Box3) => s > 0 ? box.min.getComponent(k) : -box.max.getComponent(k)
  const high = (box: Box3) => s > 0 ? box.max.getComponent(k) : -box.min.getComponent(k)
  const around = (box: Box3) => !!axis && box.min.getComponent(a) < c(a) && box.max.getComponent(a) > c(a) && box.min.getComponent(b) < c(b) && box.max.getComponent(b) > c(b)
  const top = high(whole) - (high(whole) - low(whole)) * .22
  const reach = (box: Box3) => Math.max(box.max.getComponent(a) - c(a), c(a) - box.min.getComponent(a), box.max.getComponent(b) - c(b), c(b) - box.min.getComponent(b))
  const items = pieces.map(box => ({ box, at: box.getCenter(new Vector3()) }))
  const rings = items.filter(p => around(p.box) && low(p.box) < ck && high(p.box) > ck).sort((x, y) => reach(y.box) - reach(x.box))
  // Each ring moves along the axis until it clears the one outside it.
  const lift = new Map<(typeof items)[number], number>()
  let raised = 0, ceiling = -Infinity
  for (const ring of rings) {
    if (ceiling > -Infinity) raised = Math.max(raised, ceiling + .25 - low(ring.box))
    lift.set(ring, raised); ceiling = high(ring.box) + raised
  }
  return items.map(piece => {
    const offset = new Vector3()
    const ring = lift.get(piece)
    if (ring !== undefined) offset.addScaledVector(direction, ring)
    else if (around(piece.box)) offset.addScaledVector(direction, (along(piece.at) > ck ? raised : 0) + (along(piece.at) - ck) * .4) // covers and decks beyond the rings
    else {
      offset.copy(piece.at).sub(centre).multiplyScalar(1.15)
      if (axis && along(piece.at) > top) offset.addScaledVector(direction, raised)
    }
    return offset
  })
}

/** An axis not along x, y or z (a blade's own axis, at the rotor's angle): explodeOffsets' boxes cannot be measured along it. */
const oblique = (axis: ExplodeAxis) => Math.abs(axis.direction.getComponent(axis.index)) < .99

/**
 * Pieces taken off along an axis at any angle, as a blade comes off its bearing: the innermost stays, each piece
 * further out goes out along the axis until it clears the one inside it, so the outer ones go furthest. Boxes are
 * measured along the axis by their corners.
 */
export function alongOffsets(pieces: Box3[], direction: Vector3): Vector3[] {
  const d = direction.clone().normalize(), corner = new Vector3()
  const span = (box: Box3) => {
    let low = Infinity, high = -Infinity
    for (let i = 0; i < 8; i++) {
      corner.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z)
      const t = corner.dot(d); low = Math.min(low, t); high = Math.max(high, t)
    }
    return { low, high, at: box.getCenter(new Vector3()).dot(d) }
  }
  const items = pieces.map((box, i) => ({ i, ...span(box) })).sort((x, y) => x.at - y.at)
  const out = pieces.map(() => new Vector3())
  let ceiling = -Infinity, raised = 0
  for (const item of items) {
    if (ceiling > -Infinity) raised = Math.max(raised, ceiling + .3 - item.low)
    out[item.i].copy(d).multiplyScalar(raised)
    ceiling = Math.max(ceiling, item.high + raised)
  }
  return out
}

/** The offsets along an axis: explodeOffsets for x, y or z, alongOffsets for any other. */
function offsetsAlong(pieces: Box3[], whole: Box3, axis?: ExplodeAxis) {
  return axis && oblique(axis) ? alongOffsets(pieces, axis.direction) : explodeOffsets(pieces, whole, axis)
}

/**
 * Where each piece of a group goes, for every plant, so that none is driven into the rest of the machine (the RES
 * coupling not into the generator). First the way the group comes apart: the plant's axis either way along it, or
 * lifted straight up as a crane would. Then each piece on its own: one that still runs into something goes the other
 * way, or up, whichever is clearer; pieces already placed count too. `others` are the boxes of everything outside
 * the group; one round them all (the cover) is left out. A piece is swept from home to where it goes and what it
 * newly overlaps counts; the plant's own choice wins anything close.
 */
export function clearOffsets(pieces: Box3[], whole: Box3, axis: ExplodeAxis | undefined, others: Box3[]): Vector3[] {
  const near = others.filter(o => !o.containsBox(whole) && o.intersectsBox(whole.clone().expandByScalar(4)))
  const overlap = (x: Box3, y: Box3) => { const i = x.clone().intersect(y); return i.isEmpty() ? 0 : (i.max.x - i.min.x) * (i.max.y - i.min.y) * (i.max.z - i.min.z) }
  const hits = (home: Box3, offset: Vector3, placed: Box3[] = []) => {
    const moved = home.clone().translate(offset), swept = home.clone().union(moved)
    return near.reduce((t, o) => t + Math.max(0, overlap(swept, o) - overlap(home, o)), 0) + placed.reduce((t, o) => t + overlap(moved, o), 0)
  }
  const better = (cost: number, least: number) => cost < least * .8 - 1e-4
  let offsets = offsetsAlong(pieces, whole, axis)
  if (axis) {
    const total = (o: Vector3[]) => o.reduce((t, offset, i) => t + hits(pieces[i], offset), 0)
    let least = total(offsets)
    const candidates = [{ index: axis.index, direction: axis.direction.clone().negate() }, ...(axis.index !== 1 || oblique(axis) ? [VERTICAL] : [])]
    for (const candidate of candidates) {
      const next = offsetsAlong(pieces, whole, candidate), cost = total(next)
      if (better(cost, least)) { offsets = next; least = cost }
    }
  }
  const placed: Box3[] = []
  return offsets.map((offset, i) => {
    let best = offset, least = hits(pieces[i], offset, placed)
    if (least > 1e-4 && offset.lengthSq() > 1e-6) {
      for (const other of [offset.clone().negate(), new Vector3(0, offset.length(), 0)]) {
        const cost = hits(pieces[i], other, placed)
        if (better(cost, least)) { best = other; least = cost }
      }
    }
    placed.push(pieces[i].clone().translate(best))
    return best
  })
}
