<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ClipboardPlus } from 'lucide-vue-next'
import { describeError, identity, request, utc } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { assetName } from '../navigation'
import { pollExplorer, refreshExplorer, statusName, type Catalog } from './model'
import AlarmForm, { type Assignment } from './AlarmForm.vue'
import Modal from './Modal.vue'
type Job = Assignment & {
  reason: string
  state: string
  requester: string
  approver: string
  assignee: string
  updated_at: string
  approval_delivery?: string
  assignment_delivery?: string
}
const props = defineProps<{ catalogs: Catalog[] }>()
const emit = defineEmits<{ count: [n: number] }>()
const route = useRoute(),
  router = useRouter(),
  ids = computed(() => props.catalogs.map((c) => c.site_id).join(','))
const listing = useLoad(async (signal) =>
  Promise.all(
    (ids.value ? ids.value.split(',') : []).map(async (site) => {
      const data = await request<{ items: Job[]; requestable_units: string[] }>(
        '/explorer/requests',
        'GET',
        undefined,
        signal,
        site,
      )
      return { site, ...data }
    }),
  ),
)
pollExplorer(listing.refresh, () => listing.loading.value)
const jobs = computed(
  () =>
    listing.data.value
      ?.flatMap((group) => group.items.map((j) => ({ ...j, site_id: group.site })))
      .sort((a, b) => b.updated_at.localeCompare(a.updated_at)) || [],
)
watch(
  () => jobs.value.length,
  (n) => emit('count', n),
  { immediate: true },
)
const routes = computed(() => listing.data.value?.filter((g) => g.requestable_units.length) || [])
const selected = ref(''),
  form = ref(false),
  job = ref<Job>(),
  unit = ref(''),
  chosen = ref<string[]>([]),
  name = ref(''),
  reason = ref(''),
  error = ref(''),
  busy = ref(false)
const token = ref(''),
  requestId = ref('')
watch(
  () => [route.query.request, route.hash],
  () => {
    const candidate = new URLSearchParams(route.hash.slice(1)).get('approval')
    if (candidate && typeof route.query.request === 'string') {
      token.value = candidate
      requestId.value = route.query.request
    }
  },
  { immediate: true },
)
const catalog = computed(() => props.catalogs.find((c) => c.site_id === selected.value))
const units = computed(
  () =>
    catalog.value?.assets.filter(
      (a) =>
        routes.value.find((g) => g.site === selected.value)?.requestable_units.includes(a.id) &&
        catalog.value?.tags.some((r) => r.active && r.equipment_id === a.id),
    ) || [],
)
const tags = computed(
  () => catalog.value?.tags.filter((r) => r.active && r.equipment_id === unit.value) || [],
)
watch(selected, () => {
  unit.value = units.value[0]?.id || ''
  chosen.value = []
})
watch(unit, () => {
  chosen.value = []
})
let attempt = ''
function open() {
  selected.value = routes.value[0]?.site || ''
  unit.value = units.value[0]?.id || ''
  chosen.value = []
  name.value = ''
  reason.value = ''
  error.value = ''
  attempt = crypto.randomUUID()
  form.value = true
}
async function send() {
  busy.value = true
  error.value = ''
  try {
    await request(
      '/explorer/requests',
      'POST',
      {
        id: attempt,
        equipment_id: unit.value,
        name: name.value,
        reason: reason.value,
        tag_ids: chosen.value,
      },
      undefined,
      selected.value,
    )
    form.value = false
    refreshExplorer()
  } catch (cause) {
    error.value = t(describeError(cause))
  } finally {
    busy.value = false
  }
}
async function decide(row: Job, decision: 'approve' | 'reject') {
  busy.value = true
  error.value = ''
  try {
    await request(
      '/explorer/requests/' + row.id + '/decision',
      'POST',
      { decision, token: token.value },
      undefined,
      row.site_id,
    )
    token.value = ''
    await router.replace({ path: route.path, query: route.query, hash: '' })
    refreshExplorer()
  } catch (cause) {
    error.value = t(describeError(cause))
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <section class="exp-panel">
    <div class="exp-panel-heading">
      <div>
        <h2>{{ t('Alarm talepleri') }}</h2>
        <span class="exp-count">{{ jobs.length }}</span>
      </div>
      <button type="button" class="primary" :disabled="!routes.length" @click="open">
        <ClipboardPlus :size="15" />{{ t('Yeni talep') }}
      </button>
    </div>
    <p v-if="!routes.length && !listing.loading.value && !listing.error.value" class="exp-note">
      {{
        t(
          'Talep açılabilen bir ünite için Yönetim → Explorer bölümünde onay sorumluları ve talep rolleri tanımlanmalıdır.',
        )
      }}
    </p>
    <p v-if="listing.error.value || (error && !form)" role="alert" class="notice error">
      {{ t(listing.error.value || error) }}
    </p>
    <p v-if="listing.loading.value && !listing.data.value" class="exp-note" role="status">
      {{ t('Yükleniyor…') }}
    </p>
    <div v-else class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>{{ t('Talep') }}</th>
            <th>{{ t('Tesis') }} / {{ t('Ünite') }}</th>
            <th>{{ t('Talep sahibi') }}</th>
            <th>{{ t('Onaylayan') }}</th>
            <th>{{ t('Sorumlu') }}</th>
            <th>{{ t('Durum') }}</th>
            <th>{{ t('E-posta') }}</th>
            <th>{{ t('İşlem') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in jobs" :key="r.id" :class="{ picked: r.id === route.query.request }">
            <td>
              <strong>{{ r.name }}</strong
              ><small>{{ r.reason }}</small>
            </td>
            <td>
              {{ catalogs.find((c) => c.site_id === r.site_id)?.plant }}<small>{{ r.equipment_id }}</small>
            </td>
            <td>{{ r.requester }}</td>
            <td>{{ r.approver }}</td>
            <td>{{ r.assignee }}</td>
            <td>
              {{ statusName(r.state) }}<small>{{ utc(r.updated_at) }}</small>
            </td>
            <td>{{ statusName(r.assignment_delivery || r.approval_delivery) }}</td>
            <td>
              <template v-if="r.state === 'pending' && r.approver === identity?.subject">
                <template v-if="r.id === requestId && token"
                  ><button type="button" class="primary" :disabled="busy" @click="decide(r, 'approve')">
                    {{ t('Onayla ve ata') }}</button
                  ><button type="button" :disabled="busy" @click="decide(r, 'reject')">{{ t('Reddet') }}</button></template
                >
                <span v-else>{{ t('Onay e-postasındaki bağlantıyı açın.') }}</span></template
              >
              <button type="button"
                v-if="
                  r.state === 'assigned' &&
                  r.assignee === identity?.subject &&
                  catalogs.find((c) => c.site_id === r.site_id)?.roles.includes('editor')
                "
                @click="job = r"
              >
                {{ t('Alarmı tanımla') }}
              </button>
            </td>
          </tr>
          <tr v-if="!jobs.length">
            <td colspan="8" class="empty">{{ t('Alarm talebi yok.') }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <Modal v-if="form" :title="t('Yeni alarm talebi')" @close="!busy && (form = false)"
      ><form class="exp-form" @submit.prevent="send">
        <label
          >{{ t('Veritabanı')
          }}<select v-model="selected">
            <option v-for="g in routes" :key="g.site" :value="g.site">
              {{ catalogs.find((c) => c.site_id === g.site)?.plant }}
            </option>
          </select></label
        >
        <label
          >{{ t('Ünite')
          }}<select v-model="unit" required>
            <option v-for="a in units" :key="a.id" :value="a.id">{{ assetName(a) }}</option>
          </select></label
        >
        <label>{{ t('Alarm adı') }}<input v-model="name" maxlength="160" required /></label
        ><label>{{ t('Talep gerekçesi') }}<textarea v-model="reason" maxlength="2000" required /></label>
        <fieldset>
          <legend>{{ t('İlişkili tagler') }}</legend>
          <label v-for="r in tags" :key="r.id" class="exp-check"
            ><input v-model="chosen" type="checkbox" :value="r.id" />{{ r.name }} · {{ r.source }}</label
          >
        </fieldset>
        <p v-if="error" role="alert" class="notice error">{{ error }}</p>
        <footer>
          <button class="primary" type="submit" :disabled="busy || !chosen.length">
            {{ t('Onaya gönder') }}
          </button>
        </footer>
      </form></Modal
    >
    <AlarmForm
      v-if="job"
      :catalogs="catalogs.filter((c) => c.site_id === job?.site_id)"
      :job="job"
      @close="job = undefined"
      @done="job = undefined"
    />
  </section>
</template>
