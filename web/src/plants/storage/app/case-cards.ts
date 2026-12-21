import { number } from '../format'
import { type Language, translate } from '../i18n'
import {
  ALARM_LIMITS, B02_CRITICAL_C, B04_DUTY, B06_MODEL, type B06Condition, FOULED_COP, B04_NEAR_DUTY, B07_MODEL, type B07Condition, CASE_LIMITS, pcsDerateFromC, TYPICAL_DUTY, type CaseAction, caseClock, caseMonth, caseTime, dayClock, type CaseCheck, type CaseCondition, type CaseId, type CasePerformance, type CasePlace, type CaseQueue,
  type CaseReading, type CaseResult, type CaseSignal, derateFromC,
} from '../layers/3-calc'

// The words of the operator cases, in either language: the page reads them in the reader's language, the report and the
// library card are written in both. The card has the fields of an anomaly case library entry (component, applicability,
// symptom, signals, method, test, interpretation, evidence gap, value), so a case can join such a library as it is.
// Each case also says how it is shown: a summary, the numbers that make it and its charts.

/** A card as an anomaly case library keeps it, in one language. */
export type CardCopy = {
  title: string; component: string; applicability: string; symptom: string; signals: string[]; chart: string
  method: string; test: string; interpretation: string; gap: string; value: string
}
/** The library entry: the case in both languages, its category and where its evidence comes from. */
export type LibraryCard = { id: CaseId; category: 'thermal' | 'electrical' | 'performance'; evidence: 'twin_model'; tr: CardCopy; en: CardCopy }

type Tr = (text: string, params?: Record<string, string | number>) => string
const words = (lang: Language): Tr => (text, params) => translate(lang, text, params)

export const caseTitle = (lang: Language, id: CaseId) => ({ B01: translate(lang, 'Isınan modül'), B02: translate(lang, 'Gücü kısılan blok'), B03: translate(lang, 'Deşarj sonunda düşen raf'), B04: translate(lang, 'Bu ay daha az MWh'), B05: translate(lang, 'Gücü kısılan PCS'), B06: translate(lang, 'Blokta gaz algılandı'), B07: translate(lang, 'Aynı partiden arızalar'), B08: translate(lang, 'Yüksek iç tüketim') })[id]
export const caseQuestion = (lang: Language, id: CaseId) => ({
  B01: translate(lang, 'Bir modül neden aynı raftaki diğer modüllerden sıcak?'),
  B02: translate(lang, 'Blok neden gücünü kıstı?'),
  B03: translate(lang, 'Bir rafın gerilimi deşarjın sonunda neden diğerlerinden önce düşüyor?'),
  B04: translate(lang, 'Tesis bu ay neden geçen yılın aynı ayından daha az MWh verdi?'),
  B05: translate(lang, 'Bir PCS neden istenen gücü vermiyor?'),
  B06: translate(lang, 'Blokta gaz algılandı: gerçek mi, şimdi ne yapıyoruz?'),
  B07: translate(lang, 'Bu modül arızaları aynı üretim partisinden mi?'),
  B08: translate(lang, 'Tesisin iç tüketimi neden yüksek?'),
})[id]

export function placeText(lang: Language, at: CasePlace) {
  const t = words(lang)
  if (at.block === 0) return t('Tesis')
  return [t('Blok {n}', { n: at.block }), at.rack ? t('Raf {n}', { n: at.rack }) : '', at.module ? t('Modül {n}', { n: at.module }) : ''].filter(Boolean).join(' · ')
}
export function signalText(lang: Language, signal: CaseSignal) {
  const t = words(lang)
  return {
    'module-max-temp': t('Modül en sıcak nokta'), 'peer-module-max-temp': t('Raftaki diğer modüller (ortanca)'), 'neighbour-module-max-temp': t('Komşu modüller (en sıcak)'),
    'module-min-volt': t('Modül en düşük hücre gerilimi'), 'peer-module-min-volt': t('Diğer modüllerin en düşük gerilimi (ortanca)'),
    'rack-coolant': t('Raf soğutma sıcaklığı'), 'block-coolant': t('Blok rafları soğutma (ortanca)'), 'rack-current': t('Raf akımı'), 'block-rack-current': t('Blok raf akımı (ortanca)'),
    'outdoor-temp': t('Dış hava sıcaklığı'), 'hvac-set': t('HVAC set değeri'), 'block-supply': t('Blok soğutma beslemesi'), 'peer-block-supply': t('Diğer blokların beslemesi (ortanca)'),
    'block-max-temp': t('Blok en sıcak hücre'), 'peer-block-max-temp': t('Diğer blokların en sıcak hücresi (ortanca)'), 'block-temp-limited-racks': t('Sıcaklıktan kısılan raflar'),
    'block-power-request': t('Blok güç talebi'), 'block-power': t('Blok gücü'), 'peer-block-rack-current': t('Diğer blokların raf akımı (ortanca)'),
    'discharge-energy-before': t('Tam deşarj enerjisi, geçen yılın aynı ayı'), 'discharge-energy': t('Tam deşarj enerjisi, bu ay'), 'discharge-power': t('Deşarj gücü (iki deşarjda aynı)'),
    'discharge-hours-before': t('Deşarj süresi, geçen yıl'), 'discharge-hours': t('Deşarj süresi, bu ay'), 'soh-before': t('SOH, geçen yıl'), 'soh': t('SOH, bu ay'),
    'soh-expected': t('Beklenen SOH (garanti varsayımı)'), 'duty-cycles': t('Günlük çevrim sayısı'), 'duty-cell-temp': t('Ortalama hücre sıcaklığı'),
    'discharge-temp-limited-racks': t('Deşarjda sıcaklıktan kısılan raflar'), 'rack-stop-spread': t('Rafların durma zamanı farkı'),
    'pcs-sink': t('PCS soğutucu sıcaklığı'), 'peer-pcs-sink': t('Diğer PCS’lerin soğutucu sıcaklığı (ortanca)'), 'pcs-loss': t('PCS kaybı'), 'peer-pcs-loss': t('Diğer PCS’lerin kaybı (ortanca)'),
    'pcs-power-request': t('PCS güç talebi'), 'pcs-power': t('PCS gücü'),
    h2: t('Hidrojen, raf yanındaki dedektör'), 'h2-far': t('Hidrojen, kabinin öbür ucundaki dedektör'), co: t('Karbon monoksit'), smoke: t('Duman dedektörü'), 'agent-released': t('Söndürücü boşaldı'),
    'outdoor-peak': t('Günün en yüksek dış hava sıcaklığı'), 'aux-energy': t('İç tüketim, ölçülen (yardımcı sayaç)'), 'aux-expected': t('İç tüketim, ikizin beklediği'),
    'aux-share': t('İç tüketim, deşarj edilen enerjiye göre'), 'day-discharged': t('Gün içinde deşarj edilen enerji'), 'plan-discharged': t('Programdaki deşarj enerjisi'),
    'hvac-energy': t('Soğutma ünitesinin çektiği enerji'), 'peer-hvac-energy': t('Diğer blokların soğutma enerjisi (ortanca)'), 'heat-removed': t('Soğutma ünitesinin taşıdığı ısı'),
    'peer-heat-removed': t('Diğer blokların taşıdığı ısı (ortanca)'), 'hvac-cop': t('Soğutma ünitesinin COP değeri'), 'peer-hvac-cop': t('Diğer blokların COP değeri (ortanca)'), 'peer-hvac-set': t('Diğer blokların HVAC set değeri'),
    'batch-failed': t('Partide arızalanan modül'), 'batch-units': t('Partinin tesisteki modülü'), 'batch-rate': t('Partinin arıza oranı'), 'rest-rate': t('Diğer partilerin arıza oranı'),
    'batch-lift': t('Arıza oranı, diğer partilere göre'), 'batch-blocks': t('Parti arızalarının dağıldığı blok'), 'mixed-batch-rate': t('Aynı blokta: partinin arıza oranı'), 'mixed-rest-rate': t('Aynı blokta: diğer partinin arıza oranı'),
    'failed-cell-temp': t('Arızalı modüllerin ortalama hücre sıcaklığı'), 'peer-cell-temp': t('Diğer modüllerin ortalama hücre sıcaklığı'), 'heat-lift': t('Yalnız sıcaklıktan beklenen oran farkı'),
    'batch-failed-early': t('Partide arıza, önceki 6 ay'), 'batch-failed-late': t('Partide arıza, son 6 ay'), 'failed-racks': t('Arızalı modülü olan raf'),
    'neighbour-module-min-volt': t('Komşu modülün en düşük hücre gerilimi'), 'rack-soc': t('Raf doluluğu'), 'peer-rack-soc': t('Bloktaki diğer rafların doluluğu (ortanca)'),
  }[signal]
}
export function queueText(lang: Language, queue: CaseQueue) {
  const t = words(lang)
  return { battery: t('Batarya / BMS ekibi'), hvac: t('HVAC bakım ekibi'), pcs: t('PCS servis'), scada: t('SCADA / ölçüm ekibi'), electrical: t('Elektrik bakım'), asset: t('Varlık yönetimi / garanti'), emergency: t('Acil durum: vardiya amiri ve itfaiye') }[queue]
}
export function valueText(lang: Language, reading: CaseReading) {
  switch (reading.unit) {
    case 'V': return `${number(reading.value, 3, lang)} V`
    case 'MW': return `${number(reading.value, 2, lang)} MW`
    case 'A': return `${number(reading.value, 0, lang)} A`
    case 'racks': return translate(lang, '{n} raf', { n: Math.round(reading.value) })
    case '%': return `%${number(reading.value, 1, lang)}`
    case 'MWh': return `${number(reading.value, 2, lang)} MWh`
    case 'kW': return `${number(reading.value, 0, lang)} kW`
    case 'h': return translate(lang, '{h} sa', { h: number(reading.value, 2, lang) })
    case 'min': return translate(lang, '{m} dk', { m: number(reading.value, 0, lang) })
    case 'cycles': return translate(lang, '{n} çevrim/gün', { n: number(reading.value, 1, lang) })
    case 'modules': return translate(lang, '{n} modül', { n: Math.round(reading.value) })
    case 'blocks': return translate(lang, '{n} blok', { n: Math.round(reading.value) })
    case '×': return `${number(reading.value, 1, lang)}×`
    case 'kWh': return `${number(reading.value, 0, lang)} kWh`
    case 'COP': return number(reading.value, 2, lang)
    case 'ppm': return `${number(reading.value, 0, lang)} ppm`
    case 'state': return reading.value ? translate(lang, 'Evet') : translate(lang, 'Hayır')
    default: return `${number(reading.value, 1, lang)} ${reading.unit}`
  }
}
/** A power as a share of the rating, the way an operator says it. */
export function powerText(lang: Language, share: number) {
  const t = words(lang)
  if (share === 0) return t('Beklemede')
  return share < 0 ? t('Şarj %{p}', { p: Math.round(-share * 100) }) : t('Deşarj %{p}', { p: Math.round(share * 100) })
}
/** A condition of the performance table: the power, and the outdoor air where the case depends on it. */
export const conditionText = (lang: Language, id: CaseId, condition: CaseCondition) =>
  id === 'B08' ? `${translate(lang, 'Şarj ve deşarj %{p}', { p: Math.round(condition.share * 100) })} · ${translate(lang, 'gün içinde en çok {a} °C', { a: condition.ambientC })}`
  : id === 'B02' || id === 'B05' ? `${powerText(lang, condition.share)} · ${translate(lang, 'dışarısı {a} °C', { a: condition.ambientC })}` : powerText(lang, condition.share)
/** A B07 condition: how early the flawed batch wears out and where it stands, or the warm block without one. */
export function batchConditionText(lang: Language, condition: B07Condition) {
  const t = words(lang)
  if (condition.defectEtaMonths === null) return t('Bir blok {k} °C sıcak', { k: condition.warmK })
  const pace = condition.defectEtaMonths <= 30 ? t('Hızlı bozulan parti') : condition.defectEtaMonths >= 70 ? t('Yavaş bozulan parti') : t('Kusurlu parti')
  return condition.oneBlock ? `${pace} · ${t('tek blokta')}` : `${pace} · ${t('iki bloğa yayılmış')}`
}
/** A fire system B06 is measured with. */
export function fireConditionText(lang: Language, condition: B06Condition) {
  const t = words(lang)
  return [condition.gas ? t('Gaz algılama') : t('Yalnız duman algılama'), condition.suppression ? t('söndürme devrede') : t('söndürme çalışmadı'), condition.barriers ? t('hücreler arası bariyer') : ''].filter(Boolean).join(' · ')
}
/** Seconds as minutes and seconds, the way an alarm timeline reads. */
export function secondsText(lang: Language, seconds: number | null) {
  if (seconds === null) return '—'
  const s = Math.round(Math.abs(seconds))
  return translate(lang, '{m} dk {s} sn', { m: Math.floor(s / 60), s: s % 60 })
}
/** Warning before runaway, or how late an alarm came after it. */
export const leadText = (lang: Language, minutes: number | null) =>
  minutes === null ? '—' : minutes >= 0 ? secondsText(lang, minutes * 60) : translate(lang, 'yok ({t} sonra)', { t: secondsText(lang, -minutes * 60) })
export const fireHealthyText = (lang: Language, label: 'hot-day' | 'drift') =>
  label === 'hot-day' ? translate(lang, 'Arızasız, tam güç, dışarısı 45 °C') : translate(lang, 'Bir dedektör {p} ppm kaymış', { p: B06_MODEL.driftPpm })
/** Months from commissioning, or a dash when it did not happen. */
export const monthsText = (lang: Language, months: number | null) => (months === null ? '—' : translate(lang, '{m}. ay', { m: Math.round(months) }))
/** When a performance run warned: minutes after the fault, or for B08, whose day starts at midnight, the time of day. */
export const warnText = (lang: Language, id: CaseId, minutes: number | null) => (id === 'B08' && minutes !== null ? dayClock(minutes * 60) : minutesText(lang, minutes))
export const minutesText = (lang: Language, minutes: number | null) => (minutes === null ? '—' : translate(lang, '{m} dk', { m: Math.round(minutes) }))
export function actionText(lang: Language, action: CaseAction) {
  return { 'isolate-rack': translate(lang, 'Rafı devreden al'), 'repair-hvac': translate(lang, 'HVAC onarımı'), 'replace-module': translate(lang, 'Modülü değiştir'), 'capacity-test': translate(lang, 'Kapasite testi ve EMS güncellemesi'), 'service-pcs': translate(lang, 'PCS servisi: fan ve filtre'), 'contain-batch': translate(lang, 'Partiyi sınırla ve garanti talebi aç'), 'inspect-block': translate(lang, 'Önce bloğu incele'), 'service-hvac': translate(lang, 'HVAC servisi: kondenser ve soğutucu akışkan'), 'emergency-isolate': translate(lang, 'Bloğu ayır, acil durum planını başlat'), 'verify-gas': translate(lang, 'Dedektörü doğrula, kabine girme'), watch: translate(lang, 'İzle') }[action]
}

const find = (run: CaseResult, signal: CaseSignal, tS?: number) => run.readings.find((r) => r.signal === signal && (tS === undefined || r.tS === tS))

/** A number on the page with the readings it comes from. */
export type CaseStat = { label: string; value: string; unit: string; refs: string }
/** A chart of the case: one axis, its series and the limits drawn on it. */
export type CaseChart = {
  title: string; unit: string; series: { label: string; values: number[]; color: string }[]
  min: number; max: number; step: number; refs: { value: number; label: string }[]
  /** Decimals of a value under the pointer; one if missing. */
  digits?: number
}
/** How a case is shown: one sentence, the numbers that make it, and its charts over time. */
export type CaseView = { text: string; stats: CaseStat[]; charts: CaseChart[] }

export function caseView(lang: Language, run: CaseResult): CaseView | null {
  const t = words(lang)
  const series = run.trace.series
  if (run.id === 'B01') {
    const first = find(run, 'module-max-temp'), last = find(run, 'module-max-temp', run.endS), peer = find(run, 'peer-module-max-temp')
    const v = find(run, 'module-min-volt'), pv = find(run, 'peer-module-min-volt')
    if (!first || !last || !peer || !v || !pv) return null
    return {
      text: t('{place} içindeki {module}: en sıcak nokta {min} dakikada {from} °C’den {to} °C’ye çıktı; aynı raftaki diğer modüller {peers} °C’de.', {
        place: placeText(lang, { block: run.place.block, rack: run.place.rack }), module: t('Modül {n}', { n: run.place.module ?? 0 }),
        min: Math.round((last.tS - first.tS) / 60), from: number(first.value, 1, lang), to: number(last.value, 1, lang), peers: number(peer.value, 1, lang),
      }),
      stats: [
        { label: t('Raftaki diğer modüllerden fark'), value: `+${number(last.value - peer.value, 1, lang)}`, unit: '°C', refs: `${last.id} − ${peer.id}` },
        { label: t('Uyarı → kritik'), value: `${run.warnS !== null ? caseClock(run.warnS) : '—'} → ${run.criticalS !== null ? caseClock(run.criticalS) : '—'}`, unit: '', refs: t('Arıza başlangıcı {t}', { t: caseClock(run.onsetS) }) },
        { label: t('Modül gerilimi, diğerlerine göre'), value: number((v.value - pv.value) * 1000, 0, lang), unit: 'mV', refs: `${v.id} − ${pv.id}` },
      ],
      charts: [{
        title: t('Modül ile raftaki diğer modüllerin farkı'), unit: '°C', series: [{ label: t('Fark'), values: series.gap, color: 'var(--series-2)' }],
        min: 0, max: Math.max(CASE_LIMITS.moduleCritical + 2, Math.ceil(Math.max(...series.gap) + 1)), step: 2,
        refs: [{ value: CASE_LIMITS.moduleWarn, label: t('Uyarı') }, { value: CASE_LIMITS.moduleCritical, label: t('Kritik') }],
      }],
    }
  }
  if (run.id === 'B06') {
    const value = (signal: CaseSignal, tS = run.endS) => find(run, signal, tS)?.value ?? Number.NaN
    const ref = (signal: CaseSignal, tS = run.endS) => find(run, signal, tS)?.id ?? ''
    const runaway = run.runaway
    const module = placeText(lang, run.place)
    const clock = (tS: number | null | undefined) => (tS == null ? '—' : caseClock(tS))
    const lead = runaway?.runawayS != null && run.criticalS !== null ? runaway.runawayS - run.criticalS : null
    const tempMax = Math.max(50, Math.ceil((Math.max(...series.temp) * 1.1) / 50) * 50)
    const gasMax = Math.max(100, Math.ceil((Math.max(...series.h2, ...series.co) * 1.15) / 100) * 100)
    return {
      text: run.criticalS !== null
        ? t('{module}: modül {warn} itibarıyla diğerlerinden ısınmaya başladı (B01 uyarısı). Saat {vent} civarında hücre vent etti; {gas} saatinde raf yanındaki dedektör {h2} ppm hidrojen gördü, kabinin öbür ucundaki dedektör ve CO da yükseliyor. Söndürücü {agent}. Modül {temp} °C’de, komşu modüller henüz olağan. Runaway modeli hücrenin {runaway} civarında thermal runaway’e gireceğini ve bir saatte {modules} modüle yayılacağını gösteriyor.', {
          module, warn: clock(run.warnS), vent: clock(runaway?.ventS), gas: clock(run.criticalS), h2: number(value('h2'), 0, lang), temp: number(value('module-max-temp'), 0, lang),
          runaway: clock(runaway?.runawayS), modules: runaway?.modules60 ?? 0, agent: value('agent-released') ? t('boşaldı') : t('henüz boşalmadı'),
        })
        : run.advice.action === 'verify-gas'
          ? t('Raf yanındaki dedektör {h2} ppm hidrojen gösteriyor, ama öbür dedektör ve CO temiz havada ve hiçbir modül ısınmıyor. Dedektör kaymış olabilir.', { h2: number(value('h2'), 0, lang) })
          : t('Gaz yok; modüller olağan sıcaklıkta.'),
      stats: [
        { label: t('Gaz alarmı'), value: clock(run.criticalS), unit: '', refs: t('Vent {t}', { t: clock(runaway?.ventS) }) },
        { label: t('Runaway’e kalan süre (model)'), value: lead === null ? '—' : secondsText(lang, lead), unit: '', refs: `${ref('h2')}, ${ref('module-max-temp')}` },
        { label: t('Modül, diğerlerine göre'), value: `+${number(value('module-max-temp') - value('peer-module-max-temp'), 0, lang)}`, unit: '°C', refs: `${ref('module-max-temp')} − ${ref('peer-module-max-temp')}` },
        { label: t('Bir saatte yayılma (model)'), value: t('{m} modül', { m: runaway?.modules60 ?? 0 }), unit: '', refs: t('{r} raf · söndürme devrede', { r: runaway?.racks60 ?? 0 }) },
      ],
      charts: [
        {
          title: t('Modül en sıcak noktası: modül ve raftaki diğer modüller'), unit: '°C',
          series: [{ label: module, values: series.temp, color: 'var(--series-2)' }, { label: t('Diğer modüller'), values: series.peer, color: 'var(--series-1)' }],
          min: 0, max: tempMax, step: tempMax / 5, refs: [{ value: B06_MODEL.ventC, label: t('Vent') }],
        },
        {
          title: t('Gaz dedektörleri: hidrojen ve CO'), unit: 'ppm',
          series: [{ label: t('H₂, raf yanı'), values: series.h2, color: 'var(--series-2)' }, { label: t('H₂, öbür uç'), values: series.h2Far, color: 'var(--series-3)' }, { label: 'CO', values: series.co, color: 'var(--series-1)' }],
          min: 0, max: gasMax, step: gasMax / 5, digits: 0, refs: [{ value: ALARM_LIMITS.hydrogenPpm, label: t('Alarm') }],
        },
      ],
    }
  }
  if (run.id === 'B08') {
    const value = (signal: CaseSignal) => find(run, signal)?.value ?? Number.NaN
    const ref = (signal: CaseSignal) => find(run, signal)?.id ?? ''
    const excess = (value('aux-energy') / value('aux-expected') - 1) * 100
    const block = t('Blok {n}', { n: run.place.block })
    const scale = (values: number[], step: number) => Math.max(step, Math.ceil((Math.max(...values) * 1.15) / step) * step)
    const auxMax = scale([...series.measured, ...series.expected], 5), hvacMax = scale([...series.mine, ...series.peers], 2)
    return {
      text: t('Yardımcı sayaç bugün {aux} kWh okudu; ikiz aynı hava (en çok {peak} °C) ve aynı dispatch için {expected} kWh bekliyordu: %{excess} fazla. Fark bir blokta ({block}): soğutma ünitesi diğer bloklarla aynı ısıyı ({heat} kWh) taşıyor, ama {hvac} kWh çekiyor (diğerleri {peers} kWh). COP {cop}, diğerleri {peerCop}. Ünite set değerini tutuyor, bu yüzden alarm yok.', {
        aux: number(value('aux-energy'), 0, lang), peak: number(value('outdoor-peak'), 0, lang), expected: number(value('aux-expected'), 0, lang), excess: number(excess, 1, lang), block,
        heat: number(value('heat-removed'), 0, lang), hvac: number(value('hvac-energy'), 0, lang), peers: number(value('peer-hvac-energy'), 0, lang),
        cop: number(value('hvac-cop'), 2, lang), peerCop: number(value('peer-hvac-cop'), 2, lang),
      }),
      stats: [
        { label: t('İç tüketim, ikizin beklediğine göre'), value: `+${number(excess, 1, lang)}`, unit: '%', refs: `${ref('aux-energy')} / ${ref('aux-expected')}` },
        { label: t('{block} soğutma enerjisi, diğerlerine göre', { block }), value: `${number(value('hvac-energy') / value('peer-hvac-energy'), 1, lang)}×`, unit: '', refs: `${ref('hvac-energy')} / ${ref('peer-hvac-energy')}` },
        { label: t('COP, diğer bloklara göre'), value: `${number(value('hvac-cop'), 2, lang)} / ${number(value('peer-hvac-cop'), 2, lang)}`, unit: '', refs: `${ref('hvac-cop')}, ${ref('peer-hvac-cop')}` },
        { label: t('Ayda fazla tüketim'), value: number(run.lostMWh * 1000, 0, lang), unit: 'kWh', refs: `${ref('aux-energy')} − ${ref('aux-expected')}` },
      ],
      charts: [
        {
          title: t('İç tüketim: ölçülen ve ikizin beklediği'), unit: 'kW',
          series: [{ label: t('Ölçülen'), values: series.measured, color: 'var(--series-2)' }, { label: t('Beklenen'), values: series.expected, color: 'var(--series-1)' }],
          min: 0, max: auxMax, step: auxMax / 5, refs: [],
        },
        {
          title: t('Soğutma ünitesi gücü: {block} ve diğer bloklar', { block }), unit: 'kW',
          series: [{ label: block, values: series.mine, color: 'var(--series-2)' }, { label: t('Diğer bloklar'), values: series.peers, color: 'var(--series-1)' }],
          min: 0, max: hvacMax, step: hvacMax / 5, digits: 2, refs: [],
        },
      ],
    }
  }
  if (run.id === 'B07') {
    const value = (signal: CaseSignal) => find(run, signal)?.value ?? Number.NaN
    const ref = (signal: CaseSignal) => find(run, signal)?.id ?? ''
    const batch = run.batch?.id ?? '—'
    const mixed = find(run, 'mixed-batch-rate')?.at.block ?? 0
    const others = run.batch?.others ?? []
    const rate = (n: number) => number(n, 1, lang)
    const scale = (values: number[]) => Math.max(5, Math.ceil((Math.max(...values) * 1.15) / 5) * 5)
    const max = scale(Object.entries(series).filter(([key]) => !key.startsWith('mixed')).flatMap(([, values]) => values))
    const mixedMax = scale([...series.mixedBatch, ...series.mixedRest])
    return {
      text: t('Devreye almadan bu yana ({start} → {now}) {failed} modül zayıf hücreyle arızalandı; {inBatch} tanesi {batch} partisinden ({made} üretimi). Arıza oranı {batch} partisinde %{rate}, diğer partilerde %{rest}: {lift} kat. Arızalar {blocks} bloğa yayılmış; aynı havada duran iki partiden ({mixed}) yalnız {batch} arızalanıyor. Arızalar sıcaklıkla açıklanamıyor ve son aylarda hızlanıyor.', {
        start: caseMonth(0), now: caseMonth(run.endS), failed: run.faults?.length ?? 0, inBatch: Math.round(value('batch-failed')), batch, made: run.batch?.made ?? '',
        rate: rate(value('batch-rate')), rest: rate(value('rest-rate')), lift: number(value('batch-lift'), 0, lang), blocks: Math.round(value('batch-blocks')), mixed: t('Blok {n}', { n: mixed }),
      }),
      stats: [
        { label: t('Arıza oranı, diğer partilere göre'), value: `${number(value('batch-lift'), 0, lang)}×`, unit: '', refs: `${ref('batch-rate')} / ${ref('rest-rate')}` },
        { label: t('{batch} partisinde arızalı modül', { batch }), value: `${Math.round(value('batch-failed'))} / ${Math.round(value('batch-units'))}`, unit: '', refs: `${ref('batch-failed')}, ${ref('batch-units')}` },
        { label: t('Kural partiyi işaretledi'), value: run.warnS !== null ? caseMonth(run.warnS) : '—', unit: '', refs: t('Devreye alma {m}', { m: caseMonth(0) }) },
        { label: t('Aylık kayıp enerji'), value: number(run.lostMWh, 0, lang), unit: 'MWh', refs: ref('failed-racks') },
      ],
      charts: [
        {
          title: t('Arızalı modül oranı, partiye göre'), unit: '%',
          series: Object.keys(series).filter((key) => !key.startsWith('mixed')).map((id) => ({ label: id, values: series[id], color: id === batch ? 'var(--series-2)' : others.indexOf(id) === 0 ? 'var(--series-1)' : 'var(--series-3)' })),
          min: 0, max, step: max / 5, refs: [],
        },
        {
          title: t('{block}: aynı havada iki parti', { block: t('Blok {n}', { n: mixed }) }), unit: '%',
          series: [{ label: batch, values: series.mixedBatch, color: 'var(--series-2)' }, { label: run.batch?.mixedOther ?? t('Diğer parti'), values: series.mixedRest, color: 'var(--series-1)' }],
          min: 0, max: mixedMax, step: mixedMax / 5, refs: [],
        },
      ],
    }
  }
  if (run.id === 'B05') {
    const sink = find(run, 'pcs-sink', run.endS), peer = find(run, 'peer-pcs-sink'), request = find(run, 'pcs-power-request'), power = find(run, 'pcs-power')
    if (!sink || !peer || !request || !power) return null
    const cut = request.value ? (1 - power.value / request.value) * 100 : 0
    const pcs = t('PCS {n}', { n: run.place.block })
    const charging = run.share < 0
    return {
      text: cut > 0.5
        ? t('{pcs}: dışarısı {outdoor} °C iken fanlar durdu ({onset}) ve soğutucu sıcaklığı diğer PCS’lerden ayrıştı ({warn}). Soğutucu {sink} °C’ye çıktı, diğerleri {peers} °C’de. PCS {derate} °C’yi geçince kendi gücünü kıstı: blok {request} MW yerine {power} MW ile {mode}. Bloğun bataryası olağan.', {
          pcs, outdoor: number(run.ambientC, 0, lang), onset: caseClock(run.onsetS), warn: run.warnS !== null ? caseClock(run.warnS) : '—', sink: number(sink.value, 1, lang), peers: number(peer.value, 1, lang),
          derate: pcsDerateFromC, request: number(request.value, 2, lang), power: number(power.value, 2, lang), mode: charging ? t('şarj oluyor') : t('deşarj oluyor'),
        })
        : t('{pcs}: soğutucu sıcaklığı {sink} °C, diğer PCS’ler {peers} °C. Bu güçte henüz kısıt yok; tam güçte PCS gücünü kısacak.', { pcs, sink: number(sink.value, 1, lang), peers: number(peer.value, 1, lang) }),
      stats: [
        { label: charging ? t('PCS şarj gücü, talebe göre') : t('PCS deşarj gücü, talebe göre'), value: `−${number(cut, 0, lang)}`, unit: '%', refs: `${power.id} / ${request.id}` },
        { label: t('Soğutucu, diğer PCS’lere göre'), value: `+${number(sink.value - peer.value, 1, lang)}`, unit: '°C', refs: `${sink.id} − ${peer.id}` },
        { label: t('Uyarı'), value: run.warnS !== null ? caseClock(run.warnS) : '—', unit: '', refs: t('Fanlar durdu {t}', { t: caseClock(run.onsetS) }) },
        { label: t('Karar anına kadar kaybedilen enerji'), value: number(run.lostMWh * 1000, 0, lang), unit: 'kWh', refs: `${power.id}, ${request.id}` },
      ],
      charts: [
        {
          title: charging ? t('PCS şarj gücü: talep ve gerçekleşen') : t('PCS deşarj gücü: talep ve gerçekleşen'), unit: 'MW',
          series: [{ label: t('Talep'), values: series.request, color: 'var(--series-1)' }, { label: t('Gerçekleşen'), values: series.power, color: 'var(--series-2)' }],
          min: 0, max: Math.ceil(Math.max(...series.request) * 1.2 * 2) / 2, step: 0.5, digits: 2, refs: [],
        },
        {
          title: t('PCS soğutucu sıcaklığı: bu PCS ve diğerleri'), unit: '°C',
          series: [{ label: pcs, values: series.sink, color: 'var(--series-2)' }, { label: t('Diğer PCS’ler'), values: series.peerSink, color: 'var(--series-1)' }],
          min: 20, max: 100, step: 10, refs: [{ value: pcsDerateFromC, label: t('Derate başlar') }, { value: CASE_LIMITS.pcsCriticalC, label: t('Kritik') }],
        },
      ],
    }
  }
  if (run.id === 'B04') {
    const value = (signal: CaseSignal) => find(run, signal)?.value ?? Number.NaN
    const ref = (signal: CaseSignal) => find(run, signal)?.id ?? ''
    const drop = (1 - value('discharge-energy') / value('discharge-energy-before')) * 100
    const shorter = (value('discharge-hours-before') - value('discharge-hours')) * 60
    const top = Math.max(...series.energyBefore)
    return {
      text: t('Tesis bu ay geçen yılın aynı ayından {lost} MWh az verdi. Aynı tam deşarj (%100’den, {power} MW) geçen yıl {before} MWh veriyordu, bu yıl {now} MWh veriyor ve {min} dakika erken bitiyor. Enerji %{drop} düştü; SOH da aynı oranda düştü (%{sb} → %{sn}).', {
        lost: number(run.lostMWh, 0, lang), power: number(value('discharge-power'), 1, lang), before: number(value('discharge-energy-before'), 2, lang), now: number(value('discharge-energy'), 2, lang),
        min: number(shorter, 0, lang), drop: number(drop, 1, lang), sb: number(value('soh-before'), 1, lang), sn: number(value('soh'), 1, lang),
      }),
      stats: [
        { label: t('Tam deşarj enerjisi, geçen yıla göre'), value: `−${number(drop, 1, lang)}`, unit: '%', refs: `${ref('discharge-energy')} / ${ref('discharge-energy-before')}` },
        { label: t('Aylık kayıp enerji'), value: number(run.lostMWh, 0, lang), unit: 'MWh', refs: `${ref('discharge-energy-before')} − ${ref('discharge-energy')} · ${ref('duty-cycles')}` },
        { label: t('SOH, beklenen eğriye göre'), value: `−${number(value('soh-expected') - value('soh'), 1, lang)}`, unit: t('puan'), refs: `${ref('soh-expected')} − ${ref('soh')}` },
        { label: t('Deşarj süresi kısaldı'), value: `−${number(shorter, 0, lang)}`, unit: t('dk'), refs: `${ref('discharge-hours-before')} − ${ref('discharge-hours')}` },
      ],
      charts: [
        {
          title: t('Tam deşarjda verilen enerji: geçen yıl ve bu yıl'), unit: 'MWh',
          series: [{ label: t('Bu yıl'), values: series.energy, color: 'var(--series-2)' }, { label: t('Geçen yıl'), values: series.energyBefore, color: 'var(--series-1)' }],
          min: 0, max: Math.ceil((top * 1.1) / 5) * 5, step: 5, digits: 2, refs: [],
        },
        {
          title: t('Tesis gücü: geçen yıl ve bu yıl'), unit: 'MW',
          series: [{ label: t('Bu yıl'), values: series.power, color: 'var(--series-2)' }, { label: t('Geçen yıl'), values: series.powerBefore, color: 'var(--series-1)' }],
          min: 0, max: Math.ceil(Math.max(...series.powerBefore) * 1.25), step: 1, digits: 2, refs: [],
        },
      ],
    }
  }
  if (run.id === 'B03') {
    const start = find(run, 'module-min-volt', 0), startPeer = find(run, 'peer-module-min-volt', 0)
    const seen = run.readings.filter((r) => r.signal === 'module-min-volt').at(-1), seenPeer = run.readings.filter((r) => r.signal === 'peer-module-min-volt').at(-1)
    const soc = find(run, 'rack-soc'), current = find(run, 'rack-current'), peerSoc = find(run, 'peer-rack-soc')
    if (!start || !startPeer || !seen || !seenPeer || !soc || !current || !peerSoc) return null
    const mv = (value: number) => number(value * 1000, 0, lang)
    const rack = placeText(lang, { block: run.place.block, rack: run.place.rack })
    const cutoff = run.sim.plant.cell.useMinV
    return {
      text: run.criticalS !== null
        ? t('{rack} · deşarj başlangıcı {start}, güç %{power}. {module} en düşük hücre gerilimiyle başta diğer modüllerden yalnız {from} mV aşağıdaydı; raf doluluğu %{soc} iken fark {to} mV oldu ({warn}). Saat {stop}: hücre {cut} V alt sınırına indi ve BMS rafı durdurdu. Bloktaki diğer raflar deşarja devam etti (şimdi %{peers} dolu).', {
          rack, start: caseClock(0), power: Math.round(run.share * 100), module: t('Modül {n}', { n: run.place.module ?? 0 }), from: mv(startPeer.value - start.value),
          soc: number(soc.value, 0, lang), to: mv(seenPeer.value - seen.value), warn: run.warnS !== null ? caseClock(run.warnS) : '—', stop: caseClock(run.criticalS), cut: number(cutoff, 1, lang), peers: number(peerSoc.value, 0, lang),
        })
        : t('{rack}: {module} en düşük hücre gerilimiyle diğer modüllerden {to} mV aşağıda; raf deşarjın sonuna kadar çalıştı.', { rack, module: t('Modül {n}', { n: run.place.module ?? 0 }), to: mv(seenPeer.value - seen.value) }),
      stats: [
        { label: t('Uyarı anında fark'), value: `−${mv(seenPeer.value - seen.value)}`, unit: 'mV', refs: `${seen.id} − ${seenPeer.id}` },
        { label: t('Deşarj başında fark'), value: `−${mv(startPeer.value - start.value)}`, unit: 'mV', refs: `${start.id} − ${startPeer.id}` },
        { label: t('Raf erken durdu'), value: run.criticalS !== null ? caseClock(run.criticalS) : '—', unit: '', refs: `${current.id}, ${peerSoc.id}` },
        { label: t('Karar anına kadar kaybedilen enerji'), value: number(run.lostMWh * 1000, 0, lang), unit: 'kWh', refs: `${current.id}` },
      ],
      charts: [
        {
          title: t('En düşük hücre gerilimi: modül ve raftaki diğer modüller'), unit: 'V',
          series: [{ label: t('Modül {n}', { n: run.place.module ?? 0 }), values: series.volt, color: 'var(--series-2)' }, { label: t('Diğer modüller'), values: series.peerVolt, color: 'var(--series-1)' }],
          min: 2.7, max: 3.4, step: 0.1, digits: 3, refs: [{ value: cutoff, label: t('BMS alt sınırı') }],
        },
        {
          title: t('Raf akımı: raf ve bloktaki diğer raflar'), unit: 'A',
          series: [{ label: rack, values: series.current, color: 'var(--series-2)' }, { label: t('Diğer raflar'), values: series.peerCurrent, color: 'var(--series-1)' }],
          min: 0, max: Math.ceil((Math.max(...series.peerCurrent, ...series.current) * 1.2) / 50) * 50, step: 50, digits: 0, refs: [],
        },
      ],
    }
  }
  const charging = run.share < 0
  const request = find(run, 'block-power-request', run.endS), power = find(run, 'block-power', run.endS)
  const temp = find(run, 'block-max-temp', run.endS), peer = find(run, 'peer-block-max-temp', run.endS), limited = find(run, 'block-temp-limited-racks', run.endS)
  if (!request || !power || !temp || !peer || !limited) return null
  const cut = Math.abs(request.value) ? (1 - Math.abs(power.value) / Math.abs(request.value)) * 100 : 0
  const top = Math.max(...series.request, ...series.power)
  return {
    text: t('{block}: dışarısı {outdoor} °C iken soğutma ünitesi durdu ({onset}). Bloğun en sıcak hücresi {temp} °C’ye çıktı, diğer bloklar {peers} °C’de. BMS bloğun raflarını sıcaklıktan kısmaya başladı ({warn}, {racks} raf); blok {request} MW yerine {power} MW ile {mode}.', {
      block: placeText(lang, run.place), outdoor: number(run.ambientC, 0, lang), onset: caseClock(run.onsetS), temp: number(temp.value, 1, lang), peers: number(peer.value, 1, lang),
      warn: run.warnS !== null ? caseClock(run.warnS) : '—', racks: Math.round(limited.value),
      request: number(Math.abs(request.value), 2, lang), power: number(Math.abs(power.value), 2, lang), mode: charging ? t('şarj oluyor') : t('deşarj oluyor'),
    }),
    stats: [
      { label: charging ? t('Blok şarj gücü, talebe göre') : t('Blok deşarj gücü, talebe göre'), value: `−${number(cut, 0, lang)}`, unit: '%', refs: `${power.id} / ${request.id}` },
      { label: t('Güç kısıtı başladı'), value: run.warnS !== null ? caseClock(run.warnS) : '—', unit: '', refs: t('HVAC durdu {t}', { t: caseClock(run.onsetS) }) },
      { label: t('Blok en sıcak hücre, diğer bloklara göre'), value: `+${number(temp.value - peer.value, 1, lang)}`, unit: '°C', refs: `${temp.id} − ${peer.id}` },
      { label: t('Karar anına kadar kaybedilen enerji'), value: number(run.lostMWh * 1000, 0, lang), unit: 'kWh', refs: `${power.id}, ${request.id}` },
    ],
    charts: [
      {
        title: charging ? t('Blok şarj gücü: talep ve gerçekleşen') : t('Blok deşarj gücü: talep ve gerçekleşen'), unit: 'MW',
        series: [{ label: t('Talep'), values: series.request, color: 'var(--series-1)' }, { label: t('Gerçekleşen'), values: series.power, color: 'var(--series-2)' }],
        min: 0, max: Math.ceil(top * 1.2 * 2) / 2, step: 0.5, refs: [],
      },
      {
        title: t('En sıcak hücre: blok ve diğer bloklar'), unit: '°C',
        series: [{ label: placeText(lang, run.place), values: series.temp, color: 'var(--series-2)' }, { label: t('Diğer bloklar'), values: series.peerTemp, color: 'var(--series-1)' }],
        min: 20, max: Math.max(B02_CRITICAL_C + 2, Math.ceil(Math.max(...series.temp) + 2)), step: 5,
        refs: [{ value: derateFromC(charging), label: t('BMS kısıtı') }, { value: B02_CRITICAL_C, label: t('Kritik') }],
      },
    ],
  }
}

/** A check as an engineer would say it. */
export function checkText(lang: Language, check: CaseCheck, id: CaseId) {
  const t = words(lang)
  const yes = check.holds
  switch (check.kind) {
    case 'local':
      if (id === 'B06') return { q: t('Kaynak tek modül mü?'), a: yes ? t('Evet. Yalnız bu modül ısınıyor; diğer modüller ve komşuları olağan.') : t('Hayır. Isınan modül yok ya da birden çok modül ısınıyor.') }
      if (id === 'B08') return { q: t('Fazla tüketim tek blokta mı?'), a: yes ? t('Evet. Bu bloğun soğutma ünitesi diğerlerinden çok daha fazla enerji çekiyor.') : t('Hayır. Blokların soğutma enerjisi birbirine yakın.') }
      if (id === 'B05') return { q: t('Tek PCS mi?'), a: yes ? t('Evet. Diğer PCS’ler aynı havada birlikte ve tam güçte; sorun hava değil, bu PCS.') : t('Hayır. Bütün PCS’ler birlikte ısınıyor; sıcak havada datasheet’teki ortak derate olabilir.') }
      if (id === 'B03') return { q: t('Düşüş tek modülde mi?'), a: yes ? t('Evet. Komşu modül ve raftaki diğer modüller birlikte; yalnız bu modül aşağıda.') : t('Hayır. Komşu modül de düşük; raf düzeyinde bir neden (bağlantı, ölçüm kartı) aranmalı.') }
      return { q: t('Isınma tek modülde mi?'), a: yes ? t('Evet. Komşu modüller ve raftaki diğerleri olağan sıcaklıkta.') : t('Hayır. Komşu modüller de ısınıyor; ısı modülün dışından geliyor olabilir.') }
    case 'cooling':
      if (id === 'B08') return { q: t('Ünite verimsiz mi çalışıyor?'), a: yes ? t('Evet. Taşıdığı her kWh ısı için diğerlerinden çok daha fazla elektrik çekiyor (COP düşük): kirli kondenser, eksik soğutucu akışkan ya da fan arızası.') : t('Hayır. COP diğer bloklarla aynı.') }
      if (id === 'B05') return { q: t('PCS soğutması mı?'), a: yes ? t('Evet. Bu PCS kaybettiği her kilovat için diğerlerinden çok daha fazla ısınıyor; fan, filtre ya da hava yolu tıkalı.') : t('Hayır. Bu PCS kilovat başına diğerleri kadar ısınıyor.') }
      if (id === 'B02') return { q: t('Soğutma ünitesi çalışıyor mu?'), a: yes ? t('Hayır. Bloğun soğutma beslemesi set değerinin çok üzerinde, diğer blokların beslemesi normal.') : t('Evet. Bloğun beslemesi diğer bloklarla aynı.') }
      return { q: t('Raf soğutması mı?'), a: yes ? t('Evet. Raf soğutması bloktaki diğer raflardan sıcak.') : t('Hayır. Raf soğutması bloktaki diğer raflarla aynı.') }
    case 'load':
      if (id === 'B08') return { q: t('Blok daha çok ısı mı üretiyor?'), a: yes ? t('Evet. Bloğun taşıdığı ısı diğerlerinden fazla; hücreler, kapı ya da yalıtım incelenmeli.') : t('Hayır. Blok diğerleriyle aynı ısıyı taşıyor; fazla elektrik ünitenin kendisinden.') }
      if (id === 'B05') return { q: t('PCS fazla mı kayıp üretiyor?'), a: yes ? t('Evet. Gücüne göre kaybı diğerlerinden yüksek; güç elektroniği incelenmeli.') : t('Hayır. Gücüne göre kaybı diğerleriyle aynı; ısı fazla üretilmiyor, atılamıyor.') }
      return { q: t('Raf fazla mı yükleniyor?'), a: yes ? t('Evet. Raf akımı bloktaki diğer raflardan yüksek.') : t('Hayır. Raf akımı diğer raflarla aynı.') }
    case 'block-wide': return { q: t('Kısıt bütün blokta mı?'), a: yes ? t('Evet. Bloğun neredeyse bütün rafları sıcaklık nedeniyle kısılıyor; tek bir raf ya da modül arızası değil.') : t('Hayır. Kısıt birkaç rafta; raf ya da modül düzeyinde incelenmeli.') }
    case 'site': return { q: t('Diğer bloklar etkileniyor mu?'), a: yes ? t('Hayır. Diğer bloklar olağan sıcaklıkta ve tam akımda; sorun hava ya da şebeke değil, bu bloğa özgü.') : t('Evet. Diğer bloklar da ısınıyor ya da kısılıyor; saha genelinde bir neden aranmalı.') }
    case 'imbalance': return { q: t('Dengeleme (balancing) düzeltir mi?'), a: yes ? t('Olabilir. Modül deşarjın başında da diğerlerinden düşüktü; hücreler dengesiz, önce dengeleme denenmeli.') : t('Hayır. Deşarjın başında modül diğerleriyle birlikteydi; fark doluluk azaldıkça açıldı. Hücre kapasitesini kaybetmiş, dengeleme kapasiteyi geri vermez.') }
    case 'battery': return { q: t('Batarya mı kısıyor?'), a: yes ? t('Evet. Bloğun hücreleri sıcak ya da raflar sıcaklıktan kısılıyor; B02 gibi incelenmeli.') : t('Hayır. Bloğun hücreleri olağan ve hiçbir raf kısılmıyor; kısıtı PCS kendisi koyuyor.') }
    case 'capacity': return { q: t('Düşüş kapasiteden mi?'), a: yes ? t('Evet. Bir deşarjın enerjisi SOH ile aynı oranda düştü; hücreler kapasite kaybetmiş.') : t('Hayır. Enerji SOH’den farklı oranda düştü; başka bir neden aranmalı.') }
    case 'dispatch':
      if (id === 'B08') return { q: t('Tesis daha çok mu çalıştı?'), a: yes ? t('Evet. Deşarj edilen enerji programın üzerinde; daha çok çevrim daha çok ısı ve soğutma demek.') : t('Hayır. Tesis programdaki enerjiyi deşarj etti; iç tüketimin oranı yükseldi, iş miktarı değil.') }
      return { q: t('EMS daha az mı istedi?'), a: yes ? t('Evet. Talep ya da doluluk aralığı değişmiş; önce EMS ayarları incelenmeli.') : t('Hayır. İki deşarj da %100’den aynı güçle başladı; bu yılki yalnız daha erken bitti.') }
    case 'early-rack': return { q: t('Erken duran raf var mı?'), a: yes ? t('Evet. Bazı raflar diğerlerinden önce durdu; B03 gibi incelenmeli.') : t('Hayır. Raflar birlikte durdu; zayıf bir modülün rafı erken kesmesi (B03) yok.') }
    case 'ageing-rate': return {
      q: t('Yaşlanma beklenenden hızlı mı?'),
      a: yes ? t('Evet. SOH, garanti varsayımındaki çalışma düzeninin (günde {c} çevrim, {t} °C hücre) verdiği eğrinin altında. Tesis daha sık çevrim yapıyor ve hücreleri daha sıcak.', { c: number(TYPICAL_DUTY.cyclesPerDay, 0, lang), t: number(TYPICAL_DUTY.cellTempC, 0, lang) })
        : t('Hayır. SOH beklenen eğride; düşüş olağan yaşlanma.'),
    }
    case 'short': return { q: t('Hücrede iç kısa devre izi var mı?'), a: yes ? t('Evet. Modülün en düşük hücre gerilimi diğerlerinden aşağıda ve modül dakikalardır ısınıyordu; kısa devre hücreyi hem ısıtıp hem boşaltıyor.') : t('Hayır. Modülün gerilimi diğerleriyle aynı.') }
    case 'suppression': return { q: t('Söndürücü boşaldı mı?'), a: yes ? t('Evet. Gaz alarmından sonra söndürücü boşaldı; raftan rafa yayılmayı durdurur, ama modülün içine ulaşamaz.') : t('Hayır. Söndürücü boşalmadı; yayılma raftan rafa sürebilir.') }
    case 'weather': return { q: t('Hava mı açıklıyor?'), a: yes ? t('Evet. Ölçülen tüketim ikizin bu hava ve bu dispatch için beklediğine yakın; sıcak gün daha çok soğutma ister.') : t('Hayır. İkiz aynı havayı ve aynı dispatch’i hesaba katıyor; tüketim yine de beklenenin üzerinde.') }
    case 'setpoint': return { q: t('Set değeri değişmiş mi?'), a: yes ? t('Evet. Bloğun HVAC set değeri diğerlerinden düşük; daha soğuk tutmak daha çok enerji ister.') : t('Hayır. Bütün blokların HVAC set değeri aynı.') }
    case 'batch': return { q: t('Bir parti öne çıkıyor mu?'), a: yes ? t('Evet. Partinin arıza oranı diğer partilerin en az {k} katı ve yeterince arıza var; tesadüf olma olasılığı düşük.', { k: CASE_LIMITS.batchLift }) : t('Hayır. Arızalar partiler arasında benzer oranda; partiye özgü bir neden görünmüyor.') }
    case 'spread':
      if (id === 'B06') return { q: t('Komşu modüllere geçti mi?'), a: yes ? t('Evet. Komşu modül de ısınıyor; yayılma başladı.') : t('Henüz hayır. Komşu modüller olağan sıcaklıkta; kaynak tek modül.') }
      return { q: t('Arızalar birden çok bloğa yayılmış mı?'), a: yes ? t('Evet. Partinin arızaları farklı bloklarda, farklı HVAC ve beslemelerle; tek bir bloğun koşulu açıklamaz.') : t('Hayır. Arızalar tek blokta; partiler blokları kurulum sırasıyla doldurduğu için neden blok da olabilir.') }
    case 'same-air': return { q: t('Aynı havadaki diğer parti de arızalanıyor mu?'), a: yes ? t('Hayır. Aynı blokta, aynı soğutmayla duran diğer partinin modülleri sağlam; fark partide.') : t('Karşılaştırılamıyor ya da diğer parti de arızalanıyor; blok koşulu dışlanamaz.') }
    case 'trend': return { q: t('Arızalar hızlanıyor mu?'), a: yes ? t('Evet. Son altı ayda önceki altı aydan fazla arıza var; parti yaşlandıkça artıyor (wear-out), daha fazlası beklenmeli.') : t('Hayır. Arızalar hızlanmıyor; erken dönem arızası ya da tek seferlik bir olay olabilir.') }
    case 'thermal':
      if (id === 'B07') return { q: t('Sıcaklık açıklıyor mu?'), a: yes ? t('Evet. Partinin modülleri daha sıcak çalışıyor ve fark sıcaklıktan beklenenle uyumlu; önce o bloğun soğutması incelenmeli.') : t('Hayır. Arızalı modüller biraz daha sıcak, ama sıcaklık oran farkının ancak küçük bir kısmını açıklar.') }
      if (id === 'B04') return { q: t('Sıcaklık kısıtı var mı?'), a: yes ? t('Evet. Raflar sıcaklıktan kısıldı; soğutma B02 gibi incelenmeli.') : t('Hayır. Deşarj boyunca hiçbir raf sıcaklıktan kısılmadı; B02’deki gibi bir soğutma sorunu yok.') }
      return { q: t('Modül ısınıyor mu?'), a: yes ? t('Evet. Modül diğerlerinden sıcak; iç kısa devre ya da gevşek bağlantı da olabilir, B01 gibi incelenmeli.') : t('Hayır. Modül diğerleriyle aynı sıcaklıkta; iç kısa devre ya da gevşek bağlantı ısısı yok.') }
    case 'sensor':
      if (id === 'B06') return { q: t('Dedektör hatası olabilir mi?'), a: yes ? t('Olabilir. Yalnız bir dedektör yüksek; öbür dedektör, CO ve modül sıcaklıkları olağan. Yine de kabine girmeden uzaktan doğrulanmalı.') : t('Hayır. İki dedektör ve CO birlikte yükseliyor ve bir modül ısınıyor; gaz gerçek.') }
      if (id === 'B05') return { q: t('Sensör hatası olabilir mi?'), a: yes ? t('Olabilir. Soğutucu sıcaklığı bir anda sıçradı; sensör ve bağlantısı kontrol edilmeli.') : t('Düşük olasılık. Soğutucu adım adım ısındı ve PCS gücünü bu sıcaklıkla kıstı.') }
      if (id === 'B03') return { q: t('Sensör hatası olabilir mi?'), a: yes ? t('Olabilir. Gerilim bir anda sıçradı; ölçüm kartı ve kablosu kontrol edilmeli.') : t('Düşük olasılık. Gerilim adım adım düştü ve BMS rafı bu gerilimle durdurdu; raf akımı sıfıra indi.') }
      if (id === 'B02') return { q: t('Sensör hatası olabilir mi?'), a: yes ? t('Olabilir. Sıcaklık bir anda sıçradı ve soğutma beslemesinde iz yok.') : t('Düşük olasılık. Hücreler soğutma beslemesiyle birlikte adım adım ısınıyor ve bütün raflar aynı şeyi gösteriyor.') }
      return { q: t('Sensör hatası olabilir mi?'), a: yes ? t('Olabilir. Değer bir anda sıçradı ve gerilimde iz yok.') : t('Düşük olasılık. Sıcaklık adım adım yükseliyor ve modül gerilimi komşularından düşük; bu gerçek bir ısı kaynağının izi.') }
  }
}

/** What the rules found and what they advise, with the team it goes to. */
export function caseAdvice(lang: Language, run: CaseResult) {
  const t = words(lang)
  const { level, action, queue, notifyShift } = run.advice
  const cite = (kind: CaseCheck['kind']) => run.checks.find((check) => check.kind === kind)?.refs.join(', ') ?? ''
  let finding: string
  let step: string
  if (action === 'isolate-rack') {
    const unit = t('Modül {n}', { n: run.place.module ?? 0 }), rack = t('Raf {n}', { n: run.place.rack ?? 0 })
    finding = t('Isı kaynağı modülün içinde ({module}). Komşu modüller ({local}), raf soğutması ({cooling}) ve raf akımı ({load}) olağan. Sıcaklık adım adım yükseliyor ve modül gerilimi düşük ({sensor}); bu bir sensör hatası değil, gerçek ısınma. Modül içinde iç kısa devre başlangıcı olabilir.',
      { module: unit, local: cite('local'), cooling: cite('cooling'), load: cite('load'), sensor: cite('sensor') })
    step = t('Rafı DC anahtarından devreden alın ({rack}) ve modülü değişim için işaretleyin ({module}). Rafı açmadan önce modül sıcaklığının düştüğünü izleyin; modül değişmeden rafı tekrar devreye almayın.', { rack, module: unit })
  } else if (action === 'repair-hvac') {
    const block = placeText(lang, run.place)
    finding = t('Gücü BMS kıstı, çünkü bloğun hücreleri {derate} °C’yi geçti ({blockWide}). Isınmanın nedeni soğutma: ünite çalışmıyor, besleme set değerinin üzerinde ({cooling}). Diğer bloklar olağan ({site}); sorun modüllerde değil, bu bloğun soğutmasında. Dışarısı {outdoor} °C ({outdoorRef}).', {
      derate: derateFromC(run.share < 0), blockWide: cite('block-wide'), cooling: cite('cooling'), site: cite('site'), outdoor: number(run.ambientC, 0, lang), outdoorRef: find(run, 'outdoor-temp')?.id ?? '',
    })
    step = t('HVAC ekibini gönderin ({block}): kompresör, fanlar, güç beslemesi ve alarm geçmişi. Ünite onarılana kadar bloğun güç payını düşürün ya da bloğu programdan çıkarın; vardiya amiri dağıtım programını güncellesin. Hücreler {critical} °C’ye yaklaşırsa bloğu devreden alın.', { block, critical: B02_CRITICAL_C })
  } else if (action === 'service-pcs') {
    const pcs = t('PCS {n}', { n: run.place.block })
    finding = run.advice.notifyShift
      ? t('{pcs} kendi gücünü sıcaklıktan kısıyor: soğutucusu diğer PCS’lerden sıcak ({local}) ve kaybettiği her kilovat için daha fazla ısınıyor ({cooling}). Kaybı gücüne göre olağan ({load}), bloğun bataryası olağan ({battery}). Isı fazla üretilmiyor, atılamıyor: fan, filtre ya da hava yolu.', { pcs, local: cite('local'), cooling: cite('cooling'), load: cite('load'), battery: cite('battery') })
      : t('{pcs} diğerlerinden sıcak çalışıyor ({local}) ve kaybettiği her kilovat için daha fazla ısınıyor ({cooling}). Bu güçte henüz kısıt yok; tam güçte ya da sıcak günde gücünü kısacak.', { pcs, local: cite('local'), cooling: cite('cooling') })
    step = t('PCS servisini gönderin ({pcs}): fanlar (akım ve devir), hava filtreleri, giriş ve çıkış menfezleri, soğutucu kanatları. Servise kadar EMS bu PCS’in payını diğer bloklara kaydırabilir; diğerlerinin payı yoksa vardiya amiri dağıtım programını günceller. Soğutucu {critical} °C’ye yaklaşırsa PCS’i devreden alın.', { pcs, critical: CASE_LIMITS.pcsCriticalC })
  } else if (action === 'emergency-isolate') {
    const block = t('Blok {n}', { n: run.place.block })
    finding = t('Gaz gerçek ({sensor}): {module} içinde bir hücre vent etti. Kaynak tek modül ({local}), hücrede iç kısa devre izi var ({short}) ve komşu modüllere henüz geçmedi ({spread}). Söndürücü {agent} ({suppression}). İç kısa devre akımı kesilse de sürer; hücre birkaç dakika içinde thermal runaway’e girebilir.', {
      sensor: cite('sensor'), module: placeText(lang, run.place), local: cite('local'), short: cite('short'), spread: cite('spread'), suppression: cite('suppression'),
      agent: run.checks.find((check) => check.kind === 'suppression')?.holds ? t('boşaldı') : t('boşalmadı'),
    })
    step = t('Vardiya amiri tesisin acil durum planını hemen başlatsın: {block} PCS’ini durdurun ve DC kesicilerini açın, bloğa kimseyi yaklaştırmayın ve kapıları açmayın, itfaiyeyi arayın ve onlara bloğu, gaz değerlerini ve söndürücü durumunu verin. Havalandırma ve basınç tahliye panelleri tasarıma göre çalışsın; gazı tutuşturabilecek kıvılcım kaynaklarını uzak tutun. Diğer blokları izleyin, gerekirse onları da durdurun. Blok soğuyup gaz temizlenmeden ve üreticinin prosedürü uygulanmadan içeri girilmez.', { block })
  } else if (action === 'verify-gas') {
    finding = t('Yalnız bir dedektör yüksek okuyor ({sensor}); öbür dedektör ve CO temiz, hiçbir modül ısınmıyor ({local}). Dedektör kayması (drift) olası, ama gaz yine de gerçek kabul edilir, ta ki doğrulanana kadar.', { sensor: cite('sensor'), local: cite('local') })
    step = t('Kabine girmeyin. Vardiya amiri bloğun gücünü düşürsün; ölçüm ekibi dedektörü uzaktan kontrol etsin (arıza kodu, son kalibrasyon, ikinci dedektörle karşılaştırma) ve gerekirse taşınabilir dedektörle kapı dışından ölçsün. Doğrulanana kadar söndürme ve havalandırma otomatikte kalsın.')
  } else if (action === 'service-hvac') {
    const block = t('Blok {n}', { n: run.place.block })
    finding = t('{block} soğutma ünitesi verimsiz çalışıyor: diğer bloklarla aynı ısıyı taşıyor ({load}), ama çok daha fazla elektrik çekiyor ({local}) ve COP’si düşük ({cooling}). Set değeri aynı ({setpoint}), tesis programdaki enerjiyi verdi ({dispatch}). Fark havadan da gelmiyor ({weather}): ikiz aynı havayı hesaba katıyor. Ünite set değerini tuttuğu için alarm vermiyor.', {
      block, load: cite('load'), local: cite('local'), cooling: cite('cooling'), setpoint: cite('setpoint'), dispatch: cite('dispatch'), weather: cite('weather'),
    })
    step = t('HVAC bakım ekibini gönderin ({block}): kondenser serpantinini temizleyin, soğutucu akışkan basınçlarını ve şarjını, kondenser fanlarını ve hava girişini kontrol edin. Servisten sonra ünitenin çektiği gücü bir gün izleyin; COP diğer bloklara dönmeli. Kirli kondenser sıcak günde kapasiteyi de düşürür, bu yüzden yaz zirvesinden önce yapın.', { block })
  } else if (action === 'contain-batch' || action === 'inspect-block') {
    const value = (signal: CaseSignal) => find(run, signal)?.value ?? Number.NaN
    const batch = run.batch?.id ?? '—'
    if (action === 'contain-batch') {
      finding = t('Arızalar {batch} partisinde toplanıyor ({batchRef}): oran diğer partilerin {lift} katı. Birden çok bloğa yayılmış ({spread}) ve aynı havadaki diğer parti sağlam ({sameAir}); neden saha değil. Sıcaklık bu farkı açıklamıyor ({thermal}) ve arızalar hızlanıyor ({trend}). Partide bir malzeme ya da üretim adımı sorunu olası.', {
        batch, batchRef: cite('batch'), lift: number(value('batch-lift'), 0, lang), spread: cite('spread'), sameAir: cite('same-air'), thermal: cite('thermal'), trend: cite('trend'),
      })
      step = t('Kayıtlar › Kök neden sayfasından {batch} için sınırlama adımlarını açın: depodaki yedek {batch} modüllerini bekletin (hold), sahadaki {n} modülün deşarj sonu gerilimlerini ve kapasitesini kontrol edin (inspect). Üreticiye garanti talebi açın: parti numarası, arızalı modüllerin seri numaraları ve arıza tarihleri ile değişen modüllerin arıza analizini isteyin. Değişimde başka partiden modül kullanın; arızalar hızlandığı için değişimleri planlı bakıma toplayın.', { batch, n: Math.round(value('batch-units')) })
    } else {
      finding = t('{batch} partisinde arıza fazla ({batchRef}), ama arızalar tek blokta ({spread}) ya da sıcaklık farkı açıklayabiliyor ({thermal}). Partiler blokları kurulum sırasıyla doldurduğu için neden partinin değil, bloğun koşulu olabilir.', { batch, batchRef: cite('batch'), spread: cite('spread'), thermal: cite('thermal') })
      step = t('Garanti talebinden önce bloğun soğutmasını, hücre sıcaklıklarını ve ortamını inceleyin. Blok olağansa partiyi Kayıtlar › Kök neden sayfasından inceleme adımıyla izlemeye alın.')
    }
  } else if (action === 'capacity-test') {
    const value = (signal: CaseSignal) => find(run, signal)?.value ?? Number.NaN
    finding = t('Tesis daha az enerji veriyor, çünkü hücreler kapasite kaybetti: bir deşarjın enerjisi SOH ile aynı oranda düştü ({capacity}). EMS aynı gücü istedi ({dispatch}), raflar birlikte durdu ({early}) ve sıcaklık kısıtı yok ({thermal}). SOH beklenen eğrinin altında ({rate}): tesis günde {c} çevrim yapıyor ve hücreler ortalama {t} °C; garanti varsayımı günde {wc} çevrim ve {wt} °C.', {
      capacity: cite('capacity'), dispatch: cite('dispatch'), early: cite('early-rack'), thermal: cite('thermal'), rate: cite('ageing-rate'),
      c: number(value('duty-cycles'), 1, lang), t: number(value('duty-cell-temp'), 0, lang), wc: number(TYPICAL_DUTY.cyclesPerDay, 0, lang), wt: number(TYPICAL_DUTY.cellTempC, 0, lang),
    })
    step = t('Varlık yönetimi bir kapasite testi planlasın ve SOH’yi doğrulasın. EMS’teki kullanılabilir enerjiyi ve aylık üretim tahminini yeni kapasiteye göre güncelleyin. Garanti şartlarını (yıllık çevrim ve enerji sınırı, sıcaklık aralığı) bu çalışma düzeniyle karşılaştırın; sıcaklık için soğutma set değerini, çevrim için dağıtım programını gözden geçirin. Kapasite ilavesi (augmentation) planını bu hızla yeniden hesaplayın.')
  } else if (action === 'replace-module') {
    const unit = t('Modül {n}', { n: run.place.module ?? 0 }), rack = placeText(lang, { block: run.place.block, rack: run.place.rack })
    finding = t('{module} içinde kapasitesini kaybetmiş (yaşlanmış) bir hücre var: deşarjın başında diğer modüllerle birlikteydi, doluluk azaldıkça diğerlerinden önce düştü ({imbalance}). Düşüş tek modülde ({local}), modül ısınmıyor ({thermal}) ve BMS rafı bu gerilimle durdurdu ({sensor}). Dengeleme kayıp kapasiteyi geri vermez.',
      { module: unit, imbalance: cite('imbalance'), local: cite('local'), thermal: cite('thermal'), sensor: cite('sensor') })
    step = t('Modülü ({module}) bir sonraki planlı bakımda değiştirin; garanti için modülün kapasite testini isteyin. O zamana kadar {rack} her derin deşarjda erken duracak: vardiya amiri EMS’te bu raf için kullanılabilir enerjiyi düşürsün ya da tesisin alt doluluk sınırını yükseltsin. Modül ısınmaya başlarsa rafı devreden alın.', { module: unit, rack })
  } else {
    finding = level === null ? t('Belirgin bir sapma yok.') : t('Nedeni net değil; ilgili ekip incelemeli.')
    step = t('İzlemeye devam edin.')
  }
  return { finding, step, queue: queueText(lang, queue), level, notifyShift, shift: shiftText(lang, run) }
}
/** Who hears of the case at once, and why. */
export function shiftText(lang: Language, run: CaseResult) {
  const t = words(lang)
  if (run.id === 'B06') return { label: t('Vardiya amiri'), text: run.advice.action === 'verify-gas' ? t('Hemen bildirilir; doğrulanana kadar gaz gerçek kabul edilir.') : t('Hemen bildirilir; acil durum planını o başlatır.') }
  if (run.id === 'B08') return { label: t('Vardiya amiri'), text: t('Acil değil; blok gücünü kısmıyor, yalnız fazla enerji harcıyor.') }
  if (run.id === 'B07') return { label: t('Vardiya amiri'), text: t('Acil değil; arızalı rafların kullanılabilir enerjisi EMS’te zaten düşük.') }
  if (run.id === 'B05') return { label: t('Vardiya amiri'), text: t('Hemen bildirilir; bloğun verebileceği güç değişti.') }
  if (run.id === 'B03') return { label: t('Vardiya amiri'), text: t('Hemen bildirilir; tesisin deşarj sonunda verebileceği enerji azaldı.') }
  return run.id === 'B02'
    ? { label: t('Vardiya amiri'), text: t('Hemen bildirilir; tesisin verebileceği güç değişti.') }
    : { label: t('Kritik alarm'), text: t('Vardiya amirine hemen bildirilir; model beklenmez.') }
}

/** The library card of a case: fixed texts, and the chart line from the run. */
export function caseCard(lang: Language, run: CaseResult): CardCopy {
  const t = words(lang)
  const after = (s: number | null) => (s === null ? '—' : String(Math.round((s - run.onsetS) / 60)))
  if (run.id === 'B06') {
    return {
      title: t('Vent eden hücrede gazın erken algılanması ve acil durum kararı'),
      component: t('Batarya hücresi ve modülü, gaz, duman ve ısı dedektörleri, söndürme sistemi'),
      applicability: t('Gaz (hidrojen, CO) algılaması olan bloklar; her işletme koşulunda.'),
      symptom: t('Bir modül dakikalarca ısınır ve hücre gerilimi biraz düşer; hücre vent edince raf yanındaki dedektör hidrojen görür, kısa süre sonra öbür dedektör ve CO da yükselir. Duman ve alev ancak thermal runaway ile gelir.'),
      signals: [t('Hidrojen ve CO dedektörleri'), t('Modül en sıcak nokta'), t('Modül en düşük hücre gerilimi'), t('Duman dedektörü'), t('Söndürücü durumu')],
      chart: t('Modül dakikalar içinde {vent} °C’ye ısınıyor; hücre vent ettikten {s} saniye sonra hidrojen alarm eşiğini geçiyor, öbür dedektör ve CO arkadan geliyor.', { vent: B06_MODEL.ventC, s: run.runaway?.ventS != null && run.criticalS !== null ? run.criticalS - run.runaway.ventS : '—' }),
      method: t('Hidrojen {h} ppm’i geçince alarm. Gerçek mi diye iki dedektör, CO ve modül sıcaklığı birlikte okunur; tek dedektör yüksek ve geri kalan her şey olağansa dedektör kayması olası. Kaynak, en sıcak ve gerilimi düşen modüldür; komşularının sıcaklığı yayılmayı gösterir. Sonrasını ikizin runaway modeli tahmin eder.', { h: ALARM_LIMITS.hydrogenPpm }),
      test: t('İkizin modelinde bir hücrede iç kısa devre başlar (ısısı her {d} saniyede ikiye katlanır), hücre {v} °C’de vent eder ve {r} saniye sonra runaway’e girer. Gaz, bloğun {m} m³ serbest havasında karışır. Gaz algılamalı ve yalnız duman algılamalı, bariyerli ve bariyersiz, söndürmeli ve söndürmesiz sistemlerde alarm zamanı, runaway’e kalan süre ve bir saatteki yayılma ölçülür. Arızasız sıcak günde ve kayan bir dedektörde yanlış acil durum taranır.', { d: B06_MODEL.doubleS, v: B06_MODEL.ventC, r: B06_MODEL.ventToRunawayS, m: B06_MODEL.freeM3 }),
      interpretation: t('İki dedektör ve CO birlikte yükseliyor, bir modül ısınıyorsa gaz gerçektir: blok ayrılır ve acil durum planı başlar. Tek dedektör yüksek, geri kalanı olağansa dedektör uzaktan doğrulanır; kabine girilmez. Duman alarmı runaway’den sonra gelir, gaz alarmı öncesinde.'),
      gap: t('Kısa devre, vent ve runaway zamanları, gaz miktarı ve yayılma gecikmeleri temsili büyüklüklerdir; UL 9540A hücre, modül ve ünite testleri gerçek değerleri verir. Model modül sensörünü hücre sıcaklığı kadar hızlı kabul eder; gerçek sensör geride kalabilir. Gazın kabin içindeki dağılımı tek bir karışım ve gecikmeyle kurulur.'),
      value: t('Runaway’den dakikalar önce haber almak: insanları uzak tutmak, bloğu ayırmak ve itfaiyeyi doğru bilgiyle çağırmak için zaman kazanmak; dedektör kaymasında gereksiz tahliye ve söndürücü boşaltmayı önlemek. Ölçülebilecek değer: kazanılan dakikalar, sınırlanan yayılma ve önlenen yanlış alarm.'),
    }
  }
  if (run.id === 'B08') {
    return {
      title: t('Verimi düşen soğutma ünitesinin iç tüketimi artırması'),
      component: t('Blok soğutma ünitesi (chiller ya da klima): kondenser, soğutucu akışkan ve fanlar'),
      applicability: t('Yardımcı tüketimi sayaçla ölçülen ve blok başına HVAC gücü okunabilen sahalar; özellikle sıcak aylar.'),
      symptom: t('Yardımcı sayaç olağandan fazla okur, ama hiçbir alarm yoktur: soğutma ünitesi set değerini tutmaya devam eder. Bir bloğun ünitesi aynı ısı için diğerlerinden çok daha fazla elektrik çeker.'),
      signals: [t('Yardımcı sayaç enerjisi'), t('Blok başına HVAC gücü'), t('Dış hava sıcaklığı'), t('Deşarj edilen enerji'), t('HVAC set değeri'), t('Soğutma yükü (taşınan ısı)')],
      chart: t('Ölçülen iç tüketim gün boyunca beklenenin üzerinde; fark en çok şarj ve deşarj saatlerinde açılıyor. {block} soğutma ünitesi diğerlerinin neredeyse iki katı güç çekiyor.', { block: t('Blok {n}', { n: run.place.block }) }),
      method: t('İkiz, günün dış hava sıcaklığı ve dispatch’iyle her bloğun soğutma yükünü ve temiz bir ünitenin çekeceği gücü hesaplar; yardımcı sayaç bununla karşılaştırılır (fark yüzde {p} üzerindeyse uyarı). Blok başına: soğutma enerjisi diğerlerinin {r} katını geçerse ve COP diğerlerinin {c} katının altındaysa ünite verimsizdir; taşınan ısı, set değeri ve deşarj enerjisi diğer nedenleri ayırır.', { p: CASE_LIMITS.auxExcessPct, r: number(CASE_LIMITS.hvacRatio, 1, lang), c: number(CASE_LIMITS.copShare, 1, lang) }),
      test: t('İkizin modelinde bir yaz günü koşulur: gece yarısından başlar, öğlen şarj, akşam deşarj. Bir bloğun soğutma ünitesinin COP değeri {f} ile çarpılır (kirli kondenser). Gün içinde en çok 25, 35 ve 42 °C’de yarım güçte ve 35 °C’de tam güçte yakalanma saati ve aylık fazla tüketim ölçülür. Bütün üniteler temizken 42 ve 45 °C’de yanlış uyarı taranır.', { f: number(FOULED_COP, 2, lang) }),
      interpretation: t('Hava ve dispatch’e göre beklenenin üzerindeki tüketim, tek blokta toplanıyor, o blok aynı ısıyı daha düşük COP ile taşıyorsa soğutma ünitesi verimsizdir. Bütün bloklar birlikte artıyorsa hava ya da set değeri, taşınan ısı artıyorsa bloğun kendisi incelenir.'),
      gap: t('Model soğutma ünitesini yalnız kapasite ve sıcaklığa bağlı COP ile kurar; kirlenme sabit bir COP kaybıdır. Kompresör çevrimi, defrost, ısıtıcı ve PCS ile trafo bekleme kayıpları modelde yok. Blok başına HVAC gücü her sahada ölçülmeyebilir; ölçülmüyorsa dağıtım panosu sayaçları kullanılmalı.'),
      value: t('Alarmsız bir verim kaybını faturaya yansımadan bulmak ve sıcak günde kapasite kaybına dönüşmeden servisi göndermek. Ölçülebilecek değer: aylık fazla kWh, round-trip efficiency’deki kayıp ve yaz zirvesinde önlenen güç kısıtı.'),
    }
  }
  if (run.id === 'B07') {
    return {
      title: t('Aynı üretim partisinden gelen modül arızaları'),
      component: t('Batarya modülleri, üretim partisi ve seri numaraları'),
      applicability: t('Modülleri birden çok partiden gelmiş ve parti bilgisi kayıtlı sahalar; devreye almadan sonraki ilk yıllar.'),
      symptom: t('Zayıf hücre alarmlarıyla modüller tek tek değişir; her biri ayrı bir arıza gibi görünür. Parti bilgisiyle yan yana konunca arızaların tek partide toplandığı ve hızlandığı görülür.'),
      signals: [t('Zayıf hücre alarmları ve modül değişimleri'), t('Modül seri numarası ve üretim partisi'), t('Modülün yeri (blok, raf)'), t('Hücre sıcaklığı geçmişi')],
      chart: t('{batch} partisinin arıza oranı her ay artıyor, diğer partiler düz; aynı bloktaki iki partiden yalnız {batch} arızalanıyor.', { batch: run.batch?.id ?? '—' }),
      method: t('Her ay arızalar parti bazında gruplanır: en az {n} arızası olan ve oranı diğer partilerin {k} katını geçen parti işaretlenir. Blok dağılımı ve aynı bloktaki diğer parti sahayı, sıcaklıktan beklenen oran farkı (sıcaklık her {d} K’de yaşlanmayı iki katına çıkarır) ısıyı ayırır; son altı ay önceki altı ayla karşılaştırılır.', { n: CASE_LIMITS.batchUnits, k: CASE_LIMITS.batchLift, d: B07_MODEL.doubleK }),
      test: t('İkizin modelinde her modülün zayıf hücre geliştirme zamanı Weibull dağılımıyla, sıcaklığına göre hızlanarak üretilir: seyrek rastgele arıza, olağan yaşlanma ve kusurlu partide erken yaşlanma. Bir blok {k} °C sıcak çalışır. Hızlı, orta ve yavaş bozulan parti ile tek bloğa kurulmuş parti için işaretlenme ayı ölçülür; kusurlu parti yokken sıcak blokla yanlış parti önerisi taranır.', { k: B07_MODEL.warmK }),
      interpretation: t('Birden çok bloğa yayılmış, aynı havadaki diğer partiden çok daha sık arızalanan ve sıcaklıkla açıklanamayan bir parti, partinin kusurunu gösterir. Arızalar tek bloktaysa ya da sıcaklık farkı açıklıyorsa önce blok incelenir.'),
      gap: t('Arıza zamanları gerçek verilerle değil, temsili bir güvenilirlik modeliyle üretildi; parti, sıcaklık ve yaşlanma katsayıları üreticinin verisi ve sahanın arıza kayıtlarıyla doğrulanmalı. Sahada seri numaraları ve değişim kayıtları eksiksiz tutulmazsa parti görünmez.'),
      value: t('Tek tek değişen modüllerin ortak kökünü aylar önce görmek: yedek stoku doğru partiden kullanmak, garanti talebini kanıtla açmak ve arızalar çoğalmadan planlı değişime geçmek. Ölçülebilecek değer: geri alınan garanti bedeli, önlenen plansız duruş ve kayıp MWh.'),
    }
  }
  if (run.id === 'B05') {
    return {
      title: t('Soğutması zayıflayan PCS’in kendi gücünü kısması'),
      component: t('PCS (güç dönüştürücü), fanları ve hava filtreleri'),
      applicability: t('Her bloğun kendi PCS’i olan sahalar; tam güçte ve sıcak günlerde, şarjda ve deşarjda.'),
      symptom: t('Bir PCS’in soğutucu sıcaklığı diğerlerinden ayrışır; derate sıcaklığını geçince PCS gücünü kısar, blok talebin altında kalır. Bloğun bataryası olağandır.'),
      signals: [t('PCS soğutucu sıcaklığı'), t('PCS gücü'), t('PCS güç talebi'), t('PCS kaybı'), t('Dış hava sıcaklığı'), t('Blok en sıcak hücre')],
      chart: t('Fanlar durduktan {warn} dakika sonra soğutucu diğer PCS’lerden ayrışıyor; PCS {d} °C’yi geçince gücünü kısıyor.', { warn: after(run.warnS), d: pcsDerateFromC }),
      method: t('Her PCS’in soğutucu sıcaklığı diğerlerinin ortancasıyla karşılaştırılır: fark {k} °C’yi geçince ya da PCS diğerleri tam güçteyken tek başına kısıyorsa uyarı, soğutucu {c} °C’ye ulaşırsa kritik. Kilovat başına ısınma soğutma arızasını, kayıp oranı güç elektroniğini, bloğun hücreleri bataryayı ayırır.', { k: CASE_LIMITS.pcsHotK, c: CASE_LIMITS.pcsCriticalC }),
      test: t('İkizin modelinde sağlıklı başlayan tesiste bir PCS’in fanları durdurulur (soğutucu direnci iki kat). Tam güçte 25, 35 ve 40 °C’de, yarım güçte ve şarjda yakalanma süresi ve kaybedilen enerji ölçülür. Bütün fanlar çalışırken 40 ve 45 °C’de, PCS’ler birlikte derate ederken yanlış alarm taranır.'),
      interpretation: t('Tek başına ısınan, kilovat başına diğerlerinden çok ısınan ve bataryası olağan blokta gücünü kısan PCS soğutma arızasını gösterir. Bütün PCS’ler birlikte ısınıyorsa sıcak havada beklenen derate, kayıp oranı yüksekse güç elektroniği, bloğun hücreleri sıcaksa B02 incelenir.'),
      gap: t('Model PCS soğutucusunu tek bir ısıl direnç ve zaman sabitiyle, derate eğrisini temsili bir tabloyla kurar. Fan akımı ve devri, filtre basınç farkı gibi sinyaller modelde yok; sahada bunlar nedeni doğrudan gösterir. Eşikler ve derate eğrisi üreticinin datasheet’i ve gerçek PCS kayıtlarıyla doğrulanmalı.'),
      value: t('PCS kısıtını dakikalar içinde soğutmaya bağlamak, servisi doğru parçayla göndermek ve arızayı tam güce çıkmadan, güç kaybettirmeden yakalamak. Ölçülebilecek değer: kaybedilen MWh, kısıtın sürdüğü saat ve programdan sapma cezası.'),
    }
  }
  if (run.id === 'B04') {
    const value = (signal: CaseSignal) => find(run, signal)?.value ?? Number.NaN
    const duty = { c: number(B04_DUTY.cyclesPerDay, 1, lang), t: number(B04_DUTY.cellTempC, 0, lang), wc: number(TYPICAL_DUTY.cyclesPerDay, 0, lang), wt: number(TYPICAL_DUTY.cellTempC, 0, lang) }
    return {
      title: t('Kapasite kaybı nedeniyle aylık enerjinin düşmesi'),
      component: t('Bataryanın tamamı (hücre yaşlanması), EMS ve garanti'),
      applicability: t('Her batarya tesisi; aylık enerji raporlarında ve yıllık kapasite testleri arasında.'),
      symptom: t('Tesis aynı çalışma düzeninde geçen yılın aynı ayından daha az MWh verir; tam deşarj daha erken biter, alarm yoktur.'),
      signals: [t('Tam deşarj enerjisi'), t('Deşarj süresi'), t('SOH'), t('Günlük çevrim sayısı'), t('Ortalama hücre sıcaklığı'), t('Sıcaklıktan kısılan raflar')],
      chart: t('Aynı tam deşarj bir yılda %{d} daha az enerji veriyor; SOH beklenen eğrinin {g} puan altında.', {
        d: number((1 - value('discharge-energy') / value('discharge-energy-before')) * 100, 1, lang), g: number(value('soh-expected') - value('soh'), 1, lang),
      }),
      method: t('Aynı güçte, %100’den tam deşarjın enerjisi geçen yılın aynı ayıyla karşılaştırılır. Enerji SOH ile aynı oranda düşmüşse neden kapasite kaybıdır; EMS talebi, rafların durma zamanı ve sıcaklık kısıtı diğer nedenleri ayırır. SOH, garanti varsayımındaki çalışma düzeninin verdiği eğrinin {w} puandan fazla altındaysa uyarı.', { w: CASE_LIMITS.fadeExtraPct }),
      test: t('İkizin yaşlanma modeliyle tesis iki yıl günde {c} çevrim ve {t} °C hücreyle çalıştırılır; birinci ve ikinci yılın sağlığıyla %25, %50 ve %100 güçte tam deşarj yapılır. Garanti varsayımına yakın çalışan tesis (günde {nc} çevrim, {nt} °C) yanlış alarm için taranır.', { ...duty, nc: number(B04_NEAR_DUTY.cyclesPerDay, 1, lang), nt: number(B04_NEAR_DUTY.cellTempC, 0, lang) }),
      interpretation: t('Enerjisi SOH ile aynı oranda düşen, rafları birlikte duran ve sıcaklıktan kısılmayan tesis kapasite kaybediyor. SOH beklenen eğrinin altındaysa çalışma düzeni garanti varsayımının dışında olabilir; raflar ayrı ayrı duruyorsa B03, sıcaklık kısıtı varsa B02 incelenir.'),
      gap: t('Yaşlanma modeli kimya için genel değerlerle kurulmuş yarı ampirik bir modeldir; gerçek SOH yalnız kapasite testiyle ya da BMS’in SOH tahminiyle bilinir. Garanti eğrisi, çevrim ve enerji sınırları üreticinin belgesinden alınmalı; model ayların farklı sıcaklık ve çevrimini tek bir ortalama çalışma düzeniyle temsil eder.'),
      value: t('Aylık enerji düşüşünü arızadan ayırıp kapasiteye bağlamak; EMS ve gelir tahminini doğru kapasiteyle yapmak; garanti hakkını ve kapasite ilavesinin zamanını erken görmek. Ölçülebilecek değer: aylık kayıp MWh, gelir farkı ve kapasite ilavesinin öne alınan maliyeti.'),
    }
  }
  if (run.id === 'B03') {
    return {
      title: t('Zayıf hücre nedeniyle deşarj sonunda erken duran raf'),
      component: t('Batarya modülü, hücreleri ve rafın BMS’i'),
      applicability: t('Seri bağlı hücrelerden oluşan LFP raflar; derin deşarjlarda, özellikle tam güçte.'),
      symptom: t('Bir modülün en düşük hücre gerilimi deşarjın başında diğerleriyle birlikteyken doluluk azaldıkça ayrışır; raf alt gerilim sınırına diğerlerinden önce iner ve BMS rafı durdurur.'),
      signals: [t('Modül en düşük hücre gerilimi'), t('Diğer modüllerin en düşük gerilimi (ortanca)'), t('Raf doluluğu'), t('Raf akımı'), t('Modül en sıcak nokta')],
      chart: t('Tam güç deşarjda modülün diğerlerinden farkı {warn} dakikada {w} mV’u geçiyor; {crit} dakikada raf alt gerilim sınırında duruyor.', {
        warn: after(run.warnS), crit: after(run.criticalS), w: Math.round(CASE_LIMITS.voltDriftV * 1000),
      }),
      method: t('Her modülün en düşük hücre gerilimi aynı raftaki diğer modüllerin ortancasıyla karşılaştırılır: fark {w} mV’u geçince uyarı, raf alt gerilimden diğer raflardan önce durunca kritik alarm. Deşarj başındaki fark dengesizliği kapasite kaybından, modül sıcaklığı iç kısa devreden, gerilimin adım adım düşmesi sensör hatasından ayırır.', { w: Math.round(CASE_LIMITS.voltDriftV * 1000) }),
      test: t('İkizin modelinde bir modüle kapasitesi %25 düşük ve direnci iki katı bir hücre konur; %90’dan %25, %50 ve %100 güçle deşarjda uyarı ve erken durma süresi, kaybedilen enerji ölçülür. Aynı güçlerde sağlıklı tesis boşalana kadar deşarj edilip yanlış alarm taranır.'),
      interpretation: t('Deşarjın başında diğerleriyle birlikte olan, sonunda ayrışan ve ısınmayan modül kapasitesini kaybetmiş bir hücreyi gösterir; değiştirilir. Fark deşarjın başında da varsa önce dengeleme denenir; modül ısınıyorsa iç kısa devre ya da gevşek bağlantı incelenir.'),
      gap: t('Model hücreleri tam dolulukta dengeli kabul eder ve hücre yaşlanmasını tek bir kapasite ve direnç farkıyla temsil eder. Eşikler gerçek BMS kayıtlarıyla, kapasite kaybı da modülün kapasite testiyle doğrulanmalı; üreticinin alt gerilim sınırı ve dengeleme stratejisi modelinkinden farklı olabilir.'),
      value: t('Erken duran rafın nedenini dengesizlikten ayırıp yalnız bir modülü değiştirmek; değişime kadar EMS’in deşarj sonunda verebileceği enerjiyi doğru bilmesi. Ölçülebilecek değer: raf başına kaybedilen kWh, gereksiz dengeleme ve raf değişimi maliyeti.'),
    }
  }
  if (run.id === 'B02') {
    return {
      title: t('Soğutması duran blokta BMS güç kısıtı'),
      component: t('Blok soğutma ünitesi (HVAC) ve bloğun bataryası'),
      applicability: t('Her bloğun kendi soğutma ünitesi olan sahalar; sıcak günlerde, şarjda ve deşarjda.'),
      symptom: t('Bir bloğun gücü talebin altında kalır; bloğun bütün rafları sıcaklık nedeniyle kısılır, diğer bloklar tam güçte çalışır.'),
      signals: [t('Blok gücü'), t('Blok güç talebi'), t('Blok en sıcak hücre'), t('Blok soğutma beslemesi'), t('Sıcaklıktan kısılan raflar'), t('Dış hava sıcaklığı')],
      chart: t('Dışarısı {a} °C iken soğutma durduktan {warn} dakika sonra BMS bloğun gücünü kısmaya başlıyor; hücreler {d} °C’yi geçiyor.', { a: run.ambientC, warn: after(run.warnS), d: derateFromC(run.share < 0) }),
      method: t('Bloğun gücü talebiyle, en sıcak hücresi ve soğutma beslemesi diğer bloklarla karşılaştırılır. Raflar sıcaklıktan kısılıyorsa uyarı, hücreler {c} °C’ye ulaşırsa kritik alarm. Beslemenin set değerinin üzerinde olması nedeni soğutmaya bağlar; diğer blokların olağan olması saha geneli bir nedeni dışlar.', { c: B02_CRITICAL_C }),
      test: t('İkizin modelinde öğleden sonra tam güçte şarj olan sağlıklı tesiste bir bloğun soğutma ünitesi durdurulur; 25, 30, 35 ve 40 °C dış havada ve sıcak günlerde deşarjda güç kısıtının başlama süresi ve kaybedilen enerji ölçülür. Bütün üniteler çalışırken 40 °C’de yanlış alarm taranır.'),
      interpretation: t('Bütün rafları birlikte kısılan, beslemesi set değerinin üzerinde olan ve komşuları olağan çalışan bir blok soğutma arızasını gösterir. Kısıt birkaç rafta kalıyorsa raf ya da modül, bütün bloklar ısınıyorsa saha geneli (hava, yardımcı besleme) incelenir.'),
      gap: t('Model bloğun havasını ve soğutma devresini tek bir değerle, konteynerin ısıl kütlesini tek bir zaman sabitiyle temsil eder. Isınma hızı ve kısıtın başlama süresi gerçek konteyner ölçümleri ve BMS kısıt eğrileriyle doğrulanmalı; üreticinin sıcaklık kısıt tablosu modelinkinden farklı olabilir.'),
      value: t('Güç kısıtının nedenini dakikalar içinde soğutmaya bağlamak, ekibi doğru yere göndermek ve dağıtım programını zamanında güncellemek. Ölçülebilecek değer: kaybedilen enerji, kısıtın sürdüğü saat ve programdan sapma cezası.'),
    }
  }
  return {
    title: t('Raftaki diğer modüllerden sıcak modül'),
    component: t('Batarya modülü ve rafı'),
    applicability: t('Aynı raftaki modüllerin aynı akımı taşıdığı ve aynı soğutma devresinde olduğu raflar; şarjda, deşarjda ve beklemede.'),
    symptom: t('Bir modülün en sıcak noktası aynı raftaki diğer modüllerden giderek ayrışır; raf soğutması ve akımı olağan kalır.'),
    signals: [t('Modül en sıcak nokta'), t('Modül en düşük hücre gerilimi'), t('Raf soğutma sıcaklığı'), t('Raf akımı')],
    chart: t('Arıza başladıktan sonra modülün raftaki diğer modüllerden farkı {warn} dakikada {w} °C’yi, {crit} dakikada {c} °C’yi geçiyor.', {
      warn: after(run.warnS), crit: after(run.criticalS), w: CASE_LIMITS.moduleWarn, c: CASE_LIMITS.moduleCritical,
    }),
    method: t('Her modülün en sıcak noktası aynı raftaki diğer modüllerin ortancasıyla karşılaştırılır: fark {w} °C’yi geçince uyarı, {c} °C’yi geçince kritik alarm. Komşu modüller, raf soğutması, raf akımı ve modül gerilimi ısınmanın kaynağını ayırır.', {
      w: CASE_LIMITS.moduleWarn, c: CASE_LIMITS.moduleCritical,
    }),
    test: t('İkizin modelinde sağlıklı başlayan tesiste bir modüle iç ısı kaynağı eklenir; şarjda, beklemede, yarım ve tam deşarjda yakalanma süresi ölçülür. Aynı güçlerde arızasız koşular yanlış alarm için taranır.'),
    interpretation: t('Tek modülde kalan, adım adım yükselen ve gerilim düşüşüyle gelen ısınma modül içinde bir ısı kaynağını gösterir; iç kısa devre başlangıcı olabilir. Komşu modüller de ısınıyorsa soğutma, gerilimde iz olmadan ani sıçrama varsa sensör incelenir.'),
    gap: t('Model aynı raftaki modülleri neredeyse özdeş kabul eder. Sahada sensör gürültüsü, modüller arası yaşlanma farkı ve soğutma dağılımı eşikleri etkiler; eşikler gerçek BMS kayıtlarıyla, iç kısa devre belirtisi de arıza kayıtlarıyla doğrulanmalı.'),
    value: t('Bütün bloğu durdurmadan yalnız rafı devreden almak ve arızayı termal kaçaktan önce yakalamak. Ölçülebilecek değer: arıza başlangıcından uyarıya geçen süre, yanlış alarm sayısı ve devreden alınan kapasite.'),
  }
}

/** The card in both languages, as an anomaly case library would take it. */
export const libraryCard = (run: CaseResult): LibraryCard => ({ id: run.id, category: run.id === 'B03' || run.id === 'B05' ? 'electrical' : run.id === 'B04' || run.id === 'B07' || run.id === 'B08' ? 'performance' : 'thermal', evidence: 'twin_model', tr: caseCard('tr', run), en: caseCard('en', run) })

/**
 * Where the twin opens on a case: the unit to show, what to pick on it, and whether the heat map comes up. B02 opens on
 * the site, so the stopped cooling unit, the racks it no longer cools and the other blocks running normally are seen
 * side by side.
 */
export function caseFocus(run: CaseResult) {
  if (run.id === 'B06') return { at: { block: run.place.block, rack: run.place.rack }, pick: `module:${run.place.module}`, xray: true, heat: true }
  if (run.id === 'B08') return { at: {}, pick: `hvac:${run.place.block}`, xray: true, heat: false, fly: [`block:${run.place.block}`, `hvac:${run.place.block}`] }
  if (run.id === 'B07') return { at: {}, pick: null, xray: true, heat: false }
  if (run.id === 'B05') return { at: {}, pick: `pcs:${run.place.block}`, xray: true, heat: false, fly: [`block:${run.place.block}`, `pcs:${run.place.block}`] }
  if (run.id === 'B04') return { at: {}, pick: null, xray: false, heat: false }
  if (run.id === 'B03') return { at: { block: run.place.block, rack: run.place.rack }, pick: `module:${run.place.module}`, xray: true, heat: false }
  if (run.id === 'B02') return { at: {}, pick: `hvac:${run.place.block}`, xray: true, heat: false, fly: [`block:${run.place.block}`, `hvac:${run.place.block}`] }
  return { at: { block: run.place.block, rack: run.place.rack }, pick: `module:${run.place.module}`, xray: true, heat: true }
}

/** The case report in Markdown: the card, the decision moment with its evidence, and the performance when measured. */
export function caseReport(lang: Language, run: CaseResult, performance: CasePerformance | null) {
  const t = words(lang)
  const card = caseCard(lang, run)
  const view = caseView(lang, run)
  const advice = caseAdvice(lang, run)
  const section = (title: string, body: string) => [`## ${title}`, '', body, '']
  const lines = [
    `# ${run.id} · ${card.title}`, '',
    `> ${t('Sentetik vaka: ikizin modelinden üretildi; gerçek bir tesisi ya da üreticiyi anlatmaz.')}`, '',
    ...section(t('Belirti'), card.symptom),
    ...section(t('Ekipman'), card.component),
    ...section(t('Nerede geçerli'), card.applicability),
    ...section(t('Sinyaller'), card.signals.map((s) => `- ${s}`).join('\n')),
    ...section(t('Yöntem'), card.method),
    ...section(t('Test'), card.test),
    ...section(t('Yorum'), card.interpretation),
    ...section(t('Eksik kanıt'), card.gap),
    ...section(t('Ölçülebilecek değer'), card.value),
    `## ${t('Karar anı')}`, '',
    view?.text ?? '', '',
    ...(view?.stats.map((stat) => `- ${stat.label}: **${stat.value}${stat.unit ? ` ${stat.unit}` : ''}** (${stat.refs})`) ?? []), '',
    `| ID | ${run.trace.unit === 'month' ? t('Ay') : t('Saat')} | ${t('Ölçüm')} | ${t('Yer')} | ${t('Değer')} | ${t('Kalite')} |`, '|---|---|---|---|---|---|',
    ...run.readings.map((r) => `| ${r.id} | ${caseTime(run, r.tS)} | ${signalText(lang, r.signal)} | ${placeText(lang, r.at)} | ${valueText(lang, r)} | ${r.quality === 'good' ? t('iyi') : r.quality} |`), '',
    ...run.checks.map((check) => { const c = checkText(lang, check, run.id); return `- **${c.q}** ${c.a} (${check.refs.join(', ')})` }), '',
    advice.finding, '',
    `**${t('Öneri')}:** ${advice.step}`, '',
    `${t('İnceleme kuyruğu')}: ${advice.queue}${advice.notifyShift ? ` · ${advice.shift.label}: ${advice.shift.text}` : ''}`, '',
  ]
  if (performance?.fire) {
    lines.push(`## ${t('İkizde ölçülen performans')}`, '',
      `| ${t('Yangın sistemi')} | ${t('Ventten alarma')} | ${t('Runaway’e kalan süre')} | ${t('Bir saatte runaway’deki hücre')} | ${t('Modül / raf')} |`, '|---|---|---|---|---|',
      ...performance.fire.faulty.map((row) => `| ${fireConditionText(lang, row.condition)} | ${secondsText(lang, row.alarmAfterVentS)} | ${leadText(lang, row.leadMin)} | ${row.cells60} | ${row.modules60} / ${row.racks60} |`), '',
      `| ${t('Koşul')} | ${t('Yanlış acil durum')} | ${t('Öneri')} |`, '|---|---|---|',
      ...performance.fire.healthy.map((row) => `| ${fireHealthyText(lang, row.label)} | ${row.alarms} | ${actionText(lang, row.action)} |`), '')
  } else if (performance?.batch) {
    lines.push(`## ${t('İkizde ölçülen performans')}`, '',
      `| ${t('Koşul')} | ${t('İlk arıza')} | ${t('Parti işaretlendi')} | ${t('O ana kadar arızalı')} | ${t('Aylık kayıp')} | ${t('Öneri')} |`, '|---|---|---|---|---|---|',
      ...performance.batch.faulty.map((row) => `| ${batchConditionText(lang, row.condition)} | ${monthsText(lang, row.firstMonth)} | ${monthsText(lang, row.flagMonth)} | ${t('{n} modül', { n: row.failedAtFlag })} | ${number(row.lostMWh, 0, lang)} MWh | ${actionText(lang, row.action)} |`), '',
      `| ${t('Koşul')} | ${t('Süre')} | ${t('En büyük oran farkı')} | ${t('Yanlış parti önerisi')} | ${t('Sondaki öneri')} |`, '|---|---|---|---|---|',
      ...performance.batch.healthy.map((row) => `| ${batchConditionText(lang, row.condition)} | ${t('{m} ay', { m: row.condition.months })} | ${number(row.peakLift, 1, lang)}× | ${row.flaggedMonths} | ${actionText(lang, row.action)} |`), '')
  } else if (performance && run.id === 'B04') {
    lines.push(`## ${t('İkizde ölçülen performans')}`, '',
      `| ${t('Koşul')} | ${t('Enerji düşüşü')} | ${t('Aylık kayıp')} | ${t('Öneri')} |`, '|---|---|---|---|',
      ...performance.faulty.map((row) => `| ${conditionText(lang, run.id, row.condition)} | %${number(row.dropPct ?? 0, 1, lang)} | ${number(row.lostMWh, 0, lang)} MWh | ${actionText(lang, row.action)} |`), '',
      `| ${t('Koşul')} | ${t('Süre')} | ${t('Beklenen eğriden fark')} | ${t('Yanlış alarm')} |`, '|---|---|---|---|',
      ...performance.healthy.map((row) => `| ${conditionText(lang, run.id, row.condition)} | ${t('{h} sa', { h: number(row.hours, 1, lang) })} | ${peakText(lang, row)} | ${row.alarms} |`), '')
  } else if (performance) {
    const lost = run.id !== 'B01'
    lines.push(`## ${t('İkizde ölçülen performans')}`, '',
      `| ${t('Koşul')} | ${t('Uyarı')} | ${t('Kritik')} |${lost ? ` ${t('Kayıp enerji')} |` : ''} ${t('Öneri')} |`, `|---|---|---|${lost ? '---|' : ''}---|`,
      ...performance.faulty.map((row) => `| ${conditionText(lang, run.id, row.condition)} | ${warnText(lang, run.id, row.warnMin)} | ${minutesText(lang, row.criticalMin)} |${lost ? ` ${number(row.lostMWh * 1000, 0, lang)} kWh |` : ''} ${actionText(lang, row.action)} |`), '',
      `| ${t('Koşul')} | ${t('Süre')} | ${t('En yüksek')} | ${t('Yanlış alarm')} |`, '|---|---|---|---|',
      ...performance.healthy.map((row) => `| ${conditionText(lang, run.id, row.condition)} | ${t('{h} sa', { h: number(row.hours, 1, lang) })} | ${peakText(lang, row)} | ${row.alarms} |`), '')
  }
  return lines.join('\n')
}
/** The largest value a healthy run reached: a gap to the peers in kelvin, or a temperature. */
export const peakText = (lang: Language, row: CasePerformance['healthy'][number]) =>
  row.unit === 'pct' ? `%${number(row.peak, 1, lang)}` : row.unit === '%' ? translate(lang, '{p} puan', { p: number(row.peak, 1, lang) }) : row.unit === 'V' ? `${number(row.peak * 1000, 0, lang)} mV` : row.unit === 'K' ? `${number(row.peak, 2, lang)} °C` : `${number(row.peak, 1, lang)} °C`
