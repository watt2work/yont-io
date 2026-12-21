<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ArrowDown,
  ArrowUp,
  Check,
  ChevronDown,
  ChevronRight,
  Eye,
  EyeOff,
  Plus,
  Search,
  SlidersHorizontal,
  Tag,
  X,
} from 'lucide-vue-next'
import { number, request } from '../api'
import type { Tag as CatalogTag } from '../dataport/model'
import { useLoad } from '../context'
import { t } from '../i18n'
import { signalLabel, sourceLabel } from '../navigation'
import { inPeriod } from './analysis'
import { tr } from './format'
import { useWorkspace } from './workspace'
const props = defineProps<{ signals: string[] }>(),
  w = useWorkspace()
const query = ref(''),
  details = ref(''),
  err = ref(''),
  min = ref(''),
  max = ref('')
const catalogLimit = ref(50),
  offset = ref(0),
  catalogQuery = ref('')
watch(query, (_, __, clean) => {
  const timer = window.setTimeout(() => {
    offset.value = 0
    catalogQuery.value = query.value.trim()
  }, 170)
  clean(() => clearTimeout(timer))
})
const catalog = useLoad(async (abort) => {
  if (!w.browse) return
  const filters: Record<string, { mode: string; text: string }> = {
    equipment: { mode: 'exact', text: w.scope.equipment_id },
  }
  if (catalogQuery.value) filters.name = { mode: 'contains', text: catalogQuery.value }
  const result = await request<{ tags: CatalogTag[]; more: boolean }>(
    '/dataport/tags',
    'POST',
    { filters, offset: offset.value, limit: catalogLimit.value },
    abort,
    w.scope.site_id,
  )
  return {
    tags: result.tags.filter((s) => s.active && s.equipment_id === w.scope.equipment_id),
    more: result.more,
  }
})
const discovered = computed(() =>
  (catalog.data.value?.tags || []).filter(
    (s) => !w.allTraces.some((t) => t.name === s.name && t.source === s.source),
  ),
)
const available = computed(() =>
  w.allTraces.filter((t) =>
    [t.name, t.unit, sourceLabel(t.source), signalLabel(t.name)]
      .join(' ')
      .toLowerCase()
      .includes(query.value.trim().toLowerCase()),
  ),
)
const other = computed(() =>
  props.signals.filter(
    (s) =>
      !w.allTraces.some((t) => t.name === s) &&
      !discovered.value.some((t) => t.name === s) &&
      [s, signalLabel(s)].join(' ').toLowerCase().includes(query.value.trim().toLowerCase()),
  ),
)
const selected = computed(() =>
  w.view.tags.map((tag) => ({ tag, trace: w.allTraces.find((t) => t.id === tag.id) })),
)
function edit(id: string) {
  details.value = details.value === id ? '' : id
  const tag = w.view.tags.find((t) => t.id === id)
  min.value = String(tag?.min ?? '')
  max.value = String(tag?.max ?? '')
  err.value = ''
}
function reorder(id: string, delta: number) {
  const index = w.view.tags.findIndex((t) => t.id === id),
    next = index + delta
  if (index < 0 || next < 0 || next >= w.view.tags.length) return
  const [tag] = w.view.tags.splice(index, 1)
  w.view.tags.splice(next, 0, tag)
}
function scale() {
  const s = w.view.tags.find((t) => t.id === details.value)
  if (!s) return
  const a = min.value.trim() === '' ? null : Number(min.value),
    b = max.value.trim() === '' ? null : Number(max.value)
  if (
    (a != null && !Number.isFinite(a)) ||
    (b != null && !Number.isFinite(b)) ||
    (a != null && b != null && a >= b)
  ) {
    err.value = tr('Check the scale bounds.', 'Ölçek sınırlarını kontrol edin.')
    return
  }
  s.min = a
  s.max = b
  details.value = ''
}
</script>
<template>
  <template v-if="w.browse">
    <div class="tw-section-title">
      <h3>{{ tr('Tag browser', 'Tag tarayıcısı') }}</h3>
      <button type="button" class="tw-icon" :aria-label="tr('Close browser', 'Tarayıcıyı kapat')" @click="w.browse = false">
        <X />
      </button>
    </div>
    <label class="tw-searchbox"
      ><Search :size="15" /><input
        v-model="query"
        type="search"
        :placeholder="tr('Search tags and sources', 'Tag ve kaynak ara')"
        :aria-label="tr('Search tags and sources', 'Tag ve kaynak ara')"
    /></label>
    <div v-for="s in available" :key="s.id" class="tw-pick">
      <span
        ><strong>{{ s.name }}</strong
        ><small>{{ sourceLabel(s.source) }} · {{ s.unit || '—' }}</small></span
      ><button type="button"
        class="tw-icon"
        :aria-label="tr('Add', 'Ekle') + ' ' + s.name + ' ' + sourceLabel(s.source)"
        :disabled="w.view.tags.some((t) => t.id === s.id)"
        @click="w.activate(s.id)"
      >
        <component :is="w.view.tags.some((t) => t.id === s.id) ? Check : Plus" />
      </button>
    </div>
    <div v-for="s in discovered" :key="s.id" class="tw-pick">
      <span
        ><strong>{{ s.name }}</strong
        ><small
          >{{ sourceLabel(s.source) }} · {{ s.unit
          }}<template v-if="s.instrument_tag"> · {{ s.instrument_tag }}</template></small
        ></span
      ><button type="button" :disabled="w.loading && w.view.signals.includes(s.name)" @click="w.loadSignal(s.name, s.source)">
        {{ tr('Load', 'Yükle') }}
      </button>
    </div>
    <div v-if="catalog.data.value?.more || offset" class="tw-toolrow">
      <button type="button" :disabled="!offset || catalog.loading.value" @click="offset = Math.max(0, offset - catalogLimit)">
        {{ tr('Previous', 'Önceki') }}</button
      ><button type="button" :disabled="!catalog.data.value?.more || catalog.loading.value" @click="offset += catalogLimit">
        {{ tr('Next', 'Sonraki') }}
      </button>
    </div>
    <p v-if="catalog.error.value" class="tw-hint" role="status">
      {{ t(catalog.error.value) }}
      <button type="button" class="tw-link" @click="catalog.refresh()">
        {{ tr('Retry catalogue', 'Kataloğu yeniden dene') }}
      </button>
    </p>
    <div v-for="s in other" :key="s" class="tw-pick">
      <span
        ><strong>{{ s }}</strong
        ><small>{{ signalLabel(s) }}</small></span
      ><button type="button" :disabled="w.loading && w.view.signals.includes(s)" @click="w.loadSignal(s)">
        {{ tr('Load', 'Yükle') }}
      </button>
    </div>
    <p v-if="!available.length && !other.length && !discovered.length && !catalog.loading.value" class="tw-hint">
      {{ tr('No matching tags.', 'Eşleşen tag yok.') }}
    </p>
    <p
      v-if="
        (other.some((s) => w.view.signals.includes(s)) ||
          discovered.some((s) => w.view.signals.includes(s.name))) &&
        !w.loading
      "
      class="tw-hint"
    >
      {{
        tr('No samples for these signals in the context period.', 'Bu sinyaller için bağlam döneminde örnek yok.')
      }}
    </p>
    <button type="button" class="tw-link" @click="w.browse = false">{{ tr('Back to active tags', 'Etkin taglere dön') }}</button>
  </template>
  <template v-else>
    <div class="tw-section-title">
      <h3>
        <ChevronDown />{{ tr('Active tags', 'Etkin tagler') }} <small>{{ selected.length }}</small>
      </h3>
      <button type="button" class="tw-add" :aria-label="tr('Add tags', 'Tag ekle')" @click="w.browse = true"><Plus /></button>
    </div>
    <div v-for="{ tag, trace } in selected" :key="tag.id" class="tw-tag-card">
      <div class="tw-tag-line">
        <label class="tw-swatch" :style="{ background: tag.color }"
          ><input
            v-model="tag.color"
            type="color"
            :aria-label="tr('Tag colour', 'Tag rengi') + ' ' + (trace?.name || '')" /></label
        ><button type="button" class="tw-tag-name" :aria-expanded="details === tag.id" @click="edit(tag.id)">
          {{ trace?.name || tr('Unavailable tag', 'Kullanılamayan tag') }}</button
        ><button type="button"
          class="tw-icon"
          :aria-label="(tag.visible ? tr('Hide', 'Gizle') : tr('Show', 'Göster')) + ' ' + (trace?.name || '')"
          :aria-pressed="tag.visible"
          @click="tag.visible = !tag.visible"
        >
          <component :is="tag.visible ? Eye : EyeOff" :size="15" />
        </button>
      </div>
      <div v-if="trace" class="tw-tag-meta">
        <span>{{ sourceLabel(trace.source) }}</span
        ><strong
          >{{ number(inPeriod(trace, w.focus).at(-1)?.v, 2) }} <small>{{ trace.unit }}</small></strong
        >
      </div>
      <form v-if="details === tag.id" class="tw-form tw-inset" @submit.prevent="scale">
        <div class="tw-pair">
          <label>Min<input v-model="min" type="number" step="any" placeholder="Auto" /></label
          ><label>Max<input v-model="max" type="number" step="any" placeholder="Auto" /></label>
        </div>
        <div class="tw-toolrow">
          <button type="button" :disabled="w.view.tags[0]?.id === tag.id" @click="reorder(tag.id, -1)">
            <ArrowUp />{{ tr('Move up', 'Yukarı taşı') }}</button
          ><button type="button" :disabled="w.view.tags.at(-1)?.id === tag.id" @click="reorder(tag.id, 1)">
            <ArrowDown />{{ tr('Move down', 'Aşağı taşı') }}
          </button>
        </div>
        <p v-if="err" role="alert">{{ err }}</p>
        <div class="tw-toolrow">
          <button type="submit"><SlidersHorizontal />{{ tr('Apply scale', 'Ölçeği uygula') }}</button
          ><button type="button" class="tw-link" @click="w.view.tags = w.view.tags.filter((t) => t.id !== tag.id)">
            {{ tr('Remove', 'Kaldır') }}
          </button>
        </div>
      </form>
    </div>
    <p v-if="!selected.length" class="tw-hint">
      {{ tr('Add a tag to plot historian data.', 'Ölçümleri çizmek için tag ekleyin.') }}
    </p>
    <div class="tw-section-title tw-divider">
      <h3><ChevronDown />{{ tr('Recently used', 'Son kullanılanlar') }}</h3>
    </div>
    <button type="button"
      v-for="t in w.recent.flatMap((id) => w.allTraces.filter((t) => t.id === id))"
      :key="t.id"
      class="tw-recent"
      @click="w.activate(t.id)"
    >
      <Tag /><span
        >{{ t.name }} <small>{{ sourceLabel(t.source) }}</small></span
      ><ChevronRight />
    </button>
    <p v-if="!w.recent.length" class="tw-hint">
      {{ tr('Used tags appear here.', 'Kullanılan tagler burada görünür.') }}
    </p>
  </template>
</template>
