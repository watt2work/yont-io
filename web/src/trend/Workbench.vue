<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  Activity,
  ArrowLeftRight,
  Bookmark,
  Check,
  ChevronDown,
  Download,
  FileBarChart,
  Filter,
  Fingerprint,
  FolderOpen,
  Layers,
  Lightbulb,
  Link2,
  MessageSquare,
  PanelLeftClose,
  Plus,
  Radio,
  RefreshCw,
  Save,
  Search,
  Table2,
  Tag,
  WandSparkles,
  Waypoints,
  X,
} from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import { queryList } from '../explorer/model'
import { number, type Asset } from '../api'
import { assetName, sourceLabel } from '../navigation'
import { t } from '../i18n'
import { inPeriod, statistics } from './analysis'
import { iso, type Tool } from './model'
import { tr } from './format'
import { provideWorkspace } from './workspace'
import Tags from './Tags.vue'
import Builder from './Builder.vue'
import Organize from './Organize.vue'
import SearchPanel from './SearchPanel.vue'
import Insight from './Insight.vue'
import Chart from './Chart.vue'
import './trend.css'
const props = defineProps<{ site: string; plant: string; asset: Asset }>(),
  route = useRoute()
const signals = computed(() => props.asset.signals?.filter((s): s is string => typeof s === 'string') || [])
const param = (key: string) => (typeof route.query[key] === 'string' ? (route.query[key] as string) : undefined)
const linkedSeries = queryList(route.query.series)
  .slice(0, 64)
  .flatMap((value) => {
    try {
      const pair: unknown = JSON.parse(value)
      return Array.isArray(pair) && pair.length === 2 && pair.every((s) => typeof s === 'string' && s.length > 0)
        ? [{ name: pair[0] as string, source: pair[1] as string }]
        : []
    } catch {
      return []
    }
  })
const w = provideWorkspace(
  { site_id: props.site, equipment_id: props.asset.id },
  {
    signal:
      param('signal') || signals.value.find((s) => s === 'active_power') || signals.value[0] || 'active_power',
    series: linkedSeries,
    source: param('source'),
    start: param('start'),
    end: param('end'),
    known: param('known'),
    history: route.query.history === 'true',
  },
)
const link = ref(''),
  linkWarning = ref(''),
  linked = ref('')
watch(
  () => [route.query.trendView, w.libraryReady, w.items] as const,
  ([id, ready]) => {
    if (!id) {
      linked.value = ''
      linkWarning.value = ''
      return
    }
    if (!ready || typeof id !== 'string' || id === linked.value) return
    linked.value = id
    const item = w.items.find((i) => i.id === id && i.payload.kind === 'view')
    if (item && item.payload.kind === 'view') {
      w.openView({ ...item, payload: item.payload })
      linkWarning.value = ''
    } else
      linkWarning.value = tr(
        'This view is unavailable for this equipment or account.',
        'Bu görünüm, bu ekipman veya hesap için kullanılamıyor.',
      )
  },
  { immediate: true },
)
async function shareLink() {
  if (!w.opened) return
  const url = new URL('/trend', window.location.origin)
  url.search = new URLSearchParams({
    site: props.site,
    equipment: props.asset.id,
    trendView: w.opened.id,
  }).toString()
  link.value = url.toString()
  actions.value = false
  try {
    await navigator.clipboard.writeText(link.value)
    w.notice = tr('View link copied.', 'Görünüm bağlantısı kopyalandı.')
  } catch {
    /* The selectable URL is also shown in the workspace. */
  }
}
const missingItems = computed(() => {
  if (!w.libraryReady || w.loading || !w.opened) return 0
  const ids = new Set(w.items.map((i) => i.id)),
    tags = new Set(w.allTraces.map((i) => i.id))
  return (
    w.view.tags.filter((t) => !tags.has(t.id)).length +
    [...w.view.filters, ...w.view.fingerprints].filter((id) => !ids.has(id)).length
  )
})
const groups = computed(() => [
  [
    { id: 'tags', title: tr('Tags', 'Tagler'), icon: Tag },
    { id: 'builder', title: tr('Tag Builder', 'Tag Oluşturucu'), icon: WandSparkles },
    { id: 'layers', title: tr('Layers', 'Katmanlar'), icon: Layers },
    { id: 'context', title: tr('Context items', 'Bağlam öğeleri'), icon: MessageSquare },
    { id: 'views', title: tr('Views', 'Görünümler'), icon: Bookmark },
  ],
  [
    { id: 'search', title: tr('Search', 'Arama'), icon: Search },
    { id: 'filters', title: tr('Filters', 'Filtreler'), icon: Filter },
    { id: 'fingerprints', title: tr('Fingerprints', 'Parmak izleri'), icon: Fingerprint },
  ],
  [{ id: 'diagnose', title: tr('Diagnose', 'Tanı'), icon: Lightbulb }],
  [{ id: 'predict', title: tr('Predictive mode', 'Tahmin modu'), icon: Waypoints }],
])
const current = computed(() => groups.value.flat().find((item) => item.id === w.tool))
const table = ref<'' | 'stats' | 'compare'>(''),
  actions = ref(false),
  widePanel = ref(false),
  panelVersion = ref(0),
  actionEl = ref<HTMLElement>(),
  chart = ref<InstanceType<typeof Chart>>(),
  organizer = ref<InstanceType<typeof Organize>>()
watch(
  () => w.view,
  () => {
    panelVersion.value++
  },
)
const stats = computed(() => w.visible.map((trace) => ({ trace, ...statistics(trace, w.focus) })))
const comparisons = computed(() =>
  table.value === 'compare'
    ? w.view.layers.flatMap((layer) =>
        w.visible.map((trace) => {
          const matched = w.history(layer).find((t) => t.id === trace.id),
            ref = matched ? statistics(matched, layer) : undefined
          const base = statistics(trace, w.focus)
          return {
            layer,
            trace,
            mean: ref?.mean,
            count: ref?.count ?? 0,
            delta: ref?.mean != null && base.mean != null ? base.mean - ref.mean : null,
          }
        }),
      )
    : [],
)
function outside(e: PointerEvent) {
  if (actions.value && !actionEl.value?.contains(e.target as Node)) actions.value = false
}
onMounted(() => document.addEventListener('pointerdown', outside))
onBeforeUnmount(() => document.removeEventListener('pointerdown', outside))
function choose(key: Tool) {
  w.selectTool(key)
  actions.value = false
}
function browseTags() {
  choose('tags')
  w.browse = true
}
function newWorkspace() {
  w.openView()
  browseTags()
}
function refreshWorkspace() {
  w.refresh()
  actions.value = false
}
function discardChanges() {
  if (w.opened) w.openView(w.opened)
  actions.value = false
}
async function saveDialog() {
  choose('views')
  await nextTick()
  organizer.value?.startView()
}
async function fromChart(target: 'context' | 'filters') {
  choose(target)
  await nextTick()
  organizer.value?.begin()
}
function records() {
  actions.value = false
  document.getElementById('trend-records')?.scrollIntoView({ behavior: 'smooth' })
}
function exportCsv() {
  const cell = (v: unknown) => {
    let text = String(v ?? '')
    if (typeof v === 'string' && /^[=+@\-\t\r]/.test(text)) text = "'" + text
    return '"' + text.replaceAll('"', '""') + '"'
  }
  const data: unknown[][] = [['site', 'equipment', 'tag', 'source', 'timestamp_utc', 'value', 'unit']]
  for (const s of w.visible)
    for (const p of inPeriod(s, w.focus))
      data.push([props.site, props.asset.id, s.name, s.source, iso(p.t), p.v, s.unit])
  const url = URL.createObjectURL(
    new Blob([data.map((r) => r.map(cell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' }),
  )
  const a = document.createElement('a')
  a.href = url
  a.download = 'yont-io-trend.csv'
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  actions.value = false
}
async function exportWorkbook() {
  actions.value = false
  try {
    const { default: Excel } = await import('exceljs'),
      book = new Excel.Workbook()
    const samples = book.addWorksheet(tr('Chart data', 'Grafik verisi'))
    samples.addRow(['site', 'equipment', 'tag', 'source', 'timestamp_utc', 'value', 'unit'])
    for (const s of w.visible)
      for (const p of inPeriod(s, w.focus))
        samples.addRow([props.site, props.asset.id, s.name, s.source, iso(p.t), p.v, s.unit])
    const summary = book.addWorksheet(tr('Statistics', 'İstatistikler'))
    summary.addRow(['tag', 'source', 'unit', 'valid', 'total', 'min', 'mean', 'max', 'sd'])
    for (const s of stats.value)
      summary.addRow([s.trace.name, s.trace.source, s.trace.unit, s.count, s.total, s.min, s.mean, s.max, s.sd])
    const layers = book.addWorksheet(tr('Compare layers', 'Katman karşılaştırması'))
    layers.addRow([
      'layer',
      'start_utc',
      'end_utc',
      'tag',
      'source',
      'unit',
      'valid',
      'mean',
      'difference_from_base',
    ])
    for (const l of w.view.layers)
      for (const s of stats.value) {
        const trace = w.history(l).find((t) => t.id === s.trace.id),
          stat = trace ? statistics(trace, l) : null
        layers.addRow([
          l.name,
          iso(l.start),
          iso(l.end),
          s.trace.name,
          s.trace.source,
          s.trace.unit,
          stat?.count ?? 0,
          stat?.mean ?? null,
          s.mean != null && stat?.mean != null ? s.mean - stat.mean : null,
        ])
      }
    for (const sheet of book.worksheets) {
      sheet.views = [{ state: 'frozen', ySplit: 1 }]
      sheet.getRow(1).font = { bold: true }
      sheet.columns.forEach((c) => {
        c.width = 22
      })
    }
    const buffer = await book.xlsx.writeBuffer(),
      url = URL.createObjectURL(
        new Blob([buffer], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }),
      )
    const a = document.createElement('a')
    a.href = url
    a.download = 'yont-io-trend.xlsx'
    a.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch {
    w.failure = tr('The workbook could not be exported.', 'Çalışma kitabı dışa aktarılamadı.')
  }
}
async function exportPng() {
  actions.value = false
  try {
    await chart.value?.exportPng()
  } catch {
    w.failure = tr('The chart could not be exported.', 'Grafik dışa aktarılamadı.')
  }
}
const failures = computed(() =>
  [w.error, w.layerError, w.libraryError, w.eventsError, w.failure].filter((s, i, a) => s && a.indexOf(s) === i),
)
</script>
<template>
  <section
    class="trend-workbench"
    :aria-label="tr('Trend workspace', 'Trend çalışma alanı')"
    @keydown.esc="actions = false"
  >
    <header class="tw-top">
      <button type="button" class="tw-top-search" @click="browseTags">
        <Search />{{ tr('Search tags & attributes', 'Tag ve öznitelik ara') }}
      </button>
      <div class="tw-scope">
        <slot name="scope"
          ><span>{{ plant }} <b>/</b> {{ assetName(asset) }}</span></slot
        ><small>UTC</small>
      </div>
    </header>
    <div class="tw-layout" :class="{ 'tw-collapsed': !w.tool, 'tw-wide': widePanel }">
      <nav class="tw-rail" :aria-label="tr('Trend tools', 'Trend araçları')">
        <div v-for="(group, i) in groups" :key="i" class="tw-navgroup">
          <button type="button"
            v-for="item in group"
            :key="item.id"
            :aria-label="item.title"
            :aria-pressed="w.tool === item.id"
            :data-tool="item.id"
            @click="w.tool === item.id ? (w.tool = null) : choose(item.id as Tool)"
          >
            <component :is="item.icon" /><span class="tw-navtip" aria-hidden="true">{{ item.title }}</span>
          </button>
        </div>
      </nav>
      <aside v-show="w.tool" class="tw-panel" :aria-label="current?.title">
        <header class="tw-pane-head">
          <component :is="current?.icon" :size="16" />
          <h2>{{ w.tool === 'tags' ? tr('Tags & attributes', 'Tagler ve öznitelikler') : current?.title }}</h2>
          <button type="button"
            class="tw-icon tw-resize"
            :aria-label="tr('Expand panel width', 'Paneli genişlet')"
            :title="tr('Expand panel width', 'Paneli genişlet')"
            :aria-pressed="widePanel"
            @click="widePanel = !widePanel"
          >
            <ArrowLeftRight />
          </button>
          <button type="button" class="tw-icon" :aria-label="tr('Collapse panel', 'Paneli kapat')" @click="w.tool = null">
            <PanelLeftClose />
          </button>
        </header>
        <div class="tw-panel-body">
          <KeepAlive :key="panelVersion">
            <Tags v-if="w.tool === 'tags'" :signals="signals" />
            <Builder v-else-if="w.tool === 'builder'" />
            <SearchPanel v-else-if="w.tool === 'search'" />
            <Insight v-else-if="w.tool === 'diagnose' || w.tool === 'predict'" :key="w.tool" />
            <Organize v-else-if="w.tool" :key="w.tool" ref="organizer" />
          </KeepAlive>
        </div>
      </aside>
      <div class="tw-canvas">
        <div class="tw-viewbar">
          <div class="tw-table-actions">
            <button type="button" :aria-pressed="table === 'stats'" @click="table = table === 'stats' ? '' : 'stats'">
              <ArrowLeftRight />{{ tr('Statistics', 'İstatistikler') }}</button
            ><button type="button" :aria-pressed="table === 'compare'" @click="table = table === 'compare' ? '' : 'compare'">
              <Layers />{{ tr('Compare layers', 'Katmanları karşılaştır') }}
            </button>
          </div>
          <button type="button" class="tw-view-name" @click="choose('views')">
            {{ w.opened?.name || tr('New view', 'Yeni görünüm') }}{{ w.dirty ? ' *' : '' }}<ChevronDown />
          </button>
          <div class="tw-view-actions">
            <button type="button" :aria-pressed="w.view.live" @click="w.toggleLive"><Radio />{{ tr('Live', 'Canlı') }}</button>
            <div ref="actionEl" class="tw-actions">
              <button type="button" :aria-expanded="actions" @click="actions = !actions">
                {{ tr('Actions', 'İşlemler') }}<ChevronDown />
              </button>
              <div v-if="actions" class="tw-dropdown">
                <button type="button" v-if="w.opened" :disabled="!w.dirty" @click="discardChanges">
                  <RefreshCw />{{ tr('Discard changes', 'Değişiklikleri geri al') }}
                </button>
                <button type="button" @click="saveDialog"><Save />{{ tr('Save view', 'Görünümü kaydet') }}</button
                ><button type="button" @click="choose('views')"><FolderOpen />{{ tr('Open view', 'Görünüm aç') }}</button
                ><button type="button" @click="newWorkspace"><Plus />{{ tr('New view', 'Yeni görünüm') }}</button
                ><button type="button" :disabled="!w.visible.length" @click="exportCsv">
                  <Download />{{ tr('Chart data (CSV)', 'Grafik verisi (CSV)') }}</button
                ><button type="button" :disabled="!w.visible.length" @click="exportPng">
                  <FileBarChart />{{ tr('Chart image (PNG)', 'Grafik görseli (PNG)') }}</button
                ><button type="button" :disabled="!w.visible.length || w.loadingLayers" @click="exportWorkbook">
                  <Table2 />{{ tr('Excel workbook', 'Excel çalışma kitabı') }}</button
                ><button type="button" :disabled="!w.opened" @click="shareLink">
                  <Link2 />{{ tr('Get view link', 'Görünüm bağlantısı al') }}</button
                ><button type="button" @click="records"><Table2 />{{ tr('Source records', 'Kaynak kayıtları') }}</button
                ><button type="button" @click="refreshWorkspace"><RefreshCw />{{ tr('Refresh', 'Yenile') }}</button>
              </div>
            </div>
          </div>
        </div>
        <div v-if="table" class="tw-stats">
          <table v-if="table === 'stats'" :aria-label="tr('Focus statistics', 'Odak istatistikleri')">
            <thead>
              <tr>
                <th>Tag</th>
                <th>{{ tr('Source', 'Kaynak') }}</th>
                <th>n</th>
                <th>Min</th>
                <th>{{ tr('Mean', 'Ort.') }}</th>
                <th>Max</th>
                <th>σ</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in stats" :key="s.trace.id">
                <td>{{ s.trace.name }} · {{ s.trace.unit }}</td>
                <td>{{ sourceLabel(s.trace.source) }}</td>
                <td>{{ s.count }} / {{ s.total }}</td>
                <td>{{ number(s.min, 3) }}</td>
                <td>{{ number(s.mean, 3) }}</td>
                <td>{{ number(s.max, 3) }}</td>
                <td>{{ number(s.sd, 3) }}</td>
              </tr>
            </tbody>
          </table>
          <table v-else-if="comparisons.length" :aria-label="tr('Layer comparison', 'Katman karşılaştırması')">
            <thead>
              <tr>
                <th>{{ tr('Layer', 'Katman') }}</th>
                <th>Tag</th>
                <th>n</th>
                <th>{{ tr('Mean', 'Ort.') }}</th>
                <th>Δ</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in comparisons" :key="s.layer.id + s.trace.id">
                <td>{{ s.layer.name }}</td>
                <td>{{ s.trace.name }} · {{ s.trace.source }}</td>
                <td>{{ s.count }}</td>
                <td>{{ number(s.mean, 3) }}</td>
                <td>{{ number(s.delta, 3) }}</td>
              </tr>
            </tbody>
          </table>
          <button type="button" v-else class="tw-link" @click="choose('layers')">
            <Plus />{{ tr('Add a comparison layer', 'Karşılaştırma katmanı ekle') }}
          </button>
        </div>
        <Chart ref="chart" @annotate="fromChart('context')" @filter="fromChart('filters')" />
        <div class="tw-status">
          <span class="tw-status-tag"
            ><Activity />{{ w.visible.length }}
            {{ tr(w.visible.length === 1 ? 'visible tag' : 'visible tags', 'görünür tag') }}</span
          ><span>{{ w.view.layers.length + 1 }} {{ tr(w.view.layers.length ? 'layers' : 'layer', 'katman') }}</span
          ><span v-if="w.filters.length"><Filter />{{ w.filters.length }}</span
          ><span v-if="w.view.markers.length"
            ><button type="button" class="tw-link" @click="w.view.markers = []">
              {{ tr('Clear cursors', 'İmleçleri temizle') }} ({{ w.view.markers.length }})
            </button></span
          ><span v-if="w.loading || w.loadingLayers" role="status">{{ tr('Loading…', 'Yükleniyor…') }}</span
          ><button type="button" class="tw-records-link" @click="records">
            <Table2 />{{ tr('Source records', 'Kaynak kayıtları') }}
          </button>
        </div>
        <p v-if="w.truncated.length" class="tw-warning" role="status">
          {{
            tr('Record limit reached per signal', 'Sinyal başına kayıt sınırına ulaşıldı') +
            ' (' +
            w.truncated.map((n) => number(n, 0)).join(' / ') +
            '). ' +
            tr(
              'Analysis uses the latest returned samples. Narrow the period for full coverage.',
              'Analiz dönen en yeni örnekleri kullanır. Tam kapsama için dönemi daraltın.',
            )
          }}
        </p>
      </div>
    </div>
    <div v-if="link" class="tw-share">
      <label
        >{{ tr('Saved view link', 'Kayıtlı görünüm bağlantısı')
        }}<input :value="link" readonly @focus="($event.target as HTMLInputElement).select()" /></label
      ><button type="button" class="tw-icon" :aria-label="tr('Close link', 'Bağlantıyı kapat')" @click="link = ''"><X /></button>
    </div>
    <p v-if="missingItems" class="tw-warning" role="status">
      {{ missingItems }} ·
      {{
        tr(
          'Some saved tags or analysis items are unavailable in this scope.',
          'Bu kapsamda bazı kayıtlı taglere veya analiz öğelerine erişilemiyor.',
        )
      }}
    </p>
    <p v-if="linkWarning" class="tw-warning" role="status">{{ linkWarning }}</p>
    <p v-if="w.notice" class="tw-feedback" role="status">
      <Check />{{ w.notice
      }}<button type="button" class="tw-icon" :aria-label="tr('Dismiss', 'Kapat')" @click="w.notice = ''"><X /></button>
    </p>
    <p v-for="err in failures" :key="err" class="tw-alert" role="alert">
      {{ t(err) }} <button type="button" class="tw-link" @click="w.refresh()">{{ tr('Retry', 'Yeniden dene') }}</button>
    </p>
  </section>
</template>
