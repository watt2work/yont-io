<script setup lang="ts">
import { computed, ref } from 'vue'
import { FileUp } from 'lucide-vue-next'
import type { Asset } from '../api'
import { t } from '../i18n'
import { assetName, signalLabel } from '../navigation'
import { copy, dataAssets, signalIds, type Design } from './model'
import { readPI, type ImportPlan } from './piImport'
import VisionDialog from './VisionDialog.vue'
const props = defineProps<{ assets: Asset[] }>()
const emit = defineEmits<{ close: []; apply: [design: Design] }>()
const plan = ref<ImportPlan>(),
  mappings = ref<Record<string, string>>({}),
  error = ref(''),
  busy = ref(false)
const identity = (s: ImportPlan['sources'][number]) => s.path || s.card.id
const sources = computed(() => [...new Map((plan.value?.sources || []).map((s) => [identity(s), s])).values()])
const unsupportedOnly = computed(() => Boolean(plan.value?.skipped.length && !plan.value.design.cards.length))
const mapped = computed(() => sources.value.every((s) => mappings.value[identity(s)]))
async function select(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  plan.value = undefined
  error.value = ''
  mappings.value = {}
  if (!file) return
  busy.value = true
  try {
    plan.value = await readPI(file)
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Dosya okunamadı.'
  } finally {
    busy.value = false
  }
}
function apply() {
  if (!plan.value || !mapped.value || unsupportedOnly.value) return
  const design = copy(plan.value.design)
  const bindings = new Map(
    plan.value.sources.map((s) => [s.card.id, JSON.parse(mappings.value[identity(s)]) as [string, string]]),
  )
  for (const card of design.cards) {
    const match = bindings.get(card.id)
    if (match) [card.equipment_id, card.signal] = match
  }
  emit('apply', design)
}
</script>
<template>
  <VisionDialog :title="t('PI Vision’dan içe aktar')" :busy="busy" @close="emit('close')">
    <form class="vd-form" @submit.prevent="apply">
      <label
        >{{ t('PI Vision dosyası') }}<input type="file" accept=".pdix,.json" :disabled="busy" @change="select"
      /></label>
      <small>{{
        t('PI Vision Display Utility ile alınan PDIX veya Display API JSON dosyasını seçin. En çok 8 MB.')
      }}</small>
      <p v-if="busy" role="status">{{ t('Dosya okunuyor…') }}</p>
      <p v-if="error" class="notice error" role="alert">{{ t(error) }}</p>
      <template v-if="plan"
        ><div class="vd-import-summary">
          <strong>{{ plan.design.title }}</strong
          ><span>{{ t('{count} bileşen', { count: plan.design.cards.length }) }}</span>
        </div>
        <p v-if="unsupportedOnly" role="alert" class="notice">{{ t('Dosyada aktarılabilir sembol yok.') }}</p>
        <details v-if="plan.skipped.length" open>
          <summary>{{ t('Atlanacak semboller ({count})', { count: plan.skipped.length }) }}</summary>
          <p>{{ plan.skipped.join(', ') }}</p>
        </details>
        <section v-if="sources.length" class="vd-form">
          <h3>{{ t('PI veri kaynağını yont.io sinyaline eşleştir') }}</h3>
          <label v-for="s in sources" :key="identity(s)"
            >{{ s.path || s.card.title
            }}<select v-model="mappings[identity(s)]" required>
              <option :value="undefined">{{ t('Sinyal seçin') }}</option>
              <optgroup v-for="asset in dataAssets(props.assets)" :key="asset.id" :label="assetName(asset)">
                <option v-for="sig in signalIds(asset)" :key="sig" :value="JSON.stringify([asset.id, sig])">
                  {{ assetName(asset) }} · {{ signalLabel(sig) }}
                </option>
              </optgroup>
            </select></label
          >
        </section>
      </template>
      <footer>
        <button type="button" :disabled="busy" @click="emit('close')">{{ t('Vazgeç') }}</button
        ><button type="submit" class="primary" :disabled="!plan || !mapped || unsupportedOnly || busy">
          <FileUp :size="15" />{{ t('Tasarıma aktar') }}
        </button>
      </footer>
    </form></VisionDialog
  >
</template>
