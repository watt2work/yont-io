import { ArrowDownToLine, ArrowUpToLine, DoorClosed, DoorOpen, Map as MapIcon, PanelsTopLeft, Wind } from 'lucide-vue-next'
import { type TourSection, tourInspection } from '../../tour/inspection'
import type { TourPlant, TourStage, TourTag, Walker } from '../../tour/types'
import { reference, type Signal } from '../simulation'
import { type BaseStage, baseStage, baseTags, baseWalker } from './base'
import { EGE_POINT, NACELLE_ENTRY, NACELLE_VIEW, nacelleStage, nacelleWalker, sceneTags, sceneViews, siteStage, siteWalker, towerDoor, type SectionMode, type TourTag as EgeTag } from './tour'

/**
 * Ege RES in the plant tour: the ridge, one turbine's tower foot and its walk-in nacelle. The tour opens on foot
 * before the unit's tower door; the door (F, or its tag) leads into the tower foot (switchgear, ground controller,
 * lift and ladder), the lift there rides up into the nacelle 78 m above, and the ladder head brings one back down.
 */
const SECTIONS: Record<SectionMode, TourSection> = {
  none: ['Kesitsiz', 'Kesit yok'],
  long: ['Boyuna', 'Boyuna kesit: nasel ekseni boyunca düşey düzlem', [-2, 2, .05]],
  cross: ['Enine', 'Enine kesit: nasel eksenine dik düşey düzlem', [-7.5, 4, .05]],
}
const tags = (list: EgeTag[]): TourTag[] => list.map(({ ride, ...tag }) => ride ? { ...tag, way: ride } : tag)
type Live = Partial<Record<Signal, number | null>>
const TOWER = '78 m · kule tepesinden merdivenle nasel'
const FOOT = 'Kule dibi · OG hücresi, zemin kontrol panosu, asansör'

export function egeTour(unit: number): TourPlant {
  let door: ReturnType<typeof towerDoor>, foot: BaseStage | undefined
  async function site(repaint: () => void, signal: AbortSignal): Promise<TourStage> {
    const s = await siteStage(repaint, signal, unit)
    door = towerDoor(s.model, unit)
    let walk: Walker | undefined
    return {
      scene: s.scene, toneMapping: s.toneMapping, exposure: s.exposure,
      views: sceneViews(s.model, 'site', unit),
      tags: tags(sceneTags(s.model, 'site', unit)).map(tag => tag.way === 'up' ? { ...tag, way: 'in', info: 'Kule kapısı. İçeride OG hücresi, zemin kontrol panosu, servis asansörü ve merdiven var.' } : tag),
      daylight: sun => s.daylight(sun),
      walker: () => (walk ??= siteWalker(s)),
      frame(dt, { values, motion, walking, camera, target }) {
        const floor = s.groundHeight(camera.position.x, camera.position.z) + 3
        if (!walking && camera.position.y < floor) { const up = floor - camera.position.y; camera.position.y += up; target.y += up }
        s.update(dt, values as Live, motion, target)
      },
      dispose: () => s.dispose(),
    }
  }
  async function nacelle(renderer: Parameters<typeof nacelleStage>[0], repaint: () => void, signal: AbortSignal): Promise<TourStage> {
    const n = await nacelleStage(renderer, repaint, signal)
    const inspection = tourInspection(n, {
      sections: SECTIONS, rangeLabel: 'Kesit düzleminin konumu', xrayHint: 'Kapak ve gövdeler saydam; dişliler ve mil dolu kalır',
      setSection: (mode, at) => n.setMode(mode as SectionMode, at),
    })
    return {
      scene: n.scene, toneMapping: n.toneMapping, exposure: n.exposure, inspection,
      views: sceneViews(n.model, 'nacelle', unit),
      tags: tags(sceneTags(n.model, 'nacelle', unit)).map(tag => tag.way === 'down' ? { ...tag, info: 'Kule merdiveninin naseldeki başı (temsili konum). Asansörle kule dibine inilir.' } : tag),
      daylight: sun => n.daylight(sun),
      walker: () => nacelleWalker(),
      frame(dt, { values, motion, walking, camera }) {
        if (!walking && !n.deep()) { // stay inside the cover
          const [x0, y0, z0, x1, y1, z1] = n.box, p = camera.position
          p.set(Math.min(x1, Math.max(x0, p.x)), Math.min(y1, Math.max(y0, p.y)), Math.min(z1, Math.max(z0, p.z)))
        }
        n.update(dt, values as Live, motion, camera.position)
      },
      dispose: () => n.dispose(),
    }
  }
  async function base(renderer: Parameters<typeof baseStage>[0], repaint: () => void, signal: AbortSignal): Promise<TourStage> {
    const b = await baseStage(renderer, repaint, signal)
    foot = b
    const inspection = tourInspection(b, {
      sections: { none: ['Kesitsiz', 'Kesit yok'] }, rangeLabel: 'Kesit düzleminin konumu', xrayHint: 'Kule duvarı saydam',
      setSection: () => {},
    })
    return {
      scene: b.scene, toneMapping: b.toneMapping, exposure: b.exposure, inspection,
      views: sceneViews(b.model, 'nacelle', unit), tags: baseTags(b),
      daylight: sun => b.daylight(sun),
      walker: () => baseWalker(b),
      frame(dt, { values, motion, walking, camera }) {
        if (!walking && !b.deep()) { // stay inside the tower
          const [x0, y0, z0, x1, y1, z1] = b.box, p = camera.position
          p.set(Math.min(x1, Math.max(x0, p.x)), Math.min(y1, Math.max(y0, p.y)), Math.min(z1, Math.max(z0, p.z)))
        }
        b.update(dt, values as Live, motion, camera.position)
      },
      dispose: () => { if (foot === b) foot = undefined; b.dispose() },
    }
  }
  return {
    name: 'Ege RES', subtitle: `WTG-${unit}`, point: EGE_POINT, logarithmicDepth: true,
    inspectLabel: 'Türbin ikizinde incele',
    sensor: channel => reference.sensors[channel as Signal],
    scenes: [
      { id: 'site', name: 'RES sahası', icon: MapIcon, inside: false, pace: [2.4, 14], build: (_, repaint, signal) => site(repaint, signal),
        limits: { near: .5, far: 200000, minDistance: 20, maxDistance: 9000, maxPolar: .495 } },
      { id: 'base', name: 'Kule dibi', icon: PanelsTopLeft, inside: true, pace: [1.0, 2.4], loading: 'Kule dibi yükleniyor…', build: base,
        limits: { near: .03, far: 120, minDistance: .3, maxDistance: 8, maxPolar: .97 } },
      { id: 'nacelle', name: 'Nasel içi', icon: Wind, inside: true, pace: [1.1, 2.8], loading: 'Nasel yükleniyor…', build: nacelle,
        entry: NACELLE_VIEW, // from the bar: the drivetrain ahead (the ladder head faces a cabinet at arm's length)
        limits: { near: .03, far: 400, minDistance: .4, maxDistance: 30, maxPolar: .9 } },
    ],
    ways: [
      { id: 'in', from: 'site', to: 'base', view: 'overview', icon: DoorOpen, seconds: .8,
        prompt: 'Kuleye gir', ride: 'Kule kapısı açılıyor', note: FOOT,
        start: () => door?.spot, arrive: () => foot?.door },
      { id: 'out', from: 'base', to: 'site', view: 'base', icon: DoorClosed, seconds: .8,
        prompt: 'Dışarı çık', ride: 'Kule kapısından çıkılıyor', note: FOOT,
        start: () => foot?.door.spot,
        arrive: () => door && { spot: door.spot, yaw: Math.atan2(-door.out.x, -door.out.z) } }, // out of the door, facing away from it
      { id: 'up', from: 'base', to: 'nacelle', view: 'overview', icon: ArrowUpToLine, seconds: 1.7,
        prompt: 'Asansörle nasele çık', ride: 'Kule asansörü · nasele çıkılıyor', note: TOWER,
        start: () => foot?.lift.spot, arrive: () => ({ spot: NACELLE_ENTRY.spot, yaw: NACELLE_ENTRY.yaw }) },
      { id: 'down', from: 'nacelle', to: 'base', view: 'lift', icon: ArrowDownToLine, seconds: 1.7,
        prompt: 'Kuleden aşağı in', ride: 'Kule asansörü · kule dibine iniliyor', note: TOWER,
        start: () => NACELLE_ENTRY.spot, arrive: () => foot?.lift },
    ],
    /** The opening walk: a few metres out on the pad, facing the unit's door and its stair. */
    async open(tour) {
      await tour.choose('site', 'base')
      if (door) tour.walkFrom(door.spot.clone().addScaledVector(door.out, 7), Math.atan2(door.out.x, door.out.z))
    },
  }
}
