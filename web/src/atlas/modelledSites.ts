import type { Group } from 'three'
import type { WaterTime } from '../plants/hydro/stationWater'
import { demoBuild } from '../distribution'
import { gedizAtlas } from '../plants/geothermal/atlas'
import { yesilirmakAtlas } from '../plants/hydro/yesilirmak/atlas'
import { egeAtlas } from '../plants/wind/ege/atlas'

/**
 * Atlas camera for a view of a modelled site: the point looked at, east and south of the site pin in metres, with
 * zoom, pitch and bearing.
 */
export type ModelledShot = { at: readonly [number, number]; zoom: number; pitch: number; bearing: number }
export type PreviewShot = { span: number; pitch: number; bearing: number; at?: [number, number, number] }
/** The heavy half of a modelled plant, loaded with its first use: its exterior on measured terrain and its views' cameras. */
export type ModelledModel = {
  exterior(options: { waterTime?: WaterTime; repaint?: () => void }): Group
  /** The camera of a view (undefined: the whole site) for the chosen unit; pixels is the map's height (a shot that frames a tower needs to know how much of it fits). */
  shot(view: string | undefined, unit: number, pixels: number): ModelledShot
}

/**
 * A site whose Atlas exterior is a modelled plant on measured terrain (fleet.json atlas_exterior) rather than the
 * generic illustration. Atlas has one shell for all of them (the exterior layer, the camera, the view picker); each
 * plant gives its content from its own folder: its technology, how far its terrain reaches, the inspection views of
 * its picker (and which of them follow the chosen unit), how long a view change eases, and its model. Light on
 * purpose: Geography imports it; the model loads with the globe.
 */
export type ModelledSite = {
  technology: string
  /** Across the modelled terrain, metres: the exterior stays loaded while the camera roams over it. */
  span: number
  /** Home card subject, independent of the terrain extent. Target in metres east, south and above the map. */
  preview: PreviewShot
  label: string
  views: { id: string; name: string }[]
  /** Views aimed at the chosen unit: they follow a change of unit. */
  unitViews?: string[]
  ease: number
  model(): Promise<ModelledModel>
}

/** The modelled plants, by design: a new plant adds its content here and nothing else in Atlas. */
export const modelledSites: Record<string, ModelledSite> = demoBuild ? {
  'yesilirmak-dam': yesilirmakAtlas,
  'ege-res': egeAtlas,
  'gediz-jes': gedizAtlas,
} : {}
export const modelledSite = (design?: string) => design ? modelledSites[design] : undefined
const models = new Map<string, Promise<ModelledModel>>()
/** A design's model, loaded once. */
export function modelledModel(design?: string) {
  const site = modelledSite(design)
  if (!site || !design) return undefined
  let model = models.get(design)
  if (!model) { model = site.model(); models.set(design, model); model.catch(() => models.delete(design)) }
  return model
}
/** The picker of an illustrative hydro site without a modelled exterior (the generic dam). */
export const hydroViews = modelledSites['yesilirmak-dam']?.views ?? [{ id: 'site', name: 'Tesis bütünü' }]
