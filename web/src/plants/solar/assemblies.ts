import array from './media/models/array.glb?url'
import grid from './media/models/grid.glb?url'
import inverter from './media/models/inverter.glb?url'
import storage from './media/models/storage.glb?url'
import weather from './media/models/weather.glb?url'
import type { SensorId } from './model'
import type { Zone } from './sensors'

export const assemblyFiles: Record<Zone, string> = { array, grid, inverter, storage, weather }
export const partNames: Partial<Record<SensorId, string>> = {
  module: 'Arka yüz sıcaklık probu ve kablosu',
  stringA: 'A dizisi ve bağlantı kablosu',
  stringB: 'B dizisi ve bağlantı kablosu',
  dc: 'DC toplama kutusu',
  busV: 'Sigortalı DC giriş katı',
  pv: 'Güç modülleri ve AC baraları',
  sink: 'Soğutucu kanatçıklar ve fanlar',
  rack: 'Batarya modülleri ve raf',
  soc: 'Batarya yönetim birimi',
  battery: 'Kontaktörler ve güç terminalleri',
  oil: 'Yağ haznesi ve radyatörler',
  mv: 'OG sargıları ve buşingler',
  poa: 'Eğimli piranometre',
  ambient: 'Siperli ortam probu',
}
