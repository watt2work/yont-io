import { t } from '../../i18n'
import type { BosPart, Part } from './navigation'

export type Mechanism = 'compressor' | 'exchanger' | 'fan' | 'tank' | 'electronics' | 'horn' | 'magnet' | 'switchgear' | 'power' | 'filter' | 'expansion' | 'terminal' | 'cable' | 'ups' | 'meter'

// Ordered like the numbered callouts in equipment.ts. Related components share a teaching model.
const models: Record<Part | BosPart, Mechanism[]> = {
  hvac: ['compressor', 'exchanger', 'fan'],
  fire: ['tank', 'electronics', 'horn'],
  scada: ['electronics', 'electronics', 'electronics'],
  aux: ['magnet', 'ups', 'switchgear'],
  pcs: ['switchgear', 'power', 'power', 'power', 'power', 'filter', 'electronics', 'fan'],
  trafo: ['magnet', 'magnet', 'magnet', 'exchanger', 'expansion', 'terminal'],
  mv: ['switchgear', 'meter', 'switchgear', 'switchgear'],
  line: ['cable', 'cable', 'cable', 'cable', 'cable', 'cable'],
}
const dryModels: Mechanism[] = ['magnet', 'magnet', 'magnet', 'fan', 'electronics', 'terminal']
// String converters: DC combiner box, five converters, AC combiner box and the communication box.
const stringModels: Mechanism[] = ['switchgear', 'power', 'power', 'power', 'power', 'power', 'switchgear', 'electronics']

export function mechanismFor(part: Part | BosPart, component: number, dry: boolean, stringPcs = false): Mechanism {
  if (part === 'pcs' && stringPcs) return stringModels[component - 1]
  return (part === 'trafo' && dry ? dryModels : models[part])[component - 1]
}

export function describeMechanism(model: Mechanism) {
  switch (model) {
    case 'compressor': return {
      layers: [t('Gövde ve borular'), t('Motor ve mil'), t('Sıkıştırma spiralleri')],
      principle: t('Motor, hareketli spirali sabit spiralin içinde dairesel bir yörüngede gezdirir. Spiraller arasındaki cepler daraldıkça soğutucu akışkan sıkışır ve basıncı artar.'),
    }
    case 'exchanger': return {
      layers: [t('Isı yayan plakalar'), t('Akışkan kanalları'), t('Toplama boruları')],
      principle: t('Toplama boruları sıcak akışkanı ince kanallara dağıtır. Kanalları saran geniş metal plakalar ısıyı havaya verir; fan varsa havayı hızlandırarak bunu artırır.'),
    }
    case 'fan': return {
      layers: [t('Motor sargıları'), t('Rotor ve kanatlar'), t('Koruma ızgarası')],
      principle: t('Sargıların manyetik alanı rotoru döndürür. Kanatlar havayı eşanjör veya soğutucu yüzey üzerinden geçirir.'),
    }
    case 'tank': return {
      layers: [t('Tüp gövdesi'), t('Sifon borusu'), t('Vana ve manometre')],
      principle: t('Tüp, söndürücü maddeyi basınç altında saklar. Algılama paneli vanayı açınca madde sifon borusundan yükselir ve borularla nozullara gider; manometre tüpün basıncını gösterir.'),
    }
    case 'electronics': return {
      layers: [t('Şasi ve soğutucu'), t('Devre kartı'), t('Bağlantı paneli')],
      principle: t('Ön paneldeki bağlantılar sensör ve cihaz sinyallerini devre kartına taşır. Kart bu sinyalleri okur, işler ve gerekiyorsa komut ya da veri olarak iletir. Şasi kartı korur ve ısısını dağıtır.'),
    }
    case 'horn': return {
      layers: [t('Arka gövde'), t('Ses dönüştürücü'), t('Işık halkası')],
      principle: t('Ses dönüştürücü elektrik sinyalini titreşime çevirir. Işık halkası aynı uyarıyı görünür kılar.'),
    }
    case 'magnet': return {
      layers: [t('Manyetik çekirdek'), t('İç sargı (düşük gerilim)'), t('Dış sargı (yüksek gerilim)')],
      principle: t('Bir sargıdaki alternatif akım çekirdekte değişen bir manyetik akı oluşturur; bu akı diğer sargıda gerilim doğurur. İki sargının sarım sayısı oranı gerilim oranını belirler. Düşük gerilim sargısı çekirdeğe yakın, yüksek gerilim sargısı dışta durur.'),
    }
    case 'switchgear': return {
      layers: [t('Bara ve mesnetler'), t('Anahtarlama grubu'), t('Ön panel')],
      principle: t('Baralar akımı taşır. Hareketli kontaklar devreyi açar ya da kapatır; açık konumda devre görünür biçimde ayrılmış olur. Ön panel kontakların konumunu gösterir.'),
    }
    case 'power': return {
      layers: [t('Soğutucu taban'), t('Güç yarı iletkenleri'), t('Sürücü kartı')],
      principle: t('Sürücü kartı yarı iletkenleri (IGBT) saniyede binlerce kez açıp kapatır. Böylece deşarjda bataryanın DC gerilimi şebekeye uygun AC gerilime, şarjda AC gerilim DC gerilime çevrilir. Anahtarlamada oluşan ısı metal tabandan soğutucuya geçer.'),
    }
    case 'filter': return {
      layers: [t('Çekirdek ve taban'), t('Filtre bobinleri'), t('Kondansatörler')],
      principle: t('Anahtarlama, AC akımda yüksek frekanslı dalgalanma bırakır. Bobinler ve kondansatörler bu dalgalanmayı süzer; şebekeye düzgün bir sinüs akımı verilir.'),
    }
    case 'expansion': return {
      layers: [t('Depo gövdesi'), t('Seviye şamandırası'), t('Kapak ve gösterge')],
      principle: t('Trafo yağı ısındıkça genleşir. Depo bu fazla hacmi alır, böylece trafo kazanı hep yağla dolu kalır. Şamandıra yağ seviyesini göstergeye iletir.'),
    }
    case 'terminal': return {
      layers: [t('İletken çubuk'), t('Yalıtkan gövde'), t('Bağlantı ucu')],
      principle: t('İletken çubuk, akımı trafonun içinden dışarıdaki kabloya ya da baraya taşır. Yalıtkan gövde çubuğu topraklı metal gövdeden elektriksel olarak ayırır.'),
    }
    case 'cable': return {
      layers: [t('İletken'), t('XLPE yalıtım'), t('Ayırıcı bant'), t('İç kılıf'), t('Alüminyum tel zırh'), t('Dış kılıf')],
      principle: t('Tek damarlı kablo: ortadaki iletken akımı taşır, yalıtım onu çevresinden ayırır. İç kılıf ve zırh kabloyu ezilmeye karşı, dış kılıf nem ve toprağa karşı korur.'),
    }
    case 'ups': return {
      layers: [t('Akü grubu'), t('Dönüştürücü kartı'), t('Çıkış ve göstergeler')],
      principle: t('Şebeke varken dönüştürücü aküleri şarjda tutar. Besleme kesilince akülerdeki enerji kesintisiz olarak kontrol, haberleşme ve yangın sistemlerine aktarılır.'),
    }
    case 'meter': return {
      layers: [t('Ölçü trafoları'), t('Ölçüm kartı'), t('Gösterge paneli')],
      principle: t('Akım ve gerilim trafoları OG değerlerini güvenle ölçülebilecek küçük sinyallere indirir. Ölçüm kartı bu sinyallerden güç ve enerjiyi hesaplar, gösterge panelinde ve SCADA’da gösterir.'),
    }
  }
}
