import { ACESFilmicToneMapping, Box3, DirectionalLight, HemisphereLight, Mesh, type Object3D, type Raycaster, Scene, Sphere, type ToneMapping, Vector3 } from 'three'
import { disposeExterior } from '../../atlas/exterior'
import type { SiteContent, SiteStage, XYZ } from '../twin/site'
import type { TwinValues } from '../twin/view'
import { observedPose, scenarioPose } from './flowMotion'
import { foundryLight } from './foundry'
import { francisUnit } from './francis'
import { reference, type Channel, type Values } from './model'
import type { UnitStageOptions } from './unitStage'
import { buildWaterway, waterwayStations, waterwayTags, type WaterwayStation } from './waterway'

type CourseStage = SiteStage & { bounds: Sphere }
const WHOLE = 'all'
const STATIONS = Object.keys(waterwayStations) as WaterwayStation[]
const add = (a: XYZ, b: XYZ): XYZ => [a[0] + b[0], a[1] + b[1], a[2] + b[2]]

/**
 * The HES waterway course (intake, penstock, the compact unit, draft tube, spillway) as content for the shared
 * site view (twin/SiteView.vue): its stations as viewpoints, a click on a station going there, the water moving
 * with the flows, the live levels and flow tagged along it.
 */
export function hydroCourse(options: Omit<UnitStageOptions, 'aux'>): SiteContent<CourseStage> {
  return {
    async load(renderer, repaint, signal) {
      const unit = francisUnit({}), course = buildWaterway(unit, repaint), scene = new Scene()
      const environment = await foundryLight(renderer, scene, .72)
      if (signal.aborted) { disposeExterior(course.root); environment.dispose(); throw new DOMException('Aborted', 'AbortError') }
      const sun = new DirectionalLight('#ffe9c8', 3.35), rim = new DirectionalLight('#a9dbf4', 1.55)
      sun.position.set(-15, 25, 18); sun.target.position.set(-5, 2, 0); rim.position.set(4, 6, -8)
      sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024); sun.shadow.normalBias = .025
      Object.assign(sun.shadow.camera, { left: -23, right: 23, top: 15, bottom: -15, far: 70 }); sun.shadow.camera.updateProjectionMatrix()
      course.root.traverse(o => { if (o instanceof Mesh && !o.material.transparent) { o.castShadow = true; o.receiveShadow = true } })
      scene.add(course.root, new HemisphereLight('#d8eeff', '#7a7169', 1.25), sun, sun.target, rim)
      renderer.localClippingEnabled = false
      const bounds = new Box3().setFromObject(course.root).getBoundingSphere(new Sphere())
      let travel = 0, spillTravel = 0, shown = WHOLE
      return {
        scene, bounds, toneMapping: ACESFilmicToneMapping as ToneMapping, exposure: .91,
        shot(id, aspect) {
          shown = id
          if (id === WHOLE) {
            const target: XYZ = [-5, 2.68, -1.9], scale = Math.max(1, 1.76 / aspect)
            return { target, camera: add(target, [5.2 * scale, 11.8 * scale, 36.3 * scale]) }
          }
          const s = waterwayStations[id as WaterwayStation]
          return s && { target: s.target as XYZ, camera: add(s.target as XYZ, s.offset as XYZ) }
        },
        update(dt: number, values: TwinValues, motion: boolean, eye: Vector3) {
          const v = values as Values, clock = options.clock?.(), flow = v.turbine_flow ?? 0, spill = v.spillway_flow ?? 0
          if (motion && !clock) { travel += dt * flow / options.designFlow; spillTravel += dt * spill / options.designFlow }
          const pose = clock ? scenarioPose(clock.frames, clock.seconds(), options.designFlow) : observedPose(v, travel, spillTravel)
          if (!motion) { pose.turbineTravel = 0; pose.spillTravel = 0 }
          course.update(pose, options.designFlow, options.showFlow(), eye.z > 0 && (shown === WHOLE || shown === 'penstock'))
        },
        // A click goes to the station it falls on: a machine part, else by where along the course it lands.
        pick(ray: Raycaster) {
          const hit = ray.intersectObject(course.root, true)[0]
          if (!hit) return undefined
          let part: Object3D | null = hit.object
          while (part && !part.userData.part) part = part.parent
          const id = part?.userData.part, at = hit.point
          if (id === 'generator' || id === 'distributor' || id === 'runner') return id
          return at.z < -3 && at.x < 4.4 ? 'spillway' : at.x < -14 ? 'intake' : at.x < -2.5 ? 'penstock' : at.x < 3.6 ? 'runner' : 'outlet'
        },
        anchor: channel => { const at = waterwayTags[channel as Channel]; return at && new Vector3(...at) },
        dispose() { disposeExterior(course.root); environment.dispose(); sun.shadow.dispose() },
      }
    },
    shots: [{ id: WHOLE, name: 'Tüm su yolu' }, ...STATIONS.map(id => ({ id, name: waterwayStations[id].label }))],
    label: 'Etkileşimli 3B su yolu', select: 'Su yolu odağı', loading: 'Sahne yükleniyor…', hint: 'Sağ tık sürükle: döndür · sol: kaydır · tekerlek: yakınlaş',
    limits: stage => ({ minDistance: 1.9, maxDistance: 86, maxPolar: Math.PI * .495, cursor: stage.bounds.center.toArray() as XYZ, radius: stage.bounds.radius, pan: 'screen' }),
    camera: { fov: 35, near: .1, far: 140 }, wide: [WHOLE],
    shotOf: id => (STATIONS.includes(id as WaterwayStation) ? id : undefined),
    channelOf: id => waterwayStations[id as WaterwayStation]?.channel,
    tags: (shot, selected) => (shot === WHOLE ? [...new Set([selected, 'headwater_level', 'turbine_flow', 'active_power', 'tailwater_level'])] : [selected]).filter(id => id in waterwayTags),
    sensor: id => { const s = reference.sensors[id as Channel]; return s && { tag: '', tr: s.tr, digits: s.digits, unit: s.unit } },
    background: 'radial-gradient(ellipse at 44% 47%,#354e58,#162c38 63%,#0b202c)', transparent: true, shadows: true,
  }
}
