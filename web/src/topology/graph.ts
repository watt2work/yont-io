import { language } from '../preferences'
import type { PlatformSite } from '../platform'
import catalog from './catalog.json'

type Label = string | { tr: string; en: string }
type Node = { name: Label; caption: Label; description: Label; icon: string; interface?:string; records?:string; boundary?:Label }
type Link = { from: string; to: string; label: Label; testOnly?: boolean }
type View = {
  id: string; name: Label; description: Label; direction: Label; initial: string
  inputs:string[]; guide:{title:Label;detail:Label}[]; availability?:string
  facilityNodes: string[]; layers: { name: Label; nodes: string[] }[]; links: Link[]
}
export type DiagramNode = Node & { key: string; id: string; site?: Pick<PlatformSite, 'id' | 'name'> }
export type DiagramLink = { from: DiagramNode; to: DiagramNode; label: Label; testOnly?: boolean }
export const glossary = catalog.glossary
export const topologyViews: View[] = catalog.views
const definitions: Record<string, Node> = catalog.nodes
export const label = (text: Label) => typeof text === 'string' ? text : text[language.value]
export const nodeName = (node: DiagramNode) => [node.site?.name, label(node.name)].filter(Boolean).join(' · ')

export function diagramFor(view: View, sites: Pick<PlatformSite, 'id' | 'name'>[]) {
  const instances = new Map<string, DiagramNode[]>()
  const layers = view.layers.map(layer => ({
    name: layer.name,
    nodes: layer.nodes.flatMap(id => {
      const base = { ...definitions[id], id, key: id }
      const nodes: DiagramNode[] = view.facilityNodes.includes(id)
        ? sites.map(site => ({ ...base, key: id + '/' + site.id, site }))
        : [base]
      instances.set(id, nodes)
      return nodes
    }),
  }))
  const links: DiagramLink[] = []
  for (const edge of view.links) {
    for (const from of instances.get(edge.from)!) {
      for (const to of instances.get(edge.to)!) {
        if (!from.site || !to.site || from.site.id === to.site.id) links.push({ ...edge, from, to })
      }
    }
  }
  return { layers, links, nodes: layers.flatMap(layer => layer.nodes) }
}
