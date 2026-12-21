import {
  AlwaysStencilFunc, BufferAttribute, type BufferGeometry, Color, DoubleSide, InstancedMesh, KeepStencilOp, Mesh, NotEqualStencilFunc,
  type Plane, ReplaceStencilOp, ShaderMaterial, Vector2, Vector3,
} from 'three'

/** The pick outline's colour: the twin accent (twin.css --twin-accent), so the part and its card read as one. */
export const PICK_OUTLINE = new Color('#63ddc5')
const WIDTH = 2.5 // css px

// One vertex shader for the stencil mark and the ring: the ring pushes each vertex out along its smoothed normal by a
// fixed number of pixels, in clip space. Instancing, the section's clipping planes and a log depth buffer as three's own.
const vertex = (ring: boolean) => `
#include <common>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
${ring ? 'attribute vec3 outlineNormal;\nuniform vec2 resolution;\nuniform float width;' : ''}
void main() {
  mat4 model = modelMatrix;
  #ifdef USE_INSTANCING
    model = model * instanceMatrix;
  #endif
  vec4 mvPosition = viewMatrix * model * vec4(position, 1.0);
  gl_Position = projectionMatrix * mvPosition;
  ${ring ? `vec4 n = projectionMatrix * viewMatrix * model * vec4(outlineNormal, 0.0);
  if (length(n.xy) > 1e-6) gl_Position.xy += normalize(n.xy) * width * 2.0 / resolution * gl_Position.w;` : ''}
  #include <logdepthbuf_vertex>
  #include <clipping_planes_vertex>
}`
const fragment = (ring: boolean) => `
#include <common>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
${ring ? 'uniform vec3 color;\nuniform float opacity;' : ''}
void main() {
  #include <clipping_planes_fragment>
  #include <logdepthbuf_fragment>
  gl_FragColor = ${ring ? 'vec4(color, opacity)' : 'vec4(0.0)'};
}`

/** Per geometry: each vertex's normal averaged over the vertices at its position, so a box's ring has no gaps at its corners. */
const smoothed = new WeakMap<BufferGeometry, BufferAttribute>()
function outlineNormal(geometry: BufferGeometry) {
  let attribute = smoothed.get(geometry)
  if (attribute) return attribute
  const position = geometry.getAttribute('position'), normal = geometry.getAttribute('normal'), count = position.count
  const sums = new Map<string, Vector3>(), keys: string[] = [], n = new Vector3()
  for (let i = 0; i < count; i++) {
    const key = `${Math.round(position.getX(i) * 1e4)},${Math.round(position.getY(i) * 1e4)},${Math.round(position.getZ(i) * 1e4)}`
    keys.push(key)
    let sum = sums.get(key)
    if (!sum) { sum = new Vector3(); sums.set(key, sum) }
    if (normal) sum.add(n.fromBufferAttribute(normal, i).normalize())
  }
  const out = new Float32Array(count * 3)
  for (let i = 0; i < count; i++) { const s = sums.get(keys[i])!; const l = s.length() || 1; out[i * 3] = s.x / l; out[i * 3 + 1] = s.y / l; out[i * 3 + 2] = s.z / l }
  attribute = new BufferAttribute(out, 3)
  smoothed.set(geometry, attribute)
  return attribute
}

/**
 * The picked part's outline, drawn in the scene so every view and the tour show it the same way: the part keeps its
 * own look; its silhouette marks the stencil, then a ring round it is drawn in the accent where it is in view and
 * faint where something stands in front of it. Needs a renderer with a stencil buffer (twin/view.ts, the tour).
 */
export function pickOutline(planes: Plane[]) {
  const resolution = new Vector2()
  const common = { clipping: true, clippingPlanes: planes, depthWrite: false, side: DoubleSide, stencilWrite: true, stencilRef: 1 }
  const mark = new ShaderMaterial({ ...common, vertexShader: vertex(false), fragmentShader: fragment(false), colorWrite: false, depthTest: false,
    stencilFunc: AlwaysStencilFunc, stencilZPass: ReplaceStencilOp, stencilFail: ReplaceStencilOp, stencilZFail: ReplaceStencilOp })
  const ring = (opacity: number, depthTest: boolean) => new ShaderMaterial({ ...common, vertexShader: vertex(true), fragmentShader: fragment(true),
    uniforms: { color: { value: PICK_OUTLINE }, opacity: { value: opacity }, resolution: { value: resolution }, width: { value: WIDTH } },
    transparent: opacity < 1, depthTest, stencilFunc: NotEqualStencilFunc, stencilZPass: KeepStencilOp })
  const seen = ring(1, true), hidden = ring(.4, false)
  const drawn: Mesh[] = []
  function copy(of: Mesh, material: ShaderMaterial, order: number) {
    const geometry = of.geometry
    if (material !== mark && !geometry.getAttribute('outlineNormal')) geometry.setAttribute('outlineNormal', outlineNormal(geometry))
    const o = of instanceof InstancedMesh ? new InstancedMesh(geometry, material, of.count) : new Mesh(geometry, material)
    if (o instanceof InstancedMesh && of instanceof InstancedMesh) o.instanceMatrix = of.instanceMatrix
    o.renderOrder = order; o.frustumCulled = of.frustumCulled; o.castShadow = o.receiveShadow = false
    o.raycast = () => undefined // never picked itself
    o.userData.outline = true
    if (material !== mark) o.onBeforeRender = renderer => { renderer.getDrawingBufferSize(resolution); resolution.divideScalar(renderer.getPixelRatio()) }
    of.add(o); drawn.push(o)
  }
  return {
    /** Outlines exactly these meshes (none: no outline). */
    set(meshes: Iterable<Mesh>) {
      for (const o of drawn) o.removeFromParent()
      drawn.length = 0
      for (const m of meshes) { copy(m, mark, 1000); copy(m, seen, 1001); copy(m, hidden, 1002) }
    },
    dispose() { for (const o of drawn) o.removeFromParent(); drawn.length = 0; mark.dispose(); seen.dispose(); hidden.dispose() },
  }
}
