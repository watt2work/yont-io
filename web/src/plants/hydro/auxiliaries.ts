import { stepFlow } from '../twin/links'
import type { MachineLink } from '../twin/machine'
import type { TwinValues } from '../twin/view'
import type { Channel } from './model'
import type { MachinePart } from './parts'

/** The station auxiliaries shown as components ("Yardımcı sistemler", under the machine parts), in their order. */
export type AuxId = 'governor-hpu' | 'governor-cabinet' | 'excitation' | 'cooling' | 'bearing-oil' | 'compressed-air' | 'boards'
type Aux = {
  name: string; english: string; description: string; translation: string
  /** Its machine-hall equipment (yesilirmak/hallEquipment.ts items). */
  items: string[]
  /** Moves an item beside the others of its component (hall metres): the two board rows stand apart in the hall. */
  shift?: Record<string, [number, number, number]>
  channels: Channel[]
  /** The machine parts it serves: its card links to them, their panels link back. */
  serves: MachinePart[]
  /** The hall wall it stands against: the components view looks at its front. */
  wall: 'upstream' | 'river'
  /** Its tag in the machine-hall tour ("Salonda yerinde gör"). */
  tag: string
}

export const auxiliaries: Record<AuxId, Aux> = {
  'governor-hpu': {
    name: 'Regülatör basınç ünitesi', english: 'Governor pressure unit',
    description: 'Ayar halkası servomotorlarına basınçlı yağ verir. Regülatör panosunun komutuyla ayar kanatlarını açar ve kapar; akümülatörler, pompalar dursa da kanatları kapatacak yağı saklar.',
    translation: 'Supplies pressurized oil to the operating-ring servomotors. On the governor cabinet’s command it opens and closes the guide vanes; its accumulators hold enough oil to close the vanes even if the pumps stop.',
    items: ['governor-hpu'], channels: ['guide_vane_position'], serves: ['distributor'], wall: 'upstream', tag: 'governor',
  },
  'governor-cabinet': {
    name: 'Regülatör panosu', english: 'Governor cabinet',
    description: 'Hız ve güç regülatörü. Ünite hızını ve güç ayarını izler, ayar kanadı açıklığı komutunu basınç ünitesinin valf bloğuna verir.',
    translation: 'The speed and power governor. It follows unit speed and the power setpoint and sends the guide-vane opening command to the pressure unit’s valve block.',
    items: ['governor-cabinet'], channels: ['guide_vane_position'], serves: ['distributor'], wall: 'upstream', tag: 'governor-cabinet',
  },
  excitation: {
    name: 'Uyartım sistemi', english: 'Excitation system',
    description: 'Uyartım trafosu ve tristör köprüleri rotor sargısına doğru akım verir. Bu akım ayarlanarak jeneratör gerilimi ve reaktif güç tutulur.',
    translation: 'The excitation transformer and thyristor bridges feed direct current to the rotor winding. Adjusting it holds the generator voltage and reactive power.',
    items: ['excitation'], channels: [], serves: ['generator'], wall: 'upstream', tag: 'excitation',
  },
  cooling: {
    name: 'Soğutma suyu sistemi', english: 'Cooling water system',
    description: 'Kuyruk suyundan alınan su süzülür ve eşanjörde kapalı devreyi soğutur. Kapalı devre, kolektörler üzerinden jeneratör hava soğutucularına ve yatak yağı soğutucusuna gider.',
    translation: 'Water taken from the tailrace is strained and cools a closed circuit in the heat exchanger. The closed circuit runs through the headers to the generator air coolers and the bearing-oil cooler.',
    items: ['cooling-water', 'cooling-headers'], channels: [], serves: ['bearing', 'generator'], wall: 'river', tag: 'cooling',
  },
  'bearing-oil': {
    name: 'Yatak yağlama ünitesi', english: 'Bearing lubrication unit',
    description: 'Yatak pabuçlarına basınçlı, süzülmüş ve soğutulmuş yağ verir. Yağın akışı ve soğutulması yatak sıcaklığını belirler.',
    translation: 'Supplies pressurized, filtered and cooled oil to the bearing pads. The oil’s flow and cooling set the bearing temperature.',
    items: ['bearing-oil'], channels: ['bearing_temperature'], serves: ['bearing'], wall: 'river', tag: 'oil',
  },
  'compressed-air': {
    name: 'Basınçlı hava istasyonu', english: 'Compressed-air station',
    description: 'Jeneratör frenleri, mil sızdırmazlığı ve bakım işleri için kuru basınçlı hava üretir ve tanklarda saklar.',
    translation: 'Produces dry compressed air for the generator brakes, the shaft seal and maintenance work, and stores it in receivers.',
    items: ['compressed-air'], channels: [], serves: ['generator', 'distributor'], wall: 'river', tag: 'air',
  },
  boards: {
    name: 'Kumanda ve iç ihtiyaç panoları', english: 'Control and station service boards',
    description: 'Ünite kumanda, koruma, senkronizasyon ve gerilim regülatörü panoları ile iç ihtiyaç panoları: ölçü ve sayaç, yardımcıların motor kontrol merkezi, akü şarjı ve DA dağıtımı.',
    translation: 'The unit control, protection, synchronizing and voltage-regulator boards, and the station service boards: metering, the auxiliaries’ motor control centre, battery charging and DC distribution.',
    items: ['unit-boards', 'station-boards'], shift: { 'station-boards': [10.45, 0, 0] }, channels: [], serves: ['generator'], wall: 'upstream', tag: 'boards',
  },
}
export const auxIds = Object.keys(auxiliaries) as AuxId[]
export const isAux = (id: string | null | undefined): id is AuxId => !!id && Object.hasOwn(auxiliaries, id)
/** The auxiliaries that serve a machine part. */
export const feeders = (part: string) => auxIds.filter(id => auxiliaries[id].serves.includes(part as MachinePart))
/** The auxiliary a station item ('aux:<item>', a part of the components view) belongs to. */
export const auxOfItem = (part: string | null | undefined) => auxIds.find(id => !!part && auxiliaries[id].items.some(i => `aux:${i}` === part))

const running = (v: TwinValues) => ((v.turbine_flow ?? 0) > 1 ? 1 : 0)
/** The governor's oil moves while the guide vanes move. */
const governor = stepFlow('guide_vane_position', 4)
/**
 * What each auxiliary feeds in the unit, by medium (the turbine section's "Ünite ve yardımcı sistemler" focus):
 * station items (`aux:<item>`) to unit components (hydro/components.ts), in line with `serves`. Functional, not
 * the routes under the floor, which are not known.
 */
export const auxLinks: MachineLink[] = [
  { from: 'aux:governor-cabinet', to: 'aux:governor-hpu', medium: 'signal', flow: governor },
  { from: 'aux:governor-hpu', to: 'guide-vane-servomotors', medium: 'oil', flow: governor },
  { from: 'aux:excitation', to: 'slip-rings', medium: 'power', flow: v => Math.min(1, (v.active_power ?? 0) / 60) },
  { from: 'aux:cooling-headers', to: 'air-coolers', medium: 'water', flow: running },
  { from: 'aux:cooling-headers', to: 'oil-bath', medium: 'water', flow: running },
  { from: 'aux:bearing-oil', to: 'thrust-bearing', medium: 'oil', flow: running, heat: v => ((v.bearing_temperature ?? 40) - 50) / 20 },
  { from: 'aux:bearing-oil', to: 'turbine-guide-bearing', medium: 'oil', flow: running, heat: v => ((v.bearing_temperature ?? 40) - 50) / 20 },
  // The brakes take air when the unit stops; the shaft's maintenance seal only in maintenance.
  { from: 'aux:compressed-air', to: 'rotor-rim', medium: 'air', flow: v => (running(v) ? 0 : .5) },
  { from: 'aux:compressed-air', to: 'shaft-seal', medium: 'air', flow: () => 0 },
  { from: 'aux:unit-boards', to: 'terminal-box', medium: 'signal', flow: v => .3 * running(v) },
]
