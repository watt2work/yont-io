import {
  controllerId, controllersOnStation, inverterId, inverterIndex, invertersOnStation, type Plant, stationId, stationsOf, stringsPerStructure,
  structureId, structureRange, structuresPerInverter, type Unit, weatherId,
} from '../1-equipment'
import { SITE } from './site'

// Layer 2 · Site. An illustrative layout worked out from the plant alone: x runs east, z runs south, metres, origin in
// the middle of the field. Every inverter has a patch of its own structures; the patches of a station sit together
// around its MV station; the stations stand in a grid between service roads.
export type Rect = { x: number; z: number; w: number; d: number }
export type Point = { x: number; z: number }
/** The three kinds of power cable: string cables on the DC side, inverter to station on the AC side, and the MV routes. */
export type CableKind = 'dc' | 'ac' | 'mv'
/** A cable route as seen from above, owned by the unit (an inverter) whose cable it is. A DC leg also names the
 *  structure it leaves, as an index over all structures in address order. */
export type Cable = { id: string; line: Point[]; structure?: number }
/** Centre of a unit and a radius that frames it. */
export type Place = Point & { r: number }

/** Size of one structure seen from above and the room it takes in its row. `slope` is the length of the module surface
 *  (along the tracker, or up the tilt of a table) and `rise` how high a table's top edge stands above its bottom edge. */
export type Shape = { w: number; d: number; slope: number; rise: number; pitchX: number; pitchZ: number }

export type SiteLayout = {
  shape: Shape
  stations: { id: string; rect: Rect; pad: Point; controllers: (Point & { id: string })[] }[]
  /** All inverters in address order. */
  inverters: { id: string; rect: Rect; box: Point }[]
  /** All structures in address order, and their addresses. */
  structures: Point[]
  structureIds: string[]
  weather: (Point & { id: string })[]
  poi: Point
  roads: Rect[]
  /** String cables: from each structure along its column to the inverter's collecting line, and on to the inverter.
   *  No combiner boxes, so the strings of a structure travel together straight to their inverter. */
  dc: Cable[]
  /** One cable per inverter, to the MV station it feeds. */
  ac: Cable[]
  /** Cable routes from each station to the grid connection. */
  mv: Point[][]
  fence: Rect
  bounds: Rect
}

const TRACKER_PITCH = 5.8
const LANE = 4
const ROAD = 10
const ROAD_WIDTH = 5
const PAD_STRIP = 18
const SERVICE_STRIP = 4
/** Local equipment centres on the shared station plinth, in metres. */
export const STATION_BAYS = { lv: -4.1, transformer: 0, mv: 4.1 } as const

export function shapeOf(plant: Plant): Shape {
  const s = plant.structure, m = plant.module
  if (s.kind === 'tracker') {
    const length = s.modules * m.widthM
    return { w: m.lengthM, d: length, slope: length, rise: 0, pitchX: TRACKER_PITCH, pitchZ: length + 2 }
  }
  const across = (s.modules / 2) * m.widthM, slope = 2 * m.lengthM, tilt = (s.tiltDeg * Math.PI) / 180
  const depth = slope * Math.cos(tilt), rise = slope * Math.sin(tilt)
  // Row pitch so a table does not shade the next one at noon on the winter solstice.
  const winterNoon = ((90 - SITE.latitude - 23.44) * Math.PI) / 180
  return { w: across, d: depth, slope, rise, pitchX: across + 0.4, pitchZ: depth + rise / Math.tan(winterNoon) }
}

const near = (value: number) => Math.round(value * 100) / 100

export function layoutOf(plant: Plant): SiteLayout {
  const shape = shapeOf(plant), perInverter = structuresPerInverter(plant), stations = stationsOf(plant)
  // One inverter's patch: structures in rows, a service strip at the south for the inverter itself.
  const rowsIn = Math.max(1, Math.round(perInverter / Math.sqrt((perInverter * shape.pitchZ) / shape.pitchX)))
  const colsIn = Math.ceil(perInverter / rowsIn)
  const patchW = colsIn * shape.pitchX, patchD = rowsIn * shape.pitchZ + SERVICE_STRIP
  // One station's block: its patches in a grid, the pad strip at the south.
  const most = invertersOnStation(plant, 1)
  const colsSt = Math.max(1, Math.round(Math.sqrt((most * (patchD + LANE)) / (patchW + LANE))))
  const rowsSt = Math.ceil(most / colsSt)
  const blockW = colsSt * (patchW + LANE), blockD = rowsSt * (patchD + LANE) + PAD_STRIP
  // The blocks in a grid.
  const colsPl = Math.max(1, Math.round(Math.sqrt((stations * (blockD + ROAD)) / (blockW + ROAD))))
  const rowsPl = Math.ceil(stations / colsPl)
  const totalW = colsPl * (blockW + ROAD) - ROAD, totalD = rowsPl * (blockD + ROAD) - ROAD
  const left = -totalW / 2, top = -totalD / 2

  const out: SiteLayout = {
    shape, stations: [], inverters: [], structures: [], structureIds: [], weather: [], poi: { x: 0, z: 0 }, roads: [], dc: [], ac: [], mv: [],
    fence: { x: 0, z: 0, w: 0, d: 0 }, bounds: { x: 0, z: 0, w: totalW, d: totalD },
  }
  const roadZ: number[] = []
  for (let station = 1; station <= stations; station++) {
    const bc = (station - 1) % colsPl, br = Math.floor((station - 1) / colsPl)
    const bx = left + bc * (blockW + ROAD), bz = top + br * (blockD + ROAD)
    const pad = { x: near(bx + blockW / 2), z: near(bz + rowsSt * (patchD + LANE) + PAD_STRIP / 2) }
    const count = invertersOnStation(plant, station)
    const trench = near(bz + rowsSt * (patchD + LANE) + 2)
    for (let local = 1; local <= count; local++) {
      const pc = (local - 1) % colsSt, pr = Math.floor((local - 1) / colsSt)
      const px = bx + pc * (patchW + LANE) + LANE / 2, pz = bz + pr * (patchD + LANE) + LANE / 2
      const id = inverterId(station, local)
      const box = { x: near(px + patchW / 2), z: near(pz + patchD - SERVICE_STRIP / 2) }
      out.inverters.push({ id, rect: { x: near(px + patchW / 2), z: near(pz + patchD / 2), w: patchW, d: patchD }, box })
      const first = out.structures.length
      for (let k = 0; k < perInverter; k++) {
        const c = k % colsIn, r = Math.floor(k / colsIn)
        out.structures.push({ x: near(px + (c + 0.5) * shape.pitchX), z: near(pz + (r + 0.5) * shape.pitchZ) })
        out.structureIds.push(structureId(plant, station, local, k + 1))
      }

      // DC: each structure to the next one down its column, the last one to the collecting line in the service strip.
      const busZ = near(pz + rowsIn * shape.pitchZ + 1), half = shape.d / 2
      let xMin = box.x, xMax = box.x
      for (let k = 0; k < perInverter; k++) {
        const at = out.structures[first + k], below = out.structures[first + k + colsIn]
        const end = k + colsIn < perInverter && below ? near(below.z - half) : busZ
        out.dc.push({ id, line: [{ x: at.x, z: near(at.z + half) }, { x: at.x, z: end }], structure: first + k })
        xMin = Math.min(xMin, at.x)
        xMax = Math.max(xMax, at.x)
      }
      out.dc.push({ id, line: [{ x: xMin, z: busZ }, { x: xMax, z: busZ }] }, { id, line: [{ x: box.x, z: busZ }, box] })

      // AC: along the service strip to the lane beside the patch, down the lane to the trench above the pad, then to the pad.
      const lane = near(px + patchW + LANE / 2)
      out.ac.push({ id, line: [box, { x: lane, z: box.z }, { x: lane, z: trench }, { x: near(pad.x + STATION_BAYS.lv), z: trench }, { x: near(pad.x + STATION_BAYS.lv), z: pad.z }] })
    }
    const controllers = controllersOnStation(plant, station)
    out.stations.push({
      id: stationId(station), rect: { x: near(bx + blockW / 2), z: near(bz + blockD / 2), w: blockW, d: blockD }, pad,
      controllers: Array.from({ length: controllers }, (_, i) => {
        // The service end of the middle tracker in this controller's address range.
        const [from, end] = structureRange(plant, { type: 'controller', station, index: i + 1 }) as [number, number]
        const at = out.structures[Math.floor((from + end - 1) / 2)]
        return { id: controllerId(station, i + 1), x: at.x, z: near(at.z + shape.d / 2 + 0.7) }
      }),
    })
    roadZ[station] = bz + blockD + ROAD / 2
    const apron = pad.z + 4
    out.roads.push({ x: pad.x, z: (apron + roadZ[station]) / 2, w: ROAD_WIDTH, d: roadZ[station] - apron })
  }

  // Weather stations spread over the stations, on the pad strip.
  const weatherCount = plant.weatherStations
  for (let i = 0; i < weatherCount; i++) {
    const at = out.stations[Math.min(stations - 1, Math.floor(((i + 0.5) * stations) / weatherCount))]
    out.weather.push({ id: weatherId(i + 1), x: near(at.pad.x + 24), z: near(at.pad.z) })
  }

  // Roads between the blocks, the grid connection south of the field, and cables along the road south of each block.
  for (let r = 0; r <= rowsPl; r++) out.roads.push({ x: 0, z: top + r * (blockD + ROAD) - ROAD / 2, w: totalW + ROAD, d: ROAD_WIDTH })
  for (let c = 0; c <= colsPl; c++) out.roads.push({ x: left + c * (blockW + ROAD) - ROAD / 2, z: 0, w: ROAD_WIDTH, d: totalD + ROAD })
  const south = top + totalD + ROAD / 2
  out.poi = { x: 0, z: near(south + 70) }
  out.roads.push({ x: 0, z: (south + out.poi.z) / 2, w: ROAD_WIDTH, d: out.poi.z - south })
  for (const s of out.stations) {
    const lane = roadZ[Number(s.id.slice(2))]
    const entryX = near(s.pad.x + STATION_BAYS.mv)
    out.mv.push([{ x: entryX, z: s.pad.z }, { x: entryX, z: lane }, { x: out.poi.x, z: lane }, { x: out.poi.x, z: out.poi.z }])
  }
  const margin = 14
  out.fence = { x: 0, z: (top - margin + out.poi.z + 40) / 2, w: totalW + 2 * margin, d: out.poi.z + 40 - (top - margin) }
  out.bounds = { x: 0, z: (top + out.poi.z) / 2, w: totalW, d: out.poi.z - top }
  return out
}

/** The cable routes of one kind that belong to a unit, for showing what an alarm on the unit puts in question.
 *  DC: of a string or structure, the legs from its structure down the column and the inverter's collecting line;
 *  of an inverter, all its string cables. AC: of an inverter, its cable; of a station, all cables into it.
 *  MV: of a station, its route; of the plant, all routes. Anything else has none. */
export function cablesAt(layout: SiteLayout, plant: Plant, unit: Unit, kind: CableKind): Point[][] {
  if (kind === 'mv') {
    if (unit.type === 'plant') return layout.mv
    return unit.type === 'station' && layout.mv[unit.station - 1] ? [layout.mv[unit.station - 1]] : []
  }
  const cables = kind === 'dc' ? layout.dc : layout.ac
  if (unit.type === 'plant') return cables.map((c) => c.line)
  if (unit.type === 'station') return cables.filter((c) => c.id.startsWith(`${stationId(unit.station)}.`)).map((c) => c.line)
  if (unit.type !== 'inverter' && unit.type !== 'structure' && unit.type !== 'string') return []
  const id = inverterId(unit.station, unit.local)
  if (kind === 'dc' && unit.type !== 'inverter') {
    const index = inverterIndex(plant, unit.station, unit.local) * structuresPerInverter(plant)
      + (unit.type === 'structure' ? unit.index - 1 : Math.floor((unit.index - 1) / stringsPerStructure(plant)))
    const leg = cables.find((c) => c.structure === index)
    if (!leg) return []
    const { x, z } = leg.line[0]
    return cables.filter((c) => c.id === id && (c.structure === undefined || (c.line[0].x === x && c.line[0].z >= z))).map((c) => c.line)
  }
  return cables.filter((c) => c.id === id).map((c) => c.line)
}

/** Where a unit stands and how big a view frames it. */
export function placeOf(layout: SiteLayout, plant: Plant, unit: Unit): Place {
  const perInverter = structuresPerInverter(plant)
  switch (unit.type) {
    case 'plant': return { x: layout.bounds.x, z: layout.bounds.z, r: Math.max(layout.bounds.w, layout.bounds.d) / 2 }
    case 'station': {
      const { rect } = layout.stations[unit.station - 1]
      return { x: rect.x, z: rect.z, r: Math.max(rect.w, rect.d) / 2 }
    }
    case 'inverter': {
      const { rect } = layout.inverters[inverterIndex(plant, unit.station, unit.local)]
      return { x: rect.x, z: rect.z, r: Math.max(rect.w, rect.d) / 2 + 8 }
    }
    case 'string':
    case 'structure': {
      const first = inverterIndex(plant, unit.station, unit.local) * perInverter
      const k = unit.type === 'structure' ? unit.index - 1 : Math.floor((unit.index - 1) / stringsPerStructure(plant))
      const at = layout.structures[first + k]
      return { x: at.x, z: at.z, r: Math.max(24, layout.shape.d * 0.7) }
    }
    case 'controller': {
      const at = layout.stations[unit.station - 1].controllers[unit.index - 1]
      return { x: at.x, z: at.z, r: 24 }
    }
    case 'weather': {
      const at = layout.weather[unit.index - 1]
      return { x: at.x, z: at.z, r: 22 }
    }
  }
}
