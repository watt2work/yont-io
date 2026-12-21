import { capacityAt, locate, type Mounting, type Plant, ratings, stringKwp, stringRange, type Unit } from '../1-equipment'
import type { CableKind } from '../2-site'

// Layer 3 · Calculation. The kinds of alarm a solar plant raises, each tied to the kind of unit it comes from.
// A kind says what raises it, usual causes and first steps; with a plant it also says how much of the plant sits
// behind the unit, which is what the alarm puts at risk.
export type AlarmScope = Unit['type']
export type Severity = 'critical' | 'major' | 'minor' | 'info'
/** What the alarm does to the energy: `stops` the unit stops, `reduces` it delivers less, `grows` the loss grows as the
 *  sun moves, `unknown` the output cannot be seen, `none` energy is not affected (the data is). */
export type Loss = 'stops' | 'reduces' | 'grows' | 'unknown' | 'none'

export type AlarmKind = {
  id: string
  scope: AlarmScope
  /** Mounting the alarm exists for. */
  mounting: 'both' | Mounting
  severity: Severity
  /** Point of the unit that carries it: the tag is the unit's address, a dot and this name. */
  point: string
  loss: Loss
  name: string
  trigger: string
  cause: string
  action: string
  /** Kinds of power cable the alarm puts in question; the scene marks the unit's cables of these kinds. */
  cables?: readonly CableKind[]
}

export const ALARM_KINDS: readonly AlarmKind[] = [
  {
    id: 'inverter-trip', scope: 'inverter', mounting: 'both', severity: 'major', point: 'ALM_TRIP', loss: 'stops',
    name: 'İnverter durdu', trigger: 'İnverter iç arıza koduyla kendini devreden çıkardı.',
    cause: 'Güç bileşeni arızası, aşırı akım, şebeke kesintisi sonrası kilitlenme.',
    action: 'Arıza kodunu ve son değerleri SCADA\'dan al; sahada kilitleme ve etiketleme yap; garanti kapsamında üreticiye bildir.',
  },
  {
    id: 'inverter-insulation', scope: 'inverter', mounting: 'both', severity: 'major', point: 'ALM_ISO', loss: 'stops', cables: ['dc'],
    name: 'Yalıtım hatası', trigger: 'DC tarafın yalıtım direnci eşiğin altına indi; inverter başlamıyor ya da durdu.',
    cause: 'Hasarlı string kablosu (kemirgen, hayvan), nemli konnektör, yağış sonrası kaçak.',
    action: 'DC girişlerini tek tek yalıtım ölçümüyle sına, kaçak yapan string\'i ayır, inverteri yeniden başlat, kabloyu onar.',
  },
  {
    id: 'inverter-insulation-drift', scope: 'inverter', mounting: 'both', severity: 'minor', point: 'R_ISO', loss: 'none',
    name: 'Yalıtım direnci düşüyor', trigger: 'Sabah ölçülen yalıtım direnci eşlerinin çok altında; henüz açma eşiğinin üstünde.',
    cause: 'Yaşlanan ya da hasarlı DC kablo yalıtımı, nem alan konnektör, su alan bağlantı kutusu.',
    action: 'Kuru bir günde DC girişlerini tek tek yalıtım ölçümüyle sına; değer düşmeye devam ederse kaçak yapan string\'i bakımda ayır.',
  },
  {
    id: 'inverter-cooling', scope: 'inverter', mounting: 'both', severity: 'minor', point: 'T_HS', loss: 'none',
    name: 'İnverter sıcak çalışıyor', trigger: 'Soğutucu sıcaklığı aynı yükteki eşlerinden belirgin yüksek; henüz güç düşürmüyor.',
    cause: 'Tıkalı hava filtresi, arızalı fan, kirli soğutucu.',
    action: 'Filtreyi ve fanı kontrol et, soğutucuyu temizle; ihmal edilirse sıcak saatlerde güç düşürmeye başlar.',
  },
  {
    id: 'inverter-comm', scope: 'inverter', mounting: 'both', severity: 'minor', point: 'COMM', loss: 'unknown',
    name: 'İnverter haberleşmesi koptu', trigger: 'İnverterden belirlenen süre veri gelmedi.',
    cause: 'Haberleşme kablosu ya da anahtarı, veri toplayıcı, istasyon aşırı ısınması.',
    action: 'Önce komşu inverterler de gidiyor mu bak (istasyon düzeyi mi); sonra saha anahtarını ve kabloyu kontrol et.',
  },
  {
    id: 'inverter-derate', scope: 'inverter', mounting: 'both', severity: 'minor', point: 'T_DERATE', loss: 'reduces',
    name: 'İnverter sıcaklıktan güç düşürüyor', trigger: 'İç sıcaklık sınırı aşıldı; çıkış gücü kısıldı.',
    cause: 'Tıkalı soğutucu, güneşe açık montaj, yüksek dış sıcaklık.',
    action: 'Soğutucu ve fan temizliğini kontrol et; en sıcak saatlerde diğer inverterlerle karşılaştır.',
  },
  {
    id: 'string-open', scope: 'string', mounting: 'both', severity: 'minor', point: 'I_STR', loss: 'stops', cables: ['dc'],
    name: 'String akımı sıfır', trigger: 'String akımı, komşu stringler üretirken sıfıra yakın.',
    cause: 'Kopmuş kablo, gevşek ya da yanmış konnektör, ayrılmış string.',
    action: 'String gerilimini ölç; konnektörleri sırayla kontrol et; bağlantıyı yenile.',
  },
  {
    id: 'string-low', scope: 'string', mounting: 'both', severity: 'minor', point: 'I_STR', loss: 'reduces',
    name: 'String akımı eşlerinden düşük', trigger: 'String akımı aynı inverterdeki eşlerinin belirgin altında kaldı.',
    cause: 'Gölgelenme, kirlenme, hasarlı modül ya da bypass diyot, sıcak nokta.',
    action: 'Saha fotoğrafı ya da termal görüntüyle modülleri tara; kirlenme ve gölgeyi ele; hasarlı modülü değiştir.',
  },
  {
    id: 'tracker-motor', scope: 'structure', mounting: 'tracker', severity: 'major', point: 'ALM_MOTOR', loss: 'grows',
    name: 'Tracker motor arızası', trigger: 'Tracker sürücüsü motor ya da sürücü arıza kodu verdi.',
    cause: 'Motor aşırı akımı, dişli sıkışması, sürücü kartı, besleme.',
    action: 'Sürücü arıza kodunu al; motoru elle çalıştır; dişli ve aktarmada sıkışma ara; gerekiyorsa sürücüyü değiştir.',
  },
  {
    id: 'tracker-angle', scope: 'structure', mounting: 'tracker', severity: 'major', point: 'ANG_ERR', loss: 'grows',
    name: 'Tracker hedef açıya ulaşamıyor', trigger: 'Hedef ile gerçek açı arasındaki fark eşiği aştı.',
    cause: 'Sıkışma, açı sensörü ya da kablosu, motor ve sürücü arızası, kar ya da yabancı cisim.',
    action: 'SCADA\'da hedef ve gerçek açıyı karşılaştır; açı sensörü bağlantısını ve motoru sına.',
  },
  {
    id: 'tracker-comm', scope: 'structure', mounting: 'tracker', severity: 'minor', point: 'COMM', loss: 'unknown',
    name: 'Tracker haberleşmesi koptu', trigger: 'Tracker sürücüsünden belirlenen süre veri gelmedi; son açıda kalmış olabilir.',
    cause: 'Telsiz ya da kablo bağlantısı, sürücü beslemesi.',
    action: 'Denetleyiciye bağlantıyı yenile; sürücünün beslemesini ve anteni kontrol et.',
  },
  {
    id: 'tracker-controller', scope: 'controller', mounting: 'tracker', severity: 'major', point: 'COMM', loss: 'grows',
    name: 'Tracker denetleyicisi çevrimdışı', trigger: 'Denetleyici ve bağlı tüm trackerlar veri vermiyor.',
    cause: 'Denetleyici beslemesi, ağ anahtarı, fiber ya da kablo kesintisi.',
    action: 'Denetleyicinin beslemesine ve ağ bağlantısına bak; bağlı trackerların son açılarını sahada kontrol et.',
  },
  {
    id: 'tracker-stow', scope: 'plant', mounting: 'tracker', severity: 'info', point: 'WIND_STOW', loss: 'reduces',
    name: 'Rüzgâr güvenlik konumu', trigger: 'Rüzgâr hızı sınırı aştı; trackerlar güvenli yatay konuma gitti.',
    cause: 'Fırtına, kuvvetli esinti.',
    action: 'Arıza değil; rüzgâr düşünce trackerların güneşi izlemeye döndüğünü doğrula.',
  },
  {
    id: 'transformer-temp', scope: 'station', mounting: 'both', severity: 'major', point: 'T_OIL', loss: 'reduces',
    name: 'Trafo sıcaklığı yüksek', trigger: 'Trafo yağ ya da sargı sıcaklığı alarm eşiğini geçti.',
    cause: 'Aşırı yük, soğutma yetersizliği, yüksek dış sıcaklık.',
    action: 'Yük ve dış sıcaklıkla birlikte bak; soğutucu yüzeyi ve yağ seviyesini kontrol et; sıcaklık düşmezse istasyonu sınırla.',
  },
  {
    id: 'transformer-cooling', scope: 'station', mounting: 'both', severity: 'minor', point: 'T_OIL', loss: 'none',
    name: 'Trafo soğutması zayıf', trigger: 'Yağ sıcaklığı yüke göre beklenenin üstünde; henüz alarm eşiğinde değil.',
    cause: 'Kirli radyatör, arızalı fan, düşük yağ seviyesi.',
    action: 'Radyatörü temizle, fanları ve yağ seviyesini kontrol et; yüklü saatlerde sıcaklığı izle.',
  },
  {
    id: 'station-breaker', scope: 'station', mounting: 'both', severity: 'critical', point: 'BRK_OPEN', loss: 'stops', cables: ['ac', 'mv'],
    name: 'OG kesici açıldı', trigger: 'İstasyonun OG kesicisi açıldı; istasyondaki tüm inverterler şebekeden ayrıldı.',
    cause: 'Koruma röle açtırması, OG hat hatası, elle açma.',
    action: 'Röle olay kaydını oku; hat ve trafoyu incele; arıza giderilmeden kapatma.',
  },
  {
    id: 'plant-curtailment', scope: 'plant', mounting: 'both', severity: 'info', point: 'CURTAIL', loss: 'reduces',
    name: 'Şebeke işletmecisi kısıtlaması', trigger: 'Santral denetleyicisi çıkışı işletmecinin istediği sınıra indirdi.',
    cause: 'Şebeke işletmecisinin talimatı.',
    action: 'Arıza değil; süre ve kaybı kayda geçir.',
  },
  {
    id: 'poi-breaker', scope: 'plant', mounting: 'both', severity: 'critical', point: 'POI_BRK', loss: 'stops', cables: ['mv'],
    name: 'Bağlantı noktası kesicisi açık', trigger: 'Şebeke bağlantı kesicisi açık ya da şebeke gerilimi yok; santral üretemiyor.',
    cause: 'Şebeke kesintisi, koruma açtırması, bakım manevrası.',
    action: 'Şebeke işletmecisi ile iletişime geç; koruma kaydını oku; kapatmadan önce şebeke gerilimini doğrula.',
  },
  {
    id: 'weather-sensor', scope: 'weather', mounting: 'both', severity: 'minor', point: 'SENSOR_FLAT', loss: 'none',
    name: 'Hava istasyonu sensörü bozuk', trigger: 'Işınım ya da sıcaklık değeri güneş açıkken sabit kaldı ya da makul aralığın dışında.',
    cause: 'Kirli kubbe, sensör kablosu, veri toplayıcı, sensör kalibrasyonu.',
    action: 'Sensörü temizle; komşu istasyonla karşılaştır; kalibrasyonu ya da yenisini planla. Performans hesapları bu sensöre güvenemez.',
  },
  {
    id: 'soiling-high', scope: 'weather', mounting: 'both', severity: 'minor', point: 'SOIL_RATIO', loss: 'reduces',
    name: 'Kirlenme oranı yüksek', trigger: 'Temiz ve kirli referans modülün üretim oranı eşiğin altına indi.',
    cause: 'Toz, polen, kuş pisliği; uzun süre yağış olmaması.',
    action: 'Temizlik planla; temizlikten sonra oranın toparlandığını doğrula.',
  },
  {
    id: 'performance-low', scope: 'plant', mounting: 'both', severity: 'minor', point: 'PR_GAP', loss: 'reduces',
    name: 'Üretim beklentinin altında', trigger: 'Ölçülen enerji, ölçülen ışınımla hesaplanan beklentinin belirgin altında.',
    cause: 'Tek tek alarmlara girmeyen küçük kayıplar: kirlenme, gölge, bozuk string, kısıtlama.',
    action: 'Kaybı inverter ve string eşleriyle karşılaştırarak daralt; açık alarmları kapat.',
  },
]

/** The kinds that exist for a plant: tracker alarms do not apply to a fixed plant. */
export const alarmsFor = (plant: Plant) => ALARM_KINDS.filter((kind) => kind.mounting === 'both' || kind.mounting === plant.structure.kind)

export const alarmKind = (id: string) => {
  const found = ALARM_KINDS.find((kind) => kind.id === id)
  if (!found) throw new Error(`Unknown alarm kind: ${id}`)
  return found
}

/** The point an alarm reads on a unit, for example `TM01.INV03.ALM_TRIP`. */
export const alarmPoint = (kind: AlarmKind, unitId: string) => `${unitId}.${kind.point}`

/** Modules put at risk by several alarms together: each string counts once, however many alarms sit over it. */
export function atRisk(plant: Plant, alarms: { kind: AlarmKind; unitId: string }[]) {
  const strings = ratings(plant).strings, seen = new Uint8Array(strings)
  for (const alarm of alarms) {
    const unit = locate(plant, alarm.unitId)
    const range = unit && unit.type === alarm.kind.scope ? stringRange(plant, unit) : null
    if (range) seen.fill(1, range[0], range[1])
  }
  const count = seen.reduce((sum, flag) => sum + flag, 0)
  const kwp = count * stringKwp(plant), total = ratings(plant).dcKwp
  return { strings: count, kwp, share: total ? kwp / total : 0 }
}

/** DC modules behind the unit the alarm comes from. Null when the unit does not exist, is of another kind, or the
 *  plant has no such alarm. */
export function exposure(plant: Plant, kind: AlarmKind, unitId: string) {
  const unit = locate(plant, unitId)
  if (!unit || unit.type !== kind.scope) return null
  if (kind.mounting !== 'both' && kind.mounting !== plant.structure.kind) return null
  const kwp = capacityAt(plant, unit), total = ratings(plant).dcKwp
  return { kwp, share: total ? kwp / total : 0 }
}
