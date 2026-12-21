import type { ModelledSite } from '../../../atlas/modelledSites'

/** Ege RES in Atlas: the ridge with its turbines and substation on the measured terrain (exterior.ts). */
export const egeAtlas: ModelledSite = {
  technology: 'wind', span: 5200, label: 'RES inceleme görünümü', ease: 900, unitViews: ['turbine'],
  // WTG-8, looking along the ridge. The target sits 66 m above its pad.
  preview: { span: 250, pitch: 63, bearing: 0, at: [-433, -180, 690] },
  views: [{ id: 'site', name: 'Tesis bütünü' }, { id: 'turbine', name: 'Seçili türbin' }, { id: 'substation', name: 'Trafo merkezi' }],
  model: () => import('./exterior').then(({ egeResExterior, egeResShot }) => ({
    exterior: options => egeResExterior({ repaint: options.repaint }),
    shot: egeResShot,
  })),
}
