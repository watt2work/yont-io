import * as THREE from 'three'
import type { Rect, SiteLayout } from '../2-site'

// A shallow southward fall on the graded compound, in metres.
export const grade = (z: number) => -.006 * z

/** Grassy perimeter swales sit in the verge between the outer access roads and the fence. */
export function gradedGround(fence: Rect) {
  const regular = Array.from({length: 201}, (_, i) => (i - 100) * 50)
  const banks = [fence.x - fence.w / 2 + 3.4, fence.x + fence.w / 2 - 3.4]
  const ends = [fence.z - fence.d / 2, fence.z + fence.d / 2]
  const axis = (features: number[]) => [...new Set([...regular, ...features])].sort((a,b) => a-b)
  const xs = axis(banks.flatMap(x => [-1.75,-.72,-.3,.3,.72,1.75].map(dx => x+dx)))
  const zs = axis(ends.flatMap((z,i) => [0,3,10].map(d => z + (i ? -d : d))))
  const mesh = new THREE.PlaneGeometry(10000,10000,xs.length-1,zs.length-1)
  const pos = mesh.getAttribute('position'), uv = mesh.getAttribute('uv')
  const colors = new Float32Array(pos.count*3)
  for (const [row,z] of zs.entries()) for (const [col,x] of xs.entries()) {
    const i = row*xs.length+col
    const dx = x-fence.x, dz = z-fence.z, angle = Math.atan2(dz,dx)
    const radius = Math.hypot(fence.w,fence.d)/2+620
    const t = THREE.MathUtils.clamp((Math.hypot(dx,dz)-radius)/1350,0,1)
    const ridge = Math.sin(Math.PI*t)**2*(92+37*Math.sin(3*angle+.7)+29*Math.cos(7*angle)+15*Math.sin(14*angle+.013*x))
    const distance = Math.min(...banks.map(bank => Math.abs(x-bank)))
    const channel = (1-THREE.MathUtils.smoothstep(distance,.3,1.75))
      * THREE.MathUtils.smoothstep(Math.min(z-ends[0],ends[1]-z),0,10)
    pos.setXYZ(i,x,-z,grade(z)-.36*channel+ridge)
    uv.setXY(i,x/10000+.5,.5-z/10000)
    const soil = .5 + .25*Math.sin(.008*x+.005*z) + .25*Math.cos(.006*z-.011*x)
    colors.set([.65+.33*soil-.14*channel,.75+.18*soil-.04*channel,.65+.29*soil-.13*channel],i*3)
  }
  mesh.setAttribute('color',new THREE.BufferAttribute(colors,3))
  mesh.computeVertexNormals()
  return mesh
}

/** All surfaces share the fall of the compound. Cross sections flare at equipment bays. */
export function accessSurfaces(layout: SiteLayout, gravel: THREE.MeshStandardMaterial) {
  const group = new THREE.Group()
  const access = gravel.clone()
  access.color.set(0xc1b89a)
  const positions: number[] = [], uvs: number[] = [], indices: number[] = []
  function strip(acrossX: boolean, sections: number[][], elevation: number) {
    const first = positions.length / 3
    for (const [i,[along,lo,hi]] of sections.entries()) {
      for (const [u,across] of [lo,hi].entries()) {
        const x = acrossX ? along : across, z = acrossX ? across : along
        positions.push(x,grade(z)+elevation,z)
        uvs.push(u,along/4)
      }
      if (i) {
        const a = first+(i-1)*2
        if (acrossX) indices.push(a,a+1,a+2,a+1,a+3,a+2)
        else indices.push(a,a+2,a+1,a+1,a+2,a+3)
      }
    }
  }
  function finish(material: THREE.Material) {
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3))
    geometry.setAttribute('uv',new THREE.Float32BufferAttribute(uvs,2))
    geometry.setIndex(indices)
    geometry.computeVertexNormals()
    const mesh = new THREE.Mesh(geometry,material)
    mesh.receiveShadow = true
    group.add(mesh)
    positions.length = uvs.length = indices.length = 0
  }
  for (const road of layout.roads) {
    const alongX = road.w > road.d
    const [along,across,len,width] = alongX ? [road.x,road.z,road.w,road.d] : [road.z,road.x,road.d,road.w]
    strip(alongX,[-1,1].map(sign => [along+sign*len/2,across-width/2,across+width/2]),alongX ? .042 : .035)
  }
  finish(gravel)
  for (const station of layout.stations) {
    const {pad,rect} = station
    // A flared unloading area faces the switchgear doors, clear of the weather mast.
    strip(false,[[pad.z+3.8,pad.x-8,pad.x+8],[pad.z+7,pad.x-8,pad.x+8],
      [pad.z+11.5,pad.x-2.5,pad.x+2.5]],.053)
    const rows = new Map<number, number[]>()
    for (const inverter of layout.inverters) {
      if (!inverter.id.startsWith(`${station.id}.`)) continue
      const z = inverter.box.z
      const row = rows.get(z) ?? []
      row.push(inverter.box.x)
      rows.set(z,row)
    }
    for (const [z,centres] of rows) {
      const edge = z+2.45, shoulder = z+5.5
      const sections = [[rect.x-rect.w/2-5,edge,shoulder]]
      for (const x of centres) sections.push([x-6,edge,shoulder],[x-3,z+1,shoulder],
        [x+3,z+1,shoulder],[x+6,edge,shoulder])
      sections.push([rect.x+rect.w/2+5,edge,shoulder])
      strip(true,sections,.027)
    }
  }
  finish(access)
  return group
}
