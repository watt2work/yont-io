// Layer 2 · Site. Where the plant stands and where the sun is. The layout is worked out from the plant alone.
export const SITE = { latitude: 38 }

export type Sun = { east: number; north: number; up: number; altitudeDeg: number; azimuthDeg: number }

const RAD = Math.PI / 180

/** Sun for a date (YYYY-MM-DD) and a local solar time in hours, at a latitude in degrees. Solar time: noon is when the
 *  sun is highest, so no time zone or equation-of-time shift is applied. */
export function sunAt(date: string, hour: number, latitude = SITE.latitude): Sun {
  const [y, m, d] = date.split('-').map(Number)
  const day = Math.round((Date.UTC(y || 2026, (m || 6) - 1, d || 21) - Date.UTC(y || 2026, 0, 0)) / 86_400_000)
  const decl = 23.44 * RAD * Math.sin(((2 * Math.PI) / 365) * (284 + day))
  const hourAngle = (hour - 12) * 15 * RAD, lat = latitude * RAD
  const east = -Math.cos(decl) * Math.sin(hourAngle)
  const north = Math.sin(decl) * Math.cos(lat) - Math.cos(decl) * Math.sin(lat) * Math.cos(hourAngle)
  const up = Math.sin(decl) * Math.sin(lat) + Math.cos(decl) * Math.cos(lat) * Math.cos(hourAngle)
  return { east, north, up, altitudeDeg: Math.asin(Math.max(-1, Math.min(1, up))) / RAD, azimuthDeg: (Math.atan2(east, north) / RAD + 360) % 360 }
}

/** Above this the sun lights the site; below it the plant is in twilight or night. */
export const SUN_UP = 0.02

/** Where the twin opens: beside an inverter, a little above the rows, while the sun is up; over the whole site when it
 *  is down (a close view at night shows little). */
export const openingView = (date: string, hour: number): 'field' | 'site' => (sunAt(date, hour).up > SUN_UP ? 'field' : 'site')

/** Angle a one-axis tracker (axis north–south) takes to face the sun, in degrees, positive towards the east. Flat when the
 *  sun is down. Plain tracking: no backtracking. */
export function trackerAngleDeg(sun: Sun, maxAngleDeg: number) {
  if (sun.up <= SUN_UP) return 0
  const angle = Math.atan2(sun.east, sun.up) / RAD
  return Math.max(-maxAngleDeg, Math.min(maxAngleDeg, angle))
}
