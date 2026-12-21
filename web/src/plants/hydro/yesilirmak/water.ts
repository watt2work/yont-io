import { Color, DoubleSide, MeshStandardMaterial } from 'three'
import type { WaterTime } from '../stationWater'

/*
 * Open water for the Yeşilırmak exterior. Each vertex carries its surface current (`flow`, world x/z in
 * m/s) and how much white water it shows (`foam`, 0–1); the ripples are advected along that current with
 * a two-phase flow map, so the river visibly runs downstream, the tailrace runs out into it and the
 * reservoir only drifts toward the intake and the gates. Sky reflection follows Schlick's Fresnel term,
 * so the surface reads as water at grazing angles even where no environment map is bound.
 */
export type WaterKind = 'reservoir' | 'river'

export function flowingWater(kind: WaterKind, time: WaterTime) {
  const still = kind === 'reservoir'
  const material = new MeshStandardMaterial({
    color: still ? '#1f6f72' : '#23746f', roughness: still ? .05 : .12, metalness: 0,
    vertexColors: true, transparent: true, depthWrite: false, side: DoubleSide,
  })
  material.customProgramCacheKey = () => `yesilirmak-water-v2-${kind}`
  const uniforms = {
    waterSeconds: time,
    skyHorizon: { value: new Color('#c9dbe3') },
    skyZenith: { value: new Color('#6c98bb') },
    hillShade: { value: new Color(still ? '#3c4a36' : '#46513d') },
    /** Daylight on the reflection and the white water, 1 by day; the tour lowers it with the hour. */
    waterLight: { value: 1 },
  }
  material.userData.waterLight = uniforms.waterLight
  const scale = still ? '.35' : '.6'
  material.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, uniforms)
    shader.vertexShader = `attribute vec2 flow; attribute float foam;
      varying vec2 waterFlow; varying float waterFoam; varying vec3 waterWorld;
      ${shader.vertexShader}`.replace('#include <worldpos_vertex>', `#include <worldpos_vertex>
      waterFlow = flow; waterFoam = foam;
      waterWorld = (modelMatrix * vec4(transformed, 1.)).xyz;`)
    shader.fragmentShader = `${still ? '#define WATER_STILL\n' : ''}uniform float waterSeconds, waterLight; uniform vec3 skyHorizon, skyZenith, hillShade;
      varying vec2 waterFlow; varying float waterFoam; varying vec3 waterWorld;
      float wHash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
      float wNoise(vec2 p) {
        vec2 i = floor(p), f = fract(p), u = f * f * (3. - 2. * f);
        return mix(mix(wHash(i), wHash(i + vec2(1, 0)), u.x), mix(wHash(i + vec2(0, 1)), wHash(i + vec2(1, 1)), u.x), u.y);
      }
      // Wave height: wind ripples plus, for running water, short choppy cells stretched along the current.
      float wHeight(vec2 p, vec2 along) {
        vec2 q = vec2(dot(p, along), dot(p, vec2(-along.y, along.x)));
        float h = wNoise(p * .55) * .5 + wNoise(p * 1.3 + 7.1) * .3 + wNoise(p * 3.1 - 3.7) * .2;
        #ifndef WATER_STILL
          h = h * .55 + (wNoise(vec2(q.x * .9, q.y * 2.2)) * .6 + wNoise(vec2(q.x * 2.3, q.y * 4.7) + 11.) * .4) * .45;
        #endif
        return h;
      }
      vec2 wSlope(vec2 p, vec2 along) {
        float e = .06, h = wHeight(p, along);
        return vec2(wHeight(p + vec2(e, 0), along) - h, wHeight(p + vec2(0, e), along) - h) / e;
      }
      ${shader.fragmentShader}`
    shader.fragmentShader = shader.fragmentShader.replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
      // Two-phase flow map: ripples ride the current and are re-seeded every half period without a seam.
      float speed = length(waterFlow);
      vec2 along = speed > .001 ? waterFlow / speed : vec2(1, 0);
      float period = 6.;
      float t0 = fract(waterSeconds / period), t1 = fract(waterSeconds / period + .5);
      vec2 p = waterWorld.xz * ${scale};
      vec2 s0 = wSlope(p - waterFlow * t0 * period * ${scale}, along);
      vec2 s1 = wSlope(p + 17.3 - waterFlow * t1 * period * ${scale}, along);
      float blend = abs(1. - 2. * t0);
      vec2 slope = mix(s1, s0, blend) * (${still ? '.09' : '.22'} + .25 * waterFoam);
      // Fade the ripples with distance so the far reservoir does not shimmer.
      float far = smoothstep(120., 900., length(vViewPosition));
      slope *= 1. - .75 * far;
      vec3 rippleNormal = normalize(vec3(-slope.x, 1., -slope.y));
      normal = normalize((viewMatrix * vec4(rippleNormal, 0.)).xyz);
      float crest = clamp(mix(wHeight(p + 17.3 - waterFlow * t1 * period * ${scale}, along), wHeight(p - waterFlow * t0 * period * ${scale}, along), blend), 0., 1.);`)
    shader.fragmentShader = shader.fragmentShader.replace('#include <opaque_fragment>', `
      // Fresnel sky and valley-side reflection on top of the lit water body.
      vec3 viewDir = normalize(vViewPosition);
      float cosine = clamp(dot(normal, viewDir), 0., 1.);
      float fresnel = .02 + .98 * pow(1. - cosine, 5.);
      vec3 bounce = inverseTransformDirection(reflect(-viewDir, normal), viewMatrix);
      vec3 sky = mix(skyHorizon, skyZenith, smoothstep(.0, .55, bounce.y));
      sky = mix(hillShade, sky, smoothstep(.04, .22, bounce.y)); // the valley sides fill the low reflection
      outgoingLight = mix(outgoingLight, sky * waterLight, fresnel * ${still ? '.85' : '.6'});
      // White water: aerated cells where the current is broken (tailrace boil, rapids, banks).
      float white = smoothstep(.62 - .35 * waterFoam, .95 - .25 * waterFoam, crest) * waterFoam;
      outgoingLight = mix(outgoingLight, vec3(.86, .92, .92) * waterLight, clamp(white, 0., .9));
      #include <opaque_fragment>`)
  }
  return material
}
