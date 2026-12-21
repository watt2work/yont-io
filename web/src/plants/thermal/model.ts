import profile from './profile.json' with { type: 'json' }
import type { Asset } from '../../api'

export const sensors = profile.sensors
export type Signal = keyof typeof sensors
export const signals = Object.keys(sensors) as Signal[]
export type Frame = Record<Signal, number>
export const stepSeconds = 5
export const duration = 900

export function hasThermalTwin(asset: Asset | undefined, site: Asset | undefined, demo?: string) {
  if (!asset || ['site','storage','battery'].includes(asset.kind)) return false
  if (!['generator', 'unit', 'generating_unit'].includes(asset.kind) && asset.attributes?.fleet_unit !== true) return false
  if (asset.attributes?.plants_model) return asset.attributes.plants_model === profile.id
  // Older fleet packages declare only technology and the unit's aggregate MW meter.
  return demo === 'fleet-demo' && (asset.technology || site?.technology) === 'gas'
}

export const scenarios = {
  ramp: { name: 'Yük artışı', detail: 'Gaz türbini yükü yükselir. Atık ısı kazanı ve buhar üretimi daha yavaş yanıt verir.', parameter: 'Nominal güce göre yük değişimi', unit: '%', min: 2, max: 20, initial: 12 },
  turndown: { name: 'Kısmi yüke geçiş', detail: 'Talep düşerken yakıt debisi, buhar basıncı ve net üretim yeni yükte dengelenir.', parameter: 'Nominal güce göre yük değişimi', unit: '%', min: 2, max: 25, initial: 15 },
  ambient: { name: 'Sıcak hava dalgası', detail: 'Emiş havası ısınır. Azalan hava yoğunluğu gaz türbini gücünü, ardından buhar çevrimini etkiler.', parameter: 'Hava sıcaklığı artışı', unit: '°C', min: 3, max: 20, initial: 12 },
  cooling: { name: 'Soğutma suyunun ısınması', detail: 'Sirkülasyon suyu ısındıkça kondenser basıncı yükselir ve buhar türbininin ürettiği güç azalır.', parameter: 'Su sıcaklığı artışı', unit: '°C', min: 2, max: 10, initial: 6 },
  recovery: { name: 'Kazan ısı transferinde azalma', detail: 'Atık ısı kazanında ısı geri kazanımı azalır. Baca gazı sıcaklığı yükselirken buhar debisi düşer.', parameter: 'Isı geri kazanımı kaybı', unit: '%', min: 3, max: 20, initial: 12 },
  filter: { name: 'Emiş filtresinde kirlenme', detail: 'Filtre üzerindeki basınç farkı artar. Kompresör çıkış basıncı ve gaz türbini gücü düşer, buhar çevrimi gecikmeli yanıt verir.', parameter: 'Ek filtre basınç kaybı', unit: 'mbar', min: 2, max: 8, initial: 5 },
  circulation: { name: 'Soğutma suyu debisinin azalması', detail: 'Debi düştükçe aynı ısı daha az suya aktarılır. Su çıkış sıcaklığı ve kondenser basıncı yükselir.', parameter: 'Sirkülasyon debisinde azalma', unit: '%', min: 5, max: 30, initial: 20 },
  auxiliary: { name: 'İç tüketim artışı', detail: 'Yardımcı ekipmanlar daha fazla güç çeker. Türbinlerin brüt üretimi sabit kalırken şebekeye verilen net güç düşer.', parameter: 'Nominal güce göre ek iç tüketim', unit: '%', min: 1, max: 5, initial: 3 },
} as const
export type Scenario = keyof typeof scenarios

export function initialFrame(capacity: number, observed: Partial<Frame>) {
  const mw = observed.active_power
  // Reference curves represent a synchronised unit between 40% and 100% of its rating.
  const useMeter = capacity > 0 && mw !== undefined && mw >= .4 * capacity && mw <= capacity
  const load = useMeter ? mw / capacity : profile.referenceLoad
  const frame = {} as Frame
  for (const signal of signals) {
    const spec = sensors[signal]
    frame[signal] = (useMeter ? observed[signal] : undefined)
      ?? (spec.offset + spec.gain * load) * (spec.perMW ? capacity : 1)
  }
  return { frame, useMeter }
}

const approach = (current: number, target: number, seconds: number) =>
  current + (target - current) * (1 - Math.exp(-stepSeconds / seconds))

// Lumped, incremental responses around a frozen operating point. Load is per unit of nameplate.
// Gas-path response is faster than drum/steam response. The condenser has a separate thermal lag.
export function simulate(capacity: number, base: Frame, scenario: Scenario, magnitude: number): Frame[] {
  const frames = [base]
  const initialLoad = base.active_power / capacity
  const change = Math.max(scenarios[scenario].min, Math.min(scenarios[scenario].max, magnitude))
  const requestedLoad = scenario === 'ramp' ? change / 100 : scenario === 'turndown' ? -change / 100 : 0
  const loadTarget = Math.max(.4 - initialLoad, Math.min(1 - initialLoad, requestedLoad))
  let fuelLoad = 0, air = 0, water = 0, gasLoad = 0, steamLoad = 0, heatLoss = 0, backPressure = 0
  let filterLoss = 0, flowReduction = 0, extraAuxiliary = 0
  const initialWaterRise = Math.max(0, base.cooling_water_outlet_temperature - base.cooling_water_inlet_temperature)
  for (let time = stepSeconds; time <= duration; time += stepSeconds) {
    const ramp = Math.min(time / 120, 1)
    fuelLoad = approach(fuelLoad, loadTarget * ramp, 30)
    air = approach(air, scenario === 'ambient' ? change * ramp : 0, 60)
    water = approach(water, scenario === 'cooling' ? change * ramp : .35 * air, 100)
    filterLoss = approach(filterLoss, scenario === 'filter' ? change * ramp : 0, 55)
    flowReduction = approach(flowReduction, scenario === 'circulation' ? change * ramp / 100 : 0, 65)
    extraAuxiliary = approach(extraAuxiliary, scenario === 'auxiliary' ? capacity * change * ramp / 100 : 0, 25)
    gasLoad = approach(gasLoad, fuelLoad - initialLoad * (.0045 * air + .003 * filterLoss), 24)
    heatLoss = approach(heatLoss, scenario === 'recovery' ? change * ramp / 100 : 0, 90)
    steamLoad = approach(steamLoad, gasLoad - (initialLoad + gasLoad) * heatLoss, 145)
    // Approximate saturation-pressure change around the condenser's reference operating point.
    const waterRise = (initialWaterRise + 5 * steamLoad) / (1 - flowReduction)
    const meanWaterChange = water + .5 * (waterRise - initialWaterRise - 5 * steamLoad)
    backPressure = approach(backPressure, base.condenser_pressure * Math.expm1(.054 * meanWaterChange)
      + sensors.condenser_pressure.gain * steamLoad, 55)
    const value = { ...base }
    const naturalAuxiliary = capacity * .03 * (.68 * gasLoad + .32 * steamLoad)
    value.auxiliary_power += naturalAuxiliary + extraAuxiliary
    const gasPowerChange = capacity * .68 * gasLoad
    const steamPowerChange = capacity * (.32 * steamLoad - .0035 * backPressure)
    value.active_power = Math.max(0, Math.min(capacity, base.active_power + gasPowerChange + steamPowerChange - extraAuxiliary))
    // Preserve any measured baseline residual. Allocate the incremental balance to the two generators.
    value.gt_gross_power += capacity * sensors.gt_gross_power.gain * gasLoad
    value.st_gross_power += value.active_power - base.active_power + value.auxiliary_power - base.auxiliary_power
      - (value.gt_gross_power - base.gt_gross_power)
    value.intake_air_temperature += air
    value.inlet_filter_dp += filterLoss + sensors.inlet_filter_dp.gain * gasLoad
    value.compressor_discharge_temperature += sensors.compressor_discharge_temperature.gain * gasLoad + 1.2 * air
    value.compressor_discharge_pressure += sensors.compressor_discharge_pressure.gain * gasLoad
    value.fuel_gas_flow += capacity * sensors.fuel_gas_flow.gain * fuelLoad
    value.gt_exhaust_temperature += sensors.gt_exhaust_temperature.gain * fuelLoad + .6 * air
    value.main_steam_pressure += sensors.main_steam_pressure.gain * steamLoad
    value.main_steam_temperature += sensors.main_steam_temperature.gain * steamLoad
    value.stack_temperature += sensors.stack_temperature.gain * gasLoad + 140 * heatLoss
    value.feedwater_inlet_temperature += sensors.feedwater_inlet_temperature.gain * steamLoad
    value.drum_pressure += sensors.drum_pressure.gain * steamLoad
    value.steam_flow += capacity * sensors.steam_flow.gain * steamLoad
    value.feedwater_flow += capacity * sensors.feedwater_flow.gain * steamLoad
    value.cooling_water_inlet_temperature += water
    value.cooling_water_outlet_temperature += water + waterRise - initialWaterRise
    value.cooling_water_flow = (base.cooling_water_flow + capacity * sensors.cooling_water_flow.gain * steamLoad) * (1 - flowReduction)
    value.condenser_pressure += backPressure
    frames.push(value)
  }
  return frames
}
