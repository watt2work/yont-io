import { Box3, BoxGeometry, Group, Matrix4, Mesh, Quaternion, Vector3 } from 'three'
import { type AuxId, auxiliaries, auxIds } from './auxiliaries'
import { hallFloor } from './civilMaterials'
import { projectSurface } from './surfaceProjection'

/**
 * Where the components view and its thumbnails look at an auxiliary from (the unit frame): its front, which faces
 * the hall's middle. In the unit frame the upstream wall lies toward −x and the river wall toward +x.
 */
export function auxSide(id: AuxId) {
  return auxiliaries[id].wall === 'upstream' ? new Vector3(17, 7, 7) : new Vector3(-17, 7, 7)
}

/**
 * The unit's station auxiliaries at their machine-hall places relative to the unit (the unit frame), each item on a
 * plinth with the hall's floor finish, as parts of the inspection contract: id `aux:<item>`, its group the name
 * of the auxiliary it belongs to (hydro/auxiliaries.ts), so each auxiliary is a component of its own; standing
 * aside, the unit's cut leaves them whole. Under them the generator floor (`aux:floor`, never picked), round the
 * unit's concrete: the turbine section's auxiliaries stand on it, not on plinths in the air.
 */
export async function stationAux(repaint: () => void) {
  const [{ hallEquipment }, { UNIT, FLOOR }] = await Promise.all([import('./yesilirmak/hallEquipment'), import('./yesilirmak/hall')])
  const kit = hallEquipment(repaint, new Set(auxIds.flatMap(id => auxiliaries[id].items))), root = new Group(), plinth = hallFloor(repaint)
  root.name = 'unit auxiliaries'
  const items = new Map(kit.items.map(item => [item.id, item]))
  for (const id of auxIds) {
    const aux = auxiliaries[id]
    for (const itemId of aux.items) {
      const item = items.get(itemId)
      if (!item) continue
      const b = new Box3().setFromObject(item.group)
      const slab = new Mesh(projectSurface(new BoxGeometry(b.max.x - b.min.x + .8, .3, b.max.z - b.min.z + .8), 3.2), plinth)
      slab.position.set((b.min.x + b.max.x) / 2, FLOOR - .15, (b.min.z + b.max.z) / 2)
      item.group.add(slab)
      const shift = aux.shift?.[itemId]
      if (shift) item.group.position.add(new Vector3(...shift))
      Object.assign(item.group.userData, { id: `aux:${itemId}`, part: item.name, info: item.info, path: [aux.name], aside: true })
      root.add(item.group)
    }
  }
  root.add(generatorFloor(new Box3().setFromObject(root), UNIT, FLOOR, repaint))
  root.applyMatrix4(new Matrix4().compose(UNIT, new Quaternion().setFromAxisAngle(new Vector3(0, 1, 0), Math.PI / 2), new Vector3(1, 1, 1)).invert())
  return root
}

/** Half the side of the unit's concrete block (unit frame): the floor leaves its top open. */
const BLOCK = 4.9
/**
 * The generator floor under the auxiliaries and round the unit (hall metres): a slab 1.5 m past them, a hole where
 * the unit's concrete comes up to the same level; a centimetre down, so their plinths stay on top.
 */
function generatorFloor(round: Box3, unit: Vector3, floor: number, repaint: () => void) {
  const x0 = Math.min(round.min.x, unit.x - BLOCK) - 1.5, x1 = Math.max(round.max.x, unit.x + BLOCK) + 1.5
  const z0 = Math.min(round.min.z, unit.z - BLOCK) - 1.5, z1 = Math.max(round.max.z, unit.z + BLOCK) + 1.5
  const hx0 = unit.x - BLOCK, hx1 = unit.x + BLOCK, hz0 = unit.z - BLOCK, hz1 = unit.z + BLOCK
  const deck = new Group(), finish = hallFloor(repaint), thick = .4
  for (const [a, b, c, d] of [[x0, hx0, z0, z1], [hx1, x1, z0, z1], [hx0, hx1, z0, hz0], [hx0, hx1, hz1, z1]]) {
    if (b - a < .01 || d - c < .01) continue
    const slab = new Mesh(projectSurface(new BoxGeometry(b - a, thick, d - c), 3.2), finish)
    slab.position.set((a + b) / 2, floor - .01 - thick / 2, (c + d) / 2)
    slab.receiveShadow = true
    deck.add(slab)
  }
  Object.assign(deck.userData, { id: 'aux:floor', part: 'Jeneratör katı döşemesi', info: '', path: ['Jeneratör katı'], noPick: true, stone: true, aside: true })
  return deck
}
