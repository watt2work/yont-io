import { accessSurfaces, grade, gradedGround } from './graded-site'
import { inverterMounts } from './inverter-mounts'
import { ModuleHardware, moduleSurface } from './module-detail'
import { countryside } from './countryside'
import { gridConnectionExterior } from './grid-exterior'
import * as THREE from 'three'
import { glassEnvironment, groundSurface, inverterConcrete, inverterFace, serviceRoadMaterial } from './site-surfaces'
import { stationExterior } from './station-exterior'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { locate, type Plant, structureRange, type Unit } from '../1-equipment'
import { type CableKind, cablesAt, layoutOf, type Place, placeOf, SITE, type SiteLayout, sunAt, trackerAngleDeg } from '../2-site'
import type { Severity } from '../3-calc'

// Layer 4 · Scene. The plant drawn in 3D from its layout. Trackers turn with the sun; a unit can be selected and
// alarms are painted over the modules behind their unit, and over the cables they put in question. The scene keeps no
// plant data of its own.
/** A colour for the modules behind a unit. */
export type Heat = { id: string; color: number }
export type Mark = { id: string; severity: Severity; cables?: readonly CableKind[] }
/** Where a pinned unit shows on the canvas, in pixels from its top left; the page draws the pin there. */
export type PinPlace = { id: string; x: number; y: number }

const RAD = Math.PI / 180
const SEVERITY_COLOR: Record<Severity, number> = { critical: 0xff2b2b, major: 0xff7a1a, minor: 0xffc21a, info: 0x3a9bff }
const SEVERITY_RANK: Record<Severity, number> = { info: 0, minor: 1, major: 2, critical: 3 }
const SELECT_COLOR = 0x35e0ff
const CABLE_WIDTH: Record<CableKind, number> = { dc: 0.22, ac: 0.38, mv: 0.52 }
const CABLE_Y: Record<CableKind, number> = { dc: 0.08, ac: 0.1, mv: 0.12 }
const TRACKER_HEIGHT = 2.2
const TABLE_LOW = 0.8

type Fly = { start: number; from: THREE.Vector3; to: THREE.Vector3; fromTarget: THREE.Vector3; toTarget: THREE.Vector3 }

export class SiteScene {
  private renderer: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private siteBounds = new THREE.Vector4()
  private ground = groundSurface(this.siteBounds)
  private skyMap: THREE.Texture
  private environment: THREE.WebGLRenderTarget
  private camera = new THREE.PerspectiveCamera(40, 1, 1, 14_000)
  private controls: OrbitControls
  private sunLight = new THREE.DirectionalLight(0xfff4e0, 1.6)
  private sky = new THREE.HemisphereLight(0xcfe6ff, 0x6b7a55, 0.9)
  private content = new THREE.Group()
  private plant: Plant | null = null
  private layout: SiteLayout | null = null
  private moduleHardware: ModuleHardware | null = null
  private panels: THREE.InstancedMesh | null = null
  private alarmOverlay: THREE.InstancedMesh | null = null
  private selectOverlay: THREE.InstancedMesh | null = null
  private heatOverlay: THREE.InstancedMesh | null = null
  private heat: Heat[] | null = null
  private pickables: THREE.Object3D[] = []
  private idOf = new Map<THREE.Object3D, (instance: number) => string>()
  private labels: THREE.Sprite[] = []
  private helpers = new THREE.Group()
  private marks: Mark[] = []
  private pins: string[] = []
  private selected: string | null = null
  private angleDeg = 0
  private extent = 800
  private lightDirection = new THREE.Vector3()
  private lastTargetZ = 0
  private dummy = new THREE.Object3D()
  private raycaster = new THREE.Raycaster()
  private fly: Fly | null = null
  private dirty = true
  private frame = 0
  private down: { x: number; y: number } | null = null
  private observer: ResizeObserver
  private bound: { down: (e: PointerEvent) => void; up: (e: PointerEvent) => void }

  /** Called with the address of the unit the reader clicked. */
  onEnter: (id: string) => void = () => {}
  private enter = (event: MouseEvent) => this.pick(event, true)
  onPick: (id: string) => void = () => {}
  /** Called with the address under a right click and the pointer's position in the canvas, in pixels. */
  onMenu: (id: string, x: number, y: number) => void = () => {}
  /** Called whenever the view changes, with where each pinned unit shows (those off the canvas left out). */
  onPins: (places: PinPlace[]) => void = () => {}

  constructor(private canvas: HTMLCanvasElement) {
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true })
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    this.scene.add(this.sky, this.sunLight, this.sunLight.target, this.content, this.helpers)
    this.sunLight.castShadow = true
    this.sunLight.shadow.mapSize.set(4096, 4096)
    this.sunLight.shadow.bias = -0.0004
    this.sunLight.shadow.normalBias = 0.4
    this.scene.add(this.ground)
    const radiance = glassEnvironment(this.renderer)
    this.skyMap = radiance.map
    this.scene.background = this.skyMap
    this.environment = radiance.environment
    this.scene.environment = this.environment.texture

    this.controls = new OrbitControls(this.camera, canvas)
    // Left drag moves across the ground, middle or right drag turns, the wheel zooms.
    this.controls.mouseButtons = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.ROTATE, RIGHT: THREE.MOUSE.ROTATE }
    this.controls.screenSpacePanning = false
    this.controls.maxPolarAngle = Math.PI * 0.49
    this.controls.minDistance = 8
    this.controls.maxDistance = 6000
    this.controls.addEventListener('change', () => {
      if (this.down && !this.fly) {
        const rise = grade(this.controls.target.z - this.lastTargetZ)
        this.controls.target.y += rise
        this.camera.position.y += rise
      }
      this.lastTargetZ = this.controls.target.z
      this.dirty = true
    })

    this.bound = {
      down: (e) => {
        this.down = { x: e.clientX, y: e.clientY }
        this.fly = null
      },
      up: (e) => {
        const start = this.down
        this.down = null
        if (!start || Math.hypot(e.clientX - start.x, e.clientY - start.y) >= 5) return
        // A drag with the right button turns the view; only a still right click opens the menu.
        if (e.button === 0) this.pick(e)
        else if (e.button === 2) this.pick(e, false, true)
      },
    }
    canvas.addEventListener('dblclick', this.enter)
    canvas.addEventListener('pointerdown', this.bound.down)
    canvas.addEventListener('pointerup', this.bound.up)
    this.observer = new ResizeObserver(() => this.resize())
    this.observer.observe(canvas.parentElement ?? canvas)
    this.resize()
    this.loop()
  }

  // ---- public ----

  setPlant(plant: Plant, keepView = false) {
    this.plant = plant
    this.layout = layoutOf(plant)
    this.build()
    this.setAngleFromSun()
    this.refreshHighlights()
    this.dirty = true
    if (!keepView) this.view('site', false)
  }

  /** Date (YYYY-MM-DD) and local solar time in hours. */
  setSun(date: string, hour: number) {
    this.sunState = { date, hour }
    this.applySun()
  }

  /** Tracker angle now, in degrees (positive towards the east); 0 for a fixed plant. */
  get trackerAngle() {
    return this.angleDeg
  }

  select(id: string | null, fly = false) {
    this.selected = id
    this.refreshHighlights()
    if (fly && id && this.plant && this.layout) {
      const unit = locate(this.plant, id)
      if (unit?.type === 'station') this.flyTo({ ...this.layout.stations[unit.station - 1].pad, r: 9 }, false, true, true)
      else if (unit?.type === 'inverter') {
        const inverter = this.layout.inverters.find(item => item.id === id)
        if (inverter) this.flyTo({ ...inverter.box, r: 2 }, false, true, true)
      }
      else if (unit) this.flyTo(placeOf(this.layout, this.plant, unit), false, true, false, true)
    }
  }

  setMarks(marks: Mark[]) {
    this.marks = marks
    this.refreshHighlights()
  }

  /** Units to pin: a station or an inverter (a string pins its inverter). Their places come back through `onPins`. */
  setPins(ids: string[]) {
    this.pins = ids
    this.dirty = true
  }

  /** Colours the modules behind each unit (an inverter, say) by a measure, under the alarm colours. Null clears it. */
  setHeat(heat: Heat[] | null) {
    this.heat = heat
    this.refreshHighlights()
  }

  /** `field`: the opening view, beside an inverter and a little above the rows, so its pad and the rows behind it show. */
  view(kind: 'site' | 'top' | 'eye' | 'field', animate = true) {
    if (!this.layout) return
    if (kind === 'eye' || kind === 'field') {
      const parts = this.selected?.split('.') ?? []
      const address = parts.slice(0,2).join('.')
      const patch = this.layout.inverters.find(item => item.id === address)
        ?? this.layout.inverters.find(item => item.id.split('.')[0] === parts[0])
        ?? this.layout.inverters[0]
      const lane = patch.rect.z + patch.rect.d / 2 + 2
      const inward = patch.box.x < this.layout.fence.x ? 1 : -1
      const { x, z } = patch.box
      const field = kind === 'field'
      const to = field ? new THREE.Vector3(x + inward*11, grade(z + 9) + 6.6, z + 9) : new THREE.Vector3(x - inward*5.8, grade(lane) + 1.7, lane)
      const toTarget = field ? new THREE.Vector3(x + inward*2.2, grade(z) + 1.16, z) : new THREE.Vector3(x + inward*3, grade(z) + 1.18, z - 3)
      if (!animate) {
        this.camera.position.copy(to)
        this.controls.target.copy(toTarget)
        this.controls.update()
        this.dirty = true
        return
      }
      this.fly = { start: performance.now(), from: this.camera.position.clone(), to, fromTarget: this.controls.target.clone(), toTarget }
      return
    }
    const place = placeOf(this.layout, this.plant as Plant, { type: 'plant' })
    this.flyTo({ ...place, r: place.r * 1.1 }, kind === 'top', animate)
  }

  /** A point just above a unit, for its pin: the station's pad or the inverter's box. */
  private anchorOf(id: string, far: boolean): THREE.Vector3 | null {
    if (!this.plant || !this.layout) return null
    const unit = locate(this.plant, id)
    if (unit?.type === 'station') {
      const pad = this.layout.stations[unit.station - 1]?.pad
      // From afar at the height of the station's label (the pin goes just above it, so the name stays readable); close
      // up, where the label is hidden, just over the roof.
      return pad ? new THREE.Vector3(pad.x, grade(pad.z) + (far ? 5.7 : 3.4), pad.z) : null
    }
    if (unit?.type === 'inverter' || unit?.type === 'string') {
      const address = id.split('.').slice(0, 2).join('.')
      const box = this.layout.inverters.find((item) => item.id === address)?.box
      return box ? new THREE.Vector3(box.x, grade(box.z) + 2.4, box.z) : null
    }
    return null
  }

  dispose() {
    cancelAnimationFrame(this.frame)
    this.observer.disconnect()
    this.canvas.removeEventListener('dblclick', this.enter)
    this.canvas.removeEventListener('pointerdown', this.bound.down)
    this.canvas.removeEventListener('pointerup', this.bound.up)
    this.controls.dispose()
    this.clearContent()
    this.ground.material.map?.dispose()
    this.ground.material.detailMap.dispose()
    this.ground.material.dispose()
    this.ground.geometry.dispose()
    this.skyMap.dispose()
    this.environment.dispose()
    this.renderer.dispose()
  }

  // ---- building ----

  private sunState = { date: '2026-06-21', hour: 12 }

  private clearContent() {
    for (const group of [this.content, this.helpers]) {
      group.traverse((object) => {
        const mesh = object as THREE.Mesh
        mesh.geometry?.dispose()
        const material = mesh.material
        for (const m of Array.isArray(material) ? material : material ? [material] : []) {
          ;(m as THREE.MeshStandardMaterial).map?.dispose()
          m.dispose()
        }
      })
      group.clear()
    }
    this.moduleHardware = null
    this.pickables = []
    this.idOf.clear()
    this.labels = []
    this.panels = this.alarmOverlay = this.selectOverlay = this.heatOverlay = null
  }

  private build() {
    const plant = this.plant
    const layout = this.layout
    if (!plant || !layout) return
    this.clearContent()
    const { shape } = layout
    const tracker = plant.structure.kind === 'tracker'
    const count = layout.structures.length

    // Modules.
    const aluminium = new THREE.MeshStandardMaterial({color:0xbac4c7,metalness:.62,roughness:.42})
    const backsheet = new THREE.MeshStandardMaterial({map:moduleSurface(plant,true),alphaTest:.45,roughness:.56})
    const panels = new THREE.InstancedMesh(
      new THREE.BoxGeometry(1, 1, 1),
      [aluminium, aluminium, new THREE.MeshPhysicalMaterial({ map: moduleSurface(plant), alphaTest: .45, roughness: .34, metalness: .12, clearcoat: .85, clearcoatRoughness: .16 }), backsheet, aluminium, aluminium],
      count,
    )
    panels.castShadow = panels.receiveShadow = true
    this.panels = panels
    this.moduleHardware = new ModuleHardware(plant, layout)
    this.content.add(panels, this.moduleHardware.mesh)
    this.pickables.push(panels)
    this.idOf.set(panels, (i) => layout.structureIds[i])

    // Posts under the structures (static).
    const postsPer = tracker ? 3 : 5
    const posts = new THREE.InstancedMesh(new THREE.BoxGeometry(0.14, 1, 0.14), new THREE.MeshStandardMaterial({ color: 0x9aa0a5, metalness: 0.5, roughness: 0.5 }), count * postsPer)
    posts.castShadow = true
    let k = 0
    for (const at of layout.structures) {
      const height = tracker ? TRACKER_HEIGHT - 0.1 : TABLE_LOW + shape.rise / 2
      for (let p = 0; p < postsPer; p++) {
        const along = (p / (postsPer - 1) - 0.5) * 0.8
        const z = tracker ? at.z + along * shape.d : at.z
        const base = grade(z) - .03, cap = grade(at.z) + height
        this.dummy.position.set(tracker ? at.x : at.x + along * shape.w, (base + cap) / 2, z)
        this.dummy.rotation.set(0, 0, 0)
        this.dummy.scale.set(1, cap - base, 1)
        this.dummy.updateMatrix()
        posts.setMatrixAt(k++, this.dummy.matrix)
      }
    }
    const carriers = new THREE.InstancedMesh(new THREE.BoxGeometry(), posts.material, count)
    for (const [i, at] of layout.structures.entries()) {
      this.dummy.position.set(at.x, grade(at.z) + (tracker ? TRACKER_HEIGHT - .105 : TABLE_LOW + shape.rise / 2 - .095), at.z)
      this.dummy.scale.set(tracker ? .15 : shape.w, .15, tracker ? shape.d : .15)
      this.dummy.updateMatrix()
      carriers.setMatrixAt(i, this.dummy.matrix)
    }
    carriers.castShadow = true
    this.content.add(posts, carriers)

    // Overlays: alarm colours and selection, drawn over the modules.
    const overlayMaterial = () => new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.6, depthWrite: false })
    this.alarmOverlay = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), overlayMaterial(), count)
    this.selectOverlay = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), overlayMaterial(), count)
    this.heatOverlay = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), overlayMaterial(), count)
    for (const overlay of [this.heatOverlay, this.alarmOverlay, this.selectOverlay]) {
      overlay.count = 0
      overlay.renderOrder = 2
      overlay.frustumCulled = false
      this.content.add(overlay)
    }

    // Inverters: a pad on the ground and the unit on a post.
    const padGeometry = new THREE.BoxGeometry(2.35, .14, 2.45)
    padGeometry.translate(0, 0, .3)
    const pads = new THREE.InstancedMesh(padGeometry, inverterConcrete(), layout.inverters.length)
    pads.receiveShadow = true
    const enclosure = new THREE.MeshStandardMaterial({ color: 0xcdd4d2, roughness: .58, metalness: .2 })
    const units = new THREE.InstancedMesh(new THREE.BoxGeometry(1.05, .7, .37), [enclosure,enclosure,enclosure,enclosure,inverterFace(),enclosure], layout.inverters.length)
    units.castShadow = true
    layout.inverters.forEach((inverter, i) => {
      this.dummy.rotation.set(0, 0, 0)
      this.dummy.scale.set(1, 1, 1)
      this.dummy.position.set(inverter.box.x, grade(inverter.box.z) + .015, inverter.box.z)
      this.dummy.updateMatrix()
      pads.setMatrixAt(i, this.dummy.matrix)
      this.dummy.position.set(inverter.box.x, grade(inverter.box.z) + 1.2, inverter.box.z)
      this.dummy.updateMatrix()
      units.setMatrixAt(i, this.dummy.matrix)
    })
    // Shared hardware keeps distant inverter racks inexpensive to draw.
    const hardware = new THREE.InstancedMesh(new THREE.BoxGeometry(), new THREE.MeshStandardMaterial({ color: 0x46565e, metalness: .38, roughness: .52 }), layout.inverters.length * 8)
    layout.inverters.forEach(({ box }, i) => {
      for (let j = 0; j < 8; j++) {
        const post = j < 2
        this.dummy.position.set(box.x + (post ? (j - .5) * .72 : .19), grade(box.z) + (post ? .65 : 1.08 + (j - 2) * .046), box.z + (post ? -.13 : .19))
        this.dummy.scale.set(post ? .06 : .43, post ? 1.18 : .018, post ? .075 : .012)
        this.dummy.updateMatrix()
        hardware.setMatrixAt(i * 8 + j, this.dummy.matrix)
      }
    })
    this.dummy.scale.set(1, 1, 1)
    hardware.castShadow = true
    // Only the short protected drops between the inverter and its buried routes are exposed.
    const ducts = new THREE.InstancedMesh(new THREE.CylinderGeometry(1, 1, 1, 10), new THREE.MeshStandardMaterial({ color: 0x34393a, roughness: .84 }), layout.inverters.length * 2)
    layout.inverters.forEach(({ box }, i) => {
      for (let side = 0; side < 2; side++) {
        const radius = side === 0 ? .045 : .06
        this.dummy.position.set(box.x + (side - .5) * .44, grade(box.z) + .445, box.z)
        this.dummy.scale.set(radius, .83, radius)
        this.dummy.updateMatrix()
        ducts.setMatrixAt(2 * i + side, this.dummy.matrix)
      }
    })
    this.dummy.scale.set(1, 1, 1)
    this.content.add(pads, units, hardware, ducts, inverterMounts(layout))
    for (const mesh of [pads, units]) {
      this.pickables.push(mesh)
      this.idOf.set(mesh, (i) => layout.inverters[i].id)
    }

    // Tracker controllers.
    const controllers = layout.stations.flatMap((s) => s.controllers)
    if (controllers.length) {
      const boxes = new THREE.InstancedMesh(new THREE.BoxGeometry(0.54, 0.72, 0.27), new THREE.MeshStandardMaterial({ color: 0x99a5a1, roughness: 0.6 }), controllers.length)
      const posts = new THREE.InstancedMesh(new THREE.BoxGeometry(.08, 1.48, .08), new THREE.MeshStandardMaterial({color: 0x6d7777}), controllers.length)
      controllers.forEach((c, i) => {
        this.dummy.position.set(c.x, grade(c.z) + 1.3, c.z)
        this.dummy.updateMatrix()
        boxes.setMatrixAt(i, this.dummy.matrix)
        this.dummy.position.set(c.x, grade(c.z) + .74, c.z - .15)
        this.dummy.updateMatrix()
        posts.setMatrixAt(i, this.dummy.matrix)
      })
      boxes.castShadow = true
      this.content.add(boxes, posts)
      this.pickables.push(boxes)
      this.idOf.set(boxes, (i) => controllers[i].id)
    }

    // MV stations.
    const white = new THREE.MeshStandardMaterial({ color: 0xe8eaea, roughness: 0.6 })
    const grey = new THREE.MeshStandardMaterial({ color: 0x6c7378, roughness: 0.6 })
    const box = (w: number, h: number, d: number, material: THREE.Material, x: number, y: number, z: number) => {
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material)
      mesh.position.set(x, y, z)
      mesh.castShadow = mesh.receiveShadow = true
      return mesh
    }
    const exterior = stationExterior()
    for (const station of layout.stations) {
      const group = new THREE.Group()
      group.userData.id = station.id
      group.position.set(station.pad.x, grade(station.pad.z), station.pad.z)
      group.add(exterior.clone())
      const plateCanvas = document.createElement('canvas')
      plateCanvas.width = 512
      plateCanvas.height = 80
      const ink = plateCanvas.getContext('2d')
      if (ink) {
        ink.fillStyle = '#203238'
        ink.fillRect(0, 0, 512, 80)
        ink.fillStyle = '#f0f5ef'
        ink.font = '600 39px monospace'
        ink.textAlign = 'center'
        ink.fillText(station.id + '  ' + plant.transformer.hvKV + ' kV', 256, 54)
      }
      const map = new THREE.CanvasTexture(plateCanvas)
      map.colorSpace = THREE.SRGBColorSpace
      const plate = new THREE.Mesh(new THREE.PlaneGeometry(2.15, .34), new THREE.MeshBasicMaterial({map}))
      plate.position.set(4.1, 2.72, 1.18)
      group.add(plate)
      this.content.add(group)
      this.pickables.push(group)
      this.labels.push(this.makeLabel(station.id, station.pad.x, 5.7, station.pad.z))
    }

    // Weather stations.
    for (const met of layout.weather) {
      const group = new THREE.Group()
      group.userData.id = met.id
      group.position.set(met.x, grade(met.z), met.z)
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 3.2, 8), grey)
      pole.position.y = 1.6
      group.add(pole, box(0.6, 0.35, 0.05, new THREE.MeshStandardMaterial({ color: 0x1b3f73 }), 0, 3.0, 0.1), box(0.3, 0.3, 0.3, white, 0.5, 2.6, 0))
      this.content.add(group)
      this.pickables.push(group)
      this.labels.push(this.makeLabel(met.id, met.x, 10, met.z))
    }

    // Grid connection.
    const poi = new THREE.Group()
    poi.userData.id = 'PLANT'
    poi.position.set(layout.poi.x, grade(layout.poi.z), layout.poi.z)
    poi.add(gridConnectionExterior())
    this.content.add(poi)
    this.pickables.push(poi)
    this.updateGridLabel(this.gridLabelText)

    // Roads, fence and cables.
    this.content.add(accessSurfaces(layout, serviceRoadMaterial()))
    const f = layout.fence
    this.ground.geometry.dispose()
    this.ground.geometry = gradedGround(f)
    const fence = new THREE.LineLoop(
      new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(f.x - f.w / 2, 1.2 + grade(f.z - f.d / 2), f.z - f.d / 2), new THREE.Vector3(f.x + f.w / 2, 1.2 + grade(f.z - f.d / 2), f.z - f.d / 2),
        new THREE.Vector3(f.x + f.w / 2, 1.2 + grade(f.z + f.d / 2), f.z + f.d / 2), new THREE.Vector3(f.x - f.w / 2, 1.2 + grade(f.z + f.d / 2), f.z + f.d / 2),
      ]),
      new THREE.LineBasicMaterial({ color: 0x555b60 }),
    )
    this.siteBounds.set(f.x, f.z, f.w / 2, f.d / 2)
    this.content.add(fence, countryside(f))
    // Light reaches the whole plant.
    this.extent = Math.max(layout.bounds.w, layout.bounds.d) * 0.62
    this.applySun()
  }

  /** Straight pieces of the routes as flat boxes, one instance each. */
  private ribbons(routes: { x: number; z: number }[][], width: number, color: number, y: number, glow = false) {
    const pieces: [number, number, number, number][] = []
    for (const route of routes) for (let i = 0; i + 1 < route.length; i++) pieces.push([route[i].x, route[i].z, route[i + 1].x, route[i + 1].z])
    const material = glow ? new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.9, depthWrite: false }) : new THREE.MeshStandardMaterial({ color, roughness: 0.7 })
    const mesh = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 0.04, 1), material, Math.max(1, pieces.length))
    if (glow) mesh.renderOrder = 3
    mesh.count = pieces.length
    mesh.receiveShadow = true
    pieces.forEach(([x1, z1, x2, z2], i) => {
      const length = Math.hypot(x2 - x1, z2 - z1)
      // A little longer than the piece so that the bends close up.
      this.dummy.position.set((x1 + x2) / 2, grade((z1 + z2) / 2) + y, (z1 + z2) / 2)
      this.dummy.rotation.set(-Math.atan2(grade(z2) - grade(z1), length), Math.atan2(x2 - x1, z2 - z1), 0, 'YXZ')
      this.dummy.scale.set(width, 1, length + width)
      this.dummy.updateMatrix()
      mesh.setMatrixAt(i, this.dummy.matrix)
    })
    return mesh
  }

  private gridLabelText = ''
  updateGridLabel(text: string) {
    this.gridLabelText = text
    if (!this.layout) return
    const old = this.labels.find(sprite => sprite.name === 'PLANT')
    if (old) {
      this.content.remove(old)
      old.material.map?.dispose()
      old.material.dispose()
      this.labels.splice(this.labels.indexOf(old), 1)
    }
    const label = this.makeLabel(text, this.layout.poi.x, 12, this.layout.poi.z)
    label.name = 'PLANT'
    this.labels.push(label)
    this.dirty = true
  }

  viewGridConnection() {
    if(this.layout)this.flyTo({...this.layout.poi,r:32},false,true,true)
  }

  private makeLabel(text: string, x: number, y: number, z: number) {
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    const font = '600 11px "Segoe UI", sans-serif'
    if (ctx) ctx.font = font
    const width = Math.ceil(ctx?.measureText(text).width ?? text.length * 7) + 13
    const height = 17
    canvas.width = width * 3
    canvas.height = height * 3
    if (ctx) {
      ctx.scale(3, 3)
      ctx.font = font
      ctx.fillStyle = 'rgba(247, 250, 246, .94)'
      ctx.strokeStyle = 'rgba(40, 62, 58, .36)'
      ctx.lineWidth = .7
      ctx.beginPath()
      ctx.roundRect(.5, .5, width - 1, height - 1, 4)
      ctx.fill()
      ctx.stroke()
      ctx.fillStyle = '#203b39'
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      ctx.fillText(text, width / 2, height / 2)
    }
    const texture = new THREE.CanvasTexture(canvas)
    texture.colorSpace = THREE.SRGBColorSpace
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, depthTest: false, depthWrite: false, sizeAttenuation: false, toneMapped: false }))
    sprite.userData.labelWidth = width
    sprite.userData.labelHeight = height
    sprite.name = text
    sprite.position.set(x, grade(z) + y, z)
    sprite.renderOrder = 5
    this.content.add(sprite)
    return sprite
  }

  // ---- sun and angles ----

  private setAngleFromSun() {
    const plant = this.plant
    if (!plant) return
    const sun = sunAt(this.sunState.date, this.sunState.hour, SITE.latitude)
    this.angleDeg = plant.structure.kind === 'tracker' ? trackerAngleDeg(sun, plant.structure.maxAngleDeg) : 0
    this.writeMatrices()
  }

  private applySun() {
    const sun = sunAt(this.sunState.date, this.sunState.hour, SITE.latitude)
    this.lightDirection.set(sun.east, sun.up, -sun.north).normalize()
    const up = Math.max(0, sun.up)
    const daylight = THREE.MathUtils.smoothstep(up, 0, .58)
    this.sunLight.color.set(0xffb47a).lerp(new THREE.Color(0xfff4df), daylight)
    this.scene.environmentIntensity = .035 + .65 * Math.min(1, up * 2.5)
    this.sunLight.intensity = Math.min(2.12, up * 3.7)
    this.sunLight.castShadow = sun.up > 0.04
    this.sky.intensity = 0.18 + 0.57 * Math.min(1, up * 2.5)
    const day = new THREE.Color(0xb9d8ee), night = new THREE.Color(0x0b1424)
    const sky = night.clone().lerp(day, Math.min(1, Math.max(0, (sun.up + 0.08) * 6)))
    this.scene.backgroundIntensity = .012 + .98 * Math.min(1, Math.max(0, (sun.up+.08)*4))
    this.scene.fog = new THREE.FogExp2(sky, .19 / (Math.hypot(this.layout?.fence.w ?? 800, this.layout?.fence.d ?? 800) / 2 + 900))
    this.setAngleFromSun()
    this.dirty = true
  }

  private matrixFor(index: number, grow: number) {
    const plant = this.plant as Plant
    const layout = this.layout as SiteLayout
    const { shape } = layout
    const at = layout.structures[index]
    const tracker = plant.structure.kind === 'tracker'
    this.dummy.position.set(at.x, grade(at.z) + (tracker ? TRACKER_HEIGHT : TABLE_LOW + shape.rise / 2), at.z)
    if (tracker) this.dummy.rotation.set(0, 0, -this.angleDeg * RAD)
    else this.dummy.rotation.set(plant.structure.kind === 'fixed' ? plant.structure.tiltDeg * RAD : 0, 0, 0)
    this.dummy.scale.set(shape.w * grow, grow === 1 ? 0.06 : 0.16, shape.slope * grow)
    this.dummy.updateMatrix()
    return this.dummy.matrix
  }

  private writeMatrices() {
    if (!this.panels || !this.layout) return
    for (let i = 0; i < this.layout.structures.length; i++) this.panels.setMatrixAt(i, this.matrixFor(i, 1))
    this.panels.instanceMatrix.needsUpdate = true
    this.refreshHighlights()
  }

  // ---- highlights ----

  private structuresOf(id: string): [number, number] | null {
    const plant = this.plant
    const unit = plant ? locate(plant, id) : null
    if (!plant || !unit || unit.type === 'plant') return null
    return structureRange(plant, unit)
  }

  private paint(mesh: THREE.InstancedMesh | null, entries: Map<number, THREE.Color>, grow: number) {
    if (!mesh) return
    let k = 0
    for (const [index, color] of entries) {
      mesh.setMatrixAt(k, this.matrixFor(index, grow))
      mesh.setColorAt(k, color)
      k++
    }
    mesh.count = k
    mesh.instanceMatrix.needsUpdate = true
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
  }

  private refreshHighlights() {
    const plant = this.plant
    const layout = this.layout
    if (!plant || !layout) return
    for (const object of this.helpers.children) {
      if (object instanceof THREE.InstancedMesh) {
        object.geometry.dispose()
        ;(object.material as THREE.Material).dispose()
      }
    }
    this.helpers.clear()
    // Alarms: the strongest colour wins where several alarms sit over the same structures.
    const alarms = new Map<number, THREE.Color>(), ranks = new Map<number, number>()
    for (const mark of this.marks) {
      const unit = locate(plant, mark.id)
      if (!unit) continue
      const range = unit.type === 'plant' ? null : structureRange(plant, unit)
      if (range) {
        for (let i = range[0]; i < range[1]; i++) {
          if ((ranks.get(i) ?? -1) < SEVERITY_RANK[mark.severity]) {
            ranks.set(i, SEVERITY_RANK[mark.severity])
            alarms.set(i, new THREE.Color(SEVERITY_COLOR[mark.severity]))
          }
        }
      }
      // The cables the alarm puts in question, wider and in the alarm's colour.
      for (const kind of mark.cables ?? []) {
        const routes = cablesAt(layout, plant, unit, kind)
        if (routes.length) this.helpers.add(this.ribbons(routes, CABLE_WIDTH[kind] * 2.4, SEVERITY_COLOR[mark.severity], CABLE_Y[kind] + 0.05, true))
      }
      const frame = this.frameOf(unit)
      if (frame && (unit.type === 'plant' || unit.type === 'weather' || unit.type === 'station' || unit.type === 'controller')) this.helpers.add(new THREE.Box3Helper(frame, new THREE.Color(SEVERITY_COLOR[mark.severity])))
    }
    const heat = new Map<number, THREE.Color>()
    for (const item of this.heat ?? []) {
      const unit = locate(plant, item.id)
      const span = unit && unit.type !== 'plant' ? structureRange(plant, unit) : null
      if (span) for (let i = span[0]; i < span[1]; i++) heat.set(i, new THREE.Color(item.color))
    }
    this.paint(this.heatOverlay, heat, 1.02)
    this.paint(this.alarmOverlay, alarms, 1.04)

    const selection = new Map<number, THREE.Color>()
    const range = this.selected ? this.structuresOf(this.selected) : null
    if (range) for (let i = range[0]; i < range[1]; i++) selection.set(i, new THREE.Color(SELECT_COLOR))
    this.paint(this.selectOverlay, selection, 1.09)
    const selectedUnit = this.selected ? locate(plant, this.selected) : null
    if (selectedUnit && selectedUnit.type !== 'plant' && !range) {
      const frame = this.frameOf(selectedUnit)
      if (frame) this.helpers.add(new THREE.Box3Helper(frame, new THREE.Color(SELECT_COLOR)))
    }
    this.dirty = true
  }

  /** A box around a unit that is not made of structures. */
  private frameOf(unit: Unit) {
    const layout = this.layout
    if (!layout) return null
    const size = (w: number, h: number, d: number, x: number, y: number, z: number) => new THREE.Box3().setFromCenterAndSize(new THREE.Vector3(x, grade(z) + y, z), new THREE.Vector3(w, h, d))
    switch (unit.type) {
      case 'plant': return size(52, 12, 38, layout.poi.x, 5, layout.poi.z)
      case 'station': {
        const pad = layout.stations[unit.station - 1].pad
        return size(30, 8, 16, pad.x, 3, pad.z)
      }
      case 'controller': {
        const at = layout.stations[unit.station - 1].controllers[unit.index - 1]
        return size(2.5, 3, 2, at.x, 1.4, at.z)
      }
      case 'weather': {
        const at = layout.weather[unit.index - 1]
        return size(3, 5, 3, at.x, 2.5, at.z)
      }
      default: return null
    }
  }

  // ---- camera ----

  /** `closer`: never back away; a view that is already nearer than the target distance keeps its distance. */
  private flyTo(place: Place, top = false, animate = true, facade = false, closer = false) {
    const from = this.camera.position.clone(), fromTarget = this.controls.target.clone()
    const toTarget = new THREE.Vector3(place.x, grade(place.z) + (facade ? 1.2 : 0), place.z)
    // Far enough that a circle of radius r fits the narrower of the two view angles.
    const vertical = (this.camera.fov / 2) * RAD
    const half = Math.min(vertical, Math.atan(Math.tan(vertical) * this.camera.aspect))
    let distance = Math.max(facade ? 8 : 40, (place.r / Math.sin(half)) * 0.9)
    if (closer) distance = Math.min(distance, from.distanceTo(fromTarget))
    const azimuth = top ? 0 : facade ? .30 : Math.atan2(from.x - fromTarget.x, from.z - fromTarget.z) || -0.55
    const elevation = (top ? 89 : facade ? 18 : 38) * RAD
    const to = toTarget.clone().add(new THREE.Vector3(Math.sin(azimuth) * Math.cos(elevation), Math.sin(elevation), Math.cos(azimuth) * Math.cos(elevation)).multiplyScalar(distance))
    if (!animate) {
      this.camera.position.copy(to)
      this.controls.target.copy(toTarget)
      this.controls.update()
      this.dirty = true
      return
    }
    this.fly = { start: performance.now(), from, to, fromTarget, toTarget }
  }

  /** Address of the finest unit under the pointer, or null. */
  private idAt(e: MouseEvent) {
    const rect = this.canvas.getBoundingClientRect()
    this.raycaster.setFromCamera(new THREE.Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1), this.camera)
    const hit = this.raycaster.intersectObjects(this.pickables, true)[0]
    if (!hit) return null
    let id: string | undefined
    for (let object: THREE.Object3D | null = hit.object; object && !id; object = object.parent) {
      const lookup = this.idOf.get(object)
      id = lookup && hit.instanceId !== undefined ? lookup(hit.instanceId) : (object.userData.id as string | undefined)
    }
    return id ?? null
  }

  /** A click selects the finest unit under it; a right click asks for the units above it (see `onMenu`). */
  private pick(e: MouseEvent, enter = false, menu = false) {
    const id = this.idAt(e)
    if (!id) return
    if (menu) {
      const rect = this.canvas.getBoundingClientRect()
      this.onMenu(id, e.clientX - rect.left, e.clientY - rect.top)
      return
    }
    if (enter) {
      const unit = this.plant && locate(this.plant, id)
      if (unit?.type === 'inverter' || unit?.type === 'station') this.onEnter(id)
      return
    }
    this.onPick(id)
  }

  /** Concentrate the same shadow map on mounting feet and rails when standing in an aisle. */
  private fitShadow() {
    if (!this.layout || !this.sunLight.castShadow) return
    const near = this.camera.position.distanceTo(this.controls.target) < 65
    const radius = near ? 70 : this.extent
    const target = this.sunLight.target.position
    if (near) target.copy(this.controls.target)
    else target.set(this.layout.bounds.x, grade(this.layout.bounds.z), this.layout.bounds.z)
    this.sunLight.position.copy(target).addScaledVector(this.lightDirection, radius * 1.8)
    const shadow = this.sunLight.shadow.camera
    if (shadow.right === radius) return
    shadow.left = shadow.bottom = -radius
    shadow.right = shadow.top = radius
    shadow.near = 1
    shadow.far = radius * 4
    this.sunLight.shadow.normalBias = near ? .018 : .4
    this.sunLight.shadow.bias = near ? -.00006 : -.0004
    shadow.updateProjectionMatrix()
  }

  private resize() {
    const box = (this.canvas.parentElement ?? this.canvas).getBoundingClientRect()
    if (box.width < 2 || box.height < 2) return
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    this.renderer.setSize(box.width, box.height, false)
    this.camera.aspect = box.width / box.height
    this.camera.updateProjectionMatrix()
    this.dirty = true
  }

  private loop = () => {
    this.frame = requestAnimationFrame(this.loop)
    if (this.fly) {
      const t = Math.min(1, (performance.now() - this.fly.start) / 800), e = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2
      this.camera.position.lerpVectors(this.fly.from, this.fly.to, e)
      this.controls.target.lerpVectors(this.fly.fromTarget, this.fly.toTarget, e)
      this.controls.update()
      if (t >= 1) this.fly = null
      this.dirty = true
    }
    if (!this.dirty) return
    this.dirty = false
    // Labels fade out close up, where the units themselves can be read.
    const far = this.camera.position.distanceTo(this.controls.target) > 160
    const viewport = this.renderer.domElement
    const w = viewport.clientWidth, h = viewport.clientHeight
    const unitsPerPixel = 2 * Math.tan(this.camera.fov * RAD / 2) / Math.max(1, h)
    const occupied: { x: number; y: number; width: number; height: number }[] = []
    this.camera.updateMatrixWorld()
    const projected = new THREE.Vector3()
    const ordered = this.labels.slice().sort((a, b) => Number(b.name === this.selected) - Number(a.name === this.selected))
    for (const label of ordered) {
      label.visible = false
      if (!far) continue
      projected.copy(label.position).project(this.camera)
      if (projected.z < -1 || projected.z > 1) continue
      const width = label.userData.labelWidth as number, height = label.userData.labelHeight as number
      const x = (projected.x + 1) * w / 2, y = (1 - projected.y) * h / 2
      if (x < width / 2 || x > w - width / 2 || y < height / 2 || y > h - height / 2) continue
      if (occupied.some(other => Math.abs(x - other.x) < (width + other.width) / 2 + 3 && Math.abs(y - other.y) < (height + other.height) / 2 + 2)) continue
      label.visible = true
      label.scale.set(width * unitsPerPixel, height * unitsPerPixel, 1)
      occupied.push({ x, y, width, height })
    }
    const places: PinPlace[] = []
    for (const id of this.pins) {
      const anchor = this.anchorOf(id, far)
      if (!anchor) continue
      projected.copy(anchor).project(this.camera)
      if (projected.z < -1 || projected.z > 1) continue
      const x = (projected.x + 1) * w / 2, y = (1 - projected.y) * h / 2
      const lift = far && locate(this.plant as Plant, id)?.type === 'station' ? 11 : 0
      if (x >= 0 && x <= w && y >= 0 && y <= h) places.push({ id, x, y: y - lift })
    }
    this.onPins(places)
    this.fitShadow()
    if (this.panels) this.moduleHardware?.update(this.camera.position, this.angleDeg, this.panels)
    this.renderer.render(this.scene, this.camera)
  }
}
