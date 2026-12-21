import type { Box3, Raycaster } from 'three'
import type { InspectPart } from '../twin/inspect'
import { partGroup, partInfo, partName } from '../twin/partPick'
import type { Inspection } from './types'

/** What the tour needs of a scene's machine: the shared inspection tools (twin/inspect.ts), or a stage over them. */
export type TourTools = {
  parts: Map<string, InspectPart>
  setXray(on: boolean): void
  setFocus(id?: string): void
  setIsolated(id?: string): void
  deep(): boolean
  bounds(id: string): Box3
  pick(ray: Raycaster): string | undefined
}

/** A section mode of the tour: its button label, its hint and, for a moving plane, the plane's range [min, max, step] in metres. */
export type TourSection = [label: string, hint: string, range?: [number, number, number]]

/**
 * The tour's inspection over a scene's machine, the same for every plant: the section buttons the plant names, the
 * x-ray, focus and isolate of the shared tools, and the part card with the other parts of its group.
 */
export function tourInspection(tools: TourTools, options: {
  sections: Record<string, TourSection>
  rangeLabel: string
  xrayHint: string
  setSection(mode: string, at: number): void
}): Inspection {
  return {
    sections: Object.entries(options.sections).map(([id, [label, hint]]) => ({ id, label, hint })),
    range: mode => options.sections[mode]?.[2],
    rangeLabel: options.rangeLabel,
    xrayHint: options.xrayHint,
    setSection: (mode, at) => options.setSection(mode, at),
    setXray: on => tools.setXray(on),
    setFocus: id => tools.setFocus(id),
    setIsolated: id => tools.setIsolated(id),
    deep: () => tools.deep(),
    bounds: id => tools.bounds(id),
    pick: ray => tools.pick(ray),
    card(id) {
      const part = tools.parts.get(id)
      if (!part) return undefined
      const peers = [...tools.parts.values()].filter(p => p.group === part.group && p.id !== id)
      return { title: partName(part), subtitle: partGroup(part), info: partInfo(part), channels: part.channels, items: peers.map(p => ({ id: p.id, name: partName(p) })) }
    },
  }
}
