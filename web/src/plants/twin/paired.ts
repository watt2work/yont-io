import type { Box3, Object3D, Vector3 } from 'three'
import type { InspectPart, Inspection } from './inspect'

/** One build of a machine under the shared inspection tools: its model and the tools over it. */
export type MachineBuild<C extends string = string> = { body: Object3D; tools: Inspection<C> }

/**
 * A machine in two builds under the shared inspection tools (the Plants machine view, the tour's machine hall):
 * whole, which takes the plane cut, and opened as built (the partial section: the plant's own model with slices taken
 * out by hand, so what works inside, a valve, a runner, a shaft, stays whole), built on first use. The tools work on
 * both, so focus, x-ray, spread and a pick carry over when the section changes; picks, bounds and part cards come
 * from the build shown. The whole build's parts are the machine's parts (the opened build has no part of its own).
 * What the whole build's tools hold outside its body (auxiliaries round the machine) stays shown and pickable
 * with the opened build: its picks come first where it is nearer, its bounds join the opened build's.
 */
export function pairedInspection<C extends string, B extends MachineBuild<C>>(whole: B, build: () => B, repaint: () => void) {
  let opened: B | undefined, partial = false
  // The tools' state, for the opened build when it is built.
  let xray = false, focus: string | undefined, alone = false, spread = 0, ghostRest = false, apartId: string | undefined, apartAmount = 0
  let scope: string[] | undefined, emphasis: string[] | undefined, marked: string[] | undefined, layout: ((part: InspectPart<C>) => Vector3 | undefined) | undefined
  const builds = () => (opened ? [whole, opened] : [whole])
  const shown = () => (partial && opened ? opened : whole)
  const each = (f: (tools: Inspection<C>) => void) => { for (const b of builds()) f(b.tools) }
  /** Bounds from the build shown, with the opened build what the whole build's tools show round it. */
  const joined = (f: (tools: Inspection<C>) => Box3) => (partial && opened ? f(opened.tools).union(f(whole.tools)) : f(whole.tools))
  function open() {
    const b = build(), t = b.tools
    t.setLayout(layout); t.setSpread(spread); t.setScope(scope); t.setEmphasis(emphasis); t.setMarked(marked); t.setGhostRest(ghostRest); t.setXray(xray)
    t.setFocus(focus); t.setIsolated(alone ? focus : undefined); t.apartFrom(apartId); t.setApartSpread(apartAmount)
    return b
  }
  const tools: Inspection<C> = {
    parts: whole.tools.parts, nodes: whole.tools.nodes, planes: whole.tools.planes,
    /** The plane cut: the whole build only (the opened build is open already). */
    setSection: (across, at) => whole.tools.setSection(across, at),
    reach: across => whole.tools.reach(across),
    aim: eye => whole.tools.aim(eye),
    /** Housings opened in place: the whole build's (the opened build is a partial section of its own). */
    setOpenShells: on => whole.tools.setOpenShells(on),
    setXray(on) { xray = on; each(t => t.setXray(on)) },
    setFocus(id) { focus = id; if (!id) alone = false; each(t => t.setFocus(id)) },
    setIsolated(id) { alone = !!id; if (id) focus = id; each(t => t.setIsolated(id)) },
    setSpread(amount) { spread = amount; each(t => t.setSpread(amount)) },
    setLayout(next) { layout = next; each(t => t.setLayout(next)) },
    setEmphasis(ids) { emphasis = ids && [...ids]; each(t => t.setEmphasis(emphasis)) },
    setMarked(ids) { marked = ids && [...ids]; each(t => t.setMarked(marked)) },
    setGhostRest(on) { ghostRest = on; each(t => t.setGhostRest(on)) },
    setScope(ids) { scope = ids && [...ids]; each(t => t.setScope(scope)) },
    apartFrom(id) { apartId = id; apartAmount = 0; each(t => t.apartFrom(id)) },
    setApartSpread(amount) { apartAmount = amount; each(t => t.setApartSpread(amount)) },
    boundsOf: ids => joined(t => t.boundsOf(ids)),
    scopeBounds: () => joined(t => t.scopeBounds()),
    bounds: id => shown().tools.bounds(id),
    groupOf: id => shown().tools.groupOf(id),
    deep: () => partial || shown().tools.deep(),
    calm: () => shown().tools.calm(),
    stops: hit => shown().tools.stops(hit),
    // The whole build's tools pass its hidden body and stop at the opened build in front: what they find is round it.
    pick: ray => (partial && opened ? whole.tools.pick(ray) ?? opened.tools.pick(ray) : whole.tools.pick(ray)),
    dispose() { each(t => t.dispose()) },
  }
  return Object.assign(tools, {
    /** Shows the machine opened as built (the partial section), or whole. */
    setPartial(on: boolean) {
      partial = on
      if (on && !opened) opened = open()
      whole.body.visible = !on
      if (opened) opened.body.visible = on
      repaint()
    },
    /** The build shown, and every build made so far (whole first). */
    shown, builds,
  })
}
