import { Color, Mesh, type MeshStandardMaterial, type Object3D, Vector3 } from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import type { ExplodeEntry } from './inspect'
import type { TwinValues } from './view'

/**
 * A machine model from the plants pipeline (plants/<plant>/*.py, exported with every texture inside the GLB) for
 * the shared machine views: nodes carry the pipeline's extras (equipmentId, part, path, info, explode, shell,
 * enclosed, bind) and the scene its viewpoints, labels and camera box. The loader is the same for every plant; a
 * plant gives only the channel a node's (equipment, signal) is published under.
 */
export type PipelineBind = { signal?: string; effect: string; direction?: number; ratio?: number; visual?: number; low?: number; high?: number }
type Bound = { object: Object3D; bind: PipelineBind; channel: string; rpm: number }
export type PipelineModel = {
  root: Object3D
  bound: Bound[]
  explode: ExplodeEntry[]
  viewpoints: Record<string, { at: [number, number, number]; look: [number, number, number] }>
  viewpointNames: Record<string, string>
  labels: { text: string; at: [number, number, number]; equipmentId?: string }[]
  /** The camera's box from the scene extras (min x y z, max x y z), if any. */
  box?: number[]
  layout: Record<string, unknown>
}

const HOT = new Color('#e2572b')

function equipmentOf(object: Object3D) {
  for (let o: Object3D | null = object; o; o = o.parent) if (typeof o.userData?.equipmentId === 'string') return o.userData.equipmentId as string
  return undefined
}

export async function loadPipelineModel(url: string, channel: (equipment: string, signal: string) => string, signal: AbortSignal): Promise<PipelineModel> {
  const response = await fetch(url, { signal })
  if (!response.ok) throw new Error('Model unavailable')
  const gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(await response.arrayBuffer(), '')
  const root = gltf.scene, extras = root.userData ?? {}
  const bound: Bound[] = [], explode: ExplodeEntry[] = []
  root.traverse(object => {
    const data = object.userData ?? {}
    if (object instanceof Mesh) { object.castShadow = true; object.receiveShadow = true }
    if (Array.isArray(data.explode)) explode.push({ object, home: object.position.clone(), offset: new Vector3(...data.explode) })
    const bind = data.bind as PipelineBind | undefined
    if (!bind || !bind.signal) return
    const equipment = equipmentOf(object)
    const entry: Bound = { object, bind, channel: equipment ? channel(equipment, bind.signal) : bind.signal, rpm: 0 }
    if (bind.effect === 'heat') {
      // The values colour the part's meshes: each gets a material of its own, marked live for the shared tools.
      object.traverse(child => {
        if (!(child instanceof Mesh)) return
        child.material = (child.material as MeshStandardMaterial).clone()
        child.userData.live = 'heat'
        child.userData.heatBase = (child.material as MeshStandardMaterial).color.clone()
      })
    }
    bound.push(entry)
  })
  return { root, bound, explode, viewpoints: extras.viewpoints ?? {}, viewpointNames: extras.viewpointNames ?? {}, labels: extras.labels ?? [],
    box: extras.camera?.box, layout: extras.layout ?? {} }
}

/** Live values on the model: rotors take their speed, heat binds warm their parts from `low` to `high`. */
export function applyPipelineValues(model: PipelineModel, values: TwinValues, motion: boolean) {
  for (const entry of model.bound) {
    const value = values[entry.channel]
    const { bind } = entry
    if (bind.effect === 'rotor') { entry.rpm = motion && value != null ? value * (bind.ratio ?? 1) * (bind.visual ?? 1) : 0; continue }
    if (bind.effect !== 'heat') continue
    const share = value == null ? 0 : Math.max(0, Math.min(1, (value - (bind.low ?? 0)) / ((bind.high ?? 1) - (bind.low ?? 0))))
    entry.object.traverse(child => {
      const material = child instanceof Mesh ? child.material as MeshStandardMaterial : undefined
      const base = child.userData.heatBase as Color | undefined
      if (!material?.isMeshStandardMaterial || !base) return // a ghost of the shared tools stands in
      material.color.copy(base).lerp(HOT, share)
      material.emissive.copy(HOT).multiplyScalar(.35 * share)
    })
  }
}

/** Turns the rotors about their own x axis. */
export function spinPipeline(model: PipelineModel, seconds: number) {
  for (const entry of model.bound) if (entry.rpm) entry.object.rotation.x += seconds * entry.rpm / 60 * Math.PI * 2 * (entry.bind.direction ?? 1)
}
