import { type MeshStandardMaterial, Vector2 } from 'three'

/*
 * Mass concrete as it looks after some winters: formwork lifts every 1.5 m with a slightly different tone
 * each, the 15 m contraction joints of a gravity dam (when `blocks` is set, along the dam axis z), dark
 * seepage and rain streaks running down from the lift joints and a broad grime/tone variation. Works in
 * object space, so geometry must be authored in the frame the joints refer to (the dam frame here).
 */
export function weathered(base: MeshStandardMaterial, options: { blocks?: number; key: string }) {
  const material = base.clone()
  material.normalScale = new Vector2(.22, .22)
  material.customProgramCacheKey = () => `yesilirmak-cast-${options.key}`
  material.onBeforeCompile = shader => {
    shader.vertexShader = `varying vec3 castPoint;\n${shader.vertexShader}`
      .replace('#include <begin_vertex>', '#include <begin_vertex>\ncastPoint = position;')
    shader.fragmentShader = `varying vec3 castPoint;
      float cHash(vec2 p) { p = fract(p * vec2(234.34, 435.345)); p += dot(p, p + 34.23); return fract(p.x * p.y); }
      float cNoise(vec2 p) {
        vec2 i = floor(p), f = fract(p), u = f * f * (3. - 2. * f);
        return mix(mix(cHash(i), cHash(i + vec2(1, 0)), u.x), mix(cHash(i + vec2(0, 1)), cHash(i + vec2(1, 1)), u.x), u.y);
      }
      ${shader.fragmentShader}`.replace('#include <map_fragment>', `
      {
        // The photo texture carries board-form marks; at dam scale they read as pinstripes, so blend two
        // scales and keep only a little of its contrast. The procedural layers below carry the character.
        vec3 fine = texture2D(map, vMapUv).rgb, broad = texture2D(map, vMapUv * .23 + .37).rgb;
        vec3 sampled = mix(fine, broad, .5);
        float mean = dot(sampled, vec3(.333));
        diffuseColor.rgb *= mix(vec3(.66), mix(vec3(mean), sampled, .5), .35) / .66;
      }
      {
        vec3 q = castPoint;
        float along = q.z + q.x; // runs along any face that is not a pure x or z face
        float lift = q.y / 1.5, liftId = floor(lift);
        float width = max(fwidth(q.y), 1e-4);
        float liftLine = (1. - smoothstep(.0, max(.022, width), abs(fract(lift + .5) - .5) * 1.5)) * (1. - smoothstep(.06, .35, width));
        float tone = .96 + .08 * cHash(vec2(liftId, ${options.blocks ? `floor(q.z / ${options.blocks.toFixed(1)})` : '3.'}));
        float grime = cNoise(vec2(along * .021, q.y * .035)) * .6 + cNoise(vec2(along * .07, q.y * .11)) * .4;
        // Seepage streaks: narrow across the face, long down it, strongest just under each lift joint.
        float streak = cNoise(vec2(along * .38, q.y * .03 + cHash(vec2(floor(along * .38), 1.)) * 9.)) * (1. - smoothstep(.04, .25, fwidth(along)));
        float underJoint = 1. - fract(lift);
        float stain = smoothstep(.58, .92, streak) * (.45 + .55 * underJoint);
        float shade = .84 * tone * (.86 + .2 * grime) * (1. - .2 * stain) * (1. - .45 * liftLine);
        ${options.blocks ? `
        float blockWidth = max(fwidth(q.z), 1e-4);
        float joint = 1. - smoothstep(.0, max(.04, blockWidth), abs(fract(q.z / ${options.blocks.toFixed(1)} + .5) - .5) * ${options.blocks.toFixed(1)});
        shade *= 1. - .5 * joint * (1. - smoothstep(.08, .5, blockWidth));` : ''}
        // Efflorescence: faint pale bloom along some lift joints.
        shade += .05 * liftLine * step(.7, cHash(vec2(liftId, floor(along / 6.))));
        diffuseColor.rgb *= shade;
      }`)
  }
  return material
}
