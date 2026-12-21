import {
  BoxGeometry, BufferGeometry, Color, CylinderGeometry, DoubleSide, Float32BufferAttribute,
  Group, InstancedMesh, Mesh, MeshStandardMaterial, Object3D, TorusGeometry, Vector3, type Material,
} from 'three'

export function buildIntakeDetails(root:Group, steel:Material, dark:Material, brass:Material, yellow:Material) {
  function piece(g:BufferGeometry,m:Material,x:number,y:number,z:number) {
    const mesh=new Mesh(g,m);mesh.position.set(x,y,z);root.add(mesh);return mesh
  }
  function drum(radius:number,width:number,z:number,x=-15.67,y=9.71,material=dark) {
    const mesh=piece(new CylinderGeometry(radius,radius,width,32),material,x,y,z)
    mesh.rotation.x=Math.PI/2
  }
  const hoop = new TorusGeometry(.178,.013,7,36)
  for(const z of [-.64,.64]){
    piece(new BoxGeometry(.75,.12,.35),dark,-15.62,9.17,z)
    piece(new BoxGeometry(.19,.52,.19),steel,-15.67,9.44,z)
    drum(.18,.37,z)
    for(const side of [-1,1])drum(.224,.026,z+side*.19)
    for(let i=-3;i<=3;i++)piece(hoop,steel,-15.67,9.71,z+i*.043)
    const a=new Vector3(-15.84,9.71,z),b=new Vector3(-16.10,7.31,z)
    const cable=piece(new CylinderGeometry(.014,.014,a.distanceTo(b),8),dark,0,0,0)
    cable.position.copy(a).lerp(b,.5);cable.quaternion.setFromUnitVectors(new Vector3(0,1,0),b.sub(a).normalize())
  }
  drum(.064,1.96,0,-15.67,9.71,steel)
  piece(new BoxGeometry(.41,.39,.32),yellow,-15.65,9.64,.99)
  drum(.15,.43,.91,-15.32,9.56,brass)
  for(let i=0;i<6;i++)drum(.174,.023,.73+i*.065,-15.32,9.56,dark)
  piece(new BoxGeometry(.12,.11,1.83),dark,-16.12,7.31,0)
  const pose=new Object3D(), tines=new InstancedMesh(new BoxGeometry(.205,.044,.038),steel,13)
  for(let i=0;i<tines.count;i++){
    pose.position.set(-16.20,7.27,-.82+i*.136);pose.rotation.z=.26;pose.updateMatrix();tines.setMatrixAt(i,pose.matrix)
  }
  root.add(tines)

  // Only the simulated additional head loss deposits material against the upstream side of the rack.
  const mat=new Group();mat.name='Intake rack deposits';root.add(mat)
  const bundles=38
  const wood=new MeshStandardMaterial({color:'#69513b',roughness:.63})
  const leaves=new MeshStandardMaterial({color:'white',roughness:.56,side:DoubleSide})
  const leaf=new BufferGeometry()
  leaf.setAttribute('position',new Float32BufferAttribute([0,0,0, .035,.09,-.012, .009,.19,.014, -.047,.095,0, -.005,.085,.024],3))
  leaf.setIndex([0,1,4,1,2,4,2,3,4,3,0,4]);leaf.computeVertexNormals()
  const twigs=new InstancedMesh(new CylinderGeometry(.011,.023,1,7),wood,bundles*2)
  const litter=new InstancedMesh(leaf,leaves,bundles*5)
  mat.add(twigs,litter)
  let seed=7819
  function random(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
  const up=new Vector3(0,1,0),branch=new Vector3()
  for(let i=0;i<bundles;i++){
    const y=-.12-1.37*random(),z=(random()-.5)*1.51,x=.15*y-.026-random()*.08
    const tilt=(random()-.5)*1.4
    for(let j=0;j<2;j++){
      branch.set(.035,tilt+j*.8,1).normalize()
      pose.position.set(x,y+j*.045,z);pose.quaternion.setFromUnitVectors(up,branch)
      pose.scale.set(1,(j?.22:.48)*(.65+random()),1);pose.updateMatrix();twigs.setMatrixAt(2*i+j,pose.matrix)
    }
    for(let j=0;j<5;j++){
      pose.position.set(x-.014-random()*.07,y+(random()-.5)*.22,z+(random()-.5)*.32)
      pose.rotation.set(tilt+random(),1.25+(random()-.5)*.8,random()*3)
      pose.scale.setScalar(.6+.65*random());pose.updateMatrix();litter.setMatrixAt(5*i+j,pose.matrix)
      litter.setColorAt(5*i+j,new Color().setHSL(.058+.13*random(),.26+.13*random(),.12+.11*random()))
    }
  }
  twigs.frustumCulled=litter.frustumCulled=false
  return (loss:number|null,level:number|null)=>{
    const count=loss===null?0:Math.round(bundles*Math.min(1,Math.max(0,loss)/3))
    mat.visible=count>0 && level!==null
    if(!mat.visible || level===null)return
    const y=Math.min(8.56,level-.07)
    mat.position.set(-16.47+(y-5.14)*.15,y,0)
    twigs.count=count*2;litter.count=count*5
  }
}
