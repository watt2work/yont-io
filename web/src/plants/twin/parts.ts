import type { Vector3, WebGLRenderer } from 'three'
import type { MachineSensor, MachineStage } from './machine'

/** A test on a part's group (twin/inspect.ts: the first two names of its path). */
export type GroupTest = (group: string) => boolean

/**
 * What a plant gives the shared components view (twin/PartsView.vue, "Santral bileşenleri": the HES unit, the
 * RES nacelle, and any plant's machine after them): its model with the inspection contract, which parts each of
 * its components (part cards) shows. The view, the pick panel, x-ray and framing are the same for every plant. Strings are message keys.
 */
export type PartsContent<S extends MachineStage = MachineStage> = {
  load: (renderer: WebGLRenderer, repaint: () => void, signal: AbortSignal) => Promise<S>
  /** The parts of one component (a part card's id). */
  scope: (id: string) => GroupTest
  /** How one component is framed where not as the rest: from another side (equipment facing another way), further off. */
  frameOf?: (id: string) => { side: Vector3; fill?: number } | undefined
  sensor: (channel: string) => MachineSensor | undefined
  label: string
  loading: string
  /** Where the eye frames the component from. */
  side: Vector3
  background: string
  camera?: { fov?: number; near?: number; far?: number }
  transparent?: boolean
  shadows?: boolean
}
