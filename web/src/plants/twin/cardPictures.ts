import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import type { PartsContent } from './parts'

/**
 * Card pictures for the shared components view (twin/TwinParts.vue), rendered once from the plant's own models: each
 * card's parts alone, framed as the components view opens them (the content's scope, frameOf and side). A plant
 * gives its contents and their card ids; the pictures come in model by model, the first ones while the rest load.
 * three.js and the models load only when a view asks for them; the sheet is kept for the page under its key.
 */
export type CardSheet = Record<string, string>
export type CardSource = { content: PartsContent; ids: string[] }
const WIDTH = 160, HEIGHT = 128
const sheets = new Map<string, CardSheet>(), running = new Map<string, Promise<void>>(), listeners = new Map<string, Set<(sheet: CardSheet) => void>>()

export function useCardPictures(key: string, sources: () => CardSource[]): Ref<CardSheet> {
  const sheet = ref<CardSheet>({ ...sheets.get(key) })
  const listen = (next: CardSheet) => { sheet.value = { ...next } }
  onMounted(() => {
    const set = listeners.get(key) ?? new Set()
    listeners.set(key, set)
    set.add(listen)
    if (!running.has(key)) running.set(key, render(key, sources()).catch(() => undefined))
  })
  onBeforeUnmount(() => listeners.get(key)?.delete(listen))
  return sheet
}

async function render(key: string, sources: CardSource[]) {
  const { PerspectiveCamera, Vector3, WebGLRenderer } = await import('three')
  const renderer = new WebGLRenderer({ antialias: true, powerPreference: 'low-power' })
  renderer.setPixelRatio(1); renderer.setSize(WIDTH, HEIGHT)
  renderer.shadowMap.enabled = true; renderer.shadowMap.autoUpdate = false
  const sheet: CardSheet = { ...sheets.get(key) }
  const publish = () => { sheets.set(key, sheet); for (const listen of listeners.get(key) ?? []) listen(sheet) }
  try {
    for (const { content, ids } of sources) {
      const todo = ids.filter(id => !sheet[id])
      if (!todo.length) continue
      const camera = new PerspectiveCamera(content.camera?.fov ?? 35, WIDTH / HEIGHT, content.camera?.near ?? .05, content.camera?.far ?? 600)
      let stage: Awaited<ReturnType<PartsContent['load']>> | undefined
      try { stage = await content.load(renderer, () => undefined, new AbortController().signal) } catch { continue }
      renderer.toneMapping = stage.toneMapping; renderer.toneMappingExposure = stage.exposure * 1.08
      for (const id of todo) {
        const test = content.scope(id), frame = content.frameOf?.(id)
        stage.setScope([...stage.parts.values()].filter(p => test(p.group)).map(p => p.id))
        const box = stage.scopeBounds()
        if (box.isEmpty()) continue
        const centre = box.getCenter(new Vector3()), size = Math.max(.8, box.getSize(new Vector3()).length())
        camera.position.copy(centre).add((frame?.side ?? content.side).clone().normalize().multiplyScalar(size * (frame?.fill ?? 1.15)))
        camera.lookAt(centre); camera.updateMatrixWorld()
        stage.update(0, {}, false, camera.position, centre)
        renderer.shadowMap.needsUpdate = true
        renderer.render(stage.scene, camera)
        sheet[id] = renderer.domElement.toDataURL('image/webp', .86)
      }
      stage.dispose()
      publish()
    }
  } finally {
    renderer.dispose(); renderer.forceContextLoss()
  }
}
