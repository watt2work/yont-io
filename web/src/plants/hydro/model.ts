import type { Asset } from '../../api'
import reference from './reference.json' with { type: 'json' }

export { reference }
export type Channel = keyof typeof reference.sensors
export type Values = Record<Channel, number | null>
export const channels = Object.keys(reference.sensors) as Channel[]
export const secondsPerStep = 5
export const duration = 1800
export const playbackRate = 30

export function isHydroUnit(asset?: Asset, plant?: Asset) {
  if (!asset || (asset.technology || plant?.technology) !== 'hydro') return false
  return ['generator', 'generating_unit', 'unit', 'turbine'].includes(asset.kind) || asset.attributes?.fleet_unit === true
}

export const presets = {
  steady:  { title: 'Dengeli üretim', text: 'Gelen su ile türbin debisi dengedeyken üretimi izleyin.', inflow: 72, gate: 72, levelOffset: 0 },
  dry:     { title: 'Düşük su gelişi', text: 'Rezervuar beslemesi azalırken su seviyesini ve üretimi karşılaştırın.', inflow: 25, gate: 47, levelOffset: -3.2 },
  freshet: { title: 'Yüksek su gelişi', text: 'Artan suyun türbin ve dolusavak arasında nasıl paylaşıldığını izleyin.', inflow: 160, gate: 76, levelOffset: 1.25 },
  ramp:    { title: 'Yük alma', text: 'Ayar kanatları altı dakikada hedef açıklığa ulaşırken güç eğrisini izleyin.', inflow: 90, gate: 94, levelOffset: 0 },
  stop:    { title: 'Planlı duruş', text: 'Ayar kanatları dört dakikada kapanırken türbin debisini ve kalan suyu izleyin.', inflow: 65, gate: 0, levelOffset: 0 },
  rack:    { title: 'Izgarada birikme', text: 'Su alma ızgarasındaki kayıp 5. ve 15. dakikalar arasında artar.', inflow: 82, gate: 82, levelOffset: 0 },
  tail:    { title: 'Mansap kabarması', text: 'Mansap seviyesi 5. ve 15. dakikalar arasında yükselirken kullanılabilir düşü azalır.', inflow: 82, gate: 82, levelOffset: 0 },
}
export type Scenario = keyof typeof presets
export const disturbances = {
  rack: { label: 'Anma debisinde ilave ızgara kaybı', initial: 3, max: 6 },
  tail: { label: 'Dış etkiden mansap kot artışı', initial: 4, max: 8 },
}
export function disturbance(scenario: Scenario) {
  return scenario === 'rack' || scenario === 'tail' ? disturbances[scenario] : undefined
}
export type Frame = Record<Channel, number> & {
  seconds: number; energy: number; inflow: number; storageRate: number; storageChange: number
  grossHead: number; rackLoss: number; pipeLoss: number; backwater: number
  turbineVolume: number; spillVolume: number
}

export function ratedFlow(capacity: number) {
  return capacity * 1e6 / (reference.density * reference.gravity * reference.designHead * reference.efficiency)
}

export function runScenario(scenario: Scenario, capacity: number, inflowPercent: number, gatePercent: number,
  magnitude = disturbance(scenario)?.initial ?? 0): Frame[] {
  const r = reference
  const design = ratedFlow(capacity)
  const area = design * r.storageSecondsPerMetre
  const inflow = design * inflowPercent / 100
  const startGate = scenario === 'ramp' ? 32 : scenario === 'stop' ? 74 : gatePercent
  const targetGate = scenario === 'stop' ? 0 : gatePercent
  const rampSeconds = scenario === 'ramp' ? 360 : 240
  const initialLevel = r.headwater + presets[scenario].levelOffset
  let level = initialLevel
  let temperature = 40 + 24 * startGate / 100
  let energy = 0
  let turbineVolume = 0, spillVolume = 0
  const frames: Frame[] = []

  for (let seconds = 0; seconds <= duration; seconds += secondsPerStep) {
    const gate = startGate + (targetGate - startGate) * Math.min(1, seconds / rampSeconds)
    const progress = Math.max(0, Math.min(1, (seconds - 300) / 600))
    const rackCoefficient = scenario === 'rack' ? magnitude * progress : 0
    const backwater = scenario === 'tail' ? magnitude * progress : 0
    const opening = gate / 100
    // Additional screen loss varies with Q². Solve the gate-flow relation for Q
    // so the same loss also reduces discharge, without an iterative solver.
    const available = Math.max(0, level - r.tailwater - backwater)
    const flow = design * opening * Math.sqrt(available / (r.headwater - r.tailwater + rackCoefficient * opening ** 2))
    const spill = design * Math.max(0, level - r.crest) ** 1.5
    const tail = r.tailwater + r.tailwaterRise * ((flow + spill) / design) ** 1.35 + backwater
    const grossHead = level - tail
    const flowSquared = (flow / design) ** 2
    const rackLoss = rackCoefficient * flowSquared, pipeLoss = r.lossAtDesignFlow * flowSquared
    const head = Math.max(0, grossHead - pipeLoss - rackLoss)
    const storageRate = inflow - flow - spill
    const power = Math.min(capacity, r.density * r.gravity * flow * head * r.efficiency / 1e6)
    const previous = frames.at(-1)
    if (previous) {
      energy += (previous.active_power + power) * .5 * secondsPerStep / 3600
      turbineVolume += (previous.turbine_flow + flow) * .5 * secondsPerStep
      spillVolume += (previous.spillway_flow + spill) * .5 * secondsPerStep
    }
    frames.push({
      seconds, energy, turbineVolume, spillVolume, inflow, storageRate, storageChange: (level-initialLevel)*area,
      grossHead, rackLoss, pipeLoss, backwater, headwater_level: level, tailwater_level: tail, net_head: head,
      turbine_flow: flow, spillway_flow: spill, guide_vane_position: gate,
      penstock_pressure: r.density * r.gravity * head / 1e5, bearing_temperature: temperature, active_power: power,
    })
    // Storage gain equals inflow minus both discharge paths over this interval.
    level += storageRate * secondsPerStep / area
    temperature += (40 + 24 * power / capacity - temperature) * (1 - Math.exp(-secondsPerStep / 360))
  }
  return frames
}

export function timeLabel(seconds: number) {
  return Math.floor(seconds / 60).toString().padStart(2, '0') + ':' + (seconds % 60).toString().padStart(2, '0')
}
