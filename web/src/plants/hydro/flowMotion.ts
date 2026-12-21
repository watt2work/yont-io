import { duration, playbackRate, reference, secondsPerStep, type Frame, type Values } from './model'

export interface WaterwayPose {
  head: number|null; tail: number|null; gate: number|null; flow: number|null; spill: number|null
  rackLoss: number|null
  turbineTravel: number; spillTravel: number
}
export type ScenarioClock = { frames: Frame[]; seconds: () => number }
export function meanVelocity(discharge: number|null) {
  return discharge === null ? null : discharge / (Math.PI * (reference.penstockDiameter / 2) ** 2)
}
export function observedPose(values: Values, turbineTravel: number, spillTravel: number): WaterwayPose {
  return {head:values.headwater_level,tail:values.tailwater_level,gate:values.guide_vane_position,
    flow:values.turbine_flow,spill:values.spillway_flow,rackLoss:null,turbineTravel,spillTravel}
}
export function scenarioPose(frames: Frame[], time: number, designFlow: number): WaterwayPose {
  const seconds = Math.min(duration, Math.max(0,time))
  const i = Math.floor(seconds / secondsPerStep), a = frames[i], b = frames[Math.min(i+1,frames.length-1)]
  const dt = seconds - a.seconds, fraction = dt / secondsPerStep
  const between = (x: number,y: number) => x + (y-x)*fraction
  const flow = between(a.turbine_flow,b.turbine_flow), spill = between(a.spillway_flow,b.spillway_flow)
  // Integrate the interpolated discharge exactly inside each five-second interval.
  // Normalizing by rated discharge and display speed gives repeatable visual travel on a seek.
  const travel = (volume:number, start:number, current:number) => (volume + (start+current)*dt/2)/(designFlow*playbackRate)
  return {head:between(a.headwater_level,b.headwater_level),tail:between(a.tailwater_level,b.tailwater_level),
    gate:between(a.guide_vane_position,b.guide_vane_position),flow,spill,rackLoss:between(a.rackLoss,b.rackLoss),
    turbineTravel:travel(a.turbineVolume,a.turbine_flow,flow),spillTravel:travel(a.spillVolume,a.spillway_flow,spill)}
}
