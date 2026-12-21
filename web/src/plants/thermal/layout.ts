import type { Signal } from './model'

export const groups = {
  intake: { name: 'Hava emişi', point: 'intake_air_temperature', color: '#89c8e9' },
  gas: { name: 'Gaz türbini', point: 'gt_exhaust_temperature', color: '#ffb877' },
  hrsg: { name: 'Atık ısı kazanı', point: 'main_steam_pressure', color: '#f4cf78' },
  steam: { name: 'Buhar çevrimi', point: 'steam_flow', color: '#e0c3ff' },
  cooling: { name: 'Soğutma devresi', point: 'condenser_pressure', color: '#6de3d6' },
  generator: { name: 'Jeneratör', point: 'active_power', color: '#8bbaff' },
} as const
export type GroupId = keyof typeof groups
export const groupIds = Object.keys(groups) as GroupId[]
type Point = [number, number]
export type Position = [number, number, number]

// Independent image and metre coordinates identify the same instrument in both views.
type Anchor = { image: Point; label: Point; world: Position }
export const anchors: Record<Signal, Anchor> = {
  active_power: { image: [87, 67], label: [84, 86], world: [18, 4.1, 5] },
  intake_air_temperature: { image: [7, 48], label: [10, 33], world: [-22, 5, 4.5] },
  compressor_discharge_pressure: { image: [28, 62], label: [12, 37], world: [-15, 3.6, 5] },
  gt_exhaust_temperature: { image: [40, 59], label: [29, 77], world: [-7, 3.8, 5] },
  fuel_gas_flow: { image: [32, 54], label: [27, 76], world: [-11, 4, 5.5] },
  main_steam_pressure: { image: [56, 12], label: [45, 9], world: [1, 11.7, -4] },
  main_steam_temperature: { image: [64, 20], label: [58, 9], world: [4, 11.1, -3.5] },
  stack_temperature: { image: [32, 9], label: [43, 9], world: [-9.4, 13.3, -6] },
  steam_flow: { image: [62, 52], label: [60, 38], world: [5.5, 5.8, 5] },
  feedwater_flow: { image: [44, 84], label: [54, 74], world: [-.4, 1.9, 10] },
  condenser_pressure: { image: [79, 49], label: [82, 22], world: [16, 3.5, -.9] },
  cooling_water_inlet_temperature: { image: [91, 49], label: [85, 22], world: [22, 2.5, -3] },
  inlet_filter_dp: { image: [9, 48], label: [11, 32], world: [-21, 4.8, 4.5] },
  compressor_discharge_temperature: { image: [28, 59], label: [14, 34], world: [-15, 4, 5] },
  gt_gross_power: { image: [37, 59], label: [29, 77], world: [-8, 3.5, 5] },
  feedwater_inlet_temperature: { image: [60, 44], label: [53, 12], world: [4, 3.8, -4] },
  drum_pressure: { image: [54, 15], label: [48, 9], world: [1, 11.7, -4] },
  st_gross_power: { image: [68, 64], label: [62, 39], world: [8, 3.8, 5] },
  cooling_water_outlet_temperature: { image: [87, 44], label: [84, 23], world: [20, 3.1, -3] },
  cooling_water_flow: { image: [91, 50], label: [84, 23], world: [21, 2.3, -3] },
  auxiliary_power: { image: [85, 65], label: [85, 86], world: [17, 3.7, 5] },
}
