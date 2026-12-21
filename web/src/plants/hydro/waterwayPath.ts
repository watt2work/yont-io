import { CatmullRomCurve3, CurvePath, Vector3 } from 'three'
import type { francisUnit } from './francis'

const curve=(points:[number,number,number][])=>new CatmullRomCurve3(points.map(p=>new Vector3(...p)))
export function waterwayRoutes(unit: Pick<ReturnType<typeof francisUnit>,'scroll'|'draft'>){
  const supply=curve([[-22,6.53,0],[-18.5,6.53,0],[-16.1,6.53,0],[-14.6,6.48,0]])
  const penstock=curve([supply.getPoint(1).toArray(),[-13.6,6.32,0],[-12.15,5.22,0],[-9,2.25,0],[-7.55,1.31,0],unit.scroll.getPoint(0).toArray()])
  const tail=curve([unit.draft.getPoint(1).toArray(),[5.5,-2.2,0],[7,-1.94,.1],[9.5,-1.75,.08],[12.3,-1.65,0]])
  const main=new CurvePath<Vector3>()
  for (const section of [supply,penstock,unit.scroll,unit.draft,tail]) main.add(section)
  const bypass=curve([[-17.8,8.48,-4.9],[-15.3,8.57,-4.9],[-13.7,8.55,-4.9],[-12.8,8.2,-4.9],
    [-10.2,5.6,-4.9],[-5.6,1.05,-4.9],[-3.8,-.56,-4.9],[-1.7,-1.01,-4.9],[3.4,-1.10,-4.75],[7,-1.65,-3.3],[9,-1.78,-1]])
  return {supply,penstock,tail,main,bypass}
}
