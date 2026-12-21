import { type Plant, ratings, transformersOf } from '../1-equipment'

// Layer 2 · Grid. Where the plant meets the network, and the single-line diagram drawn from the equipment layer.
export type Network = 'transmission' | 'distribution'
export type Connection = {
  network: Network
  /** Substation or point of connection, free text. */
  substation: string
  /** Voltage at the point of connection, kV. */
  busKV: number
  feeder: string
  /** Where the settlement meter sits, free text. */
  meter: string
  /** Address of the plant's own single-line drawing. */
  drawing: string
}

export function representativeConnection(): Connection {
  return { network: 'distribution', substation: 'Örnek trafo merkezi', busKV: 34.5, feeder: 'Fider 1', meter: 'Bağlantı noktası, OG', drawing: '' }
}

// Above the plant's MV level the plant needs its own main transformer up to the network voltage.
export const needsMainTransformer = (plant: Plant, connection: Connection) => connection.busKV > plant.transformer.hvKV + 0.5

export type Voltage = 'hv' | 'mv' | 'lv' | 'dc'
export type SldNode = {
  id: string
  kind: 'grid' | 'meter' | 'breaker' | 'main-transformer' | 'mv-bus' | 'aux' | 'transformer' | 'lv-bus' | 'pcs' | 'battery'
  n: number
  x: number
  y: number
}
export type SldWire = { from: [number, number]; to: [number, number]; voltage: Voltage }
export type Sld = { nodes: SldNode[]; wires: SldWire[]; width: number; height: number; buses: { x1: number; x2: number; y: number; voltage: Voltage }[] }

// A vertical single-line diagram on a fixed grid: network at the top, battery blocks at the bottom.
export function singleLine(plant: Plant, connection: Connection): Sld {
  const T = transformersOf(plant), per = Math.max(1, plant.blocksPerTransformer)
  const col = 170, top = 60
  const width = Math.max(4, plant.blocks + 1) * col + col * .6 + 150
  const nodes: SldNode[] = [], wires: SldWire[] = [], buses: Sld['buses'] = []
  const cx = (Math.max(4, plant.blocks + 1) * col) / 2
  const main = needsMainTransformer(plant, connection)
  const hvV: Voltage = main ? 'hv' : 'mv'
  let y = top
  nodes.push({ id: 'grid', kind: 'grid', n: 1, x: cx, y })
  buses.push({ x1: cx - 160, x2: cx + 160, y, voltage: hvV })
  y += 70
  nodes.push({ id: 'meter', kind: 'meter', n: 1, x: cx, y })
  wires.push({ from: [cx, top], to: [cx, y], voltage: hvV })
  y += 60
  nodes.push({ id: 'breaker-poi', kind: 'breaker', n: 0, x: cx, y })
  wires.push({ from: [cx, y - 60], to: [cx, y], voltage: hvV })
  if (main) {
    y += 80
    nodes.push({ id: 'main', kind: 'main-transformer', n: 1, x: cx, y })
    wires.push({ from: [cx, y - 80], to: [cx, y], voltage: 'hv' })
  }
  y += 80
  const mvY = y
  const xs = Array.from({ length: plant.blocks }, (_, i) => col * (i + 1))
  const trafoX = Array.from({ length: T }, (_, t) => {
    const group = xs.slice(t * per, t * per + per)
    return group.reduce((a, b) => a + b, 0) / group.length
  })
  const auxX = Math.max(...xs, cx) + col * .6
  buses.push({ x1: Math.min(...trafoX, cx) - 40, x2: auxX + 20, y: mvY, voltage: 'mv' })
  wires.push({ from: [cx, mvY - 80], to: [cx, mvY], voltage: 'mv' })
  nodes.push({ id: 'mv-bus', kind: 'mv-bus', n: 1, x: cx, y: mvY })
  nodes.push({ id: 'aux', kind: 'aux', n: 1, x: auxX, y: mvY + 90 })
  wires.push({ from: [auxX, mvY], to: [auxX, mvY + 90], voltage: 'mv' })
  const trY = mvY + 110, lvY = trY + 70, pcsY = lvY + 70, batY = pcsY + 90
  trafoX.forEach((x, t) => {
    nodes.push({ id: `breaker-t${t + 1}`, kind: 'breaker', n: t + 1, x, y: mvY + 45 })
    nodes.push({ id: `t${t + 1}`, kind: 'transformer', n: t + 1, x, y: trY })
    wires.push({ from: [x, mvY], to: [x, trY], voltage: 'mv' })
    const group = xs.slice(t * per, t * per + per)
    buses.push({ x1: Math.min(...group) - 30, x2: Math.max(...group) + 30, y: lvY, voltage: 'lv' })
    nodes.push({ id: `lv${t + 1}`, kind: 'lv-bus', n: t + 1, x, y: lvY })
    wires.push({ from: [x, trY], to: [x, lvY], voltage: 'lv' })
  })
  xs.forEach((x, b) => {
    nodes.push({ id: `pcs${b + 1}`, kind: 'pcs', n: b + 1, x, y: pcsY })
    nodes.push({ id: `bat${b + 1}`, kind: 'battery', n: b + 1, x, y: batY })
    wires.push({ from: [x, lvY], to: [x, pcsY], voltage: 'lv' })
    wires.push({ from: [x, pcsY], to: [x, batY], voltage: 'dc' })
  })
  return { nodes, wires, buses, width, height: batY + 70 }
}

/** Figures printed next to the diagram's symbols. */
export function sldFigures(plant: Plant, connection: Connection) {
  const r = ratings(plant)
  return {
    gridKV: connection.busKV, mvKV: plant.transformer.hvKV, lvV: plant.pcs.acV,
    trafoMVA: plant.transformer.ratedKVA / 1000, pcsMVA: plant.pcs.ratedKVA / 1000,
    blockMWh: r.blockMWh, rackV: r.rackV, plantMW: r.plantMW, plantMWh: r.plantMWh, transformers: transformersOf(plant),
  }
}
