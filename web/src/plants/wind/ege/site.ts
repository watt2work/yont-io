import type { Vector3 } from 'three'
import type { SiteContent, SiteStage } from '../../twin/site'
import type { TwinValues } from '../../twin/view'
import type { Signal } from '../simulation'
import { anchors, groundHeights, type Loaded, turbineView } from './model'
import { siteStage } from './tour'

type RidgeStage = SiteStage & { model: Loaded }
const UNIT_SHOTS = ['turbine', 'nacelle', 'base']

/**
 * The Ege RES ridge (the real terrain with its twelve turbines, Atlas ground and maquis round the chosen unit) as
 * content for the shared site view (twin/SiteView.vue): the unit's own viewpoints and the ridge's (overview, row,
 * substation), the rotors turning with the readings, the sun following the inspected place. The same scene as
 * the site tour (tour.ts siteStage). The plant places its own pins at the reported points.
 */
export function egeSite(unit: number): SiteContent<RidgeStage> {
  return {
    async load(_renderer, repaint, signal) {
      const site = await siteStage(repaint, signal, unit)
      const height = site.model.terrain ? groundHeights(site.model.terrain) : undefined
      const points = anchors(site.model, 'site', unit)
      return {
        ...site,
        update: (dt: number, values: TwinValues, motion: boolean, _eye: Vector3, target: Vector3) => site.update(dt, values as Partial<Record<Signal, number | null>>, motion, target),
        shot(id) {
          const view = UNIT_SHOTS.includes(id) ? turbineView(site.model, unit, id) : site.model.viewpoints[id] ?? turbineView(site.model, unit)
          return view && { camera: view.at, target: view.look }
        },
        anchor: channel => points[channel],
        ground: height && ((x, z) => height(x, z)),
      }
    },
    shots: [{ id: 'turbine', name: 'Seçili türbin' }],
    label: 'Gerçek sırtta 3B saha', select: 'Saha görünümü odağı', loading: 'Sahne yükleniyor…',
    limits: stage => ({ minDistance: stage.model.minDistance, maxDistance: 12000, maxPolar: Math.PI * .495, pan: 'ground' }),
    camera: { fov: 40, near: .5, far: 200000 }, near: { per: 300, min: .3, max: 12 }, shadowEvery: .12,
    points: ['wind_speed', 'rotor_speed', 'blade_pitch', 'active_power'],
    background: '#a9c3d8', shadows: true, power: 'high-performance',
  }
}
