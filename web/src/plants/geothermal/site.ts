import type { Vector3 } from 'three'
import { disposeExterior } from '../../atlas/exterior'
import type { SiteContent, SiteStage } from '../twin/site'
import type { TwinValues } from '../twin/view'
import { dressGround, heightField } from './ground'
import { applyValues, type Label, labelPoints, loadSite, spin, type Loaded } from './model'
import { siteStage } from './tour'

type GedizStage = SiteStage & { model: Loaded }

/**
 * The Gediz JES site (the measured terrain with the wells, the ORC plant and the switchyard) as content for the
 * shared site view (twin/SiteView.vue): the model's own viewpoints, the condenser fans turning with their fan
 * speed, the sun following the inspected place. The same sky, sun and ground as the site tour (tour.ts siteStage).
 * The twin draws its own pins: one per model label, keyed by its index, at the reported points; `ready` hands it the
 * viewpoint names and the labels once the model is in.
 */
export function gedizSite(ready: (scene: { names: Record<string, string>; labels: Label[] }) => void): SiteContent<GedizStage> {
  let keys: string[] = []
  return {
    async load(_renderer, repaint, signal) {
      const model = await loadSite(signal)
      const s = siteStage(repaint)
      s.scene.add(model.root)
      const ground = model.terrain ? (dressGround(model.terrain, repaint), heightField(model.terrain)) : undefined
      const points = labelPoints(model).map(label => label.point)
      keys = points.map((_, i) => `${i}`)
      ready({ names: model.viewpointNames, labels: model.labels })
      return {
        scene: s.scene, toneMapping: s.toneMapping, exposure: 1, model,
        update(dt: number, values: TwinValues, motion: boolean, _eye: Vector3, target: Vector3) {
          applyValues(model, values, motion); spin(model, dt); s.follow(target)
        },
        shot(id) {
          const view = model.viewpoints[id] ?? model.viewpoints.plant
          return view && { camera: view.at, target: view.look }
        },
        anchor: key => points[Number(key)],
        ground: ground && ((x, z) => ground.height(x, z)),
        dispose() { s.dispose(); disposeExterior(model.root as Parameters<typeof disposeExterior>[0]) },
      }
    },
    shots: [{ id: 'plant', name: 'Santral' }],
    label: 'Jeotermal dijital ikiz', select: 'Bakış noktaları', loading: 'Sahne yükleniyor…',
    limits: stage => ({ minDistance: stage.model.minDistance, maxDistance: 9000, maxPolar: Math.PI * .495, pan: 'ground' }),
    camera: { fov: 42, near: .5, far: 200000 }, near: { per: 300, min: .3, max: 12 }, shadowEvery: .12,
    /** The label pins: known once the model is in. */
    get points() { return keys },
    background: '#b4cbe0', shadows: true, power: 'high-performance',
  }
}
