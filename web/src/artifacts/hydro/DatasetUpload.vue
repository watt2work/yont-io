<script setup lang="ts">
import { ref, watch } from 'vue'
import { b, downloadText, sourceLabel, type Feature, type TrainingDataset, type TrainingSource } from './model'

const props = defineProps<{ features: Feature[]; caseId: string; disabled: boolean }>()
const dataset = defineModel<TrainingDataset>()
const emit = defineEmits<{ validity: [valid: boolean]; changed: [] }>()
const source = ref<TrainingSource>('synthetic')
const fileInput = ref<HTMLInputElement>()
const state = ref<'' | 'reading' | 'size' | 'encoding'>('')
let read = 0
const sources: TrainingSource[] = ['synthetic', 'bench', 'site-history']

watch(source, value => {
  emit('changed')
  if (dataset.value) dataset.value = { ...dataset.value, source_kind: value }
})

function clear() {
  if (fileInput.value) fileInput.value.value = ''
  clearSelection()
}

async function choose() {
  const file = fileInput.value?.files?.[0]
  clearSelection(!file)
  if (!file) return
  const key = read
  if (file.size > 1024 * 1024) {
    state.value = 'size'
    return
  }
  state.value = 'reading'
  try {
    const csv = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
    if (key !== read) return
    if (!csv.trim() || csv.includes('\u0000')) throw Error('Invalid CSV')
    dataset.value = { csv, source_kind: source.value }
    state.value = ''
    emit('validity', true)
  } catch {
    if (key === read) state.value = 'encoding'
  }
}

function clearSelection(valid = true) {
  emit('changed')
  read++
  dataset.value = undefined
  state.value = ''
  emit('validity', valid)
}

function downloadHeader() {
  const header = ['episode', 'start', 'end', 'label', ...props.features.map(feature => feature.key)].join(',')
  downloadText('hydro-' + props.caseId + '-training-header.csv', 'text/csv', header + '\n')
}
</script>
<template>
  <fieldset class="hydro-fields" :disabled="disabled">
    <legend>{{ b('Train with a labeled dataset (optional)', 'Etiketli veri kümesiyle eğitim (isteğe bağlı)') }}</legend>
    <p>{{ b('Use UTF-8 CSV up to 1 MiB with at least 10 anonymous episodes and at most 4,096 rows. Use nonnegative integers for episode, start and end, a shared relative time scale, 0/1 labels and numeric features.',
      'En az 10 anonim olay ve en çok 4.096 satır içeren, 1 MiB’a kadar UTF-8 CSV kullanın. Olay, başlangıç ve bitiş için negatif olmayan tam sayılar, ortak bir göreli zaman ölçeği, 0/1 etiketler ve sayısal girdiler kullanın.') }}</p>
    <p>{{ b('Order all windows by time without overlap. Keep each episode’s rows together so its windows stay in one partition.',
      'Pencereleri çakışmayacak biçimde zaman sırasına koyun. Her olayın satırlarını birlikte tutun, böylece pencereleri aynı veri bölümünde kalır.') }}</p>
    <div class="hydro-actions">
      <label>{{ b('Dataset source', 'Veri kümesi kaynağı') }}
        <select v-model="source">
          <option v-for="kind in sources" :key="kind" :value="kind">{{ sourceLabel(kind) }}</option>
        </select>
      </label>
      <label>{{ b('Labeled CSV', 'Etiketli CSV') }}
        <input ref="fileInput" type="file" accept=".csv,text/csv" @change="choose" />
      </label>
      <button type="button" @click="downloadHeader">{{ b('Download CSV header', 'CSV başlığını indir') }}</button>
      <button v-if="state || dataset" type="button" @click="clear">{{ b('Remove CSV', 'CSV’yi kaldır') }}</button>
    </div>
    <p v-if="state === 'reading'" role="status">{{ b('Reading CSV…', 'CSV okunuyor…') }}</p>
    <p v-else-if="state" class="notice error" role="alert">{{ state === 'size'
      ? b('The CSV exceeds 1 MiB.', 'CSV 1 MiB sınırını aşıyor.')
      : b('Choose a non-empty UTF-8 CSV.', 'Boş olmayan bir UTF-8 CSV seçin.') }}</p>
  </fieldset>
</template>
