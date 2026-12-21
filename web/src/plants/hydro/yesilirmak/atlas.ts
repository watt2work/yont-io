import type { ModelledSite } from '../../../atlas/modelledSites'

/** Yeşilırmak HES in Atlas: the dam, spillway and powerhouse on the measured valley (exterior.ts). */
export const yesilirmakAtlas: ModelledSite = {
  technology: 'hydro', span: 2400, label: 'HES inceleme görünümü', ease: 620,
  preview: { span: 555, pitch: 59, bearing: 130, at: [-111, -25, 40] },
  views: [{ id: 'site', name: 'Tesis bütünü' }, { id: 'spillway', name: 'Dolusavak ve mansap' }, { id: 'powerhouse', name: 'Santral binası' }],
  model: () => import('./exterior').then(({ yesilirmakExterior, yesilirmakViews }) => ({
    exterior: options => yesilirmakExterior(options),
    shot: view => (view === 'spillway' || view === 'powerhouse' ? { ...yesilirmakViews[view], pitch: 57 } : { ...yesilirmakViews.site, pitch: 58 }),
  })),
}
