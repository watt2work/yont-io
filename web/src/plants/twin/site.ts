import type { Vector3, WebGLRenderer } from 'three'
import type { MachineSensor } from './machine'
import type { TwinStage } from './view'

export type XYZ = [number, number, number]
/** Where the eye stands for a viewpoint, and what it looks at (world metres). */
export type SiteShot = { camera: XYZ; target: XYZ }
export type SiteChoice = { id: string; name: string }

/** A plant scene seen from viewpoints (its site, a waterway course): what the shared site view needs of it. */
export interface SiteStage extends TwinStage {
  /** A viewpoint, for a panel of this aspect; the stage may light it (its shadow box). */
  shot(id: string, aspect: number): SiteShot | undefined
  /** Where a channel's tag stands (world). */
  anchor?(channel: string): Vector3 | undefined
  /** Ground height under (x, z), where the site has terrain: the eye stays above it. */
  ground?(x: number, z: number): number | undefined
}
export type SiteLimits = {
  minDistance: number
  maxDistance: number
  /** Lowest the eye may go, radians from straight down. */
  maxPolar?: number
  /** Panning keeps the orbit centre within `radius` of `cursor`. */
  cursor?: XYZ
  radius?: number
  /** Drag pans across the ground (a site) or across the screen (a model). */
  pan: 'ground' | 'screen'
}

/**
 * What a plant gives the shared site view (twin/SiteView.vue: the HES waterway and exterior, the RES ridge, and
 * any plant's site after them). The renderer, camera, controls, frame rate, picking, the viewpoint list and the
 * live tags are the view's; this is only the plant's content. Strings are message keys (translated by the view).
 */
export type SiteContent<S extends SiteStage = SiteStage> = {
  load: (renderer: WebGLRenderer, repaint: () => void, signal: AbortSignal) => Promise<S>
  /** The viewpoint list (the first is where the view opens), optionally in groups. */
  shots: SiteChoice[]
  groups?: { label: string; options: SiteChoice[] }[]
  label: string
  select: string
  loading: string
  hint?: string
  limits(stage: S): SiteLimits
  camera?: { fov?: number; near?: number; far?: number }
  /** Viewpoints framed to the panel's shape: placed again when it changes size. */
  wide?: string[]
  /** A click on the model: the viewpoint the picked thing leads to. */
  shotOf?: (picked: string) => string | undefined
  /** The channel a viewpoint is about: choosing the viewpoint chooses it. */
  channelOf?: (shot: string) => string | undefined
  /** The channels tagged on the model at a viewpoint. */
  tags?: (shot: string, selected: string) => string[]
  /** Channels whose places on the panel are reported (`project`), for a plant that draws its own pins. */
  points?: string[]
  sensor?: (channel: string) => MachineSensor | undefined
  /** The shadow map is redrawn this often (seconds) while the model moves (turning rotors); never without it. */
  shadowEvery?: number
  /** The near plane: the view distance over `per`, at most half the eye's height over the ground, within min..max. */
  near?: { per: number; min: number; max: number }
  /** The panel behind a transparent canvas, or the sky colour before the scene draws. */
  background: string
  transparent?: boolean
  shadows?: boolean
  power?: WebGLPowerPreference
}
