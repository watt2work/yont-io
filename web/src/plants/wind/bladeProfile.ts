import { bladeNodes, foilAxes, foilOrdinates } from './bladeData'

export const bladeLength = bladeNodes[bladeNodes.length-1][0]
/** Each layer's one colour, the same on the model and in the section's legend. */
export const BLADE_COLOURS = {
  laminate:'#d9c7a1', core:'#b69858', rootCore:'#b18c60', spar:'#3f5a63', web:'#7fa39a', copper:'#c4804a', insert:'#a2adb1', flange:'#7b878c',
} as const
/** What each numbered layer is, for the legend (message keys). */
export const LAYER_NOTES: Record<string,string> = {
  'Çelik kök burcu':'Kanadı yatağa bağlayan saplamaların gömülü yuvası.',
  'Cam elyaf laminat':'Kökte kalınlaşan kabuk; yükü burçlara dağıtır.',
  'Hatve flanşı':'Kanadı hatve yatağının iç bileziğine bağlayan halka.',
  'Taşıyıcı perde':'İki kiriş başlığını birleştirir, kesme yükünü taşır.',
  'Kiriş başlığı':'Kanadın eğilme yükünü taşıyan tek yönlü laminat.',
  'Sandviç çekirdek':'Kabuk panellerini hafif tutup burkulmaya karşı sertleştirir.',
  'Yıldırım iletkeni':'Uçtaki alıcıdan köke yıldırım akımını taşır.',
}
export const bladeSections = [
  {id:'root', name:'Kanat kökü', span:0, length:2.25, profile:'Cylinder', labels:['Çelik kök burcu','Cam elyaf laminat','Hatve flanşı'], colours:[BLADE_COLOURS.insert,BLADE_COLOURS.laminate,BLADE_COLOURS.flange], hull:[false,true,false]},
  {id:'shoulder', name:'Kanat omzu', span:14.35, length:3.1, profile:'DU 35', labels:['Taşıyıcı perde','Kiriş başlığı','Sandviç çekirdek'], colours:[BLADE_COLOURS.web,BLADE_COLOURS.spar,BLADE_COLOURS.core], hull:[false,false,true]},
  {id:'outer', name:'Dış kanat', span:47.15, length:2.25, profile:'NACA 64', labels:['Taşıyıcı perde','Kiriş başlığı','Yıldırım iletkeni'], colours:[BLADE_COLOURS.web,BLADE_COLOURS.spar,BLADE_COLOURS.copper], hull:[false,false,false]},
] as const
export type BladeSectionId = (typeof bladeSections)[number]['id']
/** The blade section's layers: the shell closed, its upper lid off, or the structure alone. */
export type BladeLayers = 'closed' | 'open' | 'core'
export const sectionFor = (id:unknown) => bladeSections.find(section=>section.id===id)

const mix = (a:number,b:number,t:number) => a+(b-a)*t
export const chordNode = (i:number, steps=32) => (1-Math.cos(Math.PI*i/steps))/2

function ordinate(foil:number, u:number, upper:boolean) {
  if(foil<=2) return (upper ? 1 : -1)*Math.sqrt(Math.max(0,u*(1-u)))
  const row=foilOrdinates[foil-3][upper ? 'upper' : 'lower']
  const at=Math.acos(1-2*u)*32/Math.PI
  const i=Math.min(31,Math.floor(at))
  return mix(row[i],row[i+1],at-i)
}

// Both the complete rotor and the cut section evaluate the same measured perimeter.
export function profileAt(span:number) {
  const distance=Math.max(0,Math.min(bladeLength,span))
  const right=bladeNodes.findIndex(node=>node[0]>=distance)
  const a=bladeNodes[Math.max(0,right-1)], b=bladeNodes[right]
  const f=a===b ? 0 : (distance-a[0])/(b[0]-a[0])
  const chord=mix(a[1],b[1],f)
  return {
    chord, twist:mix(a[2],b[2],f), curve:mix(a[4],b[4],f), sweep:mix(a[5],b[5],f),
    axis:mix(foilAxes[a[3]-1],foilAxes[b[3]-1],f),
    height:(u:number,upper:boolean)=>chord*mix(ordinate(a[3],u,upper),ordinate(b[3],u,upper),f),
  }
}

/**
 * The blade seen flat (span along x, 0..100; chord across y, 0..20, drawn wider than true for a strip): its outline
 * from the measured chord and the airfoil's pitch axis, and where each section is cut, for the section's locator.
 */
export function planform() {
  const k=7/Math.max(...bladeNodes.map(n=>n[1])), at=(span:number)=>span/bladeLength*100
  const lead=bladeNodes.map(n=>`${at(n[0]).toFixed(2)},${(10-foilAxes[n[3]-1]*n[1]*k*2).toFixed(2)}`)
  const trail=bladeNodes.map(n=>`${at(n[0]).toFixed(2)},${(10+(1-foilAxes[n[3]-1])*n[1]*k*2).toFixed(2)}`).reverse()
  return { outline:[...lead,...trail].join(' '), cuts:bladeSections.map(s=>({ id:s.id, x:at(s.span), width:Math.max(1.6,at(s.length)) })) }
}
