<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowLeft, Bookmark, Eye, EyeOff, Flag, Layers, Plus, Save, Search, Trash2 } from 'lucide-vue-next'
import {
  clone,
  duration,
  itemsOf,
  span,
  type Filter,
  type Fingerprint as Print,
  type Item,
  type Layer,
  type Note,
  type Period,
  type View,
} from './model'
import { timeLabel, tr } from './format'
import { useWorkspace } from './workspace'
import LibraryList from './LibraryList.vue'
import PeriodFields from './PeriodFields.vue'
import TagSelect from './TagSelect.vue'
const w = useWorkspace(),
  form = ref(false),
  name = ref(''),
  shared = ref(false),
  period = ref<Period>({ ...w.selectionPeriod }),
  error = ref('')
const prior = ref<Item>(),
  note = ref(''),
  category = ref<Note['category']>('observation'),
  tag = ref(''),
  find = ref('')
const action = ref<Filter['action']>('exclude'),
  source = ref('period'),
  searchId = ref(''),
  tolerance = ref(2)
const targets = ref<string[]>([]),
  periods = ref<Period[]>([]),
  editingLayer = ref<Layer>()
const views = computed(() => itemsOf(w.items, 'view')),
  filters = computed(() => itemsOf(w.items, 'filter')),
  prints = computed(() => itemsOf(w.items, 'fingerprint'))
const notes = computed(() =>
  w.focusEvents.filter((e) =>
    [e.title, e.detail, e.category].some((s) => s.toLocaleLowerCase().includes(find.value.toLocaleLowerCase())),
  ),
)
const searches = computed(() => itemsOf(w.items, 'search'))
function begin(item?: Item) {
  prior.value = item
  editingLayer.value = undefined
  name.value = item?.name || ''
  shared.value = item?.shared || false
  error.value = ''
  form.value = true
  const p = w.selectionPeriod
  period.value = { ...p }
  periods.value = [{ ...p }, ...w.view.layers.filter((l) => l.visible).map(({ start, end }) => ({ start, end }))]
  if (w.tool === 'layers' && !w.selection) {
    const size = span(w.focus)
    period.value = { start: w.focus.start - size, end: w.focus.start }
  }
  targets.value = w.visible.map((t) => t.id)
  note.value = ''
  category.value = 'observation'
  tag.value = ''
  tolerance.value = 2
  action.value = 'exclude'
  source.value = 'period'
  searchId.value = searches.value[0]?.id || ''
  if (item?.payload.kind === 'context') {
    const n = item.payload
    period.value = { start: n.start, end: n.end }
    note.value = n.note
    category.value = n.category
    tag.value = n.tag
  }
  if (item?.payload.kind === 'filter') {
    const f = item.payload
    action.value = f.action
    source.value = f.period ? 'period' : 'search'
    if (f.period) period.value = { ...f.period }
    searchId.value = searches.value.find((s) => JSON.stringify(s.payload) === JSON.stringify(f.search))?.id || ''
  }
  if (item?.payload.kind === 'fingerprint') {
    targets.value = [...item.payload.tags]
    tolerance.value = item.payload.tolerance
    periods.value = clone(item.payload.periods)
  }
}
function startView() {
  begin()
  name.value = w.opened?.name || ''
  shared.value = w.opened?.shared || false
}
function editLayer(layer: Layer) {
  begin()
  editingLayer.value = layer
  name.value = layer.name
  period.value = { start: layer.start, end: layer.end }
}
function toggle(ids: string[], id: string) {
  return ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id]
}
function togglePeriod(p: Period) {
  const present = periods.value.some((r) => r.start === p.start && r.end === p.end)
  periods.value = present
    ? periods.value.filter((r) => r.start !== p.start || r.end !== p.end)
    : [...periods.value, p]
}
const candidates = computed(() => [
  ...new Map(
    [
      { ...w.selectionPeriod },
      ...w.view.layers,
      ...(prior.value?.payload.kind === 'fingerprint' ? prior.value.payload.periods : []),
    ].map((p) => [p.start + '/' + p.end, { start: p.start, end: p.end }]),
  ).values(),
])
async function save(overwrite = false) {
  error.value = ''
  if (w.tool === 'views') {
    if (await w.saveView(name.value, shared.value, overwrite)) form.value = false
    return
  }
  if (
    (w.tool === 'layers' || w.tool === 'context' || (w.tool === 'filters' && source.value === 'period')) &&
    (!Number.isFinite(period.value.start + period.value.end) ||
      period.value.end < period.value.start ||
      (w.tool === 'layers' && span(period.value) <= 0))
  ) {
    error.value = tr('Enter a valid UTC period.', 'Geçerli bir UTC dönemi girin.')
    return
  }
  if (w.tool === 'layers') {
    if (editingLayer.value) Object.assign(editingLayer.value, period.value, { name: name.value.trim() })
    else if (!w.addLayer(period.value, name.value)) {
      error.value = tr('A view supports ten comparison layers.', 'Bir görünüm on karşılaştırma katmanı destekler.')
      return
    }
    form.value = false
    return
  }
  let payload: Note | Print | Filter
  if (w.tool === 'context')
    payload = { kind: 'context', ...period.value, category: category.value, tag: tag.value, note: note.value }
  else if (w.tool === 'filters') {
    const query = searches.value.find((s) => s.id === searchId.value)?.payload
    if (source.value === 'search' && !query) {
      error.value = tr('Select a saved search.', 'Kayıtlı bir arama seçin.')
      return
    }
    payload = {
      kind: 'filter',
      action: action.value,
      period: source.value === 'period' ? period.value : null,
      search: source.value === 'search' ? query! : null,
    }
  } else {
    if (!targets.value.length || !periods.value.length || periods.value.some((p) => span(p) <= 0)) {
      error.value = tr('Select tags and reference periods.', 'Tagleri ve referans dönemlerini seçin.')
      return
    }
    payload = { kind: 'fingerprint', tags: targets.value, periods: periods.value, tolerance: tolerance.value }
  }
  const saved = await w.save(
    name.value,
    payload,
    shared.value,
    prior.value?.owner === w.owner ? prior.value : undefined,
  )
  if (!saved) return
  if (payload.kind === 'filter' && !w.view.filters.includes(saved.id)) w.view.filters.push(saved.id)
  if (payload.kind === 'fingerprint' && !w.view.fingerprints.includes(saved.id)) w.view.fingerprints.push(saved.id)
  form.value = false
}
function baseLayer(l: Layer) {
  const previous = { ...w.focus }
  w.view.layers = w.view.layers.filter((layer) => layer.id !== l.id)
  w.reveal(l)
  w.addLayer(previous, tr('Previous base layer', 'Önceki temel katman'))
}
function annotate() {
  begin()
  period.value = { ...w.selectionPeriod }
}
defineExpose({ startView, annotate, begin })
</script>
<template>
  <form v-if="form" class="tw-form" @submit.prevent="save(false)">
    <button type="button" class="tw-back" @click="form = false"><ArrowLeft />{{ tr('Back', 'Geri') }}</button>
    <label>{{ tr('Name', 'Ad') }}<input v-model.trim="name" required maxlength="120" /></label>
    <template v-if="w.tool === 'context'"
      ><label
        >{{ tr('Type', 'Tür')
        }}<select v-model="category">
          <option value="observation">{{ tr('Observation', 'Gözlem') }}</option>
          <option value="maintenance">{{ tr('Maintenance', 'Bakım') }}</option>
          <option value="operation">{{ tr('Operation', 'İşletme') }}</option>
        </select></label
      ><TagSelect v-model="tag" :label="tr('Linked tag', 'Bağlı tag')" optional /><label
        >{{ tr('Description', 'Açıklama') }}<textarea v-model="note" rows="3" maxlength="2000" /></label
    ></template>
    <template v-if="w.tool === 'filters'"
      ><label
        >{{ tr('Periods to use', 'Kullanılacak dönemler')
        }}<select v-model="source">
          <option value="period">{{ tr('Manual period', 'Elle seçilen dönem') }}</option>
          <option value="search">{{ tr('Saved search results', 'Kayıtlı arama sonuçları') }}</option>
        </select></label
      ><label v-if="source === 'search'"
        >{{ tr('Saved search', 'Kayıtlı arama')
        }}<select v-model="searchId" required>
          <option value="">—</option>
          <option v-for="s in searches" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select></label
      ><label
        >{{ tr('Action', 'İşlem')
        }}<select v-model="action">
          <option value="exclude">{{ tr('Exclude matches', 'Eşleşmeleri dışla') }}</option>
          <option value="include">{{ tr('Keep matches only', 'Yalnızca eşleşmeleri kullan') }}</option>
        </select></label
      ></template
    >
    <PeriodFields
      v-if="w.tool === 'layers' || w.tool === 'context' || (w.tool === 'filters' && source === 'period')"
      v-model="period"
    />
    <template v-if="w.tool === 'fingerprints'"
      ><h3>{{ tr('Reference tags', 'Referans tagler') }}</h3>
      <label v-for="s in w.visible" :key="s.id" class="tw-check"
        ><input v-model="targets" type="checkbox" :value="s.id" />{{ s.name }} · {{ s.source }}</label
      >
      <h3>{{ tr('Reference periods', 'Referans dönemler') }}</h3>
      <label v-for="p in candidates" :key="p.start + '/' + p.end" class="tw-check"
        ><input
          type="checkbox"
          :checked="periods.some((r) => r.start === p.start && r.end === p.end)"
          @change="togglePeriod(p)"
        />{{ timeLabel(p.start) }} · {{ duration(span(p)) }}</label
      ><label
        >{{ tr('Envelope tolerance (%)', 'Bant toleransı (%)')
        }}<input v-model.number="tolerance" type="number" min="0" max="100" step="any" required /></label
    ></template>
    <label v-if="w.tool !== 'layers'" class="tw-check"
      ><input v-model="shared" type="checkbox" />{{
        tr('Share within this equipment', 'Bu ekipmanda paylaş')
      }}</label
    >
    <p v-if="error" class="tw-alert" role="alert">{{ error }}</p>
    <button type="submit" class="tw-primary" :disabled="w.busy">
      <Save />{{
        w.tool === 'views' && w.opened
          ? tr('Save as new view', 'Yeni görünüm olarak kaydet')
          : tr('Save', 'Kaydet')
      }}
    </button>
    <button
      v-if="w.tool === 'views' && w.opened?.owner === w.owner"
      type="button"
      :disabled="!name || w.busy"
      @click="save(true)"
    >
      {{ tr('Update original view', 'Asıl görünümü güncelle') }}
    </button>
  </form>
  <template v-else-if="w.tool === 'layers'">
    <div class="tw-section-title">
      <h3>{{ tr('Base layer', 'Temel katman') }}</h3>
      <span class="tw-dot" />
    </div>
    <p class="tw-hint">
      {{ w.hasTimeline ? timeLabel(w.focus.start) + ' UTC' : '—' }}<br />{{ duration(span(w.focus)) }}
    </p>
    <div class="tw-section-title tw-divider">
      <h3>
        {{ tr('Comparison layers', 'Karşılaştırma katmanları') }} <small>{{ w.view.layers.length }}</small>
      </h3>
      <button type="button"
        class="tw-add"
        :disabled="!w.hasTimeline"
        :aria-label="tr('Add layer', 'Katman ekle')"
        @click="begin()"
      >
        <Plus />
      </button>
    </div>
    <p v-if="!w.view.layers.length" class="tw-hint">
      {{
        tr(
          'Overlay another period at the start of the focus chart.',
          'Başka bir dönemi odak grafiğinin başlangıcına hizalayın.',
        )
      }}
    </p>
    <div v-for="l in w.view.layers" :key="l.id" class="tw-record">
      <button type="button" class="tw-item-open" @click="editLayer(l)">
        <Layers /><span
          >{{ l.name }}<small>{{ timeLabel(l.start) }} · {{ duration(span(l)) }}</small></span
        ></button
      ><button type="button"
        class="tw-icon"
        :aria-label="tr('Toggle layer', 'Katmanı göster veya gizle')"
        :aria-pressed="l.visible"
        @click="l.visible = !l.visible"
      >
        <component :is="l.visible ? Eye : EyeOff" /></button
      ><button type="button"
        class="tw-icon"
        :aria-label="tr('Use as base layer', 'Temel katman yap')"
        :title="tr('Use as base layer', 'Temel katman yap')"
        @click="baseLayer(l)"
      >
        <Flag /></button
      ><button type="button"
        class="tw-icon"
        :aria-label="tr('Remove layer', 'Katmanı kaldır')"
        @click="w.view.layers = w.view.layers.filter((i) => i.id !== l.id)"
      >
        <Trash2 />
      </button>
    </div>
  </template>
  <template v-else-if="w.tool === 'context'">
    <div class="tw-section-title">
      <h3>
        {{ tr('Items in focus', 'Odaktaki öğeler') }} <small>{{ notes.length }}</small>
      </h3>
      <button type="button"
        class="tw-add"
        :disabled="!w.hasTimeline"
        :aria-label="tr('Add context item', 'Bağlam öğesi ekle')"
        @click="annotate"
      >
        <Plus />
      </button>
    </div>
    <label class="tw-searchbox"
      ><Search /><input
        v-model="find"
        type="search"
        :placeholder="tr('Filter items', 'Öğeleri filtrele')"
        :aria-label="tr('Filter context items', 'Bağlam öğelerini filtrele')"
    /></label>
    <label class="tw-check"
      ><input v-model="w.view.showEvents" type="checkbox" />{{ tr('Show on chart', 'Grafikte göster') }}</label
    >
    <p v-if="!notes.length" class="tw-hint">
      {{ tr('No events or notes in this focus period.', 'Odak döneminde olay veya not yok.') }}
    </p>
    <div v-for="e in notes" :key="e.id" class="tw-event-row">
      <Flag />
      <div>
        <strong>{{ e.title }}</strong
        ><small>{{ timeLabel(e.start) }} UTC · {{ e.category }}</small>
        <p>{{ e.detail }}</p>
        <button type="button" class="tw-link" @click="w.reveal(e)">{{ tr('Visualize', 'Grafikte aç') }}</button>
      </div>
    </div>
    <LibraryList
      :items="itemsOf(w.items, 'context')"
      :title="tr('Saved annotations', 'Kayıtlı notlar')"
      @open="begin"
    />
  </template>
  <template v-else-if="w.tool === 'views'"
    ><div class="tw-section-title">
      <h3>{{ tr('Current view', 'Geçerli görünüm') }}</h3>
      <Bookmark />
    </div>
    <strong class="tw-view-title">{{ w.opened?.name || tr('New view', 'Yeni görünüm') }}</strong>
    <p class="tw-hint">
      {{ w.view.tags.length }} {{ tr('tags', 'tag') }} · {{ w.view.layers.length }} {{ tr('layers', 'katman') }}
    </p>
    <button type="button" class="tw-primary" @click="startView"><Save />{{ tr('Save view', 'Görünümü kaydet') }}</button>
    <button type="button" v-if="w.opened && w.dirty" class="tw-link" @click="w.openView(w.opened)">
      {{ tr('Discard changes', 'Değişiklikleri geri al') }}
    </button>
    <LibraryList
      :items="views"
      :title="tr('Saved views', 'Kayıtlı görünümler')"
      @open="(i) => w.openView(i as Item<View>)"
    />
  </template>
  <template v-else>
    <div class="tw-section-title">
      <h3>
        {{
          w.tool === 'filters'
            ? tr('Active filters', 'Etkin filtreler')
            : tr('Reference envelopes', 'Referans bantları')
        }}
      </h3>
      <button type="button"
        class="tw-add"
        :disabled="!w.hasTimeline"
        :aria-label="
          w.tool === 'filters'
            ? tr('Create filter', 'Filtre oluştur')
            : tr('Create fingerprint', 'Parmak izi oluştur')
        "
        @click="begin()"
      >
        <Plus />
      </button>
    </div>
    <p class="tw-hint">
      {{
        w.tool === 'filters'
          ? tr(
              'Include or exclude periods from the chart and analysis.',
              'Grafik ve analizde kullanılacak dönemleri seçin.',
            )
          : tr(
              'Build a reference band from the focus period and comparison layers.',
              'Odak dönemi ve karşılaştırma katmanlarından bir referans bandı oluşturun.',
            )
      }}
    </p>
    <label v-if="w.tool === 'filters' && w.filters.length" class="tw-check"
      ><input type="checkbox" v-model="w.view.collapse" :disabled="w.view.prediction.enabled" />{{
        tr('Collapse excluded periods', 'Dışlanan dönemleri daralt')
      }}</label
    >
    <label v-for="i in w.tool === 'filters' ? filters : prints" :key="i.id" class="tw-check tw-check-row"
      ><input
        v-if="w.tool === 'filters'"
        type="checkbox"
        :checked="w.view.filters.includes(i.id)"
        @change="w.view.filters = toggle(w.view.filters, i.id)"
      /><input
        v-else
        type="checkbox"
        :checked="w.view.fingerprints.includes(i.id)"
        @change="w.view.fingerprints = toggle(w.view.fingerprints, i.id)"
      />{{ i.name }}</label
    >
    <LibraryList
      :items="w.tool === 'filters' ? filters : prints"
      :title="
        w.tool === 'filters'
          ? tr('Saved filters', 'Kayıtlı filtreler')
          : tr('Saved fingerprints', 'Kayıtlı parmak izleri')
      "
      @open="begin"
    />
  </template>
</template>
