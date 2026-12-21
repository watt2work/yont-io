<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { computed, reactive, ref } from 'vue'
import { describeError, request } from '../api'
import { t } from '../i18n'
import { cell, heading, useAdmin, type Row } from './ui'
import { Pencil, Plus, RefreshCw } from 'lucide-vue-next'
import Grid from './Grid.vue'
import PageHeader from '../adminshell/PageHeader.vue'
import RowAction from '../adminshell/RowAction.vue'
const props = defineProps<{ site: string; admin: boolean }>()
const { result, save, problem, busy } = useAdmin<{
  prices: Row[]
  models: { model: string }[]
  feed: boolean
  schedule?: { enabled: boolean; next_at: string }
}>(
  () => '/admin/pricing',
  () => props.site,
)
const data = result.data,
  kind = ref<'model' | 'plan'>('model'),
  editing = ref(false),
  past = ref(false)
const checking = ref(false)
const review = ref('')
async function refreshPrices() {
  if (checking.value) return
  checking.value = true
  review.value = ''
  try {
    const run = await request<{state:string;detail:string}>('/admin/cron/pricing-import/run','POST',undefined,undefined,props.site)
    review.value = t(run.state === 'completed' ? 'Tarifeler doğrulandı.' : 'Tarife güncellemesi başarısız.') + ' ' + run.detail
    result.refresh()
  } catch (error) {
    review.value = t(describeError(error))
  } finally {
    checking.value = false
  }
}
const today = new Date().toISOString().slice(0, 10)
const draft = reactive({
  name: '',
  source: '',
  effective: today,
  verified: today,
  input_usd: '',
  output_usd: '',
  monthly_usd: '',
})
const rates = computed(() => {
  const seen = new Set<string>()
  return (data.value?.prices || []).filter(
    (r) =>
      r.kind === kind.value &&
      (past.value ||
        (String(r.effective) <= today && !seen.has(String(r.name)) && !!seen.add(String(r.name)))),
  )
})
const missing = computed(() =>
  (data.value?.models || []).filter(
    (r) =>
      !data.value?.prices.some(
        (p) => p.kind === 'model' && p.name === r.model && String(p.effective) <= today,
      ),
  ),
)
function form(r?: Row) {
  Object.assign(draft, {
    name: r?.name || '',
    source: r?.source || '',
    effective: today,
    verified: today,
    input_usd: r?.input_usd ?? '',
    output_usd: r?.output_usd ?? '',
    monthly_usd: r?.monthly_usd ?? '',
  })
  editing.value = true
}
function submit() {
  void save(
    '/admin/pricing',
    'PUT',
    {
      ...draft,
      kind: kind.value,
      input_usd: kind.value === 'model' ? draft.input_usd : null,
      output_usd: kind.value === 'model' ? draft.output_usd : null,
      monthly_usd: kind.value === 'plan' ? draft.monthly_usd : null,
    },
    () => (editing.value = false),
  )
}
function selectKind(next: 'model' | 'plan') {
  kind.value = next
  editing.value = false
}
</script>
<template>
  <div class="adm-work">
    <PageHeader tab="pricing">
      <template v-if="admin"><Button :disabled="checking" @click="refreshPrices"><RefreshCw :size="14" />{{ t('Tarifeleri yenile') }}</Button><Button variant="primary" @click="form()"><Plus :size="15" />{{ t('Tarife ekle') }}</Button></template>
    </PageHeader>
    <StateNotice variant="error" v-if="problem">{{ t(problem) }}</StateNotice>
    <StateNotice variant="success" v-if="review">{{ review }}</StateNotice>
    <section class="panel" v-if="data">
      <header class="adm-head">
        <div class="adm-segment">
          <button type="button"
            :aria-pressed="kind === 'model'"
            @click="selectKind('model')"
          >
            {{ t('Model liste fiyatları') }}</button
          ><button type="button"
            :aria-pressed="kind === 'plan'"
            @click="selectKind('plan')"
          >
            {{ t('Abonelik fiyatları') }}
          </button>
        </div>
        <label class="check"><input v-model="past" type="checkbox" />{{ t('Tüm tarife sürümleri') }}</label>
      </header>
      <Grid
        :rows="rates"
        :fields="[
          'name',
          ...(kind === 'model' ? ['input_usd', 'output_usd'] : ['monthly_usd']),
          'effective',
          'verified',
          'source',
        ]"
        :title="t('Fiyat tarifeleri')"
        ><template #verified="{ value }"
          ><span>{{ value }}</span
          ><small v-if="Date.now() - Date.parse(String(value)) > 30 * 86400000">{{
            t('Doğrulama bekliyor')
          }}</small></template
        ><template #source="{ value }"
          ><a
            v-if="String(value).startsWith('https://')"
            :href="String(value)"
            target="_blank"
            rel="noopener noreferrer"
            >{{ t('Fiyat kaynağı') }} ↗</a
          ><span v-else>{{ value }}</span></template
        ><template v-if="admin" #action="{ row }"
          ><RowAction :label="t('Tarifeyi güncelle')" :icon="Pencil" @click="form(row)" /></template
        ></Grid
      >
      <form v-if="editing && admin" class="adm-form" @submit.prevent="submit">
        <label>{{ t('Ad') }}<input v-model="draft.name" required maxlength="140" /></label
        ><label
          v-for="f in kind === 'model' ? (['input_usd', 'output_usd'] as const) : (['monthly_usd'] as const)"
          :key="f"
          >{{ heading(f) }}<input v-model="draft[f]" type="number" min="0" step="any" required /></label
        ><label>{{ heading('effective') }}<input v-model="draft.effective" type="date" required /></label
        ><label
          >{{ heading('verified')
          }}<input v-model="draft.verified" type="date" :max="today" required /></label
        ><label>{{ heading('source') }}<input v-model="draft.source" required maxlength="500" /></label
        ><div class="form-actions"><Button variant="primary" type="submit" :disabled="busy">{{ t('Kaydet') }}</Button><Button @click="editing = false">{{ t('Vazgeç') }}</Button></div>
      </form>
    </section>
    <p v-if="data" class="adm-note">
      {{
        t(
          'Model tarifeleri standart, önbelleksiz metin içindir. Abonelikler koltuk başına aylık USD olarak tutulur.',
        )
      }}
      {{
        t(
          data.feed
            ? 'Otomatik tarife dosyası yapılandırıldı.'
            : 'Otomatik doğrulama, katalogdaki OpenAI ve Anthropic liste fiyatlarını yayımlanan kaynaklardan okur.',
        )
      }}
    </p>
    <p v-if="data?.schedule" class="adm-note">
      {{ t('Tarife içe aktarımı') }} · {{ data.schedule.enabled ? heading('next_at') + ' ' + cell('next_at',data.schedule.next_at) : t('Devre dışı') }}
      <RouterLink v-if="admin" :to="{name:'admin',params:{tab:'cron'},query:{site}}">{{ t('Zamanlanmış işler') }}</RouterLink>
    </p>
    <StateNotice v-if="missing.length">
      {{ t('Tarifesi eksik modeller') }} · {{ missing.map((r) => r.model).join(', ') }}
    </StateNotice>
  </div>
</template>
