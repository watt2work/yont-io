<script setup lang="ts">
import { Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { ref } from 'vue'
import PageHeader from '../adminshell/PageHeader.vue'
import RowAction from '../adminshell/RowAction.vue'
import { t } from '../i18n'
import { roleLabel } from '../navigation'
import { useAdmin, type Row } from './ui'
import { Button, ConfirmDialog, StateNotice, useConfirm } from '../ui'
import Grid from './Grid.vue'
const confirm = useConfirm()
const props = defineProps<{ site: string }>()
const { result, save, busy, problem } = useAdmin<{ users: Row[]; groups: Row[]; duties: Row[] }>(
  () => '/admin/access/directory',
  () => props.site,
)
const data = result.data,
  view = ref('groups'),
  edit = ref(''),
  id = ref(''),
  name = ref(''),
  members = ref<string[]>([]),
  roles = ref<string[]>([])
const module = ref(''),
  duty = ref(''),
  assignee = ref(''),
  options = ['operator', 'maintenance', 'author', 'analyst', 'editor', 'fde', 'admin']
function form(kind: string, r?: Row) {
  edit.value = kind
  id.value = String(r?.id || crypto.randomUUID())
  name.value = String(r?.name || '')
  members.value = [...((r?.members as string[]) || [])]
  roles.value = [...((r?.roles as string[]) || [])]
  module.value = String(r?.module || '')
  duty.value = String(r?.duty || '')
  assignee.value = r?.group_id ? 'g/' + r.group_id : r?.subject ? 'u/' + r.subject : ''
}
function submit() {
  const group = assignee.value.startsWith('g/')
  void save(
    '/admin/access/' + edit.value + '/' + id.value,
    'PUT',
    edit.value === 'groups'
      ? { name: name.value, members: members.value, roles: roles.value }
      : {
          module: module.value,
          duty: duty.value,
          subject: group ? null : assignee.value.slice(2),
          group_id: group ? assignee.value.slice(2) : null,
        },
    () => (edit.value = ''),
  )
}
function remove(r: Row) {
  confirm.ask(
    {
      title: t(view.value === 'groups' ? 'Grup ve ona bağlı sorumluluklar silinsin mi?' : 'Sorumluluk silinsin mi?'),
      confirmLabel: t('Sil'),
      destructive: true,
    },
    () => void save('/admin/access/' + view.value + '/' + r.id, 'DELETE'),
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
    <StateNotice variant="error" v-if="problem">{{ t(problem) }}</StateNotice>
    <PageHeader tab="access">
      <Button v-if="data" variant="primary" @click="form(view)"><Plus :size="15" />{{ t(view === 'groups' ? 'Grup ekle' : 'Sorumluluk ekle') }}</Button>
    </PageHeader>
    <section class="panel" v-if="data">
      <header class="adm-head">
        <div class="adm-segment">
          <button type="button"
            v-for="(name, k) in { groups: 'Gruplar', responsibilities: 'Sorumluluklar' }"
            :key="k"
            :aria-pressed="view === k"
            @click="selectView(k)"
          >
            {{ t(name) }}
          </button>
        </div>
        <span class="adm-note">{{ (view === 'groups' ? data.groups : data.duties).length }}</span>
      </header>
      <Grid
        :rows="view === 'groups' ? data.groups : data.duties"
        :fields="
          view === 'groups' ? ['name', 'members', 'roles'] : ['module', 'duty', 'subject', 'group_name']
        "
        :title="t(view === 'groups' ? 'Gruplar' : 'Sorumluluklar')"
        ><template #action="{ row }"
          ><RowAction :label="t('Düzenle')" :icon="Pencil" @click="form(view, row)" />
          <RowAction :label="t('Sil')" :icon="Trash2" danger :disabled="busy" @click="remove(row)" /></template
        ></Grid
      >
      <form v-if="edit" class="adm-form" @submit.prevent="submit">
        <div class="form-intro">
          <h3>{{ t(edit === 'groups' ? 'Grup bilgileri' : 'Sorumluluk bilgileri') }}</h3>
          <p>{{ t(edit === 'groups' ? 'Üyeler grubun rollerini devralır.' : 'Bir modülün sorumlusunu kullanıcı veya grup olarak atayın.') }}</p>
        </div>
        <template v-if="edit === 'groups'"
          ><label>{{ t('Grup adı') }}<input v-model="name" required maxlength="140" /></label>
          <fieldset>
            <legend>{{ t('Üyeler') }}</legend>
            <label v-for="u in data.users" :key="String(u.subject)" class="check"
              ><input type="checkbox" v-model="members" :value="u.subject" />{{ u.display_name }}</label
            >
          </fieldset>
          <fieldset>
            <legend>{{ t('Roller') }}</legend>
            <label v-for="r in options" :key="r" class="check"
              ><input type="checkbox" v-model="roles" :value="r" />{{ roleLabel(r) }}</label
            >
          </fieldset></template
        >
        <template v-else
          ><label>{{ t('Modül') }}<input v-model="module" required maxlength="140" /></label
          ><label>{{ t('Sorumluluk') }}<input v-model="duty" required maxlength="140" /></label>
          <label
            >{{ t('Sorumlu')
            }}<select v-model="assignee" required>
              <option value="">—</option>
              <optgroup :label="t('Kullanıcılar')">
                <option v-for="u in data.users" :key="String(u.subject)" :value="'u/' + u.subject">
                  {{ u.display_name }}
                </option>
              </optgroup>
              <optgroup :label="t('Gruplar')">
                <option v-for="g in data.groups" :key="String(g.id)" :value="'g/' + g.id">
                  {{ g.name }}
                </option>
              </optgroup>
            </select></label
          ></template
        >
        <div class="form-actions"><Button variant="primary" type="submit" :disabled="busy">{{ t('Kaydet') }}</Button><Button @click="edit = ''">{{ t('Vazgeç') }}</Button></div>
      </form>
    </section>
  </div>
</template>
