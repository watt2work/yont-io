import type { Box3, Vector3, WebGLRenderer } from 'three'
import type { InspectPart, Inspection } from './inspect'
import type { TwinStage, TwinValues } from './view'

/**
 * What a plant gives the shared machine view (twin/MachineView.vue: the HES turbine section, the RES nacelle
 * section, and any plant's machine after them). The view, tools, pick panel and cut are the same for every plant;
 * this is only the plant's content. Strings are message keys (translated by the view).
 */
export type MachineStage = TwinStage & Inspection & {
  /** Where a channel's reading is shown on the model (world), if it has a place. */
  anchor?(channel: string): Vector3 | undefined
  /** Shows the machine opened as built (the partial section, twin/paired.ts), or as it is; given when content.partial is. */
  setPartial?(on: boolean): void
}
/** The machine's sections: whole, opened as built (a model of the plant's own), cut by a plane. */
export type MachineCut = 'whole' | 'partial' | 'plane'
/** A focus of the machine: the parts whose group passes the test. */
export type MachineArea = { id: string; name: string; test: (group: string) => boolean }
export type MachineSensor = { tag: string; tr: string; digits: number; unit: string }
/** What a link carries: its colour (twin/links.ts) and its legend entry. */
export type LinkMedium = 'oil' | 'water' | 'air' | 'power' | 'signal'
/**
 * A functional link from an auxiliary to the machine part it serves (part ids of the stage): which system feeds
 * what, not the real pipe or cable route. `flow` (0..1) moves it, `heat` (0..1) reddens it, from the live values.
 */
export type MachineLink = { from: string; to: string; medium: LinkMedium; flow?: (values: TwinValues) => number; heat?: (values: TwinValues) => number }
/**
 * The plant's auxiliary systems round the machine (parts of the stage, with their floor), shown only in a focus of
 * their own after the whole machine, with their links to it: picking one brings its links and what it serves
 * forward; picking a machine part, the systems that feed it.
 */
export type MachineAux = {
  /** The focus's name, and the note that the links are functional. */
  name: string; note: string
  /**
   * The auxiliaries' parts standing apart round the machine (and their floor): hidden outside the focus. None where
   * they are in the machine itself (a nacelle's): the focus then shows the machine with their links.
   */
  parts?: (part: InspectPart) => boolean
  links: MachineLink[]
  /** The floor they stand on (a part id): kept solid when a pick fades the rest. */
  floor?: string
  /** The framing direction and room of the focus (the machine and every auxiliary). */
  side: Vector3; fill: number
  /** The links' scale: 1 for a machine hall (lines 14 cm thick, arcs rising over the equipment), less in a nacelle. */
  size?: number
}
export type MachineContent<S extends MachineStage = MachineStage> = {
  load: (renderer: WebGLRenderer, repaint: () => void, signal: AbortSignal) => Promise<S>
  areas: MachineArea[]
  /** The focus list's first entry: the whole machine. */
  whole: string
  /** Titles of the cut buttons: what the open and the whole machine show. */
  openTitle: string
  closedTitle: string
  /**
   * The partial section (the machine opened as built: the plant's own model with slices taken out by hand), if the
   * plant has one: its button's title. The view then opens on it (the stage gives setPartial).
   */
  partial?: string
  label: string
  loading: string
  /** The cut: across this axis (through the machine centre), at this distance from it to start with. */
  across: Vector3
  offset: number
  /** The framing direction, and how much room the whole machine and one area get. */
  side: Vector3
  fill: { whole: number; area: number }
  /** The whole machine's box, if not everything in the model (a camera box of the plant's own). */
  frame?(stage: S): Box3
  sensor: (channel: string) => MachineSensor | undefined
  /** The auxiliary systems round the machine and their links (a focus of their own), if the plant gives them. */
  aux?: MachineAux
  camera?: { fov?: number; near?: number; far?: number }
  /** Draw over the page's own background (no scene background). */
  transparent?: boolean
  shadows?: boolean
}
