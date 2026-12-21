import {
  MeshStandardMaterial, RepeatWrapping, SRGBColorSpace, TextureLoader, Vector2, type Texture,
} from 'three'
import floorColor from '../thermal/media/workshop-floor.webp'
import floorNormal from '../thermal/media/workshop-floor-normal.webp'
import deckColor from './media/surfaces/deck-color.webp'
import deckNormal from './media/surfaces/deck-normal.webp'
import deckArm from './media/surfaces/deck-arm.webp'
import castColor from './media/surfaces/concrete-color.webp'
import castNormal from './media/surfaces/concrete-normal.webp'
import castArm from './media/surfaces/concrete-arm.webp'
import bedColor from './media/surfaces/bedrock-color.webp'
import bedNormal from './media/surfaces/bedrock-normal.webp'
import bedArm from './media/surfaces/bedrock-arm.webp'
import paintColor from './media/surfaces/paint-color.webp'
import paintNormal from './media/surfaces/paint-normal.webp'
import paintArm from './media/surfaces/paint-arm.webp'

function surface(color: string, normal: string, arm: string, relief: number, tint: string,repaint:()=>void) {
    const loader = new TextureLoader()
    const [map, normalMap, roughnessMap] = [color, normal, arm].map(url => {
      const tex = loader.load(url, repaint)
      tex.wrapS = tex.wrapT = RepeatWrapping
      tex.anisotropy = 4
      return tex
    })
    map.colorSpace = SRGBColorSpace
    return new MeshStandardMaterial({
      color: tint, map, normalMap, normalScale: new Vector2(relief, relief),
      roughnessMap, aoMap: roughnessMap, aoMapIntensity: .65, roughness: .95,
    })
}
export const concreteMaterial=(repaint:()=>void)=>surface(castColor,castNormal,castArm,.8,'#e4e7e7',repaint)
export const rockMaterial=(repaint:()=>void)=>surface(bedColor,bedNormal,bedArm,.72,'#aeb3a7',repaint)
export function deckMaterial(repaint:()=>void){
  const material=surface(deckColor,deckNormal,deckArm,.56,'#b1bdc4',repaint)
  material.metalness=.75;material.metalnessMap=material.roughnessMap
  return material
}
export function hallFloor(repaint:()=>void) {
  const loader=new TextureLoader(),map=loader.load(floorColor,repaint),normalMap=loader.load(floorNormal,repaint)
  for(const tex of [map,normalMap]){tex.wrapS=tex.wrapT=RepeatWrapping;tex.anisotropy=4}
  map.colorSpace=SRGBColorSpace
  return new MeshStandardMaterial({map,normalMap,normalScale:new Vector2(.26,.26),color:'#cac9bf',roughness:.78})
}
export function civilMaterials(repaint: () => void) {
  return {
    concrete: concreteMaterial(repaint),
    rock: surface(bedColor, bedNormal, bedArm, 1.15, '#c5cdcc',repaint),
  }
}

export { projectSurface } from './surfaceProjection'

// Painted steel: one neutral-grey paint layer (CC0 Blue Metal Plate, graded to grey: mottling, plate seams,
// chipped edges) shared by every painted part and tinted by the material colour. UVs are in metres / 2 m
// (see projectSurface), the same scale as the old plant library.
let paint: { map: Texture; normalMap: Texture; roughnessMap: Texture } | undefined
const paintWaiting = new Set<() => void>()
export function paintMaps(repaint?: () => void) {
  if (repaint) paintWaiting.add(repaint)
  if (!paint) {
    const loader = new TextureLoader()
    let left = 3
    const done = () => { if (--left === 0) { for (const r of paintWaiting) r(); paintWaiting.clear() } }
    const [map, normalMap, roughnessMap] = [paintColor, paintNormal, paintArm].map(url => {
      const tex = loader.load(url, done)
      tex.wrapS = tex.wrapT = RepeatWrapping
      tex.anisotropy = 4
      return tex
    })
    map.colorSpace = SRGBColorSpace
    paint = { map, normalMap, roughnessMap }
  }
  return paint
}
/** The paint layer averages 0.62 (linear): lift the tint so the painted colour stays the one asked for. */
export const PAINT_LIFT = 1 / .62
export function paintedSteel(color: string, repaint?: () => void, options: { roughness?: number; metalness?: number; relief?: number } = {}) {
  const m = new MeshStandardMaterial({ color, ...paintMaps(repaint), roughness: options.roughness ?? 1.55, metalness: options.metalness ?? .25 })
  m.color.multiplyScalar(PAINT_LIFT)
  m.normalScale.setScalar(options.relief ?? .55)
  return m
}
