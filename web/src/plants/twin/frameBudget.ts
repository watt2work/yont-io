import type { WebGLRenderer } from 'three'

/**
 * Keeps a 3D panel smooth on weak GPUs (integrated graphics). While the view moves the canvas may draw fewer
 * pixels: each second of moving frames is judged by its mean frame time (hitches capped at 0.1 s), the working
 * pixel ratio steps down when frames run long and back up when there is headroom (hitches left out), and a ratio that proved too
 * slow becomes the ceiling so it does not go back and forth. Once the view rests it draws at the screen's own ratio
 * again (up to 2): below it, a hi-DPI screen shows the machine soft.
 */
export function frameBudget(renderer: WebGLRenderer, top = Math.min(devicePixelRatio, 2), floor = .6) {
  let working = top, ceiling = top, shown = top, hold = 1, raised = false, sum = 0, count = 0
  renderer.setPixelRatio(top)
  function show(ratio: number) { if (ratio !== shown) { shown = ratio; renderer.setPixelRatio(ratio) } } // resizes the buffer
  function set(ratio: number) { working = ratio; hold = 1; sum = count = 0; show(ratio) }
  return {
    /** A frame drawn while the view moves, with its frame time in seconds. */
    moving(dt: number) {
      show(working)
      if (dt <= 0 || dt >= .1) return // a hitch (a shader compiled, a model loaded) says nothing of the GPU's pace
      hold -= dt
      if (hold > 0) return
      sum += Math.min(dt, .1); count++
      if (sum < 1) return
      const mean = sum / count
      sum = count = 0
      if (mean > 1 / 40 && working > floor) {
        if (raised) ceiling = working - .1
        raised = false; set(Math.max(floor, Math.round((working - .2) * 10) / 10))
      } else if (mean < 1 / 52 && working < ceiling) {
        raised = true; set(Math.min(ceiling, working + .1))
      } else raised = false
    },
    /** The view has stopped: a sharp picture again. */
    resting() { hold = 1; sum = count = 0; show(top) },
    /** A new scene or viewpoint: the ceiling a slow ratio set is lifted. */
    reset() { ceiling = top; raised = false },
  }
}
