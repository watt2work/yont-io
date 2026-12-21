import { Mesh, type Object3D, Vector3 } from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import { chartSeries, latest, series, type Asset, type ChartSample, type Scope } from '../../api'

// Gediz JES: the binary geothermal plant of the synthetic fleet. Its readings come from the plants
// simulator (ops/demo/geothermal.py), every channel on generator-1; its 3D site is exported from
// the plants pipeline (plants/jes/yont_io.py) with every texture inside the GLB.
export const modelUrl = `${import.meta.env.BASE_URL}plants/geothermal/gediz/site.glb`
export const stepSeconds = 5
export const historySeconds = 120

export type GroupId = 'wells' | 'brine' | 'level1' | 'level2' | 'generator'
/** tag: the panel's short instrument tag (equipment, then ISA letters: FT flow, PT pressure, TT temperature…). */
type Spec = { name: string; tag: string; unit: string; group: GroupId; digits: number }
const well = (n: number): Record<string, Spec> => ({
  [`well_${n}_flow`]: { name: `Kuyu ${n} debisi`, tag: `KY${n}-FT`, unit: 't/h', group: 'wells', digits: 0 },
  [`well_${n}_wellhead_pressure`]: { name: `Kuyu ${n} kuyu başı basıncı`, tag: `KY${n}-PT`, unit: 'bar', group: 'wells', digits: 2 },
  [`well_${n}_wellhead_temperature`]: { name: `Kuyu ${n} kuyu başı sıcaklığı`, tag: `KY${n}-TT`, unit: '°C', group: 'wells', digits: 1 },
})
const level = (n: 1 | 2): Record<string, Spec> => {
  const group: GroupId = n === 1 ? 'level1' : 'level2'
  return {
    [`turbine_${n}_inlet_pressure`]: { name: `Türbin ${n} giriş basıncı`, tag: `TR${n}-PT`, unit: 'kPa', group, digits: 0 },
    [`turbine_${n}_inlet_temperature`]: { name: `Türbin ${n} giriş sıcaklığı`, tag: `TR${n}-TT`, unit: '°C', group, digits: 1 },
    [`turbine_${n}_working_fluid_flow`]: { name: `Türbin ${n} pentan debisi`, tag: `TR${n}-FT`, unit: 'kg/s', group, digits: 1 },
    [`condenser_${n}_condensing_pressure`]: { name: `Kondenser ${n} yoğuşma basıncı`, tag: `KD${n}-PT`, unit: 'kPa', group, digits: 0 },
    [`condenser_${n}_condensate_temperature`]: { name: `Kondenser ${n} kondensat sıcaklığı`, tag: `KD${n}-TT`, unit: '°C', group, digits: 1 },
    [`condenser_${n}_fan_speed`]: { name: `Kondenser ${n} fan hızı`, tag: `KD${n}-ST`, unit: '%', group, digits: 0 },
  }
}
export const sensors: Record<string, Spec> = {
  active_power: { name: 'Brüt aktif güç', tag: 'GN-JT', unit: 'MW', group: 'generator', digits: 2 },
  plant_meter_power: { name: 'Net güç (sayaç)', tag: 'SY-JT', unit: 'MW', group: 'generator', digits: 2 },
  auxiliary_power: { name: 'İç tüketim', tag: 'IH-JT', unit: 'MW', group: 'generator', digits: 2 },
  stator_temperature: { name: 'Stator sıcaklığı', tag: 'GN-TT1', unit: '°C', group: 'generator', digits: 1 },
  bearing_temperature: { name: 'Yatak sıcaklığı', tag: 'GN-TT2', unit: '°C', group: 'generator', digits: 1 },
  outdoor_air_temperature: { name: 'Dış hava sıcaklığı', tag: 'DH-TT', unit: '°C', group: 'generator', digits: 1 },
  ...well(1), ...well(2), ...well(3),
  brine_supply_flow: { name: 'Brine besleme debisi', tag: 'BR-FT', unit: 't/h', group: 'brine', digits: 0 },
  brine_supply_temperature: { name: 'Brine besleme sıcaklığı', tag: 'BR-TT', unit: '°C', group: 'brine', digits: 1 },
  brine_supply_pressure: { name: 'Brine besleme basıncı', tag: 'BR-PT', unit: 'kPa', group: 'brine', digits: 0 },
  exchanger_differential_pressure: { name: 'Eşanjör fark basıncı', tag: 'ES-PDT', unit: 'kPa', group: 'brine', digits: 0 },
  reinjection_temperature: { name: 'Reenjeksiyon sıcaklığı', tag: 'RE-TT', unit: '°C', group: 'brine', digits: 1 },
  ...level(1), ...level(2),
}
export const signals = Object.keys(sensors)
export const groups: { id: GroupId; name: string; view: string }[] = [
  { id: 'generator', name: 'Jeneratör ve sayaç', view: 'turbine' },
  { id: 'wells', name: 'Üretim kuyuları', view: 'well' },
  { id: 'brine', name: 'Brine hattı ve eşanjörler', view: 'exchangers' },
  { id: 'level1', name: 'Kademe I (yüksek basınç)', view: 'condenser' },
  { id: 'level2', name: 'Kademe II (alçak basınç)', view: 'condenser' },
]

export function isGeothermalUnit(asset: Asset | undefined, site: Asset | undefined) {
  if (!asset || ['site', 'storage', 'battery'].includes(asset.kind)) return false
  return (asset.technology || site?.technology) === 'geothermal'
}

// The channel a scene node's (equipment, signal) is published under on generator-1.
export function channelFor(equipment: string, signal: string) {
  if (equipment === 'brine-1') return signal.startsWith('supply_') ? `brine_${signal}` : signal
  if (equipment === 'generator-1') return signal
  if (equipment === 'meter-1') return signal === 'active_power' ? 'plant_meter_power' : signal
  return `${equipment.replace('-', '_')}_${signal}`
}

// What each equipment label in the scene shows: its key channel.
export const labelChannel: Record<string, string> = {
  'well-1': 'well_1_flow', 'well-2': 'well_2_flow', 'well-3': 'well_3_flow',
  'brine-1': 'brine_supply_temperature', 'turbine-1': 'turbine_1_inlet_pressure', 'turbine-2': 'turbine_2_inlet_pressure',
  'condenser-1': 'condenser_1_fan_speed', 'condenser-2': 'condenser_2_fan_speed',
  'generator-1': 'active_power', 'meter-1': 'plant_meter_power',
}
export const labelGroup: Record<string, GroupId> = {
  'well-1': 'wells', 'well-2': 'wells', 'well-3': 'wells', 'brine-1': 'brine', 'turbine-1': 'level1', 'condenser-1': 'level1',
  'turbine-2': 'level2', 'condenser-2': 'level2', 'generator-1': 'generator', 'meter-1': 'generator',
}

export type Samples = Partial<Record<string, ChartSample[]>>

export function declaredSignals(asset: Asset) {
  const names = new Set(asset.signals?.map(s => typeof s === 'string' ? s : s.id ?? s.signal))
  return signals.filter(key => names.has(key))
}

export async function readGeothermal(scope: Scope, allowed: string[], at: number, abort: AbortSignal) {
  const samples: Samples = {}
  if (!allowed.length) return samples
  const query = { ...scope, start: new Date(at - historySeconds * 1000).toISOString(),
    end: new Date(at + 1).toISOString(), order: 'desc' as const }
  const result = await series({ ...query, limit: Math.max(512, allowed.length * (historySeconds / stepSeconds + 2)) }, abort)
  if (result.truncated) {
    await Promise.all(allowed.map(async key => {
      samples[key] = (await chartSeries({ ...query, signal: key, limit: 40 }, abort)).samples
    }))
  } else {
    for (const key of allowed) samples[key] = result.samples.filter(s => s.signal === key)
  }
  for (const key of allowed) samples[key] = samples[key]?.filter(s => !s.withdrawn && Date.parse(s.source_time) <= at)
  return samples
}

// A reading the twin may show: good quality, a number, at most a minute old at the chosen time.
export function current(samples: ChartSample[] | undefined, at: number) {
  const sample = latest(samples || [])
  const age = sample ? at - Date.parse(sample.source_time) : NaN
  return sample && sample.quality?.toLowerCase() === 'good' && Number.isFinite(sample.normalized_value) && age >= 0 && age <= 60000
    ? sample : undefined
}

export type Viewpoint = { at: [number, number, number]; look: [number, number, number] }
export type Label = { text: string; at: [number, number, number]; equipmentId?: string }
type Bound = { object: Object3D; channel: string; ratio: number; visual: number; rpm: number }
export type Loaded = { root: Object3D; bound: Bound[]; terrain?: Mesh; viewpoints: Record<string, Viewpoint>;
  viewpointNames: Record<string, string>; names: Record<string, string>; labels: Label[]; minDistance: number }

export async function loadSite(signal: AbortSignal): Promise<Loaded> {
  const response = await fetch(modelUrl, { signal })
  if (!response.ok) throw new Error('Model unavailable')
  const gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(await response.arrayBuffer(), '')
  const root = gltf.scene, extras = root.userData ?? {}
  const bound: Bound[] = []
  let terrain: Mesh | undefined
  root.traverse(object => {
    const data = object.userData ?? {}
    if (data.role === 'terrain') object.traverse(child => { if (child instanceof Mesh) terrain = child })
    if (object instanceof Mesh) {
      object.castShadow = data.role !== 'terrain' && data.role !== 'ring'
      object.receiveShadow = data.role !== 'ring'
    }
    const bind = data.bind as { signal?: string; effect: string; ratio?: number; visual?: number } | undefined
    if (bind?.effect === 'rotor' && bind.signal && typeof data.equipmentId === 'string')
      bound.push({ object, channel: channelFor(data.equipmentId, bind.signal), ratio: bind.ratio ?? 1, visual: bind.visual ?? 1, rpm: 0 })
  })
  return { root, bound, terrain, viewpoints: extras.viewpoints ?? {}, viewpointNames: extras.viewpointNames ?? {},
    names: extras.names ?? {}, labels: extras.labels ?? [], minDistance: extras.camera?.minDistance ?? 4 }
}

// Condenser fans turn with their bank's fan speed (rpm = % x ratio, slowed by `visual` for the eye).
export function applyValues(model: Loaded, values: Readonly<Record<string, number | null | undefined>>, motion: boolean) {
  for (const entry of model.bound) {
    const value = values[entry.channel]
    entry.rpm = motion && value != null ? value * entry.ratio * entry.visual : 0
  }
}

export function spin(model: Loaded, seconds: number) {
  for (const entry of model.bound) if (entry.rpm) entry.object.rotation.x += seconds * entry.rpm / 60 * Math.PI * 2
}

export function labelPoints(model: Loaded) {
  return model.labels.map(label => ({ ...label, point: new Vector3(...label.at) }))
}
