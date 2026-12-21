<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { computed, reactive, ref, watch } from 'vue'
import { t } from '../i18n'
import { identity } from '../api'
import { modules } from '../navigation'
import { heading, useAdmin, type Row } from './ui'
import Grid from './Grid.vue'
const props = defineProps<{ site: string; admin: boolean }>()
type Board = { feedback: Row[]; sessions: Row[]; assignments: Row[]; engineers: string[] }
const { result, save, problem, notice, busy } = useAdmin<Board>(
  () => '/admin/development/board',
  () => props.site,
)
const data = result.data,
  view = ref('brief'),
  selected = ref<string[]>([]),
  module = ref(''),
  subject = ref(''),
  tool = ref('codex'),
  open = ref<Row>()
const choices = computed(() => [
  ...new Set([
    'general',
    'admin',
    ...modules.map((m) => m.id),
    ...(data.value?.feedback || []).map((r) => String(r.module)),
    ...(data.value?.assignments || []).map((r) => String(r.module)),
  ]),
])
const assignee = computed(() => data.value?.assignments.find((r) => r.module === module.value)?.subject)
watch(module, () => {
  selected.value = []
})
const measure = reactive({
  module: '',
  model: '',
  input_tokens: '',
  output_tokens: '',
  ai_seconds: '',
  added: '',
  removed: '',
  billing: 'subscription',
  status: 'completed',
})
function edit(r: Row) {
  open.value = r
  Object.assign(measure, {
    module: r.module || 'general',
    model: r.model || '',
    billing: r.billing || (r.tool === 'local' ? 'local' : 'subscription'),
    status: r.status === 'started' ? 'completed' : r.status,
  })
  for (const k of ['input_tokens', 'output_tokens', 'ai_seconds', 'added', 'removed'] as const)
    measure[k] = r[k] == null ? '' : String(r[k])
}
function record() {
  const body: Row = { ...measure, model: measure.model || null }
  for (const k of ['input_tokens', 'output_tokens', 'ai_seconds', 'added', 'removed'] as const)
    body[k] = measure[k] === '' ? null : Number(measure[k])
  if (open.value)
    void save('/admin/development/sessions/' + open.value.id + '/measure', 'PUT', body, () => {
      open.value = undefined
    })
}
function start() {
  void save(
    '/admin/development/batches',
    'POST',
    { module: module.value, subject: assignee.value, tool: tool.value, feedback_ids: selected.value },
    () => {
      selected.value = []
      view.value = 'wip'
    },
  )
}
function selectView(next: string) {
  view.value = next
  open.value = undefined
}
</script>
<template>
  <div class="adm-work">
    <StateNotice variant="error" v-if="problem">{{ t(problem) }}</StateNotice>
    <StateNotice variant="success" v-if="notice">{{ t(notice) }}</StateNotice>
    <section v-if="data" class="panel">
      <header class="adm-head">
        <h3>{{ t('FDE çalışma alanı') }}</h3>
        <div class="adm-segment">
          <button type="button"
            v-for="(name, k) in {
              brief: 'YZ oturum promptu',
              wip: 'Devam eden işler',
              done: 'Tamamlanan oturumlar',
              failed: 'Başarısız oturumlar',
              fde: 'Modül FDE',
            }"
            :key="k"
            :aria-pressed="k === view"
            @click="selectView(k)"
          >
            {{ t(name) }}
          </button>
        </div>
      </header>
      <template v-if="view === 'fde'"
        ><Grid :rows="data.assignments" :fields="['module', 'subject']" :title="t('Modül FDE')" />
        <form
          v-if="admin"
          class="adm-form"
          @submit.prevent="save('/admin/development/module-fde', 'PUT', { module, subject })"
        >
          <label
            >{{ t('Modül')
            }}<select :aria-label="t('Modül')" v-model="module" required>
              <option value="">—</option>
              <option v-for="m in choices" :key="m">{{ m }}</option>
            </select></label
          ><label
            >FDE<select v-model="subject" required>
              <option value="">—</option>
              <option v-for="s in data.engineers" :key="s">{{ s }}</option>
            </select></label
          ><Button variant="primary" type="submit" :disabled="busy">{{ t('Ata') }}</Button>
        </form></template
      >
      <form v-else-if="view === 'brief'" class="adm-form" @submit.prevent="start">
        <label
          >{{ t('Modül')
          }}<select :aria-label="t('Modül')" v-model="module" required>
            <option value="">—</option>
            <option v-for="m in choices" :key="m">{{ m }}</option>
          </select></label
        ><label
          >FDE<output>{{ assignee || t('Atanmamış') }}</output></label
        >
        <label
          >{{ t('Araç')
          }}<select v-model="tool">
            <option value="codex">Codex</option>
            <option value="claude">Claude</option>
            <option value="local">{{ t('Yerel') }}</option>
          </select></label
        >
        <fieldset class="wide">
          <legend>{{ t('Geri bildirimler') }} · {{ selected.length }}/4</legend>
          <label
            v-for="i in data.feedback.filter((r) => r.module === module)"
            :key="String(i.id)"
            class="check"
            ><input
              v-model="selected"
              type="checkbox"
              :value="i.id"
              :disabled="!assignee || (selected.length >= 4 && !selected.includes(String(i.id)))"
            />{{ i.title }}</label
          >
          <p v-if="!data.feedback.some((r) => r.module === module)" class="adm-note">
            {{ t('Bu seçim için kayıt yok.') }}
          </p>
        </fieldset>
        <Button variant="primary" type="submit" :disabled="busy || !assignee || !selected.length">
          {{ t('Oturum promptu oluştur') }}
        </Button>
      </form>
      <template v-else
        ><Grid
          :rows="
            data.sessions.filter((r) => r.status === ({wip: 'started', done: 'completed', failed: 'failed'} as Record<string,string>)[view])
          "
          :fields="['task', 'module', 'owner', 'status', 'started_at', 'finished_at']"
          :title="t(view === 'wip' ? 'Devam eden işler' : view === 'done' ? 'Tamamlanan oturumlar' : 'Başarısız oturumlar')"
          ><template #action="{ row }"
            ><Button size="sm" @click="edit(row)">{{ t('Oturum ayrıntısı') }}</Button></template
          ></Grid
        >
        <div v-if="open" class="inset">
          <h3>{{ open.task }}</h3>
          <details v-if="open.prompt" open>
            <summary>{{ t('YZ oturum promptu') }}</summary>
            <pre class="adm-pre">{{ open.prompt }}</pre>
          </details>
          <form v-if="!open.model_id && (admin || open.owner === identity?.subject)" class="adm-form" @submit.prevent="record">
            <label
              >{{ t('Modül') }}<input v-model="measure.module" required :readonly="!!open.prompt" /></label
            ><label>{{ t('Model') }}<input v-model="measure.model" maxlength="140" /></label
            ><label
              v-for="k in ['input_tokens', 'output_tokens', 'ai_seconds', 'added', 'removed'] as const"
              :key="k"
              >{{ k === 'ai_seconds' ? t('YZ süresi (sn)') : heading(k)
              }}<input v-model="measure[k]" type="number" min="0" :step="k === 'ai_seconds' ? 'any' : '1'"
            /></label>
            <label
              >{{ t('Faturalandırma')
              }}<select v-model="measure.billing">
                <option value="api">API</option>
                <option value="subscription">{{ t('Abonelik') }}</option>
                <option value="local">{{ t('Yerel') }}</option>
              </select></label
            ><label
              >{{ t('Durum')
              }}<select v-model="measure.status">
                <option value="started">{{ t('Başladı') }}</option>
                <option value="completed">{{ t('Tamamlandı') }}</option>
                <option value="failed">{{ t('Başarısız') }}</option>
              </select></label
            ><Button variant="primary" type="submit" :disabled="busy">{{ t('Kaydet') }}</Button>
          </form>
        </div></template
      >
    </section>
  </div>
</template>
