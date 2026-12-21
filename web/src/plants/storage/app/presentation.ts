import { byId, checks, type Check, type Plant, PCS_MODELS, ratings, representativePlant, templateById } from '../layers/1-equipment'
import { advanceSim, compareWithModel, createSim, type EmsPreset, type FaultScenario, type FieldSample, scenarioFaults, simReadings, simTotals } from '../layers/3-calc'
import { CHARGE_DERATE, DISCHARGE_DERATE } from '../layers/3-calc/model'
import type { Path } from '../layers/4-scene/navigation'

// The presentation tour: one guided story through what the twin is for, in eight chapters. Each step sets the stage
// (which plant the scene shows, a fault, the x-ray, where the camera goes) and may move through a few beats inside it,
// each with its own camera stop. The story is told on the main stage; the card beside it only names the step. The
// numbers on the stage are worked out here from the same models the pages use.

export type Chapter = 'scale' | 'modes' | 'ems' | 'xray' | 'drill' | 'coupling' | 'whatif' | 'scada' | 'ai'
export const CHAPTERS: Chapter[] = ['scale', 'modes', 'ems', 'xray', 'drill', 'coupling', 'whatif', 'scada', 'ai']
/** Turkish chapter names, translated on screen. */
export const CHAPTER_TITLE: Record<Chapter, string> = {
  scale: 'Hücreden şebekeye ölçeklenebilirlik', modes: 'BESS çözümleri', ems: 'EMS modları', xray: 'Arıza ve röntgen', drill: 'Ölçülen ve hesaplanan',
  coupling: 'Elektrik, ısıl ve kontrol etkileşimi', whatif: 'Değiştirmeden önce etkisini gör', scada: 'SCADA ve veri akışı', ai: 'SantralPilot AI',
}
/** Which plant the scene shows during a step: a template for a moment, or the user's own. */
export type StagePlant = 'cabinet-215' | 'air-20ft-ci' | 'utility-200' | 'own'
/** Where the camera goes: a fixed path, or down to the unit of the first alarm as far as `depth`. */
export type StageAt = Path | { alarm: 'block' | 'rack' | 'module' }
/** One stop inside a step: where the camera goes, and what the stage shows there. */
export type Beat = {
  at?: StageAt
  pick?: string | null
  /** Turkish caption of the stop, shown on the stage. */
  caption?: string
  /** Slide the exploded view apart once the inspection view is open. */
  explode?: boolean
  /** Show the heat map of the module the camera is at. */
  heat?: boolean
  /** How long auto-play stays on this stop, ms; a stop passed through on the way is short, the one to read is long. */
  ms?: number
}
export type Step = {
  chapter: Chapter
  /** Turkish caption, translated on screen; {e} is the energy of the plant on the stage. */
  title: string
  text: string
  plant: StagePlant
  fault: FaultScenario
  at: StageAt
  xray?: boolean
  /** A unit to pick (outline) on the site. */
  pick?: string
  /** Play the build animation when the step opens. */
  build?: boolean
  /** A closer, slowly turning view of a large site, in place of the plan view from far above. */
  hero?: boolean
  beats?: Beat[]
}

// ——— BESS solutions: what the battery does at each kind of site, in the industry's own terms. ———

export type Solution = 'datacenter' | 'ci' | 'renewable' | 'ev' | 'microgrid' | 'distribution' | 'utility'
export const SOLUTIONS: { id: Solution; label: string; does: string; functions: string[] }[] = [
  { id: 'datacenter', label: 'Veri merkezi', functions: ['Backup (UPS)', 'Load smoothing', 'Peak shaving'],
    does: 'Şebeke kesildiğinde jeneratör devreye girene kadar yükü taşır; GPU yükünün ani dalgalanmasını şebekeye yansıtmaz.' },
  { id: 'ci', label: 'Ticari ve sanayi (C&I)', functions: ['Peak shaving', 'Load shifting (ToU)', 'Self-consumption'],
    does: 'Tepe çekişini keserek güç bedelini düşürür; ucuz saatte şarj olup pahalı saatte deşarj eder, çatı GES’inin fazlasını saklar.' },
  { id: 'renewable', label: 'GES / RES + depolama', functions: ['Ramp-rate control', 'Curtailment capture', 'Forecast firming', 'Time shift'],
    does: 'Bulut ve rüzgâr dalgalanmasını yumuşatır; kırpılacak üretimi saklar, tahmin sapmasını ve dengesizlik maliyetini azaltır.' },
  { id: 'ev', label: 'EV şarj istasyonu', functions: ['Power boost', 'Peak shaving', 'Load shifting (ToU)'],
    does: 'Şebeke bağlantısı küçük kalsa da hızlı şarj cihazlarına tam güç verir; bağlantıyı büyütme maliyetini erteler.' },
  { id: 'microgrid', label: 'Microgrid', functions: ['Grid-forming', 'Island mode', 'Genset optimization'],
    does: 'Şebeke yokken gerilimi ve frekansı kendisi kurar; jeneratörü yalnız gerektiğinde ve verimli yükte çalıştırır.' },
  { id: 'distribution', label: 'Dağıtım şebekesi', functions: ['Volt-VAR', 'Volt-Watt', 'Peak shaving', 'Upgrade deferral'],
    does: 'Çatı GES’lerinin öğlen yükselttiği gerilimi sınırda tutar; akşam tepesini karşılayarak hat ve trafo yatırımını erteler.' },
  { id: 'utility', label: 'Şebeke ölçekli (utility)', functions: ['FCR', 'aFRR', 'Energy arbitrage'],
    does: 'Frekans düşünce saniyeler içinde güç verir; yan hizmet piyasasında kapasite, enerji piyasasında fiyat farkından gelir kazanır.' },
]

// ——— Measured and worked out: two examples from different parts and plants. ———

export type SensorStory = { measured: string[]; virtual: string[] }
export const SENSOR_STORIES: SensorStory[] = [
  { measured: ['Raf akımı ve gerilimi', 'Modül sıcaklık sensörleri (modül başına birkaç nokta)', 'Yalıtım direnci'],
    virtual: ['Sensörlerin arasında kalan hücrelerin sıcaklığı', 'Modüller arasındaki doluluk (SOC) farkı', 'Rafın verebileceği en yüksek akım'] },
  { measured: ['Sargı sıcaklığı (fazda tek bir PT100)', 'Yük akımı', 'Trafo odası sıcaklığı'],
    virtual: ['Sargının en sıcak noktası (hot-spot)', 'Yalıtımın yaşlanması ve kalan ömrü', 'Aşırı yüke ne kadar dayanabileceği'] },
]

/** The solutions the tour stops at: one behind the meter, one off the grid, one on the grid. */
export const TOUR_SOLUTIONS: Solution[] = ['datacenter', 'microgrid', 'utility']
const solutionBeats = TOUR_SOLUTIONS.map((id): Beat => ({ caption: SOLUTIONS.find((item) => item.id === id)!.label, ms: 6000 }))
/** The EMS page's presets in the order the tour shows them. */
export const EMS_TOUR: EmsPreset[] = ['ci', 'distribution']

export const STEPS: Step[] = [
  { chapter: 'scale', plant: 'cabinet-215', fault: 'none', at: {}, build: true, title: '{e}: tek kabin',
    text: 'Tek kabinde başlayan depolama sistemi, batarya blokları eklenerek yüzlerce MWh kapasiteye ulaşabilir.', beats: [{ ms: 6500 }] },
  { chapter: 'scale', plant: 'air-20ft-ci', fault: 'none', at: {}, build: true, title: '{e}: sanayi tesisi',
    text: 'Hücreler modüle, modüller rafa, raflar konteynere dizilir. PCS doğru akımı alternatif akıma çevirir; kuru tip trafo gerilimi orta gerilime yükseltir.',
    beats: [{ ms: 8000 }] },
  { chapter: 'scale', plant: 'utility-200', fault: 'none', at: {}, build: true, hero: true, title: '{e}: şebeke ölçekli saha',
    text: '80 batarya bloğu, 40 orta gerilim ünitesi üzerinden 154 kV trafo merkezine bağlanır.' },
  { chapter: 'modes', plant: 'own', fault: 'none', at: {}, title: 'Farklı ihtiyaçlara uygun BESS çözümleri',
    text: 'Enerji yönetim sistemi (EMS), tesisin önceliğine göre bataryanın ne zaman şarj veya deşarj olacağını belirler.', beats: solutionBeats },
  { chapter: 'ems', plant: 'own', fault: 'none', at: {}, title: 'Her çözüm ikizde bir hazır ayar',
    text: 'EMS fonksiyonları öncelik sırasıyla çalışır; hazır ayar sırayı ve eşikleri kurar, ekip değiştirebilir.',
    beats: EMS_TOUR.map(() => ({ ms: 3500 })) },
  { chapter: 'xray', plant: 'own', fault: 'hot-cell', at: {}, xray: true, title: 'Röntgen: arıza nerede?',
    text: 'Duvarlar şeffaflaşır; arızalı hücre ve ısının yayıldığı komşular renklenir. Konteyner kapısı açılmadan arızanın yeri görülür.',
    beats: [
      { at: {}, caption: 'Saha', ms: 2500 },
      { at: { alarm: 'rack' }, caption: 'Raf', ms: 2500 },
      { at: { alarm: 'module' }, heat: true, caption: 'Modül ve ısı haritası', ms: 11000 },
    ] },
  { chapter: 'drill', plant: 'air-20ft-ci', fault: 'none', at: { part: 'trafo', block: 1 }, title: 'Trafo: sargının en sıcak noktası',
    text: 'Kuru tip trafoda sensör sargının tek bir noktasını ölçer. En sıcak noktayı ve yalıtımın yaşlanmasını model yükten ve ortam sıcaklığından hesaplar.',
    beats: [
      { at: { part: 'trafo', block: 1 }, caption: 'Trafo köşkü', ms: 2500 },
      { at: { part: 'trafo', block: 1, component: 1 }, explode: true, caption: 'Sargı kesiti', ms: 11000 },
    ] },
  { chapter: 'coupling', plant: 'own', fault: 'hvac-fail', at: { block: 1 }, title: 'Bir arıza, etkilenen üç sistem',
    text: 'Soğutma ünitesi durursa hücreler ısınır, BMS akımı kısar, PCS istenen gücü veremez ve EMS planı eksik kalır.',
    beats: [{ ms: 1800 }, { ms: 1800 }, { ms: 1800 }, { ms: 7000 }] },
  { chapter: 'whatif', plant: 'own', fault: 'none', at: {}, pick: 'pcs:1', title: 'Önce dene, sonra değiştir',
    text: 'Daha büyük bir PCS almadan önce ikizde denenir. İkiz aynı kuralları çalıştırır ve neyin uymadığını gösterir.',
    beats: [{ caption: 'Parça değişir', ms: 2000 }, { caption: 'İkiz kuralları çalıştırır', ms: 2800 }, { caption: 'Karar', ms: 8000 }] },
  { chapter: 'scada', plant: 'utility-200', fault: 'none', at: { part: 'scada', block: 1 }, title: 'Sahadan ikize: SCADA',
    text: 'BMS, PCS ve sayaçlar ölçer; SCADA toplar ve kaydeder. İkiz aynı günü modelle hesaplar; aradaki fark kapasite kaybını erken gösterir.',
    beats: [{ ms: 14000 }] },
  { chapter: 'ai', plant: 'own', fault: 'none', at: {}, title: 'SantralPilot AI',
    text: 'SantralPilot AI bir alarmı ikizin modelleriyle ve bakım geçmişiyle birlikte açıklar. Öneriyi kaynağıyla verir, kararı ekip verir.' },
]

export const stagePlant = (stage: StagePlant, own: Plant) => (stage === 'own' ? own : templateById(stage)!.make())
/** The tour's own plants from small to large, for the scale bar. */
export const SCALE_STOPS: StagePlant[] = ['cabinet-215', 'air-20ft-ci', 'utility-200']

/** The plant the tour's simulations run on, the same whichever plant is open, so the numbers compare across sites. */
export const demoPlant = (): Plant => representativePlant()

// ——— Coupling: the same afternoon with the cooling unit running and stopped. ———

export type Coupling = { ok: Run; fault: Run; chargeDerateC: number; dischargeDerateC: number }
type Run = { cellC: number; limitedMin: number; chargedMWh: number }
/** A hot afternoon: an hour and a half at full discharge, then as long at full charge, with block 1's cooling unit
 *  running and stopped. Block 1's hottest cell, how long the BMS held its racks back for temperature, and the energy
 *  that went into the battery while charging. */
export function coupling(plant: Plant = demoPlant()): Coupling {
  const r = ratings(plant), turn = 1.5 * 3600
  const run = (fault: FaultScenario): Run => {
    const sim = createSim({ soc: 95, power: r.plantMW, rackTemp: 32, plant, blocks: plant.blocks, faults: scenarioFaults(fault, plant, plant.blocks),
      climate: { ambientAt: () => 38 } })
    const { racks, perRack } = sim.params
    let hottest = 0, limitedS = 0
    advanceSim(sim, (tS) => (tS < turn ? r.plantMW : -r.plantMW), 2 * turn, 30, (s, _from, dtS) => {
      for (let i = 0; i < racks * perRack; i++) hottest = Math.max(hottest, s.temp[i])
      if (s.rackLimit.slice(0, racks).some((reason) => reason === 'temperature')) limitedS += dtS
    })
    return { cellC: hottest, limitedMin: limitedS / 60, chargedMWh: simTotals(sim).chargedMWh }
  }
  const from = (table: [number, number][]) => table.find(([, share], i) => share === 1 && table[i + 1]?.[1] < 1)?.[0] ?? 45
  return { ok: run('none'), fault: run('hvac-fail'), chargeDerateC: from(CHARGE_DERATE), dischargeDerateC: from(DISCHARGE_DERATE) }
}

// ——— What-if: a larger converter tried on the plant before anything is bought. ———

export type WhatIf = { from: string; to: string; fromKVA: number; toKVA: number; before: Check[]; after: Check[] }
export function whatIf(plant: Plant): WhatIf {
  const next = PCS_MODELS.find((model) => model.ratedKVA > plant.pcs.ratedKVA && !model.kind) ?? byId(PCS_MODELS, 'pcs-3450')
  const changed = { ...plant, pcs: { ...next } }
  return { from: plant.pcs.label, to: next.label, fromKVA: plant.pcs.ratedKVA, toKVA: next.ratedKVA, before: checks(plant), after: checks(changed) }
}

// ——— Field: one day of measurements from the site against the model. ———

/** Share of the plant's power through a working day, positive discharging: charging at night and in the midday price
 *  trough, discharging at the morning and evening peaks, with small frequency-response moves all day. */
function dayRequest(tS: number, plantMW: number) {
  const h = tS / 3600
  const base = h >= 1 && h < 4 ? -.3 : h >= 7 && h < 9 ? .4 : h >= 11 && h < 15 ? -.25 : h >= 17 && h < 21 ? .35 : 0
  const fcr = .03 * Math.sin(tS / 97) + .02 * Math.sin(tS / 31 + 1)
  return plantMW * (base + fcr)
}
export const FIELD_GAP = { fromH: 13, toH: 13.75 }
/** A day of field data, a sample every five minutes as a SCADA historian keeps it: the plant run with cells that have
 *  lost some capacity, a BMS that reports the charge in half-percent steps, temperature noise and a three-quarter-hour
 *  communication gap. The same day replayed through the model with new cells; where the two part, the capacity lost. */
export function fieldDay(plant: Plant, blocks: number, trueSoh = 91) {
  const r = ratings(plant)
  const sim = createSim({ plant, blocks, soc: 30, power: 0, rackTemp: 27, soh: trueSoh })
  let seed = 11
  const noise = () => { seed = (seed * 16807) % 2147483647; return (seed / 2147483647 - .5) * 2 }
  const samples: (FieldSample & { gap: boolean })[] = []
  for (let tS = 0; tS <= 24 * 3600; tS += 300) {
    if (tS) advanceSim(sim, (t) => dayRequest(t, r.plantMW), 300, 30)
    const reading = simReadings(sim), h = tS / 3600
    samples.push({ tS, powerMW: +reading.battery.toFixed(3), soc: Math.round(reading.soc * 2) / 2, rackTemp: +(reading.rack + .2 * noise()).toFixed(2),
      gap: h > FIELD_GAP.fromH && h < FIELD_GAP.toH })
  }
  const received = samples.filter((s) => !s.gap)
  const comparison = compareWithModel(plant, blocks, received, 100)
  const model = new Map((comparison?.rows ?? []).map((row) => [row.tS, row.modelSoc]))
  return {
    rows: samples.map((s) => ({ tS: s.tS, powerMW: s.powerMW, field: s.gap ? null : s.soc, model: model.get(s.tS) ?? null })),
    sohEstimate: comparison?.sohEstimate ?? null,
    plantMW: r.plantMW,
  }
}
export type FieldDay = ReturnType<typeof fieldDay>
/** The field day as the stage keeps it: the demo plant's run, rounded, so the stage shows it at once instead of
 *  running the model each time. A test checks it is still what the model gives. */
export function savedDay(day: FieldDay): FieldDay {
  const round = (v: number | null, k: number) => (v === null ? null : Math.round(v * k) / k + 0)
  return {
    rows: day.rows.map((row) => ({ tS: row.tS, powerMW: round(row.powerMW, 1000)!, field: row.field, model: round(row.model, 100) })),
    sohEstimate: round(day.sohEstimate, 10), plantMW: day.plantMW,
  }
}
