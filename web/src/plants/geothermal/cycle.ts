import { CanvasTexture, Mesh, MeshStandardMaterial, type Object3D, RepeatWrapping, Vector3, type WebGLRenderer } from 'three'
import type { MachineContent } from '../twin/machine'
import type { TwinValues } from '../twin/view'
import type { EquipmentId } from './equipment'
import { type ComponentId, pipelineStage, sensor } from './machine'

/**
 * The JES "ORC çevrimi", the plant's own course as the HES waterway is: Mis-1's two-level binary cycle laid out in
 * flow order (the plants pipeline's cycle scene, plants/jes), in the shared machine view (twin/MachineView.vue) as the
 * turbine section is: the plane cut and x-ray, the vessels opened as built (the partial section), the stations as its
 * focus list. The
 * brine runs from the wells through both vaporizers and the preheaters to reinjection; each level's pentane from its
 * feed pumps through its vaporizer, turbine, recuperator and air-cooled condenser back again. The flows move with
 * their measured rates, the condenser fans with their fan speed; a picked part leads to its station's card among the
 * plant components.
 */
export const cycleUrl = `${import.meta.env.BASE_URL}plants/geothermal/gediz/cycle.glb`

export type StationId = 'wells' | 'brine-header' | 'vaporizer-1' | 'vaporizer-2' | 'preheaters' | 'turbine-1' | 'turbine-2' | 'generator'
  | 'recuperator-1' | 'recuperator-2' | 'condenser-1' | 'condenser-2' | 'receivers' | 'feedpumps' | 'reinjection'
/** Where a station leads among the plant components: a process equipment card or a set component. */
export type StationCard = { equipment: EquipmentId } | { component: ComponentId }
type Station = { name: string; channels: string[]; card?: StationCard }
const level = (n: 1 | 2) => [`turbine_${n}_inlet_pressure`, `turbine_${n}_inlet_temperature`, `turbine_${n}_working_fluid_flow`]
const condenser = (n: 1 | 2) => [`condenser_${n}_condensing_pressure`, `condenser_${n}_condensate_temperature`, `condenser_${n}_fan_speed`]
export const stations: Record<StationId, Station> = {
  wells: { name: 'Üretim kuyuları', channels: ['well_1_flow', 'well_1_wellhead_pressure', 'well_1_wellhead_temperature'], card: { equipment: 'wells' } },
  'brine-header': { name: 'Brine kolektörü', channels: ['brine_supply_flow', 'brine_supply_temperature', 'brine_supply_pressure'] },
  'vaporizer-1': { name: 'Buharlaştırıcı I', channels: ['brine_supply_temperature', 'exchanger_differential_pressure', 'turbine_1_inlet_temperature'], card: { equipment: 'exchangers' } },
  'vaporizer-2': { name: 'Buharlaştırıcı II', channels: ['exchanger_differential_pressure', 'turbine_2_inlet_temperature'], card: { equipment: 'exchangers' } },
  preheaters: { name: 'Ön ısıtıcılar', channels: ['exchanger_differential_pressure', 'reinjection_temperature'], card: { equipment: 'exchangers' } },
  'turbine-1': { name: 'Türbin I', channels: level(1), card: { component: 'turbine-1' } },
  'turbine-2': { name: 'Türbin II', channels: level(2), card: { component: 'turbine-2' } },
  generator: { name: 'Jeneratör', channels: ['active_power', 'plant_meter_power', 'auxiliary_power'], card: { component: 'generator' } },
  'recuperator-1': { name: 'Reküperatör I', channels: ['turbine_1_working_fluid_flow'], card: { equipment: 'recuperator' } },
  'recuperator-2': { name: 'Reküperatör II', channels: ['turbine_2_working_fluid_flow'], card: { equipment: 'recuperator' } },
  'condenser-1': { name: 'Kondenser I', channels: [...condenser(1), 'outdoor_air_temperature'], card: { equipment: 'condensers' } },
  'condenser-2': { name: 'Kondenser II', channels: [...condenser(2), 'outdoor_air_temperature'], card: { equipment: 'condensers' } },
  receivers: { name: 'Kondensat tankları', channels: ['condenser_1_condensate_temperature', 'condenser_2_condensate_temperature'], card: { equipment: 'receivers' } },
  feedpumps: { name: 'Besleme pompaları', channels: ['turbine_1_working_fluid_flow', 'turbine_2_working_fluid_flow', 'auxiliary_power'], card: { equipment: 'feedpumps' } },
  reinjection: { name: 'Reenjeksiyon', channels: ['reinjection_temperature'], card: { equipment: 'reinjection' } },
}
const STATIONS = Object.keys(stations) as StationId[]
export const isStation = (id: string): id is StationId => id in stations
/** The station a part belongs to: its id's first name (turbine-1/casing). */
export const stationOf = (part: string) => { const id = part.split('/')[0]; return isStation(id) ? id : undefined }

type Loop = 'brine' | 'level1' | 'level2'
export type Medium = 'brine-hot' | 'brine-cool' | 'vapour' | 'liquid'
export const media: { id: Medium; name: string; colour: string }[] = [
  { id: 'brine-hot', name: 'Sıcak brine', colour: '#e0612f' }, { id: 'brine-cool', name: 'Soğumuş brine', colour: '#4f8fb8' },
  { id: 'vapour', name: 'Pentan buharı', colour: '#d9d3c4' }, { id: 'liquid', name: 'Sıvı pentan', colour: '#46a374' },
]
// Each loop's flow and its rate at Mis-1's full load: the flows move at this pace over it.
const RATE: Record<Loop, [string, number]> = { brine: ['brine_supply_flow', 760], level1: ['turbine_1_working_fluid_flow', 100], level2: ['turbine_2_working_fluid_flow', 63] }
const PACE = 1.6, STRIPE = 2.5 // metres a second at full load; metres from one band to the next

/** A band across the pipe, scrolled along it (u is metres along the flow): the direction and pace of the flow. */
function stripes() {
  const canvas = document.createElement('canvas')
  canvas.width = 64; canvas.height = 4
  const g = canvas.getContext('2d')!
  const ramp = g.createLinearGradient(0, 0, 64, 0)
  ramp.addColorStop(0, '#000'); ramp.addColorStop(.62, '#000'); ramp.addColorStop(.9, '#fff'); ramp.addColorStop(1, '#000')
  g.fillStyle = ramp; g.fillRect(0, 0, 64, 4)
  const texture = new CanvasTexture(canvas)
  texture.wrapS = texture.wrapT = RepeatWrapping
  texture.repeat.set(1 / STRIPE, 1)
  return texture
}

/** The pipes dressed by their medium (`flow` meshes, u in metres along the flow), each loop's bands scrolled. */
function dressFlows(root: Object3D) {
  const loops = new Map<Loop, CanvasTexture>(), owned: MeshStandardMaterial[] = []
  const colours = Object.fromEntries(media.map(m => [m.id, m.colour]))
  root.traverse(o => {
    const flow = o.userData?.flow as { loop?: Loop; medium?: Medium } | undefined
    if (!(o instanceof Mesh) || !flow?.loop || !flow.medium || !colours[flow.medium]) return
    const texture = loops.get(flow.loop) ?? stripes()
    loops.set(flow.loop, texture)
    const material = new MeshStandardMaterial({ color: colours[flow.medium], emissive: colours[flow.medium], emissiveMap: texture, emissiveIntensity: .75, roughness: .45, metalness: .15 })
    o.material = material; owned.push(material)
  })
  return {
    advance(dt: number, values: TwinValues, motion: boolean) {
      if (!motion) return
      for (const [loop, texture] of loops) {
        const [channel, full] = RATE[loop], rate = Math.max(0, Number(values[channel] ?? 0)) / full
        texture.offset.x -= dt * PACE * rate / STRIPE
      }
    },
    dispose() { for (const texture of loops.values()) texture.dispose(); for (const m of owned) m.dispose() },
  }
}

/** The cycle scene: the pipeline model under the shared tools, its flows moving, its readings where the scene tags them. */
async function cycleStage(renderer: WebGLRenderer, repaint: () => void, signal: AbortSignal) {
  const stage = await pipelineStage(cycleUrl, {
    channelsOf: id => { const at = stationOf(id); return at ? stations[at].channels : [] },
    // The horizontal cut passes through the vessels and the turbines, about their axes.
    centre: model => new Vector3(0, Number(model.layout.cut_y ?? CUT_HEIGHT), 0),
  }, renderer, repaint, signal)
  const flows = dressFlows(stage.model.root), tags = (stage.model.root.userData?.tags ?? {}) as Record<string, [number, number, number]>
  return {
    ...stage,
    anchor: (channel: string) => (tags[channel] ? new Vector3(...tags[channel]) : undefined),
    update(dt: number, values: TwinValues, motion: boolean, eye: Vector3, target: Vector3) { stage.update(dt, values, motion, eye); flows.advance(dt, values, motion) },
    dispose() { flows.dispose(); stage.dispose() },
  }
}
export type CycleStage = Awaited<ReturnType<typeof cycleStage>>
const CUT_HEIGHT = 1.4

export const gedizCycle: MachineContent<CycleStage> = {
  load: cycleStage,
  areas: STATIONS.map(id => ({ id, name: stations[id].name, test: group => group === `ORC çevrimi · ${stations[id].name}` })),
  whole: 'Tüm çevrim', openTitle: 'Çevrim yatay kesilmiş: kapların, türbinlerin ve boruların içi görünür', closedTitle: 'Çevrim bütün',
  partial: 'Kaplar ve türbin gövdeleri açık: içleri yerinde; borular ve akış bütün',
  label: 'Etkileşimli 3B ORC çevrimi', loading: 'Sahne yükleniyor…',
  across: new Vector3(0, 1, 0), offset: 0, side: new Vector3(-.3, .75, 1), fill: { whole: .72, area: 1.5 },
  sensor, camera: { fov: 35, near: .1, far: 600 }, shadows: true,
}
