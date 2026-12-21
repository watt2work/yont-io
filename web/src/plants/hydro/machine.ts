import { Vector3 } from 'three'
import type { MachineContent } from '../twin/machine'
import type { PartsContent } from '../twin/parts'
import { reference, type Channel } from './model'
import { machineParts, parts, type MachinePart } from './parts'
import { auxiliaries, auxLinks, isAux } from './auxiliaries'
import { auxSide } from './stationAux'
import { type UnitStageOptions, unitStage } from './unitStage'

const sensor = (id: string) => { const s = reference.sensors[id as Channel]; return s && { tag: '', tr: s.tr, digits: s.digits, unit: s.unit } }

/** The HES turbine section's content for the shared machine view: the plant unit (opened as built to start with), its machine parts as focuses. */
export function hydroMachine(options: UnitStageOptions): MachineContent {
  return {
    load: (renderer, repaint, signal) => unitStage(renderer, repaint, signal, { ...options, aux: true }),
    areas: machineParts.map(id => ({ id, name: parts[id].name, test: group => group === parts[id].name })),
    whole: 'Ünitenin tamamı', openTitle: 'Düşey düzlemle kesilmiş: düzlem kaydırılır', closedTitle: 'Ünite bütün: santraldeki gibi',
    partial: 'Ünitenin ön dilimi açık: vana, çark ve mil bütün',
    label: 'Etkileşimli Francis türbini', loading: 'Ünite yükleniyor…',
    across: new Vector3(0, 0, 1), offset: 0, side: new Vector3(8.5, 3.75, 19), fill: { whole: 1, area: 1.3 },
    sensor, camera: { fov: 35, near: .1, far: 140 }, transparent: true, shadows: false,
    aux: {
      name: 'Ünite ve yardımcı sistemler', note: 'İşlevsel bağlantılar: hangi sistemin neyi beslediği, gerçek boru ve kablo güzergahı değil.',
      parts: p => p.id.startsWith('aux:'), links: auxLinks, floor: 'aux:floor', side: new Vector3(-6, 15, -14), fill: 1.15,
    },
  }
}

/** The HES components view's content for the shared components view: each machine part of the plant unit and each station auxiliary (hydro/auxiliaries.ts). */
export function hydroParts(options: UnitStageOptions): PartsContent {
  return {
    load: (renderer, repaint, signal) => unitStage(renderer, repaint, signal, { ...options, aux: true }),
    scope: id => { const name = isAux(id) ? auxiliaries[id].name : parts[id as MachinePart]?.name; return group => group === name },
    frameOf: id => isAux(id) ? { side: auxSide(id) } : undefined,
    sensor, label: 'Etkileşimli Francis türbini', loading: 'Ünite yükleniyor…',
    side: new Vector3(8.5, 3.75, 19), camera: { fov: 35, near: .1, far: 140 }, transparent: true, shadows: false,
    background: 'radial-gradient(ellipse at 50% 46%,#294755,#102632 68%,#0a1c28)',
  }
}
