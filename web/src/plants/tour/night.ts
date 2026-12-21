import { DirectionalLight, Group, HemisphereLight, MathUtils } from 'three'
import type { SunAt } from './types'

/**
 * The night over every outdoor tour scene (the site, the ridge, the valley), the same at every plant: once the sun
 * is down a cool moon from across the sky and a blue fill light the ground, the buildings and the machinery dimly,
 * so one still finds one's way and reads the shapes; the plant's own night sky stays dark, so it still feels like
 * night. Indoor scenes (a hall, a nacelle) have their lamps and get none of it.
 */
const MOON = 1.05, FILL = .9
export function nightLight() {
  const moon = new DirectionalLight('#b9c9ee', 0), fill = new HemisphereLight('#8da4d2', '#30343c', 0)
  const group = new Group()
  group.add(moon, moon.target, fill)
  return {
    group,
    /** The moon stands across the sky from the sun (the sun's opposite, kept well above the horizon). */
    set(sun: SunAt) {
      const dark = 1 - MathUtils.smoothstep(sun.up, -.14, .04)
      moon.position.set(-sun.east, Math.max(.45, -sun.up), sun.north).setLength(1000)
      moon.intensity = MOON * dark; fill.intensity = FILL * dark
      moon.visible = fill.visible = dark > 0
    },
  }
}
