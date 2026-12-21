<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Grip, LayoutDashboard, Scaling } from 'lucide-vue-next'
import { describeError, latest, number, utc, type Sample } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { cardName, qualityLabel, sourceLabel } from '../navigation'
import SeriesChart from '../components/SeriesChart.vue'
import { clamp, kinds, type Design, type Widget } from './model'
import { bindingKey, readBinding } from './readings'
const props = defineProps<{ design: Design; site: string; editing?: boolean; selected?: string; tick?: number }>()
const emit = defineEmits<{
  gestureStart: []
  gestureEnd: []
  select: [id: string]
  geometry: [id: string, patch: Partial<Widget>]
}>()
const grid = ref<HTMLElement>()
type SeriesState = { samples: Sample[]; error?: string }
const bindings = computed(() => {
  const groups = new Map<string, boolean>()
  for (const c of props.design.cards)
    if (c.kind !== 'note' && c.signal && c.equipment_id) {
      const key = bindingKey(c)
      groups.set(key, Boolean(groups.get(key) || c.kind === 'trend'))
    }
  return JSON.stringify([...groups].sort(([a], [b]) => a.localeCompare(b)))
})
const data = useLoad(async (abort) => {
  const keys: [string, boolean][] = JSON.parse(bindings.value)
  const site = props.site,
    range = props.design.time_range
  const out: Record<string, SeriesState> = {}
  for (let start = 0; start < keys.length && !abort.aborted; start += 6) {
    await Promise.all(
      keys.slice(start, start + 6).map(async ([key, trend]) => {
        const [equipment_id, signal, source] = JSON.parse(key)
        try {
          out[key] = { samples: await readBinding(site, { equipment_id, signal, source }, range, trend, abort) }
        } catch (cause) {
          out[key] = { samples: [], error: describeError(cause) }
        }
      }),
    )
  }
  return out
})
watch(
  () => props.tick,
  () => data.refresh(),
)
const seriesFor = (c: Widget) => data.data.value?.[bindingKey(c)]
const lastByKey = computed(() =>
  Object.fromEntries(Object.entries(data.data.value || {}).map(([key, s]) => [key, latest(s.samples)])),
)
const last = (c: Widget) => lastByKey.value[bindingKey(c)]
function value(c: Widget) {
  const row = last(c)
  return !row || row.withdrawn || ['bad', 'missing'].includes(row.quality.toLowerCase())
    ? null
    : row.normalized_value
}
function percent(c: Widget) {
  return Math.max(0, Math.min(100, (((value(c) ?? c.minimum) - c.minimum) / (c.maximum - c.minimum)) * 100))
}
let drag: { card: Widget; resize: boolean; left: number; top: number; dx: number; dy: number } | undefined
function start(e: PointerEvent, card: Widget, resize: boolean) {
  if (!props.editing || e.button !== 0 || !grid.value) return
  emit('gestureStart')
  const css = getComputedStyle(grid.value),
    gap = parseFloat(css.columnGap)
  drag = {
    card: { ...card },
    resize,
    left: e.clientX,
    top: e.clientY,
    dx: (grid.value.clientWidth + gap) / 12,
    dy: parseFloat(css.gridAutoRows) + parseFloat(css.rowGap),
  }
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  emit('select', card.id)
}
function end() {
  if (!drag) return
  drag = undefined
  emit('gestureEnd')
}
function move(e: PointerEvent) {
  if (!drag) return
  const { card, resize, left, top, dx, dy } = drag
  const x = Math.round((e.clientX - left) / dx),
    y = Math.round((e.clientY - top) / dy)
  emit(
    'geometry',
    card.id,
    resize
      ? { w: clamp(card.w + x, 1, 12 - card.x), h: clamp(card.h + y, 1, 12) }
      : { x: clamp(card.x + x, 0, 12 - card.w), y: clamp(card.y + y, 0, 250) },
  )
}
</script>
<template>
  <div
    class="vd-canvas vd-dots"
    :data-palette="design.palette"
    :class="{ 'vd-editing': editing }"
    @click.self="emit('select', '')"
  >
    <div v-if="!design.cards.length" class="vd-canvas-empty">
      <LayoutDashboard :size="34" :stroke-width="1.3" /> <strong>{{ t('Boş tuval') }}</strong
      ><span>{{
        t(editing ? 'Soldan bir bileşen ekleyin veya şablon seçin.' : 'Bu ekrana henüz bileşen eklenmemiş.')
      }}</span>
    </div>
    <div ref="grid" class="vd-grid" @click.self="emit('select', '')">
      <section
        v-for="c in design.cards"
        :key="c.id"
        class="vd-widget"
        :class="{ 'vd-selected': editing && selected === c.id }"
        :data-kind="c.kind"
        :data-color="c.color"
        :style="{
          order: c.y * 12 + c.x,
          gridColumn: c.x + 1 + ' / span ' + c.w,
          gridRow: c.y + 1 + ' / span ' + c.h,
        }"
        @click="editing && emit('select', c.id)"
      >
        <div class="vd-widget-head">
          <component :is="kinds[c.kind].icon" :size="16" />
          <h3>{{ cardName(c) }}</h3>
          <button
            v-if="editing"
            type="button"
            class="vd-handle"
            :title="t('Taşı')"
            :aria-label="t('Bileşeni seç') + ' · ' + c.title"
            @pointerdown="start($event, c, false)"
            @pointermove="move"
            @pointerup="end"
            @lostpointercapture="end"
            @click.stop="emit('select', c.id)"
          >
            <Grip :size="15" />
          </button>
        </div>
        <p v-if="c.kind === 'note'" class="vd-note">{{ c.text || (editing ? t('Not metni girin.') : '—') }}</p>
        <p v-else-if="seriesFor(c)?.error" class="vd-no-data" role="alert">{{ t(seriesFor(c)?.error) }}</p>
        <p v-else-if="!seriesFor(c) && data.loading.value" class="vd-no-data">{{ t('Ölçümler yükleniyor…') }}</p>
        <p v-else-if="!last(c)" class="vd-no-data">{{ t('Ölçüm bulunamadı.') }}</p>
        <template v-else>
          <SeriesChart
            v-if="c.kind === 'trend'"
            :samples="seriesFor(c)?.samples || []"
            :height="170"
            :show-samples="false"
            :caption="cardName(c)"
          />
          <div v-else-if="c.kind === 'quality'" class="vd-reading">
            <strong>{{ qualityLabel(last(c)!.quality) }}</strong>
          </div>
          <div v-else class="vd-reading">
            <strong
              >{{ number(value(c), 2) }} <small>{{ last(c)?.normalized_unit }}</small></strong
            >
            <template v-if="c.kind === 'gauge' && value(c) != null"
              ><meter :min="0" :max="100" :value="percent(c)" :aria-label="c.title" />
              <div class="vd-scale">
                <span>{{ number(c.minimum) }}</span
                ><span>{{ number(c.maximum) }}</span>
              </div></template
            >
          </div>
          <div class="vd-widget-foot">
            <span>{{ sourceLabel(last(c)!.source) }} · {{ qualityLabel(last(c)!.quality) }}</span
            ><time :datetime="last(c)!.source_time">{{ utc(last(c)!.source_time) }} UTC</time>
            <small v-if="c.kind === 'trend' && seriesFor(c)?.samples.length === 1000">{{
              t('En yeni 1.000 ölçüm')
            }}</small>
          </div>
        </template>
        <button
          v-if="editing && selected === c.id"
          type="button"
          class="vd-resize"
          :title="t('Boyutlandır')"
          :aria-label="t('Boyutlandır')"
          @pointerdown.stop="start($event, c, true)"
          @pointermove="move"
          @pointerup="end"
          @lostpointercapture="end"
        >
          <Scaling :size="13" />
        </button>
      </section>
    </div>
  </div>
</template>
