<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Mail, Plus, Pause, Play } from 'lucide-vue-next'
import { request, describeError, utc } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { base, tr, categoryLabel, type Filters, type Site } from './model'
const props = defineProps<{ sites: Site[]; filters: (site: string) => Filters }>()
const selected = ref(''),
  name = ref(''),
  recipient = ref(''),
  frequency = ref('daily'),
  lookback = ref(24),
  busy = ref(false),
  error = ref(''),
  status = ref('')
watch(
  () => props.sites.map((s) => s.id).join('/'),
  () => {
    if (props.sites.length < 2) selected.value = props.sites[0]?.id || ''
    else if (!props.sites.some((s) => s.id === selected.value)) selected.value = '*'
  },
  { immediate: true },
)
type Report = {
  id: string
  name: string
  recipient: string
  frequency: string
  lookback_hours: number
  filters: Filters
  enabled: boolean
  next_at: string
  delivery: string | null
}
const plants = computed(() => props.sites.filter((s) => selected.value === '*' || s.id === selected.value))
const result = useLoad((signal) =>
  Promise.all(
    plants.value.map(async (site) => {
      try {
        const data = await request<{ items: Report[] }>(base + '/reports', 'GET', undefined, signal, site.id)
        return { site, items: data.items, error: '' }
      } catch (e) {
        return { site, items: [], error: describeError(e) }
      }
    }),
  ),
)
const plans = computed(() =>
  (result.data.value || []).flatMap(({ site, items }) => items.map((r) => ({ ...r, site }))),
)
const unavailable = computed(() => (result.data.value || []).filter((group) => group.error))
const filterInfo = (f: Filters) =>
  [
    categoryLabel(f.category),
    tr(
      f.covers === 'overlap' ? 'Live in range' : 'Started in range',
      f.covers === 'overlap' ? 'Aralıkta etkin' : 'Aralıkta başlayan',
    ),
    f.equipment,
    f.search,
    f.rules?.length ? tr('Selected rules', 'Seçili kurallar') : '',
  ]
    .filter(Boolean)
    .join(' · ')
const applied = computed(() =>
  [...new Set(plants.value.map((s) => filterInfo(props.filters(s.id))))].join(' / '),
)
const frequencies = {
  hourly: ['Hourly', 'Saatlik'],
  daily: ['Daily', 'Günlük'],
  weekly: ['Weekly', 'Haftalık'],
} as const
let attempt: { key: string; ids: Map<string, string> } | undefined
async function save() {
  if (busy.value || !plants.value.length) return
  error.value = ''
  status.value = ''
  busy.value = true
  const requests = plants.value.map((site) => ({
    site,
    body: {
      name: name.value.trim(),
      recipient: recipient.value.trim(),
      frequency: frequency.value,
      lookback_hours: lookback.value,
      filters: props.filters(site.id),
    },
  }))
  const key = JSON.stringify(requests.map(({ site, body }) => [site.id, body]))
  if (attempt?.key !== key)
    attempt = { key, ids: new Map(requests.map(({ site }) => [site.id, crypto.randomUUID()])) }
  const ids = attempt.ids
  try {
    const responses = await Promise.allSettled(
      requests.map(({ site, body }) =>
        request(base + '/reports', 'POST', { ...body, id: ids.get(site.id) }, undefined, site.id),
      ),
    )
    const errors = responses.flatMap((outcome, i) =>
      outcome.status === 'rejected' ? [requests[i].site.name + ' · ' + t(describeError(outcome.reason))] : [],
    )
    result.refresh()
    if (errors.length) {
      error.value = errors.join(' / ')
      return
    }
    attempt = undefined
    name.value = ''
    recipient.value = ''
    status.value = tr('Report scheduled.', 'Rapor planlandı.')
  } catch (e) {
    error.value = describeError(e)
  } finally {
    busy.value = false
  }
}
async function toggle(r: Report & { site: Site }) {
  busy.value = true
  error.value = ''
  status.value = ''
  try {
    await request(base + '/reports/' + r.id, 'PATCH', { enabled: !r.enabled }, undefined, r.site.id)
    result.refresh()
  } catch (e) {
    error.value = describeError(e)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <section class="panel ev-secondary">
    <h2><Mail :size="18" />{{ tr('Scheduled reports', 'Zamanlanmış raporlar') }}</h2>
    <form class="ev-report-form" @submit.prevent="save">
      <label
        >{{ tr('Report plants', 'Rapor tesisleri')
        }}<select v-model="selected" required>
          <option v-if="sites.length > 1" value="*">
            {{ tr('All selected plants', 'Seçili tesislerin tümü') }}
          </option>
          <option v-for="s in sites" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select></label
      >
      <label>{{ tr('Report name', 'Rapor adı') }}<input v-model="name" required maxlength="120" /></label>
      <label
        >{{ tr('Recipient email', 'Alıcı e-postası')
        }}<input v-model="recipient" type="email" required maxlength="240"
      /></label>
      <label
        >{{ tr('Frequency', 'Sıklık')
        }}<select v-model="frequency">
          <option v-for="(v, k) in frequencies" :key="k" :value="k">{{ tr(v[0], v[1]) }}</option>
        </select></label
      >
      <label
        >{{ tr('Lookback (hours)', 'Geriye dönük süre (saat)')
        }}<input v-model.number="lookback" type="number" required min="1" max="8760"
      /></label>
      <button type="submit" class="primary" :disabled="busy || !selected">
        <Plus :size="15" />{{ tr('Schedule report', 'Rapor planla') }}
      </button>
    </form>
    <p class="ev-hint">
      {{ tr('Filters saved with this report', 'Raporla kaydedilecek filtreler') }} · {{ applied }}
      <span v-if="plants.length > 1">
        · {{ tr('Each plant sends its own CSV.', 'Her tesis kendi CSV dosyasını gönderir.') }}</span
      >
    </p>
    <p v-if="status" role="status">{{ status }}</p>
    <p v-if="error || result.error.value" class="notice error" role="alert">
      {{ t(error || result.error.value) }}
    </p>
    <p v-for="u in unavailable" :key="u.site.id" class="notice error" role="alert">
      {{ u.site.name }} · {{ t(u.error) }}
    </p>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>{{ tr('Report', 'Rapor') }}</th>
            <th>{{ tr('Plant', 'Tesis') }}</th>
            <th>{{ tr('Recipient', 'Alıcı') }}</th>
            <th>{{ tr('Frequency', 'Sıklık') }}</th>
            <th>{{ tr('Filters', 'Filtreler') }}</th>
            <th>{{ tr('Next run', 'Sonraki çalışma') }} UTC</th>
            <th>{{ tr('Last delivery', 'Son teslim') }}</th>
            <th>{{ tr('Schedule', 'Zamanlama') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in plans" :key="r.site.id + '/' + r.id">
            <td>{{ r.name }}</td>
            <td>{{ r.site.name }}</td>
            <td>{{ r.recipient }}</td>
            <td>
              {{ tr(...(frequencies[r.frequency as keyof typeof frequencies] as [string, string])) }} ·
              {{ r.lookback_hours }} h
            </td>
            <td>{{ filterInfo(r.filters) }}</td>
            <td>{{ r.enabled ? utc(r.next_at) : '—' }}</td>
            <td>{{ r.delivery || '—' }}</td>
            <td>
              <button type="button" :disabled="busy" @click="toggle(r)">
                <component :is="r.enabled ? Pause : Play" :size="13" />{{
                  r.enabled ? tr('Pause', 'Duraklat') : tr('Resume', 'Sürdür')
                }}
              </button>
            </td>
          </tr>
          <tr v-if="!plans.length && !unavailable.length">
            <td colspan="8" class="empty">
              {{
                result.loading.value
                  ? tr('Loading…', 'Yükleniyor…')
                  : tr(
                      'No scheduled reports for the selected plants.',
                      'Seçili tesislerde zamanlanmış rapor yok.',
                    )
              }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
