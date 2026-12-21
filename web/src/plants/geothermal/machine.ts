import {
  ACESFilmicToneMapping, Box3, Color, DirectionalLight, HemisphereLight, type Material, Mesh, type Object3D, PMREMGenerator, Scene, type ToneMapping, Vector3,
  type WebGLRenderer,
} from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import type { ExplodeAxis } from '../twin/explode'
import { inspection } from '../twin/inspect'
import type { MachineContent, MachineLink, MachineSensor } from '../twin/machine'
import type { PartsContent } from '../twin/parts'
import { applyPipelineValues, loadPipelineModel, spinPipeline, type PipelineModel } from '../twin/pipeline'
import type { TwinValues } from '../twin/view'
import { channelFor, sensors } from './model'

// The Gediz JES turbine-generator (plants/jes/machine.py: two ORC turbines on one 4-pole generator, Ormat OEC
// design, sized from the Mis-1 state table) as content for the shared machine views: the turbine section
// (twin/MachineView.vue) and the components (twin/PartsView.vue). Parts, paths and binds come from the GLB, read by
// the shared pipeline loader (twin/pipeline.ts).
export const machineUrl = `${import.meta.env.BASE_URL}plants/geothermal/gediz/machine.glb`

export type ComponentId = 'turbine-1' | 'turbine-2' | 'generator' | 'coupling' | 'lube'
/** A part's group (twin/inspect.ts: the first two names of its path) -> the component it belongs to. */
const TESTS: Record<ComponentId, (group: string) => boolean> = {
  'turbine-1': g => g.startsWith('Türbin I · '),
  'turbine-2': g => g.startsWith('Türbin II · '),
  generator: g => g.startsWith('Jeneratör · '),
  coupling: g => g.startsWith('Kaplinler · '),
  lube: g => g.startsWith('Yağlama ünitesi · '),
}
/** The component a part's group belongs to (the pedestal belongs to none). */
export const componentOf = (group: string) => (Object.keys(TESTS) as ComponentId[]).find(id => TESTS[id](group))
export const components: { id: ComponentId; name: string; description: string; channels: string[] }[] = [
  { id: 'turbine-1', name: 'Türbin I', channels: ['turbine_1_inlet_pressure', 'turbine_1_inlet_temperature', 'turbine_1_working_fluid_flow'],
    description: 'Yüksek basınç kademesinin türbini: üç kademeli eksenel impuls türbin, rotoru tek taraftan rulmanlarla yataklanır ve jeneratöre doğrudan bağlıdır (1500 dev/dk). Buhar üstten radyal girer, egzoz eksenel çıkıp reküperatöre gider.' },
  { id: 'turbine-2', name: 'Türbin II', channels: ['turbine_2_inlet_pressure', 'turbine_2_inlet_temperature', 'turbine_2_working_fluid_flow'],
    description: 'Alçak basınç kademesinin türbini: iki kademeli eksenel impuls türbin, jeneratörün öbür ucunda. Egzozu doğrudan kendi hava soğutmalı kondenserine gider.' },
  { id: 'generator', name: 'Jeneratör', channels: ['active_power', 'stator_temperature', 'bearing_temperature'],
    description: 'İki ucundan tahrik edilen 4 kutuplu senkron jeneratör (50 Hz, 1500 dev/dk); fırçasız uyartıcılı, üstte hava-hava soğutuculu. Yataklar gövde dışında, basınçlı yağla beslenir.' },
  { id: 'coupling', name: 'Kaplinler', channels: ['active_power'],
    description: 'Her türbini jeneratöre bağlayan esnek disk paketli aralıklı kaplinler ve sarı muhafazaları; devir algılayıcıları muhafazaların üstünde.' },
  { id: 'lube', name: 'Yağlama ünitesi', channels: ['bearing_temperature'],
    description: 'Altı yatağı ve salmastraları besleyen yağ ünitesi: tank, iki AC ve bir DC pompa, çift filtre, fanlı yağ soğutucusu ve kaide boyunca besleme ve dönüş hatları.' },
]
const PART_CHANNELS: [RegExp, string[]][] = [
  [/^turbine-1/, components[0].channels], [/^turbine-2/, components[1].channels],
  [/^generator\/bearings|^lube\//, ['bearing_temperature']], [/^(generator|rotor)\//, components[2].channels],
  [/^coupling/, ['active_power']],
]
const channelsOf = (id: string) => PART_CHANNELS.find(([re]) => re.test(id))?.[1] ?? []
const X = new Vector3(1, 0, 0)

/** A synchronous set turns at its rated speed whenever it generates: the state the shaft binds to, from the power. */
function withState(values: TwinValues): TwinValues {
  if (values.unit_state != null) return values
  return { ...values, unit_state: (values.active_power ?? 0) > .05 ? 2 : 0 }
}

type StageOptions = {
  channelsOf: (id: string) => string[]
  /** How a group comes apart (the set's turbines along the shaft); the rest spreads out. */
  axisOf?: (group: string, centre: Vector3) => ExplodeAxis | undefined
  /** Where a channel's reading is shown on the model, from its labels. */
  anchors?: (labels: Record<string, Vector3>) => Record<string, Vector3 | undefined>
  values?: (values: TwinValues) => TwinValues
  /** The section's centre, where not the model's middle (the set's shaft line: its slab reaches further back). */
  centre?: (model: PipelineModel) => Vector3
}

/**
 * A pipeline model of the plant (the turbine-generator, an equipment scene) under room light, with the shared
 * inspection tools (twin/inspect.ts). Its shadow covers the model; concrete foundations get a grey cut face.
 */
/** Room light for a pipeline model (the set, an equipment scene, the cycle): the key light's shadow covers the model. */
export function roomLight(renderer: WebGLRenderer, scene: Scene, root: Object3D) {
  scene.background = new Color('#1d2a36')
  const pmrem = new PMREMGenerator(renderer), env = pmrem.fromScene(new RoomEnvironment(), .04)
  scene.environment = env.texture; scene.environmentIntensity = .55
  const bounds = new Box3().setFromObject(root), centre = bounds.getCenter(new Vector3()), reach = bounds.getSize(new Vector3()).length() / 2
  const key = new DirectionalLight('#fff2de', 1.3)
  key.position.copy(centre).add(new Vector3(6, 12, 9).setLength(reach * 1.5)); key.target.position.copy(centre); key.castShadow = true
  Object.assign(key.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: .5, far: reach * 4 })
  key.shadow.mapSize.set(2048, 2048); key.shadow.normalBias = .02
  const sky = new HemisphereLight('#e4eef7', '#3b4046', .4)
  scene.add(key, key.target, sky)
  return { centre, dispose() { pmrem.dispose(); env.dispose(); key.shadow.dispose() } }
}

export async function pipelineStage(url: string, options: StageOptions, renderer: WebGLRenderer, repaint: () => void, signal: AbortSignal) {
  const model: PipelineModel = await loadPipelineModel(url, channelFor, signal)
  const scene = new Scene(), light = roomLight(renderer, scene, model.root), centre = light.centre
  scene.add(model.root)
  renderer.localClippingEnabled = true
  // Pedestals and foundations are concrete: a grey cut face, and they stay put while the parts are spread apart.
  model.root.traverse(o => { if (/(^|\/)(pedestal|foundation)$/.test(o.userData?.id ?? '')) Object.assign(o.userData, { stone: true, ground: true }) })
  // A named node with no part id and no part above it (the slab or ground cut an equipment scene stands on, a piece
  // exported without an id): always shown, left out of the framing and the picks.
  const around: Mesh[] = []
  const inPart = (o: Object3D) => { for (let p = o.parent; p; p = p.parent) if (p.userData?.id && p.userData.part) return true; return false }
  model.root.traverse(o => {
    const data = o.userData ?? {}
    if (data.part && !data.id && !inPart(o)) o.traverse(child => { if (child instanceof Mesh) around.push(child) })
  })
  const tools = inspection({ root: model.root, explode: model.explode, repaint, channelsOf: options.channelsOf, plain: true,
    centre: options.centre?.(model) ?? centre, axisOf: options.axisOf, around })
  const labels = Object.fromEntries(model.labels.map(label => [label.text, new Vector3(...label.at)]))
  const anchors = options.anchors?.(labels) ?? {}
  const overview = model.viewpoints.overview
  return {
    ...tools,
    scene, model, toneMapping: ACESFilmicToneMapping as ToneMapping, exposure: .85,
    /** The scene's own overview direction (eye from the target), if it has one. */
    side: overview ? new Vector3(...overview.at).sub(new Vector3(...overview.look)).normalize() : undefined,
    anchor: (channel: string) => anchors[channel]?.clone(),
    /** The partial section: every housing the model marks (`shell`) opened by its quarter, what works inside whole. */
    setPartial: (on: boolean) => tools.setOpenShells(on),
    update(dt: number, values: TwinValues, motion: boolean, eye: Vector3) {
      applyPipelineValues(model, options.values ? options.values(values) : values, motion); spinPipeline(model, dt); tools.aim(eye)
    },
    dispose() {
      light.dispose(); tools.dispose()
      model.root.traverse(o => { if (o instanceof Mesh) { o.geometry.dispose(); for (const m of [o.material].flat() as Material[]) m.dispose() } })
    },
  }
}
export type PipelineStage = Awaited<ReturnType<typeof pipelineStage>>

/** The turbine-generator on its pedestal. */
export const machineStage = (renderer: WebGLRenderer, repaint: () => void, signal: AbortSignal) => pipelineStage(machineUrl, {
  channelsOf, values: withState, centre: model => new Vector3(0, Number(model.layout.shaft_y ?? 1.4), 0),
  // Turbines and couplings come apart along the shaft, outwards from the generator; the rest spreads out.
  axisOf(group, centre): ExplodeAxis | undefined {
    if (TESTS['turbine-1'](group) || TESTS['turbine-2'](group) || TESTS.coupling(group))
      return { index: 0, direction: centre.x < 0 ? X.clone().negate() : X.clone() }
    return undefined
  },
  anchors: labels => ({
    turbine_1_inlet_pressure: labels['Giriş vanaları I'], turbine_1_inlet_temperature: labels['Giriş vanaları I'], turbine_1_working_fluid_flow: labels['Türbin I'],
    turbine_2_inlet_pressure: labels['Giriş vanaları II'], turbine_2_inlet_temperature: labels['Giriş vanaları II'], turbine_2_working_fluid_flow: labels['Türbin II'],
    active_power: labels['Jeneratör'], stator_temperature: labels['Jeneratör'], bearing_temperature: labels['Yağlama ünitesi'],
  }),
}, renderer, repaint, signal)
export type GedizMachineStage = PipelineStage

export const sensor = (id: string): MachineSensor | undefined => { const s = sensors[id]; return s && { tag: s.tag, tr: s.name, digits: s.digits, unit: s.unit } }
// The set without the slab round it: the pedestal top at y 0, the shaft at 1.4, the inlet valves up to 5 m.
const SET = new Box3(new Vector3(-9.2, -.6, -4.8), new Vector3(9.2, 5.2, 2.0))

const running = (v: TwinValues) => ((v.active_power ?? 0) > .05 ? 1 : 0)
const load = (v: TwinValues) => Math.min(1, Math.max(0, (v.active_power ?? 0) / 12.3))
/**
 * Functional links in the set (MachineContent.aux): the oil unit feeding the six bearings and the two seals, the
 * exciter feeding the rotor, the power to the terminal box, the cooler's air. The AC pump runs on standby too.
 */
const setLinks: MachineLink[] = [
  { from: 'lube/tank', to: 'lube/pumps', medium: 'oil', flow: v => .4 + .4 * running(v) },
  { from: 'lube/pumps', to: 'lube/filters', medium: 'oil', flow: v => .4 + .4 * running(v) },
  ...['turbine-1/bearing-housing', 'generator/bearings', 'turbine-2/bearing-housing'].map((to): MachineLink => ({ from: 'lube/filters', to, medium: 'oil',
    flow: v => .3 + .5 * running(v), heat: v => ((v.bearing_temperature ?? 45) - 45) / 45 })),
  ...['turbine-1/seal-housing', 'turbine-2/seal-housing'].map((to): MachineLink => ({ from: 'lube/filters', to, medium: 'oil', flow: v => .3 + .3 * running(v) })),
  { from: 'generator/exciter-stator', to: 'rotor/exciter-rotor', medium: 'power', flow: v => .2 + .6 * load(v) },
  { from: 'generator/stator', to: 'generator/terminal-box', medium: 'power', flow: load },
  { from: 'generator/cooler', to: 'generator/frame', medium: 'air', flow: running, heat: v => ((v.stator_temperature ?? 60) - 60) / 60 },
]

/** The cutaway: the set cut lengthwise through the shaft line, the stages, seals, bearings and stator in view. */
export const gedizMachine: MachineContent<GedizMachineStage> = {
  load: machineStage,
  areas: components.map(c => ({ id: c.id, name: c.name, test: TESTS[c.id] })),
  whole: 'Türbin-jeneratörün tamamı', openTitle: 'Set boyuna kesilmiş: kademeler, salmastralar ve stator görünür', closedTitle: 'Set bütün: sahadaki gibi',
  partial: 'Gövdeler açık: kademeler, yataklar, rotor ve stator yerinde, bütün',
  label: 'Etkileşimli 3B türbin-jeneratör kesiti', loading: 'Türbin-jeneratör yükleniyor…',
  across: new Vector3(0, 0, 1), offset: 0, side: new Vector3(.35, .5, 1.3), fill: { whole: .8, area: 1.2 },
  frame: () => SET.clone(),
  aux: { name: 'Set ve yardımcı sistemleri', note: 'İşlevsel bağlantılar: hangi sistemin neyi beslediği, gerçek boru ve kablo güzergahı değil.',
    links: setLinks, side: new Vector3(.25, 1.6, 1.05), fill: 1, size: .6 },
  sensor, camera: { fov: 35, near: .05, far: 200 }, shadows: true,
}

/** The components view: one component of the set alone, its housings see-through. */
export const gedizParts: PartsContent<GedizMachineStage> = {
  load: machineStage,
  scope: id => TESTS[id as ComponentId] ?? (() => false),
  sensor, label: 'Etkileşimli 3B bileşen görünümü', loading: 'Türbin-jeneratör yükleniyor…',
  side: new Vector3(.95, .55, 1.15), background: '#1d2a36', camera: { fov: 35, near: .05, far: 200 }, shadows: true,
}
