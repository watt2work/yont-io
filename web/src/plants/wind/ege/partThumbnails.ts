import { onBeforeUnmount, onMounted, ref, watch, type Ref } from 'vue'
import { assemblies, type AssemblyId } from '../assemblies'
import { ASSEMBLY } from './scope'
import { type WindAuxId, windAuxiliaries, windAuxIds } from './auxiliaries'

// Card pictures for the Plants component view, rendered once from the plant's own nacelle (as the HES contact
// sheet is from its unit): each assembly alone, framed as the component view opens it. three.js and the GLB load
// only when a modelled plant asks for them.
type Sheet = Partial<Record<AssemblyId | WindAuxId, string>>
const WIDTH = 160, HEIGHT = 128
let cache: Sheet | undefined, pending: Promise<Sheet> | undefined

export function useAssemblyThumbnails(enabled: () => boolean): Ref<Sheet> {
  const sheet = ref<Sheet>({ ...cache })
  let live = true, stop: (() => void) | undefined
  function start() {
    if (cache || !enabled()) return
    pending ??= render().catch(() => ({}))
    void pending.then(next => {
      if (Object.keys(next).length) cache = next
      else pending = undefined
      if (live) sheet.value = { ...next }
    })
  }
  onMounted(() => { start(); stop = watch(enabled, start) })
  onBeforeUnmount(() => { live = false; stop?.() })
  return sheet
}

async function render(): Promise<Sheet> {
  const [{ PerspectiveCamera, Vector3, WebGLRenderer }, { nacelleStage }] = await Promise.all([import('three'), import('./tour')])
  const renderer = new WebGLRenderer({ antialias: true, powerPreference: 'low-power' })
  renderer.setPixelRatio(1); renderer.setSize(WIDTH, HEIGHT)
  const camera = new PerspectiveCamera(35, WIDTH / HEIGHT, .05, 200), sheet: Sheet = {}
  try {
    const stage = await nacelleStage(renderer, () => undefined, new AbortController().signal)
    stage.daylight({ east: 0, north: 0, up: 1 })
    renderer.toneMapping = stage.toneMapping; renderer.toneMappingExposure = stage.exposure * 1.08
    // Each assembly, then each auxiliary system from its own front.
    const shots = [...assemblies.map(({ id }) => ({ id, test: ASSEMBLY[id], side: [.95, .55, 1.15] as const, fill: .95 })),
      ...windAuxIds.map(id => ({ id, test: (group: string) => windAuxiliaries[id].groups.includes(group), side: windAuxiliaries[id].side, fill: 1.4 }))]
    for (const { id, test, side, fill } of shots) {
      stage.setScope([...stage.parts.values()].filter(p => test(p.group)).map(p => p.id))
      const box = stage.scopeBounds(), centre = box.getCenter(new Vector3()), size = Math.max(.8, box.getSize(new Vector3()).length())
      camera.position.copy(centre).add(new Vector3(...side).normalize().multiplyScalar(size * fill))
      camera.lookAt(centre)
      stage.update(0, {}, false, camera.position)
      renderer.render(stage.scene, camera)
      sheet[id] = renderer.domElement.toDataURL('image/webp', .86)
    }
    stage.dispose()
  } finally {
    renderer.dispose(); renderer.forceContextLoss()
  }
  return sheet
}
