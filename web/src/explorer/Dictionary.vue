<script setup lang="ts">
import { language, locale } from '../preferences'
import { t } from '../i18n'
import { assetName, signalLabel, sourceLabel } from '../navigation'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Search } from 'lucide-vue-next'
import { assetDetail, request, utc } from '../api'
import { useLoad, useScope } from '../context'

type Sensor = {
  signal: string
  source: string
  sensor_id: string
  unit: string
  scale?: number
  offset_value?: number
  document?: Record<string, unknown>
  revision: number
  valid_from: string
  valid_until?: string
  recorded_at: string
}
type Meaning = {
  signal: string
  kind: 'measured' | 'derived' | 'state'
  unit: string
  description_tr: string
  description_en: string
  normal_low?: number | null
  normal_high?: number | null
  derivation?: string | null
  states?: Record<string, number> | null
  revision: number
  recorded_at: string
}
type Definition = {
  kpi_id: string
  formula: string
  unit: string
  owner: string
  revision: number
  missing_behavior: string
}
const { scope, assets, contextQuery, equipment } = useScope()
const router = useRouter()
const term = ref('')
const at = ref('')
const knownAt = ref('')
const validity = ref<Record<string, string>>({})
const equipmentList = computed(() =>
  assets.value.filter(
    (asset) =>
      asset.id !== scope.value.site_id &&
      (assetName(asset) + ' ' + asset.id)
        .toLocaleLowerCase(locale.value)
        .includes(term.value.toLocaleLowerCase(locale.value)),
  ),
)
const result = useLoad(async (abort) => {
  const query = new URLSearchParams({ ...scope.value, ...validity.value })
  const [asset, dictionary] = await Promise.all([
    assetDetail(scope.value.equipment_id, scope.value.site_id, abort),
    request<{ sensors: Sensor[]; kpis: Definition[]; signals?: Meaning[] }>(
      '/dictionary?' + query,
      'GET',
      undefined,
      abort,
    ),
  ])
  return { asset, dictionary }
})
function filter() {
  validity.value = Object.fromEntries(
    Object.entries({ at: at.value, known_at: knownAt.value })
      .filter(([, value]) => value)
      .map(([key, value]) => [key, new Date(value + 'Z').toISOString()]),
  )
}
const kindLabel = (kind: Meaning['kind']) =>
  t({ measured: 'Ölçülen', derived: 'Hesaplanan', state: 'Durum kodu' }[kind])
const range = (row: Meaning) =>
  row.normal_low == null && row.normal_high == null
    ? '—'
    : `${row.normal_low ?? '…'} – ${row.normal_high ?? '…'} ${row.unit}`
const codes = (states: Record<string, number>) =>
  Object.entries(states)
    .sort((a, b) => a[1] - b[1])
    .map(([name, code]) => `${code} ${name}`)
    .join(' · ')
function choose(id: string) {
  void router.replace({
    name: 'explorer',
    query: { ...contextQuery.value, tab: 'dictionary', equipment: id },
  })
}
</script>

<template>
  <p class="subtitle">{{ t('Ekipman, sinyal tanımı, sensör eşlemesi ve KPI tanımları') }}</p>
  <div class="columns explorer-layout">
    <section class="panel">
      <div class="panel-head">
        <h2>{{ t('Ekipman ağacı') }}</h2>
      </div>
      <div class="panel-pad stack">
        <label>{{ t('Ekipman ara') }} <input v-model="term" type="search" /></label>
        <button
          v-for="asset in equipmentList"
          :key="asset.id"
          type="button"
          class="asset-item"
          :aria-pressed="asset.id === equipment"
          @click="choose(asset.id)"
        >
          {{ assetName(asset) }} <ArrowRight :size="14" />
        </button>
        <p v-if="!equipmentList.length" class="small muted">{{ t('Listelenecek ekipman yok.') }}</p>
      </div>
    </section>
    <div class="stack">
      <form class="panel panel-pad form-fields" @submit.prevent="filter">
        <label>{{ t('Geçerli olduğu an (UTC)') }} <input v-model="at" type="datetime-local" /></label>
        <label>{{ t('Bilindiği an (UTC)') }} <input v-model="knownAt" type="datetime-local" /></label>
        <button class="primary" type="submit"><Search :size="14" />{{ t('Eşlemeyi bul') }}</button>
      </form>
      <p v-if="result.loading.value" class="notice" role="status">{{ t('Sözlük yükleniyor…') }}</p>
      <p v-else-if="result.error.value" class="notice error" role="alert">{{ t(result.error.value) }}</p>
      <template v-else-if="result.data.value">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h2>{{ t('Sinyal tanımları') }}</h2>
              <p>
                {{ t('Sinyalin anlamı, türü ve normal çalışma aralığı. Normal aralık alarm eşiği değildir.') }}
              </p>
            </div>
          </div>
          <div
            v-if="result.data.value.dictionary.signals?.length"
            class="table-wrap"
            tabindex="0"
            :aria-label="t('Sinyal tanımları')"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">{{ t('Sinyal') }}</th>
                  <th scope="col">{{ t('Anlamı') }}</th>
                  <th scope="col">{{ t('Tür') }}</th>
                  <th scope="col">{{ t('Normal aralık') }}</th>
                  <th scope="col">{{ t('Revizyon') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in result.data.value.dictionary.signals" :key="row.signal + ':' + row.revision">
                  <td>
                    <code>{{ row.signal }}</code>
                  </td>
                  <td>
                    {{ language === 'tr' ? row.description_tr : row.description_en
                    }}<br v-if="row.derivation || row.states" /><span v-if="row.derivation" class="muted">{{
                      row.derivation
                    }}</span
                    ><span v-if="row.states" class="muted">{{ codes(row.states) }}</span>
                  </td>
                  <td>{{ kindLabel(row.kind) }}</td>
                  <td>{{ range(row) }}</td>
                  <td>
                    {{ row.revision }}<br /><span class="muted">{{ utc(row.recorded_at) }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="empty">{{ t('Bu ekipman için sinyal tanımı yok.') }}</p>
        </section>
        <section class="panel">
          <div class="panel-head">
            <div>
              <h2>{{ assetName(result.data.value.asset) }}</h2>
              <p>{{ result.data.value.asset.id }} {{ t('· Sensör revizyonları') }}</p>
            </div>
          </div>
          <div
            v-if="result.data.value.dictionary.sensors.length"
            class="table-wrap"
            tabindex="0"
            :aria-label="t('Sensör eşlemeleri')"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">{{ t('Sinyal / kaynak') }}</th>
                  <th scope="col">{{ t('Sensör') }}</th>
                  <th scope="col">{{ t('Birim / dönüşüm') }}</th>
                  <th scope="col">{{ t('Geçerlilik (UTC)') }}</th>
                  <th scope="col">{{ t('Revizyon') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="row in result.data.value.dictionary.sensors"
                  :key="[row.signal, row.source, row.revision].join(':')"
                >
                  <td>
                    {{ signalLabel(row.signal) }}<br /><span class="muted">{{
                      sourceLabel(row.source)
                    }}</span>
                  </td>
                  <td>
                    <code>{{ row.sensor_id }}</code>
                  </td>
                  <td>
                    {{ row.unit }}<br /><span class="muted">×{{ row.scale }} + {{ row.offset_value }}</span>
                  </td>
                  <td>
                    {{ utc(row.valid_from) }} → {{ row.valid_until ? utc(row.valid_until) : t('Açık') }}
                  </td>
                  <td>
                    {{ row.revision }}<br /><span class="muted">{{ utc(row.recorded_at) }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="empty">{{ t('Seçilen zamanda sensör eşlemesi yok.') }}</p>
        </section>
        <section class="panel">
          <div class="panel-head">
            <h2>{{ t('KPI sözlüğü') }}</h2>
          </div>
          <div
            v-if="result.data.value.dictionary.kpis.length"
            class="table-wrap"
            tabindex="0"
            :aria-label="t('KPI sözlüğü')"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">KPI</th>
                  <th scope="col">{{ t('Formül') }}</th>
                  <th scope="col">{{ t('Birim') }}</th>
                  <th scope="col">{{ t('Sahibi') }}</th>
                  <th scope="col">{{ t('Eksik veri') }}</th>
                  <th scope="col">{{ t('Revizyon') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in result.data.value.dictionary.kpis" :key="row.kpi_id + '-' + row.revision">
                  <td>{{ row.kpi_id }}</td>
                  <td>{{ row.formula }}</td>
                  <td>{{ row.unit }}</td>
                  <td>{{ row.owner }}</td>
                  <td>
                    {{
                      row.missing_behavior === 'Report valid coverage and exclude missing intervals'
                        ? t('Geçerli kapsamayı bildir ve eksik aralıkları dışarıda bırak')
                        : row.missing_behavior
                    }}
                  </td>
                  <td>{{ row.revision }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="empty">{{ t('KPI kaydı bulunamadı.') }}</p>
        </section>
      </template>
    </div>
  </div>
</template>
<style scoped>
.explorer-layout {
  grid-template-columns: minmax(185px, 0.75fr) minmax(0, 2.25fr);
  align-items: start;
}
.asset-item {
  justify-content: space-between;
  text-align: left;
}
.asset-item[aria-pressed='true'] {
  color: var(--accent);
  border-color: var(--tint-border);
}
@media (max-width: 680px) {
  .explorer-layout {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
