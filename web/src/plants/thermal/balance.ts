import { stepSeconds, type Frame, type Signal } from './model'

type Times = Partial<Record<Signal, number>>
const waterHeatCapacity = 4.18 // kJ/(kg K), liquid water
const gasHeatingValue = 48 // MJ/kg, assumed lower heating value

export function cycleBalance(values: Partial<Frame>, times?: Times) {
  // Each calculation uses only its own good inputs. A missing power meter does not hide the water balance.
  function read(...signals: Signal[]) {
    const readings = signals.map(key => values[key])
    if (!readings.every((v): v is number => typeof v === 'number' && Number.isFinite(v))) return
    if (times) {
      const stamps = signals.map(key => times[key])
      if (!stamps.every((v): v is number => typeof v === 'number' && Number.isFinite(v))
        || Math.max(...stamps) - Math.min(...stamps) > stepSeconds * 1000) return
    }
    return readings
  }

  const electrical = read('gt_gross_power', 'st_gross_power', 'auxiliary_power')
  const netAndFuel = read('active_power', 'fuel_gas_flow')
  const temperatures = read('cooling_water_inlet_temperature', 'cooling_water_outlet_temperature')
  const water = read('cooling_water_inlet_temperature', 'cooling_water_outlet_temperature', 'cooling_water_flow')
  return {
    net: electrical && electrical[0] + electrical[1] - electrical[2],
    efficiency: netAndFuel && netAndFuel[1] > 0 ? 100 * netAndFuel[0] / (netAndFuel[1] * gasHeatingValue / 3.6) : undefined,
    waterRise: temperatures && temperatures[1] - temperatures[0],
    rejectedHeat: water && water[2] >= 0 ? water[2] * waterHeatCapacity * (water[1] - water[0]) / 3600 : undefined,
  }
}
