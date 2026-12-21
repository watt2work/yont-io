<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { t } from '../i18n'
import { request, describeError } from '../api'
import { cell, useAdmin, type Row } from './ui'
import { Pencil, RefreshCw, Trash2 } from 'lucide-vue-next'
import Grid from './Grid.vue'
import PageHeader from '../adminshell/PageHeader.vue'
import RowAction from '../adminshell/RowAction.vue'
import Pager from './Pager.vue'
import { Button, ConfirmDialog, StateNotice, useConfirm } from '../ui'
const confirm = useConfirm()
const props = defineProps<{ site: string }>()
const page = ref(1),
  view = ref('compose'),
  check = ref(''),
  probeBusy = ref(false),
  probeAt = ref('')
type Mail = {
  enabled: boolean
  configured: boolean
  history: Row[]
  templates: Row[]
  rules: Row[]
  pages: number
  page: number
}
const { result, save, error, busy, problem } = useAdmin<Mail>(
  () => '/admin/mail?page=' + page.value,
  () => props.site,
)
const data = result.data
const sent = ref(''),
  sendId = ref(crypto.randomUUID()),
  mode = ref('single'),
  compose = reactive({ addresses: '', subject: '', body: '', template: '' })
watch(
  () => [compose.addresses, compose.subject, compose.body],
  () => {
    sendId.value = crypto.randomUUID()
    sent.value = ''
  },
)
const addresses = computed(() => [
  ...new Set(
    compose.addresses
      .split(/[,;\s]+/)
      .map((a) => a.trim())
      .filter(Boolean),
  ),
])
const edit = ref(''),
  draft = reactive({
    id: '',
    name: '',
    subject: '',
    body: '',
    event: 'feedback.created',
    template_id: '',
    recipient: '',
    enabled: true,
  })
function start(kind: string, row?: Row) {
  edit.value = kind
  Object.assign(draft, {
    id: row?.id || crypto.randomUUID(),
    name: row?.name || '',
    subject: row?.subject || '',
    body: row?.body || '',
    event: row?.event || 'feedback.created',
    template_id: row?.template_id || '',
    recipient: row?.recipient || '',
    enabled: row?.enabled ?? true,
  })
}
function useTemplate() {
  const template = data.value?.templates.find((r) => r.id === compose.template)
  if (template)
    Object.assign(compose, {
      subject: String(template.subject).replaceAll('{site}', props.site),
      body: String(template.body).replaceAll('{site}', props.site),
    })
}
async function probe() {
  probeBusy.value = true
  error.value = ''
  try {
    const v = await request<{ state: string; at: string }>(
      '/admin/mail/status',
      'GET',
      undefined,
      undefined,
      props.site,
    )
    check.value = v.state
    probeAt.value = v.at
  } catch (e) {
    error.value = describeError(e)
  } finally {
    probeBusy.value = false
  }
}
function deliver() {
  const n = addresses.value.length
  if (!n || (mode.value === 'single' && n !== 1)) return
  confirm.ask({ title: t('{n} alıcı için teslim kuyruğu oluşturulsun mu?', { n }) }, () =>
    void save(
      '/admin/mail/messages',
      'POST',
      { id: sendId.value, recipients: addresses.value, subject: compose.subject, body: compose.body },
      () => {
        sent.value = t('{n} ileti kuyruğa alındı.', { n })
        view.value = 'history'
        page.value = 1
      },
    ),
  )
}
function submit() {
  const tpl = edit.value === 'templates'
  void save(
    '/admin/mail/' + edit.value + '/' + draft.id,
    'PUT',
    tpl
      ? { name: draft.name, subject: draft.subject, body: draft.body }
      : {
          event: draft.event,
          template_id: draft.template_id,
          recipient: draft.recipient,
          enabled: draft.enabled,
        },
    () => (edit.value = ''),
  )
}
function remove(row: Row) {
  confirm.ask(
    {
      title: t(view.value === 'templates' ? 'Şablon ve ona bağlı kurallar silinsin mi?' : 'Kural silinsin mi?'),
      confirmLabel: t('Sil'),
      destructive: true,
    },
    () => void save('/admin/mail/' + view.value + '/' + row.id, 'DELETE'),
  )
}
function selectView(next: string) {
  view.value = next
  edit.value = ''
}
</script>
<template>
  <div class="adm-work">
    <ConfirmDialog :controller="confirm" />
    <PageHeader tab="mail">
      <Button @click="result.refresh"><RefreshCw :size="14" />{{ t('Yenile') }}</Button>
    </PageHeader>
    <StateNotice variant="error" v-if="problem">{{ t(problem) }}</StateNotice>
    <StateNotice variant="success" v-if="sent">{{ sent }}</StateNotice>
    <template v-if="data"
      ><section class="panel">
        <header class="adm-head">
          <div>
            <h3>SMTP</h3>
            <p class="adm-note">
              {{ check ? cell('state', check) : t(data.configured ? 'Yapılandırıldı' : 'Yapılandırılmadı') }}
              <span v-if="probeAt">· {{ cell('at', probeAt) }}</span>
            </p>
          </div>
          <div class="adm-inline">
            <Button @click="probe" :disabled="probeBusy">{{ t('Sunucuyu denetle') }}</Button><button type="button"
              role="switch"
              :aria-label="t('Posta servisi')"
              :aria-checked="data.enabled"
              :class="['adm-toggle', { on: data.enabled }]"
              :disabled="busy"
              @click="save('/admin/mail/service', 'PUT', { enabled: !data.enabled })"
            >
              <i />{{ t(data.enabled ? 'Posta servisi açık' : 'Posta servisi kapalı') }}
            </button>
          </div>
        </header>
      </section>
      <div class="adm-segment">
        <button type="button"
          v-for="(l, k) in {
            compose: 'İleti yaz',
            templates: 'Posta şablonları',
            rules: 'Posta kuralları',
            history: 'Posta geçmişi',
          }"
          :key="k"
          :aria-pressed="k === view"
          @click="selectView(k)"
        >
          {{ t(l) }}
        </button>
      </div>
      <section class="panel" v-if="view === 'compose'">
        <form class="adm-form" @submit.prevent="deliver">
          <label
            >{{ t('Gönderim türü')
            }}<select v-model="mode">
              <option value="single">{{ t('Tek alıcı') }}</option>
              <option value="bulk">{{ t('Toplu duyuru') }}</option>
            </select></label
          ><label
            >{{ t('Posta şablonu')
            }}<select v-model="compose.template" @change="useTemplate">
              <option value="">—</option>
              <option v-for="i in data.templates" :key="String(i.id)" :value="i.id">{{ i.name }}</option>
            </select></label
          >
          <label class="wide"
            >{{ t(mode === 'single' ? 'Alıcı' : 'Alıcılar (virgül veya satırla ayırın)')
            }}<input v-if="mode === 'single'" v-model="compose.addresses" type="email" required /><textarea
              v-else
              v-model="compose.addresses"
              required
              rows="3"
            /></label
          ><label class="wide"
            >{{ t('Konu') }}<input v-model="compose.subject" required maxlength="200" /></label
          ><label class="wide"
            >{{ t('İleti') }}<textarea v-model="compose.body" required rows="5" maxlength="20000" /></label
          ><Button variant="primary" type="submit"
            :disabled="busy || !data.enabled || !data.configured || addresses.length > 500"
          >
            {{ t('Gönder') }} · {{ addresses.length }}
          </Button>
        </form>
      </section>
      <section v-else-if="view === 'history'" class="panel">
        <Grid
          :rows="data.history.map((h) => ({ ...h, mail_subject: h.subject }))"
          :fields="['queued_at', 'recipient', 'mail_subject', 'state', 'attempts', 'delivered_at', 'reason']"
          :title="t('Posta geçmişi')"
        /><Pager :page="data.page" :pages="data.pages" @change="page = $event" />
      </section>
      <section v-else class="panel">
        <header class="adm-head">
          <h3>{{ t(view === 'templates' ? 'Posta şablonları' : 'Posta kuralları') }}</h3>
          <Button @click="start(view)">{{ t(view === 'templates' ? 'Şablon ekle' : 'Kural ekle') }}</Button>
        </header>
        <Grid
          :rows="
            view === 'templates' ? data.templates.map((m) => ({ ...m, mail_subject: m.subject })) : data.rules
          "
          :fields="
            view === 'templates' ? ['name', 'mail_subject'] : ['event', 'name', 'recipient', 'enabled']
          "
          :title="t(view === 'templates' ? 'Posta şablonları' : 'Posta kuralları')"
          ><template #action="{ row }"
            ><RowAction :label="t('Düzenle')" :icon="Pencil" @click="start(view, row)" />
            <RowAction :label="t('Sil')" :icon="Trash2" danger :disabled="busy" @click="remove(row)" /></template
          ></Grid
        >
        <form v-if="edit" class="adm-form" @submit.prevent="submit">
          <template v-if="edit === 'templates'"
            ><label>{{ t('Ad') }}<input v-model="draft.name" required maxlength="140" /></label
            ><label>{{ t('Konu') }}<input v-model="draft.subject" required maxlength="200" /></label
            ><label class="wide"
              >{{ t('İleti') }}<textarea v-model="draft.body" required rows="4" maxlength="20000" />
            </label>
            <p class="adm-note">{{ t('Kural alanları') }} · {site} · {event} · {equipment}</p></template
          >
          <template v-else
            ><label
              >{{ t('Tetikleyici')
              }}<select v-model="draft.event">
                <option
                  v-for="e in ['feedback.created', 'alarm.opened', 'alarm.returned_to_normal']"
                  :key="e"
                  :value="e"
                >
                  {{ cell('event', e) }}
                </option>
              </select></label
            ><label
              >{{ t('Posta şablonu')
              }}<select v-model="draft.template_id" required>
                <option value="">—</option>
                <option v-for="m in data.templates" :key="String(m.id)" :value="m.id">{{ m.name }}</option>
              </select></label
            ><label>{{ t('Alıcı') }}<input v-model="draft.recipient" type="email" required /></label
            ><label class="check"
              ><input v-model="draft.enabled" type="checkbox" />{{ t('Etkin') }}</label
            ></template
          ><div class="form-actions"><Button variant="primary" type="submit" :disabled="busy">{{ t('Kaydet') }}</Button><Button @click="edit = ''">{{ t('Vazgeç') }}</Button></div>
        </form>
      </section>
    </template>
  </div>
</template>
