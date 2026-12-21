import reference from './reference.json' with { type: 'json' }

export const scenarios = {
  clear:     { name: 'Açık gökyüzü', parameter: '', unit: '', initial: 0, max: 0 },
  cloud:     { name: 'Bulut geçişi', parameter: 'Işınım kaybı', unit: '%', initial: 65, max: 100 },
  shade:     { name: 'B grubunda kısmi gölgelenme', parameter: 'B grubunda ışınım kaybı', unit: '%', initial: 70, max: 100 },
  cooling:   { name: 'İnvertör soğutma kaybı', parameter: 'Soğutma kaybı', unit: '%', initial: 80, max: 100 },
  heat:      { name: 'Sıcak hava dalgası', parameter: 'Ortam sıcaklığı artışı', unit: '°C', initial: 15, max: 30 },
  soiling:   { name: 'Panel kirlenmesi', parameter: 'Optik kayıp', unit: '%', initial: 18, max: 60 },
  inverter:  { name: 'İnvertör devre dışı', parameter: 'Devre dışı kapasite', unit: '%', initial: 50, max: 100 },
  grid:      { name: 'Şebekeye veriş sınırı', parameter: 'İzin verilen çıkış', unit: '%', initial: 40, max: 100 },
  charge:    { name: 'Fazla üretimle şarj', parameter: 'Batarya gücü', unit: '%', initial: 80, max: 100 },
  discharge: { name: 'Bataryadan destek', parameter: 'Batarya gücü', unit: '%', initial: 80, max: 100 },
} as const
export type Scenario = keyof typeof scenarios
export type SensorId = keyof typeof reference.sensors
export interface Ratings { pvMW: number; storageMW: number; storageMWh: number }
export interface Conditions { poa: number; ambient: number; soc: number }
export interface Experiment extends Conditions { scenario: Scenario; intensity: number; minutes: number }
export type SolarFrame = Record<SensorId, number> & { minute: number; energy: number; curtailed: number; cloudShade: number }

export const hasStorage = (ratings: Ratings) => ratings.storageMW > 0 && ratings.storageMWh > 0
const instrument = reference.inspection
const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(value, high))

export const thermalLimitFraction = (sinkC: number) =>
  clamp(1 - instrument.deratingPerC * Math.max(0, sinkC - instrument.deratingStartC), 0, 1)

function relax(previous: number, target: number, timeMinutes: number) {
  return previous + (target - previous) * (1 - Math.exp(-1 / timeMinutes))
}

// Two equally sized groups, each represented by a single monitored string at the common DC voltage.
function stringMeters(dcMW: number, nameplateMW: number, moduleC: number, ratioB: number) {
  if (dcMW <= 0) return { busV: 0, stringA: 0, stringB: 0 }
  const busV = instrument.stringVoltageV * (1 + instrument.voltageCoefficient * (moduleC - 25))
  const meanCurrent = instrument.stringCurrentA * dcMW / nameplateMW * instrument.stringVoltageV / busV
  const stringA = 2 * meanCurrent / (1 + ratioB)
  return { busV, stringA, stringB: stringA * ratioB }
}

// Minute-resolution energy balance for one PV unit and its selected AC-coupled battery.
// The reference uses the same weather and rating, with the battery idle.
export function simulate(ratings: Ratings, input: Experiment) {
  const pvRating = ratings.pvMW
  if (!Number.isFinite(pvRating) || pvRating <= 0) throw new RangeError('PV capacity')
  const minutes = clamp(Math.round(input.minutes), 1, 240)
  const intensity = clamp(input.intensity, 0, scenarios[input.scenario].max)
  const startingPoa = clamp(input.poa, 0, 1200)
  const startingAmbient = clamp(input.ambient, -30, 55)
  const capacity = hasStorage(ratings) ? ratings.storageMWh : 0
  const eta = reference.batteryEfficiency
  let stored = capacity * clamp(input.soc, 0, 100) / 100
  let module = startingAmbient + reference.temperatureRise * startingPoa
  const dcPower = (poa: number, temperature: number) => Math.max(0, pvRating * reference.dcAcRatio
    * poa / 1000 * (1 + reference.temperatureCoefficient * (temperature - 25)))
  // Solve the steady-state thermal ceiling so the clear-sky reference also holds at hot starts.
  const thermalCeiling = clamp((1 + instrument.deratingPerC * (instrument.deratingStartC - startingAmbient))
    / (1 + instrument.deratingPerC * instrument.sinkRiseC), 0, 1)
  const referenceMW = Math.min(pvRating * thermalCeiling, dcPower(startingPoa, module) * reference.inverterEfficiency)
  let previousPV = referenceMW
  let sink = startingAmbient + instrument.sinkRiseC * referenceMW / pvRating
  let oil = startingAmbient + instrument.oilRiseC * (referenceMW / pvRating) ** 2
  const rackAmbient = (ambient: number) => 21 + .18 * (ambient - 21)
  let rack = rackAmbient(startingAmbient)
  const frames: SolarFrame[] = []
  let energy = 0

  for (let minute = 0; minute <= minutes; minute++) {
    const fraction = minute / minutes
    const event = fraction >= .15 && fraction <= .85
    // Cloud edges ramp in and out. The other interventions use a step response.
    const cloud = event ? Math.sin(Math.PI * (fraction - .15) / .70) ** 2 : 0
    const cloudShade = input.scenario === 'cloud' ? intensity / 100 * cloud : 0
    const poa = startingPoa * (1 - cloudShade)
    const ambient = startingAmbient + (event && input.scenario === 'heat' ? intensity : 0)
    const optical = event && input.scenario === 'soiling' ? 1 - intensity / 100 : 1
    const equilibrium = ambient + reference.temperatureRise * poa
    module = relax(module, equilibrium, reference.thermalTimeMinutes)
    const ratioB = event && input.scenario === 'shade' ? 1 - intensity / 100 : 1
    const availableDC = dcPower(poa * optical * (1 + ratioB) / 2, module)
    const coolingLoss = event && input.scenario === 'cooling' ? intensity / 100 : 0
    sink = relax(sink, ambient + instrument.sinkRiseC * previousPV / pvRating * (1 + 3 * coolingLoss), instrument.sinkTimeMinutes)
    const thermalLimit = thermalLimitFraction(sink)
    const available = event && input.scenario === 'inverter' ? 1 - intensity / 100 : 1
    const availableAC = Math.min(pvRating * thermalLimit, availableDC * reference.inverterEfficiency) * available
    let requested = 0
    let exportLimit = Infinity
    if (event && input.scenario === 'grid') {
      exportLimit = pvRating * intensity / 100
      requested = -Math.max(0, availableAC - exportLimit)
    } else if (event && input.scenario === 'charge') {
      requested = -Math.min(availableAC, ratings.storageMW * intensity / 100)
    } else if (event && input.scenario === 'discharge') {
      requested = ratings.storageMW * intensity / 100
    }
    // Positive power discharges into the AC bus. Each interval lasts 1/60 hour.
    const maxCharge = Math.min(ratings.storageMW, (capacity - stored) * 60 / eta)
    const maxDischarge = Math.min(ratings.storageMW, stored * 60 * eta)
    const battery = capacity ? clamp(requested, -maxCharge, maxDischarge) || 0 : 0
    const curtailed = Math.max(0, availableAC + battery - exportLimit)
    const pv = availableAC - curtailed
    const net = pv + battery
    if (minute > 0) {
      stored = clamp(stored - (battery > 0 ? battery / eta : battery * eta) / 60, 0, capacity)
      energy += net / 60
    }
    // The DC meter reports power drawn by the operating inverters after clipping and curtailment.
    const dc = pv / reference.inverterEfficiency
    previousPV = pv
    oil = relax(oil, ambient + instrument.oilRiseC * (pv / pvRating) ** 2, instrument.oilTimeMinutes)
    const batteryLoad = capacity ? Math.abs(battery) / ratings.storageMW : 0
    rack = relax(rack, rackAmbient(ambient) + instrument.rackRiseC * batteryLoad ** 2, instrument.rackTimeMinutes)
    const mv = pv * 1000 / (Math.sqrt(3) * instrument.mvLineKV * instrument.powerFactor)
    frames.push({ minute, poa, ambient, module, dc, pv, battery, soc: capacity ? 100 * stored / capacity : 0,
      ...stringMeters(dc, pvRating * reference.dcAcRatio, module, ratioB), sink, oil, mv, rack,
      net, energy, curtailed, cloudShade })
  }
  return { frames, referenceMW, referenceMWh: referenceMW * minutes / 60, energy: frames[minutes].energy }
}
