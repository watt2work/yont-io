import type { Layout } from '../1-equipment'

// Layer 4 · Scene. How the 3D view walks the plant: site → block → rack → module → cell, and the yard equipment.
export type Part = 'pcs' | 'trafo' | 'mv' | 'line'
export const PART_COUNT: Record<Part, number> = { pcs: 8, trafo: 6, mv: 4, line: 6 }
/** Cooling and fire are per block, the other auxiliary systems are plant-wide. */
export type BosPart = 'hvac' | 'fire' | 'scada' | 'aux'
export const BOS_PARTS: BosPart[] = ['hvac', 'fire', 'scada', 'aux']
export const isBos = (kind: string): kind is BosPart => (BOS_PARTS as string[]).includes(kind)
export type Level = 'site' | 'block' | 'rack' | 'module' | 'cell' | Part | BosPart
/** `block` also numbers the PCS, cable line or transformer a part view belongs to. */
export type Path = { part?: Part | BosPart; block?: number; rack?: number; module?: number; cell?: number; component?: number }
const componentCounts = { ...PART_COUNT, hvac: 3, fire: 3, scada: 3, aux: 3 }

// Units are addressed as "kind:number", e.g. "block:2", "pcs:2", "trafo:1" or "part:3".
export function parseKey(key: string) {
  const [kind = '', n = '0'] = key.split(':')
  return { kind, n: Number(n) }
}
export function levelOf(path: Path): Level {
  return path.part ?? (path.cell ? 'cell' : path.module ? 'module' : path.rack ? 'rack' : path.block ? 'block' : 'site')
}
export function openUnit(path: Path, key: string): Path {
  const { kind, n } = parseKey(key)
  const level = levelOf(path)
  if (level === 'site') {
    if (kind === 'block') return { block: n }
    if (kind === 'pcs' || kind === 'line' || kind === 'trafo' || isBos(kind)) return { part: kind, block: n }
    if (kind === 'mv') return { part: kind }
  }
  if (level === 'block' && kind === 'rack') return { ...path, rack: n }
  if (level === 'rack' && kind === 'module') return { ...path, module: n }
  if (level === 'module' && kind === 'cell') return { ...path, cell: n }
  if (path.part && kind === 'part' && Number.isInteger(n) && n >= 1 && n <= componentCounts[path.part]) {
    return path.component === n ? path : { ...path, component: n }
  }
  return path
}
export function upPath(path: Path): Path {
  const { part, block, rack, module, cell, component } = path
  if (part && component) return block === undefined ? { part } : { part, block }
  if (path.part) return {}
  if (cell) return { block, rack, module }
  if (module) return { block, rack }
  if (rack) return { block }
  return {}
}
/** The key that names where a path points, as seen from one level up. */
export function keyOfPath(to: Path) {
  if (to.component) return `part:${to.component}`
  const where = levelOf(to)
  if (where === 'mv') return 'mv:1'
  if (isBos(where)) return `${where}:${to.block ?? 1}`
  if (where === 'pcs' || where === 'line' || where === 'trafo') return `${where}:${to.block}`
  if (where === 'site') return ''
  return `${where}:${to[where]}`
}
const keys = (kind: string, count: number) => Array.from({ length: count }, (_, i) => `${kind}:${i + 1}`)
export function childGroups(level: Level, blocks: number, layout: Layout, transformers: number): { kind: string; keys: string[] }[] {
  if (level === 'site') return [
    { kind: 'block', keys: keys('block', blocks) }, { kind: 'pcs', keys: keys('pcs', blocks) },
    { kind: 'line', keys: keys('line', blocks) }, { kind: 'equipment', keys: [...keys('trafo', transformers), 'mv:1'] },
    { kind: 'bos', keys: [...keys('hvac', blocks), ...keys('fire', blocks), 'scada:1', 'aux:1'] },
  ]
  if (level === 'block') return [{ kind: 'rack', keys: keys('rack', layout.racks) }]
  if (level === 'rack') return [{ kind: 'module', keys: keys('module', layout.modules) }]
  if (level === 'module') return [{ kind: 'cell', keys: keys('cell', layout.cells) }]
  if (level === 'cell') return []
  return [{ kind: 'part', keys: keys('part', componentCounts[level]) }]
}

/** On the way from the current view down to a target unit, the child to follow next; null if the target is not below. */
export function stepToward(path: Path, target: Path): string | null {
  const level = levelOf(path)
  if (target.part) return level === 'site' ? (target.part === 'mv' ? 'mv:1' : `${target.part}:${target.block}`) : null
  if (!target.block || path.part) return null
  if (level === 'site') return `block:${target.block}`
  if (path.block !== target.block) return null
  if (level === 'block') return target.rack ? `rack:${target.rack}` : null
  if (path.rack !== target.rack) return null
  if (level === 'rack') return target.module ? `module:${target.module}` : null
  if (path.module !== target.module) return null
  if (level === 'module') return target.cell ? `cell:${target.cell}` : null
  return null
}
