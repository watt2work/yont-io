import arrayImage from './media/detail-array.webp'
import gridImage from './media/detail-grid.webp'
import inverterImage from './media/detail-inverter.webp'
import storageImage from './media/detail-storage.webp'
import weatherImage from './media/detail-weather.webp'
import type { SensorId } from './model'
import type { Zone } from './sensors'

export type SceneMode = 'photo' | 'orbit' | 'inspect' | 'assembly' | 'section'
export const sectionSensors: Record<Zone,SensorId> = {
  array: 'stringB', inverter: 'pv', grid: 'mv', storage: 'rack', weather: 'poa',
}
interface EquipmentView {
  image: string
  description: string
  primary: SensorId
  anchors: Partial<Record<SensorId, [number, number]>>
}

export const equipmentViews: Record<Zone, EquipmentView> = {
  array: {
    image: arrayImage, primary: 'stringB',
    description: 'A ve B etiketleri birer örnek panel dizisinin akımını, PV-DC bütün ünitenin DC gücünü gösterir.',
    anchors: { module: [21, 33], stringA: [51, 66], stringB: [78, 68], dc: [68, 37] },
  },
  inverter: {
    image: inverterImage, primary: 'sink',
    description: 'DC girişinden güç katına ve soğutma fanlarına kadar gerilimi, AC çıkışını ve soğutucu sıcaklığını izleyin.',
    anchors: { busV: [21, 59], pv: [51, 47], sink: [83, 67] },
  },
  grid: {
    image: gridImage, primary: 'oil',
    description: 'Yağ sıcaklığı ve OG akımı fotovoltaik ünitenin trafosuna aittir. Net çıkış ortak AC barasında hesaplanır.',
    anchors: { oil: [32, 38], mv: [73, 38] },
  },
  storage: {
    image: storageImage, primary: 'rack',
    description: 'Raf sıcaklığını ve doluluğu bağlı bataryanın gücüyle karşılaştırın. Pozitif güç deşarjı gösterir.',
    anchors: { rack: [49, 49], soc: [24, 70], battery: [76, 66] },
  },
  weather: {
    image: weatherImage, primary: 'poa',
    description: 'Panel düzlemindeki piranometre ışınımı, radyasyon siperindeki prob ortam sıcaklığını ölçer.',
    anchors: { poa: [29, 45], ambient: [77, 55] },
  },
}
