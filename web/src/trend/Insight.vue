<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowLeft, ChevronRight, Fingerprint, GitCompareArrows, Layers, Play, Square } from 'lucide-vue-next'
import { number } from '../api'
import { correlation, deviations, statistics } from './analysis'
import { clone, duration, span } from './model'
import { timeLabel, tr } from './format'
import { useWorkspace } from './workspace'
import TagSelect from './TagSelect.vue'
const w = useWorkspace(),
  tab = ref(''),
  target = ref(w.visible[0]?.id || ''),
  lag = ref(0),
  scan = ref(false)
const predict = ref(clone(w.view.prediction))
if (!predict.value.tags.length) predict.value.tags = w.visible.map((t) => t.id)
const tools = computed(() => [
  {
    id: 'layers',
    icon: Layers,
    name: tr('Layer comparison', 'Katman karşılaştırması'),
    hint: tr('Compare period means', 'Dönem ortalamalarını karşılaştır'),
  },
  {
    id: 'correlation',
    icon: GitCompareArrows,
    name: tr('Cross-correlations', 'Çapraz korelasyonlar'),
    hint: tr('Explore relationships and time shifts', 'İlişkileri ve zaman kaymalarını incele'),
  },
  {
    id: 'deviation',
    icon: Fingerprint,
    name: tr('Fingerprint deviations', 'Parmak izi sapmaları'),
    hint: tr('Find samples outside the envelope', 'Referans bandını aşan örnekleri bul'),
  },
])
const correlations = computed(() => {
  if (tab.value !== 'correlation') return []
  const a = w.filtered.find((t) => t.id === target.value)
  if (!a) return []
  const limit = Math.abs(lag.value) * 1000,
    offsets =
      scan.value && limit > 0
        ? Array.from({ length: 21 }, (_, i) => Math.round(-limit + (i * limit) / 10))
        : [lag.value * 1000]
  return w.filtered
    .filter((t) => t.id !== a.id)
    .map((t) => {
      const scores = offsets
        .map((ms) => ({ ...correlation(a, t, w.focus, ms), ms }))
        .sort((a, b) => (b.r == null ? -1 : Math.abs(b.r)) - (a.r == null ? -1 : Math.abs(a.r)))
      return { t, ...scores[0] }
    })
    .sort((a, b) => (b.r == null ? -1 : Math.abs(b.r)) - (a.r == null ? -1 : Math.abs(a.r)))
})
const differences = computed(() =>
  tab.value === 'layers'
    ? w.view.layers.flatMap((l) =>
        w.visible.map((s) => {
          const pair = w.history(l).find((t) => t.id === s.id),
            a = statistics(s, w.focus).mean,
            b = pair ? statistics(pair, l).mean : null
          return { l, t: s, a, b, delta: a == null || b == null ? null : a - b }
        }),
      )
    : [],
)
const outside = computed(() =>
  tab.value === 'deviation'
    ? w.bands.flatMap((b) => {
        const s = w.filtered.find((t) => t.id === b.tag)
        return s ? [{ band: b, trace: s, ...deviations(b, s) }] : []
      })
    : [],
)
function enable() {
  predict.value.tags = predict.value.tags.filter((id) => w.visible.some((t) => t.id === id))
  if (!predict.value.tags.length) return
  w.view.prediction = { ...clone(predict.value), enabled: true }
}
</script>
<template>
  <template v-if="w.tool === 'predict'">
    <form class="tw-form" @submit.prevent="enable">
      <h3>{{ tr('Tags to match', 'Eşleştirilecek tagler') }}</h3>
      <label v-for="s in w.visible" :key="s.id" class="tw-check"
        ><input v-model="predict.tags" type="checkbox" :value="s.id" />{{ s.name }} · {{ s.source }}</label
      >
      <p v-if="!w.visible.length" class="tw-hint">
        {{
          tr(
            'Add a visible tag to match historical periods.',
            'Geçmiş dönemleri eşleştirmek için bir tag gösterin.',
          )
        }}
      </p>
      <label
        >{{ tr('Matching method', 'Eşleştirme yöntemi')
        }}<select v-model="predict.shape">
          <option :value="true">{{ tr('Signal shape', 'Sinyal biçimi') }}</option>
          <option :value="false">{{ tr('Absolute values', 'Mutlak değerler') }}</option>
        </select></label
      >
      <div class="tw-pair">
        <label
          >{{ tr('Min. score (%)', 'En düşük puan (%)')
          }}<input v-model.number="predict.score" type="number" required min="5" max="100" /></label
        ><label
          >{{ tr('Best matches', 'En iyi eşleşme')
          }}<input v-model.number="predict.count" type="number" required min="1" max="5"
        /></label>
      </div>
      <button type="submit" class="tw-primary" :disabled="!predict.tags.length || !w.hasTimeline">
        <Play />{{
          w.view.prediction.enabled
            ? tr('Update prediction', 'Tahmini güncelle')
            : tr('Enable predictive mode', 'Tahmin modunu aç')
        }}
      </button>
      <button v-if="w.view.prediction.enabled" type="button" @click="w.view.prediction.enabled = false">
        <Square />{{ tr('Disable prediction', 'Tahmini kapat') }}
      </button>
    </form>
    <div v-if="w.view.prediction.enabled" class="tw-library">
      <h3>
        {{ tr('Historical matches', 'Geçmiş eşleşmeler') }} <small>{{ w.matches.length }}</small>
      </h3>
      <p v-if="!w.matches.length" class="tw-hint">
        {{
          tr(
            'No earlier period meets the score and has a measured continuation. Narrow the focus or extend the history.',
            'Puan eşiğini geçen ve devamında ölçüm olan geçmiş dönem yok. Odağı daraltın veya geçmişi genişletin.',
          )
        }}
      </p>
      <div v-for="m in w.matches" :key="m.start" class="tw-result">
        <strong>{{ number(m.score) }}%</strong
        ><small>{{ timeLabel(m.start) }} UTC · {{ duration(span(m)) }}</small>
      </div>
      <p v-if="w.matches.length" class="tw-hint">
        {{
          tr(
            'Dotted traces show what followed each historical match.',
            'Noktalı çizgiler geçmişte eşleşmeden sonra gerçekleşen ölçümleri gösterir.',
          )
        }}
      </p>
    </div>
  </template>
  <template v-else-if="!tab"
    ><button type="button" v-for="m in tools" :key="m.id" class="tw-menu-item" @click="tab = m.id">
      <component :is="m.icon" /><span
        ><b>{{ m.name }}</b
        ><small>{{ m.hint }}</small></span
      ><ChevronRight /></button
  ></template>
  <template v-else
    ><button type="button" class="tw-back" @click="tab = ''"><ArrowLeft />{{ tr('Diagnose', 'Tanı') }}</button>
    <h3 class="tw-panel-name">{{ tools.find((m) => m.id === tab)?.name }}</h3>
    <template v-if="tab === 'correlation'"
      ><div class="tw-form">
        <TagSelect v-model="target" :label="tr('Reference tag', 'Referans tag')" /><label
          >{{ tr('Time shift (s)', 'Zaman kayması (s)')
          }}<input v-model.number="lag" type="number" step="any" /></label
        ><label class="tw-check"
          ><input v-model="scan" type="checkbox" />{{
            tr('Scan both lag directions', 'Her iki yöndeki kaymaları tara')
          }}</label
        >
      </div>
      <p v-if="!correlations.length" class="tw-hint">
        {{ tr('Load another tag for comparison.', 'Karşılaştırmak için bir tag daha yükleyin.') }}
      </p>
      <div v-for="c in correlations" :key="c.t.id" class="tw-result">
        <b>{{ c.t.name }} · {{ c.t.source }}</b
        ><span>Pearson r = {{ number(c.r, 3) }}</span
        ><small>{{ c.pairs }} {{ tr('aligned pairs', 'eşzamanlı çift') }} · {{ c.ms / 1000 }} s</small>
      </div></template
    >
    <template v-else-if="tab === 'layers'"
      ><button type="button" v-if="!differences.length" class="tw-link" @click="w.selectTool('layers')">
        {{ tr('Add a comparison layer', 'Karşılaştırma katmanı ekle') }}
      </button>
      <div v-for="d in differences" :key="d.l.id + d.t.id" class="tw-result">
        <b>{{ d.l.name }} · {{ d.t.name }}</b
        ><small>{{ d.t.source }}</small
        ><span>{{ number(d.a, 3) }} / {{ number(d.b, 3) }} {{ d.t.unit }}</span
        ><strong>Δ {{ number(d.delta, 3) }} {{ d.t.unit }}</strong>
      </div></template
    >
    <template v-else
      ><button type="button" v-if="!outside.length" class="tw-link" @click="w.selectTool('fingerprints')">
        {{ tr('Add a reference fingerprint', 'Referans parmak izi ekle') }}
      </button>
      <div v-for="d in outside" :key="d.band.id + d.trace.id" class="tw-result">
        <b>{{ d.band.name }} · {{ d.trace.name }}</b
        ><span>{{ d.outside }} / {{ d.checked }} {{ tr('outside', 'bant dışında') }}</span
        ><small>{{ number(d.checked ? (100 * d.outside) / d.checked : null) }} %</small>
      </div></template
    >
  </template>
</template>
