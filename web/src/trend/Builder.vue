<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowLeft, Braces, Calculator, ChevronRight, FileUp, Sigma, Waypoints, Code2 } from 'lucide-vue-next'
import { ApiError, describeError } from '../api'
import { t } from '../i18n'
import { regression } from './analysis'
import { formula } from './formula'
import { clone, itemsOf, newTag, type Item, type Tag } from './model'
import { tr } from './format'
import { useWorkspace } from './workspace'
import TagSelect from './TagSelect.vue'
import LibraryList from './LibraryList.vue'
import PythonCalculation from './PythonCalculation.vue'
const w = useWorkspace(),
  cfg = ref(newTag()),
  editing = ref(false),
  prior = ref<Item<Tag>>(),
  name = ref(''),
  shared = ref(false),
  error = ref('')
const a = ref(''),
  b = ref(''),
  c = ref(''),
  target = ref(''),
  csv = ref(''),
  importCount = ref(0)
const modes = computed(() => [
  {
    id: 'formula' as const,
    icon: Braces,
    title: tr('Formula', 'Formül'),
    hint: tr('Arithmetic and custom functions', 'Aritmetik ve özel fonksiyonlar'),
  },
  {
    id: 'aggregation' as const,
    icon: Sigma,
    title: tr('Aggregation', 'Toplulaştırma'),
    hint: tr('Moving time window', 'Kayan zaman penceresi'),
  },
  {
    id: 'prediction' as const,
    icon: Waypoints,
    title: tr('Prediction tag', 'Tahmin tagi'),
    hint: tr('Linear regression · soft sensor', 'Doğrusal regresyon · sanal sensör'),
  },
  {
    id: 'custom' as const,
    icon: Code2,
    title: tr('Custom calculations', 'Özel hesaplamalar'),
    hint: tr('Published Python calculation', 'Yayımlanmış Python hesabı'),
  },
  {
    id: 'import' as const,
    icon: FileUp,
    title: tr('Data import', 'Veri içe aktarma'),
    hint: tr('Timestamped CSV measurements', 'Zaman damgalı CSV ölçümleri'),
  },
])
function edit(mode: Tag['mode'], item?: Item<Tag>) {
  cfg.value = item ? clone(item.payload) : { ...newTag(), mode }
  prior.value = item
  name.value = item?.name || ''
  shared.value = item?.shared || false
  a.value = item?.payload.inputs[0] || w.visible[0]?.id || ''
  b.value = item?.payload.inputs[1] || ''
  c.value = item?.payload.inputs[2] || ''
  target.value = w.visible.find((t) => t.id !== a.value)?.id || ''
  editing.value = true
  csv.value = ''
  importCount.value = item?.payload.points.length || 0
  error.value = ''
}
async function readFile(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  if (f.size > 900000) {
    error.value = tr('CSV file exceeds 900 KB.', 'CSV dosyası 900 KB sınırını aşıyor.')
    return
  }
  csv.value = await f.text()
  error.value = ''
}
function parseCsv() {
  const lines = csv.value
      .replace(/^\ufeff/, '')
      .trim()
      .split(/\r?\n/),
    points: [number, number][] = []
  for (const [i, line] of lines.entries()) {
    const fields = line
      .trim()
      .split(/[;,]/)
      .map((s) => s.trim().replace(/^"|"$/g, ''))
    if (i === 0 && ['timestamp', 'time', 'source_time', 'utc'].includes(fields[0].toLowerCase())) continue
    const t = /T.*(?:Z|[+-]\d\d:\d\d)$/i.test(fields[0]) ? Date.parse(fields[0]) : NaN,
      v = Number(fields[1])
    if (fields.length !== 2 || !fields[1] || !Number.isFinite(t) || !Number.isFinite(v))
      throw Error(tr('Invalid timestamp or value on row ', 'Geçersiz zaman veya değer, satır ') + (i + 1))
    points.push([t, v])
  }
  if (!points.length || points.length > 5000 || new Set(points.map(([t]) => t)).size !== points.length)
    throw Error(tr('Use 1–5,000 unique timestamps.', '1–5.000 benzersiz zaman damgası kullanın.'))
  return points.sort((a, b) => a[0] - b[0])
}
function dependsOn(id: string, target: string, seen = new Set<string>()): boolean {
  if (id === target) return true
  if (seen.has(id)) return false
  seen.add(id)
  return !!w.definitions.find((d) => d.id === id)?.payload.inputs.some((k) => dependsOn(k, target, seen))
}
async function save() {
  error.value = ''
  try {
    const d = clone(cfg.value)
    d.inputs = ['import', 'custom'].includes(d.mode)
      ? []
      : (d.mode === 'aggregation' ? [a.value] : [a.value, b.value, c.value]).filter(Boolean)
    if (prior.value && d.inputs.some((id) => dependsOn(id, prior.value!.id)))
      throw Error(tr('The tag would refer to itself.', 'Tag kendisine başvuramaz.'))
    if (d.mode === 'formula') {
      try {
        formula(d.formula, d.inputs.length)
      } catch {
        throw Error(
          tr('Check the expression and its assigned variables.', 'İfadeyi ve atanmış değişkenleri kontrol edin.'),
        )
      }
    }
    if (d.mode === 'custom') {
      d.points = []
      if (!d.job) throw Error(tr('Select a completed calculation.', 'Tamamlanmış bir hesap seçin.'))
    }
    if (d.mode === 'import') {
      if (csv.value) d.points = parseCsv()
      if (!d.points.length) throw Error(tr('Choose a CSV file.', 'Bir CSV dosyası seçin.'))
    }
    if (d.mode === 'prediction') {
      const y = w.filtered.find((t) => t.id === target.value),
        inputs = d.inputs.flatMap((id) => w.filtered.filter((t) => t.id === id))
      const coefs =
        y && !d.inputs.includes(y.id) && inputs.length === d.inputs.length
          ? regression(y, inputs, w.selectionPeriod)
          : null
      if (!coefs)
        throw Error(
          tr(
            'Choose independent predictors and a target with enough overlapping good samples.',
            'Yeterli eşzamanlı iyi örneği olan bir hedef ve bağımsız girdiler seçin.',
          ),
        )
      d.coefficients = coefs
      d.training = { ...w.selectionPeriod }
      if (!d.unit) d.unit = y!.unit
    }
    if (d.mode === 'aggregation' && !d.unit) {
      const unit = w.allTraces.find((t) => t.id === a.value)?.unit || ''
      d.unit = d.op === 'integral' ? unit + '·s' : unit
    }
    const result = await w.save(
      name.value,
      d,
      shared.value,
      prior.value?.owner === w.owner ? prior.value : undefined,
    )
    if (result) {
      w.activate(result.id)
      editing.value = false
    }
  } catch (e) {
    error.value = t(e instanceof ApiError ? describeError(e) : e instanceof Error ? e.message : String(e))
  }
}
</script>
<template>
  <template v-if="!editing"
    ><button type="button" v-for="m in modes" :key="m.id" class="tw-menu-item" @click="edit(m.id)">
      <component :is="m.icon" /><span
        ><b>{{ m.title }}</b
        ><small>{{ m.hint }}</small></span
      ><ChevronRight />
    </button>
    <LibraryList
      :items="itemsOf(w.items, 'tag')"
      :title="tr('Saved tags', 'Kayıtlı tagler')"
      @open="(i) => edit((i.payload as Tag).mode, i as Item<Tag>)"
  /></template>
  <form v-else class="tw-form" @submit.prevent="save">
    <button type="button" class="tw-back" @click="editing = false">
      <ArrowLeft />{{ tr('Tag Builder', 'Tag Oluşturucu') }}
    </button>
    <h3>{{ modes.find((m) => m.id === cfg.mode)?.title }}</h3>
    <label>{{ tr('Tag name', 'Tag adı') }}<input v-model.trim="name" required maxlength="120" /></label>
    <TagSelect
      v-if="cfg.mode !== 'import' && cfg.mode !== 'custom'"
      v-model="a"
      :exclude="prior?.id"
      :label="cfg.mode === 'formula' ? 'A' : tr('Input tag', 'Girdi tagi')"
    />
    <TagSelect
      v-if="cfg.mode === 'formula' || cfg.mode === 'prediction'"
      v-model="b"
      :exclude="prior?.id"
      label="B"
      optional
    />
    <TagSelect
      v-if="b && (cfg.mode === 'formula' || cfg.mode === 'prediction')"
      v-model="c"
      :exclude="prior?.id"
      label="C"
      optional
    />
    <template v-if="cfg.mode === 'formula'"
      ><label
        >{{ tr('Expression', 'İfade')
        }}<input v-model="cfg.formula" required maxlength="320" spellcheck="false" /></label
      ><small class="tw-hint"
        >A, B, C · + − × / ^ · abs, min, max, round, sqrt, log, exp, sin, cos, clamp</small
      ></template
    >
    <template v-if="cfg.mode === 'aggregation'"
      ><label
        >{{ tr('Operator', 'İşlem')
        }}<select v-model="cfg.op">
          <option
            v-for="[k, n] in [
              ['mean', tr('Time-weighted average', 'Zaman ağırlıklı ortalama')],
              ['min', 'Min'],
              ['max', 'Max'],
              ['range', tr('Range', 'Açıklık')],
              ['delta', 'Delta'],
              ['integral', tr('Integral', 'İntegral')],
            ]"
            :key="k"
            :value="k"
          >
            {{ n }}
          </option>
        </select></label
      >
      <div class="tw-pair">
        <label
          >{{ tr('Window (s)', 'Pencere (s)')
          }}<input v-model.number="cfg.seconds" type="number" min=".001" max="86400" step="any" required /></label
        ><label
          >{{ tr('Direction', 'Yön')
          }}<select v-model="cfg.direction">
            <option value="backward">{{ tr('Backward', 'Geri') }}</option>
            <option value="center">{{ tr('Centred', 'Ortalanmış') }}</option>
            <option value="forward">{{ tr('Forward', 'İleri') }}</option>
          </select></label
        >
      </div></template
    >
    <template v-if="cfg.mode === 'prediction'"
      ><TagSelect v-model="target" :label="tr('Training target', 'Eğitim hedefi')" /><small class="tw-hint">{{
        tr(
          'Fit on the selected period or focus chart.',
          'Model, seçili dönem veya odak grafiğindeki örneklerle eğitilir.',
        )
      }}</small></template
    >
    <PythonCalculation v-if="cfg.mode === 'custom'" v-model="cfg.job" />
    <template v-if="cfg.mode === 'import'"
      ><label>CSV<input type="file" accept=".csv,text/csv" @change="readFile" /></label
      ><small class="tw-hint">timestamp,value<br />2026-12-01T08:00:00Z,42.5</small
      ><small v-if="importCount">{{ importCount }} {{ tr('saved samples', 'kayıtlı örnek') }}</small></template
    >
    <label>{{ tr('Engineering unit', 'Mühendislik birimi') }}<input v-model="cfg.unit" maxlength="50" /></label
    ><label class="tw-check"
      ><input v-model="shared" type="checkbox" />{{
        tr('Share within this equipment', 'Bu ekipmanda paylaş')
      }}</label
    >
    <p v-if="error" class="tw-alert" role="alert">{{ error }}</p>
    <button type="submit" class="tw-primary" :disabled="w.busy"><Calculator />{{ tr('Save tag', 'Tagi kaydet') }}</button>
  </form>
</template>
