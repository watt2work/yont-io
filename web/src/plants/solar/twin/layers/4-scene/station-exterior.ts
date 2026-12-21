import { yardGeometry } from './yard-geometry'
import { STATION_BAYS } from '../2-site'

// An outdoor compact station: segregated LV board, bunded oil transformer and MV switchgear.
// Assemble once, then share the finished geometry between station addresses.
export function stationExterior() {
  const {box,drum,finish}=yardGeometry()
  const metal=0x869494, oil=0x667974, trim=0x48555b, shell=0xd8dad1
  box(0,.07,0,15,.14,8.2,0x969487)
  box(0,.22,.1,12.9,.24,4.6,0xbcbab1)
  box(0,.12,2.98,12.9,.18,1.15,0xaba99d)
  for(const [x,w,doors] of [[STATION_BAYS.lv,3.3,4],[STATION_BAYS.mv,3.7,3]]){
    box(x,1.62,0,w,2.55,2.2,shell)
    box(x,2.96,0,w+.22,.15,2.41,trim)
    box(x,.48,0,w+.03,.26,2.24,trim)
    for(let i=0;i<doors;i++){
      const doorX=x+(i+.5-doors/2)*w/doors
      box(doorX,1.64,1.116,w/doors-.027,2.03,.04,metal)
      box(doorX,1.64,1.144,w/doors-.074,1.99,.026,shell)
      box(doorX+w/doors*.31,1.52,1.18,.038,.27,.055,trim)
      for(let j=0;j<6;j++)box(doorX,2.14+j*.055,1.17,w/doors*.65,.025,.035,trim)
      if(x>0)box(doorX,1.87,1.17,.23,.15,.03,0x34484b)
    }
  }
  // Containment kerb, tank, cooling banks and insulated terminal bushings.
  for(const z of [-1.52,1.52])box(0,.46,z,4.3,.25,.15,metal)
  for(const x of [-2.08,2.08])box(x,.46,0,.15,.25,3.04,metal)
  box(0,1.36,0,2.7,1.87,1.34,oil)
  box(0,2.34,0,2.84,.12,1.48,metal)
  for(const z of [-.83,.83]){
    for(let i=0;i<24;i++)box(-1.25+i*.109,1.36,z,.041,1.32,.37,oil)
    for(const y of [.65,2.07])box(0,y,z,2.71,.095,.14,metal)
  }
  for(let p=-1;p<=1;p++){
    const x=p*.62
    drum(x,2.64,.19,.087,.54,0x665952)
    for(let k=0;k<5;k++)drum(x,2.45+k*.092,.19,.153-k*.008,.047,0x867164)
    drum(x,2.96,.19,.047,.12,trim)
  }
  // Protective steel guard with a service gate on the access side.
  for(const x of [-2.13,0,2.13])box(x,1.42,1.72,.075,2.2,.08,trim)
  for(let j=0;j<40;j++)box(-2.08+j*.107,1.42,1.72,.017,2.06,.022,metal)
  for(const y of [.40,1.4,2.45])box(0,y,1.72,4.34,.049,.06,trim)
  return finish()
}
