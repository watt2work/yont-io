import { modelledSite, type PreviewShot } from './modelledSites'
import type { AtlasSite } from './sites'

// Keep the current choice on in-portal navigation. A new document advances
// from the last site shown to this user in this tab.
const choices = new Map<string, { id: string; manual: boolean }>()
const storageKey = (subject: string) => 'yont-io.atlas.preview.' + subject

export function rememberPreview(subject: string, id: string, manual = true) {
  choices.set(subject, { id, manual })
  try { sessionStorage.setItem(storageKey(subject), id) }
  catch { history.replaceState({ ...history.state, [storageKey(subject)]: id }, '') }
}

export function choosePreview(subject: string, sites: AtlasSite[]) {
  const current = choices.get(subject)
  const models = sites.filter(site => site.point && site.model)
  const candidates = models.length ? models : sites
  if (!candidates.length) return
  if (current && (current.manual ? sites : candidates).some(site => site.id === current.id)) return current.id
  let previous: string | null
  try { previous = sessionStorage.getItem(storageKey(subject)) }
  catch { previous = history.state?.[storageKey(subject)] }
  const last = candidates.findIndex(site => site.id === previous)
  const next = last < 0
    ? candidates.find(site => site.technology === 'hydro') ?? candidates[0]
    : candidates[(last + 1) % candidates.length]
  rememberPreview(subject, next.id, false)
  return next.id
}

// Width of the subject in metres, with an oblique view of its characteristic
// structures. The frame's dimensions and latitude determine the map zoom.
const shots: Record<string, PreviewShot> = {
  hydro: { span: 195, pitch: 56, bearing: -34 },
  wind: { span: 635, pitch: 62, bearing: 23 },
  storage: { span: 56, pitch: 57, bearing: -29 },
  solar: { span: 194, pitch: 49, bearing: -32, at: [-17, -12, 1] },
  thermal: { span: 137, pitch: 55, bearing: 32, at: [-9, -4, 8] },
  exterior: { span: 185, pitch: 54, bearing: -28 },
}

export function previewCamera(site: AtlasSite, width: number, height: number, packageSpan?: number, orbit = 0) {
  if (!site.point || width <= 0 || height <= 0) return
  const kind = site.model === 'package' ? 'exterior' : site.thermal ? 'thermal' : site.technology
  const design = site.model === 'illustrative' ? modelledSite(site.exterior) : undefined
  const fallback = Object.hasOwn(shots, kind) ? shots[kind] : shots.exterior
  const shot = design?.technology === kind ? design.preview : fallback
  const span = site.model === 'package' && packageSpan ? packageSpan : shot.span
  const pixels = Math.min(width, height * 1.65)
  const bearing = site.bearing + shot.bearing + orbit
  const rad = Math.PI / 180, latitudeScale = Math.cos(site.point[1] * rad)
  let center = site.point
  let distance = 1.5 * height * span / pixels
  if (shot.at) {
    // MapLibre aims at the map plane. Extend the sightline through the target
    // to that plane as the camera orbits, especially on the 700 m Ege ridge.
    const [x, z, elevation] = shot.at
    const turn = site.bearing * rad, beyond = elevation * Math.tan(shot.pitch * rad)
    const east = x * Math.cos(turn) - z * Math.sin(turn) + beyond * Math.sin(bearing * rad)
    const south = x * Math.sin(turn) + z * Math.cos(turn) - beyond * Math.cos(bearing * rad)
    center = [site.point[0] + east / (111320 * latitudeScale), site.point[1] - south / 111320]
    distance += elevation / Math.cos(shot.pitch * rad)
  }
  const zoom = Math.log2(1.5 * height * 40075016.686 * latitudeScale / (512 * distance))
  const offset: [number, number] = [0, kind === 'wind' && !shot.at ? height * .18 : 0]
  return { center, zoom: Math.max(12.2, Math.min(20, zoom)), pitch: shot.pitch, bearing, offset }
}
