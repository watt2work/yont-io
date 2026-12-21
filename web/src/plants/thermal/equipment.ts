import type { Signal } from './model'
import gas from './media/equipment-gas.webp'
import hrsg from './media/equipment-hrsg.webp'
import steam from './media/equipment-steam.webp'
import cooling from './media/equipment-cooling.webp'

export type EquipmentId = 'gas' | 'hrsg' | 'steam' | 'cooling'
type Equipment = {
  name: string
  image: string
  path: string[]
  description: string
  primary: [Signal, Signal, Signal]
  points: Partial<Record<Signal, [number, number]>>
}

// Positions are percentages of the uncropped equipment plate.
export const equipment: Record<EquipmentId, Equipment> = {
  gas: {
    name: 'Gaz türbini', image: gas, path: ['Emiş filtresi','Kompresör','Yanma odası','Türbin'],
    description: 'Filtrelenmiş hava kompresörde sıkışır. Yanma odasından çıkan gaz türbini döndürür ve ısısını atık ısı kazanına taşır.',
    primary: ['inlet_filter_dp','compressor_discharge_pressure','gt_exhaust_temperature'],
    points: {
      intake_air_temperature: [7,37], inlet_filter_dp: [12,45], compressor_discharge_pressure: [47,52],
      compressor_discharge_temperature: [50,49], fuel_gas_flow: [59,39],
      gt_gross_power: [71,52], gt_exhaust_temperature: [91,53],
    },
  },
  hrsg: {
    name: 'Atık ısı kazanı', image: hrsg, path: ['Ekonomizer','Buharlaştırıcı','Buhar tamburu','Kızdırıcı'],
    description: 'Besi suyu ekonomizerde ısınır. Tamburda ayrılan buhar kızdırıcıdan türbine gider. Egzoz gazı boru demetlerinin dışından bacaya ilerler.',
    primary: ['main_steam_temperature','drum_pressure','feedwater_inlet_temperature'],
    points: {
      main_steam_temperature: [38,16], main_steam_pressure: [27,14], drum_pressure: [52,19],
      feedwater_inlet_temperature: [81,72], feedwater_flow: [82,81], stack_temperature: [90,13],
    },
  },
  steam: {
    name: 'Buhar türbini ve jeneratör', image: steam, path: ['Buhar girişi','Genişleme kademeleri','Mil kaplini','Jeneratör'],
    description: 'Buhar genişleyen kanat kademelerinden geçerek mili ve jeneratörü döndürür. Alçak basınç çıkışı alttaki kondenser bağlantısına açılır.',
    primary: ['steam_flow','st_gross_power','active_power'],
    points: {
      steam_flow: [23,19], st_gross_power: [63,46], active_power: [90,40], auxiliary_power: [93,55],
      main_steam_temperature: [13,16],
    },
  },
  cooling: {
    name: 'Kondenser', image: cooling, path: ['Su kutusu','Boru demeti','Su çıkışı'],
    description: 'Türbinden gelen buhar, soğutma suyu taşıyan boruların dışında yoğuşur. Yoğuşan su altta toplanır. İki su devresi ayrı kalır.',
    primary: ['condenser_pressure','cooling_water_inlet_temperature','cooling_water_outlet_temperature'],
    points: {
      condenser_pressure: [25,31], cooling_water_inlet_temperature: [86,69],
      cooling_water_outlet_temperature: [88,27], cooling_water_flow: [71,81],
    },
  },
}
export const equipmentIds = Object.keys(equipment) as EquipmentId[]
export function equipmentFor(signal: Signal, current?: EquipmentId): EquipmentId {
  if (current && equipment[current].points[signal]) return current
  return equipmentIds.find(id => equipment[id].points[signal])!
}
