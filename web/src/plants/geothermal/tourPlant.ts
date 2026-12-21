import { Factory, Map as MapIcon } from 'lucide-vue-next'
import { Vector3 } from 'three'
import type { Coordinates } from '../../fleetMap'
import type { CameraLimits, TourPlant, TourStage } from '../tour/types'
import { dressGround, heightField, type HeightField } from './ground'
import { applyValues, loadSite, sensors, spin, type Loaded } from './model'
import { siteStage, siteWalker, tourContent, type TourScene } from './tour'

/** Atlas's fleet pin of Gediz JES: the same point gives the tour the same sunrise, sunset and sun. */
export const GEDIZ_POINT: Coordinates = [28.44609, 38.44644]
const LIMITS: CameraLimits = { near: .1, far: 200000, minDistance: 6, maxDistance: 4200, maxPolar: .495, maxTargetRadius: 1700 }
type Site = { model: Loaded; ground: HeightField; content: ReturnType<typeof tourContent> }

/**
 * Gediz JES in the plant tour: the field (wells, reinjection, switchyard) and the plant, two scenes on the one
 * site model, loaded once. The tour opens on the plant. The wells lie up to a kilometre from the plant: a brisk
 * walk, and a fast run with Shift.
 */
export function gedizTour(): TourPlant {
  let site: Promise<Site> | undefined
  const load = (repaint: () => void, signal: AbortSignal) => site ??= loadSite(signal).then(model => {
    if (!model.terrain) throw new Error('Terrain missing')
    dressGround(model.terrain, repaint)
    const ground = heightField(model.terrain)
    return { model, ground, content: tourContent(model, ground) }
  })
  let walker: ReturnType<typeof siteWalker> | undefined
  async function stage(id: TourScene, repaint: () => void, signal: AbortSignal): Promise<TourStage> {
    const { model, ground, content } = await load(repaint, signal)
    const s = siteStage(repaint), shadowAt = new Vector3(Number.NaN, 0, 0)
    return {
      scene: s.scene, toneMapping: s.toneMapping, views: content.views[id], tags: content.tags[id],
      daylight: sun => s.daylight(sun),
      walker: () => (walker ??= siteWalker(model, ground)),
      frame(dt, { values, motion, walking, reduced, camera, target }) {
        if (model.root.parent !== s.scene) { s.scene.add(model.root); shadowAt.x = Number.NaN } // the site moves to the scene on show
        if (!walking) { // never under the ground
          const min = ground.height(camera.position.x, camera.position.z) + 1.7
          if (camera.position.y < min) { const up = min - camera.position.y; camera.position.y += up; target.y += up }
        }
        // The sun's shadowed square follows the eye (walking) or the orbit target; redrawn when that moves on.
        const focus = walking ? camera.position : target
        if (!(focus.distanceTo(shadowAt) < 8)) { shadowAt.copy(focus); s.follow(focus); repaint() }
        applyValues(model, values, motion) // condenser fans turn with their measured fan speed
        if (!reduced) spin(model, dt)
      },
      dispose: () => s.dispose(),
    }
  }
  return {
    name: 'Gediz JES', point: GEDIZ_POINT, logarithmicDepth: true,
    inspectLabel: 'İkizde incele',
    sensor: channel => {
      const s = sensors[channel]
      return { tr: s?.name ?? channel, tag: s?.tag ?? channel, digits: s?.digits ?? 1, unit: s?.unit ?? '' }
    },
    scenes: [
      { id: 'field', name: 'Saha ve kuyular', icon: MapIcon, inside: false, pace: [2.4, 14], limits: LIMITS,
        build: (_, repaint, signal) => stage('field', repaint, signal) },
      { id: 'plant', name: 'Santral', icon: Factory, inside: false, pace: [2.4, 14], limits: LIMITS,
        build: (_, repaint, signal) => stage('plant', repaint, signal) },
    ],
    async open(tour) { await tour.choose('plant', 'plant') },
  }
}
