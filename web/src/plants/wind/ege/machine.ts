import { Vector3 } from 'three'
import type { MachineContent } from '../../twin/machine'
import { reference, type Signal } from '../simulation'
import type { NacelleStage } from './nacelleView'
import { windLinks } from './auxiliaries'
import { AREAS } from './scope'
import { nacelleStage } from './tour'

/** The RES nacelle section's content for the shared machine view: the plant's nacelle, cut lengthwise beside the drivetrain. */
export const egeNacelle: MachineContent<NacelleStage> = {
  load: async (renderer, repaint, signal) => {
    const stage = await nacelleStage(renderer, repaint, signal, true)
    stage.daylight({ east: 0, north: 0, up: 1 })
    return stage
  },
  areas: AREAS, whole: 'Naselin tamamı', openTitle: 'Nasel boyuna kesilmiş: aktarma hattı görünür', closedTitle: 'Nasel bütün: sahadaki gibi',
  partial: 'Gövdeler açık: dişliler, rotor ve stator yerinde, bütün',
  label: 'Etkileşimli 3B nasel kesiti', loading: 'Nasel yükleniyor…',
  across: new Vector3(0, 0, 1), offset: .95, side: new Vector3(.3, .5, 1.3), fill: { whole: 1.1, area: 1.25 },
  sensor: id => reference.sensors[id as Signal],
  // The auxiliaries stand in the nacelle: their focus is the whole nacelle with their links.
  aux: {
    name: 'Nasel ve yardımcı sistemler', note: 'İşlevsel bağlantılar: hangi sistemin neyi beslediği, gerçek boru ve kablo güzergahı değil.',
    links: windLinks, side: new Vector3(.3, .9, 1.3), fill: 1.1, size: .55,
  },
}
