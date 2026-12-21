import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'

export function yardGeometry() {
  const pieces: THREE.BufferGeometry[] = []
  function add(g: THREE.BufferGeometry, x: number, y: number, z: number, color: number) {
    g.translate(x, y, z)
    const rgb = new THREE.Color(color)
    const colors = new Float32Array(g.getAttribute('position').count * 3)
    for (let i = 0; i < colors.length; i += 3) rgb.toArray(colors, i)
    g.setAttribute('color', new THREE.BufferAttribute(colors, 3))
    pieces.push(g)
  }
  const box = (x:number,y:number,z:number,w:number,h:number,d:number,c:number) =>
    add(new THREE.BoxGeometry(w,h,d),x,y,z,c)
  const drum = (x:number,y:number,z:number,r:number,h:number,c:number) =>
    add(new THREE.CylinderGeometry(r,r,h,16),x,y,z,c)
  function rod(x:number,y:number,z:number,ex:number,ey:number,ez:number,r:number,color:number) {
    const delta=new THREE.Vector3(ex-x,ey-y,ez-z)
    const g=new THREE.CylinderGeometry(r,r,delta.length(),8)
    g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0,1,0),delta.normalize()))
    add(g,(x+ex)/2,(y+ey)/2,(z+ez)/2,color)
  }
  function finish() {
  const geometry=mergeGeometries(pieces)
  for(const g of pieces)g.dispose()
  const mesh=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({vertexColors:true,roughness:.68,metalness:.15}))
  mesh.castShadow=mesh.receiveShadow=true
  return mesh
  }
  return {box,drum,rod,finish}
}
