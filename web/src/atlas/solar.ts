import type { FeatureCollection, Polygon, Position } from 'geojson'
import type { Coordinates } from '../fleetMap'

const rad = Math.PI / 180
const day = 86400000
const wrap = (longitude: number) => ((longitude + 180) % 360 + 360) % 360 - 180

// NOAA Global Monitoring Laboratory, General Solar Position Calculations.
// All times are UTC, and longitude increases eastward.
export function sunAt(time: number) {
  const year = new Date(time).getUTCFullYear()
  const start = Date.UTC(year, 0)
  const days = (Date.UTC(year + 1, 0) - start) / day
  const gamma = 2 * Math.PI / days * ((time - start) / day - .5)
  const c = Math.cos, s = Math.sin
  const equation = 229.18 * (.000075 + .001868*c(gamma) - .032077*s(gamma) - .014615*c(2*gamma) - .040849*s(2*gamma))
  const declination = .006918 - .399912*c(gamma) + .070257*s(gamma) - .006758*c(2*gamma)
    + .000907*s(2*gamma) - .002697*c(3*gamma) + .00148*s(3*gamma)
  const minutes = (time - Math.floor(time / day) * day) / 60000
  return { declination, equation, longitude: wrap(180 - (minutes + equation) / 4) }
}
export type Sun = ReturnType<typeof sunAt>

export function localSun(sun: Sun, [lon, lat]: Coordinates) {
  const hour = (lon - sun.longitude) * rad, phi = lat * rad, dec = sun.declination
  const east = -Math.cos(dec) * Math.sin(hour)
  const north = Math.sin(dec)*Math.cos(phi) - Math.cos(dec)*Math.sin(phi)*Math.cos(hour)
  const up = Math.sin(dec)*Math.sin(phi) + Math.cos(dec)*Math.cos(phi)*Math.cos(hour)
  return { east, north, up, elevation: Math.asin(Math.max(-1, Math.min(1, up))) / rad,
    azimuth: (Math.atan2(east, north) / rad + 360) % 360 }
}

export function solarDay(time: number, [lon, lat]: Coordinates) {
  // Use the solar day at the site, including when its dawn or dusk falls on a different UTC date.
  const midnight = Math.floor((time + lon / 360 * day) / day) * day
  const noon = midnight + (720 - 4*lon)*60000
  const sun = sunAt(noon)
  const cosine = (Math.sin(-.833 * rad) - Math.sin(lat*rad)*Math.sin(sun.declination))
    / (Math.cos(lat*rad)*Math.cos(sun.declination))
  if (cosine < -1) return { polar: 'Kutup gündüzü' }
  if (cosine > 1) return { polar: 'Kutup gecesi' }
  const half = 4 * Math.acos(cosine) / rad * 60000
  const transit = noon - sun.equation * 60000
  return { rise: transit - half, set: transit + half }
}

// Make the night and twilight bands continuous across the date line. At each
// latitude the dark arc is symmetric about local solar midnight.
export function nightBands(sun: Sun): FeatureCollection<Polygon> {
  const features: FeatureCollection<Polygon>['features'] = []
  const midnight = wrap(sun.longitude + 180)
  for (const level of [0, -4, -8, -12]) {
    const rows: { lat: number; half: number }[] = []
    for (let lat = -90; lat <= 90; lat += 1) {
      const phi = lat * rad
      const cosine = (Math.sin(level*rad) - Math.sin(phi)*Math.sin(sun.declination))
        / (Math.cos(phi)*Math.cos(sun.declination))
      rows.push({ lat, half: 180 - Math.acos(Math.max(-1, Math.min(1, cosine))) / rad })
    }
    for (const shift of [-360, 0, 360]) {
      const centre = midnight + shift
      // Clip both edges on the same parallels, including the latitude where
      // the curved boundary crosses the antimeridian.
      const left: Position[] = [], right: Position[] = []
      function add(lat: number, half: number) {
        const a = Math.max(-180, centre-half), b = Math.min(180, centre+half)
        if (a <= b && half > 0) { left.push([a, lat]); right.push([b, lat]) }
      }
      for (let i = 0; i < rows.length; i++) {
        const row = rows[i], prev = rows[i-1]
        if (prev && prev.half !== row.half) {
          const fractions = [-180,180].map(edge => (Math.abs(edge-centre)-prev.half)/(row.half-prev.half))
            .filter(f => f > 0 && f < 1).sort((a,b) => a-b)
          for (const f of fractions) add(prev.lat + f, prev.half + (row.half-prev.half)*f)
        }
        if (row.half === 0 && Math.abs(centre) <= 180 && (prev?.half || rows[i+1]?.half)) {
          left.push([centre,row.lat]); right.push([centre,row.lat])
        } else add(row.lat, row.half)
      }
      if (left.length > 2) features.push({ type:'Feature', properties:{ level },
        geometry:{ type:'Polygon', coordinates:[[...left, ...right.reverse(), left[0]]] } })
    }
  }
  return { type:'FeatureCollection', features }
}
