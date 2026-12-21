import { Plane, Vector3, type Material } from 'three'
import { STEEL_CUT, ghostMaterial, sectionCaps } from '../tour/materials'

/** Models are drawn on a round grid (cm): the plane sits 0.7 mm off it, so a face lying where the cut is set (the RES
 * transformer yoke at 0.95 m) is not half cut, half kept from pixel to pixel. */
const OFF_GRID = .0007

const FAR = 1e5 // plane constant that clips nothing

/**
 * The cut of a machine section, one for every plant (HES turbine section, RES nacelle): a plane across an axis of
 * the machine, `offset` metres from its centre, taking off the side towards the eye. It follows the eye mirrored,
 * so from either side the same offset shows the same cut: 0 halves the machine, the top of the range shows it
 * whole. The x-ray ghosts (see-through housings) clip with it. `plain` draws the cut faces in each part's own
 * colour (the Plants views); otherwise the tour's hatch (sectionCaps).
 */
export function machineSection(centre = new Vector3(), plain = true) {
  const plane = new Plane(new Vector3(0, 1, 0), FAR), planes = [plane], capOn = { value: 0 }
  const cap = sectionCaps(capOn, plain)
  const steel = ghostMaterial('#a8d4e2', .05, .55, planes), concrete = ghostMaterial('#e4ddd0', .02, .3, planes)
  const axis = new Vector3(), normal = new Vector3(), toEye = new Vector3()
  let open = false, offset = 0
  return {
    planes,
    /**
     * Clips this material by the cut and draws its cut faces. `faces` false for a sheet (a pipe or casing drawn as one
     * plate, without a wall): what shows through its cut is its inside, lit, not a cut face.
     */
    clip(m: Material, tint = STEEL_CUT, faces = true) { m.clippingPlanes = planes; m.clipShadows = true; if (faces) cap(m, tint) },
    /** Cuts across this axis at `at` from the centre; undefined closes the cut (the machine whole). */
    set(across: Vector3 | undefined, at = 0) {
      open = !!across; offset = at + OFF_GRID; capOn.value = open ? 1 : 0; cap.open(open)
      if (across) axis.copy(across).normalize()
    },
    /** Turns the cut to the side the eye is on; true when the plane moved (draw again). */
    aim(eye: Vector3) {
      let constant = FAR
      normal.set(0, 1, 0)
      if (open) { // keep side·axis·(p − centre) ≤ offset: the far part, cut `offset` towards the eye
        const side = toEye.copy(eye).sub(centre).dot(axis) >= 0 ? 1 : -1
        normal.copy(axis).multiplyScalar(-side); constant = offset + side * axis.dot(centre)
      }
      if (normal.equals(plane.normal) && constant === plane.constant) return false
      plane.normal.copy(normal); plane.constant = constant
      return true
    },
    /** True where the cut has taken the point away: pick rays pass through. */
    cuts: (point: Vector3) => plane.distanceToPoint(point) < 0,
    /** The x-ray material of a housing: steel or concrete. */
    ghost: (stone = false) => stone ? concrete : steel,
    dispose() { steel.dispose(); concrete.dispose() },
  }
}
export type MachineSection = ReturnType<typeof machineSection>
