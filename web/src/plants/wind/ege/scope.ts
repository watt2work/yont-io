import type { AssemblyId } from '../assemblies'
import type { Part } from './tour'

// Where the Plants assemblies and the section view's areas sit in the nacelle GLB: tests on a part's group
// (path[0] · path[1] of the pipeline's part extras, plants/res/nacelle.py).
type Test = (group: string) => boolean
const is = (...names: string[]): Test => group => names.includes(group)
const under = (top: string, ...except: string[]): Test => group => group.startsWith(top) && !except.includes(group)

/** Plants assemblies (component cards) -> their part groups. */
export const ASSEMBLY: Record<AssemblyId, Test> = {
  rotor: under('Göbek'),
  bearing: is('Aktarma organları · Ana yatak', 'Aktarma organları · Ana mil'),
  gearbox: is('Aktarma organları · Dişli kutusu'),
  generator: is('Aktarma organları · Jeneratör', 'Aktarma organları · Fren ve kaplin'),
  yaw: under('Sapma sistemi', 'Sapma sistemi · Kule tepesi'),
}

export type Area = { id: string; name: string; test: Test; assembly?: AssemblyId }
/** The nacelle section's focus list: the drivetrain from the hub back, then what stands around it. */
export const AREAS: Area[] = [
  { id: 'rotor', name: 'Göbek ve kanat açısı sistemi', test: ASSEMBLY.rotor, assembly: 'rotor' },
  { id: 'bearing', name: 'Ana mil ve ana yatak', test: ASSEMBLY.bearing, assembly: 'bearing' },
  { id: 'gearbox', name: 'Dişli kutusu', test: ASSEMBLY.gearbox, assembly: 'gearbox' },
  { id: 'brake', name: 'Fren ve kaplin', test: is('Aktarma organları · Fren ve kaplin') },
  { id: 'generator', name: 'Jeneratör', test: is('Aktarma organları · Jeneratör', 'Şase ve kapak · Aktarma organları'), assembly: 'generator' },
  { id: 'yaw', name: 'Sapma sistemi', test: ASSEMBLY.yaw, assembly: 'yaw' },
  { id: 'electrical', name: 'Elektrik ve trafo', test: under('Elektrik') },
  { id: 'systems', name: 'Hidrolik ve soğutma', test: under('Hidrolik ve soğutma') },
  { id: 'structure', name: 'Şase ve kapak', test: under('Şase ve kapak', 'Şase ve kapak · Aktarma organları') },
]
export const areaOf = (group: string) => AREAS.find(area => area.test(group))

/**
 * The drivetrain layout: each station of the shaft line pulled apart along the shaft, metres from the gearbox
 * (the hub forward, the generator back), and the yaw system dropped below it. The rotor shows its hub and pitch
 * system without the spinner and blades, so the line reads from the hub flange to the generator.
 */
export const LINE: { id: string; name: string; test: Test; along?: number; drop?: number; assembly?: AssemblyId }[] = [
  { id: 'rotor', name: 'Göbek', test: is('Göbek · Göbek dökümü', 'Göbek · Kanat açısı sistemi'), along: 2.7, assembly: 'rotor' },
  { id: 'bearing', name: 'Ana mil ve yatak', test: ASSEMBLY.bearing, along: 1.35, assembly: 'bearing' },
  { id: 'gearbox', name: 'Dişli kutusu', test: ASSEMBLY.gearbox, along: 0, assembly: 'gearbox' },
  { id: 'brake', name: 'Fren ve kaplin', test: is('Aktarma organları · Fren ve kaplin'), along: -1.1 },
  { id: 'generator', name: 'Jeneratör', test: is('Aktarma organları · Jeneratör', 'Şase ve kapak · Aktarma organları'), along: -2.3, assembly: 'generator' },
  { id: 'yaw', name: 'Sapma sistemi', test: ASSEMBLY.yaw, drop: -1.7, assembly: 'yaw' },
]
export const stationOf = (part: Part) => LINE.find(station => station.test(part.group))
