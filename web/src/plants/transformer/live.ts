import type { Ref } from 'vue'

// Moves a live view on to the newest records. Moving the clock alone starts a new read with nothing kept,
// which empties the view (and drops its 3D model) every time; a refresh keeps the records until new ones come.
export function readOn(clock: Ref<number>, load: { loading: Ref<boolean>; refresh: () => void }) {
  if (load.loading.value) return
  clock.value = Date.now()
  load.refresh()
}
