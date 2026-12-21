<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { number } from '../../format'
import { t } from '../../i18n'
import Icon from '../../Icon.vue'
import { heatPosition, type MapModule, type PackAt, type PackHeatMap } from '../3-calc'

// Thermal monitoring of one pack: the module that slides out of the rack, seen from above with its cells where they
// stand, the back of the module at the top and the handles at the bottom. Each cell's temperature sits at the middle of
// its place and the field between is drawn smoothly through them (a cubic curve through the neighbours), so the heat
// reads as it spreads. Colours run from the pack's own mean out to either end. The pack is picked here (or follows the
// module opened on the scene); clicking a cell opens it on the scene.
const props = defineProps<{
  pack: PackHeatMap
  /** How many blocks, racks per block and modules per rack there are to pick from. */
  layout: { blocks: number; racks: number; modules: number }
  /** The plant's hottest packs, hottest first. */
  hottestPacks: MapModule[]
  /** The cell shown on the scene, outlined here. */
  currentCell?: number | null
  /** Shows a close button in the header. */
  closable?: boolean
}>()
const emit = defineEmits<{ select: [at: PackAt]; open: [at: PackAt & { cell?: number }]; close: [] }>()

// Cool to hot: blue, teal, green, yellow, orange, red; the mean sits between green and yellow.
const STOPS: [number, number[]][] = [
  [-1, [74, 122, 196]], [-.55, [92, 172, 186]], [-.15, [156, 202, 132]], [.15, [234, 214, 112]], [.55, [238, 160, 88]], [1, [214, 86, 70]],
]
function rgb(position: number) {
  const p = Math.max(-1, Math.min(1, position))
  let i = 0
  while (i < STOPS.length - 2 && p > STOPS[i + 1][0]) i++
  const [a, from] = STOPS[i], [b, to] = STOPS[i + 1], k = (p - a) / (b - a)
  return from.map((c, j) => Math.round(c + (to[j] - c) * k))
}
const scale = computed(() => `linear-gradient(90deg, ${STOPS.map(([p, c]) => `rgb(${c.join(',')}) ${((p + 1) / 2) * 100}%`).join(', ')})`)
const centre = computed(() => ({ median: props.pack.mean, spread: props.pack.spread }))

// Catmull-Rom through four neighbours, across then down; places past the edge (or past the last cell) repeat the edge.
function cubic(p0: number, p1: number, p2: number, p3: number, k: number) {
  const value = p1 + .5 * k * (p2 - p0 + k * (2 * p0 - 5 * p1 + 4 * p2 - p3 + k * (3 * (p1 - p2) + p3 - p0)))
  return Math.min(Math.max(p1, p2), Math.max(Math.min(p1, p2), value))
}
function sample(x: number, y: number) {
  const { rows, cols, temps } = props.pack
  const at = (row: number, col: number) => temps[Math.min(temps.length - 1, Math.max(0, Math.min(rows - 1, row)) * cols + Math.max(0, Math.min(cols - 1, col)))]
  const r0 = Math.floor(y), c0 = Math.floor(x), kr = y - r0, kc = x - c0
  const across = (row: number) => cubic(at(row, c0 - 1), at(row, c0), at(row, c0 + 1), at(row, c0 + 2), kc)
  return cubic(across(r0 - 1), across(r0), across(r0 + 1), across(r0 + 2), kr)
}
/** Canvas pixels per cell place, across and down; the browser smooths the rest when it scales the canvas up. */
const PX = 12, PY = 18
const canvas = ref<HTMLCanvasElement | null>(null)
function paint() {
  const el = canvas.value
  if (!el) return
  const { rows, cols } = props.pack, w = cols * PX, h = rows * PY
  el.width = w; el.height = h
  const ctx = el.getContext('2d')
  if (!ctx) return
  const image = ctx.createImageData(w, h)
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const [red, green, blue] = rgb(heatPosition(centre.value, sample((x + .5) / PX - .5, (y + .5) / PY - .5)))
      const i = (y * w + x) * 4
      image.data[i] = red; image.data[i + 1] = green; image.data[i + 2] = blue; image.data[i + 3] = 255
    }
  }
  ctx.putImageData(image, 0, 0)
}
onMounted(paint)
watch(() => props.pack, paint, { flush: 'post' })

const places = computed(() => props.pack.temps.map((temp, i) => ({ cell: i + 1, temp })))
const rank = (cell: number) => props.pack.hottest.indexOf(cell) + 1
const where = computed(() => t('Blok {b} · Raf {r} · Modül {m}', { b: props.pack.block, r: props.pack.rack, m: props.pack.module }))
const options = (count: number) => Array.from({ length: count }, (_, i) => i + 1)
function pick(field: keyof PackAt, value: string) {
  emit('select', { block: props.pack.block, rack: props.pack.rack, module: props.pack.module, [field]: Number(value) })
}
const isShown = (at: MapModule) => at.block === props.pack.block && at.rack === props.pack.rack && at.module === props.pack.module

const tip = ref<{ text: string; x: number; y: number } | null>(null)
function hover(event: PointerEvent, cell: number, temp: number) {
  const box = (event.currentTarget as HTMLElement).closest('.heatmap')!.getBoundingClientRect()
  const delta = temp - props.pack.mean
  tip.value = {
    text: t('Hücre {c}: {temp} °C ({d} °C modül ortalamasına göre)', {
      c: cell, temp: number(temp, 1), d: `${delta >= 0 ? '+' : '−'}${number(Math.abs(delta), 1)}`,
    }),
    x: event.clientX - box.left, y: event.clientY - box.top,
  }
}
const focusedCell = ref(1)
const tabStop = (cell: number) => cell === (focusedCell.value <= props.pack.temps.length ? focusedCell.value : 1)
const directions: Record<string, [number, number]> = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] }
function moveFocus(event: KeyboardEvent, cell: number) {
  const direction = directions[event.key]
  if (!direction) return
  event.preventDefault()
  const { rows, cols, temps } = props.pack
  const row = Math.max(0, Math.min(rows - 1, Math.floor((cell - 1) / cols) + direction[0]))
  const col = Math.max(0, Math.min(cols - 1, ((cell - 1) % cols) + direction[1]))
  const next = Math.min(temps.length, row * cols + col + 1)
  const field = (event.currentTarget as HTMLElement).closest('.heatmap-cells')
  field?.querySelector<HTMLButtonElement>(`[data-cell="${next}"]`)?.focus()
}
</script>

<template>
  <section class="heatmap" :aria-label="t('Termal izleme')" @pointerleave="tip = null">
    <header class="heatmap-head">
      <h3>{{ t('Termal izleme') }} <small>{{ t('Modül sıcaklık haritası · °C · anlık') }}</small></h3>
      <div class="heatmap-scale">
        <span>{{ number(pack.mean - pack.spread, 1) }}</span>
        <i :style="{ background: scale }" aria-hidden="true"/>
        <span>{{ number(pack.mean + pack.spread, 1) }} °C</span>
        <em>{{ t('modül ortalaması {m} °C', { m: number(pack.mean, 1) }) }}</em>
        <button v-if="closable" type="button" class="heatmap-close" :title="t('Termal izlemeyi kapat')" :aria-label="t('Termal izlemeyi kapat')" @click="emit('close')">
          <Icon name="close" :size="14"/></button>
      </div>
    </header>

    <div class="heatmap-pick">
      <label>{{ t('Blok') }}
        <select :value="pack.block" @change="pick('block', ($event.target as HTMLSelectElement).value)">
          <option v-for="n in options(layout.blocks)" :key="n" :value="n">{{ n }}</option>
        </select></label>
      <label>{{ t('Raf') }}
        <select :value="pack.rack" @change="pick('rack', ($event.target as HTMLSelectElement).value)">
          <option v-for="n in options(layout.racks)" :key="n" :value="n">{{ n }}</option>
        </select></label>
      <label>{{ t('Modül') }}
        <select :value="pack.module" @change="pick('module', ($event.target as HTMLSelectElement).value)">
          <option v-for="n in options(layout.modules)" :key="n" :value="n">{{ n }}</option>
        </select></label>
      <span v-if="hottestPacks.length" class="heatmap-hot">{{ t('En sıcak modüller') }}
        <button v-for="(item, i) in hottestPacks" :key="`${item.block}-${item.rack}-${item.module}`" type="button"
          :aria-pressed="isShown(item)" :title="t('Blok {b} · Raf {r} · Modül {m}: {temp} °C', { b: item.block, r: item.rack, m: item.module, temp: number(item.temp, 1) })"
          @click="emit('select', { block: item.block, rack: item.rack, module: item.module })">
          <b>{{ i + 1 }}</b> B{{ item.block }}·R{{ item.rack }}·M{{ item.module }} <small>{{ number(item.temp, 1) }} °C</small></button>
      </span>
      <button type="button" class="heatmap-open" @click="emit('open', { block: pack.block, rack: pack.rack, module: pack.module })">
        <Icon name="locate" :size="14"/> {{ t('Sahnede aç') }}</button>
    </div>

    <figure class="heatmap-pack">
      <figcaption>{{ where }} <span>{{ t('{n} hücre · üstten görünüş', { n: pack.temps.length }) }}</span></figcaption>
      <span class="heatmap-side">{{ t('Arka') }}</span>
      <div class="heatmap-field" :style="{ aspectRatio: `${pack.cols} / ${pack.rows * 1.45}` }">
        <canvas ref="canvas" aria-hidden="true"/>
        <div class="heatmap-cells" :style="{ gridTemplateColumns: `repeat(${pack.cols}, 1fr)`, gridTemplateRows: `repeat(${pack.rows}, 1fr)` }">
          <button v-for="item in places" :key="item.cell" type="button" :data-cell="item.cell" :data-current="currentCell === item.cell || undefined"
            :tabindex="tabStop(item.cell) ? 0 : -1"
            :aria-label="t('Hücre {c}: {temp} °C', { c: item.cell, temp: number(item.temp, 1) })"
            @focus="focusedCell = item.cell" @keydown="moveFocus($event, item.cell)"
            @pointermove="hover($event, item.cell, item.temp)" @pointerleave="tip = null"
            @click="emit('open', { block: pack.block, rack: pack.rack, module: pack.module, cell: item.cell })">
            <b v-if="rank(item.cell)">{{ rank(item.cell) }}</b>
            <i v-else-if="pack.coolest === item.cell" data-mark="cold"/>
            <span v-if="pack.cols <= 16">{{ number(item.temp, 1) }}</span>
          </button>
        </div>
      </div>
      <span class="heatmap-side">{{ t('Ön · kulplar') }}</span>
    </figure>

    <p class="heatmap-stats">
      <span>{{ t('En yüksek {t} °C (hücre {c})', { t: number(pack.max, 1), c: pack.hottest[0] }) }}</span>
      <span>{{ t('En düşük {t} °C (hücre {c})', { t: number(pack.min, 1), c: pack.coolest }) }}</span>
      <span>{{ t('Modül içi fark {d} °C', { d: number(pack.max - pack.min, 1) }) }}</span>
    </p>
    <p class="heatmap-key">
      <span><b>1</b><b>2</b><b>3</b> {{ t('modülün en sıcak hücreleri') }}</span>
      <span><i data-mark="cold"/> {{ t('modülün en soğuk hücresi') }}</span>
      <span>{{ t('Değerler hücre ortalarındadır, arası yumuşak geçişle çizilir; tıklayınca hücre sahnede açılır.') }}</span>
      <span>{{ t('Ok tuşlarıyla gezin, Enter ile hücreyi sahnede açın.') }}</span>
    </p>
    <div v-if="tip" class="heatmap-tip" role="status" :style="{ left: `${tip.x + 12}px`, top: `${tip.y + 14}px` }">{{ tip.text }}</div>
  </section>
</template>

<style scoped>
.heatmap { position:relative; display:grid; gap:10px; padding:12px 14px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px);
  background:var(--panel, #ffffff); box-shadow:var(--shadow, none); }
.heatmap-head { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px 16px; }
.heatmap-head h3 { margin:0; font-size:var(--text-sm, 12.5px); font-weight:600; }
.heatmap-head small { margin-left:6px; color:var(--faint, #8b96a2); font-weight:400; }
.heatmap-scale { display:flex; align-items:center; gap:6px; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-variant-numeric:tabular-nums; }
.heatmap-scale i { width:140px; height:8px; border-radius:4px; }
.heatmap-scale em { margin-left:4px; font-style:normal; color:var(--faint, #8b96a2); }
.heatmap-close { display:grid; place-items:center; width:28px; height:28px; margin-left:6px; padding:0; border:1px solid var(--line, #e2e6ea); border-radius:6px;
  background:none; color:var(--dim, #5f6b78); cursor:pointer; }
.heatmap-close:hover { background:var(--soft, #f2f5f7); color:var(--ink, #1d2a35); }

.heatmap-pick { display:flex; flex-wrap:wrap; align-items:center; gap:6px 12px; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.heatmap-pick label { display:inline-flex; align-items:center; gap:5px; }
.heatmap-pick select { min-width:52px; padding:3px 6px; border:1px solid var(--line, #e2e6ea); border-radius:5px; background:var(--panel, #fff); color:var(--text, #1f2933);
  font:inherit; font-variant-numeric:tabular-nums; }
.heatmap-hot { display:inline-flex; flex-wrap:wrap; align-items:center; gap:4px; }
.heatmap-hot button, .heatmap-open { display:inline-flex; align-items:center; gap:4px; padding:3px 8px; border:1px solid var(--line, #e2e6ea); border-radius:999px;
  background:none; color:var(--text, #1f2933); font:inherit; font-variant-numeric:tabular-nums; cursor:pointer; }
.heatmap-hot button small { color:var(--faint, #8b96a2); }
.heatmap-hot button[aria-pressed=true] { border-color:var(--accent, #257de0); box-shadow:inset 0 0 0 1px var(--accent, #257de0); }
.heatmap-hot button:hover, .heatmap-open:hover { background:var(--soft, #f2f5f7); }
.heatmap-open { margin-left:auto; border-radius:6px; }

.heatmap-pack { display:grid; justify-items:center; gap:3px; margin:0; }
.heatmap-pack figcaption { color:var(--text, #1f2933); font-size:var(--text-xs, 11.5px); font-weight:600; }
.heatmap-pack figcaption span { margin-left:6px; color:var(--faint, #8b96a2); font-weight:400; }
.heatmap-side { color:var(--faint, #8b96a2); font-size:10px; letter-spacing:.02em; }
.heatmap-field { position:relative; width:100%; max-width:760px; overflow:hidden; border:2px solid #c9ccd0; border-radius:5px; }
.heatmap-field canvas { position:absolute; inset:0; width:100%; height:100%; }
.heatmap-cells { position:absolute; inset:0; display:grid; }
.heatmap-cells button { position:relative; display:grid; place-items:center; min-width:0; min-height:0; padding:0; border:0; border-radius:0;
  box-shadow:inset 0 0 0 .5px rgba(255, 255, 255, .7); background:transparent; cursor:pointer; }
.heatmap-cells button span { position:absolute; bottom:3px; left:0; right:0; color:#17202a; font-size:10px; font-variant-numeric:tabular-nums; text-align:center;
  text-shadow:0 0 2px rgba(255, 255, 255, .9), 0 0 2px rgba(255, 255, 255, .9); }
.heatmap-cells button:hover { box-shadow:inset 0 0 0 1px rgba(31, 41, 51, .6); }
.heatmap-cells button[data-current] { box-shadow:inset 0 0 0 2px var(--accent, #257de0); }
.heatmap-cells button:focus-visible { outline:2px solid #17202a; outline-offset:-2px; box-shadow:inset 0 0 0 4px #fff; }
.heatmap b { display:inline-grid; place-items:center; width:15px; height:15px; border-radius:50%; background:#7f1d1d; color:#fff; font-size:9px;
  box-shadow:0 0 0 1.5px #fff; }
.heatmap-hot b { width:13px; height:13px; font-size:8px; box-shadow:none; }
.heatmap i[data-mark] { display:inline-block; width:0; height:0; border-left:5px solid transparent; border-right:5px solid transparent;
  filter:drop-shadow(0 0 1px #fff) drop-shadow(0 0 1px #fff); }
.heatmap i[data-mark=cold] { border-top:8px solid #1d4ed8; }
.heatmap-stats, .heatmap-key { display:flex; flex-wrap:wrap; align-items:center; gap:4px 14px; margin:0; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.heatmap-stats { justify-content:center; color:var(--text, #1f2933); font-variant-numeric:tabular-nums; }
.heatmap-key span { display:inline-flex; align-items:center; gap:4px; }
.heatmap-key b + b { margin-left:-1px; }
.heatmap-tip { position:absolute; z-index:2; padding:4px 8px; border-radius:4px; background:#1f2933; color:#fff; font-size:var(--text-xs, 11.5px);
  white-space:nowrap; pointer-events:none; }
</style>
