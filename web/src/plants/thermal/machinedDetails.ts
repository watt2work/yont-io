import { BufferGeometry, ExtrudeGeometry, Float32BufferAttribute, LatheGeometry, Path, Shape, Vector2 } from 'three'

const circle = 2 * Math.PI

// The holes and their inner walls are part of the curved liner. Looking through
// one can reveals the back of the next even with shadows and textures disabled.
export function combustionLiner() {
  const rows = 5, sectors = 12, samples = 16
  const pitch = 1.52 / rows, wall = .020, radius = .305
  const vertices: number[] = [], colors: number[] = [], normals: number[] = [], uv: number[] = [], indices: number[] = []
  function vertex(x: number, angle: number, r: number, nx: number, ny: number, nz: number, light: number) {
    const heat=.5+.5*Math.sin(5*x+.35*Math.cos(3*angle))
    colors.push(light*(.93+.06*heat),light*(.95-.19*heat),light*(.97-.13*heat))
    normals.push(nx,ny,nz)
    vertices.push(x, r * Math.cos(angle), r * Math.sin(angle))
    uv.push(x / 1.52 + .5, angle / circle)
  }
  function face(a: number, b: number, c: number, d: number) {
    indices.push(a, b, d, b, c, d)
  }
  for (let row = 0; row < rows; row++) {
    const x = -.76 + (row + .5) * pitch
    const bore = row === 2 ? .059 : row === 3 ? .049 : .028
    for (let sector = 0; sector < sectors; sector++) {
      const base = vertices.length / 3
      const angle = circle * (sector + .5) / sectors
      for (let k = 0; k < samples; k++) {
        const t = circle * k / samples
        const dx = Math.cos(t), dy = Math.sin(t), edge = Math.max(Math.abs(dx), Math.abs(dy))
        const edgeX = x + pitch * .5 * dx / edge
        const edgeA = angle + Math.PI / sectors * dy / edge
        const boreX = x + bore * dx
        const boreA = angle + ((row % 2 ? .013 : -.013) + bore * dy) / radius
        const ec=Math.cos(edgeA), es=Math.sin(edgeA), bc=Math.cos(boreA), bs=Math.sin(boreA)
        vertex(edgeX, edgeA, radius, 0, ec, es, 1)
        vertex(boreX, boreA, radius, 0, bc, bs, .82)
        vertex(boreX, boreA, radius, -dx, dy*bs, -dy*bc, .45)
        vertex(boreX, boreA, radius-wall, -dx, dy*bs, -dy*bc, .28)
        vertex(boreX, boreA, radius-wall, 0, -bc, -bs, .42)
        vertex(edgeX, edgeA, radius-wall, 0, -ec, -es, .46)
      }
      for (let k = 0; k < samples; k++) {
        const a = base + 6 * k, b = base + 6 * ((k + 1) % samples)
        face(a, a + 1, b + 1, b)
        face(a + 2, a + 3, b + 3, b + 2)
        face(a + 4, a + 5, b + 5, b + 4)
      }
    }
  }
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new Float32BufferAttribute(vertices, 3))
  geometry.setAttribute('uv', new Float32BufferAttribute(uv, 2))
  geometry.setIndex(indices)
  geometry.setAttribute('normal',new Float32BufferAttribute(normals,3))
  geometry.setAttribute('color',new Float32BufferAttribute(colors,3))
  return geometry
}

export function condenserTubeCenters(): [number, number][] {
  const centers: [number, number][] = []
  for (let row = -5; row <= 5; row++) {
    const y = row * .193
    if (!row) continue // keep a clear strip for the divided water box
    for (let col = -5; col <= 5; col++) {
      const z = (col + (Math.abs(row) % 2) * .5) * .205
      if (Math.hypot(y, z) <= 1.09) centers.push([y, z])
    }
  }
  return centers
}

export function tubeSheet(centers: [number, number][]) {
  const outline = new Shape()
  outline.absarc(0, 0, 1.26, 0, circle, false)
  for (const [y, z] of centers) {
    const bore = new Path()
    bore.absarc(-z, y, .081, 0, circle, true)
    outline.holes.push(bore)
  }
  return new ExtrudeGeometry(outline, {depth: .08, bevelEnabled: false, curveSegments: 8})
    .translate(0, 0, -.04).rotateY(Math.PI / 2)
}

export function openCondenserTube() {
  const length = 3.50, outside = .079, inside = .066
  // Irradiance drops inside the long bore. The wall still admits rays through
  // both ends and its lip catches the environment reflection at grazing angles.
  const section = [[outside,-length,.87],[outside,length,.87],[inside,length,.91],
    [inside,length-.10,.50],[inside,length-.38,.18],[inside,0,.07],[inside,-length+.38,.18],
    [inside,-length+.10,.50],[inside,-length,.91],[outside,-length,.87]]
  const geometry=new LatheGeometry(section.map(([r,x])=>new Vector2(r,x)),16).rotateZ(-Math.PI/2)
  const colors:number[]=[]
  for(let j=0;j<geometry.getAttribute('position').count;j++) {
    const shade=section[j%section.length][2]
    colors.push(shade,shade,shade)
  }
  geometry.setAttribute('color',new Float32BufferAttribute(colors,3))
  return geometry
}

// Boiler tubes and their fins share one turned profile and one instance buffer per bank.
export function finnedTube() {
  const profile = [new Vector2(.059, -1.22)]
  for (let n = 0; n < 30; n++) {
    const y = -1.19 + n * .082
    profile.push(new Vector2(.059, y), new Vector2(.095, y + .005),
      new Vector2(.095, y + .014), new Vector2(.059, y + .019))
  }
  profile.push(new Vector2(.059, 1.23))
  return new LatheGeometry(profile, 12)
}

// A toothed annular pack around the X-axis. The front and rear sectors can
// follow their own covers without taking the copper winding or rotor with them.
export function statorPack(front: boolean) {
  const outline = new Shape(), outer = 1.235, teeth = 15
  const start = front ? 0 : Math.PI
  const polar = (radius: number, angle: number) =>
    new Vector2(-radius * Math.sin(angle), radius * Math.cos(angle))
  const first = polar(outer, start)
  outline.moveTo(first.x, first.y)
  for (let n = 1; n <= teeth * 3; n++) {
    const point = polar(outer, start + n * Math.PI / (teeth * 3))
    outline.lineTo(point.x, point.y)
  }
  for (let n = teeth - 1; n >= 0; n--) {
    for (const [phase, radius] of [[1,.79],[.72,.79],[.64,1.07],[.22,1.07],[.14,.79],[0,.79]]) {
      const point = polar(radius, start + (n + phase) * Math.PI / teeth)
      outline.lineTo(point.x, point.y)
    }
  }
  outline.closePath()
  return new ExtrudeGeometry(outline, {depth: .115, bevelEnabled: false})
    .translate(0, 0, -.0575).rotateY(Math.PI / 2)
}

export function impellerVane() {
  // The inlet edge starts at the eye. The blade sweeps back towards the rim.
  const blade = new Shape()
  blade.moveTo(.12, .02)
  blade.bezierCurveTo(.23, .025, .35, .10, .415, .24)
  blade.lineTo(.392, .247)
  blade.bezierCurveTo(.31, .13, .215, .066, .117, .054)
  blade.closePath()
  return new ExtrudeGeometry(blade, {depth: .135, bevelEnabled: true, bevelSize: .007,
    bevelThickness: .007, bevelSegments: 1, curveSegments: 10}).rotateY(Math.PI / 2)
}

// The cast scroll grows around the impeller and opens into the discharge nozzle.
// The stepped face section includes the gasket seat around the suction cover.
export function pumpVolute() {
  const coordinates: number[] = [], uv: number[] = [], indices: number[] = []
  const sections=72, points=8
  for(let i=0; i<=sections; i++) {
    const t=i/sections, angle=t*circle, outside=.53+.145*t
    const contour=[[-.165,.465],[-.165,.505],[-.135,outside],[.0,outside+.018],
      [.155,outside],[.19,outside-.045],[.19,.425],[.11,.465]]
    for(let j=0;j<points;j++) {
      const [x,r]=contour[j]
      coordinates.push(x,r*Math.sin(angle),r*Math.cos(angle))
      uv.push(t,j/(points-1))
      if(i===sections) continue
      const a=i*points+j, b=i*points+(j+1)%points
      indices.push(a,a+points,b,b,a+points,b+points)
    }
  }
  for(let j=1;j<points-1;j++) indices.push(0,j+1,j,sections*points,sections*points+j,sections*points+j+1)
  const geometry=new BufferGeometry()
  geometry.setAttribute('position',new Float32BufferAttribute(coordinates,3))
  geometry.setAttribute('uv',new Float32BufferAttribute(uv,2))
  geometry.setIndex(indices); geometry.computeVertexNormals()
  return geometry
}
