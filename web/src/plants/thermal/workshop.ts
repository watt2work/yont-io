import {
  DataTexture, EquirectangularReflectionMapping, Group, LinearFilter, Mesh,
  MeshStandardMaterial, PlaneGeometry, PMREMGenerator, RepeatWrapping, SRGBColorSpace,
  type Texture, TextureLoader, type WebGLRenderer, type WebGLRenderTarget,
} from 'three'
import { RGBELoader } from 'three/examples/jsm/loaders/RGBELoader.js'
import panorama from './media/machine-shop.hdr?url'
import floorColor from './media/workshop-floor.webp'
import floorNormal from './media/workshop-floor-normal.webp'

// The photographed hall supplies both the background and the reflections. The
// real floor plane receives shadows near the skid and fades into the distant floor.
export function workshop(renderer: WebGLRenderer, changed: () => void) {
  const root = new Group()
  const pixels = new Uint8Array(96 * 96 * 4)
  for (let y = 0; y < 96; y++) for (let x = 0; x < 96; x++) {
    const distance = Math.hypot((x - 47.5) / 48, (y - 47.5) / 48)
    const t = Math.max(0, Math.min(1, (distance - .26) / .64))
    pixels.fill(Math.round(255 * (1 - t*t*(3-2*t))), (y*96+x)*4, (y*96+x)*4+4)
  }
  const fade = new DataTexture(pixels,96,96)
  fade.magFilter = fade.minFilter = LinearFilter
  fade.needsUpdate = true
  const concrete = new MeshStandardMaterial({color:'#878e93', roughness:.88,
    metalness:.025, alphaMap:fade, transparent:true, depthWrite:false})
  concrete.normalScale.set(.19,.19)
  const floor = new Mesh(new PlaneGeometry(72,72), concrete)
  floor.rotation.x = -Math.PI/2; floor.position.y = -2.305; floor.receiveShadow = true
  root.add(floor)
  const paint = new MeshStandardMaterial({color:'#b6a063',roughness:.92,transparent:true,opacity:.53,depthWrite:false})
  const stripe = new PlaneGeometry(1,1)
  for (const x of [-7.4,7.4]) for (const z of [-2.58,2.58]) {
    for (const across of [true,false]) {
      const line = new Mesh(stripe,paint)
      line.rotation.x = -Math.PI/2
      line.position.set(x-(across?Math.sign(x)*.54:0),floor.position.y+.004,z-(across?0:Math.sign(z)*.32))
      line.scale.set(across?1.13:.058,across?.058:.69,1)
      line.receiveShadow = true; line.renderOrder=1; root.add(line)
    }
  }
  const textures: Texture[] = []
  let reflection: WebGLRenderTarget | undefined, disposed = false
  const loader = new TextureLoader()
  for (const [url,channel] of [[floorColor,'map'],[floorNormal,'normalMap']] as const) {
    loader.load(url, texture => {
      if (disposed) { texture.dispose(); return }
      texture.wrapS=texture.wrapT=RepeatWrapping; texture.repeat.set(17,17)
      texture.anisotropy=Math.min(4,renderer.capabilities.getMaxAnisotropy())
      if (channel==='map') texture.colorSpace=SRGBColorSpace
      textures.push(texture); concrete[channel]=texture; concrete.needsUpdate=true; changed()
    },undefined,()=>{ /* The concrete material also works without a downloaded map. */ })
  }
  new RGBELoader().load(panorama, texture => {
    if (disposed) { texture.dispose(); return }
    const pmrem = new PMREMGenerator(renderer)
    try {
      texture.mapping=EquirectangularReflectionMapping
      reflection=pmrem.fromEquirectangular(texture)
      changed()
    } finally { texture.dispose(); pmrem.dispose() }
  },undefined,()=>{ /* The scene keeps its built-in lighting if the HDR cannot be loaded. */ })
  return {
    root, get lighting() { return reflection?.texture },
    dispose() {
      disposed=true
      reflection?.dispose(); textures.forEach(t=>{ t.dispose() }); fade.dispose()
      floor.geometry.dispose(); concrete.dispose(); paint.dispose(); stripe.dispose()
    },
  }
}
