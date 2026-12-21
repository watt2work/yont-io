<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ArrowLeft, Cpu, Play, Save } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import { describeError, number, request, utc } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { money, type Detail, type Run } from './model'
import './feedback.css'
type Policy = {
  model_id: string
  template: string
  input_price: string | null
  output_price: string | null
  currency: string
  target_hours: number
  revision: number
}
const props = defineProps<{ site: string; admin: boolean }>()
const route = useRoute()
const id = computed(() => (typeof route.query.feedback === 'string' ? route.query.feedback : ''))
const policy = useLoad((signal) =>
  request<Policy>('/admin/development/feedback-policy', 'GET', undefined, signal, props.site),
)
const settings = ref<Policy>(),
  busy = ref(false),
  error = ref(''),
  message = ref('')
watch(
  () => policy.data.value,
  (v) => {
    if (v) settings.value = { ...v }
  },
)
const item = useLoad((signal) =>
  id.value
    ? request<Detail>('/feedback/' + id.value, 'GET', undefined, signal, props.site)
    : Promise.resolve(undefined),
)
const runs = useLoad((signal) =>
  id.value
    ? request<{ items: Run[] }>('/feedback/' + id.value + '/runs', 'GET', undefined, signal, props.site)
    : Promise.resolve(undefined),
)
let timer: number | undefined
watch(
  () => runs.data.value,
  (v) => {
    window.clearTimeout(timer)
    if (v?.items.some((r) => r.status === 'started')) timer = window.setTimeout(runs.refresh, 1700)
  },
)
onBeforeUnmount(() => window.clearTimeout(timer))
async function save() {
  if (!settings.value || busy.value) return
  error.value = ''
  message.value = ''
  busy.value = true
  const p = settings.value
  try {
    settings.value = await request<Policy>(
      '/admin/development/feedback-policy',
      'PUT',
      {
        ...p,
        input_price: p.input_price === '' ? null : p.input_price,
        output_price: p.output_price === '' ? null : p.output_price,
      },
      undefined,
      props.site,
    )
    message.value = 'Ayarlar kaydedildi.'
    runs.refresh()
  } catch (cause) {
    error.value = describeError(cause)
  } finally {
    busy.value = false
  }
}
async function start() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await request('/feedback/' + id.value + '/fde', 'POST', undefined, undefined, props.site)
    runs.refresh()
  } catch (cause) {
    error.value = describeError(cause)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <StateNotice variant="error"
    v-if="error || item.error.value || policy.error.value || runs.error.value"
  >
    {{ t(error || item.error.value || policy.error.value || runs.error.value) }}
  </StateNotice>
  <StateNotice variant="success" v-if="message">{{ t(message) }}</StateNotice>
  <section v-if="id && item.data.value" class="panel fb-development">
    <div class="panel-head">
      <div>
        <RouterLink :to="{ name: 'feedback', query: { site: props.site, item: id } }"
          ><ArrowLeft :size="13" /> {{ t('Geri bildirime dön') }}</RouterLink
        >
        <h2>{{ item.data.value.title }}</h2>
      </div>
      <Button variant="primary"
        v-if="admin"
        :disabled="busy || runs.data.value?.items.some((r) => r.status === 'started')"
        @click="start"
      >
        <Play :size="15" /> {{ t('FDE çalışmasını başlat') }}
      </Button>
    </div>
    <p v-if="!runs.loading.value && !runs.data.value?.items.length" class="empty">
      {{ t('Henüz FDE çalışması yok.') }}
    </p>
    <article v-for="run in runs.data.value?.items" :key="run.id" class="fb-run">
      <header>
        <Cpu :size="17" /><strong>{{
          t(run.status === 'completed' ? 'Tamamlandı' : run.status === 'failed' ? 'Başarısız' : 'Çalışıyor')
        }}</strong
        ><span>{{ run.model_id }}</span
        ><time>{{ utc(run.started_at) }} UTC</time>
      </header>
      <StateNotice variant="error" v-if="run.error">{{ t(run.error) }}</StateNotice>
      <details>
        <summary>{{ t('Talebe özel prompt') }}</summary>
        <pre>{{ run.prompt }}</pre>
      </details>
      <details v-if="run.plan" open>
        <summary>{{ t('Çözüm planı') }}</summary>
        <pre>{{ run.plan }}</pre>
      </details>
      <details v-if="run.code" open>
        <summary>{{ t('Üretilen kod') }}</summary>
        <pre>{{ run.code }}</pre>
      </details>
      <div v-if="run.usage.length" class="table-wrap">
        <table>
          <caption>
            {{
              t('Token kullanımı')
            }}
          </caption>
          <thead>
            <tr>
              <th>{{ t('Aşama') }}</th>
              <th>{{ t('Giriş tokenları') }}</th>
              <th>{{ t('Çıkış tokenları') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(u, i) in run.usage" :key="i">
              <td>{{ t(u.stage === 'plan' ? 'Çözüm planı' : 'Üretilen kod') }}</td>
              <td>{{ number(u.input_tokens) }}</td>
              <td>{{ number(u.output_tokens) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p>
        {{ t('Maliyet') }} ·
        <strong>{{
          run.cost == null || !run.currency ? t('Maliyet bekleniyor') : money(run.cost, run.currency)
        }}</strong>
        <small v-if="run.input_price != null && run.output_price != null"
          >{{ t('Bir milyon token başına giriş / çıkış') }} · {{ run.input_price }} / {{ run.output_price }}
          {{ run.currency }}</small
        >
      </p>
    </article>
  </section>
  <section v-if="settings" class="panel">
    <div class="panel-head">
      <div>
        <h2>{{ t('Geri bildirim karşılama promptu') }}</h2>
        <p>{{ settings.model_id }}</p>
      </div>
    </div>
    <form class="panel-pad form-fields" @submit.prevent="save">
      <label class="wide"
        >{{ t('Prompt şablonu')
        }}<textarea v-model="settings.template" required maxlength="4000" rows="4" :readonly="!admin" />
      </label>
      <label
        >{{ t('Giriş fiyatı / 1M token')
        }}<input
          v-model="settings.input_price"
          type="number"
          min="0"
          step="0.000001"
          :required="settings.output_price != null && settings.output_price !== ''"
          :readonly="!admin"
      /></label>
      <label
        >{{ t('Çıkış fiyatı / 1M token')
        }}<input
          v-model="settings.output_price"
          type="number"
          min="0"
          step="0.000001"
          :required="settings.input_price != null && settings.input_price !== ''"
          :readonly="!admin"
      /></label>
      <label
        >{{ t('Para birimi')
        }}<input v-model="settings.currency" required pattern="[A-Z]{3}" maxlength="3" :readonly="!admin"
      /></label>
      <label
        >{{ t('Teslim hedefi (saat)')
        }}<input
          v-model.number="settings.target_hours"
          type="number"
          min="1"
          max="87600"
          required
          :readonly="!admin"
      /></label>
      <p class="wide muted small">
        {{
          t(
            'Fiyatı eksik çalışmalar ilk tanımlanan tarifeyi kullanır. Önceden fiyatlandırılmış çalışmalar kendi tarifesini korur.',
          )
        }}
      </p>
      <Button variant="primary" v-if="admin" type="submit" :disabled="busy">
        <Save :size="15" />{{ t('Ayarları kaydet') }}
      </Button>
    </form>
  </section>
</template>
