import { ACESFilmicToneMapping, DirectionalLight, Group, HemisphereLight, Mesh, type Object3D, Scene, type ToneMapping, Vector3, type WebGLRenderer } from 'three'
import { disposeExterior } from '../../atlas/exterior'
import { VERTICAL } from '../twin/explode'
import { pairedInspection } from '../twin/paired'
import { type InspectOptions, inspection } from '../twin/inspect'
import type { MachineStage } from '../twin/machine'
import type { TwinValues } from '../twin/view'
import { concreteMaterial } from './civilMaterials'
import { componentOf, unitComponents } from './components'
import { foundryLight } from './foundry'
import { francisUnit, plantMachineTags } from './francis'
import { observedPose, scenarioPose, type ScenarioClock } from './flowMotion'
import type { Channel, Values } from './model'
import { machineParts, partFor, parts, type MachinePart } from './parts'
import { stationAux } from './stationAux'

/** Housings the x-ray turns see-through (with the concrete): what works inside them (runner, vanes, shaft, bearings, rotor, valve) stays solid. */
const SHELLS = new Set(['inlet-pipe', 'dismantling-joint', 'spiral-casing', 'head-cover', 'discharge-ring', 'draft-cone', 'draft-elbow', 'draft-outlet',
  'bearing-bracket', 'oil-bath', 'stator-frame', 'stator-feet', 'stator-core', 'stator-winding', 'air-coolers', 'upper-bracket', 'slip-ring-hood',
  'terminal-box', 'top-deck', 'access-ladder'])
/** Parts built round the shaft: taken apart, their rings lift out one inside the other, as a crane takes a unit apart. */
const ROUND = new Set<string>(['generator', 'distributor', 'bearing'].map(id => parts[id as MachinePart].name))

type Unit = ReturnType<typeof francisUnit>

/**
 * The shared inspection tools over a Francis unit, wherever it stands (the Plants views, the tour's machine hall):
 * every component a part (its machine part the group), the concrete a see-through stone shell that stays in the
 * ground when the unit is spread apart, the water passed through by clicks, the machine parts as the whole-unit spread.
 */
export function unitInspection(unit: Unit, repaint: () => void, options: Partial<InspectOptions<Channel>> = {}) {
  const partOf = (o: Object3D) => { for (let p: Object3D | null = o; p; p = p.parent) if ((machineParts as string[]).includes(p.userData.part)) return p.userData.part as MachinePart; return undefined }
  unit.body.traverse(o => {
    if (!(o instanceof Mesh)) return
    if (o.name === 'unit-water') { o.userData.noPick = true; return }
    if (!partOf(o)) { Object.assign(o.userData, { id: 'concrete', part: 'Beton gövde', info: '', path: ['İnşaat'], shell: true, stone: true, ground: true, noPick: true }); return }
    const c = componentOf(o)
    if (c) Object.assign(o.userData, { id: c.id, part: c.name, info: c.info, english: c.english, translation: c.translation, path: [parts[c.part].name], shell: SHELLS.has(c.id) })
  })
  return inspection<Channel>({
    root: unit.body, repaint,
    explode: [], // the unit is not spread apart as a whole: the section shows it in place, the components view its parts
    channelsOf: id => { const c = unitComponents[id]; return c ? parts[c.part].channels : [] },
    axisOf: group => (ROUND.has(group) ? VERTICAL : undefined),
    ...options,
  })
}

export type UnitStageOptions = { designFlow: number; showFlow: () => boolean; clock?: () => ScenarioClock | undefined
  /** The station auxiliaries round the unit, as parts (the components view's own components, the section's focus). */
  aux?: boolean }

/**
 * The HES plant unit (Francis, 60 MW) as content for the shared machine and components views (twin/MachineView.vue,
 * twin/PartsView.vue): the closed unit in its concrete, its components tagged with the inspection contract
 * (twin/inspect.ts), the machine parts as the whole-unit spread, the foundry light, the water moving with the
 * turbine flow, and on request the station auxiliaries round it.
 */
export async function unitStage(renderer: WebGLRenderer, repaint: () => void, signal: AbortSignal, options: UnitStageOptions): Promise<MachineStage> {
  const make = (closed: boolean) => francisUnit({ foundation: concreteMaterial(repaint), closed, encased: closed, repaint })
  const unit = make(true)
  const scene = new Scene(), root = new Group()
  root.add(unit.body)
  const [environment, aux] = await Promise.all([foundryLight(renderer, scene, .94), options.aux ? stationAux(repaint) : undefined])
  if (aux) root.add(aux)
  if (signal.aborted) { disposeExterior(root); environment.dispose(); throw new DOMException('Aborted', 'AbortError') }
  const sun = new DirectionalLight('#ffe9c8', 3.35); sun.position.set(-15, 25, 18); sun.target.position.set(-5, 2, 0)
  const rim = new DirectionalLight('#a9dbf4', 1.55); rim.position.set(4, 6, -8)
  scene.add(root, new HemisphereLight('#d8eeff', '#7a7169', 1.25), sun, sun.target, rim)
  renderer.localClippingEnabled = true

  // The closed unit takes the plane cut (its tools reach the auxiliaries round it); the unit opened as built (the
  // partial section: the concrete cut back, the casing, covers and stator with their front slice out) is built on first use.
  const tools = pairedInspection({ unit, body: unit.body, tools: unitInspection(unit, repaint, { root: aux ? root : unit.body }) }, () => {
    const opened = make(false)
    root.add(opened.body)
    return { unit: opened, body: opened.body, tools: unitInspection(opened, repaint, { root: opened.body }) }
  }, repaint)
  let travel = 0
  return {
    ...tools,
    scene, toneMapping: ACESFilmicToneMapping as ToneMapping, exposure: .91,
    update(dt: number, values: TwinValues, motion: boolean, eye: Vector3) {
      const v = values as Values, clock = options.clock?.()
      if (motion && !clock) travel += dt * (v.turbine_flow ?? 0) / options.designFlow
      const pose = clock ? scenarioPose(clock.frames, clock.seconds(), options.designFlow) : observedPose(v, travel, 0)
      tools.shown().unit.update(motion ? pose.turbineTravel : 0, pose.gate, pose.flow, options.showFlow() && tools.calm())
      tools.aim(eye)
    },
    anchor(channel: string) {
      const at = plantMachineTags[channel as Channel] ?? plantMachineTags.guide_vane_position
      if (!at) return undefined
      const point = new Vector3(...at), owner = partFor((plantMachineTags[channel as Channel] ? channel : 'guide_vane_position') as Channel)
      const shown = tools.shown().unit
      if ((machineParts as string[]).includes(owner)) point.add(shown.groups[owner as MachinePart].position)
      return shown.body.localToWorld(point)
    },
    dispose() { tools.dispose(); disposeExterior(root); environment.dispose() },
  }
}
