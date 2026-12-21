// yont.io's illustrative stage sizes give the published 97:1 overall speed ratio.
// Fixed annulus, carrier input and sun output. Gear teeth and motion share these counts.
export const planetStages = [
  { sun:24, ring:72, radius:1.15 },
  { sun:18, ring:72, radius:.97 },
] as const
export const parallelStage = { wheel:97, pinion:20, wheelRadius:.89 } as const
export const planetTeeth = (stage: typeof planetStages[number]) => (stage.ring - stage.sun) / 2

export function gearPose(input: number) {
  function stagePose(stage: typeof planetStages[number], carrier: number) {
    return { carrier, sun:carrier*(1+stage.ring/stage.sun), planet:-carrier*stage.ring/planetTeeth(stage) }
  }
  const first = stagePose(planetStages[0], input)
  const second = stagePose(planetStages[1], first.sun)
  return { first, second, wheel:second.sun, output:-second.sun*parallelStage.wheel/parallelStage.pinion }
}

export const stageOptions=[
  {id:'first',name:'Giriş planet kademesi',inputRatio:1,outputRatio:4},
  {id:'second',name:'Ara planet kademesi',inputRatio:4,outputRatio:20},
  {id:'parallel',name:'Helisel çıkış çifti',inputRatio:20,outputRatio:97},
] as const
export type StageId=typeof stageOptions[number]['id']
export function stageLabels(id:StageId) {
  if(id==='parallel')return [{name:'Büyük dişli',teeth:parallelStage.wheel},{name:'Pinyon',teeth:parallelStage.pinion}]
  const stage=planetStages[id==='first'?0:1]
  return [{name:'Güneş dişlisi',teeth:stage.sun},{name:'Planet dişlisi',teeth:planetTeeth(stage)},{name:'Sabit çember',teeth:stage.ring}]
}
