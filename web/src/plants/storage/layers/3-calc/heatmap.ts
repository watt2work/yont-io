import { cellArrangement, layoutOf } from '../1-equipment'
import { type CellInputs, cellsOf, unitTemp } from './battery'

// Layer 3 · Calculations. The temperature map of every module of the plant: one grid per block, racks across and modules
// up. Colours are read against the plant's median, so a module stands out by how far it is from its peers, not by the
// absolute temperature; the hottest and coolest module of each rack and the hottest few of the plant are marked.

export type MapModule = { block: number; rack: number; module: number; temp: number }
export type HeatMapBlock = {
  block: number
  /** temps[rack - 1][module - 1], °C. */
  temps: number[][]
  /** Per rack, the module numbers of its hottest and coolest module. */
  hot: number[]
  cold: number[]
}
export type ModuleHeatMap = {
  blocks: HeatMapBlock[]
  racks: number
  modules: number
  min: number
  max: number
  median: number
  /** Half the colour scale, °C: the larger distance from the median to either end, at least `MIN_SPREAD`. */
  spread: number
  /** The hottest modules of the plant, hottest first. */
  hottest: MapModule[]
}
/** °C. Below this the colours would only show noise: a plant within ±0.5 °C reads as even. */
export const MIN_SPREAD = .5

const median = (values: number[]) => {
  const sorted = [...values].sort((a, b) => a - b), mid = sorted.length >> 1
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

export function moduleHeatMap(inputs: CellInputs, top = 3): ModuleHeatMap | null {
  const { racks, modules } = layoutOf(inputs.plant)
  const all: MapModule[] = []
  const blocks: HeatMapBlock[] = []
  for (let block = 1; block <= (inputs.blocks ?? inputs.plant.blocks); block++) {
    const temps: number[][] = [], hot: number[] = [], cold: number[] = []
    for (let rack = 1; rack <= racks; rack++) {
      const column: number[] = []
      for (let module = 1; module <= modules; module++) {
        const temp = unitTemp(inputs, { block, rack, module })
        if (temp === null) return null
        column.push(temp); all.push({ block, rack, module, temp })
      }
      temps.push(column)
      hot.push(column.indexOf(Math.max(...column)) + 1)
      cold.push(column.indexOf(Math.min(...column)) + 1)
    }
    blocks.push({ block, temps, hot, cold })
  }
  if (!all.length) return null
  const values = all.map((item) => item.temp)
  const min = Math.min(...values), max = Math.max(...values), mid = median(values)
  const hottest = [...all].sort((a, b) => b.temp - a.temp).slice(0, top)
  return { blocks, racks, modules, min, max, median: mid, spread: Math.max(MIN_SPREAD, max - mid, mid - min), hottest }
}

export type PackAt = { block: number; rack: number; module: number }
export type PackHeatMap = PackAt & {
  /** Rows from the back of the module to the front, cells across each row (see `cellArrangement`). */
  rows: number
  cols: number
  /** temps[cell - 1], °C. */
  temps: number[]
  min: number
  max: number
  mean: number
  /** Half the colour scale, °C, around the pack's own mean; at least `MIN_SPREAD`. */
  spread: number
  /** Cell numbers of the pack's hottest cells, hottest first, and of its coolest cell. */
  hottest: number[]
  coolest: number
}

// The temperature map of one pack (a module, the unit that slides out of the rack): every cell where it stands in the
// module. Colours are read against the pack's own mean, so a cell stands out against its neighbours in the same pack.
export function packHeatMap(inputs: CellInputs, at: PackAt, top = 3): PackHeatMap | null {
  const { racks, modules } = layoutOf(inputs.plant)
  const blocks = inputs.blocks ?? inputs.plant.blocks
  const inRange = (n: number, most: number) => Number.isInteger(n) && n >= 1 && n <= most
  if (!inRange(at.block, blocks) || !inRange(at.rack, racks) || !inRange(at.module, modules)) return null
  const temps: number[] = []
  for (const cell of cellsOf(inputs, at.block, at.rack, at.module)) {
    if (cell.temp === null) return null
    temps.push(cell.temp)
  }
  if (!temps.length) return null
  const min = Math.min(...temps), max = Math.max(...temps), mean = temps.reduce((sum, v) => sum + v, 0) / temps.length
  const order = temps.map((temp, i) => ({ cell: i + 1, temp })).sort((a, b) => b.temp - a.temp)
  return {
    ...at, ...cellArrangement(temps.length), temps, min, max, mean,
    spread: Math.max(MIN_SPREAD, max - mean, mean - min),
    hottest: order.slice(0, top).map((item) => item.cell), coolest: order[order.length - 1].cell,
  }
}

/** Where a temperature sits on the map's colour scale: -1 coolest, 0 the median, 1 hottest. */
export const heatPosition = (map: { median: number; spread: number }, temp: number) =>
  Math.max(-1, Math.min(1, (temp - map.median) / map.spread))
