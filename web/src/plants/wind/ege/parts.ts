import { Vector3 } from 'three'
import type { PartsContent } from '../../twin/parts'
import type { AssemblyId } from '../assemblies'
import { reference, type Signal } from '../simulation'
import { loadNacelle } from './nacelleView'
import { ASSEMBLY } from './scope'
import { isWindAux, windAuxiliaries } from './auxiliaries'

/** The RES components view's content for the shared components view (twin/PartsView.vue): each assembly of the plant's own nacelle and each auxiliary system (./auxiliaries.ts). */
export const egeParts: PartsContent = {
  load: loadNacelle as PartsContent['load'],
  scope: id => isWindAux(id) ? group => windAuxiliaries[id].groups.includes(group) : ASSEMBLY[id as AssemblyId] ?? (() => false),
  frameOf: id => isWindAux(id) ? { side: new Vector3(...windAuxiliaries[id].side), fill: 1.75 } : undefined, // tall cabinets: further off than the assemblies
  sensor: id => { const s = reference.sensors[id as Signal]; return s && { tag: s.tag, tr: s.tr, digits: s.digits, unit: s.unit } },
  label: 'Etkileşimli 3B bileşen görünümü', loading: 'Nasel yükleniyor…',
  side: new Vector3(.95, .55, 1.15), background: '#1d2a36',
}
