import { combustionLiner, condenserTubeCenters, finnedTube, impellerVane, openCondenserTube, pumpVolute, statorPack, tubeSheet } from './machinedDetails'
import type { EquipmentId } from './equipment'
import { type AssemblyView, parts } from './inspection'
import { machineryKit, type MachineryKit, type Finish } from './machineryKit'

const tau=Math.PI*2

// Welded feet attach each assembly to two fixed longitudinal skid rails.
function foot(k:MachineryKit,x:number,z:number,top:number) {
  k.block('iron',x,-1.77,z,.68,.13,.45)
  k.block('steel',x,(top-1.72)/2,z,.19,top+1.72,.28)
  k.block('iron',x,top,z,.60,.12,.37)
  for (const dx of [-.23,.23]) k.cylinder('bright',[x+dx,-1.70,z],[x+dx,-1.63,z],.065,true)
}
function sleeper(k:MachineryKit,x:number,top:number,width=1.66) {
  k.block('iron',x,-1.79,0,.65,.15,2.66)
  for(const z of [-width/2,width/2]) foot(k,x,z,top)
}
// Both split lines are bolted to the lower casing. The outboard cover can be
// lifted without taking the bearing pedestal or its oil feed with it.
function splitJoint(k:MachineryKit, x0:number, x1:number, radius0:number, radius1:number) {
  for (const side of [-1,1]) {
    const y0=side*radius0, y1=side*radius1
    k.cylinder('iron',[x0,y0,0],[x1,y1,0],.076)
    const count=Math.ceil((x1-x0)/.36)
    for(let i=0;i<=count;i++) {
      const t=i/count, x=x0+(x1-x0)*t, y=y0+(y1-y0)*t
      k.block('iron',x,y,0,.17,.14,.25)
      k.cylinder('bright',[x,y,.125],[x,y,.165],.071,true)
    }
  }
}
function gas(k:MachineryKit) {
  k.part('filter')
  sleeper(k,-5.59,-1.26)
  k.block('iron',-5.58,-.1,-1.04,2.2,2.65,.15)
  for(const y of [-1.26,1.15])k.block('blue',-5.56,y,0,2.36,.18,2.4)
  for(const x of [-6.63,-4.55])for(const z of [-1.08,1.08])k.block('steel',x,-.07,z,.13,2.58,.13)
  for (let bay=0;bay<3;bay++) {
    const left=-6.57+bay*.688
    for(let fold=0;fold<12;fold++) {
      const x=left+fold*.055
      k.block('ivory',x,-.05,.02,.038,2.16,1.72,[0,fold%2?.23:-.23,0])
    }
    for(const y of [-1.12,1.02]) k.block('graphite',left+.33,y,.84,.69,.07,.08)
    k.block('iron',left,-.05,.88,.045,2.20,.06)
  }
  k.cover(()=>{for(let i=0;i<13;i++) k.block('steel',-5.58,-1.09+i*.176,1.08,2.02,.07,.24,[-.55,0,0])})
  k.casing('steel',[[-4.55,1.12],[-4.31,1.32],[-3.86,1.27]])
  k.part('compressor')
  sleeper(k,-3.08,-.92)
  k.casing('steel',[[-3.9,1.36],[-3.65,1.42],[-2,1.16],[-.62,.95]])
  k.rotor(()=>{
    k.turn('iron',[[-4.15,.08],[-3.92,.35],[-3.5,.44],[-.62,.54],[-.46,.28]])
    k.wheels(-3.65,-.77,10,.52,1.27,.88,'bright',26)
  })
  for(let row=0;row<9;row++) {
    const fraction=row/9, x=-3.49+row*.32, tip=1.255-.39*fraction
    k.vaneRow(x,.54,tip,25,'steel',true,.12)
    k.turn('graphite',[[x-.055,tip],[x-.055,tip+.06],[x+.055,tip+.06],[x+.055,tip]],0,0,Math.PI/2,Math.PI)
  }
  splitJoint(k,-3.76,-.71,1.37,.96)
  for(const x of [-3.86,-2.46,-.62])k.flange('steel',x,0,0,1.04+(-x-.62)*.123,.10,14)
  k.part('combustor')
  k.casing('iron',[[-.54,.98],[-.2,1.42],[1.37,1.42],[1.68,1.08]])
  const liner=combustionLiner()
  for(let can=0;can<9;can++) {
    const a=can*tau/9, cy=Math.cos(a)*.86, cz=Math.sin(a)*.86
    k.place(liner,'hotAlloy',[.50,cy,cz])
    for(const x of [-.26,.15,.77,1.25]) k.ring('steel',x,cy,cz,.307,.020)
    k.turn('hotAlloy',[[1.21,.305],[1.36,.31],[1.59,.234],[1.66,.215]],cy,cz)
    // A hollow bellmouth and a swirl cup leave the injector visible from the inlet.
    k.turn('graphite',[[-.43,.30],[-.34,.32],[-.24,.30],[-.24,.24],[-.43,.235]],cy,cz)
    k.axial('brass',-.36,cy,cz,.081,.22)
    for(let j=0;j<9;j++) {
      const swirl=j*tau/9
      k.block('steel',-.32,cy+.16*Math.cos(swirl),cz+.16*Math.sin(swirl),.15,.16,.032,[swirl,.45,0])
    }
    k.elbow('steel',[[-.38,cy,cz],[-.52,cy*1.12,cz*1.12],[-.44,cy*1.48,cz*1.48]],.046)
  }
  k.ring('copper',-.43,0,0,1.29,.107)
  k.elbow('copper',[[-.42,1.24,.12],[-.42,1.58,.16],[.1,1.6,.22],[.8,1.6,.22]],.10)
  k.part('hot-section')
  sleeper(k,3.92,-1.15)
  k.casing('iron',[[1.63,1.10],[2.1,1.08],[3.8,1.38],[4.12,1.49],[5.59,1.61]])
  k.rotor(()=>{k.axial('steel',3.70,0,0,.38,4.5);k.wheels(1.85,3.82,6,.49,.98,1.32,'hotAlloy',28)})
  splitJoint(k,1.78,3.90,1.13,1.42)
  for(let n=0;n<5;n++) k.vaneRow(2.04+n*.391,.55,1.01+.07*n,25,'graphite',true)
  for(const [x,r] of [[1.7,1.16],[3.92,1.46],[5.57,1.68]])k.flange('steel',x,0,0,r,.11)
  k.turn('steel',[[4.05,.46],[4.8,.44],[5.53,.11]])
  for(const a of [0,2.1,4.2])k.cylinder('steel',[4.67,.36*Math.cos(a),.36*Math.sin(a)],[4.67,1.46*Math.cos(a),1.46*Math.sin(a)],.075)
}

function hrsg(k:MachineryKit) {
  // Gas enters on the left. The feedwater path starts at the opposite (economizer) end.
  const fin=finnedTube()
  function bank(id:string,x:number,width:number,finish:Finish,rows:number) {
    k.part(id)
    sleeper(k,x,-1.54)
    const left=x-width/2,right=x+width/2
    for(const z of [-1.02,.04,1.00]) {
      k.axial('steel',x,1.36,z,.12,width+.18)
      k.axial('iron',x,-1.16,z,.12,width+.18)
      for(let i=0;i<rows;i++) {
        const px=left+.10+i*(width-.2)/(rows-1)
        if(z===1.00) k.place(fin,finish,[px,.107,z])
        else k.cylinder(finish,[px,-1.15,z],[px,1.37,z],.061)
        if (i%2===1 && i<rows-1)
          k.elbow(finish,[[px,-1.13,z],[px,-1.33,z],[px+.07,-1.37,z],[px+(width-.2)/(rows-1),-1.13,z]],.056)
        if(i%2===0 && i<rows-1)
          k.elbow(finish,[[px,1.33,z],[px,1.5,z],[px+.13,1.54,z],[px+(width-.2)/(rows-1),1.33,z]],.052)
      }
    }
    for(const col of [left-.08,right+.08])for(const z of [-1.4,1.4])k.block('iron',col,.02,z,.12,3.4,.16)
    k.block('steel',x,.04,-1.51,width+.1,3.32,.095)
    k.block('steel',x,-1.55,0,width+.18,.12,3.06)
    for(const h of [-1.47,1.55])k.block('steel',x,h,1.46,width+.18,.15,.13)
    k.cover(()=>{
      k.block('steel',x,1.67,0,width+.2,.16,3.12)
      k.block('steel',x,.1,1.49,width+.15,3.05,.095)
      for(let i=0;i<7;i++)k.block('bright',left+i*width/6,.1,1.55,.033,3.07,.035)
      k.block('iron',x,.31,1.59,.85,.95,.09)
      k.block('steel',x,.31,1.65,.74,.83,.07)
      for(const dx of [-.30,.30]) for(const dy of [-.3,.3])
        k.cylinder('bright',[x+dx,.31+dy,1.69],[x+dx,.31+dy,1.74],.038,true)
      k.elbow('iron',[[x+.16,.33,1.68],[x+.16,.33,1.81],[x+.16,.52,1.81],[x+.16,.52,1.68]],.033)
    })
    // Open bar grating lets the bank remain visible through the access platform.
    k.block('graphite',x,-1.25,1.87,width+.12,.12,.09)
    for(let dx=left;dx<=right;dx+=.12) k.block('iron',dx,-1.23,1.67,.034,.074,.52)
    for(const dx of [left,right]) k.cylinder('safety',[dx,-1.19,1.90],[dx,-.39,1.90],.028)
    for(const h of [-.74,-.38]) k.cylinder('safety',[left,h,1.90],[right,h,1.90],.030)
  }
  bank('economizer',3.18,2.48,'steel',16)
  k.elbow('water',[[4.85,-1.25,1.12],[4.52,-1.25,1.12],[4.38,-1.16,.96],[4.18,-1.16,.96]],.13)
  k.cylinder('iron',[5.15,-.2,-.45],[5.15,2.0,-.45],.53)
  for(let y=0;y<2.05;y+=.48)k.cylinder('steel',[5.15,y,-.45],[5.15,y+.06,-.45],.55)
  bank('evaporator',0,3.15,'bright',17)
  for(const x of [-1.23,-.62,0,.62,1.23])
    k.elbow('steel',[[x,1.35,-.98],[x,1.83,-.97],[x,2.01,-.67],[x,2.16,-.3]],.105)
  k.part('drum')
  k.casing('bright',[[-2.2,.10],[-2.1,.4],[-1.75,.62],[1.76,.62],[2.1,.42],[2.21,.1]],2.53,-.25)
  for(const x of [-1.58,1.58])k.flange('steel',x,2.53,-.25,.65,.10)
  k.block('steel',0,2.48,-.20,3.6,.055,.83)
  for(let x=-1.42;x<1.5;x+=.39) {
    k.turn('graphite',[[x-.075,.20],[x+.075,.20]],2.53,-.21)
    k.cylinder('iron',[x,2.27,-.13],[x,2.69,-.13],.158)
    k.cylinder('bright',[x,2.69,-.13],[x,2.75,-.13],.115)
    k.elbow('steel',[[x-.16,2.49,.10],[x-.11,2.55,.05],[x,2.55,.015]],.062)
    for(let j=0;j<4;j++) k.block('steel',x-.14+j*.077,2.84,-.18,.035,.22,.44,[0,0,.24])
  }
  for(const x of [-1.36,1.36])
    k.elbow('iron',[[x,2.14,-.4],[x,1.93,-.59],[x,1.63,-.97],[x,1.45,-.97]],.115)
  k.elbow('bright',[[.12,3.0,-.17],[.12,3.2,-.17],[-.18,3.3,-.18],[-.62,3.30,-.18]],.14)
  bank('superheater',-3.17,2.48,'hotAlloy',14)
  k.elbow('bright',[[-2.18,1.36,1],[-2.22,1.91,1],[-2.59,2.10,.81],[-3.79,2.10,.81],[-4.46,2.10,.81]],.17)
  for(const x of [-2.85,-3.81,-4.41])k.flange('steel',x,2.10,.81,.24,.075,6)
}

function steam(k:MachineryKit) {
  k.part('admission')
  sleeper(k,-4.96,-.56,1.20)
  k.casing('steel',[[-5.65,.7],[-5.32,.88],[-4.63,.91],[-4.35,.82]])
  k.elbow('bright',[[-6.24,1.82,.12],[-5.23,1.82,.12],[-4.94,1.71,.12],[-4.9,1.31,.06],[-4.9,.74,0]],.31)
  for(const x of [-6.18,-5.6])k.flange('steel',x,1.82,.12,.41,.09,8)
  k.cylinder('steel',[-5.27,.59,-.28],[-5.27,1.02,-.28],.36)
  k.part('expansion')
  sleeper(k,-2.51,-.74,1.30)
  k.casing('steel',[[-4.37,.80],[-3.53,.94],[-2.15,1.07],[-1.35,1.23],[-.42,1.65],[.18,1.69]])
  k.rotor(()=>{k.axial('bright',-1.99,0,0,.30,5.12);k.wheels(-4.17,-.03,12,.44,.72,1.58,'bright',30)})
  for(let i=0;i<11;i++) k.vaneRow(-3.985+i*.377,.47,.75+i*.075,28,'graphite',true)
  splitJoint(k,-4.26,-.02,.82,1.67)
  for(const [x,r] of [[-4.32,.85],[-2.8,1.03],[-1.61,1.19],[.15,1.73]]) k.flange('iron',x,0,0,r,.09,14)
  k.block('iron',-.44,-1.38,-.20,1.24,.84,1.68)
  k.part('coupling')
  k.rotor(()=>{
    k.axial('bright',1.01,0,0,.265,1.81)
    for(const x of [.76,1.09])k.axial('steel',x,0,0,.53,.24)
    k.axial('gasket',.93,0,0,.51,.065)
    for(let i=0;i<10;i++) {
      const a=i*tau/10,cy=.42*Math.cos(a),cz=.42*Math.sin(a)
      k.cylinder('iron',[.61,cy,cz],[1.28,cy,cz],.087,true)
    }
  })
  for(const x of [.40,1.48]) {
    k.block('blue',x,-.62,0,.34,.76,.71)
    k.casing('bronze',[[x-.16,.32],[x-.14,.40],[x+.14,.40],[x+.16,.32]])
    for(const dx of [-.11,-.05,.03,.10]) k.ring('graphite',x+dx,0,0,.279,.015)
    k.elbow('copper',[[x,-.08,-.31],[x,-.18,-.53],[x,-.68,-.60],[x,-.75,-.78]],.046)
  }
  k.cover(()=>k.casing('iron',[[.52,.65],[1.35,.65]]))
  k.part('generator')
  for(const x of [2.32,5.43]) sleeper(k,x,-.94)
  k.casing('blue',[[1.82,1.14],[2.05,1.31],[5.69,1.31],[6.08,1.19]])
  k.rotor(()=>{
    k.axial('bright',4.02,0,0,.48,4.6)
    for(let i=0;i<24;i++) {
      const a=tau*i/24,cy=.54*Math.cos(a),cz=.54*Math.sin(a)
      k.axial('steel',3.98,cy,cz,.061,2.96)
    }
  })
  const rearPack=statorPack(false), frontPack=statorPack(true)
  for(let n=0;n<20;n++) k.place(rearPack,n%4===0?'iron':'graphite',[2.54+n*.15,0,0])
  k.cover(()=>{
    for(let n=0;n<20;n++) k.place(frontPack,n%4===0?'iron':'graphite',[2.54+n*.15,0,0])
  })
  for(let i=0;i<30;i++) {
    const a=i*tau/30,cy=Math.cos(a),cz=Math.sin(a)
    const wind=()=>{
      k.axial('varnish',3.95,cy*.972,cz*.972,.065,2.83)
      for(const x of [2.18,5.72])
        k.axial('ivory',x,cy*1.012,cz*1.012,.076,.081)
      for(const side of [-1,1]) {
        const x=3.95+side*1.41,b=a+side*.36
        k.elbow('copper',[[x,cy*1.02,cz*1.02],[x+side*.36,cy*1.03,cz*1.03],
          [x+side*.58,Math.cos(b)*.89,Math.sin(b)*.89],[x+side*.46,Math.cos(b)*.77,Math.sin(b)*.77]],.072)
      }
    }
    if(cz>.25)k.cover(wind);else wind()
  }
  for(const x of [1.91,5.88])k.flange('blue',x,0,0,1.34,.14,16)
  for(let x=2.2;x<5.7;x+=.28)k.cover(()=>k.ring('blue',x,0,0,1.32,.042))
  k.block('blue',4.34,1.36,-.12,1.65,.33,1.0)
  for(const x of [3.83,4.32,4.82]) {k.cylinder('gasket',[x,1.50,.1],[x,1.69,.1],.10);k.sphere('copper',[x,1.73,.1],[.09,.085,.09])}
}

function cooling(k:MachineryKit) {
  const y=.1
  k.part('shell')
  for(const x of [-3.54,1.70]) sleeper(k,x,-1.02)
  k.casing('steel',[[-4.34,1.05],[-4.12,1.43],[2.74,1.43]],y)
  k.cylinder('steel',[-2.7,1.36,-.15],[-2.7,2.06,-.15],.63)
  k.cylinder('bright',[-2.7,2.04,-.15],[-2.7,2.17,-.15],.77)
  k.cylinder('dark',[-2.7,2.174,-.15],[-2.7,2.181,-.15],.55)
  for(const x of [-3.9,-1.9,.65,2.52]) {
    k.turn('bright',[[x-.05,1.42],[x-.05,1.48],[x+.05,1.48],[x+.05,1.42]],y,0,Math.PI/2,Math.PI)
    k.cover(()=>k.turn('bright',[[x-.05,1.42],[x-.05,1.48],[x+.05,1.48],[x+.05,1.42]],y,0,-Math.PI/2,Math.PI))
  }
  k.block('steel',-.7,-1.38,-.13,3.6,.49,1.45)
  k.part('bundle')
  const centers=condenserTubeCenters(), sheet=tubeSheet(centers), tube=openCondenserTube()
  for(const [cy,cz] of centers) k.place(tube,'steel',[-.71,cy+y,cz])
  for(const x of [-4.16,2.74]) k.place(sheet,'bronze',[x,y,0])
  // The intermediate support strips follow the gap between neighbouring tube rows.
  for(const x of [-2.65,-.73,1.20]) {
    k.ring('graphite',x,y,0,1.15,.045)
    for(const dy of [-.67,-.30,.30,.67]) {
      const width=2*Math.sqrt(1.14**2-dy**2)
      k.block('iron',x,y+dy,0,.095,.033,width)
    }
  }
  // A divided inlet box at one end requires a return plenum at the other.
  k.part('shell')
  k.casing('iron',[[-4.22,1.26],[-4.53,1.22],[-4.82,.98],[-4.95,.42],[-4.98,.08]],y,0)
  k.part('water-box')
  k.casing('blue',[[2.84,1.34],[3.62,1.32],[4.03,1.08],[4.2,.22]],y)
  k.flange('steel',2.9,y,0,1.47,.16,20)
  k.block('blue',3.46,y,0,1.07,.10,2.36)
  for(const level of [-.58,.68]) {
    k.elbow('water',[[3.5,level,.73],[3.82,level,1.05],[3.82,level,1.44],[4.22,level,1.62]],.24)
    k.flange('blue',4.23,level,1.62,.31,.085,8)
  }
  k.part('pump')
  // Motor and volute run on a common bed anchored to the near rail.
  for(const x of [4.26,5.63]) k.block('steel',x,-1.76,1.31,.37,.22,.64)
  k.block('iron',5.05,-1.63,1.4,2.68,.18,1.11)
  k.axial('blue',5.40,-1.14,1.4,.38,1.32)
  for(let i=0;i<20;i++) {
    const a=i*tau/20
    k.axial('water',5.40,-1.14+.38*Math.cos(a),1.4+.38*Math.sin(a),.03,1.05)
  }
  k.block('blue',5.44,-.72,1.4,.48,.20,.48)
  k.elbow('gasket',[[5.66,-.72,1.40],[5.90,-.75,1.50],[5.94,-1.44,1.72],[5.75,-1.54,1.74]],.036)
  k.axial('iron',4.63,-1.14,1.4,.15,.36)
  const center:[number,number,number]=[4.24,-1.14,1.40], vane=impellerVane()
  k.rotor(()=>{
    k.axial('hotAlloy',4.31,center[1],center[2],.485,.057)
    k.axial('bronze',4.205,center[1],center[2],.13,.18)
    k.cylinder('graphite',[4.084,center[1],center[2]],[4.117,center[1],center[2]],.068,true)
    for(const radius of [.16,.24,.31,.395,.465]) k.ring('bronze',4.281,center[1],center[2],radius,.004)
    for(let j=0;j<7;j++) k.place(vane,'bronze',[4.14,center[1],center[2]],[1,1,1],[tau*j/7,0,0])
  },center)
  // The volute grows towards the tangential discharge. The suction cover lifts in section.
  k.place(pumpVolute(),'water',[4.29,center[1],center[2]])
  k.turn('iron',[[4.106,.476],[4.106,.518],[4.132,.518],[4.132,.476]],center[1],center[2])
  k.cover(()=>{
    k.turn('blue',[[3.92,.21],[3.98,.44],[4.05,.54],[4.13,.56],[4.13,.47],[4.04,.41],[3.98,.19]],center[1],center[2])
    k.flange('water',3.94,center[1],center[2],.26,.072,8)
  })
  for(let j=0;j<10;j++) {
    const a=tau*j/10,cy=center[1]+.51*Math.cos(a),cz=center[2]+.51*Math.sin(a)
    k.cylinder('steel',[4.099,cy,cz],[4.133,cy,cz],.052)
    k.cylinder('iron',[4.064,cy,cz],[4.101,cy,cz],.044,true)
  }
  k.elbow('water',[[4.31,-1.14,1.99],[4.31,-.89,1.99],[4.36,-.66,1.93],[4.52,-.58,1.67],[4.43,-.58,1.62],[4.34,-.58,1.62]],.135)
  k.flange('water',4.342,-.58,1.62,.29,.075,8)
  k.turn('gasket',[[4.273,.150],[4.273,.244],[4.30,.244],[4.30,.150]],-.58,1.62)
  k.ring('iron',4.36,-.49,1.28,.085,.027)
}

const draw={gas,hrsg,steam,cooling}
export function buildMachinery(id:EquipmentId) {
  const specs=parts[id],kit=machineryKit(specs)
  kit.frame()
  kit.block('base',0,-2.215,0,13.72,.18,3.28)
  for(const z of [-1.18,1.18]) {
    kit.block('iron',0,-1.975,z,13.4,.20,.074)
    for(const y of [-2.07,-1.87]) kit.block('graphite',0,y,z,13.4,.057,.29)
  }
  for(const x of [-5.75,-2.48,1.5,5.5]) {
    kit.block('base',x,-2.12,0,.7,.17,3.18)
    for(const z of [-1.25,1.25])kit.cylinder('steel',[x,-2.04,z],[x,-1.88,z],.10,true)
  }
  draw[id](kit)
  for(const spec of specs) {
    kit.part(spec.id)
    for(const [signal,point] of Object.entries(spec.instruments)) {
      if(signal.endsWith('power')) continue
      const [x,y,z]=point
      kit.cylinder('brass',[x,y-.13,z-.26],[x,y,z-.08],.045)
      kit.cylinder('iron',[x,y-.054,z-.16],[x,y-.027,z-.11],.063,true)
      kit.cylinder('blue',[x,y,z-.09],[x,y,z+.071],.108)
      kit.cylinder('bright',[x,y,z+.07],[x,y,z+.097],.103)
      kit.cylinder('gasket',[x,y,z+.098],[x,y,z+.103],.084)
      kit.block('graphite',x,y,z+.107,.104,.064,.012)
      for(const dx of [-.085,.085]) kit.cylinder('steel',[x+dx,y,z+.094],[x+dx,y,z+.106],.011)
      kit.cylinder('steel',[x+.085,y-.015,z],[x+.155,y-.015,z],.041,true)
      kit.elbow('gasket',[[x+.151,y-.015,z],[x+.207,y-.016,z],[x+.25,y-.10,z-.012],[x+.265,y-.18,z-.09]],.023)
    }
  }
  const model=kit.build()
  function configure(view:AssemblyView,spread:number,selected:string) {
    for(const cover of model.covers)cover.visible=view==='closed'
    const amount=view==='exploded'?spread:0
    for(const spec of specs)model.parts.get(spec.id)!.position.set(...spec.offset).multiplyScalar(amount)
    for(const mat of model.materials.values()) {
      mat.emissive.setHex(mat.userData.owner===selected?0x2d6179:0x000000)
      mat.emissiveIntensity=.22
    }
    model.root.updateMatrixWorld(true)
  }
  return {...model,configure}
}
