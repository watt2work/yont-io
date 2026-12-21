<script setup lang="ts">
// The station transformer in 3D, coloured by the twin's temperatures; the part its verdict points to is red.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { CircleGeometry, Color, DirectionalLight, HemisphereLight, Mesh, MeshStandardMaterial, PerspectiveCamera, Scene, WebGLRenderer } from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { t } from '../../i18n'
import { transformerModel } from './model3d'
import { parts, type Part } from './scene'

const props = defineProps<{ kva?: number; oil: number | null; hot: number | null; part: Part | null }>()
const host = ref<HTMLDivElement>()
const failed = ref(false)
const inside = ref(false)
const label = ref<{ x: number; y: number } | null>(null)
const model = transformerModel(props.kva ?? 2500)
const camera = new PerspectiveCamera(38, 1, .05, 100)
const scene = new Scene()
const floor = new Mesh(new CircleGeometry(model.size * 2.2, 48), new MeshStandardMaterial({ color: 0x9aa4ac, roughness: 1, transparent: true, opacity: .35 }))
let renderer: WebGLRenderer | undefined
let controls: OrbitControls | undefined
let resize: ResizeObserver | undefined
let frame = 0

function render() {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(() => {
    if (!renderer || !host.value) return
    renderer.render(scene, camera)
    const anchor = props.part ? model.anchors[props.part] : undefined
    const p = anchor?.clone().project(camera)
    label.value = p && p.z < 1 ? { x: (p.x + 1) * 50, y: (1 - p.y) * 50 } : null
  })
}
function paint() {
  model.paint({ oil: props.oil, hot: props.hot, part: props.part, inside: inside.value })
  render()
}
function lost(event: Event) { event.preventDefault(); failed.value = true }
onMounted(() => {
  const el = host.value
  if (!el) return
  try {
    renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' })
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
    renderer.domElement.addEventListener('webglcontextlost', lost)
    el.prepend(renderer.domElement)
    const sun = new DirectionalLight('#ffffff', 2.2), fill = new DirectionalLight('#ffffff', .8)
    sun.position.set(4, 7, 5); fill.position.set(-5, 3, -4)
    floor.rotation.x = -Math.PI / 2
    scene.add(new HemisphereLight('#ffffff', new Color(0x606870), 2), sun, fill, floor, model.root)
    const d = model.size * 2.7
    camera.position.set(d * .5, d * .34, d * .58)
    controls = new OrbitControls(camera, renderer.domElement)
    controls.target.set(0, model.height * .75, 0)
    controls.minDistance = d * .25; controls.maxDistance = d * 3; controls.maxPolarAngle = Math.PI * .52
    controls.addEventListener('change', render)
    controls.update()
    const fit = () => {
      if (!renderer || !el.clientWidth || !el.clientHeight) return
      renderer.setSize(el.clientWidth, el.clientHeight); camera.aspect = el.clientWidth / el.clientHeight
      camera.updateProjectionMatrix(); render()
    }
    fit(); paint()
    resize = new ResizeObserver(fit); resize.observe(el)
  } catch { failed.value = true }
})
watch(() => [props.oil, props.hot, props.part, inside.value], paint)
onBeforeUnmount(() => {
  resize?.disconnect(); controls?.dispose(); cancelAnimationFrame(frame)
  model.dispose(); floor.geometry.dispose(); floor.material.dispose()
  renderer?.domElement.removeEventListener('webglcontextlost', lost)
  renderer?.dispose(); renderer?.forceContextLoss(); renderer = undefined
})
</script>

<template>
  <figure class="model">
    <figcaption>{{ t('Trafo, 3B') }}
      <span class="key muted">{{ t('Renk: ikizin sıcaklıkları, maviden (30 °C) kırmızıya (130 °C)') }}</span>
      <button type="button" class="inside" :aria-pressed="inside" @click="inside = !inside">{{ t('İçini göster') }}</button>
    </figcaption>
    <div ref="host" class="stage" :aria-label="t('3B trafo. Sürükleyerek döndürün, tekerlekle yakınlaştırın.')">
      <p v-if="failed" class="empty">{{ t('Bu tarayıcı 3B modeli gösteremiyor.') }}</p>
      <span v-else-if="part && label" class="tag" :style="{ left: `${label.x}%`, top: `${label.y}%` }">{{ t(parts[part]) }}</span>
    </div>
  </figure>
</template>

<style scoped>
.model { display: grid; gap: 6px; margin: 0; }
.model figcaption { display: flex; flex-wrap: wrap; gap: 6px 14px; align-items: center; font-weight: 600; }
.key { color: var(--dim); font-weight: 400; font-size: 12px; }
.inside { margin-left: auto; }
.stage { position: relative; height: 340px; border: 1px solid var(--line); border-radius: 4px; overflow: hidden; touch-action: none;
  background: linear-gradient(#eef2f5, #d9e0e5); }
.stage :deep(canvas) { display: block; width: 100%; height: 100%; }
.tag { position: absolute; transform: translate(-50%, -130%); padding: 2px 8px; border-radius: 4px; background: var(--danger); color: #fff;
  font-size: 12px; font-weight: 600; pointer-events: none; white-space: nowrap; }
.empty { position: absolute; inset: 0; display: grid; place-items: center; margin: 0; }
</style>
