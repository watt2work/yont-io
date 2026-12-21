import { number } from '../format'
import type { Scope } from './state'
import { t } from '../i18n'
import type { Plant, SensorKind, Unit } from '../layers/1-equipment'
import type { CableKind } from '../layers/2-site'
import { type Cause, type ConditionSignal, type Finding, type MaintenanceItem, type RankedFinding, type HeatClass, type Loss, type Severity, type Standing, STRING_OPEN_SHARE, type Urgency } from '../layers/3-calc'

/** What kind of unit this is, for a heading. */
export function unitName(unit: Unit, plant: Plant) {
  switch (unit.type) {
    case 'plant': return t('Santral')
    case 'station': return t('OG istasyonu')
    case 'inverter': return t('İnverter')
    case 'string': return t('String')
    case 'structure': return plant.structure.kind === 'tracker' ? t('Tracker') : t('Sabit tabla')
    case 'controller': return t('Tracker kontrol ünitesi')
    case 'weather': return t('Hava istasyonu')
  }
}

export const cableName = (kind: CableKind) => ({ dc: t('DC string kabloları'), ac: t('AC kabloları'), mv: t('OG kabloları') })[kind]
export const severityName = (severity: Severity) => ({ critical: t('kritik'), major: t('önemli'), minor: t('küçük'), info: t('bilgi') })[severity]
export const lossName = (loss: Loss) =>
  ({ stops: t('üretim durur'), reduces: t('üretim kısılır'), grows: t('kayıp zamanla artar'), unknown: t('etki bilinmiyor'), none: t('üretimi etkilemez') })[loss]
/** Colours of the heat view, as the scene wants them (a number) and as a stylesheet wants them (`cssColor`). */
export const HEAT_COLOR: Record<HeatClass, number> = { normal: 0x2c8a57, slight: 0xe8b310, low: 0xf07a1c, severe: 0xe5322d, stopped: 0x3b3f45, nodata: 0x9aa4ae }
export const cssColor = (color: number) => `#${color.toString(16).padStart(6, '0')}`
export const heatName = (heat: HeatClass) =>
  ({
    normal: t('Eşleriyle uyumlu'), slight: t('Biraz düşük (%3–10)'), low: t('Düşük (%10–30)'), severe: t('Çok düşük (%30 üstü)'), stopped: t('Durdu'), nodata: t('Veri yok'),
  })[heat]
export const ruleName = (finding: Finding) =>
  ({
    'inverter-offline': t('İnverter üretmiyor'), 'inverter-fault': t('İnverter arızada'), 'unflagged-limit': t('Çıkış sabit bir sınırda, bayrak yok'), 'station-offline': t('İstasyonun tüm inverterleri üretmiyor'), 'plant-offline': t('Santral üretmiyor'),
    'comm-loss': t('İnverter verisi gelmiyor'), 'inverter-underperformance': t('İnverter eşlerinin altında'), 'station-underperformance': t('İstasyon eşlerinin altında'),
    'inverter-derating': t('Sıcakta güç düşürüyor'),
    'string-fault': finding.ratio !== null && finding.ratio <= STRING_OPEN_SHARE ? t('String akımı yok') : t('String eşlerinin altında'),
    curtailment: t('Şebeke kısıtlaması (bayrak açık)'), 'plant-wide-loss': t('Tüm sahada beklentinin altında (kirlenme gibi)'),
    'insulation-low': t('Yalıtım direnci düşük'), 'inverter-hot': t('İnverter eşlerinden sıcak'), 'transformer-hot': t('Trafo yağı yüke göre sıcak'),
  })[finding.rule]
/** What to do about a finding: the first thing to look at. */
export const ruleAdvice = (rule: Finding['rule']) =>
  ({
    'inverter-offline': t('Durma nedenini ve şebeke bağlantısını kontrol edin; sahada ekranından okuyun.'),
    'inverter-fault': t('Arıza kodunu inverter ekranından okuyun, sıfırlamayı deneyin; tekrarlıyorsa servise bildirin.'),
    'station-offline': t('Ortak nedene bakın: istasyonun kesicisi, trafo ve yardımcı besleme; inverterleri tek tek ele almayın.'),
    'plant-offline': t('Santral kesicisini ve şebeke bağlantısını kontrol edin.'),
    'comm-loss': t('Bir kayıp değil, veri sorunu: haberleşme hattını ve anahtarı kontrol edin; inverter üretiyor olabilir.'),
    'inverter-underperformance': t('Eşlerinden neden geri kaldığına bakın: string, gölge, kirlenme, sigorta.'),
    'station-underperformance': t('İstasyonun ortak noktasına bakın: trafo sıcaklığı, kablolar, ortak ölçüm.'),
    'inverter-derating': t('İnverter havalandırmasını ve filtrelerini kontrol edin; sıcak saatlerde güç düşüyor.'),
    'string-fault': t('String sigortasını, konnektörleri ve kabloyu kontrol edin.'),
    curtailment: t('Şebeke operatörünün isteği; santral kaybı sayılmaz. Süreyi ve miktarı kaydedin.'),
    'unflagged-limit': t('Bayraksız bir sınır: santral kontrolcüsünün set noktasına ve şebeke sınırına bakın.'),
    'plant-wide-loss': t('Tüm sahada ortak neden: kirlenme, ışınım sensörünün doğruluğu, genel gölgelenme.'),
    'insulation-low': t('Bakım uyarısı: kuru bir günde DC girişlerini yalıtım ölçümüyle sınayın; açma eşiğine inmeden kaçağı bulun.'),
    'inverter-hot': t('Bakım uyarısı: filtre, fan ve soğutucuyu kontrol edin; ihmal edilirse güç düşürmeye başlar.'),
    'transformer-hot': t('Bakım uyarısı: radyatör, fanlar ve yağ seviyesi; yüklü saatlerde sıcaklığı izleyin.'),
  })[rule]
export const urgencyName = (urgency: Urgency) =>
  ({ urgent: t('Acil'), high: t('Yüksek'), watch: t('İzle'), data: t('Veri sorunu'), grid: t('Şebeke') })[urgency]
/** Energy as MWh from a megawatt-hour up, as kWh below it. */
export const lossText = (kwh: number) => (kwh >= 1000 ? `${number(kwh / 1000, 1)} MWh` : `${number(kwh, 0)} kWh`)
export const scopeName = (scope: Scope) => ({ day: t('Gün boyu'), sofar: t('Şu ana kadar'), recent: t('Son 3 saat'), finding: t('Arıza penceresi') })[scope]
/** What a condition finding measured, in its own unit. */
/** A condition signal in a forecast, the limit it runs to, and how far off that is. */
export const signalName = (signal: ConditionSignal) =>
  ({ insulation: t('Yalıtım direnci'), heatsink: t('Soğutucu, eşlerin üstü'), oil: t('Trafo yağı, eşlerin üstü') })[signal]
export const limitName = (signal: ConditionSignal) => ({ insulation: t('trip'), heatsink: t('güç düşürme'), oil: t('trafo alarmı') })[signal]
export const daysText = (days: number | null) =>
  days === null ? t('yakında değil') : days <= 0 ? t('eşikte') : `~${number(Math.max(1, Math.round(days)), 0)} ${t('gün')}`

/** A forecast is near within this many days: its pin and its row turn red. */
export const NEAR_DAYS = 7
/** The maintenance warnings of each unit for its pin in the scene: today's (from the day's signals) and what the
 *  history says is coming. `near` when it is high today or due within `NEAR_DAYS`. */
export type PinWarning = { text: string; near: boolean }
export function pinWarnings(today: readonly RankedFinding[], ahead: readonly MaintenanceItem[]) {
  const byUnit = new Map<string, PinWarning[]>()
  const add = (unitId: string, warning: PinWarning) => byUnit.set(unitId, [...(byUnit.get(unitId) ?? []), warning])
  for (const finding of today) add(finding.unitId, { text: `${ruleName(finding)} · ${conditionText(finding)}`, near: finding.urgency === 'high' })
  for (const item of ahead) {
    const days = item.forecast.days
    add(item.unitId, { text: `${signalName(item.signal)} · ${limitName(item.signal)}: ${daysText(days)}`, near: days !== null && days <= NEAR_DAYS })
  }
  return byUnit
}

export const conditionText = (finding: Finding) =>
  finding.value === undefined ? ''
  : finding.rule === 'insulation-low' ? `${number(finding.value, 0)} kΩ`
  : `+${number(finding.value, 1)} °C`
export const standingName = (standing: Standing) => ({ ongoing: t('sürüyor'), ended: t('bitti'), later: t('henüz başlamadı') })[standing]
export const URGENCY_COLOR: Record<Urgency, string> = { urgent: '#c62828', high: '#e8710a', watch: '#c9a400', data: '#7b8794', grid: '#3b7ddd' }
export const causeName = (cause: Cause | 'spread') =>
  ({
    stop: t('Duran inverter ve istasyonlar'), derate: t('Isıdan güç düşürme'), string: t('String kayıpları'), soiling: t('Kirlenme'),
    curtail: t('Şebeke kısıtlaması'), spread: t('Açıklanamayan fark'),
  })[cause]
export const sensorName = (sensor: SensorKind) =>
  ({
    ghi: t('Yatay ışınım (GHI)'), poa: t('Panel düzlemi ışınımı (POA)'), poaRear: t('Arka yüz ışınımı'), tAmbient: t('Hava sıcaklığı'),
    tModule: t('Modül sıcaklığı'), wind: t('Rüzgâr hızı ve yönü'), rain: t('Yağış'), soiling: t('Kirlenme oranı'),
  })[sensor]
