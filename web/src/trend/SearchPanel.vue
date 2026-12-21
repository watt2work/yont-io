<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  ArrowLeft,
  ChartScatter,
  ChevronRight,
  Flag,
  Layers,
  Plus,
  ScanLine,
  Search as SearchIcon,
  Settings2,
  Sigma,
  StepForward,
  Waves,
} from 'lucide-vue-next'
import { number } from '../api'
import { search, statistics } from './analysis'
import { clone, duration, itemsOf, newSearch, span, type Item, type Search } from './model'
import { timeLabel, tr } from './format'
import { useWorkspace } from './workspace'
import TagSelect from './TagSelect.vue'
import LibraryList from './LibraryList.vue'
const w = useWorkspace(),
  stage = ref<'home' | 'edit' | 'results'>('home'),
  cfg = ref(newSearch()),
  executed = ref<Search>(),
  name = ref(''),
  shared = ref(false),
  saving = ref(false),
  error = ref(''),
  page = ref(0)
const calcTag = ref(''),
  calc = ref<'mean' | 'min' | 'max' | 'sd'>('mean')
const modes = computed(() => [
  {
    id: 'similarity' as const,
    icon: Waves,
    title: tr('Similarity search', 'Benzerlik araması'),
    hint: tr('Find a reference pattern', 'Referans örüntüyü bul'),
  },
  {
    id: 'value' as const,
    icon: Sigma,
    title: tr('Value-based search', 'Değer tabanlı arama'),
    hint: tr('Find periods meeting a condition', 'Koşulu sağlayan dönemleri bul'),
  },
  {
    id: 'step' as const,
    icon: StepForward,
    title: tr('Digital step search', 'Dijital geçiş araması'),
    hint: tr('Find changes between two states', 'İki durum arasındaki geçişleri bul'),
  },
  {
    id: 'area' as const,
    icon: ChartScatter,
    title: tr('Operating area search', 'Çalışma bölgesi araması'),
    hint: tr('Match two process variables', 'İki proses değişkenini eşleştir'),
  },
  {
    id: 'context' as const,
    icon: Flag,
    title: tr('Context item search', 'Bağlam öğesi araması'),
    hint: tr('Find events and annotations', 'Olay ve notları bul'),
  },
])
function edit(mode: Search['mode'], item?: Item<Search>) {
  w.loadedSearch = item
  cfg.value = item
    ? clone(item.payload)
    : {
        ...newSearch(),
        mode,
        tag: mode === 'context' ? '' : w.visible[0]?.id || '',
        other: w.visible[1]?.id || '',
      }
  if (!item && mode === 'similarity') cfg.value.reference = { ...w.selectionPeriod }
  if (!item && mode === 'area') cfg.value.operator = 'inside'
  cfg.value.conditions ||= []
  cfg.value.join ||= 'and'
  name.value = item?.name || ''
  shared.value = item?.shared || false
  stage.value = 'edit'
  error.value = ''
  saving.value = false
}
function run() {
  if (
    (cfg.value.mode === 'area' ||
      (cfg.value.mode === 'value' && ['inside', 'outside'].includes(cfg.value.operator))) &&
    (cfg.value.low > cfg.value.high || (cfg.value.mode === 'area' && cfg.value.yLow > cfg.value.yHigh))
  ) {
    error.value = tr('Check the lower and upper bounds.', 'Alt ve üst sınırları kontrol edin.')
    return
  }
  if (cfg.value.mode === 'step' && cfg.value.low === cfg.value.high) {
    error.value = tr('Choose two different states.', 'İki farklı durum seçin.')
    return
  }
  if (
    cfg.value.conditions?.some((c) => !c.tag || (['inside', 'outside'].includes(c.operator) && c.low > c.high))
  ) {
    error.value = tr('Check the additional conditions.', 'Ek koşulları kontrol edin.')
    return
  }
  executed.value = clone(cfg.value)
  page.value = 0
  stage.value = 'results'
  error.value = ''
}
const results = computed(() => {
  if (!executed.value) return []
  return search(executed.value, w.filtered, w.searchEvents, w.context, w.focus)
})
async function save() {
  if (!executed.value) return
  const result = await w.save(
    name.value,
    executed.value,
    shared.value,
    w.loadedSearch?.owner === w.owner ? w.loadedSearch : undefined,
  )
  if (result) {
    w.loadedSearch = result as Item<Search>
    saving.value = false
  }
}
</script>
<template>
  <template v-if="stage === 'home'"
    ><button type="button" v-for="m in modes" :key="m.id" class="tw-menu-item" @click="edit(m.id)">
      <component :is="m.icon" /><span
        ><b>{{ m.title }}</b
        ><small>{{ m.hint }}</small></span
      ><ChevronRight />
    </button>
    <LibraryList
      :items="itemsOf(w.items, 'search')"
      :title="tr('Saved searches', 'Kayıtlı aramalar')"
      @open="(i) => edit((i.payload as Search).mode, i as Item<Search>)"
  /></template>
  <template v-else
    ><button type="button" class="tw-back" @click="stage = 'home'"><ArrowLeft />{{ tr('All searches', 'Tüm aramalar') }}</button>
    <h3 class="tw-panel-name">{{ modes.find((m) => m.id === cfg.mode)?.title }}</h3>
    <form v-if="stage === 'edit'" class="tw-form" @submit.prevent="run">
      <TagSelect
        v-if="cfg.mode !== 'context'"
        v-model="cfg.tag"
        :label="cfg.mode === 'area' ? tr('X tag', 'X tagi') : 'Tag'"
      />
      <template v-if="cfg.mode === 'area'"
        ><TagSelect v-model="cfg.other" :exclude="cfg.tag" :label="tr('Y tag', 'Y tagi')"
      /></template>
      <label v-if="cfg.mode === 'value' || cfg.mode === 'area'"
        >{{ tr('Condition', 'Koşul')
        }}<select v-model="cfg.operator">
          <option v-if="cfg.mode === 'value'" value="gt">{{ tr('Above', 'Üzerinde') }}</option>
          <option v-if="cfg.mode === 'value'" value="lt">{{ tr('Below', 'Altında') }}</option>
          <option value="inside">{{ tr('Inside range', 'Aralık içinde') }}</option>
          <option value="outside">{{ tr('Outside range', 'Aralık dışında') }}</option>
        </select></label
      >
      <template v-if="['area', 'step', 'value'].includes(cfg.mode)"
        ><div class="tw-pair">
          <label
            >{{
              cfg.mode === 'step'
                ? tr('From state', 'İlk durum')
                : cfg.mode === 'area'
                  ? 'X min'
                  : tr('Threshold', 'Eşik')
            }}<input v-model.number="cfg.low" type="number" step="any" required /></label
          ><label v-if="cfg.mode !== 'value' || ['inside', 'outside'].includes(cfg.operator)"
            >{{
              cfg.mode === 'step'
                ? tr('To state', 'Son durum')
                : cfg.mode === 'area'
                  ? 'X max'
                  : tr('Upper limit', 'Üst sınır')
            }}<input v-model.number="cfg.high" type="number" step="any" required
          /></label>
        </div>
        <div v-if="cfg.mode === 'area'" class="tw-pair">
          <label>Y min<input v-model.number="cfg.yLow" type="number" step="any" required /></label
          ><label>Y max<input v-model.number="cfg.yHigh" type="number" step="any" required /></label>
        </div>
        <label v-if="cfg.mode !== 'step'"
          >{{ tr('Minimum duration (s)', 'En kısa süre (s)')
          }}<input v-model.number="cfg.duration" type="number" min="0" step="any" required /></label
      ></template>
      <template v-if="cfg.mode === 'value'"
        ><template v-if="cfg.conditions?.length"
          ><label
            >{{ tr('Combine conditions', 'Koşulları birleştir')
            }}<select v-model="cfg.join">
              <option value="and">{{ tr('All conditions', 'Tümü') }}</option>
              <option value="or">{{ tr('Any condition', 'Herhangi biri') }}</option>
            </select></label
          >
          <div v-for="(c, i) in cfg.conditions" :key="i" class="tw-form tw-inset">
            <TagSelect v-model="c.tag" :label="tr('Additional tag', 'Ek tag')" /><label
              >{{ tr('Operator', 'İşlem')
              }}<select v-model="c.operator">
                <option value="gt">&gt;</option>
                <option value="lt">&lt;</option>
                <option value="inside">{{ tr('Inside', 'İçinde') }}</option>
                <option value="outside">{{ tr('Outside', 'Dışında') }}</option>
              </select></label
            >
            <div class="tw-pair">
              <label
                >{{ tr('Threshold', 'Eşik')
                }}<input type="number" v-model.number="c.low" step="any" required /></label
              ><label v-if="['inside', 'outside'].includes(c.operator)"
                >Max<input type="number" v-model.number="c.high" step="any" required
              /></label>
            </div>
            <button type="button" class="tw-link" @click="cfg.conditions!.splice(i, 1)">
              {{ tr('Remove condition', 'Koşulu kaldır') }}
            </button>
          </div></template
        ><button
          type="button"
          :disabled="(cfg.conditions?.length || 0) >= 8"
          @click="cfg.conditions!.push({ tag: w.visible[1]?.id || cfg.tag, operator: 'gt', low: 0, high: 100 })"
        >
          <Plus />{{ tr('Add condition', 'Koşul ekle') }}
        </button></template
      >
      <template v-if="cfg.mode === 'similarity'"
        ><p class="tw-hint" v-if="cfg.reference">
          {{ tr('Reference', 'Referans') }} · {{ timeLabel(cfg.reference.start) }} ·
          {{ duration(span(cfg.reference)) }}
        </p>
        <button type="button" @click="cfg.reference = { ...w.selectionPeriod }">
          <ScanLine />{{ tr('Use current selection', 'Geçerli seçimi kullan') }}</button
        ><label
          >{{ tr('Minimum similarity (%)', 'En düşük benzerlik (%)')
          }}<input v-model.number="cfg.score" type="number" min="0" max="100" required /></label
        ><label class="tw-check"
          ><input v-model="cfg.shape" type="checkbox" />{{
            tr('Match signal shape', 'Sinyal biçimini eşleştir')
          }}</label
        ></template
      >
      <template v-if="cfg.mode === 'context'"
        ><label
          >{{ tr('Text or type', 'Metin veya tür')
          }}<input v-model="cfg.text" type="search" maxlength="240" /></label
        ><TagSelect v-model="cfg.tag" label="Tag" optional
      /></template>
      <p v-if="error" role="alert" class="tw-alert">{{ error }}</p>
      <button type="submit" class="tw-primary" :disabled="w.loading || !w.hasTimeline">
        <SearchIcon />{{ tr('Run search', 'Aramayı çalıştır') }}
      </button>
    </form>
    <template v-else
      ><div class="tw-toolrow">
        <button type="button" class="tw-link" @click="stage = 'edit'">
          <Settings2 />{{ tr('Edit conditions', 'Koşulları düzenle') }}</button
        ><button type="button" class="tw-link" @click="saving = !saving">{{ tr('Save search', 'Aramayı kaydet') }}</button>
      </div>
      <form v-if="saving" class="tw-form tw-inset" @submit.prevent="save">
        <label>{{ tr('Search name', 'Arama adı') }}<input v-model.trim="name" required maxlength="120" /></label
        ><label class="tw-check"
          ><input v-model="shared" type="checkbox" />{{
            tr('Share within this equipment', 'Bu ekipmanda paylaş')
          }}</label
        ><button type="submit" class="tw-primary" :disabled="w.busy">{{ tr('Save', 'Kaydet') }}</button>
      </form>
      <div class="tw-section-title tw-divider">
        <h3>
          {{ tr('Results', 'Sonuçlar') }} <small>{{ results.length }}</small>
        </h3>
      </div>
      <p v-if="!results.length" class="tw-hint">
        {{ tr('No matching periods in the loaded history.', 'Yüklenen geçmişte eşleşen dönem yok.') }}
      </p>
      <details v-if="results.length" class="tw-result-calc">
        <summary>{{ tr('Result calculations', 'Sonuç hesapları') }}</summary>
        <div class="tw-form">
          <TagSelect v-model="calcTag" label="Tag" optional /><label
            >{{ tr('Statistic', 'İstatistik')
            }}<select v-model="calc">
              <option value="mean">{{ tr('Average', 'Ortalama') }}</option>
              <option value="min">Min</option>
              <option value="max">Max</option>
              <option value="sd">σ</option>
            </select></label
          >
        </div>
      </details>
      <div v-for="(r, i) in results.slice(page * 12, (page + 1) * 12)" :key="r.start + '-' + i" class="tw-result">
        <b>{{ r.title || timeLabel(r.start) }}</b
        ><small
          >{{ r.title ? timeLabel(r.start) + ' · ' : '' }}{{ duration(span(r))
          }}{{ r.score != null ? ' · ' + number(r.score) + '%' : '' }}</small
        ><small v-for="trace in w.filtered.filter((t) => t.id === calcTag)" :key="trace.id"
          >{{ trace.name }} · {{ calc }} {{ number(statistics(trace, r)[calc], 3) }} {{ trace.unit }}</small
        >
        <div class="tw-toolrow">
          <button type="button" class="tw-link" @click="w.reveal(r)">{{ tr('Focus', 'Odakla') }}</button
          ><button type="button" class="tw-link" :disabled="w.view.layers.length >= 10" @click="w.addLayer(r, r.title)">
            <Layers />{{ tr('Add layer', 'Katman ekle') }}
          </button>
        </div>
      </div>
      <div v-if="results.length > 12" class="tw-toolrow">
        <button type="button" :disabled="page === 0" @click="page--">‹</button>{{ page + 1 }} /
        {{ Math.ceil(results.length / 12)
        }}<button type="button" :disabled="(page + 1) * 12 >= results.length" @click="page++">›</button>
      </div>
    </template>
  </template>
</template>
