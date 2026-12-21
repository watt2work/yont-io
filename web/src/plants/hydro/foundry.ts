import { CubeUVReflectionMapping, PMREMGenerator, type Scene, type Texture, type WebGLRenderer, type WebGLRenderTarget } from 'three'
import { RGBELoader } from 'three/addons/loaders/RGBELoader.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import foundryUrl from './media/surfaces/foundry-ggx.hdr?url'

/**
 * The HES machine light: the foundry radiance atlas (it already holds the roughness levels three's PBR shader
 * reads, so a facility laptop uploads it as it is), a room environment where it cannot load. `intensity` is the
 * atlas's strength; the room light is dimmer. Returns what to dispose.
 */
export async function foundryLight(renderer: WebGLRenderer, scene: Scene, intensity: number): Promise<Texture | WebGLRenderTarget> {
  const environment = await new Promise<Texture | WebGLRenderTarget>(resolve => {
    new RGBELoader().load(foundryUrl, texture => { texture.mapping = CubeUVReflectionMapping; resolve(texture) }, undefined, () => {
      const room = new RoomEnvironment(), generator = new PMREMGenerator(renderer)
      const target = generator.fromScene(room, .035); room.dispose(); generator.dispose(); resolve(target)
    })
  })
  const isTarget = 'texture' in environment
  scene.environment = isTarget ? environment.texture : environment
  scene.environmentRotation.y = .76; scene.environmentIntensity = isTarget ? .64 : intensity
  return environment
}
