import type { ModelledSite } from '../../atlas/modelledSites'

/** Gediz JES in Atlas: the well field, the plant and its switchyard on the measured terrain (exterior.ts). */
export const gedizAtlas: ModelledSite = {
  technology: 'geothermal', span: 3600, label: 'JES inceleme görünümü', ease: 620,
  preview: { span: 220, pitch: 58, bearing: -24, at: [-8, -5, 7] },
  views: [{ id: 'site', name: 'Tesis bütünü' }, { id: 'plant', name: 'Santral' }, { id: 'substation', name: 'Şalt sahası' }],
  model: () => import('./exterior').then(({ gedizJesExterior, gedizJesShot }) => ({
    exterior: options => gedizJesExterior({ repaint: options.repaint }),
    shot: view => gedizJesShot(view),
  })),
}
