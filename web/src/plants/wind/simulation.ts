import reference from './reference.json' with { type: 'json' }

export { reference }
export type Signal = keyof typeof reference.sensors
export type Channels = Record<Signal, number>
export const signals = Object.keys(reference.sensors) as Signal[]
export const scenarios = {
  normal: ['Normal işletme', 'Sabit ortalama rüzgârda doğal hız değişimini ve türbin tepkisini izleyin.'],
  gust: ['Rüzgâr hamlesi', 'Kısa süreli rüzgâr artışında rotorun ve kanat açısının tepkisini izleyin.'],
  storm: ['Fırtına geçişi', 'Rüzgâr kesme hızını aştığında duruşu ve rüzgâr yatıştığında yeniden kalkışı izleyin.'],
  yaw: ['Yön sapması', 'Rüzgâr yönündeki değişimin hizalama hatası ve üretim üzerindeki etkisini inceleyin.'],
  icing: ['Kanat buzlanması', 'Aerodinamik kayıp ve rotor dengesizliğinin güç ve titreşime etkisini inceleyin.'],
  cooling: ['Soğutma kaybı', 'Isı birikimini, gecikmeli soğumayı ve modele ait ısıl güç sınırlamasını izleyin.'],
  curtailment: ['Şebeke güç kısıtı', 'Geçici ihracat sınırının üretilen enerjiye ve kanat açısına etkisini inceleyin.'],
  lubrication: ['Yağlama basıncı kaybı', 'Yağ devresindeki basınç düşüşünü, gecikmeli yağ ısınmasını ve güç kaybını izleyin.'],
  bearing: ['Ana yatak sürtünmesi', 'Yük altındaki yatakta titreşimin artışını ve bunu izleyen sıcaklık değişimini karşılaştırın.'],
} as const
export type Scenario = keyof typeof scenarios
export type Settings = { scenario: Scenario; wind: number; severity: number; capacityMW?: number }
export type Frame = Channels & { time: number; state: string; angle: number }
export const step = 5
export const duration = 600
export const clamp = (n: number, low: number, high: number) => Math.max(low, Math.min(high, n))
const { cutIn, cutOut, ratedWind, ratedMW, minRPM, ratedRPM } = reference
const { training } = reference

function oilSupply(load: number, turning: boolean) {
  return turning ? training.oilPressureRunning + training.oilPressureLoadGain * load : training.oilPressureIdle
}

function powerFraction(wind: number) {
  return clamp((wind ** 3 - cutIn ** 3) / (ratedWind ** 3 - cutIn ** 3), 0, 1)
}
function targetRPM(wind: number) {
  return minRPM + (ratedRPM - minRPM) * clamp((wind - cutIn) / (ratedWind - cutIn), 0, 1)
}
function approach(previous: number, target: number, seconds: number) {
  return previous + (target - previous) * (1 - Math.exp(-step / seconds))
}

// Reduced-order training model. The gross turbine specifications are from NREL Table 1-1.
// Disturbances, response times, thermal derating and restart dwell are illustrative.
export function simulate(settings: Settings) {
  const base = clamp(settings.wind, 2, 20)
  const strength = clamp(settings.severity, 0, 100) / 100
  const capacity = settings.capacityMW ?? ratedMW
  const powerScale = Number.isFinite(capacity) && capacity > 0 ? capacity / ratedMW : 1
  const initialLoad = powerFraction(base)
  let oil = 41 + 19 * initialLoad, generator = 46 + 29 * initialLoad
  let pressure = oilSupply(initialLoad, base >= cutIn), healthyPressure = pressure
  let bearingTemp = training.bearingTempIdle + training.bearingTempLoadGain * initialLoad
  let rpm = base < cutIn ? 0 : targetRPM(base), power = ratedMW * initialLoad
  let pitch = base < cutIn ? 85 : Math.max(0, (base - ratedWind) * 2.5)
  let yaw = 0, stormStop = false, belowRestart = 0, energy = 0, angle = 0
  const frames: Frame[] = []
  for (let time = 0; time <= duration; time += step) {
    // Both comparison runs see exactly the same background wind.
    const ambient = base + .35 * Math.sin(time / 27) + .18 * Math.sin(time / 11)
    const rise = clamp((time - 100) / 90, 0, 1)
    const decay = clamp((500 - time) / 100, 0, 1)
    const pulse = strength * Math.min(rise, decay)
    const disturbance = (id: Scenario) => settings.scenario === id ? pulse : 0
    const gust = settings.scenario === 'gust' ? strength * Math.exp(-(((time - 255) / 53) ** 2)) : 0
    const wind = ambient + 8 * gust + 21 * disturbance('storm')
    if (wind >= cutOut) { stormStop = true; belowRestart = 0 }
    if (stormStop) {
      belowRestart = wind <= cutOut - 4 ? belowRestart + step : 0
      if (belowRestart >= 60) stormStop = false
    }
    const idle = wind < cutIn || stormStop
    yaw = approach(yaw, 2 * Math.sin(time / 41) + 42 * disturbance('yaw'), 22)
    const ice = disturbance('icing'), cooling = disturbance('cooling'), curtail = disturbance('curtailment')
    const friction = disturbance('bearing') * rpm / ratedRPM
    const nominalPressure = oilSupply(power / ratedMW, !idle)
    pressure = approach(pressure, nominalPressure * (1 - .78 * disturbance('lubrication')), 8)
    healthyPressure = approach(healthyPressure, nominalPressure, 8)
    const pressureDeficit = Math.max(0, 1 - pressure / healthyPressure)
    const capture = Math.cos(yaw * Math.PI / 180) ** 3 * (1 - .48 * ice)
    const available = ratedMW * powerFraction(wind) * capture * (1 - .10 * friction - .12 * pressureDeficit)
    const thermalLimit = clamp(1 - Math.max(0, oil - 72) * .025, .35, 1)
    const limit = Math.min(1 - .75 * curtail, thermalLimit)
    const target = idle ? 0 : Math.min(available, ratedMW * limit)
    const previousPower = power
    // Grid export drops on disconnect while the rotor continues to coast.
    power = idle ? 0 : approach(power, target, 9)
    const previousRPM = rpm
    rpm = approach(rpm, idle ? 0 : targetRPM(wind) * (1 - .14 * ice), idle ? 15 : 12)
    if (rpm < .04) rpm = 0
    pitch = approach(pitch, idle ? 85 : clamp((wind - ratedWind) * 2.5 + Math.max(0, available - target) * 7, 0, 82), 8)
    oil = approach(oil, 41 + 19 * power / ratedMW + 51 * cooling + 41 * pressureDeficit * rpm / ratedRPM, 75)
    bearingTemp = approach(bearingTemp, training.bearingTempIdle + training.bearingTempLoadGain * power / ratedMW + 31 * friction, 100)
    generator = approach(generator, 46 + 29 * power / ratedMW + 39 * cooling, 95)
    const vibration = .25 + 1.9 * power / ratedMW + 4 * ice * rpm / ratedRPM + .01 * Math.abs(yaw) + 3.8 * friction
    if (time > 0) angle += (previousRPM + rpm) / 2 * step * 2 * Math.PI / 60
    frames.push({ time, angle, wind_speed: wind, rotor_speed: rpm, blade_pitch: pitch, yaw_error: yaw,
      bearing_vibration: vibration, gearbox_oil_temperature: oil, generator_temperature: generator,
      main_bearing_temperature: bearingTemp, gearbox_oil_pressure: pressure, generator_speed: rpm * reference.gearboxRatio,
      active_power: power * powerScale, state: stormStop ? 'Fırtına duruşu' : idle ? 'Yetersiz rüzgâr' :
        target < available - .01 ? 'Güç sınırlı' : 'Üretimde' })
    if (time > 0) energy += (previousPower + power) / 2 * step / 3600 * powerScale
  }
  return { frames, energy }
}
export function timecode(seconds: number) {
  const whole = Math.floor(seconds)
  return String(Math.floor(whole / 60)).padStart(2, '0') + ':' + String(whole % 60).padStart(2, '0')
}
