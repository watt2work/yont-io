import type { Ref } from 'vue'
import type { WebGLRenderer } from 'three'
import type { Signal } from '../simulation'
import { useTwinView } from '../../twin/view'
import { nacelleStage } from './tour'

export type NacelleStage = Awaited<ReturnType<typeof nacelleStage>>
type Options = {
  values: () => Record<Signal, number | null>
  motion: () => boolean
  start: (stage: NacelleStage) => void
  pick?: (id: string | undefined) => void
  frame?: (dt: number) => void
  failure: () => void
}

/** The plant's own nacelle (plants pipeline GLB) for a Plants panel: plain cut faces (twin/section.ts), noon light. */
export async function loadNacelle(renderer: WebGLRenderer, repaint: () => void, signal: AbortSignal) {
  const stage = await nacelleStage(renderer, repaint, signal, true)
  stage.daylight({ east: 0, north: 0, up: 1 })
  return stage
}
/** The nacelle in a Plants panel: the shared view (twin/view.ts) over its stage. */
export function useNacelleView(host: Ref<HTMLElement | undefined>, options: Options) {
  return useTwinView<NacelleStage>(host, { ...options, load: loadNacelle })
}
