import type { Frame, Scenario, Signal } from './simulation'

type Event = { label: string; channel: Signal; time: number; value: number; delta?: number }
type Deviation = [label: string, channel: Signal, direction: 1 | -1]
const effects: Record<Scenario, Deviation[]> = {
  normal: [],
  gust: [['Rüzgâr hızında en büyük artış','wind_speed',1],['Güçte en büyük artış','active_power',1]],
  storm: [['Rüzgâr hızında en büyük artış','wind_speed',1]],
  yaw: [['En büyük yön sapması farkı','yaw_error',1],['En büyük güç kaybı','active_power',-1]],
  icing: [['Titreşimde en büyük artış','bearing_vibration',1],['En büyük güç kaybı','active_power',-1]],
  cooling: [['Yağ sıcaklığında en büyük artış','gearbox_oil_temperature',1],['Sargı sıcaklığında en büyük artış','generator_temperature',1]],
  curtailment: [['En büyük güç kaybı','active_power',-1],['Hatvede en büyük artış','blade_pitch',1]],
  lubrication: [['Basınçta en büyük düşüş','gearbox_oil_pressure',-1],['Yağ sıcaklığında en büyük artış','gearbox_oil_temperature',1]],
  bearing: [['Titreşimde en büyük artış','bearing_vibration',1],['Yatak sıcaklığında en büyük artış','main_bearing_temperature',1]],
}

export function scenarioEvents(scenario: Scenario, frames: Frame[], normal: Frame[]) {
  const events: Event[] = []
  for (const [label,channel,direction] of effects[scenario]) {
    let maximum = 1e-8, peak: Frame | undefined
    frames.forEach((frame,i) => {
      const difference = direction * (frame[channel] - normal[i][channel])
      if (difference > maximum) { maximum = difference; peak = frame }
    })
    if (peak) events.push({ label, channel, time: peak.time, value: peak[channel], delta: maximum*direction })
  }
  if (scenario === 'storm') {
    const stop = frames.find(f => f.state === 'Fırtına duruşu')
    if (stop) {
      events.push({ label:'Fırtına duruşuna giriş', channel:'active_power', time:stop.time, value:stop.active_power })
      const restart = frames.find(f => f.time > stop.time && f.active_power > 0)
      if (restart) events.push({ label:'Üretime dönüş', channel:'active_power', time:restart.time, value:restart.active_power })
    }
  }
  return events.sort((a,b) => a.time - b.time)
}
