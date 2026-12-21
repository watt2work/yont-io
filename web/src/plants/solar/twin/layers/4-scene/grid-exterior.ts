import { yardGeometry } from './yard-geometry'

// Illustrative outdoor grid bay. Local coordinates follow the buried MV feeder
// at the origin through the transformer to the outgoing three-phase line.
export function gridConnectionExterior() {
  const {box,drum,rod,finish}=yardGeometry()
  const zinc=0x839098, tank=0x687b79, concrete=0xb3afa4, dark=0x485258
  const ceramic=0x765c4a, conductor=0x949c9e, shell=0xd5d7cd
  box(0,.08,0,46,.16,36,0x9c998d)
  box(0,.18,-6,5,.12,23,0xb4afa2)

  // Incoming switchboard and protection/control room, opening onto the drive.
  box(3.4,.34,0,7.9,.38,4.7,concrete)
  box(3.4,1.91,0,7.45,2.78,3.9,shell)
  box(3.4,3.37,0,7.85,.16,4.23,dark)
  for(let i=0;i<5;i++){
    const x=.55+i*1.41
    box(x,1.82,1.98,1.31,2.37,.07,zinc)
    box(x,1.81,2.025,1.22,2.27,.04,shell)
    box(x+.45,1.64,2.06,.052,.32,.045,dark)
    for(let k=0;k<7;k++)box(x,2.34+k*.071,2.064,.92,.03,.042,dark)
  }
  // Sealed cable entry from the switchboard to the transformer's MV side.
  box(-4,.24,-.72,7.7,.17,.85,concrete)
  const tx=-9, tz=-1
  box(tx,.35,tz,10,.4,6.7,concrete)
  for(const z of [-3,3])box(tx,.66,tz+z,9.8,.45,.19,concrete)
  for(const x of [-4.8,4.8])box(tx+x,.66,tz,.19,.45,6.2,concrete)
  box(tx,2.55,tz,7.7,3.9,2.75,tank)
  box(tx,4.58,tz,7.95,.18,2.98,zinc)
  for(const side of [-1,1]){
    for(let j=0;j<32;j++)box(tx-3.6+j*.23,2.47,tz+side*1.64,.088,2.63,.78,tank)
    for(const y of [1.06,3.88])box(tx,y,tz+side*1.65,7.5,.16,.21,zinc)
  }
  rod(tx-3.2,5.29,tz-1.07,tx+3.2,5.29,tz-1.07,.46,tank)
  for(const dx of [-2,2])box(tx+dx,4.85,tz-1.07,.2,.67,.23,dark)

  function insulator(x:number,z:number,base:number,height:number) {
    drum(x,base+height/2,z,.135,height,ceramic)
    const skirts=Math.ceil(height/.18)
    for(let k=0;k<skirts;k++)drum(x,base+(k+.5)*height/skirts,z,.255,.075,ceramic)
    drum(x,base+height+.09,z,.105,.2,conductor)
  }
  // Three independent paths: HV bushings, breaker poles, overhead take-off.
  box(tx,.34,8,9,.38,2.65,concrete)
  box(tx,1.69,8,7.8,.28,.6,zinc)
  for(const dx of [-3,3])box(tx+dx,1.02,8,.27,1.37,.44,zinc)
  box(tx,1.21,7.36,1.62,1.26,.7,shell)
  function portal(z:number) {
    for(const x of [tx-6.3,tx+6.3]) {
      box(x,.34,z,1.8,.4,1.8,concrete)
      for(const dx of [-.44,.44])for(const dz of [-.44,.44])
        rod(x+dx,.5,z+dz,x+dx,11,z+dz,.067,zinc)
      for(let j=0;j<7;j++){
        const y=.5+j*1.5
        for(const dz of [-.44,.44])rod(x-.44,y,z+dz,x+.44,y+1.5,z+dz,.039,zinc)
        for(const dx of [-.44,.44])rod(x+dx,y,z-.44,x+dx,y+1.5,z+.44,.039,zinc)
      }
    }
    for(const y of [10.4,11.15])rod(tx-6.8,y,z,tx+6.8,y,z,.11,zinc)
    for(let k=0;k<12;k++)rod(tx-6.6+k*1.1,10.4,z,tx-5.5+k*1.1,11.15,z,.056,zinc)
  }
  portal(15);portal(54)
  for(const dx of [-3,0,3]){
    const x=tx+dx
    insulator(x,tz+.65,4.68,1.9)
    drum(x,2.72,8,.33,1.87,tank)
    insulator(x,7.65,3.64,1.52);insulator(x,8.35,3.64,1.52)
    rod(x,6.68,tz+.65,x,5.26,7.65,.052,conductor)
    for(const z of [15,54])insulator(x,z,8.82,1.53)
    rod(x,5.26,8.35,x,8.84,15,.049,conductor)
    for(let k=0;k<10;k++){
      const sag=(t:number)=>8.84-5.5*t*(1-t)
      rod(x,sag(k/10),15+3.9*k,x,sag((k+1)/10),15+3.9*(k+1),.043,conductor)
    }
  }
  // Yard boundary with a break at the access road on its north side.
  function fence(x:number,z:number,ex:number,ez:number){
    const n=Math.ceil(Math.hypot(ex-x,ez-z)/3)
    for(let k=0;k<=n;k++)box(x+(ex-x)*k/n,1.25,z+(ez-z)*k/n,.09,2.25,.09,zinc)
    for(const y of [.45,.95,1.45,1.95,2.35])rod(x,y,z,ex,y,ez,.023,zinc)
  }
  fence(-22,-17,-3,-17);fence(3,-17,22,-17)
  fence(-22,-17,-22,17);fence(22,-17,22,17);fence(-22,17,22,17)
  return finish()
}
