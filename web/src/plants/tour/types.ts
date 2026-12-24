import type { Component } from 'vue'
import type { Box3, Camera, Raycaster, Scene, ToneMapping, Vector3, WebGLRenderer } from 'three'
import type { Coordinates } from '../../fleetMap'

/**
 * The plant tour (Plants → "Santrali gez") is one shell for every modelled plant: PlantTour.vue draws the bar,
 * scenes, viewpoints, live tags, walk mode, inspection card, part card, the ways between scenes and the Atlas
 * time bar. A plant only supplies its scenes (what is built, where one can walk, what can be picked) through
 * these contracts, so the hydro facility and the wind farm look and behave alike.
 */
export type XYZ = [number, number, number]
/** Sun direction as Atlas gives it for the place and minute (unit vector: east, north, up). */
export type SunAt = { east: number; north: number; up: number }
export type Values = Readonly<Record<string, number | null | undefined>>

/** A viewpoint; cut names a section mode the view opens (and leaving it closes). */
export type TourView = { id: string; name: string; target: XYZ; camera: XYZ; cut?: string }
/**
 * A live tag: a name, a note, the channels whose readings it shows and, optionally, the part it opens, the way
 * it starts (a door or ladder to another scene), or that it lies below the floor (shown only when the inspection
 * reaches there).
 */
/** A labelled thing in a scene; `view` is where the tour opens when asked to show it in place (twin/PlantTwin's tour(start)). */
export type TourTag = { id: string; name: string; info: string; at: XYZ; channels: string[]; part?: string; way?: string; below?: boolean; view?: { camera: XYZ; target: XYZ } }
/** Where the tour opens instead of the plant's own start: a scene and one of its tags (its viewpoint and card). */
export type TourStart = { scene: string; tag: string }
export type Sensor = { tr: string; tag: string; digits: number; unit: string }

/** Where one can stand: a start under a point, a step that walls and drops refuse, the floor under a point. */
export interface Walker {
  start(x: number, z: number, y: number): Vector3
  move(feet: Vector3, dx: number, dz: number): Vector3
  find?(x: number, z: number, y: number): Vector3 | undefined
  /** The highest the eyes may be above the feet (a low roof bends the head). */
  headroom?(feet: Vector3): number
}

export type SectionChoice = { id: string; label: string; hint: string }
/** The part card, already in the user's language; items are the other parts of the part's group (choosing one moves the card to it). */
export type PartCard = { title: string; subtitle?: string; info: string; channels: string[]; items: { id: string; name: string }[] }

/** The inspection tools of a scene that has pickable machinery (the hall, the nacelle): tour/inspection.ts builds them over the shared tools. */
export interface Inspection {
  sections: SectionChoice[]
  /** The cutting plane's range for a planar mode, [min, max, step] in metres; undefined for a fixed mode. */
  range(mode: string): [number, number, number] | undefined
  rangeLabel: string
  xrayHint: string
  setSection(mode: string, at: number): void
  setXray(on: boolean): void
  setFocus(part?: string): void
  setIsolated(part?: string): void
  /** Whether the view reaches below the floor (tags marked below show then). */
  deep(): boolean
  bounds(part: string): Box3
  pick(ray: Raycaster): string | undefined
  card(part: string): PartCard | undefined
}

/** flying: the keys are moving the orbit camera this frame. */
export type FrameContext = { values: Values; motion: boolean; walking: boolean; flying: boolean; reduced: boolean; camera: Camera; target: Vector3 }
/** A built scene. */
export interface TourStage {
  scene: Scene
  toneMapping: ToneMapping
  exposure?: number
  views: TourView[]
  tags: TourTag[]
  daylight(sun: SunAt): void
  walker(): Walker
  /** Per frame: live values, animation, and keeping the orbit camera where it belongs (above ground, inside walls). */
  frame(dt: number, context: FrameContext): void
  /** A viewpoint was chosen (the site re-aims its shadow box). */
  showView?(id: string): void
  inspection?: Inspection
  dispose(): void
}

export type CameraLimits = { near: number; far: number; minDistance: number; maxDistance: number; maxPolar: number; maxTargetRadius?: number; cursor?: XYZ }
export interface TourSceneDefinition {
  id: string
  name: string
  icon: Component
  /** Indoors: a slower walk and acceleration, a short look ahead when leaving the walk. */
  inside: boolean
  /** Shown while the scene loads (models fetched over the network). */
  loading?: string
  limits: CameraLimits
  /** Walking pace and running pace, m/s. */
  pace: [number, number]
  /** Where one stands, and the walk heading (radians), when the scene is chosen from the bar; else where a way into it arrives. */
  entry?: { spot: XYZ; yaw: number }
  build(renderer: WebGLRenderer, repaint: () => void, signal: AbortSignal): TourStage | Promise<TourStage>
}

/**
 * A way between scenes (a tower lift, a stair): standing at its start (or choosing its tag) offers the ride,
 * a short card covers the change of scene, and one goes on walking at the other end.
 */
export interface TourWay {
  id: string
  from: string
  to: string
  /** The view chosen on arrival (behind the walker; the camera leaves it at once). */
  view?: string
  icon: Component
  prompt: string
  ride: string
  note: string
  seconds: number
  start(stage: TourStage): Vector3 | undefined
  arrive(stage: TourStage): { spot: Vector3; yaw: number } | undefined
}

/** What the shell can be asked to do when the tour opens. */
export interface TourControl {
  choose(scene: string, view?: string): Promise<void>
  enterWalk(): void
  walkFrom(spot: Vector3, yaw: number): void
  stage(scene: string): TourStage | undefined
}

export interface TourPlant {
  name: string
  /** After "Santral gezisi" in the bar (the unit, for a wind farm). */
  subtitle?: string
  /** The plant's pin: the time bar's sunrise, sunset and sun. */
  point: Coordinates
  scenes: TourSceneDefinition[]
  ways?: TourWay[]
  sensor(channel: string): Sensor
  /** The button that hands a channel back to the Plants twin. */
  inspectLabel: string
  logarithmicDepth?: boolean
  open(tour: TourControl): Promise<void> | void
}
