import { BufferGeometry, Float32BufferAttribute, Mesh, Vector3, type Curve, type Group, type Material } from 'three'
import type { ComponentId } from './components'

// The elbow changes from a circular throat matched to the runner outlet to a wide, rounded rectangular outlet.
// Leave the front quadrant open so the runner discharge can be followed around the bend.
// `whole` closes the liner all round (unit drawn uncut). `split` (plant unit) cuts the liner into its cone, elbow and outlet, one mesh each, with the normals of the whole.
export function buildDraftTube(group:Group, path:Curve<Vector3>, finish:(color:string)=>Material, split=false, whole=false) {
  const cone=7, elbow=27, rowsOf=48 // liner rows: cone to row 7 (u .15), elbow to row 27 (u .56)
  const section=(u:number):ComponentId=>u<cone/rowsOf?'draft-cone':u<elbow/rowsOf?'draft-elbow':'draft-outlet'
  const start = whole ? 0 : 2.36, sweep = whole ? 2*Math.PI : 2*Math.PI+.13-start
  const centre=new Vector3(), tangent=new Vector3()
  function skin(from:number,to:number,rows:number,offsetA:number,offsetB:number,color:string,pieces?:[ComponentId,number,number][]) {
    const columns=44,position:number[]=[],indices:number[]=[]
    for(let i=0;i<=rows;i++){
      const f=i/rows,u=from+(to-from)*f,offset=offsetA+(offsetB-offsetA)*f
      path.getPointAt(u,centre);path.getTangentAt(u,tangent)
      const flare=u*u*(3-2*u),exponent=1-.63*flare
      for(let j=0;j<=columns;j++){
        const angle=start+sweep*j/columns,s=Math.sin(angle),c=Math.cos(angle)
        const height=(1.16-.31*flare+offset)*Math.sign(c)*Math.abs(c)**exponent
        const width=(1.16+.44*flare+offset)*Math.sign(s)*Math.abs(s)**exponent
        position.push(centre.x-tangent.y*height,centre.y+tangent.x*height,centre.z+width)
        if(i<rows && j<columns){
          const n=i*(columns+1)+j
          indices.push(n,n+1,n+columns+1,n+1,n+columns+2,n+columns+1)
        }
      }
    }
    const shell=new BufferGeometry()
    shell.setAttribute('position',new Float32BufferAttribute(position,3));shell.setIndex(indices);shell.computeVertexNormals()
    if(!pieces){
      const mesh=new Mesh(shell,finish(color));mesh.userData.sheet=true // one plate, no wall: lit inside when cut
      if(rows===1)mesh.userData.component=section((from+to)/2)
      group.add(mesh);return
    }
    const stride=columns+1, normal=shell.getAttribute('normal').array as Float32Array
    for(const [id,r0,r1] of pieces){
      const piece=new BufferGeometry()
      piece.setAttribute('position',new Float32BufferAttribute(position.slice(r0*stride*3,(r1+1)*stride*3),3))
      piece.setAttribute('normal',new Float32BufferAttribute(normal.slice(r0*stride*3,(r1+1)*stride*3),3))
      piece.setIndex(indices.slice(r0*columns*6,r1*columns*6).map(n=>n-r0*stride))
      const mesh=new Mesh(piece,finish(color));mesh.userData.component=id;mesh.userData.sheet=true;group.add(mesh)
    }
  }
  skin(0,1,rowsOf,0,0,'#596663',split ? [['draft-cone',0,cone],['draft-elbow',cone,elbow],['draft-outlet',elbow,rowsOf]] : undefined)
  for(const u of [.06,.29,.53,.79,.985]){
    skin(u-.009,u-.006,1,0,.05,'#b2aaa0')
    skin(u-.006,u+.006,1,.05,.05,'#83938d')
    skin(u+.006,u+.009,1,.05,0,'#b2aaa0')
  }
}
