import { Color, DoubleSide, FrontSide, MeshStandardMaterial, ShaderMaterial, Vector3, type Material, type Plane, type Side } from 'three'

/**
 * X-ray shell: unlit, single-sided and nearly clear face-on, denser toward the silhouette (Fresnel), so a housing
 * reads as an outline around the solid parts inside it. Far cheaper than a double-sided transparent PBR material:
 * one pass, no lights or environment, no depth writes. Honours the clipping planes passed in.
 */
export function ghostMaterial(color: string, face: number, edge: number, planes?: Plane[]) {
  return new ShaderMaterial({
    uniforms: { tint: { value: new Color(color) }, face: { value: face }, edge: { value: edge } },
    vertexShader: /* glsl */`
      #include <common>
      #include <clipping_planes_pars_vertex>
      varying vec3 vNormalView;
      varying vec3 vToEye;
      void main() {
        #include <beginnormal_vertex>
        #include <defaultnormal_vertex>
        #include <begin_vertex>
        #include <project_vertex>
        #include <clipping_planes_vertex>
        vNormalView = normalize(transformedNormal);
        vToEye = -mvPosition.xyz;
      }`,
    fragmentShader: /* glsl */`
      #include <common>
      #include <clipping_planes_pars_fragment>
      uniform vec3 tint;
      uniform float face;
      uniform float edge;
      varying vec3 vNormalView;
      varying vec3 vToEye;
      void main() {
        #include <clipping_planes_fragment>
        float facing = abs(dot(normalize(vNormalView), normalize(vToEye)));
        float rim = pow(1.0 - facing, 2.2);
        gl_FragColor = vec4(tint * (.75 + .5 * rim), face + edge * rim);
      }`,
    transparent: true, depthWrite: false, side: FrontSide, clipping: true,
    ...(planes ? { clippingPlanes: planes } : {}), clipShadows: true,
  })
}

/** Cap colours: the steel red and the concrete (or GRP) grey of drawing practice. */
export const STEEL_CUT = new Vector3(.72, .27, .22), CONCRETE_CUT = new Vector3(.62, .6, .56)

/**
 * Section caps: faces seen from inside a cut solid are drawn flat in the output colour space (sRGB) with a 45°
 * screen hatch while capOn is 1. The materials keep one program each (no rebuild when the plane moves).
 * `plain` draws the cut face in the part's own colour, darker and without hatch: the Plants machine views, where
 * the cut is read as the machine itself (as the HES turbine section), not as a drawing.
 * A cap is a back face, so the materials are double-sided only while the cut is open (`open`); closed, each is as
 * the model has it and the insides of the solids are not drawn. Drawn, they doubled the cost of every pixel in
 * the RES nacelle, where the depth written here and the log depth buffer leave nothing hidden unshaded.
 */
export function sectionCaps(capOn: { value: number }, plain = false) {
  const capped = new Map<Material, Side>()
  const cap = (m: Material, tint: Vector3) => {
    if (capped.has(m) || m.transparent) return
    capped.set(m, m.side)
    const before = m.onBeforeCompile, key = m.customProgramCacheKey() // keyed before the hook changes
    if (capOn.value > .5) m.side = DoubleSide
    m.onBeforeCompile = (shader, r) => {
      before.call(m, shader, r)
      shader.uniforms.sectionCap = capOn; shader.uniforms.sectionTint = { value: tint }
      // A back face loses a tie: pushed back by about two pixels' depth slope, the inside of one part (a cap) never
      // fights a face of another lying in the same plane (the cooler's floor on the nacelle roof), wherever the cut is.
      shader.fragmentShader = `uniform float sectionCap;\nuniform vec3 sectionTint;\n${shader.fragmentShader}`.replace('#include <dithering_fragment>', `#include <dithering_fragment>
        #ifdef USE_LOGDEPTHBUF
          float sectionDepth = gl_FragDepth;
        #else
          float sectionDepth = gl_FragCoord.z;
        #endif
        float sectionSlope = fwidth(sectionDepth); // outside the branch: a derivative needs the whole pixel quad
        gl_FragDepth = sectionDepth + (gl_FrontFacing ? 0. : 2. * sectionSlope + 1e-6);
        if (sectionCap > .5 && !gl_FrontFacing) gl_FragColor = ${plain
          ? 'vec4(pow(clamp(diffuseColor.rgb, 0., 1.), vec3(.4545)) * .58, 1.)'
          : 'vec4(sectionTint * (mod(gl_FragCoord.x + gl_FragCoord.y, 9.) < 1.6 ? .62 : 1.), 1.)'};`)
    }
    m.customProgramCacheKey = () => `${key}|section-cap${plain ? '-plain' : ''}`
    m.needsUpdate = true
  }
  /** The cut opened or closed: back faces (the caps) drawn only while it is open. */
  const open = (on: boolean) => {
    for (const [m, side] of capped) {
      const next = on ? DoubleSide : side
      if (m.side !== next) { m.side = next; m.needsUpdate = true }
    }
  }
  return Object.assign(cap, { open })
}
