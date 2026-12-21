import { stepFlow } from '../../twin/links'
import type { MachineLink } from '../../twin/machine'
import type { TwinValues } from '../../twin/view'
import type { AssemblyId } from '../assemblies'
import { reference, type Signal } from '../simulation'

/** The nacelle's auxiliary systems shown as components ("Yardımcı sistemler", under the assemblies), in their order. */
export type WindAuxId = 'hydraulic' | 'cooling' | 'converter' | 'controller' | 'transformer' | 'conditioning'
type Aux = {
  name: string; english: string; description: string; translation: string
  /** Its part groups in the nacelle GLB (path[0] · path[1], plants/res/nacelle.py). */
  groups: string[]
  channels: Signal[]
  /** The assemblies it serves: its card links to them, their panels link back. */
  serves: AssemblyId[]
  /** Where the components view and its card picture look from (its front, off the nacelle wall it stands on). */
  side: [number, number, number]
  /** Its area of the nacelle cutaway (./scope.ts AREAS), where "Kesitte yerinde gör" opens it in place. */
  area: 'systems' | 'electrical'
}

const FRONT: [number, number, number] = [.95, .55, 1.15], BACK: [number, number, number] = [.95, .55, -1.15]
export const windAuxiliaries: Record<WindAuxId, Aux> = {
  hydraulic: {
    name: 'Hidrolik güç ünitesi', english: 'Hydraulic power unit',
    description: 'Kanat açısı silindirlerine ve mekanik frene basınçlı yağ verir: kanatları rüzgâra göre çevirir, gerektiğinde rotoru durdurur.',
    translation: 'Supplies pressurized oil to the pitch cylinders and the mechanical brake: it turns the blades to the wind and stops the rotor when needed.',
    groups: ['Hidrolik ve soğutma · Hidrolik güç ünitesi'], channels: ['blade_pitch'], serves: ['rotor', 'generator'], side: BACK, area: 'systems',
  },
  cooling: {
    name: 'Su soğutma sistemi', english: 'Water cooling system',
    description: 'Dişli kutusu yağını, hidrolik yağı ve konvertörü soğutan su devresi; ısıyı çatıdaki serbest rüzgâr soğutucusuna taşır.',
    translation: 'The water circuit that cools the gearbox oil, the hydraulic oil and the converter; it carries the heat to the free-wind cooler on the roof.',
    groups: ['Hidrolik ve soğutma · Su soğutma sistemi'], channels: ['gearbox_oil_temperature'], serves: ['gearbox'], side: [.95, .8, -1.15], area: 'systems',
  },
  converter: {
    name: 'Konvertör (VCS)', english: 'Converter (VCS)',
    description: 'Jeneratörün rotor devresini besleyen frekans çevirici: rotor akımını ayarlayarak türbinin değişken devirde şebekeye bağlı çalışmasını sağlar.',
    translation: 'The frequency converter feeding the generator’s rotor circuit: by setting the rotor current it keeps the turbine on the grid at variable speed.',
    groups: ['Elektrik · Konvertör (VCS)'], channels: ['active_power'], serves: ['generator'], side: FRONT, area: 'electrical',
  },
  controller: {
    name: 'Üst kontrolör', english: 'Top controller',
    description: 'Türbinin kontrol sistemi: rüzgâr ölçümüne göre kanat açısını ve naselin yönünü ayarlar, servis ekranında anlık değerleri gösterir.',
    translation: 'The turbine’s control system: it sets blade pitch and nacelle heading from the wind measurements and shows live values on the service display.',
    groups: ['Elektrik · Üst kontrolör', 'Elektrik · Servis ekranı', 'Elektrik · Durum lambası'], channels: [], serves: ['rotor', 'yaw'], side: BACK, area: 'electrical',
  },
  transformer: {
    name: 'Yükseltici trafo', english: 'Step-up transformer',
    description: 'Jeneratör ve konvertör çıkışını (690/480 V) orta gerilime çıkaran kuru tip trafo; kilitli odasında, fanla soğutulur.',
    translation: 'The dry-type transformer that steps the generator and converter output (690/480 V) up to medium voltage; fan-cooled, in its locked room.',
    groups: ['Elektrik · Trafo'], channels: ['active_power'], serves: [], side: [-1.3, .6, .9], area: 'electrical', // from behind: its room's wall stands in front
  },
  conditioning: {
    name: 'Nasel havalandırma ve ısıtıcılar', english: 'Nacelle ventilation and heaters',
    description: 'Fan sıcak havayı dışarı atar; ısıtıcılar naseli dış havadan sıcak tutarak yoğuşmayı önler.',
    translation: 'A fan exhausts warm air; heaters keep the nacelle warmer than outside to prevent condensation.',
    groups: ['Hidrolik ve soğutma · Nasel havalandırma ve ısıtıcılar'], channels: [], serves: [], side: FRONT, area: 'systems',
  },
}
export const windAuxIds = Object.keys(windAuxiliaries) as WindAuxId[]
export const isWindAux = (id: string | null | undefined): id is WindAuxId => !!id && Object.hasOwn(windAuxiliaries, id)
/** The auxiliaries that serve an assembly. */
export const windFeeders = (assembly: string) => windAuxIds.filter(id => windAuxiliaries[id].serves.includes(assembly as AssemblyId))
/** The auxiliary a nacelle part group belongs to. */
export const windAuxOf = (group: string | undefined) => windAuxIds.find(id => !!group && windAuxiliaries[id].groups.includes(group))

/** A nacelle part of the cutaway (the nacelle scene is built for wtg-1). */
const part = (id: string) => `wtg-1-${id}`
const turning = (v: TwinValues) => ((v.rotor_speed ?? 0) > .5 ? 1 : 0)
const load = (v: TwinValues) => Math.min(1, Math.max(0, (v.active_power ?? 0) / reference.ratedMW))
/** The pitch system's oil moves while the blades turn on their bearings. */
const pitching = stepFlow('blade_pitch', 3)
/**
 * What each auxiliary feeds in the nacelle, by medium (the cutaway's "Nasel ve yardımcı sistemler" focus), in
 * line with `serves`: functional, not the routes of the pipes and cables in the nacelle.
 */
export const windLinks: MachineLink[] = [
  { from: part('systems/hydraulic-unit'), to: part('hub/pitch-manifold'), medium: 'oil', flow: pitching },
  // The brake takes oil when the rotor is held.
  { from: part('systems/hydraulic-unit'), to: part('drivetrain/brake-caliper'), medium: 'oil', flow: v => (turning(v) ? 0 : .5) },
  { from: part('systems/water-cooling'), to: part('drivetrain/gearbox-oil'), medium: 'water', flow: turning, heat: v => ((v.gearbox_oil_temperature ?? 40) - 60) / 20 },
  { from: part('systems/water-cooling'), to: part('electrical/converter'), medium: 'water', flow: turning },
  { from: part('systems/water-cooling'), to: part('systems/hydraulic-unit'), medium: 'water', flow: turning },
  { from: part('electrical/converter'), to: part('drivetrain/slip-rings'), medium: 'power', flow: load },
  { from: part('electrical/converter'), to: part('electrical/transformer-lv'), medium: 'power', flow: load },
  { from: part('drivetrain/stator'), to: part('electrical/transformer-lv'), medium: 'power', flow: load },
  { from: part('electrical/top-controller'), to: part('systems/hydraulic-unit'), medium: 'signal', flow: pitching },
  { from: part('electrical/top-controller'), to: part('yaw/yaw-drive-1'), medium: 'signal', flow: v => Math.min(1, Math.abs(v.yaw_error ?? 0) / 8) },
  { from: part('electrical/top-controller'), to: part('electrical/converter'), medium: 'signal', flow: v => .3 * turning(v) },
]
