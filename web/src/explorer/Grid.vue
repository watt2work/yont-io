<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ChevronLeft,
  ChevronRight,
  Columns3,
  Download,
  Filter,
  GitCompareArrows,
  Info,
  Search,
  X,
} from 'lucide-vue-next'
import { t } from '../i18n'
import { identity } from '../api'
import { locale } from '../preferences'
import { columns, defaultVisible, display, label, type Row, type TableKind } from './model'
import { saveRows } from './workbook'
import Compare from './Compare.vue'
import Modal from './Modal.vue'

const props = defineProps<{ kind: TableKind; title: string; rows: Row[]; selected: string[] }>()
const emit = defineEmits<{ select: [keys: string[]]; count: [rows: number]; related: [row: Row] }>()
const search = ref(''),
  filters = ref<Record<string, string>>({}),
  showFilters = ref(false),
  showColumns = ref(false)
const page = ref(1),
  size = ref(15),
  detailKey = ref(''),
  compare = ref(false),
  drag = ref(''),
  error = ref('')
const storageKey = 'yont-io.explorer.columns.' + identity.value?.subject + '.' + props.kind
const allFields = columns[props.kind]
function stored(): string[] {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) || 'null')
    if (Array.isArray(saved)) {
      const valid = [...new Set<string>(saved.filter((k) => allFields.includes(k)))]
      if (valid.length) return valid
    }
  } catch {
    /* Storage may be unavailable. */
  }
  return [...defaultVisible[props.kind]]
}
const visible = ref(stored())
watch(visible, (cols) => {
  try {
    localStorage.setItem(storageKey, JSON.stringify(cols))
  } catch {
    /* Session-only preferences. */
  }
})
const sortable = ref(''),
  ascending = ref(true)
const filtered = computed(() => {
  const norm = (v: string) => v.trim().toLocaleLowerCase(locale.value)
  const term = norm(search.value),
    tests = Object.entries(filters.value).filter(([, v]) => v.trim())
  const found = props.rows.filter(
    (row) =>
      (!term || allFields.some((k) => norm(display(k, row[k])).includes(term))) &&
      tests.every(([k, v]) => norm(display(k, row[k])).includes(norm(v))),
  )
  if (!sortable.value) return found
  const k = sortable.value
  return found.sort(
    (a, b) =>
      (ascending.value ? 1 : -1) *
      (typeof a[k] === 'number' && typeof b[k] === 'number'
        ? (a[k] as number) - (b[k] as number)
        : display(k, a[k]).localeCompare(display(k, b[k]), locale.value, { numeric: true })),
  )
})
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / size.value)))
const offset = computed(() => (page.value - 1) * size.value)
const paged = computed(() => filtered.value.slice(offset.value, offset.value + size.value))
const picked = computed(() =>
  props.selected.map((k) => props.rows.find((r) => r.key === k)).filter((r): r is Row => !!r),
)
const detail = computed(() => props.rows.find((r) => r.key === detailKey.value))
const allChecked = computed(
  () => !!paged.value.length && paged.value.every((r) => props.selected.includes(r.key)),
)
const mixed = computed(() => !allChecked.value && paged.value.some((r) => props.selected.includes(r.key)))
watch(pages, (n) => {
  page.value = Math.min(page.value, n)
})
watch(
  [search, filters, size],
  () => {
    page.value = 1
  },
  { deep: true },
)
watch(
  () => filtered.value.length,
  (n) => emit('count', n),
  { immediate: true },
)
function setColumn(k: string) {
  if (visible.value.includes(k)) {
    if (visible.value.length > 1) {
      visible.value = visible.value.filter((v) => v !== k)
      delete filters.value[k]
    }
  } else visible.value = [...visible.value, k]
}
function move(from: string, to: string) {
  if (!from || from === to || !visible.value.includes(from) || !visible.value.includes(to)) return
  const next = visible.value.filter((k) => k !== from)
  next.splice(visible.value.indexOf(to), 0, from)
  visible.value = next
}
function toggle(key: string) {
  emit(
    'select',
    props.selected.includes(key) ? props.selected.filter((k) => k !== key) : [...props.selected, key],
  )
}
function togglePage() {
  const keys = paged.value.map((r) => r.key)
  emit(
    'select',
    allChecked.value
      ? props.selected.filter((k) => !keys.includes(k))
      : [...new Set([...props.selected, ...keys])],
  )
}
function sort(k: string) {
  ascending.value = sortable.value === k ? !ascending.value : true
  sortable.value = k
}
const details = computed(() =>
  detail.value
    ? [...new Set([...allFields, ...Object.keys(detail.value)])].filter(
        (k) => !['key', 'alarm_ids'].includes(k),
      )
    : [],
)
async function download() {
  try {
    await saveRows(
      props.kind,
      filtered.value,
      visible.value,
      ['tags', 'alarms'].includes(props.kind) ? (props.kind as 'tags' | 'alarms') : undefined,
    )
  } catch {
    error.value = t('Excel dosyası oluşturulamadı.')
  }
}
</script>
<template>
  <section class="exp-panel">
    <div class="exp-panel-heading">
      <div>
        <h2>{{ title }}</h2>
        <span class="exp-count">{{ filtered.length }}</span>
      </div>
      <slot name="heading" />
    </div>
    <div class="exp-toolbar">
      <label class="exp-search"
        ><Search :size="16" /><input
          v-model="search"
          type="search"
          :placeholder="t('Genel arama')"
          :aria-label="t('Genel arama')"
      /></label>
      <button type="button" :aria-pressed="showFilters" @click="showFilters = !showFilters">
        <Filter :size="15" />{{ t('Kolon filtreleri') }}<b v-if="Object.values(filters).some(Boolean)">•</b>
      </button>
      <button type="button" @click="showColumns = true"><Columns3 :size="15" />{{ t('Kolonlar') }}</button>
      <button type="button" @click="download"><Download :size="15" />{{ t('Excel’e aktar') }}</button><slot name="tools" />
    </div>
    <div v-if="picked.length" class="exp-selection">
      <strong>{{ t('{n} satır seçildi', { n: picked.length }) }}</strong>
      <slot name="selection" :picked="picked" />
      <button type="button" v-if="picked.length > 1" @click="compare = true">
        <GitCompareArrows :size="15" />{{ t('Karşılaştır') }}
      </button>
      <button type="button" class="icon-button" :aria-label="t('Seçimi temizle')" @click="emit('select', [])">
        <X :size="15" />
      </button>
    </div>
    <p v-if="error" role="alert" class="notice error">{{ error }}</p>
    <div class="table-wrap" tabindex="0" :aria-label="title">
      <table class="exp-grid" :aria-label="title">
        <thead>
          <tr>
            <th>
              <input
                type="checkbox"
                :aria-label="t('Sayfadaki satırları seç')"
                :checked="allChecked"
                :indeterminate="mixed"
                @change="togglePage"
              />
            </th>
            <th>#</th>
            <th><Info :size="14" :aria-label="t('Ayrıntılar')" /></th>
            <th
              v-for="k in visible"
              :key="k"
              draggable="true"
              @dragstart="drag = k"
              @dragover.prevent
              @drop.prevent="move(drag, k)"
              :aria-sort="sortable === k ? (ascending ? 'ascending' : 'descending') : undefined"
            >
              <button type="button" @click="sort(k)">
                {{ label(k) }} {{ sortable === k ? (ascending ? '↑' : '↓') : '' }}
              </button>
            </th>
          </tr>
          <tr v-if="showFilters" class="exp-filter-row">
            <td colspan="3">
              <button type="button" @click="filters = {}">{{ t('Temizle') }}</button>
            </td>
            <td v-for="k in visible" :key="k">
              <input
                v-model="filters[k]"
                type="search"
                :aria-label="t('{field} filtresi', { field: label(k) })"
                :placeholder="t('Filtrele')"
              />
            </td>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="(r, i) in paged"
            :key="r.key"
            :class="{ picked: selected.includes(r.key) }"
            @click="!($event.target as Element).closest('button,input,a,select') && toggle(r.key)"
          >
            <td>
              <input
                type="checkbox"
                :aria-label="t('{name} satırını seç', { name: r.name })"
                :checked="selected.includes(r.key)"
                @change="toggle(r.key)"
              />
            </td>
            <td class="exp-index">{{ offset + i + 1 }}</td>
            <td>
              <button type="button"
                class="exp-icon"
                :aria-label="t('{name} ayrıntıları', { name: r.name })"
                @click="detailKey = r.key"
              >
                <Info :size="16" />
              </button>
            </td>
            <td v-for="k in visible" :key="k" :class="{ 'exp-primary-cell': k === 'name' }">
              <button type="button"
                v-if="kind === 'mapping' && k === 'alarm_count'"
                class="exp-link"
                @click="emit('related', r)"
              >
                {{ r.alarm_count }} ↗
              </button>
              <span v-else-if="k === 'health'" class="exp-health" :data-state="r.health">{{
                display(k, r[k])
              }}</span>
              <span v-else
                >{{ k === 'detail' ? t('Ayrıntılar') : display(k, r[k])
                }}<template
                  v-if="
                    k === 'current_value' &&
                    r.current_value != null &&
                    r.sample_unit &&
                    r.sample_unit !== r.eng_units
                  "
                >
                  {{ r.sample_unit }}</template
                ></span
              >
            </td>
          </tr>
          <tr v-if="!paged.length">
            <td :colspan="visible.length + 3" class="empty">{{ t('Eşleşen kayıt yok.') }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <footer class="exp-pages">
      <span
        >{{
          t('{start}–{end} / {total} satır', {
            start: filtered.length ? offset + 1 : 0,
            end: offset + paged.length,
            total: filtered.length,
          })
        }}
        <small v-if="filtered.length !== rows.length">
          · {{ t('Toplam {n}', { n: rows.length }) }}</small
        ></span
      >
      <label
        >{{ t('Sayfa boyutu') }}
        <select v-model.number="size">
          <option v-for="n in [10, 15, 25, 50, 100, 200]" :key="n" :value="n">{{ n }}</option>
        </select></label
      >
      <button type="button" class="exp-icon" :disabled="page === 1" :aria-label="t('Önceki sayfa')" @click="page--">
        <ChevronLeft :size="16" />
      </button>
      <span>{{ page }} / {{ pages }}</span
      ><button type="button" class="exp-icon" :disabled="page === pages" :aria-label="t('Sonraki sayfa')" @click="page++">
        <ChevronRight :size="16" />
      </button>
    </footer>
    <Modal v-if="showColumns" :title="t('Kolonları kişiselleştir')" @close="showColumns = false">
      <div class="exp-column-list">
        <label v-for="k in [...visible, ...allFields.filter((f) => !visible.includes(f))]" :key="k">
          <input
            type="checkbox"
            :aria-label="label(k)"
            :checked="visible.includes(k)"
            :disabled="visible.length === 1 && visible[0] === k"
            @change="setColumn(k)"
          />{{ label(k) }}
          <button type="button"
            v-if="visible.indexOf(k) > 0"
            class="exp-icon"
            :aria-label="t('Sola taşı') + ' · ' + label(k)"
            @click.prevent="move(k, visible[visible.indexOf(k) - 1])"
          >
            ←
          </button>
        </label>
      </div>
      <footer>
        <button type="button" @click="visible = [...defaultVisible[kind]]">{{ t('Varsayılana dön') }}</button
        ><button type="button" class="primary" @click="showColumns = false">{{ t('Tamam') }}</button>
      </footer>
    </Modal>
    <Modal v-if="detail" :title="detail.name" @close="detailKey = ''"
      ><dl class="exp-details">
        <template v-for="k in details" :key="k"
          ><dt>{{ label(k) }}</dt>
          <dd>{{ display(k, detail[k], true) }}</dd></template
        >
      </dl></Modal
    >
    <Compare
      v-if="compare && picked.length > 1"
      :rows="picked"
      :fields="allFields"
      @close="compare = false"
    />
  </section>
</template>
