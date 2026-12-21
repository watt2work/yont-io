<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowDown, ArrowUp } from 'lucide-vue-next'
import { assetList, describeError, identity, request } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { assetName, roleLabel } from '../navigation'
import { label, overviewColumns, overviewHeading, type OverviewCaptions, type Site } from './model'
import './explorer.css'
const props = defineProps<{ sites: Site[] }>()
const canColumns = computed(() => identity.value?.roles.includes('admin'))
const prefs = useLoad(async (signal) =>
  canColumns.value
    ? request<{ columns: string[]; captions?: OverviewCaptions; revision: number }>(
        '/session/explorer-columns',
        'GET',
        undefined,
        signal,
      )
    : undefined,
)
const cols = ref<string[]>([]),
  revision = ref(0),
  error = ref(''),
  notice = ref(''),
  busy = ref(false)
const captionField = ref('technology')
const captions = ref<OverviewCaptions>({})
watch(
  () => prefs.data.value,
  (data) => {
    if (data) {
      cols.value = data.columns
      captions.value = Object.fromEntries(
        overviewColumns.map((key) => [key, { tr: '', en: '', ...data.captions?.[key] }]),
      )
      revision.value = data.revision
    }
  },
)
function move(index: number, n: number) {
  const copy = cols.value.slice()
  copy.splice(index + n, 0, ...copy.splice(index, 1))
  cols.value = copy
}
async function saveColumns() {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const result = await request<{ revision: number }>('/session/explorer-columns', 'PUT', {
      columns: cols.value,
      captions: captions.value,
      revision: revision.value,
    })
    revision.value = result.revision
    notice.value = 'Kaydedildi.'
  } catch (cause) {
    error.value = describeError(cause)
  } finally {
    busy.value = false
  }
}
type Route = {
  equipment_id: string
  approver: string
  approver_email: string
  assignee: string
  assignee_email: string
  requester_roles: string[]
  revision: number
}
const roles = ['operator', 'maintenance', 'analyst', 'author', 'fde', 'editor', 'admin']
const blank = (unit: string): Route => ({
  equipment_id: unit,
  approver: '',
  approver_email: '',
  assignee: '',
  assignee_email: '',
  requester_roles: ['operator', 'maintenance', 'editor', 'admin'],
  revision: 0,
})
const site = ref(''),
  unit = ref(''),
  form = ref<Route>(blank(''))
watch(
  () => props.sites.map((s) => s.id).join(','),
  () => {
    if (!props.sites.some((s) => s.id === site.value)) site.value = props.sites[0]?.id || ''
  },
  { immediate: true },
)
const routes = useLoad(async (signal) => {
  const id = site.value
  if (!id) return
  const [access, assets, me] = await Promise.all([
    request<{ routes: Route[]; people: { subject: string; display_name: string; roles: string[] }[] }>(
      '/explorer/routing',
      'GET',
      undefined,
      signal,
      id,
    ),
    assetList(id, signal),
    request<{ equipment_ids: string[] | null }>('/session', 'GET', undefined, signal, id),
  ])
  return { ...access, assets: assets.assets.filter((a) => a.kind !== 'site'), all: me.equipment_ids == null }
})
watch(
  [() => routes.data.value, unit],
  ([data]) => {
    if (data && !data.all && !data.assets.some((a) => a.id === unit.value)) {
      unit.value = data.assets[0]?.id || ''
      return
    }
    const found = data?.routes.find((r) => r.equipment_id === unit.value)
    form.value = found ? { ...found, requester_roles: [...found.requester_roles] } : blank(unit.value)
  },
  { immediate: true },
)
async function saveRouting() {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await request('/explorer/routing', 'PUT', form.value, undefined, site.value)
    notice.value = 'Kaydedildi.'
    routes.refresh()
  } catch (cause) {
    error.value = describeError(cause)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div class="exp-admin">
    <section v-if="canColumns" class="exp-panel">
      <div class="exp-panel-heading">
        <h2>{{ t('Overview kolonları') }}</h2>
      </div>
      <div class="exp-form">
        <label
          v-for="(k, i) in [...cols, ...overviewColumns.filter((c) => !cols.includes(c))]"
          :key="k"
          class="exp-column-option"
        >
          <input
            v-model="cols"
            :aria-label="label(k)"
            type="checkbox"
            :value="k"
            :disabled="cols.length === 1 && cols[0] === k" />{{ label(k) }}
          <span v-if="cols.includes(k)"
            ><button
              type="button"
              class="exp-icon"
              :disabled="i === 0"
              :aria-label="t('Yukarı taşı') + ' · ' + label(k)"
              @click.prevent="move(i, -1)"
            >
              <ArrowUp :size="14" />
            </button>
            <button
              type="button"
              class="exp-icon"
              :disabled="i === cols.length - 1"
              :aria-label="t('Aşağı taşı') + ' · ' + label(k)"
              @click.prevent="move(i, 1)"
            >
              <ArrowDown :size="14" /></button></span
        ></label>
        <details v-if="captions[captionField]" class="exp-captions">
          <summary>{{ t('Kolon başlıkları') }}</summary>
          <div>
            <label
              >{{ t('Kolon')
              }}<select v-model="captionField">
                <option v-for="k in overviewColumns" :key="k" :value="k">{{ label(k) }}</option>
              </select></label
            >
            <label
              >{{ t('Türkçe başlık')
              }}<input
                v-model="captions[captionField].tr"
                :placeholder="overviewHeading(captionField, undefined, 'tr')"
                maxlength="48"
            /></label>
            <label
              >{{ t('İngilizce başlık')
              }}<input
                v-model="captions[captionField].en"
                :placeholder="overviewHeading(captionField, undefined, 'en')"
                maxlength="48"
            /></label>
          </div>
        </details>
        <button type="button" class="primary" :disabled="busy || !revision || !cols.length" @click="saveColumns">
          {{ t('Kolonları kaydet') }}
        </button>
      </div>
    </section>
    <section v-if="sites.length" class="exp-panel">
      <div class="exp-panel-heading">
        <h2>{{ t('Alarm onay hiyerarşisi') }}</h2>
      </div>
      <form class="exp-form" @submit.prevent="saveRouting">
        <label
          >{{ t('Tesis')
          }}<select v-model="site">
            <option v-for="s in sites" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select></label
        >
        <template v-if="routes.data.value"
          ><label
            >{{ t('Ünite')
            }}<select v-model="unit">
              <option v-if="routes.data.value.all" value="">{{ t('Tesis varsayılanı') }}</option>
              <option v-for="a in routes.data.value.assets" :key="a.id" :value="a.id">
                {{ assetName(a) }}
              </option>
            </select></label
          >
          <fieldset>
            <legend>{{ t('Talep açabilen roller') }}</legend>
            <div class="exp-role-list">
              <label v-for="r in roles" :key="r" class="exp-check"
                ><input v-model="form.requester_roles" type="checkbox" :value="r" />{{ roleLabel(r) }}</label
              >
            </div>
          </fieldset>
          <div class="exp-form-pair">
            <label
              >{{ t('Onaylayan')
              }}<select v-model="form.approver" required>
                <option disabled value="">—</option>
                <option v-for="p in routes.data.value.people" :key="p.subject" :value="p.subject">
                  {{ p.display_name }} · {{ p.subject }}
                </option>
              </select></label
            >
            <label
              >{{ t('Onay e-postası') }}<input v-model="form.approver_email" type="email" required
            /></label>
          </div>
          <div class="exp-form-pair">
            <label
              >{{ t('Sorumlu editör')
              }}<select v-model="form.assignee" required>
                <option disabled value="">—</option>
                <option
                  v-for="p in routes.data.value.people.filter((p) => p.roles.includes('editor'))"
                  :key="p.subject"
                  :value="p.subject"
                >
                  {{ p.display_name }} · {{ p.subject }}
                </option>
              </select></label
            >
            <label
              >{{ t('Görev e-postası') }}<input v-model="form.assignee_email" type="email" required
            /></label>
          </div>
          <button class="primary" :disabled="busy || !form.requester_roles.length" type="submit">
            {{ t('Onay düzenini kaydet') }}
          </button></template
        >
      </form>
    </section>
    <p v-if="error || routes.error.value || prefs.error.value" class="notice error" role="alert">
      {{ t(error || routes.error.value || prefs.error.value) }}
    </p>
    <p v-if="notice" role="status" class="notice">{{ t(notice) }}</p>
  </div>
</template>
