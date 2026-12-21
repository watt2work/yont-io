import { Box3, Color, IcosahedronGeometry, InstancedMesh, MeshLambertMaterial, Object3D, type Texture, Mesh, type MeshStandardMaterial, Vector3 } from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import type { Signal } from '../simulation'

// Ege RES scenes exported from the plants pipeline (plants/res/yont_io.py): the real ridge with its
// twelve V90-2.0 turbines and the nacelle interior. Every texture is inside the GLB; nodes carry
// the pipeline's extras (equipmentId, bind, explode) and the scene its viewpoints and labels.
export type EgeScene = 'site' | 'nacelle' | 'base'
export type Bind = { signal?: string; effect: string; bearing?: number; direction?: number; ratio?: number; visual?: number;
  low?: number; high?: number; full?: number }
type Bound = { object: Object3D; bind: Bind; unit: number; base?: Color; rpm: number }
export type Viewpoint = { at: [number, number, number]; look: [number, number, number] }
export type Loaded = { root: Object3D; bound: Bound[]; viewpoints: Record<string, Viewpoint>; viewpointNames: Record<string, string>; labels: { text: string; at: number[] }[];
  minDistance: number; terrain?: Mesh; shell: Object3D[]; explode: { object: Object3D; home: Vector3; offset: Vector3 }[] }

export const modelUrl = (scene: EgeScene) => `${import.meta.env.BASE_URL}plants/wind/ege/${scene}.glb`
// ASSUMPTION: without a nacelle-position channel the rotors face the farm's mean wind (N 20°),
// the calibrated direction of the reference ridge (plants/res/calibration.py).
const PREVAILING_DEG = 20
const HOT = new Color('#e2572b'), NEUTRAL = new Color()
// Pipeline signal -> yont.io wind channel.
const CHANNEL: Record<string, Signal> = { rotor_speed:'rotor_speed', pitch_angle:'blade_pitch',
  gearbox_oil_temperature:'gearbox_oil_temperature', stator_temperature:'generator_temperature' }

function unitOf(object: Object3D) {
  let node: Object3D | null = object
  while (node) {
    const id = node.userData?.equipmentId
    if (typeof id === 'string' && /^wtg-\d+$/.test(id)) return Number(id.slice(4))
    node = node.parent
  }
  return 1
}

export async function loadScene(scene: EgeScene, signal: AbortSignal): Promise<Loaded> {
  const response = await fetch(modelUrl(scene), { signal })
  if (!response.ok) throw new Error('Model unavailable')
  const gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(await response.arrayBuffer(), '')
  const root = gltf.scene, extras = root.userData ?? {}
  const bound: Bound[] = [], explode: Loaded['explode'] = [], shell: Object3D[] = []
  let terrain: Mesh | undefined
  root.traverse(object => {
    const data = object.userData ?? {}
    if (data.role === 'terrain') object.traverse(child => { if (child instanceof Mesh) terrain = child })
    if (object instanceof Mesh) {
      object.castShadow = data.role !== 'terrain' && data.role !== 'ring'
      object.receiveShadow = data.role !== 'ring'
    }
    if (data.shell) shell.push(object)
    if (Array.isArray(data.explode)) explode.push({ object, home: object.position.clone(), offset: new Vector3(...data.explode) })
    const bind = data.bind as Bind | undefined
    if (!bind || bind.effect === 'display') return
    const entry: Bound = { object, bind, unit: unitOf(object), rpm: 0 }
    if (bind.effect === 'heat' || bind.effect === 'opacity') {
      for (const mesh of object instanceof Mesh ? [object] : []) {
        mesh.material = (mesh.material as MeshStandardMaterial).clone()
        entry.base = (mesh.material as MeshStandardMaterial).color.clone()
      }
    }
    bound.push(entry)
  })
  return { root, bound, terrain, explode, shell, viewpoints: extras.viewpoints ?? {}, viewpointNames: extras.viewpointNames ?? {}, labels: extras.labels ?? [],
    minDistance: extras.camera?.minDistance ?? 1 }
}

// Apply the selected turbine's readings; the other turbines on the ridge run on the same wind.
export function applyValues(model: Loaded, values: Partial<Record<Signal, number | null>>, motion: boolean) {
  for (const entry of model.bound) {
    const { object, bind } = entry
    const mesh = object instanceof Mesh ? object.material as MeshStandardMaterial : undefined
    if (bind.effect === 'yaw') object.rotation.y = (bind.bearing! - PREVAILING_DEG) * Math.PI / 180
    else if (bind.effect === 'opacity' && mesh) {
      const running = (values.rotor_speed ?? 0) > 1
      mesh.opacity = running ? 1 : 0; object.visible = running
    } else {
      const channel = bind.signal ? CHANNEL[bind.signal] : undefined
      const value = channel ? values[channel] : null
      if (value == null) { if (bind.effect === 'rotor') entry.rpm = 0; continue }
      if (bind.effect === 'rotor') entry.rpm = motion ? value * (bind.ratio ?? 1) * (bind.visual ?? 1) : 0
      else if (bind.effect === 'pitch') object.rotation.y = value * Math.PI / 180 * (bind.direction ?? 1)
      else if (bind.effect === 'heat' && mesh?.isMeshStandardMaterial && entry.base) { // not while a tour ghost stands in
        // Cool to hot by way of the paint's own grey: a straight blend from a blue housing to HOT passes through
        // purple, which reads as neither. The lower half greys the paint, the upper half warms and lights it.
        const share = Math.max(0, Math.min(1, (value - bind.low!) / (bind.high! - bind.low!)))
        const warm = Math.max(0, share * 2 - 1)
        mesh.color.copy(entry.base).lerp(NEUTRAL.setScalar(.2126 * entry.base.r + .7152 * entry.base.g + .0722 * entry.base.b), Math.min(1, share * 2)).lerp(HOT, warm)
        mesh.emissive.copy(HOT).multiplyScalar(.35 * warm)
      }
    }
  }
}

export function spin(model: Loaded, seconds: number) {
  for (const entry of model.bound) if (entry.rpm) entry.object.rotation.x += seconds * entry.rpm / 60 * Math.PI * 2 * (entry.bind.direction ?? 1)
}

export function setExplode(model: Loaded, share: number) {
  for (const part of model.explode) part.object.position.copy(part.home).addScaledVector(part.offset, share)
}

// World points the sensor pins point at: yont.io channels and the drivetrain assemblies.
const NACELLE_LABELS: Record<string, string[]> = {
  'Göbek': ['rotor_speed', 'blade_pitch', 'rotor'], 'Ana yatak': ['bearing_vibration', 'main_bearing_temperature', 'bearing'],
  'Dişli kutusu': ['gearbox_oil_temperature', 'gearbox_oil_pressure', 'gearbox'], 'Jeneratör': ['generator_temperature', 'generator_speed', 'generator'],
  'Sapma motorları': ['yaw_error', 'yaw'],
}
export function anchors(model: Loaded, scene: EgeScene, unit: number) {
  const points: Record<string, Vector3> = {}
  model.root.updateMatrixWorld(true)
  if (scene === 'nacelle') {
    for (const label of model.labels) for (const key of NACELLE_LABELS[label.text] ?? []) points[key] = new Vector3(...label.at)
    return points
  }
  const mine = model.bound.filter(entry => entry.unit === unit)
  const nacelle = mine.find(entry => entry.bind.effect === 'yaw')?.object
  const rotor = mine.find(entry => entry.bind.effect === 'rotor')?.object
  const blade = mine.find(entry => entry.bind.effect === 'pitch')?.object
  const foot = model.root.getObjectByName(`WTG-${unit}_kule_dibi`) ?? model.root.getObjectByName(`WTG-${unit}`)
  // The anemometer mast stands on the nacelle roof's rear (rotor towards local +x).
  if (nacelle) points.wind_speed = nacelle.localToWorld(new Vector3(-4.6, 4.6, 0))
  if (rotor) points.rotor_speed = rotor.getWorldPosition(new Vector3())
  if (blade) points.blade_pitch = blade.localToWorld(new Vector3(0, 14, 0)) // pitch turns the blade about its own y axis
  if (foot) points.active_power = foot.getWorldPosition(new Vector3()).add(new Vector3(0, 3, 0))
  return points
}

// A site viewpoint of one turbine (turbine, nacelle, base), moved from the turbine it was framed on to this unit's.
export function turbineView(model: Loaded, unit: number, id = 'turbine'): Viewpoint | undefined {
  const view = model.viewpoints[id]
  const target = model.root.getObjectByName(`WTG-${unit}`)
  if (!view || !target) return view
  const look = new Vector3(...view.look)
  let nearest: Object3D | undefined, best = Infinity
  for (let n = 1; n <= 12; n++) {
    const node = model.root.getObjectByName(`WTG-${n}`)
    const d = node ? Math.hypot(node.position.x - look.x, node.position.z - look.z) : Infinity
    if (d < best) { best = d; nearest = node }
  }
  if (!nearest) return view
  const shift = target.position.clone().sub(nearest.position)
  return { at: new Vector3(...view.at).add(shift).toArray(), look: look.add(shift).toArray() }
}

// A side cut-away of the nacelle: the cover comes off, the camera stands beside the drivetrain.
export function cutaway(model: Loaded): Viewpoint {
  for (const part of model.shell) part.visible = false
  const box = new Box3()
  model.root.traverse(object => { if (object instanceof Mesh && object.visible && !model.shell.includes(object)) box.expandByObject(object) })
  const centre = box.getCenter(new Vector3()), size = box.getSize(new Vector3())
  const span = Math.max(size.x, 8)
  return { at: [centre.x - .05 * span, centre.y + .45 * span, centre.z + 1.25 * span], look: [centre.x, centre.y - .05 * span, centre.z] }
}

// Atlas look on the real ridge: yont.io's aerial maquis photograph, as Atlas lays it (atlas: exterior.ts), over the
// painted terrain. Near the eye it is read finer (220 m a repeat), shading the ground with shrub crowns, stones and
// paths; it eases out to Atlas's own 640 m repeat, broken by a coarse read of the same photograph, so the far hills
// carry the same maquis instead of a flat painted colour. One texture, three reads a pixel. Both maps are filtered
// with the GPU's most anisotropy (three clamps it): the ridge is mostly seen at a grazing angle, where plain
// mipmaps blur the far slopes to one flat colour.
// The photograph crosses a band of pale schist outcrop on the diagonal. Repeated every 220 m, mirrored, those bands
// drew wavy, contour-like stripes over every hill, so the photograph's rock (bright and grey: little colour for its
// brightness) reads as its dry soil instead; the painted map alone decides where rock shows.
const DE_ROCK = `vec3 deRock(vec3 c) {
  float l = dot(c, vec3(.299, .587, .114));
  float grey = 1. - smoothstep(.30, .60, (max(c.r, max(c.g, c.b)) - min(c.r, min(c.g, c.b))) / max(l, 1e-3));
  return mix(c, vec3(.24, .17, .095), smoothstep(.10, .24, l) * grey);
}`
export function dressGround(terrain: Mesh, aerial: Texture, metres = 220) {
  const material = terrain.material as MeshStandardMaterial
  aerial.anisotropy = 16
  if (material.map) { material.map.anisotropy = 16; material.map.needsUpdate = true }
  material.onBeforeCompile = shader => {
    shader.uniforms.aerial = { value: aerial }
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec2 vGroundXZ;')
      .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvGroundXZ = (modelMatrix * vec4(transformed, 1.0)).xz;')
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>\nuniform sampler2D aerial;\nvarying vec2 vGroundXZ;\n${DE_ROCK}`)
      .replace('#include <map_fragment>', `#include <map_fragment>
        const vec3 luma = vec3(.299, .587, .114);
        float away = smoothstep(450., 2600., length(vGroundXZ - cameraPosition.xz));
        vec3 near = deRock(texture2D(aerial, vGroundXZ / ${metres.toFixed(1)}).rgb);
        vec3 atlas = deRock(texture2D(aerial, vGroundXZ / 640.).rgb);
        vec3 broad = deRock(texture2D(aerial, vGroundXZ / 4671.5 + .41).rgb);
        vec3 photo = mix(near, atlas, away) * clamp(dot(broad, luma) / .2, .7, 1.3);
        float shade = clamp(dot(near, luma) / .32 * .65 + dot(broad, luma) / .32 * .35, .5, 1.6);
        // Gravel, roads and bare rock keep the painted colour, shaded; scrub-coloured ground takes the photograph.
        float scrub = 1. - smoothstep(.10, .22, dot(diffuseColor.rgb, luma));
        diffuseColor.rgb *= mix(shade, 1., away);
        diffuseColor.rgb = mix(diffuseColor.rgb, photo * .95, mix(.78, .9, away) * scrub);`)
  }
  material.needsUpdate = true
}

/**
 * The ground height under a point, from the terrain's vertices binned once into 25 m cells (the highest vertex of
 * the cell and its neighbours, so it never reads low). A lookup instead of a ray through the whole terrain mesh,
 * which cost a few hundred milliseconds on every camera move.
 */
export function groundHeights(terrain: Mesh, cell = 25) {
  const position = terrain.geometry.attributes.position
  terrain.geometry.computeBoundingBox()
  const box = terrain.geometry.boundingBox!
  const columns = Math.max(1, Math.ceil((box.max.x - box.min.x) / cell)), rows = Math.max(1, Math.ceil((box.max.z - box.min.z) / cell))
  const highest = new Float32Array(columns * rows).fill(-Infinity)
  const at = (x: number, z: number) => [Math.floor((x - box.min.x) / cell), Math.floor((z - box.min.z) / cell)]
  for (let i = 0; i < position.count; i++) {
    const [c, r] = at(position.getX(i), position.getZ(i))
    const k = Math.min(rows - 1, r) * columns + Math.min(columns - 1, c)
    highest[k] = Math.max(highest[k], position.getY(i))
  }
  return (x: number, z: number): number | undefined => {
    const [c, r] = at(x, z)
    let top = -Infinity
    for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) {
      const cc = c + dc, rr = r + dr
      if (cc >= 0 && rr >= 0 && cc < columns && rr < rows) top = Math.max(top, highest[rr * columns + cc])
    }
    return Number.isFinite(top) ? top : undefined
  }
}

// Atlas-style maquis: low instanced shrubs on the scrub-coloured ground around one turbine.
// Heights come from the terrain mesh's own vertices (binned), colours from its painted map.
export function addScrub(model: Loaded, centre: Vector3, radius = 520, count = 2600) {
  const terrain = model.terrain
  const map = (terrain?.material as MeshStandardMaterial | undefined)?.map
  const image = map?.image as (CanvasImageSource & { width: number; height: number }) | undefined
  if (!terrain || !image?.width) return
  const canvas = document.createElement('canvas')
  canvas.width = image.width; canvas.height = image.height
  const context = canvas.getContext('2d', { willReadFrequently: true })
  if (!context) return
  context.drawImage(image, 0, 0)
  const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data
  const geometry = terrain.geometry
  geometry.computeBoundingBox()
  const box = geometry.boundingBox!, cell = 6, cells = Math.ceil(2 * radius / cell)
  const heights = new Float32Array(cells * cells).fill(Number.NaN)
  const position = geometry.attributes.position
  for (let i = 0; i < position.count; i++) {
    const x = position.getX(i), z = position.getZ(i)
    const cx = Math.floor((x - centre.x + radius) / cell), cz = Math.floor((z - centre.z + radius) / cell)
    if (cx < 0 || cz < 0 || cx >= cells || cz >= cells) continue
    const k = cz * cells + cx, y = position.getY(i)
    heights[k] = Number.isNaN(heights[k]) ? y : Math.max(heights[k], y)
  }
  const colourAt = (x: number, z: number) => {
    const u = (x - box.min.x) / (box.max.x - box.min.x), v = (z - box.min.z) / (box.max.z - box.min.z)
    const px = Math.min(canvas.width - 1, Math.max(0, Math.floor(u * canvas.width)))
    const py = Math.min(canvas.height - 1, Math.max(0, Math.floor(v * canvas.height)))
    const o = (py * canvas.width + px) * 4
    return [pixels[o] / 255, pixels[o + 1] / 255, pixels[o + 2] / 255]
  }
  let seed = 37
  const random = () => { seed = (1664525 * seed + 1013904223) >>> 0; return seed / 4294967296 }
  const shrubs = new InstancedMesh(new IcosahedronGeometry(1, 1), new MeshLambertMaterial({ color: 'white' }), count)
  const pose = new Object3D(), tint = new Color()
  let n = 0
  for (let tries = 0; tries < count * 6 && n < count; tries++) {
    const a = random() * Math.PI * 2, r = radius * Math.sqrt(random())
    const x = centre.x + Math.cos(a) * r, z = centre.z + Math.sin(a) * r
    if (Math.hypot(x - centre.x, z - centre.z) < 24) continue // the crane pad
    const [red, green, blue] = colourAt(x, z)
    const luma = .299 * red + .587 * green + .114 * blue
    if (luma > .42 || red > green * 1.35) continue // gravel, roads, rock, red soil
    if (random() > 1.05 - luma * 1.6) continue // denser where the painted maquis is darker
    const k = Math.floor((z - centre.z + radius) / cell) * cells + Math.floor((x - centre.x + radius) / cell)
    const y = heights[k]
    if (Number.isNaN(y)) continue
    const size = .7 + random() * 1.8
    pose.position.set(x, y + size * .25, z); pose.scale.set(size * 1.5, size * .75, size * 1.15)
    pose.rotation.set(.1, random() * Math.PI, .07); pose.updateMatrix()
    shrubs.setMatrixAt(n, pose.matrix)
    shrubs.setColorAt(n++, tint.set(random() > .55 ? '#4f5940' : '#686a45').multiplyScalar(.75 + random() * .3))
  }
  shrubs.count = n; shrubs.castShadow = true; shrubs.receiveShadow = true
  shrubs.name = 'maquis'
  model.root.add(shrubs)
}
