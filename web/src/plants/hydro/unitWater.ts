import { BufferGeometry, type Curve, DoubleSide, Float32BufferAttribute, type Group, Mesh, MeshStandardMaterial, Vector3 } from 'three'
import type { SpiralLaw } from './francis'

/*
 * The water inside the cut-away unit: the inlet pipe, the spiral casing (to where its front quadrant is cut
 * away) and the draft tube are drawn full, with the water's own cut faces where the steel is cut. The
 * surfaces carry a flow coordinate (metres along the conduit, position around it) and a churn factor, so
 * the water streams toward the runner, swirls out of it and boils in the elbow.
 */
type Surface = { position: number[]; flow: number[]; churn: number[]; index: number[] }
const surface = (): Surface => ({ position: [], flow: [], churn: [], index: [] })

/** A rows × columns sheet given by point(i, j) → [position, along (m), around (m), churn]. */
function sheet(into: Surface, rows: number, columns: number, point: (i: number, j: number) => [Vector3, number, number, number]) {
  const start = into.position.length / 3
  for (let i = 0; i <= rows; i++) for (let j = 0; j <= columns; j++) {
    const [p, along, around, churn] = point(i, j)
    into.position.push(p.x, p.y, p.z); into.flow.push(along, around); into.churn.push(churn)
    if (i < rows && j < columns) {
      const n = start + i * (columns + 1) + j
      into.index.push(n, n + 1, n + columns + 1, n + 1, n + columns + 2, n + columns + 1)
    }
  }
}

function waterMaterial(phase: { value: number }) {
  const material = new MeshStandardMaterial({
    color: '#2f6c70', roughness: .12, metalness: 0, transparent: true, opacity: .44, depthWrite: false, side: DoubleSide,
  })
  material.customProgramCacheKey = () => 'unit-water-v1'
  material.onBeforeCompile = shader => {
    shader.uniforms.waterPhase = phase
    shader.vertexShader = `attribute vec2 flow; attribute float churn; varying vec2 waterFlow; varying float waterChurn;\n${shader.vertexShader}`
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nwaterFlow = flow; waterChurn = churn;')
    shader.fragmentShader = `uniform float waterPhase; varying vec2 waterFlow; varying float waterChurn;
      float uHash(vec2 p) { p = fract(p * vec2(127.1, 311.7)); p += dot(p, p + 19.19); return fract(p.x * p.y); }
      float uNoise(vec2 p) {
        vec2 i = floor(p), f = fract(p), u = f * f * (3. - 2. * f);
        return mix(mix(uHash(i), uHash(i + vec2(1, 0)), u.x), mix(uHash(i + vec2(0, 1)), uHash(i + vec2(1, 1)), u.x), u.y);
      }
      ${shader.fragmentShader}`.replace('#include <color_fragment>', `#include <color_fragment>
      {
        // Streaks drawn out along the current, advected with it; aerated cells where the flow is churned.
        vec2 q = vec2(waterFlow.x - waterPhase, waterFlow.y);
        float threads = uNoise(vec2(q.x * .9, q.y * 7.)) * .65 + uNoise(vec2(q.x * 2.4, q.y * 15.) + 5.) * .35;
        float cells = uNoise(q * vec2(7., 9.) + 9.) * .6 + uNoise(q * vec2(16., 19.) - 3.) * .4;
        float foam = smoothstep(.62, .9, threads) * .3 + smoothstep(.78 - .2 * waterChurn, .95 - .1 * waterChurn, cells) * waterChurn * .6;
        diffuseColor.rgb = mix(diffuseColor.rgb * (.85 + .3 * threads), vec3(.74, .84, .84), clamp(foam, 0., .85));
        diffuseColor.a = clamp(diffuseColor.a + .35 * foam, 0., .95);
      }`)
  }
  return material
}

export function buildUnitWater(parents: { penstock: Group; distributor: Group; draft: Group }, draft: Curve<Vector3>, plant?: SpiralLaw) {
  const phase = { value: 0 }, material = waterMaterial(phase)
  const meshes: Mesh[] = []
  function add(parent: Group, s: Surface) {
    const g = new BufferGeometry()
    g.setAttribute('position', new Float32BufferAttribute(s.position, 3))
    g.setAttribute('flow', new Float32BufferAttribute(s.flow, 2))
    g.setAttribute('churn', new Float32BufferAttribute(s.churn, 1))
    g.setIndex(s.index); g.computeVertexNormals()
    const mesh = new Mesh(g, material)
    mesh.name = 'unit-water'; mesh.renderOrder = 3; mesh.visible = false
    mesh.userData.noPick = true // not a component: picking passes through the water to the steel
    parent.add(mesh); meshes.push(mesh)
  }

  if (plant) {
    // Plant unit: the Ø2.8 m inlet pipe along +x (axis y, z = plant.offset) up to the cut at x 0, with the
    // same slit as the steel and a cut face at its end; then the spiral from the far cut face (φ 0) round to
    // where its tail merges into the inlet pipe. Sections stop at the stay ring flanges (r 2.06, y 1.04–1.60).
    const pipe = surface(), R = plant.inlet - .02, X0 = plant.pipeFrom, X1 = -.01, open = [Math.PI / 2, Math.PI * 1.95]
    const onPipe = (x: number, r: number, theta: number) => new Vector3(x, plant.y + r * Math.sin(theta), plant.offset + r * Math.cos(theta))
    sheet(pipe, 30, 56, (i, j) => {
      const x = X0 + (X1 - X0) * i / 30, theta = open[0] + (open[1] - open[0]) * j / 56
      return [onPipe(x, R, theta), x - X0, theta * R, .05]
    })
    for (const theta of open) sheet(pipe, 30, 6, (i, j) => {
      const x = X0 + (X1 - X0) * i / 30, r = R * j / 6
      return [onPipe(x, r, theta), x - X0, r, .05]
    })
    sheet(pipe, 6, 56, (i, j) => { // cut face at the pipe's end
      const theta = open[0] + (open[1] - open[0]) * j / 56, r = R * i / 6
      return [onPipe(X1, r, theta), X1 - X0, theta * r, .05]
    })
    add(parents.penstock, pipe)
    const spiral = surface(), t0 = plant.cut, t1 = .88
    const casing = (t: number, cross: number, scale: number) => {
      const phi = plant.angle(t), centre = plant.centre(t), section = (plant.section(t) - .02) * scale
      const r = Math.max(1.8, centre + section * Math.cos(cross))
      let y = plant.y + section * Math.sin(cross)
      if (r < 2.07) y = Math.min(1.6, Math.max(1.04, y))
      return plant.clear(new Vector3(r * Math.cos(phi), y, r * Math.sin(phi)), plant.inlet - .02)
    }
    const lengthAt = (t: number) => -X0 + t * plant.wrap * 2.9 // continues the inlet's metres
    sheet(spiral, 90, 36, (i, j) => {
      const t = t0 + (t1 - t0) * i / 90, cross = 2 * Math.PI * j / 36
      return [casing(t, cross, 1), lengthAt(t), cross * .6, .12]
    })
    sheet(spiral, 1, 36, (i, j) => { // cut face where the casing is sawn open
      const cross = 2 * Math.PI * j / 36
      return [casing(t0, cross, i), lengthAt(t0), cross * .6 * i, .12]
    })
    add(parents.distributor, spiral)
  } else {
    // Inlet pipe (bore .70, axis y 1.2 along x): wall from θ π/2 to 1.95π as the steel, cut faces at both ends.
    const pipe = surface(), R = .68, X0 = -6.42, X1 = -1.93, open = [Math.PI / 2, Math.PI * 1.95]
    const onPipe = (x: number, r: number, theta: number) => new Vector3(x, 1.2 + r * Math.sin(theta), r * Math.cos(theta))
    sheet(pipe, 24, 40, (i, j) => {
      const x = X0 + (X1 - X0) * i / 24, theta = open[0] + (open[1] - open[0]) * j / 40
      return [onPipe(x, R, theta), x - X0, theta * R, .05]
    })
    for (const theta of open) sheet(pipe, 24, 4, (i, j) => {
      const x = X0 + (X1 - X0) * i / 24, r = R * j / 4
      return [onPipe(x, r, theta), x - X0, r, .05]
    })
    add(parents.penstock, pipe)

    // Spiral casing: the section circle (clipped at the stay ring, r 1.80) to where the casing is cut away.
    const spiral = surface(), tEnd = (Math.PI * .155 + Math.PI) / (2 * Math.PI * .88)
    const casing = (t: number, cross: number, scale: number) => {
      const phi = -Math.PI + 2 * Math.PI * .88 * t, centre = 1.93 - .27 * t, section = (.68 - .45 * t - .02) * scale
      const r = Math.max(1.8, centre + section * Math.cos(cross))
      return new Vector3(r * Math.cos(phi), 1.2 + section * Math.sin(cross), r * Math.sin(phi))
    }
    const lengthAt = (t: number) => 4.49 + t * 2 * Math.PI * .88 * 1.8 // continues the inlet's metres
    sheet(spiral, 60, 32, (i, j) => {
      const t = tEnd * i / 60, cross = 2 * Math.PI * j / 32
      return [casing(t, cross, 1), lengthAt(t), cross * .5, .12]
    })
    sheet(spiral, 1, 32, (i, j) => { // cut face where the front quadrant of the casing is removed
      const cross = 2 * Math.PI * j / 32
      return [casing(tEnd, cross, i), lengthAt(tEnd), cross * .5 * i, .12]
    })
    add(parents.distributor, spiral)
  }

  // Draft tube: same section law as the steel liner, 3 cm inside it, open over the same front wedge.
  const tube = surface(), start = 2.36, sweep = 2 * Math.PI + .13 - start
  const centre = new Vector3(), tangent = new Vector3(), length = draft.getLength()
  const liner = (u: number, angle: number, scale: number) => {
    draft.getPointAt(u, centre); draft.getTangentAt(u, tangent)
    const flare = u * u * (3 - 2 * u), exponent = 1 - .63 * flare, s = Math.sin(angle), c = Math.cos(angle)
    const height = (1.13 - .31 * flare) * Math.sign(c) * Math.abs(c) ** exponent * scale
    const width = (1.13 + .44 * flare) * Math.sign(s) * Math.abs(s) ** exponent * scale
    return new Vector3(centre.x - tangent.y * height, centre.y + tangent.x * height, centre.z + width)
  }
  const churn = (u: number) => .12 + .38 * Math.exp(-((u / .25) ** 2)) // swirl off the runner; a little air only near the runner outlet
  const ahead = 9.2
  sheet(tube, 48, 44, (i, j) => {
    const u = i / 48, angle = start + sweep * j / 44
    return [liner(u, angle, 1), ahead + u * length, angle * 1.2, churn(u)]
  })
  for (const angle of [start, start + sweep]) sheet(tube, 48, 4, (i, j) => {
    const u = i / 48
    return [liner(u, angle, j / 4), ahead + u * length, j * .3, churn(u)]
  })
  add(parents.draft, tube)

  return {
    meshes,
    update(travel: number, flow: number | null, visible: boolean) {
      phase.value = travel * 1.6
      for (const mesh of meshes) mesh.visible = visible && flow !== null && flow > 0
    },
  }
}
