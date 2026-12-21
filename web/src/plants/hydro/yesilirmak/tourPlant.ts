import { Building2, Map as MapIcon } from 'lucide-vue-next'
import type { Object3D } from 'three'
import { type TourSection, tourInspection } from '../../tour/inspection'
import type { TourPlant, TourStage, TourView } from '../../tour/types'
import { reference, type Channel, type Values } from '../model'
import { HALL, groundHeight } from './exterior'
import { DECK, FLOOR } from './hall'
import { hallStage, hallWalker, siteStage, siteWalker, tourTags, tourViews, type SectionMode, type TourScene } from './tour'

/**
 * Yeşilırmak HES in the plant tour: the site (the Atlas/Plants exterior) and the machine hall with the unit at
 * plant proportions. The tour opens on foot on the generator floor.
 */
const SECTIONS: Record<SectionMode, TourSection> = {
  none: ['Kesitsiz', 'Kesit yok'],
  partial: ['Kısmi', 'Kısmi kesit: jeneratör katı ve ünitenin ön dilimi açık'],
  long: ['Boyuna', 'Boyuna kesit: su yolu doğrultusunda düşey düzlem', [-7.5, 7.5, .1]],
  cross: ['Enine', 'Enine kesit: su yoluna dik düşey düzlem', [-7.5, 7.5, .1]],
}
// The section view opens the partial section (as built: the generator floor and the unit's front slice open).
const views = (scene: TourScene): TourView[] => tourViews[scene].map(({ cut, ...v }) => cut ? { ...v, cut: 'partial' } : v)
const AIMED = new Set(['site', 'intake', 'spillway', 'outlet', 'powerhouse', 'switchyard'])

function site(repaint: () => void): TourStage {
  const s = siteStage(repaint)
  /** What one can stand on or bump into: the buildings and equipment layers. */
  const structures = () => {
    const found: Object3D[] = []
    s.scene.traverse(o => { if (o.name === 'buildings' || o.name === 'equipment') found.push(o) })
    return found
  }
  return {
    scene: s.scene, toneMapping: s.toneMapping, views: views('site'), tags: tourTags.site,
    daylight: sun => s.daylight(sun),
    walker() { const w = siteWalker(structures()); return { start: (x, z) => w.start(x, z), move: (feet, dx, dz) => w.move(feet, dx, dz) } },
    showView: id => s.aim((AIMED.has(id) ? id : 'site') as Parameters<typeof s.aim>[0]),
    frame(dt, { flying, reduced, camera, target }) {
      if (flying) { // the keys keep the camera above the ground
        const floor = groundHeight(camera.position.x, camera.position.z) + 4
        if (camera.position.y < floor) { const up = floor - camera.position.y; camera.position.y += up; target.y += up }
      }
      if (!reduced) s.time.value += dt
    },
    dispose: () => s.dispose(),
  }
}

function hall(renderer: Parameters<typeof hallStage>[0], repaint: () => void): TourStage {
  const h = hallStage(renderer, repaint)
  const inspection = tourInspection(h, {
    sections: SECTIONS, rangeLabel: 'Kesit düzleminin ünite eksenine uzaklığı', xrayHint: 'Beton ve gövdeler saydam; çark ve mil dolu kalır',
    setSection: (mode, at) => h.setSection(mode as SectionMode, at),
  })
  return {
    scene: h.scene, toneMapping: h.toneMapping, views: views('hall'), tags: tourTags.hall, inspection,
    daylight: sun => h.daylight(sun),
    walker: () => hallWalker(h.colliders),
    frame(dt, { values, walking, camera }) {
      const v = values as Partial<Values>
      if (!walking) { // stay inside the hall
        const p = camera.position, floor = h.deep() ? -9 : FLOOR + .3
        p.set(Math.min(HALL.x1 - .4, Math.max(HALL.x0 + .4, p.x)), Math.min(DECK + 21, Math.max(floor, p.y)), Math.min(HALL.z1 - .4, Math.max(HALL.z0 + .4, p.z)))
      }
      h.screens(v as Values)
      h.update(dt, v.guide_vane_position == null ? null : v.guide_vane_position / 100, v.turbine_flow ?? null, (v.active_power ?? 0) > .5, camera.position)
    },
    dispose: () => h.dispose(),
  }
}

export const yesilirmakTour: TourPlant = {
  name: 'Yeşilırmak HES',
  point: [36.853, 40.697], // Atlas's fleet pin
  inspectLabel: 'Ünite ikizinde incele',
  sensor: channel => reference.sensors[channel as Channel],
  scenes: [
    { id: 'site', name: 'Saha', icon: MapIcon, inside: false, pace: [2.4, 14], build: (_, repaint) => site(repaint),
      limits: { near: 1, far: 7000, minDistance: 25, maxDistance: 2400, maxPolar: .47, maxTargetRadius: 600, cursor: tourViews.site[0].target } },
    { id: 'hall', name: 'Makine salonu', icon: Building2, inside: true, pace: [1.5, 4.5], build: hall,
      limits: { near: .1, far: 400, minDistance: 1.5, maxDistance: 45, maxPolar: .62, maxTargetRadius: 30, cursor: [124, 8, 57] } },
  ],
  async open(tour) { await tour.choose('hall', 'floor'); tour.enterWalk() },
}
