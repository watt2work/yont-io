<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { computed, reactive, ref } from 'vue'
import { t } from '../i18n'
import { cell, usd, useAdmin, type Row } from './ui'
import { Pencil, Plus, UserPlus } from 'lucide-vue-next'
import Grid from './Grid.vue'
import PageHeader from '../adminshell/PageHeader.vue'
import RowAction from '../adminshell/RowAction.vue'
const props = defineProps<{ site: string; admin: boolean }>()
const { result, save, busy, problem } = useAdmin<{
  seats: Row[]
  changes: Row[]
  plans: string[]
  users: string[]
}>(
  () => '/admin/subscriptions',
  () => props.site,
)
const data = result.data,
  edit = ref(''),
  seatId = ref(''),
  subject = ref(''),
  prior = ref<unknown>(null),
  today = new Date().toISOString().slice(0, 10)
const draft = reactive({ label: '', provider: '', plan: '', starts_on: today, ends_on: '', contract_usd: '' })
function form(r?: Row) {
  edit.value = r ? 'edit' : 'new'
  seatId.value = String(r?.id || crypto.randomUUID())
  Object.assign(draft, {
    label: r?.label || '',
    provider: r?.provider || '',
    plan: r?.plan || '',
    starts_on: r?.starts_on || today,
    ends_on: r?.ends_on || '',
    contract_usd: r?.contract_usd ?? '',
  })
}
function assign(r: Row) {
  edit.value = 'assign'
  seatId.value = String(r.id)
  subject.value = String(r.subject || '')
  prior.value = r.change_id
}
function submit() {
  void save(
    '/admin/subscriptions/' + seatId.value + (edit.value === 'assign' ? '/assign' : ''),
    edit.value === 'assign' ? 'POST' : 'PUT',
    edit.value === 'assign'
      ? { subject: subject.value || null, last_change: prior.value }
      : {
          ...draft,
          ends_on: draft.ends_on || null,
          contract_usd: draft.contract_usd === '' ? null : draft.contract_usd,
        },
    () => (edit.value = ''),
  )
}
const chart = computed(() => {
  const rows = data.value?.seats || [],
    history = data.value?.changes || []
  const first = Math.min(Date.now(), ...rows.map((s) => Date.parse(String(s.starts_on))))
  const end = Math.max(
    Date.now() + 3600000,
    ...rows.map((s) => (s.ends_on ? Date.parse(String(s.ends_on)) + 86400000 : 0)),
  )
  const bars = rows.map((s) => {
    const a = Date.parse(String(s.starts_on)),
      b = Math.min(s.ends_on ? Date.parse(String(s.ends_on)) + 86400000 : end, end)
    return {
      label: s.label,
      changes: history
        .filter((h) => h.seat_id === s.id)
        .map((h) => {
          const lo = Math.max(a, Date.parse(String(h.at))),
            hi = Math.min(b, h.until ? Date.parse(String(h.until)) : Date.now())
          return {
            id: h.id,
            name: h.subject || t('Atanmamış'),
            left: ((lo - first) / (end - first)) * 100,
            width: Math.max(0, ((hi - lo) / (end - first)) * 100),
            start: h.at,
            end: h.until,
          }
        })
        .filter((h) => h.width > 0),
    }
  })
  return {
    bars,
    first: new Date(first).toISOString().slice(0, 10),
    end: new Date(end).toISOString().slice(0, 10),
  }
})
const active = computed(
  () =>
    data.value?.seats.filter(
      (s) => String(s.starts_on) <= today && (!s.ends_on || String(s.ends_on) >= today),
    ) || [],
)
const total = computed(() =>
  active.value.some((s) => (s.contract_usd ?? s.list_usd) == null)
    ? null
    : active.value.reduce((sum, s) => sum + Number(s.contract_usd ?? s.list_usd), 0),
)
</script>
<template>
  <div class="adm-work">
    <PageHeader tab="subscriptions">
      <Button v-if="admin" variant="primary" @click="form()"><Plus :size="15" />{{ t('Koltuk ekle') }}</Button>
    </PageHeader>
    <StateNotice variant="error" v-if="problem">{{ t(problem) }}</StateNotice>
    <template v-if="data"
      ><dl class="adm-cards">
        <div>
          <dt>{{ t('Etkin koltuklar') }}</dt>
          <dd>{{ active.length }}</dd>
        </div>
        <div>
          <dt>{{ t('Atanmış koltuklar') }}</dt>
          <dd>{{ active.filter((s) => s.subject).length }}</dd>
        </div>
        <div>
          <dt>{{ t('Aylık maliyet') }}</dt>
          <dd>{{ usd(total) }}</dd>
        </div>
      </dl>
      <section class="panel">
        <header class="adm-head">
          <h3>{{ t('Koltuk atamaları') }}</h3>
        </header>
        <Grid
          :rows="data.seats"
          :fields="[
            'label',
            'provider',
            'plan',
            'subject',
            'starts_on',
            'ends_on',
            'contract_usd',
            'list_usd',
          ]"
          :title="t('Koltuk atamaları')"
          ><template v-if="admin" #action="{ row }"
            ><RowAction :label="t('Ata')" :icon="UserPlus" @click="assign(row)" />
            <RowAction :label="t('Düzenle')" :icon="Pencil" @click="form(row)" /></template
          ></Grid
        >
        <form v-if="edit && admin" class="adm-form" @submit.prevent="submit">
          <label v-if="edit === 'assign'"
            >{{ t('Kullanıcı')
            }}<select v-model="subject" :aria-label="t('Kullanıcı')">
              <option value="">{{ t('Atanmamış') }}</option>
              <option v-for="s in data.users" :key="s">{{ s }}</option>
            </select></label
          >
          <template v-else
            ><label>{{ t('Koltuk adı') }}<input v-model="draft.label" maxlength="140" required /></label
            ><label
              >{{ t('Sağlayıcı')
              }}<input v-model="draft.provider" :readonly="edit === 'edit'" required maxlength="140" /></label
            ><label
              >{{ t('Plan')
              }}<input v-model="draft.plan" list="adm-plans" aria-label="Plan" required :readonly="edit === 'edit'" /><datalist
                id="adm-plans"
              >
                <option v-for="p in data.plans" :key="p">{{ p }}</option>
              </datalist></label
            >
            <label
              >{{ t('Başlangıç tarihi')
              }}<input v-model="draft.starts_on" type="date" required :readonly="edit === 'edit'" /></label
            ><label
              >{{ t('Bitiş tarihi')
              }}<input v-model="draft.ends_on" type="date" :min="draft.starts_on" /></label
            ><label
              >{{ t('Sözleşme / ay') }} (USD)<input
                v-model="draft.contract_usd"
                type="number"
                step="any"
                min="0"
                :readonly="edit === 'edit'" /></label
          ></template>
          <div class="form-actions"><Button variant="primary" type="submit" :disabled="busy">{{ t('Kaydet') }}</Button><Button @click="edit = ''">{{ t('Vazgeç') }}</Button></div>
        </form>
      </section>
      <section class="panel">
        <header class="adm-head">
          <h3>{{ t('Koltuk zaman çizelgesi') }}</h3>
          <small>{{ chart.first }} – {{ chart.end }} UTC</small>
        </header>
        <div class="inset">
          <div v-for="s in chart.bars" :key="String(s.label)" class="gantt">
            <strong>{{ s.label }}</strong>
            <div>
              <span
                v-for="(b, i) in s.changes"
                :key="String(b.id)"
                :style="{
                  left: b.left + '%',
                  width: b.width + '%',
                  background: i % 2 ? 'var(--series-green)' : 'var(--series-blue)',
                }"
                :title="String(b.name) + ' · ' + cell('at', b.start) + ' – ' + cell('until', b.end)"
                >{{ b.name }}</span
              >
            </div>
          </div>
          <p v-if="!chart.bars.length" class="adm-empty">{{ t('Bu seçim için kayıt yok.') }}</p>
        </div>
      </section>
      <section class="panel">
        <header class="adm-head">
          <h3>{{ t('Koltuk değişim geçmişi') }}</h3>
        </header>
        <Grid
          :rows="[...data.changes].reverse()"
          :fields="['label', 'subject', 'actor', 'at', 'until']"
          :title="t('Koltuk değişim geçmişi')"
        />
      </section>
    </template>
  </div>
</template>
<style scoped>
.gantt {
  display: grid;
  grid-template-columns: minmax(85px, 22%) 1fr;
  gap: 8px;
  align-items: center;
  font-size: var(--text-sm);
  margin: 7px 0;
}
.gantt > div {
  position: relative;
  height: 25px;
  border-radius: 4px;
  background: var(--surface);
  border-inline: 1px solid var(--line);
}
.gantt span {
  position: absolute;
  top: 2px;
  bottom: 2px;
  min-width: 2px;
  border-radius: 3px;
  padding-inline: 2px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  color: #101a2b;
  font-weight: 650;
}
</style>
