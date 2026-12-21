import { NoToneMapping, type ToneMapping } from 'three'
import type { SiteContent, SiteStage, XYZ } from '../../twin/site'
import { yesilirmakShots, type YesilirmakShot } from './exterior'
import { exteriorStage } from './stage'

const NAMES: Record<YesilirmakShot, string> = { site: 'Tesis bütünü', intake: 'Su alma yapısı', spillway: 'Dolusavak', outlet: 'Dolusavak çıkışı',
  powerhouse: 'Santral binası', switchyard: 'Şalt sahası', transformer: 'Ana trafo' }

/**
 * The Yeşilırmak exterior (dam, spillway, powerhouse, switchyard on the measured valley, with Atlas's ground,
 * trees and water) as content for the shared site view (twin/SiteView.vue): its shots as viewpoints, the water
 * running, the sun's shadow box following the inspected place.
 */
export const yesilirmakSite: SiteContent = {
  async load(_renderer, repaint) {
    const world = exteriorStage(repaint)
    const stage: SiteStage = {
      scene: world.scene, toneMapping: NoToneMapping as ToneMapping, exposure: 1,
      shot(id) {
        if (!(id in yesilirmakShots)) return undefined
        const s = world.aim(id as YesilirmakShot)
        repaint()
        return { camera: s.camera as XYZ, target: s.target as XYZ }
      },
      update(dt, _values, motion) { if (motion) world.time.value += dt },
      dispose: world.dispose,
    }
    return stage
  },
  shots: Object.entries(NAMES).map(([id, name]) => ({ id, name })),
  label: 'Etkileşimli 3B dış görünüm', select: 'Dış görünüm odağı', loading: 'Sahne yükleniyor…', hint: 'Sağ tık sürükle: döndür · sol: kaydır · tekerlek: yakınlaş',
  limits: () => ({ minDistance: 25, maxDistance: 2400, maxPolar: Math.PI * .47, cursor: yesilirmakShots.site.target as XYZ, radius: 600, pan: 'ground' }),
  camera: { fov: 38, near: 1, far: 7000 }, background: '#b9d0dc', shadows: true,
}
