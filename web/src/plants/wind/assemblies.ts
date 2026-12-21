import type { Scenario, Signal } from './simulation'

export type AssemblyId = 'rotor' | 'bearing' | 'gearbox' | 'generator' | 'yaw'

type Assembly = {
  id: AssemblyId
  name: string
  description: string
  channels: [Signal, ...Signal[]]
  scenario: Scenario
  diagnostic: Signal
}

// Every channel has one physical home. Electrical export retains its catalogue equipment scope.
export const assemblies = [
  { id: 'rotor', name: 'Rotor ve hatve', description: 'Hatve tahriki, kanadı kökündeki yatak üzerinde döndürür. Rotor devri ile rüzgâr hızını birlikte izleyebilirsiniz.',
    channels: ['rotor_speed','blade_pitch','wind_speed'], scenario: 'icing', diagnostic: 'rotor_speed' },
  { id: 'bearing', name: 'Ana yatak', description: 'Ana yatak rotor şaftını taşır. Gövdedeki titreşim ile yatak sıcaklığı, sürtünmeye farklı hızlarda tepki verir.',
    channels: ['bearing_vibration','main_bearing_temperature'], scenario: 'bearing', diagnostic: 'bearing_vibration' },
  { id: 'gearbox', name: 'Dişli kutusu', description: 'Dişli kademeleri devri yükseltir. Yağlama hattındaki basınç değişimi ile yağın daha yavaş gelişen sıcaklık tepkisini karşılaştırabilirsiniz.',
    channels: ['gearbox_oil_pressure','gearbox_oil_temperature'], scenario: 'lubrication', diagnostic: 'gearbox_oil_pressure' },
  { id: 'generator', name: 'Jeneratör', description: 'Yüksek hızlı şaft jeneratörü döndürür. Sargı sıcaklığını ve devri, seçili ekipmanın elektriksel çıkışıyla birlikte izleyebilirsiniz.',
    channels: ['generator_temperature','generator_speed','active_power'], scenario: 'cooling', diagnostic: 'generator_temperature' },
  { id: 'yaw', name: 'Yönlendirme yatağı', description: 'Kule üzerindeki dişli çember ve tahrikler naseli rüzgâra çevirir. Yön sapması, rüzgâr ile nasel doğrultusu arasındaki açıdır.',
    channels: ['yaw_error'], scenario: 'yaw', diagnostic: 'yaw_error' },
] satisfies Assembly[]

export function assemblyFor(signal: Signal) {
  return assemblies.find(part => part.channels.some(id => id === signal))!
}
