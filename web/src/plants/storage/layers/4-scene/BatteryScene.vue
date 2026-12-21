<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ACESFilmicToneMapping, AdditiveBlending, BackSide, Box3, BoxGeometry, BufferGeometry, CanvasTexture, CircleGeometry, Color, CylinderGeometry, DirectionalLight, DoubleSide,
  EdgesGeometry, Float32BufferAttribute, Fog, Group, HemisphereLight, Line, LineBasicMaterial, LineSegments, Mesh, MeshBasicMaterial,
  MeshStandardMaterial, MOUSE, PCFSoftShadowMap, PerspectiveCamera, Plane, PlaneGeometry, PMREMGenerator, PointLight, Raycaster, RepeatWrapping, Scene,
  InstancedMesh, Object3D, Shape, ShapeGeometry, SphereGeometry, Sprite, SpriteMaterial, SRGBColorSpace, type Texture, TOUCH, Vector2, Vector3, WebGLRenderer,
  type WebGLRenderTarget } from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js'
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js'
import { FXAAShader } from 'three/addons/shaders/FXAAShader.js'
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js'
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js'
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js'
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { t } from '../../i18n'
import { cellArrangement, enclosureOf, isStringPcs, layoutOf, type Plant, stringUnits, transformerOfBlock, transformersOf } from '../1-equipment'
import { type AlarmLevel, type Fault, type Flow, type Heat, heatBand, type Unit } from '../3-calc'
import { buildAuxiliary, buildLine, buildMv, buildPcs, buildTrafo, type Kit, type Pattern } from './equipment'
import { seeded, tileEdges, yardSurface } from './ground'
import { compactYard, containerLength as L, containerWidth as W } from './yard'
import { buildInspection } from './exploded'
import { mechanismFor } from './inspection'
import { isBos, levelOf, parseKey, type Path, stepToward } from './navigation'

const props = defineProps<{
  plant: Plant; blocks: number; flow: Flow | null; soc: number | null; heat: Heat | null
  /** Temperature of a unit, for the indicator lights; from the calculations layer. */
  tempOf: (unit: Unit) => number | null
  path: Path; selected: string | null; separation?: number
  /** Scenario faults; a change repaints the indicator lights. */
  faults: readonly Fault[]
  /** Units in this view that hold or lead to an alarm, keyed as the view names them. */
  marks: Record<string, AlarmLevel>
  /** Battery power, MW, positive while discharging; sets how fast the energy flow runs. */
  power: number | null
  /** Shows the energy flow along the cables. */
  showFlow: boolean
  /** Changing this number brings the camera back to the view's starting position. */
  recenter?: number
  /** The unit on its own (block, rack, module or cell views); otherwise the path opens in place on the site. */
  isolated?: boolean
  /** X-ray: glowing edges over faint see-through bodies, so what is inside a container or a module shows through. */
  xray?: boolean
  /** Slow, gliding camera moves, for a presentation. */
  glide?: boolean
  /** A closer, slowly turning view of the site from low over its corner, in place of the plan view from far above. */
  hero?: boolean
  /** Where the alarms point, for x-ray. A thermal alarm also shows how its heat spreads to the units around it. */
  faultsAt?: readonly { at: Path; level: AlarmLevel; thermal: boolean }[]
  /** A short text for marked units, shown over their sign in x-ray. */
  notes?: Record<string, string>
  /** Thermal runaway: the hottest temperature inside a unit, °C, or null; units over 70 °C glow and burning ones flame. */
  heatOf?: ((at: Path) => number | null) | null
  /** Transformers (1-based) whose place on the canvas the host wants, to pin their twins' verdicts there. */
  pinned?: readonly number[]
}>()
// Counts and the transformer type come from the equipment layer.
const layout = () => layoutOf(props.plant)
const emit = defineEmits<{
  failure: []; select: [unit: string | null]; open: [unit: string]; enter: [unit: string]; up: []; menu: [at: { unit: string | null; x: number; y: number }]
  /** An alarm sign clicked in x-ray, with the key of the marked unit. */
  alarm: [unit: string]
  /** Where the pinned transformers stand on the canvas, px from its top left; empty off the site view. */
  pins: [at: Record<number, { x: number; y: number }>]
}>()
const host = ref<HTMLDivElement>()
let renderer: WebGLRenderer | undefined
let controls: OrbitControls | undefined
let resize: ResizeObserver | undefined
let environment: WebGLRenderTarget | undefined
let skyLight: WebGLRenderTarget | undefined
let outdoor = false
let composer: EffectComposer | undefined
let antialias: ShaderPass | undefined
let bloom: UnrealBloomPass | undefined
// The background quad has no physical depth. A normal-material override would turn
// it into a two-unit wall at the world origin and darken the floor behind it.
class SceneOcclusion extends GTAOPass {
  override renderOverride(...args: Parameters<GTAOPass['renderOverride']>) {
    const backdrop = scene.background
    scene.background = null
    try { super.renderOverride(...args) } finally { scene.background = backdrop }
  }
}
let occlusion: GTAOPass | undefined
let hovered: string | null = null
let lastClaim = ''
const labelMaterials = new Map<string, SpriteMaterial>()
const labels: { sprite: Sprite; key: string }[] = []
let paint = 0
let loop = 0
const camera = new PerspectiveCamera(32, 1, .05, 900)
const scene = new Scene()
const site = new Group()
const sun = new DirectionalLight('#fff1dc', 2.4)
// Fill from the shaded side and a rim from behind keep shadowed faces readable instead of grey.
const fill = new DirectionalLight('#bcd3ee', .4)
const rim = new DirectionalLight('#dfe9f7', .3)
const statusMaterial = new MeshBasicMaterial({ color: '#7d8791' })
const heatMaterial = new MeshStandardMaterial({ color: '#c9d0d3', roughness: .55, metalness: .2 })
const fillMaterial = new MeshBasicMaterial({ color: '#3b82f6' })
const outlineMaterial = new LineBasicMaterial({ color: '#3b82f6' })
// Alarm marks: a glowing box with a sign above, amber for a warning and red for a critical alarm. They live outside the
// site group so a rebuild of the view does not dispose them.
const ALARM_TONE: Record<AlarmLevel, string> = { warning: '#f59e0b', critical: '#ef4444' }
const alarmEdge = { warning: new LineBasicMaterial({ color: ALARM_TONE.warning }), critical: new LineBasicMaterial({ color: ALARM_TONE.critical }) }
const alarmGlow = {
  warning: new MeshBasicMaterial({ color: ALARM_TONE.warning, transparent: true, opacity: .3, depthWrite: false }),
  critical: new MeshBasicMaterial({ color: ALARM_TONE.critical, transparent: true, opacity: .3, depthWrite: false }),
}
/** In x-ray, a soft light around a faulty cell too small to find on its own. */
const spotHalo = {
  warning: new MeshBasicMaterial({ color: ALARM_TONE.warning, transparent: true, opacity: .22, depthWrite: false, blending: AdditiveBlending, toneMapped: false }),
  critical: new MeshBasicMaterial({ color: ALARM_TONE.critical, transparent: true, opacity: .22, depthWrite: false, blending: AdditiveBlending, toneMapped: false }),
}
const signs = new Map<AlarmLevel, CanvasTexture>()
const sharedMaterials = () => [statusMaterial, heatMaterial, fillMaterial, outlineMaterial, alarmEdge.warning, alarmEdge.critical, alarmGlow.warning, alarmGlow.critical,
  spotHalo.warning, spotHalo.critical]
const alarmLayer = new Group()
const heatLayer = new Group()
const materials = new Map<string, MeshStandardMaterial>()
const textures = new Map<string, CanvasTexture>()
const canvases = new Map<Pattern, HTMLCanvasElement>()
const fills: Mesh[] = []
// Energy flow. Each cable run is listed in the direction of discharge; runs that share a trench are cut into pieces so
// one row of arrows shows their summed power. Colours follow the single-line diagram: DC green, LV blue, MV red.
type Voltage = 'dc' | 'lv' | 'mv'
type Run = { points: Vector3[]; voltage: Voltage; share: () => number; rating: number }
type Piece = { from: Vector3; to: Vector3; length: number; voltage: Voltage; runs: Run[]; offset: number; first: number; count: number }
const FLOW_TONE: Record<Voltage, string> = { dc: '#22c55e', lv: '#3b82f6', mv: '#ef4444' }
const FLOW_GAP: Record<Voltage, number> = { dc: 1.1, lv: 1.5, mv: 2 }
const FLOW_SIZE: Record<Voltage, number> = { dc: .95, lv: 1.45, mv: 1.7 }
const runs: Run[] = []
const pieces: Piece[] = []
const arrows = new Map<Voltage, InstancedMesh>()
const dummy = new Object3D()
const units = new Map<string, Mesh[]>()
const pickable: Mesh[] = []
const leds: { mesh: Mesh; unit: Unit }[] = []
const focus = new Vector3()
let span = 20
/** Which long side of a container the camera starts on: 1 the front, -1 the back. */
let viewFrom = 1
let backdrops: { sky: Texture; studio: Texture } | undefined

function palette() {
  const css = getComputedStyle(document.documentElement)
  const read = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback
  return {
    charge: read('--cyan', '#0e7490'), discharge: read('--success', '#16a34a'), idle: '#8a949d', none: '#4b5563',
    normal: '#c9d0d3', watch: read('--amber', '#d97706'), high: read('--danger', '#dc2626'), fill: read('--action', '#3b82f6'),
    ok: read('--success', '#16a34a'), pick: read('--accent', '#3b82f6'),
  }
}

// Surfaces are drawn on small canvases and tinted by each material's colour; nothing is downloaded.
// 'stones', 'grass' and 'grid' are drawn in colour and are used with a white material.
function canvasOf(kind: Pattern) {
  const cached = canvases.get(kind)
  if (cached) return cached
  if (kind === 'stones' || kind === 'grass') {
    const sheet = yardSurface(kind)
    canvases.set(kind, sheet)
    return sheet
  }
  const size = 256, sheet = document.createElement('canvas')
  sheet.width = size; sheet.height = size
  const ctx = sheet.getContext('2d')!
  const rand = seeded(kind.length * 977 + 13)
  const grey = (v: number, a = 1) => `rgba(${v},${v},${v},${a})`
  const speckle = (count: number, low: number, high: number, radius: number, alpha: number) => {
    for (let i = 0; i < count; i++) {
      ctx.fillStyle = grey(Math.round(low + rand() * (high - low)), alpha)
      ctx.beginPath(); ctx.arc(rand() * size, rand() * size, .4 + rand() * radius, 0, Math.PI * 2); ctx.fill()
    }
  }
  const tiled = tileEdges(size)
  if (kind === 'fence') {
    ctx.strokeStyle = grey(255); ctx.lineWidth = 3
    for (let k = -size; k <= size * 2; k += 32) {
      ctx.beginPath(); ctx.moveTo(k, 0); ctx.lineTo(k + size, size); ctx.stroke()
      ctx.beginPath(); ctx.moveTo(k, size); ctx.lineTo(k + size, 0); ctx.stroke()
    }
  } else if (kind === 'perf' || kind === 'hex') {
    // Perforated sheet: staggered round holes; the module grilles are denser than a door.
    const pitch = kind === 'hex' ? 16 : 32, hole = kind === 'hex' ? 5 : 7
    ctx.fillStyle = grey(238); ctx.fillRect(0, 0, size, size)
    for (let y = pitch / 2, row = 0; y < size; y += pitch / 2, row++) for (let x = row % 2 ? pitch / 2 : 0; x < size + 1; x += pitch) {
      tiled(x, y, hole, (px, py) => { ctx.fillStyle = grey(52); ctx.beginPath(); ctx.arc(px, py, hole, 0, Math.PI * 2); ctx.fill() })
    }
  } else if (kind === 'grid') {
    // Air-conditioner grille: light square bars over the blue-grey coil behind.
    const coil = ctx.createLinearGradient(0, 0, size, size)
    coil.addColorStop(0, '#5a7a8e'); coil.addColorStop(1, '#46637a')
    ctx.fillStyle = coil; ctx.fillRect(0, 0, size, size)
    ctx.strokeStyle = 'rgba(190,215,228,.35)'; ctx.lineWidth = 1
    for (let x = 2; x < size; x += 4) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, size); ctx.stroke() }
    for (let k = 0; k < size; k += 16) {
      ctx.fillStyle = 'rgba(0,0,0,.28)'; ctx.fillRect(0, k + 4, size, 3); ctx.fillRect(k + 4, 0, 3, size)
      ctx.fillStyle = '#ecebe6'; ctx.fillRect(0, k, size, 4); ctx.fillRect(k, 0, 4, size)
    }
  } else if (kind === 'louver') {
    for (let y = 0; y < size; y += 32) {
      const band = ctx.createLinearGradient(0, y, 0, y + 28)
      band.addColorStop(0, grey(250)); band.addColorStop(1, grey(196))
      ctx.fillStyle = band; ctx.fillRect(0, y, size, 28)
      ctx.fillStyle = grey(96); ctx.fillRect(0, y + 28, size, 4)
    }
  } else if (kind === 'galv') {
    // Hot-dip galvanising: soft crystalline patches.
    ctx.fillStyle = grey(206); ctx.fillRect(0, 0, size, size)
    for (let i = 0; i < 160; i++) {
      const x = rand() * size, y = rand() * size, r = 6 + rand() * 18, v = Math.round(178 + rand() * 60), corners = 5 + Math.floor(rand() * 3)
      const points = Array.from({ length: corners }, (_, k) => [k / corners * Math.PI * 2, r * (.6 + rand() * .4)])
      tiled(x, y, r, (px, py) => {
        ctx.fillStyle = grey(v, .4); ctx.beginPath()
        points.forEach(([a, d], k) => {
          if (k) ctx.lineTo(px + Math.cos(a) * d, py + Math.sin(a) * d)
          else ctx.moveTo(px + Math.cos(a) * d, py + Math.sin(a) * d)
        })
        ctx.fill()
      })
    }
    speckle(900, 190, 240, .8, .3)
  } else if (kind === 'powder') {
    // Powder coat: a faint orange-peel texture, mostly felt through the bump map.
    ctx.fillStyle = grey(236); ctx.fillRect(0, 0, size, size)
    speckle(9000, 220, 250, 1.2, .5)
  } else if (kind === 'asphalt') {
    ctx.fillStyle = grey(150); ctx.fillRect(0, 0, size, size)
    speckle(8000, 60, 190, 1.2, .6)
  } else if (kind === 'ribs') {
    for (let x = 0; x < size; x++) {
      const p = x / size
      const v = p < .38 ? 240 : p < .5 ? 240 - (p - .38) / .12 * 44 : p < .88 ? 214 : 196 + (p - .88) / .12 * 44
      ctx.fillStyle = grey(Math.round(v)); ctx.fillRect(x, 0, 1, size)
    }
    speckle(500, 200, 255, 1, .18)
  } else if (kind === 'brushed') {
    ctx.fillStyle = grey(222); ctx.fillRect(0, 0, size, size)
    for (let y = 0; y < size; y++) { ctx.fillStyle = grey(Math.round(190 + rand() * 65), .35); ctx.fillRect(0, y, size, 1) }
  } else if (kind === 'tread') {
    ctx.fillStyle = grey(196); ctx.fillRect(0, 0, size, size)
    speckle(1200, 170, 230, 1, .5)
    for (let y = 16; y < size; y += 32) for (let x = 16; x < size; x += 32) {
      const turn = ((x + y) / 32) % 2 ? Math.PI / 4 : -Math.PI / 4
      ctx.save(); ctx.translate(x, y); ctx.rotate(turn)
      ctx.fillStyle = grey(130); ctx.beginPath(); ctx.ellipse(1, 2, 10, 3, 0, 0, Math.PI * 2); ctx.fill()
      ctx.fillStyle = grey(245); ctx.beginPath(); ctx.ellipse(0, 0, 10, 3, 0, 0, Math.PI * 2); ctx.fill()
      ctx.restore()
    }
  } else {
    ctx.fillStyle = grey(kind === 'gravel' ? 205 : 232); ctx.fillRect(0, 0, size, size)
    if (kind === 'gravel') { speckle(5200, 120, 250, 2.6, .9); speckle(900, 80, 140, 1.4, .6) }
    else { speckle(4200, 185, 255, 1.3, .45); speckle(240, 150, 190, 2.2, .25) }
    if (kind === 'slab') { ctx.fillStyle = grey(150); ctx.fillRect(0, size - 3, size, 3); ctx.fillRect(size - 3, 0, 3, size) }
  }
  canvases.set(kind, sheet)
  return sheet
}
function surface(kind: Pattern, rx: number, ry: number) {
  const key = `${kind}/${rx}/${ry}`
  if (!textures.has(key)) {
    const texture = new CanvasTexture(canvasOf(kind))
    texture.wrapS = texture.wrapT = RepeatWrapping
    texture.repeat.set(rx, ry); texture.colorSpace = SRGBColorSpace; texture.anisotropy = 8
    textures.set(key, texture)
  }
  return textures.get(key)!
}
// Shared materials, kept from one build to the next and released when the scene closes.
function mat(color: string, roughness = .6, metalness = .1, kind?: Pattern, repeat: [number, number] = [1, 1], bump = .5) {
  const key = `${color}/${roughness}/${metalness}/${kind}/${repeat}`
  if (!materials.has(key)) {
    const material = new MeshStandardMaterial({ color, roughness, metalness })
    if (kind) {
      const texture = surface(kind, ...repeat)
      material.map = texture
      if (kind === 'fence') Object.assign(material, { transparent: true, alphaTest: .4, side: DoubleSide })
      else Object.assign(material, { bumpMap: texture, bumpScale: bump })
    }
    materials.set(key, material)
  }
  return materials.get(key)!
}
// Generic safety stickers and markings, drawn in code: no maker, model or site text.
function decal(kind: string) {
  const key = `decal/${kind}`
  const cached = materials.get(key)
  if (cached) return cached
  const sheet = document.createElement('canvas')
  sheet.width = kind === 'danger' ? 160 : 256; sheet.height = 256
  const ctx = sheet.getContext('2d')!
  const shape = (points: number[][], color: string) => {
    ctx.fillStyle = color; ctx.beginPath()
    points.forEach(([x, y], i) => {
      if (i) ctx.lineTo(x, y)
      else ctx.moveTo(x, y)
    })
    ctx.closePath(); ctx.fill()
  }
  const bars = (x: number, y: number, widths: number[], color: string, gap = 12, h = 6) => {
    ctx.fillStyle = color
    widths.forEach((w, i) => { ctx.fillRect(x, y + i * gap, w, h) })
  }
  if (kind === 'shock') {
    shape([[128, 14], [244, 228], [12, 228]], '#151515')
    shape([[128, 44], [218, 212], [38, 212]], '#f2c200')
    shape([[146, 78], [100, 152], [126, 152], [110, 202], [158, 126], [132, 126], [150, 78]], '#151515')
  } else if (kind === 'class9') {
    shape([[128, 4], [252, 128], [128, 252], [4, 128]], '#fbfbf8')
    ctx.strokeStyle = '#151515'; ctx.lineWidth = 3; ctx.setLineDash([7, 5]); ctx.beginPath()
    ctx.moveTo(128, 16); ctx.lineTo(240, 128); ctx.lineTo(128, 240); ctx.lineTo(16, 128); ctx.closePath(); ctx.stroke(); ctx.setLineDash([])
    ctx.save(); ctx.beginPath(); ctx.moveTo(128, 22); ctx.lineTo(228, 122); ctx.lineTo(28, 122); ctx.closePath(); ctx.clip()
    for (let x = 34; x < 228; x += 28) { ctx.fillStyle = '#151515'; ctx.fillRect(x, 0, 14, 124) }
    ctx.restore()
    ctx.fillStyle = '#151515'; ctx.font = 'bold 50px Arial'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'
    ctx.fillText('9', 128, 192); ctx.fillRect(114, 214, 28, 4)
  } else if (kind === 'notice') {
    ctx.fillStyle = '#151515'; ctx.fillRect(0, 0, 256, 256)
    ctx.fillStyle = '#f2c200'; ctx.fillRect(10, 10, 236, 236)
    bars(40, 50, [176, 150, 170, 120, 160], '#151515', 34, 16)
  } else if (kind === 'danger') {
    ctx.fillStyle = '#efe6c8'; ctx.fillRect(0, 0, 160, 256)
    for (let r = 0; r < 3; r++) {
      const y = 8 + r * 84
      for (const x of [8, 84]) { ctx.fillStyle = '#c0262d'; ctx.fillRect(x, y, 68, 30); bars(x + 10, y + 8, [48, 36], '#f6efe0', 10, 4) }
      bars(10, y + 40, [140, 120, 132, 96], '#8f8572', 9, 4)
    }
  } else if (kind === 'plus' || kind === 'minus') {
    ctx.fillStyle = '#f4f4f0'; ctx.fillRect(kind === 'plus' ? 108 : 40, 40, 40, kind === 'plus' ? 176 : 0); ctx.fillRect(40, 108, 176, 40)
  } else if (kind === 'qr') {
    ctx.fillStyle = '#3a4046'
    const cells = seeded(41)
    for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) if (cells() < .5) ctx.fillRect(x * 16, y * 16, 16, 16)
    for (const [x, y] of [[0, 0], [160, 0], [0, 160]]) { ctx.clearRect(x, y, 96, 96); ctx.fillRect(x, y, 96, 96); ctx.clearRect(x + 16, y + 16, 64, 64); ctx.fillRect(x + 32, y + 32, 32, 32) }
  } else if (kind === 'cell') {
    // Generic cell label: chemistry pictograms, barcode and data lines, no maker or model.
    ctx.fillStyle = '#f6f6f2'; ctx.fillRect(0, 0, 256, 256)
    ctx.fillStyle = '#20262c'; ctx.fillRect(0, 0, 256, 40)
    bars(16, 14, [120], '#f6f6f2', 0, 12)
    bars(16, 60, [170, 130, 150, 110, 160, 90], '#5d666d', 16, 7)
    const lines = seeded(7)
    for (let x = 16; x < 160; x += 3) if (lines() < .6) { ctx.fillStyle = '#20262c'; ctx.fillRect(x, 170, lines() < .5 ? 2 : 1, 50) }
    ctx.strokeStyle = '#20262c'; ctx.lineWidth = 5
    ctx.beginPath(); ctx.moveTo(200, 172); ctx.lineTo(228, 220); ctx.lineTo(172, 220); ctx.closePath(); ctx.stroke()
    ctx.beginPath(); ctx.arc(200, 90, 26, 0, Math.PI * 2); ctx.stroke(); ctx.beginPath(); ctx.moveTo(182, 72); ctx.lineTo(218, 108); ctx.stroke()
    ctx.fillStyle = '#20262c'; ctx.fillRect(190, 132, 20, 26); ctx.fillRect(196, 126, 8, 6)
  } else if (kind === 'plate') {
    // Rating plate: engraved stainless with ruled rows.
    ctx.fillStyle = '#c9ced2'; ctx.fillRect(0, 0, 256, 256)
    ctx.strokeStyle = '#4a5157'; ctx.lineWidth = 4; ctx.strokeRect(8, 8, 240, 240)
    ctx.fillStyle = '#4a5157'; ctx.fillRect(8, 8, 240, 34)
    for (let r = 0; r < 9; r++) { ctx.fillRect(18, 56 + r * 21, 220, 1.5); bars(22, 61 + r * 21, [60 + (r * 37) % 70], '#4a5157', 0, 6) ; bars(140, 61 + r * 21, [40 + (r * 23) % 50], '#4a5157', 0, 6) }
    for (const [x, y] of [[20, 20], [236, 20], [20, 236], [236, 236]]) { ctx.beginPath(); ctx.arc(x, y, 5, 0, Math.PI * 2); ctx.fill() }
  } else if (kind.startsWith('num:')) {
    const text = kind.slice(4)
    ctx.fillStyle = '#151515'; ctx.font = `bold ${text.length > 1 ? 120 : 170}px Arial`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'
    ctx.fillText(text, 128, 138)
    ctx.strokeStyle = '#151515'; ctx.lineWidth = 8; ctx.strokeRect(24, 24, 208, 208)
  }
  const texture = new CanvasTexture(sheet)
  texture.colorSpace = SRGBColorSpace; texture.anisotropy = 8
  textures.set(key, texture)
  const material = new MeshStandardMaterial({ map: texture, roughness: .45, metalness: 0, alphaTest: .5 })
  materials.set(key, material)
  return material
}
// Real equipment has softened edges; a small bevel on anything thicker than a sheet removes the toy-block look.
// Boxes and cylinders of one size share one geometry, kept from build to build: the site is built again at every step
// down, and making and uploading the same few thousand shapes each time stalls the camera's flight.
const shapes = new Map<string, BufferGeometry>()
const sharedShapes = new Set<BufferGeometry>()
function shape(key: string, make: () => BufferGeometry) {
  let geometry = shapes.get(key)
  if (!geometry) { geometry = make(); shapes.set(key, geometry); sharedShapes.add(geometry) }
  return geometry
}
function box(material: MeshStandardMaterial | MeshBasicMaterial, x: number, y: number, z: number, w: number, h: number, d: number) {
  const edge = Math.min(w, h, d)
  const geometry = shape(`b/${w.toFixed(4)}/${h.toFixed(4)}/${d.toFixed(4)}`, () =>
    (edge >= .05 ? new RoundedBoxGeometry(w, h, d, 2, Math.min(edge * .14, .05)) : new BoxGeometry(w, h, d)))
  const mesh = new Mesh(geometry, material)
  mesh.position.set(x, y, z); mesh.castShadow = true; mesh.receiveShadow = true
  site.add(mesh)
  return mesh
}
function cylinder(material: MeshStandardMaterial, x: number, y: number, z: number, r: number, h: number,
  turn: 'y' | 'x' | 'z' = 'y', arc = Math.PI * 2) {
  const mesh = new Mesh(shape(`c/${r.toFixed(4)}/${h.toFixed(4)}/${arc.toFixed(4)}`, () => new CylinderGeometry(r, r, h, r >= .18 ? 64 : 28, 1, arc < Math.PI * 2, 0, arc)), material)
  mesh.position.set(x, y, z); mesh.castShadow = true; mesh.receiveShadow = true
  if (turn === 'x') mesh.rotation.x = Math.PI / 2
  if (turn === 'z') mesh.rotation.z = Math.PI / 2
  site.add(mesh)
  return mesh
}
// Everything added since `start` turns about a vertical axis: an opening door, or a unit facing the other way.
const up = new Vector3(0, 1, 0)
function spin(start: number, cx: number, cz: number, angle: number) {
  const c = Math.cos(angle), s = Math.sin(angle)
  for (const item of site.children.slice(start)) {
    const dx = item.position.x - cx, dz = item.position.z - cz
    item.position.x = cx + dx * c + dz * s
    item.position.z = cz - dx * s + dz * c
    item.rotateOnWorldAxis(up, angle)
  }
}
function led(unit: Unit, x: number, y: number, z: number, w: number, h: number, d: number) {
  const mesh = box(new MeshBasicMaterial({ color: '#4b5563' }), x, y, z, w, h, d)
  mesh.castShadow = false
  leds.push({ mesh, unit })
}
function ground(size: number, material: MeshStandardMaterial, y = 0) {
  const plane = new Mesh(shape('floor/' + size, () => new PlaneGeometry(size, size).rotateX(-Math.PI / 2)), material)
  plane.position.y = y; plane.receiveShadow = true; site.add(plane)
}
function patch(x: number, z: number, w: number, d: number, material: MeshStandardMaterial, y: number) {
  const plane = new Mesh(new PlaneGeometry(w, d).rotateX(-Math.PI / 2), material)
  plane.position.set(x, y, z); plane.receiveShadow = true; site.add(plane)
}
function labelMaterial(text: string) {
  const cached = labelMaterials.get(text)
  if (cached) return cached
  const sheet = document.createElement('canvas')
  sheet.width = 128; sheet.height = 128
  const ctx = sheet.getContext('2d')!
  ctx.fillStyle = '#182b41'; ctx.beginPath(); ctx.arc(64, 64, 54, 0, Math.PI * 2); ctx.fill()
  ctx.strokeStyle = '#e7eef7'; ctx.lineWidth = 5; ctx.stroke()
  ctx.fillStyle = '#ffffff'; ctx.font = `600 ${text.length > 2 ? 40 : text.length > 1 ? 54 : 64}px Arial`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'
  ctx.fillText(text, 64, 68, 94)
  const texture = new CanvasTexture(sheet)
  texture.colorSpace = SRGBColorSpace
  const material = new SpriteMaterial({ map: texture, depthTest: false, depthWrite: false, toneMapped: false })
  labelMaterials.set(text, material)
  return material
}
function label(text: string, x: number, y: number, z: number, size = 1.6) {
  const sprite = new Sprite(labelMaterial(text))
  sprite.layers.set(1)
  sprite.position.set(x, y, z); sprite.scale.set(size * .7, size * .7, 1)
  // A number shows only for the unit under the pointer or the picked one.
  sprite.visible = false
  site.add(sprite)
  labels.push({ sprite, key: lastClaim })
}
function showLabels() {
  for (const { sprite, key } of labels) {
    const overviewLabel = (!props.path.block && !props.path.part && key.startsWith('block:'))
      || (!!props.path.part && !props.path.component && key.startsWith('part:'))
      || (key.startsWith('layer:') && (props.separation ?? 100) >= 65)
    sprite.visible = key !== '' && (key === hovered || key === props.selected || overviewLabel)
  }
}
// Everything added since `start` belongs to the unit with this key and can be picked.
/** While set, parts are drawn without units of their own: they belong to the enclosing unit's claim. */
let quiet = false
function claim(key: string, start: number) {
  if (quiet) {
    // A rack seen through a closed container: its parts keep their battery unit for the thermal x-ray.
    const parts = key.split('/').map(parseKey), rack = parts.find((part) => part.kind === 'rack')?.n, module = parts.find((part) => part.kind === 'module')?.n
    if (rack) {
      const meshes: Mesh[] = []
      for (const item of site.children.slice(start)) item.traverse((part) => { if (part instanceof Mesh) meshes.push(part) })
      quietUnits.push({ meshes, unit: { block: quietBlock, rack, ...(module ? { module } : {}) } })
    }
    return
  }
  const meshes: Mesh[] = []
  for (const item of site.children.slice(start)) item.traverse((part) => { if (part instanceof Mesh) meshes.push(part) })
  units.set(key, meshes); pickable.push(...meshes)
  lastClaim = key
}
const count = () => site.children.length

// Outdoor battery container in off-white powder coat, 20 ft (6.06 × 2.44 m) on concrete beams: a door per rack bay on
// both long sides, half the racks on each, and the control door and louvres on the ends. The racks are reached from
// outside; there is no walk-in aisle.
const BAY_D = .75
const perSide = () => Math.ceil(layout().racks / 2)
const bayWidth = () => (L - .5) / perSide()
const POWDER = '#ecebe7', TRIM = '#e0dfda', RUBBER = '#1c1e20', DARK = '#2a2d30', ORANGE = '#f07a2a'
const powder = () => mat(POWDER, .52, .05, 'powder', [2, 3], .06)
const trim = () => mat(TRIM, .5, .05, 'powder', [1, 1], .05)
const galv = () => mat('#c3c8cb', .38, .8, 'galv', [1, 4], .05)
const concrete = () => mat('#bdb9b0', .9, 0, 'slab', [3, 1], .3)
const louvre = () => mat(POWDER, .55, .1, 'louver', [1, 1.4], .9)
const grille = () => mat('#ffffff', .5, .2, 'grid', [2, 3], .4)
const stones = (w: number, d: number) => mat('#ffffff', .95, 0, 'stones', [Math.round(w / 1.6), Math.round(d / 1.6)], .6)
const grass = (size: number) => mat('#ffffff', 1, 0, 'grass', [Math.round(size / 6), Math.round(size / 6)], .4)

function cabinetBody(x0: number, z0: number, length: number, detail: boolean, n: number | null, control: boolean, sides: 1 | 2 = 2) {
  const shell = powder(), edge = trim(), rubber = mat(RUBBER, .85, 0), dark = mat(DARK, .7, .2)
  for (const sz of [-1, 1]) box(concrete(), x0, .15, z0 + sz * (W / 2 - .2), length + .5, .3, .6)
  box(shell, x0, 1.75, sides === 1 ? z0 - BAY_D / 2 : z0, length, 2.9, W - sides * BAY_D)
  // Each door side is a recess framed by a sill, a header and the two end posts.
  for (const side of sides === 2 ? [1, -1] : [1]) {
    const zr = z0 + side * (W / 2 - BAY_D / 2)
    box(shell, x0, 3.1, zr, length, .2, BAY_D)
    box(shell, x0, .4, zr, length, .2, BAY_D)
    for (const sx of [-1, 1]) box(shell, x0 + sx * (length / 2 - .125), 1.75, zr, .25, 2.9, BAY_D)
  }
  box(edge, x0, 3.235, z0, length + .04, .07, W + .04)
  // Corner posts and castings, bolted down to the beams with galvanised brackets.
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    const px = x0 + sx * (length / 2 - .1), pz = z0 + sz * (W / 2 - .1)
    box(edge, px, 1.75, pz, .22, 2.6, .22)
    for (const y of [.39, 3.11]) {
      box(edge, px, y, pz, .24, .18, .24)
      if (detail) { box(dark, px, y, pz + sz * .122, .08, .08, .004); box(dark, px + sx * .122, y, pz, .004, .08, .08) }
    }
    box(galv(), px, .345, pz + sz * .17, .2, .09, .1)
  }
  if (sides === 1 && detail) for (let x = -length / 2 + 1.22; x < length / 2 - .5; x += 1.22) box(mat('#c9c7c0', .6), x0 + x, 1.75, z0 - W / 2 - .004, .02, 2.6, .008)
  box(louvre(), x0 - length / 2 - .012, 2.35, z0 - .1, .02, 1.3, 1.9)
  if (!control) return
  // Control end: louvre, a small door with a display, switches and the charge gauge, hazard markings and the block number.
  const ex = x0 + length / 2
  box(louvre(), ex + .012, 2.5, z0 - .3, .02, 1, 1.5)
  box(rubber, ex + .006, 1.15, z0 - .3, .01, 1.36, 1.36)
  box(shell, ex + .02, 1.15, z0 - .3, .03, 1.3, 1.3)
  box(edge, ex + .05, 1.5, z0 - .55, .04, .34, .6)
  box(new MeshBasicMaterial({ color: '#2b3a44' }), ex + .072, 1.5, z0 - .42, .004, .22, .26)
  cylinder(dark, ex + .08, 1.5, z0 - .75, .035, .04, 'z')
  box(dark, ex + .045, 1, z0 - .55, .01, .62, .14)
  const fill = box(fillMaterial, ex + .052, 1, z0 - .55, .005, .6, .1)
  fill.userData = { base: .7, height: .6 }; fills.push(fill)
  box(heatMaterial, ex + .05, 1, z0 - .2, .02, .08, .08)
  box(statusMaterial, ex - .35, 3.36, z0 - .8, .16, .2, .16)
  box(decal('class9'), ex + .015, 1.6, z0 + .72, .004, .5, .5)
  box(decal('notice'), ex + .015, .95, z0 + .72, .004, .17, .46)
  if (n !== null) box(decal(`num:${n}`), ex + .015, 2.6, z0 + .82, .004, .4, .4)
  if (detail) {
    cylinder(galv(), ex + .07, 1.75, z0 - 1.05, .03, 2.6)
    cylinder(mat('#8fb83a', .5), ex + .05, .62, z0 - .95, .012, .25)
  }
}
function bayRow(x0: number, z0: number, length: number, bays: number, each: (i: number, cx: number, bw: number) => void) {
  const bw = (length - .5) / bays, zf = z0 + W / 2
  for (let i = 1; i < bays; i++) box(powder(), x0 - length / 2 + .25 + i * bw, 1.75, zf - BAY_D / 2, .06, 2.5, BAY_D)
  for (let i = 0; i < bays; i++) each(i, x0 - length / 2 + .25 + (i + .5) * bw, bw)
}
// The racks of one container: the first half behind the front doors, the rest behind the back doors, built like the
// front and turned half a circle about the container's centre.
function rackRows(x0: number, z0: number, each: (i: number, cx: number, bw: number) => void) {
  const per = perSide(), racks = layout().racks
  bayRow(x0, z0, L, per, (i, cx, bw) => each(i, cx, bw))
  const start = count()
  bayRow(x0, z0, L, per, (i, cx, bw) => { if (per + i < racks) each(per + i, cx, bw) })
  spin(start, x0, z0, Math.PI)
}
// One rack bay: a door with its own cooling unit, black gasket, lock rod and stickers; an open door shows the modules.
function bay(cx: number, zf: number, bw: number, open: boolean, detail: 'site' | 'block' | 'rack', unit: Unit | null) {
  const dw = bw - .1, shell = powder(), edge = trim(), rubber = mat(RUBBER, .85, 0)
  if (open) {
    for (const s of [-1, 1]) box(rubber, cx + s * (bw / 2 - .04), 1.75, zf + .004, .025, 2.5, .008)
    for (const y of [.515, 2.985]) box(rubber, cx, y, zf + .004, bw - .06, .025, .008)
  } else box(rubber, cx, 1.75, zf + .003, bw - .05, 2.48, .006)
  if (detail !== 'site') for (const y of [.85, 1.75, 2.65]) box(edge, cx - bw / 2 + .045, y, zf + .045, .06, .16, .07)
  const start = count()
  box(shell, cx, 1.75, zf + .025, dw, 2.44, .04)
  if (detail === 'site') box(grille(), cx, 2.3, zf + .047, dw * .62, .88, .004)
  else {
    box(edge, cx, 2.3, zf + .055, dw * .72, 1, .02)
    box(grille(), cx, 2.3, zf + .067, dw * .62, .88, .004)
    box(grille(), cx - dw * .18, 1.5, zf + .047, .3, .3, .004)
    box(decal('shock'), cx + dw * .2, 1.12, zf + .046, .2, .18, .002)
  }
  box(decal('danger'), cx - dw * .18, .95, zf + .046, .26, .44, .002)
  const rx = cx + dw / 2 - .07
  cylinder(galv(), rx, 1.75, zf + .07, .014, 2.3)
  box(mat('#3a3d40', .5, .3), rx - .025, 1.35, zf + .08, .05, .22, .04)
  if (detail !== 'site') for (const y of [.75, 2.75]) box(edge, rx, y, zf + .06, .07, .05, .05)
  if (unit && detail === 'block') led(unit, cx + dw * .2, 1.5, zf + .047, .05, .05, .004)
  if (!open) return
  // Seen from inside, an open door shows its gasket as a black rim and the back of its cooling unit.
  for (const s of [-1, 1]) box(rubber, cx + s * (dw / 2 - .03), 1.75, zf, .03, 2.38, .008)
  for (const y of [.57, 2.93]) box(rubber, cx, y, zf, dw - .06, .03, .008)
  box(shell, cx, 2.15, zf - .17, dw * .7, 1.3, .32)
  // Inner face of the door cooler: warm rack air in at the top, cold air out below, a rating plate between them and the
  // condensate drain under the unit.
  const face = zf - .333, dark = mat(DARK, .7, .2)
  box(dark, cx, 2.53, face, dw * .58, .42, .004)
  box(grille(), cx, 2.53, face - .002, dw * .54, .38, .004)
  box(dark, cx, 1.76, face, dw * .58, .3, .004)
  box(louvre(), cx, 1.76, face - .002, dw * .54, .26, .004)
  box(decal('plate'), cx + dw * .18, 2.16, face, .14, .14, .004)
  box(edge, cx, 2.03, face, dw * .66, .012, .006)
  cylinder(mat(RUBBER, .85, 0), cx - dw * .25, 1.43, zf - .26, .012, .14)
  // A door stands at a right angle; with a module pulled out it is swung back further so its cooler clears the drawer.
  spin(start, cx - bw / 2 + .045, zf + .045, detail === 'rack' && props.path.module ? -2.5 : -1.75)
  if (detail !== 'site' && unit) rackInterior(cx, zf, bw, detail === 'rack', unit.block, unit.rack ?? 1)
}
// Behind the door: white modules on galvanised rails, perforated fronts, orange links between them, an air duct on top.
function rackInterior(cx: number, zf: number, bw: number, pick: boolean, block: number, rack: number) {
  const mw = bw - .26, front = zf - .1, depth = .55, zc = front - depth / 2
  const body = mat('#efeee9', .5, .05, 'powder', [1, 1], .05), holes = mat('#efeee9', .55, .05, 'hex', [1.6, .7], .25)
  const grip = mat('#e4e3de', .45, .05), orange = mat(ORANGE, .5, .05), dark = mat(DARK, .7, .2), rail = galv()
  box(mat('#d4d7d6', .75, .05), cx, 1.75, zf - .745, bw - .06, 2.44, .01)
  box(powder(), cx, .53, zf - .375, bw - .06, .04, .74)
  box(dark, cx, 2.86, zf - .33, bw - .1, .16, .5)
  cylinder(rail, cx, 2.76, zf - .09, .022, bw - .1, 'z')
  for (const s of [-1, 1]) box(rail, cx + s * (mw / 2 + .045), 1.62, front - .02, .05, 2.2, .05)
  const modules = layout().modules, pitch = Math.min(.265, 2.1 / modules), mh = pitch * .92
  const { path } = props
  const pulled = pick && !props.isolated && path.block === block && path.rack === rack ? path.module : undefined
  for (let m = 0; m < modules; m++) {
    const y = .56 + pitch / 2 + m * pitch, start = count()
    if (m + 1 === pulled) {
      pullOut(cx, y, front, mw, mh, depth, block, rack, m + 1, path.cell)
      if (m < modules - 1) box(orange, cx - mw * .3, y + pitch / 2, front + .01, .1, .03, .05)
      continue
    }
    box(body, cx, y, zc, mw, mh, depth)
    box(holes, cx - mw * .12, y, front + .002, mw * .42, .17, .004)
    led({ block, rack, module: m + 1 }, cx - mw * .37, y + .08, front + .003, .018, .018, .004)
    if (pick) {
      box(mat('#cfcec8', .6), cx + mw * .2, y, front + .003, .006, .22, .004)
      box(decal('shock'), cx + mw * .38, y - .07, front + .003, .04, .035, .002)
      for (const s of [-1, 1]) {
        const hx = cx + s * (mw / 2 - .04)
        box(grip, hx, y, front + .045, .022, .17, .018)
        for (const dy of [-.075, .075]) box(grip, hx, y + dy, front + .022, .022, .02, .045)
      }
      for (const s of [-1, 1]) for (const dy of [-.06, .06]) cylinder(mat('#b9bec2', .3, .8), cx + s * (mw / 2 + .045), y + dy, front + .006, .012, .01, 'x')
      claim(`module:${m + 1}`, start)
      label(String(m + 1), cx - mw / 2 - .22, y, front, .14)
    } else claim(`rack:${rack}/module:${m + 1}`, start)
    if (m < modules - 1) {
      box(orange, cx - mw * .3, y + pitch / 2, front + .01, .1, .03, .05)
      if (pick) cylinder(mat('#1a1c1e', .8), cx + mw * .42, y + pitch / 2, front + .01, .01, .05)
    }
  }
}

// In place, the module on the path slides out of its rack like a drawer, cover off, its cells standing in rows; an
// opened cell rises a little out of its row. In the drawer the cells keep their proportions and are scaled
// down only as far as the slot needs. The motion plays once, when the unit is opened, not on every rebuild.
/** A part that moves into place once: from `offset` away (and `turn` more about its x axis), after `delay` ms. */
type Slide = { group: Group; key: string; offset: Vector3; turn?: number; delay?: number }
const slides: Slide[] = []
let shown = new Set<string>()
let drawer: Group | null = null
let lifted: Group | null = null
function cellGrid(cells: number, width: number, depth: number, height: number) {
  const T = .072, D = .174, H = .207, gap = .006
  // Rows and columns as the pack heat map draws them; the cells shrink to fit the drawer.
  const { rows, cols } = cellArrangement(cells)
  const k = Math.min(1, width / (cols * (T + gap)), depth / (rows * (D + gap)), height / H)
  return { rows, cols, T: T * k, D: D * k, H: H * k, gap: gap * k }
}
function inset(start: number, x: number, y: number, z: number, scale: number) {
  const group = new Group()
  for (const item of site.children.slice(start)) group.add(item)
  group.scale.setScalar(scale); group.position.set(x, y, z)
  site.add(group)
  return group
}
function pullOut(cx: number, y: number, front: number, mw: number, mh: number, depth: number, block: number, rack: number, module: number, cell?: number) {
  const out = depth + .04, zc = front - depth / 2 + out, fz = zc + depth / 2, bottom = y - mh / 2
  const tray = mat('#efeee9', .5, .05, 'powder', [1, 1], .05), grip = mat('#e4e3de', .45, .05), rail = galv()
  // Telescopic rails from the rack posts out to the drawer; they stay while the drawer moves.
  const back = front - depth
  for (const s of [-1, 1]) box(rail, cx + s * (mw / 2 + .02), bottom + .025, (back + fz) / 2, .018, .03, fz - back)
  const start = count()
  box(tray, cx, bottom + .01, zc, mw, .02, depth)
  for (const s of [-1, 1]) box(tray, cx + s * (mw / 2 - .006), bottom + mh * .3, zc, .012, mh * .6, depth)
  box(tray, cx, bottom + mh * .3, zc - depth / 2 + .006, mw, mh * .6, .012)
  box(tray, cx, y, fz - .01, mw, mh, .02)
  box(mat('#efeee9', .55, .05, 'hex', [1.6, .7], .25), cx - mw * .12, y, fz + .001, mw * .42, .17, .004)
  led({ block, rack, module }, cx - mw * .37, y + .08, fz + .002, .018, .018, .004)
  for (const s of [-1, 1]) {
    const hx = cx + s * (mw / 2 - .04)
    box(grip, hx, y, fz + .045, .022, .17, .018)
    for (const dy of [-.075, .075]) box(grip, hx, y + dy, fz + .022, .022, .02, .045)
  }
  // The cover, hinged at the back edge of the tray: it swings up once the drawer is out, so the cells show from above.
  const lidAt = count(), lidD = depth - .02
  box(tray, 0, .006, lidD / 2, mw - .01, .012, lidD)
  box(mat('#d8d7d1', .6, .05), 0, -.004, lidD / 2, mw - .05, .008, lidD - .04)
  box(decal('danger'), mw * .22, .0125, lidD * .55, .1, .002, .16)
  box(decal('shock'), -mw * .22, .0125, lidD * .55, .07, .002, .06)
  const lid = inset(lidAt, cx, bottom + mh * .6 + .002, zc - depth / 2 + .01, 1)
  lid.rotation.x = -1.25
  slides.push({ group: lid, key: `l:${block}-${rack}-${module}`, offset: new Vector3(), turn: 1.25, delay: 420 })
  claim(`module:${module}`, start)
  label(String(module), cx - mw / 2 - .1, y, fz, .14)
  const cells = layout().cells, g = cellGrid(cells, mw - .04, depth - .05, mh - .03)
  const x0 = cx - (g.cols * (g.T + g.gap) - g.gap) / 2 + g.T / 2
  const z0 = zc - .01 - (g.rows * (g.D + g.gap) - g.gap) / 2 + g.D / 2
  const film = mat('#2f6aa3', .34, .04), can = mat('#c9ced2', .3, .8, 'brushed'), base = bottom + .02
  const placeOf = (c: number) => ({ x: x0 + (c % g.cols) * (g.T + g.gap), z: z0 + Math.floor(c / g.cols) * (g.D + g.gap) })
  for (let c = 0; c < cells; c++) {
    const { x, z } = placeOf(c), at = count()
    box(film, x, base + g.H * .45, z, g.T, g.H * .9, g.D)
    box(can, x, base + g.H * .95, z, g.T * .98, g.H * .1, g.D * .98)
    led({ block, rack, module, cell: c + 1 }, x, base + g.H + .001, z, g.T * .4, .002, g.D * .16)
    claim(`cell:${c + 1}`, at)
    // The opened cell rises a little out of its row, enough to stand out from its neighbours; it moves with the drawer.
    if (c + 1 === cell) {
      const rise = g.H * .35
      lifted = inset(at, 0, rise, 0, 1)
      slides.push({ group: lifted, key: `c:${block}-${rack}-${module}-${cell}`, offset: new Vector3(0, -rise, 0) })
    }
  }
  drawer = inset(start, 0, 0, 0, 1)
  slides.push({ group: drawer, key: `d:${block}-${rack}-${module}`, offset: new Vector3(0, 0, -out) })
}
function startSlides() {
  const moving = slides.filter((slide) => !shown.has(slide.key))
  shown = new Set(slides.map((slide) => slide.key))
  if (!moving.length || still) return
  const paths = moving.map(({ group, offset, turn = 0, delay = 0 }) => {
    const end = group.position.clone(), endTurn = group.rotation.x
    return { group, end, start: end.clone().add(offset.clone().applyQuaternion(group.quaternion)), endTurn, startTurn: endTurn + turn, delay }
  })
  for (const { group, start, startTurn } of paths) { group.position.copy(start); group.rotation.x = startTurn }
  const t0 = performance.now(), ms = 520, last = Math.max(...paths.map((path) => path.delay)) + ms
  const step = (time: number) => {
    for (const { group, start, end, startTurn, endTurn, delay } of paths) {
      const k = Math.min(1, Math.max(0, (time - t0 - delay) / ms)), ease = 1 - (1 - k) ** 3
      group.position.lerpVectors(start, end, ease)
      group.rotation.x = startTurn + (endTurn - startTurn) * ease
    }
    render()
    if (time - t0 < last) sliding = requestAnimationFrame(step)
  }
  cancelAnimationFrame(sliding)
  sliding = requestAnimationFrame(step)
}
let sliding = 0

// Yard: two rows of cabinets facing a service road, two converters (PCS) between each pair, all cabled along covered
// trenches to the transformers and the substation building at the end of the road.
function siteEnclosure(n: number, x: number, z: number, facing: number) {
  const start = count()
  // The block on the path opens where it stands: its doors open, each rack its own unit, the chosen one in detail.
  const open = !props.isolated && !props.path.part && props.path.block === n
  cabinetBody(x, z, L, open, n, true)
  rackRows(x, z, (i, cx, bw) => {
    if (!open) {
      bay(cx, z + W / 2, bw, false, 'site', null)
      // In x-ray a closed container shows its racks through the walls; picked, they still stand for their block.
      if (props.xray) { quiet = true; quietBlock = n; rackInterior(cx, z + W / 2, bw, false, n, i + 1); quiet = false }
      return
    }
    // With a rack opened only its door stays open, so the neighbouring doors do not stand between it and the camera.
    const at = count(), rack = i + 1, own = props.path.rack === rack
    bay(cx, z + W / 2, bw, own || !props.path.rack, own ? 'rack' : 'block', { block: n, rack })
    claim(`rack:${rack}`, at)
    label(String(rack), cx, 3.55, z + W / 2 + .3, .5)
  })
  claim(`block:${n}`, start)
  label(`B${n}`, x, 4.4, z)
  if (props.plant.hvac.kind === 'air') doorCoolers(n, x - L / 2, z)
  else roofCooler(n, x - L / 2 + .95, z)
  fireSystem(n, x, z)
  if (facing < 0) spin(start, x, z, Math.PI)
}
// Air-cooled racks: cabinet air conditioners bolted to the outside of the air-intake end, one per 10 kW of cooling.
// Each draws outdoor air through the condenser grille at the top and blows it out of the louvre below.
function doorCoolers(n: number, ex: number, z: number) {
  const start = count(), shell = powder(), dark = mat(DARK, .7, .2), units = Math.max(1, Math.min(3, Math.round(props.plant.hvac.coolingKW / 10)))
  for (let i = 0; i < units; i++) {
    const uz = z + (i - (units - 1) / 2) * .78, ux = ex - .19
    box(shell, ux, 1.85, uz, .34, 1.6, .64)
    box(trim(), ux - .01, 2.68, uz, .4, .06, .7)
    box(grille(), ux - .172, 2.25, uz, .004, .6, .52)
    box(louvre(), ux - .172, 1.4, uz, .004, .45, .52)
    box(dark, ux - .172, 1.82, uz + .16, .004, .08, .14)
    box(decal('plate'), ux - .173, 1.82, uz - .14, .002, .12, .12)
    cylinder(mat(RUBBER, .85, 0), ux, .95, uz + .2, .012, .2)
  }
  claim(`hvac:${n}`, start)
}
// Liquid-cooled racks: the chiller on the roof over the air-intake end.
function roofCooler(n: number, x: number, z: number) {
  const start = count(), shell = powder(), dark = mat(DARK, .7, .2)
  box(galv(), x, 3.3, z, 1.5, .08, 2.1)
  box(shell, x, 3.78, z, 1.4, .9, 2)
  box(louvre(), x - .705, 3.74, z, .01, .7, 1.8)
  box(grille(), x, 4.235, z, 1.3, .01, 1.9)
  for (const dz of [-.5, .5]) {
    cylinder(dark, x, 4.25, z + dz, .4, .03)
    cylinder(galv(), x, 4.27, z + dz, .1, .03)
  }
  for (const dz of [-.85, .85]) cylinder(mat('#9aa2a8', .4, .7), x + .55, 3.4, z + dz, .025, .5)
  claim(`hvac:${n}`, start)
}
// Fire system: strobe and sounder on the roof by the control end, and the deflagration vent panels.
function fireSystem(n: number, x: number, z: number) {
  const start = count(), red = mat('#c7372f', .45, .1)
  const ex = x + L / 2
  box(red, ex - .35, 3.32, z + .8, .22, .1, .22)
  cylinder(mat('#e8564b', .3, 0), ex - .35, 3.45, z + .8, .07, .16)
  for (const dx of [.4, 1.5]) {
    box(mat('#9da3a7', .5, .5), x + dx, 3.285, z + .2, .9, .03, .9)
    box(red, x + dx, 3.302, z + .2 + .42, .9, .006, .04)
  }
  claim(`fire:${n}`, start)
}
function pcsCabinet(n: number, x: number, z: number, facing: number) {
  if (isStringPcs(props.plant.pcs)) { stringFrame(n, x, z, facing); return }
  const start = count(), shell = powder(), dark = mat(DARK, .7, .2)
  box(concrete(), x, .15, z, 2.9, .3, 2.8)
  box(shell, x, 1.55, z, 2.4, 2.5, 2.3)
  box(trim(), x, 2.84, z, 2.56, .08, 2.46)
  box(mat(RUBBER, .85, 0), x, 1.55, z + 1.153, 2.3, 2.36, .006)
  for (const s of [-1, 1]) {
    box(shell, x + s * .58, 1.55, z + 1.17, 1.1, 2.3, .03)
    box(louvre(), x + s * .58, .95, z + 1.19, .8, .75, .01)
    box(grille(), x + s * .58, 2.1, z + 1.19, .62, .5, .004)
    box(dark, x + s * .1, 1.5, z + 1.2, .04, .2, .04)
    box(louvre(), x + s * 1.205, 1.9, z, .01, 1, 1.6)
    cylinder(dark, x + s * .6, 2.92, z - .2, .32, .08)
    cylinder(galv(), x + s * .6, 2.965, z - .2, .34, .012)
  }
  box(decal('shock'), x - .58, 1.55, z + 1.187, .22, .2, .002)
  claim(`pcs:${n}`, start)
  if (facing < 0) spin(start, x, z, Math.PI)
}
// String converters: small wall-mount units side by side on a galvanised frame under a sheet canopy, five to a row,
// their DC cables dropping into the combiner box along the bottom of the frame.
function stringFrame(n: number, x: number, z: number, facing: number) {
  const start = count(), shell = mat('#dfe3e5', .5, .15, 'powder', [1, 1], .05), dark = mat(DARK, .7, .2), steel = galv()
  const units = Math.min(10, stringUnits(props.plant.pcs)), rows = Math.ceil(units / 5), perRow = Math.ceil(units / rows)
  const width = 2.3, pitch = (width - .2) / perRow, zc = z + .55
  box(concrete(), x, .15, z, 2.9, .3, 2.8)
  for (const s of [-1, 1]) for (const dz of [-.22, .22]) box(steel, x + s * (width / 2 - .04), 1.45, zc + dz - .12, .07, 2.3, .07)
  for (const y of [1.15, 1.9, 2.55]) box(steel, x, y, zc - .34, width, .06, .05)
  box(steel, x, 2.7, zc - .17, width + .2, .035, .6)
  box(shell, x, .72, zc, width - .1, .62, .42)
  box(dark, x, .72, zc + .212, .005, .56, .004)
  box(decal('shock'), x - .6, .8, zc + .213, .2, .18, .002)
  const h = rows > 1 ? .5 : .74
  for (let i = 0; i < units; i++) {
    const row = Math.floor(i / perRow), k = i % perRow
    const ux = x - ((perRow - 1) / 2) * pitch + k * pitch, uy = rows > 1 ? 1.45 + row * .62 : 1.6
    box(shell, ux, uy, zc - .14, pitch - .06, h, .32)
    box(grille(), ux, uy + h / 2 - .08, zc + .022, pitch - .14, .1, .004)
    for (let f = 0; f < 4; f++) box(dark, ux - (pitch - .06) / 2 - .006, uy - h / 2 + .1 + f * (h - .2) / 3, zc - .14, .012, .03, .26)
    box(new MeshBasicMaterial({ color: '#16a34a' }), ux + pitch * .25, uy - h * .2, zc + .023, .03, .03, .004)
    cylinder(dark, ux, (uy - h / 2 + 1.03) / 2, zc - .1, .018, uy - h / 2 - 1.03)
  }
  claim(`pcs:${n}`, start)
  if (facing < 0) spin(start, x, z, Math.PI)
}
function fence(x1: number, z1: number, x2: number, z2: number) {
  const length = Math.hypot(x2 - x1, z2 - z1), h = 2.1
  const panel = new Mesh(shape('fence/' + length, () => new PlaneGeometry(length, h)), mat('#a9b0b3', .4, .65, 'fence', [Math.round(length / 1.2), 2]))
  panel.position.set((x1 + x2) / 2, h / 2 + .05, (z1 + z2) / 2); panel.rotation.y = -Math.atan2(z2 - z1, x2 - x1)
  panel.castShadow = true; site.add(panel)
  for (const y of [.15, 2.12]) box(galv(), panel.position.x, y, panel.position.z, length, .053, .053).rotation.y = panel.rotation.y
  for (let k = 0; k <= length; k += 3) cylinder(galv(), x1 + (x2 - x1) * k / length, 1.15, z1 + (z2 - z1) * k / length, .05, 2.3)
}
function road(x1: number, x2: number, z: number) {
  const length = x2 - x1
  patch((x1 + x2) / 2, z, length, 5, mat('#a6a8aa', .85, 0, 'asphalt', [Math.round(length / 4), 1], .2), .02)
  for (const s of [-1, 1]) {
    box(concrete(), (x1 + x2) / 2, .06, z + s * 2.58, length, .12, .16)
    box(mat('#e8d197', .86, 0), (x1 + x2) / 2, .026, z + s * 2.23, length, .008, .1)
  }
}
// Covered cable trench: precast concrete side walls with removable cover slabs in metre lengths, set just below the
// wall tops. The cables lie inside, out of sight, as on a real yard.
function trench(x1: number, z1: number, x2: number, z2: number, width: number) {
  const alongX = Math.abs(x2 - x1) >= Math.abs(z2 - z1), length = Math.abs(alongX ? x2 - x1 : z2 - z1) + width
  if (length - width < .02) return
  const cx = (x1 + x2) / 2, cz = (z1 + z2) / 2, slabs = Math.max(1, Math.round(length / .9))
  const cover = mat('#c6c2b8', .9, 0, 'slab', alongX ? [slabs, 1] : [1, slabs], .3), wall = mat('#b3afa6', .92, 0, 'grain', [4, 1], .25)
  if (alongX) {
    box(cover, cx, .08, cz, length, .06, width)
    for (const s of [-1, 1]) box(wall, cx, .065, cz + s * (width / 2 + .05), length + .2, .13, .1)
  } else {
    box(cover, cx, .08, cz, width, .06, length)
    for (const s of [-1, 1]) box(wall, cx + s * (width / 2 + .05), .065, cz, .1, .13, length + .2)
  }
}
const trenchAlong = (route: Vector3[], width: number) => {
  for (let k = 0; k < route.length - 1; k++) trench(route[k].x, route[k].z, route[k + 1].x, route[k + 1].z, width)
}
// Where cables leave the trench they rise into the equipment through short conduits.
function riser(x: number, z: number, across: 'x' | 'z', n = 3) {
  const duct = mat('#3d4246', .6, .2)
  for (let k = 0; k < n; k++) {
    const o = (k - (n - 1) / 2) * .11
    cylinder(duct, across === 'x' ? x + o : x, .2, across === 'z' ? z + o : z, .04, .2)
  }
}
// The cables are out of sight, so an invisible strip along each run makes it easy to pick.
function hitStrip(route: Vector3[]) {
  for (let k = 0; k < route.length - 1; k++) {
    const a = route[k], b = route[k + 1], alongX = Math.abs(b.x - a.x) >= Math.abs(b.z - a.z)
    const length = alongX ? Math.abs(b.x - a.x) : Math.abs(b.z - a.z)
    if (length < .01) continue
    const hit = box(new MeshBasicMaterial(), (a.x + b.x) / 2, .15, (a.z + b.z) / 2, alongX ? length + .3 : .3, .3, alongX ? .3 : length + .3)
    hit.visible = false
  }
}
function transformer(n: number, tx: number, tz: number) {
  box(concrete(), tx, .15, tz, 4.8, .3, 6)
  const start = count()
  if (props.plant.transformer.kind === 'dry') {
    stationKiosk(tx, tz)
    claim(`trafo:${n}`, start)
    label(`T${n}`, tx, 4.3, tz, 1.4)
    return
  }
  // Oil containment: a kerb round the plinth holds the whole oil volume if the tank leaks; gravel inside stops a
  // burning pool from spreading.
  for (const s of [-1, 1]) {
    box(concrete(), tx + s * 2.3, .45, tz, .2, .3, 6)
    box(concrete(), tx, .45, tz + s * 2.9, 4.4, .3, .2)
  }
  box(stones(4.4, 5.6), tx, .305, tz, 4.4, .01, 5.6)
  const tank = mat('#7d8c84', .5, .35, 'powder', [1, 1], .05), fin = mat('#6f7f77', .5, .35), porcelain = mat('#8b6f52', .35, .1)
  box(tank, tx, 1.75, tz, 2.2, 2.6, 2.8)
  box(tank, tx, .38, tz, 2.5, .16, 3.1)
  box(tank, tx, 3.1, tz, 2.3, .1, 2.9)
  for (const s of [-1, 1]) {
    for (let k = 0; k < 8; k++) box(fin, tx - .9 + k * .26, 1.7, tz + s * 1.75, .05, 2, .65)
    for (const y of [.8, 2.6]) cylinder(tank, tx, y, tz + s * 1.75, .06, 2.1, 'z')
  }
  cylinder(tank, tx - .7, 3.75, tz, .28, 2, 'x')
  cylinder(tank, tx - .7, 3.35, tz + .6, .04, .5)
  for (const z of [-.7, 0, .7]) {
    cylinder(porcelain, tx - .3, 3.5, tz + z, .09, .8)
    for (let d = 0; d < 4; d++) cylinder(porcelain, tx - .3, 3.25 + d * .17, tz + z, .15, .03)
  }
  for (const z of [-.6, -.2, .2, .6]) cylinder(porcelain, tx + .75, 3.3, tz + z, .06, .35)
  claim(`trafo:${n}`, start)
  label(`T${n}`, tx, 4.9, tz, 1.4)
}
// Dry-type transformer station: a precast concrete kiosk with three compartments behind doors on the road side. The
// low-voltage room takes the converter cables, the transformer stands in the middle room behind louvred double doors
// under a gas-suppression siren, and the medium-voltage room holds its ring-main unit.
const kioskWall = () => mat('#d9d4c8', .88, 0, 'grain', [3, 2], .2)
const kioskBase = () => mat('#a8a397', .9, 0, 'slab', [3, 1], .3)
const kioskDoor = () => mat('#b9bec1', .45, .6, 'brushed')
// One precast section; `grow` is how far the base and roof reach past each end, nothing where a section joins the next.
function kioskShell(x: number, z: number, depth: number, length: number, grow: [number, number] = [.15, .15]) {
  const [a, b] = grow, rz = z + (b - a) / 2
  box(kioskWall(), x, 1.85, z, depth, 2.7, length)
  box(kioskBase(), x, .45, z + (Math.min(b, .02) - Math.min(a, .02)) / 2, depth + .04, .3, length + Math.min(a, .02) + Math.min(b, .02))
  box(mat('#cfcbc0', .8, 0), x, 3.27, rz, depth + .3, .14, length + a + b)
}
function stationKiosk(tx: number, tz: number) {
  const D = 3.4, door = kioskDoor(), dark = mat(DARK, .7, .2), ef = tx + D / 2
  kioskShell(tx, tz, D, 5.4)
  for (const dz of [-1.3, 1.5]) box(kioskWall(), tx, 1.85, tz + dz, D - .1, 2.6, .12)
  // Low-voltage and medium-voltage rooms: one steel door each.
  for (const dz of [-2.05, 2.1]) {
    box(door, ef + .02, 1.45, tz + dz, .04, 2.1, .9)
    box(dark, ef + .045, 1.4, tz + dz + .32, .02, .18, .04)
    box(decal('shock'), ef + .045, 2.1, tz + dz, .002, .24, .26)
  }
  // Transformer room: louvred double doors, high outlet louvres at the back and the suppression siren over the doors.
  for (const dz of [-.5, .7]) {
    box(door, ef + .02, 1.5, tz + dz, .04, 2.3, 1.12)
    box(louvre(), ef + .045, .95, tz + dz, .004, .7, .9)
    box(louvre(), ef + .045, 2.15, tz + dz, .004, .7, .9)
  }
  box(decal('danger'), ef + .046, 1.55, tz - .5, .002, .4, .26)
  box(decal('shock'), ef + .046, 1.6, tz + .7, .002, .3, .3)
  box(louvre(), tx - D / 2 - .02, 2.7, tz + .1, .04, .5, 2.2)
  box(mat('#c7372f', .45, .1), ef + .08, 3.0, tz + .1, .14, .14, .14)
  cylinder(mat('#e8564b', .3, 0), ef + .08, 3.12, tz + .1, .05, .1)
  // Inside, seen in x-ray: the cast-resin transformer on its base, the low-voltage board and the ring-main unit.
  const resin = mat('#6f7c86', .45, .2)
  box(mat('#4a5157', .45, .55), tx, .7, tz + .1, 1.6, .2, .9)
  for (const dz of [-.55, 0, .55]) cylinder(resin, tx, 1.55, tz + .1 + dz, .26, 1.4)
  box(mat('#4a5157', .45, .55), tx, 2.35, tz + .1, .5, .2, 1.7)
  box(mat('#c9ccc8', .5, .2), tx - .9, 1.4, tz - 2.0, .5, 1.9, 1.1)
  box(mat('#c9ccc8', .5, .2), tx - .9, 1.4, tz + 2.1, .6, 1.8, .9)
}
// Substation building at the end of the road, precast concrete in three rooms with their own doors. The control
// room holds the plant controller and the fire panel and carries the antenna mast; the medium-voltage room the
// switchgear that collects the transformers and exports to the grid; the auxiliary room the small transformer for
// the plant's own loads, its low-voltage board and the UPS. The gas cylinders that protect the rooms stand in a steel
// cabinet on the end wall.
function kiosk(mx: number) {
  const D = 3.4, ef = mx + D / 2, door = kioskDoor(), dark = mat(DARK, .7, .2), steel = galv()
  box(concrete(), mx, .15, 0, D + .4, .3, 9.8)
  const room = (key: string, z0: number, z1: number, inside: (zc: number) => void, sign: string, signSize: number) => {
    const start = count(), zc = (z0 + z1) / 2
    kioskShell(mx, zc, D, z1 - z0, [z0 === -4.7 ? .15 : 0, z1 === 4.7 ? .15 : 0])
    inside(zc)
    claim(key, start)
    label(sign, mx, 4.4, zc, signSize)
  }
  room('scada:1', -4.7, -1.7, (zc) => {
    box(door, ef + .02, 1.45, zc + .6, .04, 2.1, .9)
    box(dark, ef + .045, 1.4, zc + .92, .02, .18, .04)
    // Split air conditioner: the outdoor unit on the wall beside the door.
    box(mat('#e9ebea', .5, .1), ef + .17, 1.0, zc - .6, .3, .6, .85)
    cylinder(dark, ef + .325, 1.0, zc - .65, .2, .01, 'x')
    box(grille(), ef + .33, 1.0, zc - .65, .004, .42, .42)
    cylinder(steel, mx - .9, 4.6, zc - .8, .045, 2.6)
    box(dark, mx - .9, 5.7, zc - .68, .08, .5, .05)
    cylinder(dark, mx - .9, 6.05, zc - .8, .02, .3)
    box(mat('#c9ccc8', .5, .2), mx - 1.2, 1.3, zc + .2, .6, 1.8, .6)
    box(mat('#c7372f', .45, .1), mx - 1.6, 1.6, zc - .8, .08, .5, .4)
  }, 'SCADA', 1.2)
  room('mv:1', -1.7, 1.7, (zc) => {
    for (const dz of [-.8, .8]) {
      for (const s of [-1, 1]) box(door, ef + .02, 1.5, zc + dz + s * .3, .04, 2.3, .58)
      box(louvre(), ef + .045, 2.9, zc + dz, .004, .3, 1)
    }
    box(decal('shock'), ef + .046, 1.75, zc, .002, .26, .28)
    box(louvre(), mx - D / 2 - .02, .9, zc, .04, .5, 2)
    for (let i = 0; i < 4; i++) box(mat('#c9ccc8', .5, .2), mx - .8, 1.35, zc - 1.2 + i * .8, 1.1, 2, .72)
  }, t('OG'), 1.4)
  room('aux:1', 1.7, 4.7, (zc) => {
    box(door, ef + .02, 1.45, zc - .7, .04, 2.1, .9)
    box(dark, ef + .045, 1.4, zc - .38, .02, .18, .04)
    box(louvre(), ef + .045, 1.0, zc + .55, .004, .7, 1.3)
    box(louvre(), ef + .045, 2.3, zc + .55, .004, .7, 1.3)
    box(decal('shock'), ef + .046, 1.75, zc - .7, .002, .22, .24)
    box(mat('#d9dcd8', .55, .1), mx + .4, 1.1, zc + .5, 1.1, 1.3, 1.1)
    for (const dz of [-.3, -1]) box(mat('#c9ccc8', .5, .2), mx - 1.1, 1.3, zc + dz, .7, 1.9, .6)
  }, t('Yrd. güç'), 1.2)
  // Gas cylinder cabinet on the north end wall.
  box(mat('#c7372f', .5, .2), mx + .4, 1.3, -4.95, 1.2, 1.9, .42)
  box(dark, mx + .4, 1.3, -5.165, .02, 1.7, .004)
  cylinder(mat('#c7372f', .45, .1), mx + .4, 3.0, -4.75, .04, .9)
}
// Outdoor battery cabinet of commercial-industrial sites, 1.6 × 1.35 × 2.5 m on a concrete plinth: behind the wide
// front door one string of liquid-cooled modules stacked on rails with the battery connection box over them; behind
// the narrow door the built-in converter, the controller and the AC breaker; the cooling unit on the left side wall
// and the vent panel, strobe and sounder on the roof. Generic, as such cabinets are commonly built.
const CW = 1.6, CD = 1.35, CAB_BW = 1.0
const isCabinet = () => enclosureOf(props.plant) === 'cabinet'
function cabinetUnit(n: number, x: number, z: number, mode: 'site' | 'block' | 'rack') {
  const start = count(), shell = powder(), edge = trim(), rubber = mat(RUBBER, .85, 0), dark = mat(DARK, .7, .2)
  const zf = z + CD / 2, bx = x - CW / 2 + .06 + CAB_BW / 2, ex = x + CW / 2 - .27
  const open = mode !== 'site' || (!props.isolated && !props.path.part && props.path.block === n)
  const detail = mode === 'rack' || (open && !!props.path.rack) ? 'rack' : 'block'
  box(concrete(), x, .15, z, CW + 1.1, .3, CD + .5)
  box(dark, x, .375, z, CW - .04, .15, CD - .04)
  // Shell: back, sides, roof and the post between the two doors; the doors close the front.
  box(shell, x, 1.7, z - CD / 2 + .03, CW, 2.5, .06)
  for (const s of [-1, 1]) box(shell, x + s * (CW / 2 - .03), 1.7, z, .06, 2.5, CD)
  box(edge, x, 2.98, z - .02, CW + .08, .06, CD + .1)
  box(shell, x + CW / 2 - .55, 1.7, zf - .03, .06, 2.5, .06)
  box(shell, x, .5, zf - .03, CW, .1, .06)
  box(shell, x, 2.9, zf - .03, CW, .1, .06)
  box(decal('class9'), x - CW / 2 - .002, 2.3, z + .35, .004, .34, .34)
  // Battery door: a gasket round the opening; closed it carries the warnings and the handle, open it stands aside.
  if (open) {
    for (const s of [-1, 1]) box(rubber, bx + s * (CAB_BW / 2 - .02), 1.7, zf + .004, .02, 2.3, .008)
  } else box(rubber, bx, 1.7, zf + .003, CAB_BW - .02, 2.3, .006)
  const door = count(), dw = CAB_BW - .06
  box(shell, bx, 1.7, zf + .025, dw, 2.28, .04)
  box(decal('danger'), bx - dw * .2, 1.3, zf + .046, .22, .36, .002)
  box(decal('notice'), bx + dw * .12, 1.95, zf + .046, .42, .16, .002)
  if (n) box(decal(`num:${n}`), bx - dw * .2, 2.4, zf + .046, .3, .3, .002)
  box(mat('#3a3d40', .5, .3), bx + dw / 2 - .07, 1.45, zf + .07, .04, .24, .05)
  led({ block: n, rack: 1 }, bx + dw * .2, 2.4, zf + .047, .04, .04, .004)
  if (open) spin(door, bx - CAB_BW / 2 + .03, zf + .045, detail === 'rack' && props.path.module ? -2.5 : -1.75)
  // The string of modules behind the door: in place when opened, through the walls in x-ray when closed.
  const rackStart = count()
  if (open) {
    rackInterior(bx, zf, CAB_BW, detail === 'rack', n, 1)
    if (detail === 'block') claim('rack:1', rackStart)
  } else if (props.xray) { quiet = true; quietBlock = n; rackInterior(bx, zf, CAB_BW, false, n, 1); quiet = false }
  // Battery connection box over the modules: the string's fuses, contactors and the BMS master.
  box(mat('#d5d7d6', .55, .1), bx, 2.62, zf - .4, CAB_BW - .2, .22, .5)
  box(dark, bx + .3, 2.62, zf - .14, .14, .1, .01)
  claim(`block:${n}`, start)
  label(`B${n}`, x, 3.6, z)
  // Converter door: louvres top and bottom, the display, the charge gauge and the shock sign.
  const pcs = count(), ew = .48
  box(rubber, ex, 1.7, zf + .003, ew + .02, 2.3, .006)
  box(shell, ex, 1.7, zf + .025, ew, 2.28, .04)
  box(louvre(), ex, 2.45, zf + .047, ew * .78, .5, .004)
  box(louvre(), ex, .85, zf + .047, ew * .78, .4, .004)
  box(new MeshBasicMaterial({ color: '#2b3a44' }), ex, 1.85, zf + .048, .18, .12, .004)
  box(dark, ex - .12, 1.4, zf + .047, .05, .4, .006)
  const fill = box(fillMaterial, ex - .12, 1.4, zf + .052, .03, .38, .004)
  fill.userData = { base: 1.21, height: .38 }; fills.push(fill)
  box(heatMaterial, ex + .1, 1.4, zf + .05, .05, .05, .01)
  box(decal('shock'), ex + .08, 1.15, zf + .046, .16, .14, .002)
  box(mat('#3a3d40', .5, .3), ex - ew / 2 + .06, 1.55, zf + .07, .03, .2, .04)
  // Inside, seen in x-ray: the converter with its fans on top, the controller and the breaker below.
  box(mat('#4a5157', .45, .4), ex, 2.3, z + .05, ew - .06, .8, CD - .3)
  for (const dz of [-.25, .25]) cylinder(dark, ex, 2.72, z + .05 + dz, .12, .03)
  box(mat('#c9ccc8', .5, .2), ex, 1.45, z + .2, ew - .1, .5, .5)
  box(mat('#c9ccc8', .5, .2), ex, .85, z + .2, ew - .1, .4, .4)
  claim(`pcs:${n}`, pcs)
  // Cooling unit on the left side wall: condenser grille, fan and the coolant pipes into the cabinet.
  const hvac = count(), hx = x - CW / 2 - .2
  box(shell, hx, 1.45, z, .4, 1.5, 1.0)
  box(edge, hx, 2.22, z, .44, .05, 1.04)
  box(grille(), hx - .202, 1.75, z, .004, .7, .8)
  cylinder(dark, hx - .203, 1.75, z, .28, .01, 'x')
  box(louvre(), hx - .202, 1.0, z, .004, .4, .8)
  box(decal('plate'), hx - .203, .72, z - .32, .002, .12, .12)
  for (const dz of [-.3, .3]) cylinder(mat('#9aa2a8', .4, .7), hx + .1, .6, z + dz, .025, .3)
  claim(`hvac:${n}`, hvac)
  // Fire: the vent panel over the battery side, strobe and sounder by the converter side, aerosol unit in x-ray.
  const fire = count(), red = mat('#c7372f', .45, .1)
  box(mat('#9da3a7', .5, .5), bx, 3.02, z, .7, .03, .7)
  box(red, bx, 3.04, z + .33, .7, .006, .04)
  box(red, ex, 3.06, z + .4, .16, .08, .16)
  cylinder(mat('#e8564b', .3, 0), ex, 3.15, z + .4, .055, .12)
  cylinder(red, bx - .3, 2.62, zf - .4, .07, .2, 'x')
  claim(`fire:${n}`, fire)
  box(statusMaterial, x - CW / 2 + .15, 3.08, zf - .15, .12, .14, .12)
}
// The cabinets of a commercial-industrial site in a row before the factory wall. Each is cabled to the low-voltage
// side of the factory's compact transformer station in the yard corner: one small prefabricated kiosk with the
// medium-voltage switch, the transformer and the low-voltage board behind their own doors. The site controller's
// gateway and the auxiliary board stand on a galvanised frame in the yard; the factory hall stands behind.
function compactStation(x: number, z: number) {
  const door = kioskDoor(), dark = mat(DARK, .7, .2), Lx = 2.6, Dz = 2.0, zf = z + Dz / 2
  box(concrete(), x, .15, z, Lx + .4, .3, Dz + .4)
  const mv = count()
  box(kioskWall(), x - Lx / 3, 1.45, z, Lx / 3, 2.3, Dz)
  box(door, x - Lx / 3, 1.3, zf + .02, .7, 1.9, .04)
  box(dark, x - Lx / 3 + .25, 1.3, zf + .045, .03, .16, .03)
  box(decal('shock'), x - Lx / 3, 1.95, zf + .045, .22, .24, .002)
  box(mat('#c9ccc8', .5, .2), x - Lx / 3, 1.2, z - .2, .6, 1.6, .9)
  claim('mv:1', mv)
  const trafo = count()
  box(kioskWall(), x + Lx / 6, 1.45, z, Lx * 2 / 3, 2.3, Dz)
  for (const dx of [0, .85]) {
    box(door, x + dx, 1.3, zf + .02, .78, 1.9, .04)
    box(louvre(), x + dx, 1.75, zf + .045, .6, .6, .004)
  }
  box(decal('danger'), x, .85, zf + .046, .2, .3, .002)
  box(mat('#4a5157', .45, .55), x, .55, z - .1, 1.0, .12, .6)
  for (const dx of [-.3, 0, .3]) cylinder(mat('#6f7c86', .45, .2), x + dx, 1.25, z - .1, .14, 1.1)
  box(mat('#c9ccc8', .5, .2), x + .85, 1.2, z - .2, .6, 1.6, .9)
  claim('trafo:1', trafo)
  box(mat('#cfcbc0', .8, 0), x, 2.66, z, Lx + .2, .12, Dz + .2)
  label('T1', x, 3.4, z, 1)
}
// A factory hall seen from its yard: concrete plinth, profiled sheet walls, a band of windows, two roll-up loading
// doors and a parapet round the flat roof.
function factoryHall(x: number, z: number, length: number) {
  const depth = 14, height = 7.5, zf = z + depth / 2
  const sheet = mat('#d3d7da', .65, .25, 'ribs', [Math.max(4, Math.round(length / 1.5)), 3], .45)
  box(mat('#a9a69e', .9, 0, 'slab', [Math.round(length / 3), 1], .3), x, .55, z, length + .1, 1.1, depth + .1)
  box(sheet, x, 1.1 + (height - 1.1) / 2, z, length, height - 1.1, depth)
  box(mat('#bfc4c7', .55, .3), x, height + .35, z, length + .2, .7, depth + .2)
  box(mat('#9aa2a8', .6, .3), x, height + .02, z, length - .6, .06, depth - .6)
  const glass = mat('#3b4d5c', .15, .6), frame = mat('#8b949a', .4, .5)
  for (let wx = x - length / 2 + 2; wx < x + length / 2 - 1.5; wx += 2.2) {
    box(frame, wx, 5.2, zf + .02, 1.9, 1.1, .05)
    box(glass, wx, 5.2, zf + .05, 1.75, .95, .02)
  }
  for (const dx of [-length / 4, length / 8]) {
    box(mat('#5d666d', .5, .4), x + dx, 2.1, zf + .02, 4.4, 4.2, .06)
    box(mat('#b8bec2', .45, .5, 'louver', [1, 6], .6), x + dx, 2.1, zf + .06, 4, 3.9, .02)
    box(mat('#e0b23a', .5, .1), x + dx, .1, zf + .9, 4.4, .02, 1.6)
  }
  box(decal('notice'), x - length / 4 - 2.9, 2.6, zf + .04, .6, .25, .002)
}
function wallBoxes(x: number, zw: number) {
  const shell = powder(), dark = mat(DARK, .7, .2), steel = galv()
  // The galvanised frame: two posts in the gravel, a rail for the boxes and a small sheet canopy over them.
  box(concrete(), x + .4, .1, zw, 1.9, .2, .5)
  for (const dx of [-.4, 1.2]) box(steel, x + dx, 1.25, zw, .06, 2.3, .06)
  for (const y of [1.2, 2.0]) box(steel, x + .4, y, zw, 1.7, .05, .04)
  box(steel, x + .4, 2.42, zw + .15, 1.9, .03, .55)
  zw -= .12
  const scada = count()
  box(shell, x, 1.7, zw + .12, .45, .55, .22)
  box(new MeshBasicMaterial({ color: '#2b3a44' }), x, 1.75, zw + .232, .2, .12, .004)
  cylinder(dark, x + .17, 2.15, zw + .12, .015, .35)
  claim('scada:1', scada)
  const aux = count()
  box(shell, x + .75, 1.5, zw + .14, .6, .9, .26)
  box(decal('shock'), x + .75, 1.75, zw + .272, .14, .14, .002)
  box(dark, x + .95, 1.45, zw + .275, .03, .14, .02)
  claim('aux:1', aux)
}
function buildCabinetSite() {
  const pitch = CW + 1.6, n = props.blocks, rowLen = (n - 1) * pitch
  const x0 = -rowLen / 2, sx = rowLen / 2 + 3.8, sz = -1.6
  const xmin = x0 - 3.2, xmax = sx + 2.2, zmin = -3.2, zmax = 2.8
  span = Math.max(10, xmax - xmin); focus.set((xmin + xmax) / 2, 1, -1)
  ground(span * 8, grass(span * 8))
  patch((xmin + xmax) / 2, (zmin + zmax) / 2, xmax - xmin, zmax - zmin, stones(xmax - xmin, zmax - zmin), .012)
  // The factory hall behind the yard, its loading doors on an apron of its own, and the yard fenced all round.
  factoryHall((xmin + xmax) / 2 + 2, zmin - 11, Math.max(26, xmax - xmin + 14))
  patch((xmin + xmax) / 2 + 2, zmin - 2.6, Math.max(26, xmax - xmin + 14), 4.6, mat('#9b9a95', .95, 0, 'asphalt', [8, 2], .2), .008)
  road(xmin - 4, xmax + 4, zmax + 1.8)
  fence(xmin, zmax, xmax, zmax); fence(xmin, zmin, xmax, zmin); fence(xmin, zmin, xmin, zmax); fence(xmax, zmin, xmax, zmax)
  compactStation(sx, sz)
  wallBoxes(x0 - 2.4, zmin + .6)
  const v = (px: number, pz: number) => new Vector3(px, .1, pz)
  const pcsMW = props.plant.pcs.ratedKVA / 1000, trafoMW = props.plant.transformer.ratedKVA / 1000
  const blockMW = () => (props.power === null || !props.blocks ? 0 : props.power / props.blocks)
  const zt = -CD / 2 - .9
  for (let b = 1; b <= n; b++) {
    const cx = x0 + (b - 1) * pitch
    cabinetUnit(b, cx, 0, 'site')
    // Low-voltage AC from the cabinet's converter side, behind the row, to the station's low-voltage board.
    const start = count(), px = cx + CW / 2 - .27
    const lv = [v(px, -CD / 2 + .1), v(px, zt), v(sx - 1.4, zt)]
    trenchAlong(lv, .3)
    riser(px, -CD / 2 - .05, 'x', 2)
    hitStrip(lv)
    claim(`line:${b}`, start)
    runs.push({ points: lv, voltage: 'lv', share: blockMW, rating: pcsMW })
  }
  // Medium voltage leaves the station under the fence towards the factory's grid connection.
  const grid = [v(sx + 1.45, sz), v(xmax + 6, sz)]
  trenchAlong(grid, .4)
  runs.push({ points: grid, voltage: 'mv', share: () => props.power ?? 0, rating: trafoMW })
  buildArrows()
}

// Utility-scale yard, used once a plant has more blocks than the small yard lays out well: the blocks stand in rows of
// power units, each unit the blocks of one MV skid either side of it (the skid carries their converters, the step-up
// transformer and its ring-main unit). Service roads run along the rows, the 34.5 kV collector cables in a trench
// behind each row to the switchgear building, and beyond it the high-voltage yard steps up to the transmission grid.
// Only the block on the path is built in detail; the rest are plain containers so that eighty of them stay light.
const UTILITY_FROM = 17
const isUtility = () => props.blocks >= UTILITY_FROM
function plainEnclosure(n: number, x: number, z: number) {
  const start = count(), shell = powder(), edge = trim(), seam = mat('#d6d5cf', .6, .05)
  box(concrete(), x, .15, z, L + .5, .3, W - .4)
  box(shell, x, 1.75, z, L, 2.9, W)
  box(edge, x, 3.235, z, L + .04, .07, W + .04)
  for (const s of [-1, 1]) box(seam, x, 1.75, z + s * (W / 2 + .004), L - .5, 2.5, .006)
  box(louvre(), x - L / 2 - .012, 2.35, z, .02, 1.3, 1.9)
  box(decal('class9'), x + L / 2 + .015, 1.6, z + .72, .004, .5, .5)
  box(statusMaterial, x + L / 2 - .35, 3.36, z - .8, .16, .2, .16)
  claim(`block:${n}`, start)
  label(`B${n}`, x, 4.4, z)
  const hvac = count(), hx = x - L / 2 + .95
  box(galv(), hx, 3.3, z, 1.5, .08, 2.1)
  box(shell, hx, 3.78, z, 1.4, .9, 2)
  for (const dz of [-.5, .5]) cylinder(mat(DARK, .7, .2), hx, 4.25, z + dz, .4, .03)
  claim(`hvac:${n}`, hvac)
  const fire = count()
  box(mat('#c7372f', .45, .1), x + L / 2 - .35, 3.32, z + .8, .22, .1, .22)
  box(mat('#9da3a7', .5, .5), x + .9, 3.285, z, .9, .03, .9)
  claim(`fire:${n}`, fire)
}
// MV skid: a steel platform with the converters of its blocks side by side at the front, the oil transformer behind
// them and the ring-main unit at its end.
function mvSkid(t: number, blocks: number[], x: number, z: number) {
  const steel = galv(), shell = powder(), dark = mat(DARK, .7, .2), tank = mat('#7d8c84', .5, .35, 'powder', [1, 1], .05)
  box(concrete(), x, .15, z, 3.4, .3, 5.4)
  box(steel, x, .38, z, 3.2, .16, 5.2)
  const width = 3 / Math.max(1, blocks.length)
  blocks.forEach((n, i) => {
    const start = count(), px = x - 1.5 + width * (i + .5)
    box(shell, px, 1.6, z + 1.5, width - .08, 2.3, 1.9)
    box(louvre(), px, 1.2, z + 2.46, (width - .08) * .7, .7, .01)
    box(grille(), px, 2.2, z + 2.46, (width - .08) * .6, .4, .004)
    cylinder(dark, px, 2.79, z + 1.3, .3, .06)
    claim(`pcs:${n}`, start)
  })
  const trafo = count()
  box(tank, x, 1.4, z - 1.2, 2.0, 1.9, 1.7)
  for (let k = 0; k < 6; k++) box(mat('#6f7f77', .5, .35), x - .75 + k * .3, 1.35, z - 2.2, .05, 1.5, .3)
  for (const dx of [-.5, 0, .5]) cylinder(mat('#8b6f52', .35, .1), x + dx, 2.55, z - 1.2, .06, .4)
  box(mat('#c9ccc8', .5, .2), x + 1.25, 1.3, z - 1.2, .5, 1.6, 1.4)
  box(decal('shock'), x + 1.25, 1.5, z - .49, .2, .2, .002)
  claim(`trafo:${t}`, trafo)
  label(`T${t}`, x, 3.8, z, 1.2)
}
// A straight bar or conductor between two points, and a conductor strung between two points with its sag.
const UP = new Vector3(0, 1, 0)
function strut(material: MeshStandardMaterial, a: Vector3, b: Vector3, r: number) {
  const along = b.clone().sub(a), length = along.length()
  const mesh = new Mesh(shape(`w/${r.toFixed(3)}/${length.toFixed(2)}`, () => new CylinderGeometry(r, r, length, 8)), material)
  mesh.position.copy(a).add(b).multiplyScalar(.5)
  mesh.quaternion.setFromUnitVectors(UP, along.normalize())
  mesh.castShadow = true
  site.add(mesh)
}
function strung(material: MeshStandardMaterial, a: Vector3, b: Vector3, sag: number, r = .025) {
  const steps = 10, at = (k: number) => a.clone().lerp(b, k / steps).setY(a.y + (b.y - a.y) * k / steps - sag * 4 * (k / steps) * (1 - k / steps))
  for (let k = 0; k < steps; k++) strut(material, at(k), at(k + 1), r)
}
// Lattice tower of a double-circuit overhead line: four legs drawn in to the top, braced at each panel, three crossarms
// a side with an insulator string hanging from each tip, and the earth wire peak. Returns where the conductors hang.
function latticeTower(x: number, z: number, height = 30) {
  const steel = mat('#9aa1a5', .45, .7), glass = mat('#6f8a99', .3, .2)
  const half = (y: number) => 3 - 2.2 * (y / height)
  const corner = (y: number, sx: number, sz: number) => new Vector3(x + sx * half(y), y, z + sz * half(y))
  const levels = [0, 6, 11, 15.5, 19, 22.5, 26, height]
  for (const [sx, sz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) strut(steel, corner(0, sx, sz), corner(height, sx, sz), .1)
  for (let i = 1; i < levels.length; i++) {
    const y0 = levels[i - 1], y1 = levels[i]
    for (const [a, b] of [[[-1, -1], [1, -1]], [[1, -1], [1, 1]], [[1, 1], [-1, 1]], [[-1, 1], [-1, -1]]] as const) {
      strut(steel, corner(y1, a[0], a[1]), corner(y1, b[0], b[1]), .05)
      strut(steel, corner(y0, a[0], a[1]), corner(y1, b[0], b[1]), .035)
      strut(steel, corner(y0, b[0], b[1]), corner(y1, a[0], a[1]), .035)
    }
  }
  const points: Vector3[][] = [[], []]
  ;[-1, 1].forEach((side, c) => {
    for (const y of [19, 22.5, 26]) {
      const reach = y === 22.5 ? 5.5 : 4.5, tip = new Vector3(x, y, z + side * reach)
      for (const sx of [-1, 1]) strut(steel, corner(y, sx, side), tip, .06)
      strut(steel, corner(y - 1.5, 0, side).setX(x), tip, .05)
      strut(glass, tip, tip.clone().setY(y - 2.2), .09)
      points[c].push(tip.clone().setY(y - 2.2))
    }
  })
  const peak = new Vector3(x, height + 3, z)
  for (const [sx, sz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) strut(steel, corner(height, sx, sz), peak, .06)
  return { points, peak }
}
// High-voltage yard: the main step-up transformers (34.5 to 154 kV) over their oil pits behind a fire wall, then for
// each a breaker and a disconnector on steel supports, cabled up to the gantry and strung across to the line portal.
// From the portal the double-circuit overhead line leaves the site, one circuit per transformer, over lattice towers.
function hvYard(x: number, z0: number) {
  const steel = galv(), tank = mat('#7d8c84', .5, .35, 'powder', [1, 1], .05), fin = mat('#6f7f77', .5, .35), porcelain = mat('#8b6f52', .35, .1)
  const wire = mat('#4f565b', .45, .7), glass = mat('#6f8a99', .3, .2)
  const PHASES = [-1.2, 0, 1.2], gantryX = x - 16, portalX = x - 22, hang = 8.8
  const p = (px: number, y: number, pz: number) => new Vector3(px, y, pz)
  const ends: Vector3[][] = []
  for (const s of [-1, 1]) {
    const tz = z0 + s * 6
    box(concrete(), x, .15, tz, 9, .3, 9)
    for (const k of [-1, 1]) { box(concrete(), x + k * 4.4, .45, tz, .2, .3, 9); box(concrete(), x, .45, tz + k * 4.4, 8.6, .3, .2) }
    box(stones(8.6, 8.6), x, .305, tz, 8.6, .01, 8.6)
    box(tank, x, 2.6, tz, 4.2, 4.4, 3.2)
    box(tank, x, 4.95, tz, 4.4, .3, 3.4)
    for (const k of [-1, 1]) for (let f = 0; f < 10; f++) box(fin, x - 1.8 + f * .4, 2.5, tz + k * 2.2, .06, 3.4, 1.1)
    cylinder(tank, x + 1.4, 5.8, tz, .45, 3, 'z')
    const circuit: Vector3[] = []
    for (const dz of PHASES) {
      const z = tz + dz
      // High-voltage bushing on the tank.
      cylinder(porcelain, x - .9, 6.2, z, .12, 2.2)
      for (let d = 0; d < 6; d++) cylinder(porcelain, x - .9, 5.4 + d * .3, z, .2, .04)
      // Breaker: a support column with the interrupter on top; disconnector: a column with its blade insulator.
      box(steel, x - 9, 1.5, z, .25, 3, .25)
      cylinder(porcelain, x - 9, 3.8, z, .16, 1.6)
      for (let d = 0; d < 5; d++) cylinder(porcelain, x - 9, 3.2 + d * .3, z, .24, .04)
      box(steel, x - 12.5, 1.9, z, .2, 3.8, .2)
      cylinder(porcelain, x - 12.5, 4.4, z, .1, 1.2)
      box(mat('#9aa2a8', .4, .7), x - 12.1, 5.05, z, .9, .06, .06)
      // Cabled bushing to breaker to disconnector, up to the gantry, across to the portal.
      strung(wire, p(x - .9, 7.3, z), p(x - 9, 4.6, z), .4, .03)
      strut(wire, p(x - 9, 4.6, z), p(x - 12.5, 5.05, z), .03)
      strung(wire, p(x - 12.5, 5.05, z), p(gantryX, hang, z), .3, .03)
      strung(wire, p(gantryX, hang, z), p(portalX, hang, z), .25)
      for (const gx of [gantryX, portalX]) strut(glass, p(gx, 9.55, z), p(gx, hang, z), .08)
      circuit.push(p(portalX, hang, z))
    }
    ends.push(circuit)
  }
  box(concrete(), x, 2.8, z0, 9.4, 5.6, .35)
  for (const gx of [gantryX, portalX]) {
    for (const dz of [-11, 11]) box(steel, gx, 5, z0 + dz, .35, 10, .35)
    box(steel, gx, 9.8, z0, .4, .5, 22.4)
  }
  // The line: one tower outside the fence, the next one further out, the conductors sagging between them.
  const near = latticeTower(portalX - 38, z0), far = latticeTower(portalX - 128, z0)
  ends.forEach((circuit, c) => {
    circuit.forEach((from, k) => {
      // The top phase of the portal side goes to the top arm: the order is kept so the conductors do not cross.
      const arm = near.points[c][c === 0 ? k : 2 - k], next = far.points[c][c === 0 ? k : 2 - k]
      strung(wire, from, arm, 1.2)
      strung(wire, arm, next, 3.5)
      strung(wire, next, next.clone().setX(next.x - 60), 2.5)
    })
  })
  strung(wire, near.peak, far.peak, 2.5, .018)
  strung(wire, far.peak, far.peak.clone().setX(far.peak.x - 60), 1.8, .018)
}
// Where a medium-voltage plant meets the grid: its export cable rises out of the ground up a riser pole, through cable
// terminations and surge arresters, onto a 34.5 kV overhead distribution line that runs past the site on wooden-look
// concrete poles. The line is drawn a little way each side; beyond, it carries on to the utility's substation.
function mvRiserLine(x: number, z0: number) {
  const pole = mat('#9a948a', .85, 0, 'grain', [1, 4], .2), steel = galv(), wire = mat('#4f565b', .45, .7), glass = mat('#6f8a99', .3, .2)
  const porcelain = mat('#8b6f52', .35, .1), dark = mat(DARK, .7, .2), p = (px: number, y: number, pz: number) => new Vector3(px, y, pz)
  const PHASES = [-1.1, 0, 1.1], poles = [z0 - 55, z0, z0 + 55], top = 11.6
  for (const z of poles) {
    cylinder(pole, x, 6, z, .17, 12)
    box(steel, x, 11.2, z, .12, .12, 2.8)
    for (const dz of PHASES) { cylinder(glass, x, 11.42, z + dz, .07, .32); for (let d = 0; d < 3; d++) cylinder(glass, x, 11.32 + d * .1, z + dz, .11, .025) }
  }
  // The riser on the middle pole: the cable up a guard pipe, three terminations on a bracket, arresters beside them.
  cylinder(dark, x + .22, 4.2, z0, .08, 8.2)
  box(steel, x + .35, 8.6, z0, .1, .1, 2.4)
  for (const dz of PHASES) {
    cylinder(porcelain, x + .35, 9.0, z0 + dz, .07, .7)
    for (let d = 0; d < 4; d++) cylinder(porcelain, x + .35, 8.75 + d * .16, z0 + dz, .11, .025)
    cylinder(mat('#5d6266', .5, .2), x + .55, 8.95, z0 + dz * .9, .05, .5)
    strut(wire, p(x + .35, 9.38, z0 + dz), p(x, top, z0 + dz), .02)
  }
  // Conductors from pole to pole, and on out of sight both ways.
  for (const dz of PHASES) {
    for (let k = 0; k < poles.length - 1; k++) strung(wire, p(x, top, poles[k] + dz), p(x, top, poles[k + 1] + dz), .9, .018)
    strung(wire, p(x, top, poles[0] + dz), p(x, top, poles[0] - 55 + dz), .9, .018)
    strung(wire, p(x, top, poles[2] + dz), p(x, top, poles[2] + 55 + dz), .9, .018)
  }
}
function buildUtilitySite() {
  const T = transformersOf(props.plant), per = Math.max(1, props.plant.blocksPerTransformer)
  const groups = Array.from({ length: T }, (_, t) => Array.from({ length: per }, (_, k) => t * per + k + 1).filter((n) => n <= props.blocks))
  const side = Math.ceil(per / 2), unitLen = side * 2 * (L + 1.2) + 3.4, pitch = unitLen + 3
  const perRow = Math.max(2, Math.ceil(Math.sqrt(T * 1.6))), rows = Math.ceil(T / perRow), rowGap = 13
  const rowLen = perRow * pitch, x0 = -rowLen / 2 + pitch / 2, zOf = (r: number) => (r - (rows - 1) / 2) * rowGap
  const left = -rowLen / 2, kx = left - 8, hx = kx - 18
  const xmin = hx - 28, xmax = rowLen / 2 + 4, zmin = zOf(0) - 10, zmax = Math.max(zOf(rows - 1) + 6, 16)
  span = xmax - xmin; focus.set((xmin + xmax) / 2 + 10, 1, (zmin + zmax) / 2)
  ground(span * 6, grass(span * 6))
  patch((xmin + xmax) / 2, (zmin + zmax) / 2, xmax - xmin, zmax - zmin, stones(xmax - xmin, zmax - zmin), .012)
  fence(xmin, zmin, xmax, zmin); fence(xmin, zmax, xmax, zmax); fence(xmin, zmin, xmin, zmax); fence(xmax, zmin, xmax, zmax)
  fence(kx - 5, zmin, kx - 5, zmax)
  patch(left - 3, (zmin + zmax) / 2, 5, zmax - zmin - 1, mat('#a6a8aa', .85, 0, 'asphalt', [1, Math.round((zmax - zmin) / 4)], .2), .02)
  for (let r = 0; r < rows; r++) road(left - .5, xmax - 2, zOf(r) - 6.5)
  kiosk(kx)
  hvYard(hx, 0)
  const v = (x: number, z: number) => new Vector3(x, .1, z)
  const pcsMW = props.plant.pcs.ratedKVA / 1000, trafoMW = props.plant.transformer.ratedKVA / 1000
  const blockMW = () => (props.power === null || !props.blocks ? 0 : props.power / props.blocks)
  groups.forEach((blocks, t) => {
    const r = Math.floor(t / perRow), u = t % perRow, ux = x0 + u * pitch, z = zOf(r)
    blocks.forEach((n, k) => {
      const s = k < side ? -1 : 1, j = k < side ? side - 1 - k : k - side
      const bx = ux + s * (1.7 + .6 + L / 2 + j * (L + 1.2))
      if (!props.isolated && !props.path.part && props.path.block === n) siteEnclosure(n, bx, z, 1)
      else plainEnclosure(n, bx, z)
      // DC from the container's end into the skid, a short trench at the back; picked as the block's line.
      const start = count(), ex = bx - s * L / 2, route = [v(ex, z - .6), v(ux + s * 1.2, z - .6)]
      trenchAlong(route, .3); hitStrip(route)
      claim(`line:${n}`, start)
      runs.push({ points: route.slice().reverse(), voltage: 'dc', share: blockMW, rating: pcsMW })
    })
    mvSkid(t + 1, blocks, ux, z + .3)
    const zt = z + 3.4, fed = blocks.length
    trench(ux, z - 2.2, ux, zt, .4)
    runs.push({ points: [v(ux, z - 2.2), v(ux, zt), v(left - 1, zt), v(left - 1, 0), v(kx + 1.95, 0)], voltage: 'mv', share: () => blockMW() * fed, rating: trafoMW })
  })
  // Collector trench behind each row and along the spine road to the switchgear building.
  for (let r = 0; r < rows; r++) trench(left - 1, zOf(r) + 3.4, x0 + (Math.min(perRow, T - r * perRow) - 1) * pitch, zOf(r) + 3.4, .6)
  trench(left - 1, Math.min(0, zOf(0) + 3.4), left - 1, Math.max(0, zOf(rows - 1) + 3.4), .8)
  trench(kx + 1.95, 0, left - 1, 0, .8); riser(kx + 1.95, 0, 'z')
  // From the switchgear to the main transformers, and the line out of the gantry.
  const feed = [v(kx - 1.95, 0), v(hx + 4.6, 0)]
  trenchAlong(feed, .6)
  runs.push({ points: feed, voltage: 'mv', share: () => props.power ?? 0, rating: trafoMW * T })
  buildArrows()
}
function buildSite() {
  if (isCabinet()) { buildCabinetSite(); return }
  if (isUtility()) { buildUtilitySite(); return }
  const T = transformersOf(props.plant)
  const { xmin, xmax, zmax, xc, kx, cols, spots, lines } = compactYard(props.blocks, T)
  span = xmax - xmin; focus.set((xmin + xmax) / 2, 1, 0)
  ground(span * 6, grass(span * 6))
  patch((xmin + xmax) / 2, 0, xmax - xmin, zmax * 2, stones(xmax - xmin, zmax * 2), .012)
  road(xc + 1.5, xmax - 2, 0)
  fence(xmin, -zmax, xmax, -zmax); fence(xmin, zmax, xmax, zmax); fence(xmin, -zmax, xmin, zmax); fence(xmax, -zmax, xmax, zmax)
  // Each step-up transformer serves its share of the blocks; the switchgear in the substation building collects them.
  // An oil transformer stands in the open over its oil pit, a dry one in a concrete kiosk of its own.
  spots.forEach((spot, i) => { transformer(i + 1, spot.x, spot.z) })
  kiosk(kx)
  // Oil transformers side by side get a fire wall between them, taller and wider than the tanks.
  if (props.plant.transformer.kind === 'oil') spots.forEach((spot, i) => {
    const next = spots[i + 1]
    if (next && next.x === spot.x) box(concrete(), spot.x, 2.45, (spot.z + next.z) / 2, 5.2, 4.9, .3)
  })
  for (const { n, cx, px, zr, f } of lines) {
    siteEnclosure(n, cx, zr, f)
    pcsCabinet(n, px, zr, f)
  }
  // Cables, all in covered trenches: DC from each container to its converter, LV from the converters along each row's
  // apron and up the road side to the transformers, MV from the transformers to the kiosk and out to the grid.
  const all = lines.length
  const ends: number[] = spots.map((spot) => spot.z)
  for (const f of [1, -1]) {
    const row = lines.filter((line) => line.f === f)
    if (!row.length) continue
    const zt = row[0].zr + f * 2.4
    ends.push(zt)
    trench(xc - .25, zt, Math.max(...row.map((line) => line.px)) + .25, zt, row.length * .14 + .25)
  }
  trench(xc, Math.min(...ends), xc, Math.max(...ends), all * .12 + .25)
  for (const spot of spots) { trench(spot.x + 2.4, spot.z, xc, spot.z, .5); riser(spot.x + 2.45, spot.z, 'z') }
  const v = (x: number, z: number) => new Vector3(x, .1, z)
  const pcsMW = props.plant.pcs.ratedKVA / 1000, trafoMW = props.plant.transformer.ratedKVA / 1000
  const blockMW = () => (props.power === null || !props.blocks ? 0 : props.power / props.blocks)
  lines.forEach(({ n, px, zr, f, ex }) => {
    const zt = zr + f * 2.4, front = zr + f * 1.4
    const spot = spots[transformerOfBlock(props.plant, n) - 1] ?? spots[0]
    const start = count()
    // DC: from the container's DC end along a short branch to the converter's DC side.
    const side = ex < px ? -1 : 1, zd = zr + f * 1.85, dx = px + side * .7
    const dc = [v(ex, zr + f * (W / 2 + .08)), v(ex, zd), v(dx, zd), v(dx, front)]
    trenchAlong(dc, .3)
    riser(ex, zr + f * (W / 2 + .12), 'x', 2); riser(dx, front + f * .05, 'x', 2)
    // LV AC: from the converter into the row trench and on to its step-up transformer.
    const lv = [v(px, front), v(px, zt), v(xc, zt), v(xc, spot.z), v(spot.x + 2.4, spot.z)]
    trench(px, front, px, zt, .3)
    riser(px + side * -.15, front + f * .05, 'x')
    hitStrip(dc); hitStrip(lv)
    claim(`line:${n}`, start)
    runs.push({ points: dc, voltage: 'dc', share: blockMW, rating: pcsMW }, { points: lv, voltage: 'lv', share: blockMW, rating: pcsMW })
  })
  // MV: each transformer to the kiosk, through the gaps between transformer plinths when there is more than one column.
  spots.forEach((spot, t) => {
    const zk = Math.max(-1.6, Math.min(1.6, spot.z * .25))
    const fed = Array.from({ length: props.blocks }, (_, b) => transformerOfBlock(props.plant, b + 1)).filter((n) => n === t + 1).length
    const mv = cols > 1
      ? [v(spot.x - 2.45, spot.z), v(spot.x - 3, spot.z), v(spot.x - 3, spot.z + 3.5), v(kx + 2.3, spot.z + 3.5), v(kx + 2.3, zk), v(kx + 1.95, zk)]
      : [v(spot.x - 2.45, spot.z), v(kx + 2.3, spot.z), v(kx + 2.3, zk), v(kx + 1.95, zk)]
    trenchAlong(mv, .4)
    riser(spot.x - 2.5, spot.z, 'z'); riser(kx + 1.95, zk, 'z')
    const share = () => blockMW() * fed
    runs.push({ points: mv, voltage: 'mv', share, rating: trafoMW })
  })
  // The export cable leaves the kiosk westwards, under the fence, towards the point of connection.
  const grid = [v(kx - 1.95, 0), v(xmin - 8, 0)]
  trenchAlong(grid, .45)
  riser(kx - 1.95, 0, 'z')
  mvRiserLine(xmin - 8.3, 0)
  runs.push({ points: grid, voltage: 'mv', share: () => props.power ?? 0, rating: trafoMW * T })
  buildArrows()
}

// Cuts the runs into straight pieces so that runs sharing a trench share one row of arrows.
function cutRuns(list: Run[]) {
  type Item = { lo: number; hi: number; forward: boolean; run: Run }
  const lines = new Map<string, { alongX: boolean; at: number; voltage: Voltage; items: Item[] }>()
  for (const run of list) for (let k = 0; k < run.points.length - 1; k++) {
    const a = run.points[k], b = run.points[k + 1], alongX = Math.abs(b.x - a.x) >= Math.abs(b.z - a.z)
    const p = alongX ? a.x : a.z, q = alongX ? b.x : b.z
    if (Math.abs(q - p) < .05) continue
    const at = Math.round((alongX ? a.z : a.x) * 100) / 100, key = `${run.voltage}/${alongX}/${at}`
    if (!lines.has(key)) lines.set(key, { alongX, at, voltage: run.voltage, items: [] })
    lines.get(key)!.items.push({ lo: Math.min(p, q), hi: Math.max(p, q), forward: q > p, run })
  }
  const out: Piece[] = []
  for (const { alongX, at, voltage, items } of lines.values()) {
    const cuts = [...new Set(items.flatMap((item) => [item.lo, item.hi]).map((value) => Math.round(value * 100) / 100))].sort((a, b) => a - b)
    for (let k = 0; k < cuts.length - 1; k++) {
      const u = cuts[k], w = cuts[k + 1], over = items.filter((item) => item.lo <= u + .01 && item.hi >= w - .01)
      if (!over.length || w - u < .05) continue
      const [p, q] = over[0].forward ? [u, w] : [w, u]
      out.push({
        from: alongX ? new Vector3(p, 0, at) : new Vector3(at, 0, p), to: alongX ? new Vector3(q, 0, at) : new Vector3(at, 0, q),
        length: w - u, voltage, runs: over.map((item) => item.run), offset: 0, first: 0, count: 0,
      })
    }
  }
  return out
}
function buildArrows() {
  pieces.push(...cutRuns(runs))
  // A flat chevron pointing along +x, lying on the trench covers.
  const shape = new Shape()
  shape.moveTo(.2, 0); shape.lineTo(-.04, .2); shape.lineTo(-.18, .2); shape.lineTo(.06, 0); shape.lineTo(-.18, -.2); shape.lineTo(-.04, -.2)
  shape.closePath()
  for (const voltage of ['dc', 'lv', 'mv'] as Voltage[]) {
    const mine = pieces.filter((piece) => piece.voltage === voltage)
    let total = 0
    for (const piece of mine) { piece.first = total; piece.count = Math.max(1, Math.floor(piece.length / FLOW_GAP[voltage])); total += piece.count }
    if (!total) continue
    const geometry = new ShapeGeometry(shape).rotateX(-Math.PI / 2).scale(FLOW_SIZE[voltage], 1, FLOW_SIZE[voltage])
    const mesh = new InstancedMesh(geometry, new MeshBasicMaterial({ color: FLOW_TONE[voltage], toneMapped: false }), total)
    mesh.visible = false; mesh.frustumCulled = false
    arrows.set(voltage, mesh); site.add(mesh)
  }
}
// Moves the arrows: forward while discharging, backward while charging, faster with more power through the piece.
function placeArrows(dt: number) {
  const back = props.flow === 'charge'
  for (const piece of pieces) {
    const mesh = arrows.get(piece.voltage)
    if (!mesh) continue
    const power = piece.runs.reduce((sum, run) => sum + run.share(), 0), rating = piece.runs.reduce((sum, run) => sum + run.rating, 0)
    const load = rating ? Math.min(1.25, Math.abs(power) / rating) : 0, gap = piece.length / piece.count
    piece.offset = (piece.offset + dt * (.5 + 3 * load)) % gap
    const dx = piece.to.x - piece.from.x, dz = piece.to.z - piece.from.z
    dummy.rotation.set(0, Math.atan2(-dz, dx) + (back ? Math.PI : 0), 0)
    const size = .7 + .45 * Math.min(1, load)
    dummy.scale.set(size, 1, size)
    for (let k = 0; k < piece.count; k++) {
      const d = (k + .5) * gap + piece.offset - gap / 2, f = (back ? piece.length - d : d) / piece.length
      dummy.position.set(piece.from.x + dx * f, .118, piece.from.z + dz * f)
      dummy.updateMatrix()
      mesh.setMatrixAt(piece.first + k, dummy.matrix)
    }
    mesh.instanceMatrix.needsUpdate = true
  }
}

// One cabinet up close: every other door stands open so the modules show; each bay is one rack.
function buildBlock(block: number) {
  if (isCabinet()) {
    span = 5; focus.set(0, 1.6, .4)
    ground(200, grass(200)); patch(0, 0, 20, 20, stones(20, 20), .012)
    cabinetUnit(block, 0, 0, 'block')
    return
  }
  span = 10; focus.set(0, 1.6, .4)
  // An alarm on a rack behind the back doors turns the camera round, so the marked rack is in sight.
  const marked = Object.entries(props.marks).sort(([, a], [, b]) => (a === b ? 0 : a === 'critical' ? -1 : 1))[0]
  if (marked && Number(marked[0].split(':')[1]) > perSide()) { viewFrom = -1; focus.z = -.4 }
  ground(300, grass(300))
  patch(0, 0, 40, 30, stones(40, 30), .012)
  road(-20, 20, W / 2 + 4.5)
  fence(-20, -6, 20, -6)
  cabinetBody(0, 0, L, true, block, true)
  rackRows(0, 0, (i, cx, bw) => {
    const start = count()
    bay(cx, W / 2, bw, i % 2 === 0, 'block', { block, rack: i + 1 })
    claim(`rack:${i + 1}`, start)
    label(String(i + 1), cx, 3.55, W / 2 + .3, .5)
  })
}

// One rack bay with its door open, between two closed neighbours.
function buildRack(block: number, rack: number) {
  if (isCabinet()) {
    span = 3.6; focus.set(-.24, 1.5, .6)
    ground(200, grass(200)); patch(0, 0, 20, 20, stones(20, 20), .012)
    cabinetUnit(block, 0, 0, 'rack')
    return
  }
  span = 4.8; focus.set(0, 1.6, W / 2 - .3)
  ground(200, grass(200))
  patch(0, 0, 20, 20, stones(20, 20), .012)
  const length = 3 * bayWidth() + .5
  cabinetBody(0, 0, length, true, null, false, 1)
  bayRow(0, 0, length, 3, (i, cx, bw) => bay(cx, W / 2, bw, i === 1, i === 1 ? 'rack' : 'block', i === 1 ? { block, rack } : null))
  // Daylight reaching into the open bay, which the sun alone leaves in shadow.
  const daylight = new PointLight('#fff6ea', 2.2, 3.2, 1.6)
  daylight.position.set(.2, 1.9, W / 2 + .9)
  site.add(daylight)
}

// One module with its cover removed: two rows of prismatic cells joined by busbars, with a monitoring board.
// Bench floor for the studio levels: light epoxy, so the parts read clearly against it.
const bench = (size: number) => ground(size, mat('#b9bec2', .55, .05, 'grain', [size / 4, size / 4], .12))

// An LFP module with its cover off, 1 unit = 100 mm: two rows of prismatic cells between aluminium end plates and steel
// straps, laser-welded aluminium busbars on a black carrier, the sensing flex down the middle and the BMU board at the front.
function buildModule(block: number, rack: number, module: number) {
  span = Math.max(12, Math.ceil(layout().cells / 2) * .76 + 3); focus.set(0, 1.3, 0)
  bench(span * 10)
  const T = .72, H = 2.07, D = 1.74, GAP = .035, n = Math.ceil(layout().cells / 2), base = .14
  const length = n * T + (n - 1) * GAP, x0 = -length / 2 + T / 2, top = base + H
  const tray = mat('#e9e7e0', .52, .05, 'powder', [3, 1], .06), endPlate = mat('#9aa3a9', .38, .75, 'brushed')
  const film = mat('#2f6aa3', .34, .04), can = mat('#c9ced2', .3, .8, 'brushed'), busbar = mat('#e8ecef', .3, .55, 'brushed')
  const carrier = mat('#3a3f44', .6, .04), flex = mat('#d9962a', .42, .15), sheet = mat('#f1f1ec', .6, 0)
  const strap = mat('#aab2b8', .32, .85, 'brushed'), vent = mat('#8a949a', .35, .7), weld = mat('#b0b7bc', .4, .8)
  // Base tray and low side walls.
  box(tray, 0, base / 2, 0, length + 1.6, base, 2 * D + .55)
  for (const z of [-(D + .26), D + .26]) box(tray, 0, .42, z, length + 1.6, .56, .05)
  // Ribbed end plates hold the cell stack under compression.
  for (const s of [-1, 1]) {
    const x = s * (length / 2 + .17)
    box(endPlate, x, base + H / 2, 0, .26, H, 2 * D + .3)
    for (let k = 0; k < 4; k++) box(endPlate, x + s * .16, base + .35 + k * .5, 0, .07, .1, 2 * D + .2)
    for (const z of [-D, D]) cylinder(strap, x + s * .14, base + H / 2, z * .98, .06, H * .9)
  }
  for (const z of [-(D + .2), D + .2]) for (const y of [base + .6, base + 1.5]) box(strap, 0, y, z, length + .6, .14, .02)
  for (const row of [1, -1]) {
    const z = row * (D / 2 + .06)
    for (let i = 0; i < n; i++) {
      const x = x0 + i * (T + GAP), c = row === 1 ? i : n + i
      if (c >= layout().cells) continue
      const start = count()
      box(film, x, base + (H - .2) / 2, z, T, H - .2, D)
      box(can, x, top - .12, z, T - .01, .2, D - .01)
      box(vent, x, top + .005, z, T * .5, .012, .34)
      cylinder(mat('#4c555b', .4, .6), x + T * .3, top + .01, z + .2, .04, .02)
      led({ block, rack, module, cell: c + 1 }, x, top + .02, z - .26 * row, T * .5, .01, .1)
      claim(`cell:${c + 1}`, start)
      if (i < n - 1) box(sheet, x + T / 2 + GAP / 2, base + H / 2 - .05, z, GAP * .7, H - .3, D - .08)
    }
    // Carrier frame over the row, with windows over the vents.
    for (const dz of [-.3, .3]) box(carrier, 0, top + .035, z + dz, length + .1, .04, .06)
    for (const dz of [-.84, .84]) box(carrier, 0, top + .035, z + dz, length + .1, .04, .05)
    // Series busbars: pairs on the outer side, staggered pairs on the inner side; one weld seam per terminal.
    for (const [side, first] of [[1, 0], [-1, 1]] as const) {
      const tz = z + row * side * .56
      for (let i = first; i < n - 1; i += 2) {
        const x = x0 + (i + .5) * (T + GAP)
        box(busbar, x, top + .07, tz, 2 * T + GAP - .14, .035, .42)
        for (const dx of [-(T + GAP) / 2, (T + GAP) / 2]) box(weld, x + dx, top + .09, tz, .3, .006, .3)
      }
    }
    // End terminals of the string, and the sensing tabs from the flex to each inner busbar.
    for (const s of [-1, 1]) box(mat(ORANGE, .5, .05), s * (length / 2 - T / 2), top + .1, z + row * .56, T - .1, .08, .46)
    for (let i = 0; i < n; i += 2) box(flex, x0 + i * (T + GAP), top + .08, z - row * .32, .08, .006, .36)
  }
  // Sensing flex along the middle, harness to the BMU board at the front end.
  box(flex, 0, top + .08, 0, length, .012, .3)
  for (const dz of [-.08, 0, .08]) cylinder(mat('#2b2f33', .5, .1), length / 2 + .25, top + .12, dz, .025, .9, 'z')
  const front = length / 2 + .55
  box(mat('#2e7d4f', .5, .1), front, base + 1.2, 0, .05, 1.5, 2.6)
  for (const [dy, dz, w] of [[.4, -.6, .5], [.4, .5, .4], [-.1, -.2, .7], [-.45, .7, .3]] as const) box(mat('#1d2125', .5, .2), front + .05, base + 1.2 + dy, dz, .06, .25, w)
  for (const dz of [-1, -.85]) box(mat('#f2f2ee', .5, .05), front + .06, base + 1.75, dz, .1, .18, .12)
  // Front panel: perforated grille, handles and the orange power connectors.
  const panel = length / 2 + .8
  box(tray, panel, base + H / 2 + .05, 0, .12, H + .1, 2 * D + .5)
  box(mat('#efeee9', .55, .05, 'hex', [3, 3], .25), panel + .065, base + 1.3, -.6, .01, 1.2, 1.8)
  for (const z of [-(D + .1), D + .1]) {
    box(mat('#e4e3de', .45, .05), panel + .32, base + 1.1, z, .07, 1.3, .12)
    for (const dy of [-.6, .6]) box(mat('#e4e3de', .45, .05), panel + .18, base + 1.1 + dy, z, .3, .1, .12)
  }
  for (const dz of [.9, 1.5]) box(mat(ORANGE, .5, .05), panel + .12, base + 1.5, dz, .14, .36, .4)
  box(mat('#1d2125', .5, .2), panel + .1, base + .7, 1.2, .1, .22, .5)
}

// One prismatic LFP cell, 1 unit = 50 mm: blue wrap over an aluminium can, terminals on insulators, the burst vent
// and sealed fill port on the lid, and a generic label on the wide face.
function buildCell(block: number, rack: number, module: number, cell: number) {
  span = 10; focus.set(0, 2.4, 0)
  bench(80)
  const w = 3.48, h = 4.14, d = 1.44, base = .2, top = base + h
  const can = mat('#c9ced2', .28, .82, 'brushed'), film = mat('#2f6aa3', .32, .04)
  box(mat('#d7dade', .6, .05, 'grain', [3, 2], .08), 0, .1, 0, 7.5, .2, 4.6)
  box(mat('#f1f1ec', .6, 0), 0, base + .04, 0, w - .02, .08, d - .02)
  box(film, 0, base + (h - .32) / 2 + .02, 0, w, h - .32, d)
  box(can, 0, top - .16, 0, w - .01, .3, d - .01)
  box(can, 0, top - .01, 0, w - .06, .04, d - .06)
  for (const [x, ring, pad] of [[-1.08, '#9b2f26', '#d9dde0'], [1.08, '#1f2933', '#c6b8a6']] as const) {
    box(mat(ring, .55, .1), x, top + .04, 0, .86, .08, .86)
    box(mat(pad, .25, .9, 'brushed'), x, top + .14, 0, .66, .14, .66)
    cylinder(mat('#aab1b6', .45, .7), x, top + .215, 0, .2, .01)
    box(decal(x < 0 ? 'plus' : 'minus'), x, top + .02, .55, .22, .005, .22)
  }
  box(mat('#7d878d', .35, .7), 0, top + .012, 0, .9, .02, .46)
  for (const r of [0, Math.PI / 2]) box(mat('#5b646a', .4, .6), 0, top + .024, 0, .7 * Math.abs(Math.cos(r)) + .02, .004, .3 * Math.abs(Math.sin(r)) + .02)
  cylinder(mat('#4c555b', .4, .6), .55, top + .02, -.3, .08, .03)
  box(decal('qr'), -.5, top + .012, -.42, .36, .004, .36)
  box(decal('cell'), 0, base + 2.1, d / 2 + .006, 2.6, 2.4, .01)
  // The state light runs along the stand's edge.
  led({ block, rack, module, cell }, 0, .1, 2.31, 6.4, .06, .02)
}

const CHAIN_LEVELS: string[] = ['block', 'rack', 'module', 'cell']

// Build-up. The site goes up in the order it is built: cable trenches, the transformers and the substation building,
// the battery containers, the converters beside them, then the cooling and fire units on the containers. Each unit grows up out of its
// footing, its base staying on the ground, so nothing hangs in the air. It plays when asked for, and for the units a sizing change adds.
const BUILD_ORDER: Record<string, number> = { line: 0, mv: 1, trafo: 1, scada: 1, aux: 1, block: 2, pcs: 3, hvac: 4, fire: 4 }
let siteKeys = new Set<string>()
let rising = 0
/** The units of the build under way, with where they stand when built. */
let building: { mesh: Object3D; y: number; sy: number }[] = []
const siteUnitKeys = () => [...units.keys()].filter((key) => !key.includes('/') && parseKey(key).kind in BUILD_ORDER)
function riseIn(keys: string[]) {
  cancelAnimationFrame(rising)
  // A build cut short leaves its units part-way up: set them where they stand first, or their half-grown height would be
  // taken as their own and they would stay squashed or hanging in the air.
  for (const { mesh, y, sy } of building) { mesh.position.y = y; mesh.scale.y = sy; mesh.visible = true }
  building = []
  if (still || !keys.length) return
  const order = keys.map((key) => ({ key, ...parseKey(key) })).sort((a, b) => BUILD_ORDER[a.kind] - BUILD_ORDER[b.kind] || a.n - b.n)
  const seen = new Set<Object3D>()
  const drops: { mesh: Object3D; y: number; sy: number; base: number; delay: number }[] = []
  // A large site would take minutes unit by unit: there each stage (all blocks, all converters…) lands at once.
  const byStage = order.length > 40
  order.forEach(({ key, kind }, i) => {
    const delay = byStage ? BUILD_ORDER[kind] * 350 : i * 280
    for (const mesh of units.get(key) ?? []) {
      if (seen.has(mesh)) continue
      seen.add(mesh)
      // The mesh's lowest point, relative to its origin: scaled about the origin, the base would lift off the ground.
      const base = new Box3().setFromObject(mesh).min.y - mesh.position.y
      drops.push({ mesh, y: mesh.position.y, sy: mesh.scale.y, base, delay })
    }
  })
  // Compile the materials while everything still shows: three skips hidden meshes, and compiling each unit's shaders
  // as it appears would stall the build part-way.
  renderer?.compile(scene, camera)
  for (const drop of drops) drop.mesh.visible = false
  building = drops
  const t0 = performance.now(), ms = 650, last = Math.max(...drops.map((drop) => drop.delay)) + ms
  const step = (time: number) => {
    for (const { mesh, y, sy, base, delay } of drops) {
      const k = Math.min(1, Math.max(0, (time - t0 - delay) / ms))
      const ease = Math.max(.001, 1 - (1 - k) ** 3)
      mesh.visible = time - t0 >= delay
      mesh.scale.y = sy * ease
      mesh.position.y = y + base * (1 - ease)
    }
    render()
    if (time - t0 < last) rising = requestAnimationFrame(step)
    else {
      for (const { mesh, y, sy } of drops) { mesh.position.y = y; mesh.scale.y = sy; mesh.visible = true }
      building = []
    }
  }
  rising = requestAnimationFrame(step)
}
/** The whole site goes up again, from empty ground. */
function playBuild() { if (levelOf(props.path) === 'site') riseIn(siteUnitKeys()) }
const still = matchMedia('(prefers-reduced-motion: reduce)').matches
function animate() {
  cancelAnimationFrame(loop)
  // The flow shows only when asked for and while power moves; with reduced motion the arrows stand still.
  const flowing = arrows.size > 0 && props.showFlow && (props.flow === 'charge' || props.flow === 'discharge')
  for (const mesh of arrows.values()) mesh.visible = flowing
  if (flowing) placeArrows(0)
  const moving = flowing && !still
  // Alarm marks pulse so they catch the eye; with reduced motion they stay lit.
  const blinking = alarmLayer.children.length > 0 && !still
  if (!moving && !blinking) { render(); return }
  let last = performance.now()
  const tick = (time: number) => {
    const glow = .14 + .3 * (.5 + .5 * Math.sin(time / 210))
    alarmGlow.warning.opacity = glow; alarmGlow.critical.opacity = glow
    if (moving) placeArrows(Math.min(.1, Math.max(0, (time - last) / 1000)))
    last = time
    draw()
    loop = requestAnimationFrame(tick)
  }
  loop = requestAnimationFrame(tick)
}

function backdrop() {
  if (props.xray) {
    scene.background = XRAY_SKY; scene.fog = new Fog(XRAY_SKY, span * 6, span * 18)
  } else {
    if (backdrops) scene.background = outdoor ? backdrops.sky : backdrops.studio
    scene.fog = outdoor ? new Fog('#dbe6eb', span * 6, span * 16) : null
  }
  const reflections = outdoor ? skyLight : environment
  if (reflections) scene.environment = reflections.texture
  scene.environmentIntensity = outdoor ? .85 : .75
  if (occlusion) occlusion.enabled = !props.xray
  if (bloom) bloom.enabled = !!props.xray
}

// Fault x-ray. Every body is replaced for one faint see-through material with its edges drawn in a thin grey line, so
// what is inside a container, a rack or a module shows through. Only the alarms are in colour: the deepest unit in view
// that holds an alarm glows in its colour (amber a warning, red a critical alarm), the units that lead to it are traced
// in a faint tone of it, and around an overheating unit its neighbours go from yellow to orange by how much warmer they
// are than the rest of their group, so the spread of the heat shows. The indicator lights keep their colours. Turning
// it on or off sweeps across the view: a plane moves sideways, solid on one side, edges on the other.
const XRAY_SKY = new Color('#121315')
const edgeLine = (color: string | Color, opacity: number) => new LineBasicMaterial({ color, transparent: true, opacity, depthWrite: false, toneMapped: false })
/** Edges of everything that holds no alarm. */
const xrayEdge = edgeLine('#8a9097', .3)
const faultEdge: Record<AlarmLevel, LineBasicMaterial> = { warning: edgeLine(ALARM_TONE.warning, 1), critical: edgeLine(ALARM_TONE.critical, 1) }
const leadEdge: Record<AlarmLevel, LineBasicMaterial> = { warning: edgeLine(ALARM_TONE.warning, .2), critical: edgeLine(ALARM_TONE.critical, .2) }
/** The heat around an overheating unit, in `SPREAD_STEPS` steps from a little warmer to nearly as warm as it. */
const SPREAD_STEPS = 6
const spreadEdge = Array.from({ length: SPREAD_STEPS }, (_, i) => {
  const k = (i + 1) / SPREAD_STEPS
  return edgeLine(new Color('#ffd166').lerp(new Color('#ff7a1a'), k), .3 + .55 * k)
})
const edgeMaterials = () => [xrayEdge, ...Object.values(faultEdge), ...Object.values(leadEdge), ...spreadEdge]
const xrayBody = new MeshBasicMaterial({ color: '#2b2e33', transparent: true, opacity: .16, depthWrite: false, side: DoubleSide })
/** Battery units drawn without a unit of their own (racks seen through a closed container), so their alarms show. */
const quietUnits: { meshes: Mesh[]; unit: Unit }[] = []
let quietBlock = 0
/** A unit drawn in this view: a battery unit (depth 0 block to 3 cell) or a piece of equipment an alarm can point at. */
type Drawn = { meshes: Mesh[]; at: Path; depth: number }
const depthOf = (at: Path) => (at.cell ? 3 : at.module ? 2 : at.rack ? 1 : 0)
const ALARM_PARTS = new Set(['pcs', 'hvac', 'fire', 'aux'])
/** The equipment a scene key stands for, when an alarm can point at it: on the site each block's own, inside a block its. */
function partAddress(key: string): Path | null {
  const { kind, n } = parseKey(key.split('/').pop() ?? '')
  if (!ALARM_PARTS.has(kind)) return null
  const block = levelOf(props.path) === 'site' ? n : props.path.block
  return block ? { part: kind as Path['part'], block } : null
}
function drawnUnits(): Drawn[] {
  const list: Drawn[] = []
  for (const [key, meshes] of units) {
    const battery = addressOf(key)
    if (battery?.block) { list.push({ meshes, at: battery, depth: depthOf(battery) }); continue }
    // Equipment sits a half step under its block, so its own colour wins over a block it shares bodies with.
    const part = partAddress(key)
    if (part) list.push({ meshes, at: part, depth: .5 })
  }
  for (const { meshes, unit } of quietUnits) list.push({ meshes, at: unit, depth: depthOf(unit) })
  return list
}
/** Whether drawn unit `unit` holds the place an alarm points at. */
function holds(unit: Path, place: Path) {
  if (place.part || unit.part) return unit.part === place.part && unit.block === place.block
  return unit.block === place.block && (unit.rack === undefined || unit.rack === place.rack)
    && (unit.module === undefined || unit.module === place.module) && (unit.cell === undefined || unit.cell === place.cell)
}
/** Units in the same group: blocks of the site, racks of a block, modules of a rack, cells of a module. */
const sameGroup = (a: Path, b: Path, depth: number) =>
  depth === 0 || (a.block === b.block && (depth < 2 || a.rack === b.rack) && (depth < 3 || a.module === b.module))
const middle = (values: number[]) => {
  const sorted = [...values].sort((a, b) => a - b), mid = sorted.length >> 1
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}
/** The edge colour of each drawn unit that an alarm touches; the strongest touch wins. */
function unitTints(drawn: Drawn[]) {
  const tints = new Map<Drawn, { material: LineBasicMaterial; strength: number }>()
  const tint = (unit: Drawn, material: LineBasicMaterial, strength: number) => {
    if ((tints.get(unit)?.strength ?? 0) < strength) tints.set(unit, { material, strength })
  }
  const tempOf = (unit: Drawn) => props.tempOf(unit.at as Unit)
  for (const fault of props.faultsAt ?? []) {
    const holders = drawn.filter((unit) => holds(unit.at, fault.at))
    if (!holders.length) continue
    const deepest = Math.max(...holders.map((unit) => unit.depth)), critical = fault.level === 'critical' ? 1 : 0
    const hits = holders.filter((unit) => unit.depth === deepest)
    for (const unit of holders) tint(unit, unit.depth === deepest ? faultEdge[fault.level] : leadEdge[fault.level], unit.depth === deepest ? 4 + critical : 1 + critical)
    if (fault.at.part === 'hvac') { blockWarmth(fault.at.block!, drawn, tint, tempOf); continue }
    if (!fault.thermal || fault.at.part) continue
    // The spread of the heat: the hit's group read against its own middle, each unit by its share of the hit's rise.
    for (const hit of hits) {
      const hot = tempOf(hit)
      const group = drawn.filter((unit) => unit !== hit && !unit.at.part && unit.depth === hit.depth && sameGroup(unit.at, hit.at, hit.depth))
      const temps = group.map((unit) => ({ unit, temp: tempOf(unit) })).filter((item): item is { unit: Drawn; temp: number } => item.temp !== null)
      if (hot === null || !temps.length) continue
      const base = middle(temps.map((item) => item.temp)), rise = hot - base
      if (rise <= .2) continue
      for (const { unit, temp } of temps) {
        const share = (temp - base) / rise
        if (share >= .2) tint(unit, spreadEdge[Math.min(SPREAD_STEPS - 1, Math.floor(share * SPREAD_STEPS))], 3)
      }
    }
  }
  return tints
}
/** A cooling unit's alarm warms its whole block: each battery unit of the block shown, from yellow to orange by how much
 * warmer it runs than the other blocks, full orange at `BLOCK_WARM_FULL_K`. So the x-ray reads cause and effect at once:
 * the unit in colour and the racks it no longer cools around it. */
const BLOCK_WARM_FULL_K = 8
function blockWarmth(block: number, drawn: Drawn[], tint: (unit: Drawn, material: LineBasicMaterial, strength: number) => void, tempOf: (unit: Drawn) => number | null) {
  const others = Array.from({ length: props.blocks }, (_, i) => i + 1).filter((b) => b !== block)
    .map((b) => props.tempOf({ block: b })).filter((temp): temp is number => temp !== null)
  if (!others.length) return
  const base = middle(others)
  for (const unit of drawn) {
    if (unit.at.part || unit.at.block !== block) continue
    const temp = tempOf(unit)
    if (temp === null) continue
    const share = (temp - base) / BLOCK_WARM_FULL_K
    if (share >= .1) tint(unit, spreadEdge[Math.min(SPREAD_STEPS - 1, Math.floor(share * SPREAD_STEPS))], 3)
  }
}
/** Each body's edges: the colour of the deepest unit it belongs to, grey where no alarm touches it. */
function tintXray() {
  const drawn = drawnUnits(), tints = unitTints(drawn)
  const chosen = new Map<Mesh, { depth: number; material: LineBasicMaterial }>()
  for (const unit of drawn) {
    const material = tints.get(unit)?.material ?? xrayEdge
    for (const mesh of unit.meshes) {
      const was = chosen.get(mesh)
      if (!was || unit.depth > was.depth || (unit.depth === was.depth && was.material === xrayEdge)) chosen.set(mesh, { depth: unit.depth, material })
    }
  }
  site.traverse((item) => {
    if (!(item instanceof Mesh)) return
    const lines = item.userData.edges as LineSegments | undefined
    if (lines) lines.material = chosen.get(item)?.material ?? xrayEdge
  })
}
/** The picked unit in x-ray: a bright outline the bloom makes glow, and a faint light inside it. */
const xrayPick = new LineBasicMaterial({ color: '#ffffff', toneMapped: false })
const xrayPickGlow = new MeshBasicMaterial({ color: '#c8d4ff', transparent: true, opacity: .1, depthWrite: false, blending: AdditiveBlending, toneMapped: false })
const solidSide = new Plane(new Vector3(1, 0, 0), 0)
const edgeSide = new Plane(new Vector3(-1, 0, 0), 0)
let xrayShown = false
let sweeping = 0
let clearSweepPlanes: (() => void) | undefined
function stopSweep() {
  cancelAnimationFrame(sweeping)
  clearSweepPlanes?.()
  clearSweepPlanes = undefined
}
/** Bodies that keep their own look: lights, screens and gauges are drawn in a basic material. */
const keepsLook = (mesh: Mesh) => mesh.material instanceof MeshBasicMaterial && mesh.material !== xrayBody
function xrayMeshes() {
  const list: Mesh[] = []
  site.traverse((item) => { if (item instanceof Mesh && !(item instanceof InstancedMesh) && !(item.material instanceof Array)) list.push(item) })
  return list
}
// Shapes shared between builds share their edges too.
const edgeShapes = new Map<BufferGeometry, EdgesGeometry>()
function edgeShape(geometry: BufferGeometry) {
  if (!sharedShapes.has(geometry)) return new EdgesGeometry(geometry, 28)
  let edges = edgeShapes.get(geometry)
  if (!edges) { edges = new EdgesGeometry(geometry, 28); edgeShapes.set(geometry, edges) }
  return edges
}
function edgesOf(mesh: Mesh) {
  let lines = mesh.userData.edges as LineSegments | undefined
  if (!lines && !(mesh.geometry instanceof PlaneGeometry)) {
    lines = new LineSegments(edgeShape(mesh.geometry), xrayEdge)
    lines.raycast = () => {}
    mesh.userData.edges = lines
    mesh.add(lines)
  }
  return lines
}
/** Bodies to x-ray (on) or back to their own materials (off), at once. */
function setXray(on: boolean) {
  for (const mesh of xrayMeshes()) {
    if (on) {
      if (mesh.userData.solid || keepsLook(mesh)) continue
      mesh.userData.solid = mesh.material
      mesh.material = xrayBody
      mesh.castShadow = false
      const lines = edgesOf(mesh)
      if (lines) lines.visible = true
    } else {
      if (mesh.userData.solid) { mesh.material = mesh.userData.solid; mesh.userData.solid = undefined; mesh.castShadow = true }
      const lines = mesh.userData.edges as LineSegments | undefined
      if (lines) lines.visible = false
    }
  }
  if (on) tintXray()
  xrayShown = on
}
function sweepXray(on: boolean, done?: () => void) {
  stopSweep()
  if (!controls || still) { setXray(on); backdrop(); render(); done?.(); return }
  // Back to solid bodies, both drawn: solid where x is past the plane, edges where it is short of it.
  setXray(false)
  const meshes = xrayMeshes().filter((mesh) => !keepsLook(mesh))
  const solids = new Set(meshes.map((mesh) => mesh.material as MeshStandardMaterial))
  for (const material of solids) { material.clippingPlanes = [solidSide]; material.needsUpdate = true }
  for (const material of edgeMaterials()) { material.clippingPlanes = [edgeSide]; material.needsUpdate = true }
  clearSweepPlanes = () => {
    for (const material of solids) { material.clippingPlanes = null; material.needsUpdate = true }
    for (const material of edgeMaterials()) { material.clippingPlanes = null; material.needsUpdate = true }
  }
  for (const mesh of meshes) { const lines = edgesOf(mesh); if (lines) lines.visible = true }
  tintXray()
  const reach = camera.position.distanceTo(controls.target) * .7 + span * .05, middle = controls.target.x
  const from = on ? middle - reach : middle + reach, to = on ? middle + reach : middle - reach
  const t0 = performance.now(), ms = 900
  if (on) backdrop()
  const step = (time: number) => {
    const k = Math.min(1, (time - t0) / ms), x = from + (to - from) * (k < .5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2)
    solidSide.constant = -x; edgeSide.constant = x
    render()
    if (k < 1) { sweeping = requestAnimationFrame(step); return }
    stopSweep()
    setXray(on); backdrop(); render(); done?.()
  }
  sweeping = requestAnimationFrame(step)
}

/**
 * A unit's box a little larger than the unit, for its outline and alarm glow. The margin follows the unit, not the site:
 * a site-sized margin on a module deep in a rack would reach over the modules beside it.
 */
function padded(bounds: Box3, share: number) {
  const size = bounds.getSize(new Vector3())
  return size.multiplyScalar(1.03).addScalar(Math.min(span * share, Math.max(size.x, size.y, size.z) * .03))
}
function outline() {
  site.children.filter((item) => item.userData.outline).forEach((item) => {
    site.remove(item); (item as LineSegments | Mesh).geometry.dispose()
  })
  const meshes = props.selected === null ? undefined : units.get(props.selected)
  if (!meshes?.length) return
  const bounds = new Box3()
  for (const mesh of meshes) bounds.expandByObject(mesh)
  const size = padded(bounds, .004)
  const body = new BoxGeometry(size.x, size.y, size.z)
  const edges = new LineSegments(new EdgesGeometry(body), props.xray ? xrayPick : outlineMaterial)
  bounds.getCenter(edges.position); edges.userData.outline = true; edges.raycast = () => {}
  site.add(edges)
  if (props.xray) {
    const glow = new Mesh(body, xrayPickGlow)
    glow.position.copy(edges.position); glow.userData.outline = true; glow.renderOrder = 2; glow.raycast = () => {}
    site.add(glow)
  } else body.dispose()
}

// Thermal runaway on the scene. Each unit in view is asked for its hottest temperature: warm units glow amber, burning
// ones orange to red with flames above them. Where a unit and units inside it are both in view, only the inner ones glow.
const HEAT_BANDS = [
  { from: 70, color: '#f5b83d', opacity: .22 }, { from: 180, color: '#ff7a1a', opacity: .38 }, { from: 400, color: '#ff3b14', opacity: .5 },
]
const heatMaterials = HEAT_BANDS.map(({ color, opacity }) =>
  new MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false, blending: AdditiveBlending, toneMapped: false }))
let flameTexture: CanvasTexture | null = null
function flame() {
  if (flameTexture) return flameTexture
  const sheet = document.createElement('canvas')
  sheet.width = 64; sheet.height = 128
  const ctx = sheet.getContext('2d')!
  const glow = ctx.createRadialGradient(32, 92, 2, 32, 80, 60)
  glow.addColorStop(0, 'rgba(255,244,200,1)'); glow.addColorStop(.25, 'rgba(255,170,40,.95)'); glow.addColorStop(.6, 'rgba(255,70,10,.5)'); glow.addColorStop(1, 'rgba(120,20,0,0)')
  ctx.fillStyle = glow
  ctx.beginPath(); ctx.moveTo(32, 2); ctx.bezierCurveTo(56, 50, 62, 90, 32, 126); ctx.bezierCurveTo(2, 90, 8, 50, 32, 2); ctx.fill()
  flameTexture = new CanvasTexture(sheet)
  flameTexture.colorSpace = SRGBColorSpace
  return flameTexture
}
/** The plant address a scene key stands for, from the path; null for keys that are not batteries. */
function addressOf(key: string): Path | null {
  const { block, rack, module } = props.path
  const parts = key.split('/').map(parseKey)
  const deepRack = parts.length > 1 && parts[0].kind === 'rack' ? parts[0].n : undefined
  const { kind, n } = parts[parts.length - 1]
  if (kind === 'block') return { block: n }
  if (!block) return null
  if (kind === 'rack') return { block, rack: n }
  const inRack = deepRack ?? rack
  if (kind === 'module') return inRack ? { block, rack: inRack, module: n } : null
  if (kind === 'cell') return inRack && module ? { block, rack: inRack, module, cell: n } : null
  return null
}
const inside = (a: Path, b: Path) =>
  a.block === b.block && (b.rack === undefined || a.rack === b.rack) && (b.module === undefined || a.module === b.module)
  && (b.cell === undefined || a.cell === b.cell) && levelOf(a) !== levelOf(b)
function clearHeat() {
  for (const item of [...heatLayer.children]) {
    heatLayer.remove(item)
    if (item instanceof Mesh) item.geometry.dispose()
    if (item instanceof Sprite) item.material.dispose()
  }
}
function heatGlow() {
  clearHeat()
  const heatOf = props.heatOf
  if (heatOf) {
    const places = [...units.keys()].map((key) => ({ key, at: addressOf(key) })).filter((item): item is { key: string; at: Path } => item.at !== null)
    for (const { key, at } of places) {
      if (places.some((other) => other.key !== key && inside(other.at, at))) continue
      const temp = heatOf(at)
      if (temp === null || temp < HEAT_BANDS[0].from) continue
      const band = HEAT_BANDS.reduce((last, item, i) => (temp >= item.from ? i : last), 0)
      const bounds = new Box3()
      for (const mesh of units.get(key)!) bounds.expandByObject(mesh)
      const size = bounds.getSize(new Vector3()), centre = bounds.getCenter(new Vector3())
      const glow = new Mesh(new BoxGeometry(size.x * 1.04 + .01, size.y * 1.04 + .01, size.z * 1.04 + .01), heatMaterials[band])
      glow.position.copy(centre); glow.renderOrder = 2
      heatLayer.add(glow)
      if (band === 0) continue
      // Flames over a burning unit, taller the hotter it is, flickering from one update to the next. Like the alarm sign
      // they show through doors and walls, so the burning place is found from outside.
      const tall = Math.max(.06, Math.min(size.x, size.z) * (band === 2 ? 1.1 : .7)) * (.85 + Math.random() * .3)
      const fire = new Sprite(new SpriteMaterial({ map: flame(), transparent: true, depthWrite: false, depthTest: false, blending: AdditiveBlending, toneMapped: false }))
      fire.scale.set(tall * .55, tall, 1)
      fire.position.set(centre.x, bounds.max.y + tall * .42, centre.z); fire.renderOrder = 4
      heatLayer.add(fire)
    }
  }
  render()
}

function sign(level: AlarmLevel) {
  let texture = signs.get(level)
  if (texture) return texture
  const sheet = document.createElement('canvas')
  sheet.width = 128; sheet.height = 128
  const ctx = sheet.getContext('2d')!
  ctx.fillStyle = ALARM_TONE[level]; ctx.beginPath(); ctx.arc(64, 64, 58, 0, Math.PI * 2); ctx.fill()
  ctx.lineWidth = 6; ctx.strokeStyle = '#ffffff'; ctx.stroke()
  ctx.fillStyle = '#ffffff'; ctx.font = '700 84px Arial'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText('!', 64, 70)
  texture = new CanvasTexture(sheet)
  texture.colorSpace = SRGBColorSpace
  signs.set(level, texture)
  return texture
}
function clearMarks() {
  for (const item of [...alarmLayer.children]) {
    alarmLayer.remove(item)
    if (item instanceof Mesh || item instanceof LineSegments) item.geometry.dispose()
    if (item instanceof Mesh && item.userData.faces) (item.material as MeshBasicMaterial).dispose()
    if (item instanceof Sprite) { item.material.map?.dispose(); item.material.dispose() }
  }
}
/** A dark tag with the alarm's text, edged in its colour, that always faces the camera. */
function noteTag(text: string, level: AlarmLevel) {
  const sheet = document.createElement('canvas'), font = '600 40px Arial', h = 64
  let ctx = sheet.getContext('2d')!
  ctx.font = font
  const w = Math.ceil(ctx.measureText(text).width) + 56
  sheet.width = w; sheet.height = h
  ctx = sheet.getContext('2d')!
  ctx.fillStyle = 'rgba(18, 19, 21, .9)'; ctx.beginPath(); ctx.roundRect(3, 3, w - 6, h - 6, 14); ctx.fill()
  ctx.strokeStyle = ALARM_TONE[level]; ctx.lineWidth = 4; ctx.stroke()
  ctx.font = font; ctx.fillStyle = '#ffffff'; ctx.textBaseline = 'middle'; ctx.fillText(text, 28, h / 2 + 2)
  const texture = new CanvasTexture(sheet)
  texture.colorSpace = SRGBColorSpace
  const tag = new Sprite(new SpriteMaterial({ map: texture, transparent: true, depthTest: false, depthWrite: false, toneMapped: false }))
  tag.userData.aspect = w / h
  return tag
}
type Spot = { at: Vector3; size: Vector3; level: AlarmLevel }
/**
 * Where a cell stands inside a module drawn without its cells (a module seen through its rack and container): the
 * module's front faces the container's long side it is nearest, cells run left to right seen from the front and their
 * rows from the back to the front, as the drawer shows them.
 */
function cellSpot(module: Box3, container: Box3 | null, cell: number): Omit<Spot, 'level'> {
  const { rows, cols } = cellArrangement(layout().cells)
  const size = module.getSize(new Vector3()), centre = module.getCenter(new Vector3())
  const around = container ?? module, middle = around.getCenter(new Vector3()), extent = around.getSize(new Vector3())
  const front = extent.x >= extent.z ? new Vector3(0, 0, Math.sign(centre.z - middle.z) || 1) : new Vector3(Math.sign(centre.x - middle.x) || 1, 0, 0)
  const right = front.clone().negate().cross(up)
  const width = Math.abs(right.x) * size.x + Math.abs(right.z) * size.z, depth = Math.abs(front.x) * size.x + Math.abs(front.z) * size.z
  const row = Math.floor((cell - 1) / cols), col = (cell - 1) % cols
  const at = centre.clone().addScaledVector(right, ((col + .5) / cols - .5) * width * .92).addScaledVector(front, ((row + .5) / rows - .5) * depth * .85)
  const w = (width * .92) / cols, d = (depth * .85) / rows
  return { at, size: new Vector3(Math.abs(right.x) * w + Math.abs(front.x) * d, size.y * .7, Math.abs(right.z) * w + Math.abs(front.z) * d) }
}
/** In x-ray, the faulty cells whose module is drawn but not its cells, keyed by the marked unit that holds them. */
function cellSpots() {
  const spots = new Map<string, Spot[]>()
  const drawn = drawnUnits()
  for (const fault of props.faultsAt ?? []) {
    const { at } = fault
    if (!at.cell || at.part || drawn.some((unit) => unit.depth === 3 && holds(unit.at, at))) continue
    const module = drawn.find((unit) => unit.depth === 2 && holds(unit.at, at))
    const key = stepToward(props.path, at)
    if (!module || !key) continue
    const box = new Box3()
    for (const mesh of module.meshes) box.expandByObject(mesh)
    const list = spots.get(key) ?? []
    list.push({ ...cellSpot(box, boundsOf(`block:${at.block}`), at.cell), level: fault.level })
    spots.set(key, list.sort((a, b) => (a.level === b.level ? 0 : a.level === 'critical' ? -1 : 1)))
  }
  return spots
}
function alarmMarks() {
  clearMarks()
  const spots = props.xray ? cellSpots() : new Map<string, Spot[]>()
  for (const [key, level] of Object.entries(props.marks)) {
    const meshes = units.get(key)
    if (!meshes?.length) continue
    const bounds = new Box3()
    for (const mesh of meshes) bounds.expandByObject(mesh)
    const size = padded(bounds, .006)
    const centre = bounds.getCenter(new Vector3())
    // In x-ray the unit's own edges carry the alarm colour; a glowing box around it would hide what is inside.
    if (!props.xray) {
      const shape = new BoxGeometry(size.x, size.y, size.z)
      const glow = new Mesh(shape, alarmGlow[level])
      glow.position.copy(centre); glow.renderOrder = 2
      const edges = new LineSegments(new EdgesGeometry(shape), alarmEdge[level])
      edges.position.copy(centre)
      alarmLayer.add(glow, edges)
    }
    // A round sign turned to face the camera: a square sprite would leave its clear corners as a grey square in the
    // ambient occlusion pass.
    const mark = new Mesh(new CircleGeometry(.5, 40), new MeshBasicMaterial({ map: sign(level), transparent: true, depthTest: false, toneMapped: false }))
    mark.userData.faces = true
    // Sized to the unit, not to the site: deep in a block a cell's sign would otherwise fill the view.
    // In x-ray, where the camera comes up to the unit, a smaller sign leaves the unit itself in view.
    const scale = Math.min(span * .05, Math.max(Math.min(size.x, size.z) * .5, Math.max(size.x, size.y, size.z) * .4, .04)) * (props.xray ? .6 : 1)
    mark.scale.set(scale, scale, 1)
    // Over a faulty cell seen through its container the sign stands right above the cell, on a line down to it.
    const cells = spots.get(key) ?? [], over = cells[0]?.at ?? centre
    mark.position.set(over.x, bounds.max.y + scale * .75, over.z)
    mark.renderOrder = 3
    // In x-ray a sign (and a marked cell) is a way in: clicking it goes down to the faulty unit.
    if (props.xray) mark.userData.mark = key
    alarmLayer.add(mark)
    const note = props.xray ? props.notes?.[key] : undefined
    if (note) {
      const tag = noteTag(note, level), tall = scale * .5
      tag.scale.set(tall * tag.userData.aspect, tall, 1)
      tag.position.set(over.x, bounds.max.y + scale * 1.5, over.z); tag.renderOrder = 3
      tag.userData.mark = key
      alarmLayer.add(tag)
    }
    for (const [i, spot] of cells.entries()) {
      const cell = new BoxGeometry(spot.size.x, spot.size.y, spot.size.z)
      const fill = new Mesh(cell, alarmGlow[spot.level])
      const rim = new LineSegments(new EdgesGeometry(cell), faultEdge[spot.level])
      const halo = new Mesh(new SphereGeometry(Math.max(.12, spot.size.length() * 1.3), 16, 12), spotHalo[spot.level])
      for (const item of [fill, rim, halo]) { item.position.copy(spot.at); item.renderOrder = 3 }
      rim.raycast = () => {}
      fill.userData.mark = key; halo.userData.mark = key
      alarmLayer.add(fill, rim, halo)
      if (i > 0) continue
      const stem = new LineSegments(new BufferGeometry().setFromPoints([spot.at.clone().setY(spot.at.y + spot.size.y / 2), mark.position.clone().setY(mark.position.y - scale / 2)]), faultEdge[spot.level])
      stem.raycast = () => {}
      alarmLayer.add(stem)
    }
  }
}

function paintState() {
  if (xrayShown) tintXray()
  const colors = palette()
  statusMaterial.color.set(props.flow ? colors[props.flow] : colors.none)
  heatMaterial.color.set(props.heat ? colors[props.heat] : colors.normal)
  fillMaterial.color.set(colors.fill)
  outlineMaterial.color.set(colors.pick)
  for (const { mesh, unit } of leds) {
    const band = heatBand(props.tempOf(unit))
    ;(mesh.material as MeshBasicMaterial).color.set(band === null ? colors.none : band === 'normal' ? colors.ok : colors[band])
  }
  const level = Math.min(100, Math.max(0, props.soc ?? 0)) / 100
  for (const fill of fills) {
    fill.visible = props.soc !== null && level > 0
    fill.scale.y = Math.max(level, .001)
    fill.position.y = fill.userData.base + (fill.userData.height * level) / 2
  }
  animate()
}

const assemblies: { group: Group; offset: number }[] = []
function registerAssembly(start: number, offset: number) {
  const group = new Group()
  group.add(...site.children.slice(start))
  site.add(group)
  assemblies.push({ group, offset })
}
function separate() {
  for (const { group, offset } of assemblies) {
    group.position.x = offset * (props.separation ?? 100) / 100
    group.updateMatrixWorld(true)
  }
}
function clear() {
  assemblies.length = 0
  cancelAnimationFrame(loop); stopSweep(); cancelAnimationFrame(rising); building = []
  if (xrayShown) setXray(false)
  // Shared materials and their textures stay for the next build: making them again re-uploads every texture and can
  // recompile shaders, which stalls the first frames of each step down. Only what one build made is released here.
  const shared = new Set<unknown>([...materials.values(), ...labelMaterials.values(), ...sharedMaterials(), ...edgeMaterials(), xrayBody, xrayPick, xrayPickGlow])
  const kept = new Set<unknown>([...shapes.values(), ...edgeShapes.values()])
  site.traverse((item) => {
    if (item instanceof Mesh || item instanceof Line || item instanceof Sprite) {
      if (!kept.has(item.geometry)) item.geometry.dispose()
      const material = item.material as MeshStandardMaterial | SpriteMaterial
      if (shared.has(material)) return
      if (material instanceof SpriteMaterial) material.map?.dispose()
      material.dispose()
    }
  })
  site.clear(); units.clear(); quietUnits.length = 0
  for (const list of [pickable, leds, fills, runs, pieces, labels]) list.length = 0
  arrows.clear()
  lastClaim = ''; hovered = null; viewFrom = 1; drawer = null; lifted = null; slides.length = 0
  cancelAnimationFrame(sliding)
}
function build() {
  if (!renderer) return
  clear()
  const { block, rack, module, cell } = props.path
  const level = levelOf(props.path)
  const inPlace = !props.isolated && (level === 'block' || level === 'rack' || level === 'module' || level === 'cell')
  if (level === 'site' || inPlace) buildSite()
  else if (level === 'block') buildBlock(block!)
  else if (level === 'rack') buildRack(block!, rack!)
  else if (level === 'module') buildModule(block!, rack!, module!)
  else if (level === 'cell') buildCell(block!, rack!, module!, cell!)
  else {
    const kit: Kit = { shape, box, cylinder, mat, ground, label, claim, decal, add: (item) => site.add(item), count: () => site.children.length }
    const { part, component } = props.path
    const string = isStringPcs(props.plant.pcs)
    const view = part && component
      ? buildInspection(kit, mechanismFor(part, component, props.plant.transformer.kind === 'dry', string), registerAssembly)
      : isBos(level) ? buildAuxiliary(kit, level)
      : level === 'trafo' ? buildTrafo(kit, props.plant.transformer.kind)
      : level === 'pcs' ? buildPcs(kit, string) : { mv: buildMv, line: buildLine }[level](kit)
    separate()
    span = view.span; focus.copy(view.focus)
  }
  // Outdoor levels, the open rack bay included, sit under the sky; modules, cells and equipment insides are shown in a studio.
  outdoor = level === 'site' || inPlace || level === 'block' || level === 'rack' || (level === 'trafo' && !props.path.component)
  backdrop()
  const reach = span * 1.6
  Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: .1, far: span * 8 })
  sun.shadow.camera.updateProjectionMatrix()
  sun.position.copy(focus).add(new Vector3(-.55, 1, .62).multiplyScalar(span * 2.4))
  sun.target.position.copy(focus)
  fill.position.copy(focus).add(new Vector3(.55, .45, -.62).multiplyScalar(span * 2))
  rim.position.copy(focus).add(new Vector3(.15, .6, -1).multiplyScalar(span * 2))
  fill.target.position.copy(focus); rim.target.position.copy(focus)
  occlusion?.updateGtaoMaterial({ radius: span * .03, thickness: span * .03, distanceExponent: 1.4, scale: 1 })
  // Groups made while building (drawer, lifted cell) have no world matrix until the first render; bounds need it now.
  site.updateMatrixWorld(true)
  if (props.xray) setXray(true)
  frame(); outline(); alarmMarks(); heatGlow(); showLabels(); paintState(); startSlides()
  // Units a sizing change adds (more blocks, another transformer) go up in place.
  const keys = siteUnitKeys()
  if (keys.length) {
    if (level === 'site' && siteKeys.size) riseIn(keys.filter((key) => !siteKeys.has(key)))
    siteKeys = new Set(keys)
  }
}

// The camera after a rebuild. A view of its own starts from its own position. On the site, a new path flies to the unit
// it opens; any other rebuild (a count changed) keeps the camera where it is.
let framed = ''
/** The next path change came from picking a unit deeper down: the camera stays where it is. */
let hold = false
function holdCamera() { hold = true }
function frame() {
  const level = levelOf(props.path)
  const onSite = level === 'site' || (!props.isolated && !props.path.part)
  const now = JSON.stringify([props.path, onSite])
  const before = framed
  framed = now
  if (hold && before) { hold = false; return }
  hold = false
  if (!onSite) { place(!!props.glide, !before || JSON.parse(before)[1] === true); return }
  if (!before || JSON.parse(before)[1] !== true) place()
  if (before === now) return
  const { block, rack } = props.path
  const extent = (group: Group | null) => (group ? new Box3().setFromObject(group) : null)
  const home = block ? boundsOf(`block:${block}`) ?? undefined : undefined
  // Each step aims at the opened unit but stands back far enough to keep what is around it in view: a rack with the racks
  // beside it, a drawer with its whole rack, a lifted cell with its drawer. So it stays clear where it opened.
  const rackBounds = rack ? boundsOf(`rack:${rack}`) : null
  const besides = rack ? [rack - 1, rack + 1].map((n) => boundsOf(`rack:${n}`)).reduce<Box3>((all, b) => (b ? all.union(b) : all), rackBounds?.clone() ?? new Box3()) : null
  if (level === 'cell') flyToBounds(extent(lifted), home, extent(drawer)?.expandByScalar(.15))
  else if (level === 'module') flyToBounds(extent(drawer), home, rackBounds)
  else if (level === 'rack') flyToBounds(rackBounds, home, besides)
  else if (level === 'block' && block) flyToBounds(boundsOf(`block:${block}`))
  else if (before) place(true)
}

function draw() {
  for (const item of alarmLayer.children) if (item.userData.faces) item.quaternion.copy(camera.quaternion)
  // The near plane follows the view distance: a fixed 5 cm near plane over a site hundreds of metres across leaves the
  // depth buffer too coarse, and the ground's stripes and kerbs flicker against each other as the camera moves.
  if (controls) {
    const near = Math.min(4, Math.max(.05, camera.position.distanceTo(controls.target) * .01))
    if (Math.abs(near - camera.near) > camera.near * .1) { camera.near = near; camera.far = Math.max(900, span * 12); camera.updateProjectionMatrix() }
  }
  if (composer) composer.render()
  else renderer?.render(scene, camera)
  const pins = props.pinned?.length ? pinsNow() : null
  if (pins) emit('pins', pins)
  // Composite badges after occlusion so their transparent corners never cast square shadows.
  if (!renderer || !labels.some(({ sprite }) => sprite.visible)) return
  const background = scene.background
  scene.background = null
  camera.layers.set(1)
  renderer.autoClear = false
  renderer.shadowMap.autoUpdate = false
  renderer.render(scene, camera)
  renderer.shadowMap.autoUpdate = true
  renderer.autoClear = true
  camera.layers.set(0)
  scene.background = background
}
function render() {
  cancelAnimationFrame(paint)
  paint = requestAnimationFrame(draw)
}
function place(animate = false, entering = false) {
  if (!controls) return
  const overview = levelOf(props.path) === 'site'
  const cutaway = !!props.path.part && !outdoor
  const framing = props.path.component ? 1.38 : cutaway ? 1.23 : 1.2
  const distance = span * framing * Math.max(1, 1.3 / camera.aspect)
  controls.minDistance = span * .2; controls.maxDistance = span * 6
  occlusion?.updateGtaoMaterial({ radius: span * .03, thickness: span * .03, distanceExponent: 1.4, scale: 1 })
  const end = new Vector3(focus.x + viewFrom * distance * (props.path.component ? .26 : cutaway ? .37 : .6), focus.y + distance * (overview ? .64 : cutaway ? .29 : .4), focus.z + viewFrom * distance)
  if (overview && props.hero) {
    // Low over the corner of the site and close enough that the rows read as equipment, the yard behind them.
    const near = span * .5 * Math.max(1, 1.1 / camera.aspect)
    end.set(focus.x + viewFrom * near * .95, focus.y + near * .3, focus.z + viewFrom * near * .55)
    fly(end, focus.clone())
    orbit()
    return
  }
  if (animate) {
    // A part view is drawn open on the side the camera looks from: entering it from the site, come in level through that
    // side, under the roof and never through a wall, aimed at it from the start.
    if (props.path.part && entering) {
      camera.position.copy(end).add(end.clone().sub(focus).setY(0).multiplyScalar(1.6))
      controls.target.copy(focus)
    }
    fly(end, focus.clone())
    return
  }
  cancelAnimationFrame(flight)
  controls.target.copy(focus)
  camera.position.copy(end)
  controls.update(); render()
}
function keyboard(event: KeyboardEvent) {
  if (!controls) return
  const offset = camera.position.clone().sub(controls.target)
  if (event.key === 'Home') place()
  else if (event.key === 'Escape') emit('up')
  else if (event.key === 'Enter' && props.selected !== null) emit('enter', props.selected)
  else if (event.key === 'ContextMenu' || (event.key === 'F10' && event.shiftKey)) {
    const at = props.selected === null ? null : screenOf(props.selected)
    const rect = host.value?.getBoundingClientRect()
    emit('menu', { unit: props.selected, x: at?.x ?? (rect ? rect.width / 2 : 0), y: at?.y ?? (rect ? rect.height / 2 : 0) })
  } else if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
    // Tilt: turn the view about the horizontal axis through the target, within the controls' limits.
    const axis = new Vector3().crossVectors(new Vector3(0, 1, 0), offset).normalize()
    const turned = offset.clone().applyAxisAngle(axis, event.key === 'ArrowUp' ? .1 : -.1)
    const polar = Math.acos(Math.min(1, Math.max(-1, turned.y / turned.length())))
    if (polar > .05 && polar < controls.maxPolarAngle) camera.position.copy(controls.target).add(turned)
  }
  else if (['+', '=', '-'].includes(event.key)) {
    offset.setLength(Math.max(controls.minDistance, Math.min(controls.maxDistance, offset.length() * (event.key === '-' ? 1.22 : .82))))
    camera.position.copy(controls.target).add(offset)
  } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    offset.applyAxisAngle(new Vector3(0, 1, 0), event.key === 'ArrowLeft' ? -.14 : .14)
    camera.position.copy(controls.target).add(offset)
  } else return
  event.preventDefault()
  controls.update(); render()
}

// A click without a drag picks the unit under the pointer. A double click asks to go into it; the view decides whether
// that opens it in place on the site or flies to it. The isolated view of a unit is asked for from the right-click menu.
const ray = new Raycaster()
let down: { x: number; y: number } | null = null
function unitAt(event: MouseEvent) {
  if (!renderer) return null
  const rect = renderer.domElement.getBoundingClientRect()
  ray.setFromCamera(new Vector2(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1), camera)
  const hit = ray.intersectObjects(pickable, false)[0]
  if (!hit) return null
  for (const [key, meshes] of units) if (meshes.includes(hit.object as Mesh)) return key
  return null
}
/** The marked unit of an alarm sign or marked cell under the pointer, in x-ray. */
function markAt(event: MouseEvent) {
  if (!props.xray || !renderer) return null
  const rect = renderer.domElement.getBoundingClientRect()
  ray.setFromCamera(new Vector2(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1), camera)
  const hit = ray.intersectObjects(alarmLayer.children.filter((item) => item.userData.mark), false)[0]
  return (hit?.object.userData.mark as string | undefined) ?? null
}
function pointerDown(event: PointerEvent) { down = { x: event.clientX, y: event.clientY } }
function pointerUp(event: PointerEvent) {
  if (!down || Math.hypot(event.clientX - down.x, event.clientY - down.y) > 5) return
  const mark = markAt(event)
  if (mark !== null) { emit('alarm', mark); return }
  const n = unitAt(event)
  if (n !== props.selected) emit('select', n)
}
function doubleClick(event: MouseEvent) {
  const n = unitAt(event)
  if (n !== null) { emit('enter', n); return }
  // On empty ground the view centres on the point clicked, keeping its angle and distance.
  if (!controls || !renderer) return
  const point = ray.ray.intersectPlane(new Plane(new Vector3(0, 1, 0), 0), new Vector3())
  if (point && point.distanceTo(camera.position) < span * 8) fly(camera.position.clone().add(point.clone().sub(controls.target)), point)
}
function contextMenu(event: MouseEvent) {
  event.preventDefault()
  const n = unitAt(event)
  if (n !== null && n !== props.selected) emit('select', n)
  const rect = host.value!.getBoundingClientRect()
  emit('menu', { unit: n, x: event.clientX - rect.left, y: event.clientY - rect.top })
}
function boundsOf(key: string) {
  const meshes = units.get(key)
  if (!meshes?.length) return null
  const bounds = new Box3()
  for (const mesh of meshes) bounds.expandByObject(mesh)
  return bounds
}
/** Where a unit's centre falls on the canvas, px from its top left. */
function screenOf(key: string) {
  const bounds = boundsOf(key)
  if (!bounds || !renderer) return null
  const at = bounds.getCenter(new Vector3()).project(camera)
  const { clientWidth: w, clientHeight: h } = renderer.domElement
  return { x: ((at.x + 1) / 2) * w, y: ((1 - at.y) / 2) * h }
}
/** The pinned transformers' tops on the canvas while the whole site is in view, px from its top left. */
let lastPins = ''
function pinsNow() {
  const out: Record<number, { x: number; y: number }> = {}
  if (levelOf(props.path) === 'site' && !props.isolated && renderer) {
    const { clientWidth: w, clientHeight: h } = renderer.domElement
    for (const n of props.pinned ?? []) {
      const bounds = boundsOf(`trafo:${n}`)
      if (!bounds) continue
      const top = bounds.getCenter(new Vector3()).setY(bounds.max.y).project(camera)
      if (top.z < 1 && Math.abs(top.x) <= 1 && Math.abs(top.y) <= 1) out[n] = { x: ((top.x + 1) / 2) * w, y: ((1 - top.y) / 2) * h }
    }
  }
  // Only a move worth a pixel is sent, so a still scene sends nothing.
  const key = JSON.stringify(Object.entries(out).map(([n, p]) => [n, Math.round(p.x), Math.round(p.y)]))
  if (key === lastPins) return null
  lastPins = key
  return out
}
/** Fly the camera to a unit, keeping the direction it looks from, a little from above. */
let flight = 0
// The transformers and the substation rooms open on the road side, and fire walls stand between oil transformers, so
// the camera comes to them from the road. Door-mounted air conditioners sit on a container's end wall, so the camera
// comes to them from outside that end.
const ROAD_SIDE = new Vector3(1, .7, .45).normalize()
function sideOf(key: string) {
  if (levelOf(props.path) !== 'site') return undefined
  if (/^(trafo|mv|aux|scada):/.test(key)) return ROAD_SIDE.clone()
  const { kind, n } = parseKey(key), unit = boundsOf(key), block = boundsOf(`block:${n}`)
  if (kind !== 'hvac' || props.plant.hvac.kind !== 'air' || !unit || !block) return undefined
  const out = unit.getCenter(new Vector3()).sub(block.getCenter(new Vector3())).setY(0).normalize()
  return out.add(new Vector3(out.z * .5, .75, -out.x * .5)).normalize()
}
/** Fly to a unit where it stands; false when this view does not draw it. */
function flyTo(key: string) {
  const bounds = boundsOf(key)
  if (bounds) flyToBounds(bounds, undefined, undefined, sideOf(key))
  return !!bounds
}
/** Fly to a unit with its alarm sign and tag above it in view; false when this view does not draw it. */
/** Fly to a unit and its alarm sign; `also` lists more units (with their signs) the view stands back far enough to hold. */
function flyToAlarm(key: string, also: string[] = []) {
  const bounds = boundsOf(key)
  if (!bounds) return false
  const context = bounds.clone()
  for (const other of also) {
    const box = boundsOf(other)
    if (box) context.union(box)
  }
  for (const item of alarmLayer.children) {
    if (item.userData.mark !== key && !also.includes(item.userData.mark)) continue
    const half = Math.max(item.scale.x, item.scale.y) / 2
    context.expandByPoint(item.position.clone().addScalar(half)).expandByPoint(item.position.clone().subScalar(half))
  }
  flyToBounds(bounds, undefined, context, sideOf(key))
  return true
}
/**
 * Fly to a box; with `context`, stand back as far as that larger box needs, still aiming at the first. With `block`, the bounds of the container it sits in, look at it square to the container's long side it
 * is on (the open side of a rack bay) and from above, so the door standing open beside it stays out of the way;
 * otherwise, with `look`, from that side, or from where the camera already looks.
 */
function flyToBounds(bounds: Box3 | null, block?: Box3, context?: Box3 | null, look?: Vector3) {
  if (!bounds || !controls) return
  const centre = bounds.getCenter(new Vector3())
  if (context) bounds = bounds.clone().union(context)
  const size = bounds.getSize(new Vector3()).length()
  const distance = Math.max(size * (props.path.component ? 1.79 * Math.max(1, 1 / camera.aspect) : 1.5), .6)
  let from = look ?? camera.position.clone().sub(controls.target).normalize()
  if (look) from.normalize()
  else if (block) {
    const middle = block.getCenter(new Vector3()), extent = block.getSize(new Vector3())
    from = extent.x < extent.z ? new Vector3(Math.sign(centre.x - middle.x) || 1, 0, 0) : new Vector3(0, 0, Math.sign(centre.z - middle.z) || 1)
    // A little toward the latch side: doors hang on the left of their bay, seen from outside.
    from.applyAxisAngle(up, .55).setY(.7).normalize()
  } else if (from.y < .35) { from.y = .35; from.normalize() }
  controls.minDistance = Math.min(span * .2, distance * .4)
  const r = Math.max(.02, size * .06)
  occlusion?.updateGtaoMaterial({ radius: r, thickness: r, distanceExponent: 1.4, scale: 1 })
  fly(centre.clone().add(from.multiplyScalar(distance)), centre)
}
function fly(end: Vector3, centre: Vector3) {
  if (!controls) return
  const start = camera.position.clone(), aim = controls.target.clone()
  cancelAnimationFrame(flight)
  const ms = still ? 0 : props.glide ? 2000 : 650, t0 = performance.now()
  const step = (time: number) => {
    const k = ms ? Math.max(0, Math.min(1, (time - t0) / ms)) : 1
    const ease = k * k * (3 - 2 * k)
    camera.position.lerpVectors(start, end, ease)
    controls!.target.lerpVectors(aim, centre, ease)
    controls!.update()
    if (k < 1) flight = requestAnimationFrame(step)
  }
  flight = requestAnimationFrame(step)
}
// The hero view turns slowly about the site's centre until it is left, touched or another view opens.
let orbiting = 0
function stopOrbit() { cancelAnimationFrame(orbiting); orbiting = 0 }
function orbit() {
  stopOrbit()
  if (still || !controls) return
  let last = performance.now() + 2100
  const step = (time: number) => {
    if (!controls || !props.hero || levelOf(props.path) !== 'site') { orbiting = 0; return }
    const dt = Math.max(0, time - last) / 1000
    last = Math.max(last, time)
    if (dt) {
      const offset = camera.position.clone().sub(controls.target).applyAxisAngle(up, dt * .045)
      camera.position.copy(controls.target).add(offset)
      controls.update()
    }
    orbiting = requestAnimationFrame(step)
  }
  orbiting = requestAnimationFrame(step)
}
/** Panning stays around the plant: the target may not wander further than a span and a half from the view's centre. */
function keepNear() {
  if (!controls) return
  const limit = span * 1.5, target = controls.target
  const dx = Math.min(focus.x + limit, Math.max(focus.x - limit, target.x)) - target.x
  const dz = Math.min(focus.z + limit, Math.max(focus.z - limit, target.z)) - target.z
  if (dx || dz) { target.x += dx; target.z += dz; camera.position.x += dx; camera.position.z += dz }
}
defineExpose({ flyTo, flyToAlarm, holdCamera, frame, playBuild })
function pointerMove(event: PointerEvent) {
  if (event.buttons || !renderer) return
  if (markAt(event) !== null) { renderer.domElement.style.cursor = 'pointer'; return }
  const key = unitAt(event)
  if (key === hovered) return
  hovered = key
  renderer.domElement.style.cursor = key ? 'pointer' : ''
  showLabels(); render()
}
function lost(event: Event) { event.preventDefault(); emit('failure') }

function gradient(...stops: string[]) {
  const sheet = document.createElement('canvas')
  sheet.width = 4; sheet.height = 256
  const ctx = sheet.getContext('2d')!
  const fade = ctx.createLinearGradient(0, 0, 0, 256)
  stops.forEach((tone, i) => { fade.addColorStop(i / (stops.length - 1), tone) })
  ctx.fillStyle = fade; ctx.fillRect(0, 0, 4, 256)
  const texture = new CanvasTexture(sheet)
  texture.colorSpace = SRGBColorSpace
  return texture
}

// Daylight reflections: a soft blue dome, a warm ground and one bright panel on the sun side.
function daylight(gl: WebGLRenderer) {
  const room = new Scene(), dome = new SphereGeometry(40, 24, 12), points = dome.attributes.position, tones: number[] = []
  const top = new Color('#dce8f6'), horizon = new Color('#c4d3e3'), floor = new Color('#8f8573'), tone = new Color()
  for (let i = 0; i < points.count; i++) {
    const y = points.getY(i) / 40
    if (y > 0) tone.copy(horizon).lerp(top, Math.min(1, y * 1.6))
    else tone.copy(horizon).lerp(floor, Math.min(1, -y * 3))
    tones.push(tone.r, tone.g, tone.b)
  }
  dome.setAttribute('color', new Float32BufferAttribute(tones, 3))
  const sky = new MeshBasicMaterial({ vertexColors: true, side: BackSide }), white = new MeshBasicMaterial({ color: '#ffffff', side: DoubleSide })
  const panel = new Mesh(new PlaneGeometry(30, 12), white)
  panel.position.set(-11, 28, 12); panel.lookAt(0, 0, 0)
  room.add(new Mesh(dome, sky), panel)
  const generator = new PMREMGenerator(gl), target = generator.fromScene(room, .04)
  generator.dispose(); dome.dispose(); panel.geometry.dispose(); sky.dispose(); white.dispose()
  return target
}

onMounted(() => {
  const el = host.value!
  try {
    renderer = new WebGLRenderer({ antialias: true, powerPreference: 'low-power' })
    renderer.setPixelRatio(Math.min(devicePixelRatio, 1.6))
    renderer.toneMapping = ACESFilmicToneMapping
    renderer.toneMappingExposure = 1
    renderer.shadowMap.enabled = true
    renderer.shadowMap.type = PCFSoftShadowMap
    renderer.localClippingEnabled = true
    renderer.domElement.addEventListener('webglcontextlost', lost)
    renderer.domElement.addEventListener('pointerdown', pointerDown)
    renderer.domElement.addEventListener('pointerup', pointerUp)
    renderer.domElement.addEventListener('dblclick', doubleClick)
    renderer.domElement.addEventListener('contextmenu', contextMenu)
    renderer.domElement.addEventListener('pointermove', pointerMove)
    el.append(renderer.domElement)
    backdrops = { sky: gradient('#6e9cc2', '#a7c7df', '#c7dce9', '#dbe6eb'), studio: gradient('#eef1f3', '#b4bec5') }
    const generator = new PMREMGenerator(renderer), room = new RoomEnvironment()
    environment = generator.fromScene(room, .04)
    scene.environment = environment.texture
    scene.environmentIntensity = .45
    skyLight = daylight(renderer)
    room.dispose(); generator.dispose()
    try {
      // Ambient occlusion darkens corners and contact lines, which is what makes the geometry read as solid.
      composer = new EffectComposer(renderer)
      composer.addPass(new RenderPass(scene, camera))
      occlusion = new SceneOcclusion(scene, camera, 1, 1)
      occlusion.blendIntensity = .55
      composer.addPass(occlusion)
      // Glow for the x-ray edges and lights; off otherwise.
      bloom = new UnrealBloomPass(new Vector2(256, 256), .24, .32, .55)
      bloom.enabled = false
      composer.addPass(bloom)
      composer.addPass(new OutputPass())
      // The compositor renders offscreen, so canvas MSAA alone cannot smooth its edges.
      antialias = new ShaderPass(FXAAShader)
      composer.addPass(antialias)
    } catch { composer = undefined; occlusion = undefined }
    sun.castShadow = true
    sun.shadow.mapSize.set(2048, 2048); sun.shadow.normalBias = .03; sun.shadow.radius = 3
    scene.add(new HemisphereLight('#ffffff', '#8a7a64', 1.05), sun, sun.target, fill, fill.target, rim, rim.target, site, alarmLayer, heatLayer)
    controls = new OrbitControls(camera, renderer.domElement)
    controls.maxPolarAngle = Math.PI * .47
    controls.enableDamping = false
    // Left button moves over the site (along the ground), the middle button turns the view, the wheel zooms toward
    // the pointer; the right button is left for the unit menu.
    controls.mouseButtons = { LEFT: MOUSE.PAN, MIDDLE: MOUSE.ROTATE, RIGHT: null }
    controls.touches = { ONE: TOUCH.PAN, TWO: TOUCH.DOLLY_ROTATE }
    controls.screenSpacePanning = false
    controls.zoomToCursor = true
    controls.addEventListener('change', () => { keepNear(); render() })
    controls.addEventListener('start', stopOrbit)
    const fit = () => {
      const { clientWidth: w, clientHeight: h } = el
      if (!w || !h || !renderer) return
      renderer.setSize(w, h); composer?.setPixelRatio(renderer.getPixelRatio()); composer?.setSize(w, h)
      const pixels = renderer.getDrawingBufferSize(new Vector2())
      antialias?.uniforms.resolution.value.set(1 / pixels.x, 1 / pixels.y)
      camera.aspect = w / h; camera.updateProjectionMatrix(); render()
    }
    fit(); build()
    resize = new ResizeObserver(fit); resize.observe(el)
  } catch (error) { console.error('3B sahne açılamadı', error); emit('failure') }
})
watch(() => JSON.stringify(props.pinned ?? []), () => { lastPins = ''; render() })
watch(() => [props.path.part, props.path.component, props.path.block, props.path.rack, props.path.module, props.path.cell, props.isolated, props.blocks,
  JSON.stringify(layout()), transformersOf(props.plant), props.plant.transformer.kind], build)
watch(() => props.selected, () => { outline(); showLabels(); render() })
watch(() => props.separation, () => {
  if (!assemblies.length) return
  separate(); showLabels(); outline(); render()
})
watch(() => props.recenter, () => place(true))
// Inside the site the closed containers draw their racks only in x-ray: the site is built again as it comes on, and
// after the sweep as it goes off. Elsewhere only the outline changes.
const siteBuilt = () => { const level = levelOf(props.path); return level === 'site' || (!props.isolated && CHAIN_LEVELS.includes(level)) }
watch(() => !!props.xray, (on) => {
  if (on && siteBuilt()) build()
  else outline()
  sweepXray(on, on || !siteBuilt() ? undefined : build)
  alarmMarks()
})
watch(() => JSON.stringify(props.faultsAt ?? []), () => { if (xrayShown) tintXray(); alarmMarks(); render() })
watch(() => props.heatOf, heatGlow)
watch(() => [props.flow, props.soc, props.heat, props.tempOf, JSON.stringify(props.faults), props.showFlow, props.power], paintState)
watch(() => JSON.stringify([props.marks, props.notes ?? {}]), () => { alarmMarks(); animate() })
onBeforeUnmount(() => { stopOrbit();
  resize?.disconnect(); controls?.dispose(); cancelAnimationFrame(paint); cancelAnimationFrame(flight)
  clear()
  clearMarks(); clearHeat()
  for (const material of heatMaterials) material.dispose()
  flameTexture?.dispose()
  for (const material of [...sharedMaterials(), ...labelMaterials.values(), ...materials.values()]) { material.map?.dispose(); material.dispose() }
  for (const texture of textures.values()) texture.dispose()
  for (const geometry of [...shapes.values(), ...edgeShapes.values()]) geometry.dispose()
  materials.clear(); textures.clear(); shapes.clear(); sharedShapes.clear(); edgeShapes.clear()
  xrayPick.dispose(); xrayPickGlow.dispose()
  for (const texture of signs.values()) texture.dispose()
  backdrops?.sky.dispose(); backdrops?.studio.dispose(); environment?.dispose(); skyLight?.dispose()
  const canvas = renderer?.domElement
  canvas?.removeEventListener('webglcontextlost', lost)
  canvas?.removeEventListener('pointerdown', pointerDown)
  canvas?.removeEventListener('pointerup', pointerUp)
  canvas?.removeEventListener('dblclick', doubleClick)
  canvas?.removeEventListener('contextmenu', contextMenu)
  canvas?.removeEventListener('pointermove', pointerMove)
  antialias?.dispose(); occlusion?.dispose(); bloom?.dispose(); composer?.dispose(); for (const material of edgeMaterials()) material.dispose()
  xrayBody.dispose()
  renderer?.dispose(); renderer?.forceContextLoss(); renderer = undefined
})
</script>

<template>
  <!-- biome-ignore lint/a11y/noNoninteractiveTabindex: the 3D view is driven from the keyboard -->
  <div ref="host" class="battery-scene" role="application" tabindex="0"
    :aria-label="t('3B batarya görünümü. Sol tuşla sahada gezinin, orta tuşla açıyı çevirin, tekerlekle yakınlaştırın. Oklarla da döndürüp eğebilir, artı ve eksiyle yakınlaşabilirsiniz. Tıklayarak seçin; çift tıklayarak ya da Enter ile birime yaklaşın. Sağ tık ya da menü tuşu birim menüsünü açar (izole görünüm oradan). Esc geri çıkar.')"
    @keydown="keyboard" />
</template>
<style scoped>
.battery-scene { position:absolute; inset:0; touch-action:none; }
.battery-scene :deep(canvas) { display:block; width:100%; height:100%; }
</style>
