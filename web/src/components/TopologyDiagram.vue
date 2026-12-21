<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { Activity, ArrowDown, Bell, BookOpen, ChartNoAxesCombined, Cpu, Database, Gauge, HardDrive, KeyRound, Layers3, LockKeyhole, Monitor, Network, Package, PanelsTopLeft, Radio, Server, type LucideIcon } from 'lucide-vue-next'
import { type diagramFor, label, nodeName } from '../topology/graph'
import { language } from '../preferences'
import { t } from '../i18n'

const props = defineProps<{ diagram: ReturnType<typeof diagramFor>; selected: string }>()
const emit = defineEmits<{ select: [key: string] }>()
const icons: Record<string, LucideIcon> = { monitor: Monitor, network: Network, key: KeyRound, database: Database, server: Server, radio: Radio, layers: Layers3, lock: LockKeyhole, chart: ChartNoAxesCombined, bell: Bell, book: BookOpen, cpu: Cpu, package: Package, drive: HardDrive, gauge: Gauge, activity: Activity, panels: PanelsTopLeft }
const board = ref<HTMLElement>()
const arrow = 'topology-arrow-' + useId().replace(/:/g, '')
const paths = ref<{ from: string; to: string; d: string; testOnly?: boolean }[]>([])
const neighbours = computed(() => new Set(props.diagram.links.flatMap(edge =>
  edge.from.key === props.selected ? [edge.to.key] : edge.to.key === props.selected ? [edge.from.key] : [])))
const testNodes = computed(() => new Set(props.diagram.links.filter(edge => edge.testOnly)
  .flatMap(edge => [edge.from.key, edge.to.key])))
let observer: ResizeObserver | undefined
let frame = 0

function draw() {
  const host = board.value
  if (!host || host.clientWidth < 780) { paths.value = []; return }
  const origin = host.getBoundingClientRect()
  const boxes = new Map(Array.from(host.querySelectorAll<HTMLButtonElement>('[data-node-key]'),
    button => [button.dataset.nodeKey!, button.getBoundingClientRect()] as const))
  paths.value = props.diagram.links.flatMap(edge => {
    const a = boxes.get(edge.from.key), b = boxes.get(edge.to.key)
    if (!a || !b) return []
    const x1 = a.right - origin.left, x2 = b.left - origin.left - 2
    const y1 = a.top - origin.top + a.height / 2, y2 = b.top - origin.top + b.height / 2
    const mid = (x1 + x2) / 2
    return [{ from: edge.from.key, to: edge.to.key, testOnly: edge.testOnly,
      d: 'M ' + x1 + ' ' + y1 + ' C ' + mid + ' ' + y1 + ', ' + mid + ' ' + y2 + ', ' + x2 + ' ' + y2 }]
  })
}
function schedule() {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(draw)
}
watch([() => props.diagram, language], schedule, { flush: 'post' })
onMounted(() => {
  observer = new ResizeObserver(schedule)
  observer.observe(board.value!)
  void document.fonts.ready.then(() => { if (board.value) schedule() })
  schedule()
})
onBeforeUnmount(() => { observer?.disconnect(); cancelAnimationFrame(frame) })
</script>

<template>
  <div class="chart-wrap">
    <div ref="board" class="diagram-board" :style="{ '--layers': diagram.layers.length }" role="group" :aria-label="t('Etkileşimli topoloji çizimi')">
      <svg class="wires" width="100%" height="100%" aria-hidden="true" focusable="false">
        <defs><marker v-for="state in ['rest','on']" :id="arrow + state" :key="state" viewBox="0 0 9 9" refX="8" refY="4.5" markerWidth="8" markerHeight="8" orient="auto" markerUnits="userSpaceOnUse">
          <path d="M1 1 L8 4.5 L1 8" fill="none" :class="state" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"/>
        </marker></defs>
        <path v-for="edge in paths" :key="edge.from + ':' + edge.to" :d="edge.d" fill="none"
          :class="edge.from === selected || edge.to === selected ? 'on' : 'rest'"
          :stroke-dasharray="edge.testOnly ? '4 4' : undefined"
          :marker-end="'url(#' + arrow + (edge.from === selected || edge.to === selected ? 'on' : 'rest') + ')'"/>
      </svg>
      <section v-for="(layer, index) in diagram.layers" :key="index" class="stage">
        <h4>{{ label(layer.name) }}</h4>
        <div class="stage-nodes">
          <button v-for="node in layer.nodes" :key="node.key" type="button" class="component" :class="{ related: neighbours.has(node.key), 'test-node': testNodes.has(node.key) }"
            :data-node-key="node.key" :data-icon="node.icon" :aria-label="nodeName(node)" :aria-pressed="selected === node.key" @click="emit('select',node.key)">
            <component :is="icons[node.icon]" :size="18" :stroke-width="1.65" class="symbol" aria-hidden="true" />
            <span><strong>{{ node.site?.name ?? label(node.name) }}</strong><small>{{ node.site ? label(node.name) : label(node.caption) }}</small></span>
          </button>
        </div>
        <ArrowDown v-if="index < diagram.layers.length - 1" class="step-arrow" :size="16" aria-hidden="true"/>
      </section>
    </div>
  </div>
</template>

<style scoped>
.chart-wrap { container-type: inline-size; background-color: var(--bg); background-image: radial-gradient(color-mix(in srgb,var(--line) 63%,transparent) .8px, transparent .8px); background-size: 13px 13px; }
.diagram-board { display: grid; grid-template-columns: repeat(var(--layers), minmax(0,1fr)); gap: clamp(24px,3.3cqi,48px); padding: 18px 18px 25px; position: relative; isolation: isolate; }
.wires { position: absolute; inset: 0; overflow: visible; pointer-events: none; z-index: -1; }
.wires path.rest { stroke: var(--control-line); }
.wires > path { stroke-width: 1.5; }
.wires path.on { stroke: var(--accent); }
.wires > path.on { stroke-width: 2.3; }
.stage { display: flex; flex-direction: column; min-width: 0; }
.stage h4 { margin: 0; font: 600 var(--text-sm)/1.45 'DM Sans',sans-serif; color: var(--dim); padding: 0 1px 10px; border-bottom: 1px solid var(--line); }
.stage-nodes { flex: 1; display: flex; flex-direction: column; align-items: stretch; justify-content: center; gap: 13px; padding-top: 16px; }
.component { position: relative; min-width: 0; width: 100%; display: flex; justify-content: flex-start; align-items: center; gap: 9px; min-height: 60px; text-align: start; padding: 9px 10px; color: var(--text); background: var(--panel); border: 1px solid var(--line); border-radius: 7px; box-shadow: 0 2px 4px #0001; }
.component { --symbol-ink: var(--accent); }
.component:is([data-icon="radio"],[data-icon="network"],[data-icon="lock"]) { --symbol-ink: var(--cyan); }
.component:is([data-icon="database"],[data-icon="book"],[data-icon="drive"]) { --symbol-ink: var(--amber); }
.component:is([data-icon="layers"],[data-icon="key"],[data-icon="package"],[data-icon="cpu"]) { --symbol-ink: var(--violet); }
.component:is([data-icon="chart"],[data-icon="bell"],[data-icon="panels"]) { --symbol-ink: var(--series-green); }
.component .symbol { flex: none; color: var(--symbol-ink); }
.component span { min-width: 0; }
.component strong, .component small { display: block; overflow-wrap: anywhere; }
.component strong { font-size: var(--text-md); line-height: 1.22; font-weight: 680; }
.component small { margin-top: 3px; color: var(--dim); font-size: var(--text-xs); line-height: 1.28; font-weight: 500; }
.component.related { border-color: var(--tint-border); }
.component.test-node { border-style: dashed; }
.component:hover { border-color: var(--control-line); background: var(--hover); }
.component[aria-pressed="true"] { background: var(--tint); border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }
.step-arrow { display: none; }
@container (min-width:780px) and (max-width:970px) {
  .component { gap: 6px; padding-inline: 7px; }
  .component strong { font-size: var(--text-base); }
}
@container (max-width:779.99px) {
  .diagram-board { display: flex; flex-direction: column; gap: 0; padding: 16px; }
  .wires { display: none; }
  .stage { position: relative; padding: 0 0 17px 16px; border-left: 1px solid var(--tint-border); }
  .stage:last-child { padding-bottom: 0; border-color: transparent; }
  .stage::before { content: ''; position: absolute; left: -4px; top: 5px; width: 7px; height: 7px; background: var(--accent); border-radius: 100%; }
  .stage h4 { padding: 0; border: none; }
  .stage-nodes { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 7px; padding-top: 7px; }
  .stage-nodes > :only-child { grid-column: 1/-1; }
  .component { min-height: 53px; padding: 7px 9px; }
  .component small { font-size: var(--text-xs); }
  .step-arrow { display: block; position: absolute; left: -8.5px; bottom: 0; color: var(--accent); background: var(--bg); }
}
@container (max-width:400px) {
  .component { gap: 6px; padding: 7px; }
  .component strong { font-size: var(--text-base); }
  .component .symbol { width: 15px; }
}
</style>
