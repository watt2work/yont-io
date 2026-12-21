import * as THREE from 'three'

// Periodic noise lets the terrain tile across the site without a visible seam.
function noiseGrid(side: number, seed: number) {
  const values = new Float32Array(side * side)
  for (let i = 0; i < values.length; i++) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
    values[i] = seed / 4294967296
  }
  return (u: number, v: number) => {
    const x = u * side, z = v * side, i = Math.floor(x), j = Math.floor(z)
    const fx = x - i, fz = z - j
    const sx = fx * fx * (3 - 2 * fx), sz = fz * fz * (3 - 2 * fz)
    const row = (r: number) => {
      const start = (r % side) * side
      return values[start + i % side] * (1 - sx) + values[start + (i + 1) % side] * sx
    }
    return row(j) * (1 - sz) + row(j + 1) * sz
  }
}

function surfaceMap(ctx: CanvasRenderingContext2D) {
  const texture = new THREE.CanvasTexture(ctx.canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping
  texture.anisotropy = 8
  return texture
}

/** Metre-scale aggregate and stubble, filtered independently of the broad soil colour. */
function mineralTexture(vegetated: boolean) {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 384
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Canvas 2D context unavailable')
  const pixels = ctx.createImageData(384,384)
  const clumps = noiseGrid(10,337), grit = noiseGrid(81,989)
  let seed = 2189
  const sample = () => {
    seed = (Math.imul(seed,1664525)+1013904223)>>>0
    return seed/4294967296
  }
  for (let z=0;z<384;z++) for (let x=0;x<384;x++) {
    const c = clumps(x/384,z/384)-.5
    const n = (grit(x/384,z/384)-.5)*24+(sample()-.5)*38
    const tone = (vegetated ? 176 : 152) + c*(vegetated ? 72 : 21) + n
    pixels.data.set([tone+(vegetated ? 5*c : 3),tone,tone-(vegetated ? 12*c : 5),255],4*(z*384+x))
  }
  ctx.putImageData(pixels,0,0)
  if (vegetated) {
    for(let i=0;i<7400;i++) {
      const x=sample()*384,z=sample()*384
      if(sample()>.33+clumps(x/384,z/384)*.8) continue
      ctx.strokeStyle=i%4 ? 'rgba(85,89,58,.48)' : 'rgba(231,216,166,.72)'
      ctx.beginPath()
      ctx.moveTo(x,z)
      ctx.lineTo(x+sample()*4-1.2,z-1-sample()*5)
      ctx.stroke()
    }
  }
  return surfaceMap(ctx)
}

export function inverterConcrete() {
  return new THREE.MeshStandardMaterial({map:mineralTexture(false),roughness:.94})
}

export function groundSurface(siteBounds: THREE.Vector4) {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 768
  const ctx = canvas.getContext('2d')!
  const pixels = ctx.createImageData(canvas.width, canvas.height)
  const cover = noiseGrid(7, 307), patches = noiseGrid(32, 947), tufts = noiseGrid(183, 853)
  for (let z = 0; z < canvas.height; z++) for (let x = 0; x < canvas.width; x++) {
    const u = x / canvas.width, v = z / canvas.height
    const dry = THREE.MathUtils.smoothstep(.57 * cover(u,v) + .31 * patches(u,v) + .12 * tufts(u,v), .24, .76)
    const grain = ((Math.imul(x+13, 2654435761) ^ Math.imul(z+11, 374761393)) >>> 24) / 255
    const fleck = (tufts(u,v) - .5) * 20 + (grain - .5) * 12
    const i = (z * canvas.width + x) * 4
    pixels.data[i] = 116 + 32 * dry + fleck
    pixels.data[i + 1] = 122 + 19 * dry + fleck
    pixels.data[i + 2] = 78 + 22 * dry + fleck
    pixels.data[i + 3] = 255
  }
  ctx.putImageData(pixels, 0, 0)
  const map = surfaceMap(ctx)
  map.repeat.set(54, 54)
  const material = Object.assign(new THREE.MeshStandardMaterial({map,roughness:1,vertexColors:true}), {detailMap: mineralTexture(true)})
  // Cultivation marks modulate the soil albedo in metres, on the ground itself.
  material.onBeforeCompile = shader => {
    shader.uniforms.detailMap = {value:material.detailMap}
    shader.uniforms.siteBounds = { value: siteBounds }
    shader.vertexShader = shader.vertexShader.replace('#include <common>', '#include <common>\nvarying vec2 groundXZ;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\ngroundXZ = vec2(position.x, -position.y);')
    shader.fragmentShader = shader.fragmentShader.replace('#include <common>', `#include <common>
      uniform vec4 siteBounds;
      uniform sampler2D detailMap;
      varying vec2 groundXZ;
      void cultivation(inout vec3 albedo, vec2 offset, vec2 extent, float angle, float seed) {
        vec2 delta = groundXZ - (siteBounds.xy + offset);
        vec2 p = mat2(cos(angle), -sin(angle), sin(angle), cos(angle)) * delta;
        p.x += 6.0 * sin(p.y * .013 + seed) + .12 * p.y;
        p.y += 3.5 * sin(p.x * .021 + seed);
        vec2 edges = extent - abs(p);
        float margin = min(edges.x, edges.y);
        float mask = smoothstep(-1.0, 8.0, margin);
        vec2 outside = abs(groundXZ - siteBounds.xy) - siteBounds.zw;
        mask *= smoothstep(12.0, 35.0, max(outside.x, outside.y));
        float phase = p.x * 2.6 + .8 * sin(.025 * p.y + seed);
        float rows = cos(phase) * (1.0 - smoothstep(.8,3.0,fwidth(phase)));
        float bands = cos(.16*p.x + .5*sin(.018*p.y));
        vec3 soil = mix(vec3(.90,1.035,.88), vec3(1.17,1.055,.91), seed);
        albedo *= mix(vec3(1.0), soil * (1.0 + .065*rows + .032*bands), mask);
      }`)
      .replace('#include <map_fragment>', `#include <map_fragment>
        vec3 detail = texture2D(detailMap,groundXZ*.32).rgb;
        diffuseColor.rgb *= mix(vec3(1.), detail*2.15, .88);
        cultivation(diffuseColor.rgb, vec2(-.20*siteBounds.z,-siteBounds.w-98.0),vec2(130.,55.),.24,.88);
        cultivation(diffuseColor.rgb, vec2(-.20*siteBounds.z+44.,-siteBounds.w-225.0),vec2(164.,61.),.20,.24);
        cultivation(diffuseColor.rgb, vec2(siteBounds.z+136.,.22*siteBounds.w),vec2(105.,72.),-.42,.67);
        cultivation(diffuseColor.rgb, vec2(-siteBounds.z-197.,.64*siteBounds.w),vec2(128.,76.),.64,.33);`)
  }
  const ground = new THREE.Mesh(new THREE.BufferGeometry(),material)
  ground.rotation.x=-Math.PI/2
  ground.receiveShadow=true
  return ground
}

export function serviceRoadMaterial() {
  const canvas=document.createElement('canvas')
  canvas.width=canvas.height=256
  const ctx=canvas.getContext('2d')!
  const across=ctx.createLinearGradient(0,0,256,0)
  for(const [pos,color] of [[0,'#9b937d'],[.1,'#b1a692'],[.22,'#bdb29d'],[.4,'#ada28d'],[.6,'#ada28d'],[.78,'#bdb29d'],[.9,'#b1a692'],[1,'#9b937d']] as const) across.addColorStop(pos,color)
  ctx.fillStyle=across;ctx.fillRect(0,0,256,256)
  let seed=271
  const sample=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
  for(let i=0;i<12000;i++){
    ctx.fillStyle=i%2?'rgba(69,61,53,.18)':'rgba(245,235,213,.29)'
    ctx.fillRect(sample()*256,sample()*256,1+sample()*2,1+sample())
  }
  return new THREE.MeshStandardMaterial({map:surfaceMap(ctx),roughness:.97})
}

/** Sky and ground radiance for the cover glass at oblique viewing angles. */
export function glassEnvironment(renderer: THREE.WebGLRenderer) {
  const canvas=document.createElement('canvas')
  canvas.width=256;canvas.height=128
  const ctx=canvas.getContext('2d')!
  const sky=ctx.createLinearGradient(0,0,0,128)
  for(const [y, tone] of [[0,'#497fae'],[.28,'#81b0d3'],[.49,'#e0e8e9'],[.53,'#91927a'],[1,'#5a5c4e']] as const) sky.addColorStop(y,tone)
  ctx.fillStyle=sky;ctx.fillRect(0,0,256,128)
  const map=new THREE.CanvasTexture(canvas)
  map.colorSpace=THREE.SRGBColorSpace;map.mapping=THREE.EquirectangularReflectionMapping
  const generator=new THREE.PMREMGenerator(renderer)
  const environment=generator.fromEquirectangular(map)
  generator.dispose()
  return {environment,map}
}
/** Front sheet of a generic inverter enclosure, shown when the camera reaches the service lane. */
export function inverterFace() {
  const canvas=document.createElement('canvas')
  canvas.width=768;canvas.height=512
  const ctx=canvas.getContext('2d')!
  ctx.fillStyle='#d3d9d6';ctx.fillRect(0,0,768,512)
  ctx.strokeStyle='#899493';ctx.lineWidth=3;ctx.strokeRect(14,14,740,484)
  ctx.fillStyle='#364749';ctx.fillRect(44,49,174,83)
  ctx.fillStyle='#94b8af';ctx.fillRect(55,61,105,40)
  ctx.fillStyle='#213a39';ctx.font='25px monospace';ctx.fillText('AC',65,90)
  ctx.fillStyle='#739d91';ctx.beginPath();ctx.arc(190,80,5,0,2*Math.PI);ctx.fill()
  ctx.fillStyle='#8c9895';ctx.fillRect(46,356,190,2)
  ctx.fillStyle='#344645';ctx.font='600 22px sans-serif';ctx.fillText('DC / AC',46,389)
  for(const x of [27,741])for(const y of [27,485]){
    ctx.fillStyle='#8c9591';ctx.beginPath();ctx.arc(x,y,4,0,2*Math.PI);ctx.fill()
    ctx.fillStyle='#53615d';ctx.fillRect(x-2,y-.65,4,1.3)
  }
  return new THREE.MeshStandardMaterial({map:surfaceMap(ctx),roughness:.55,metalness:.22})
}
