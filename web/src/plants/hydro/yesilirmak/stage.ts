import { Color, DirectionalLight, Fog, HemisphereLight, Scene, Vector3 } from 'three'
import { disposeExterior } from '../../../atlas/exterior'
import { yesilirmakExterior, yesilirmakShots, type YesilirmakShot } from './exterior'

/**
 * The Yeşilırmak exterior as a stand-alone scene for the Plants page: the same model, ground, trees
 * and water as Atlas, lit like Atlas at a late-morning winter sun from the south-southwest.
 */
export function exteriorStage(repaint: () => void) {
  const time = { value: 0 }
  const scene = new Scene()
  scene.background = new Color('#b9d0dc')
  scene.fog = new Fog('#b9d0dc', 1500, 3400)
  const body = yesilirmakExterior({ waterTime: time, repaint })
  const sky = new HemisphereLight('#edf5ff', '#93927a', 1.15)
  const sun = new DirectionalLight('#fff1d3', 1.9)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  sun.shadow.normalBias = .2
  scene.add(body, sky, sun, sun.target)
  // Where the sun stands from the inspected place (a late-morning winter sun unless the caller moves it).
  const sunOffset = new Vector3(-260, 560, 520)
  function aim(id: YesilirmakShot) {
    const s = yesilirmakShots[id], target = new Vector3(...s.target), reach = id === 'site' ? 560 : 240
    Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 1, far: 2000 })
    sun.shadow.camera.updateProjectionMatrix()
    sun.target.position.copy(target)
    sun.position.copy(target).add(sunOffset)
    return s
  }
  return {
    scene, time, aim, sky, sun, sunOffset,
    dispose() { disposeExterior(body); sun.shadow.dispose() },
  }
}
