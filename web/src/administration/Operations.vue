<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { t } from '../i18n'
import { API_BASE, sitePath } from '../api'
import { language } from '../preferences'
import { blobUrl } from '../feedback/model'
import { cell, useAdmin, type Row } from './ui'
import { Pencil, Play, RefreshCw } from 'lucide-vue-next'
import Grid from './Grid.vue'
import PageHeader from '../adminshell/PageHeader.vue'
import RowAction from '../adminshell/RowAction.vue'
import Pager from './Pager.vue'
import { Button, ConfirmDialog, StateNotice, useConfirm } from '../ui'
const confirm = useConfirm()
function wavePlot(site: string, row: Row) {
  const q = new URLSearchParams({site_id:site, equipment_id:String(row.equipment_id), language:language.value})
  return sitePath(API_BASE + '/condition/waves/' + row.id + '/plot.svg?' + q, site)
}
const props = defineProps<{ site: string; tab: 'storage' | 'connections' | 'cron' }>()
const page = ref(1),
  q = ref(''),
  objectKind = ref(''),
  search = ref(''),
  editing = ref(''),
  expression = ref(''),
  enabled = ref(true)
type Report = {
  items: Row[]
  logs: Row[]
  page: number
  pages: number
  database: { name: string; version: string }
  bytes: number
  count: number
}
const { result, save, problem, busy } = useAdmin<Report>(
  () => '/admin/' + props.tab + '?' + new URLSearchParams({ page: String(page.value), q: q.value, ...(objectKind.value ? { kind: objectKind.value } : {}) }),
  () => props.site,
)
const data = result.data
const title = computed(() =>
  t(
    { storage: 'Blob depolama', connections: 'Veritabanı bağlantıları', cron: 'Zamanlanmış işler' }[
      props.tab
    ],
  ),
)
watch(
  () => props.tab,
  () => {
    page.value = 1
    editing.value = ''
    q.value = ''
    search.value = ''
    objectKind.value = ''
  },
)
function setConnection(module: unknown, state: boolean) {
  const apply = () => void save('/admin/connections', 'PUT', { module, enabled: state })
  if (module !== null) return apply()
  confirm.ask(
    { title: t(state ? 'Tüm modül bağlantıları açılsın mı?' : 'Tüm modül bağlantıları kapatılsın mı?') },
    apply,
  )
}
function edit(row: Row) {
  editing.value = String(row.job)
  expression.value = String(row.expression)
  enabled.value = Boolean(row.enabled)
}
function applySearch() {
  q.value = search.value
  page.value = 1
}
</script>
<template>
  <div class="adm-work">
    <ConfirmDialog :controller="confirm" />
    <PageHeader :tab="tab">
      <Button @click="result.refresh" :disabled="result.loading.value"><RefreshCw :size="14" />{{ t('Yenile') }}</Button>
    </PageHeader>
    <StateNotice variant="error" v-if="problem">{{ t(problem) }}</StateNotice>
    <StateNotice variant="loading" v-if="!data && !problem">{{ t('Yükleniyor…') }}</StateNotice>
    <template v-if="data"
      ><section v-if="tab === 'storage'" class="panel">
        <header class="adm-head">
          <h3>{{ data.count }} {{ t('nesne') }} · {{ cell('size', data.bytes) }}</h3>
          <form
            class="adm-inline"
            @submit.prevent="applySearch"
          >
            <label>{{ t('Nesne türü') }}<select v-model="objectKind" @change="page=1" :aria-label="t('Nesne türü')">
              <option value="">{{t('Tümü')}}</option><option value="attachment">{{t('Dosya eki')}}</option>
              <option value="waveform">{{t('Titreşim dalgası')}}</option><option value="staged">{{t('Geçici yükleme')}}</option>
            </select></label>
            <label>{{ t('Dosya adı veya SHA-256') }}<input v-model="search" type="search" /></label
            ><Button type="submit">{{ t('Ara') }}</Button>
          </form>
        </header>
        <Grid
          :rows="data.items"
          :fields="['kind', 'filename', 'media_type', 'size', 'uploader', 'created_at', 'scan', 'sha256']"
          :names="{kind:t('Nesne türü'),uploader:t('Yükleyen / kaynak')}"
          :title="title"
          ><template #kind="{value}">{{ t(value==='waveform' ? 'Titreşim dalgası' : value==='staged' ? 'Geçici yükleme' : 'Dosya eki') }}</template><template #sha256="{ value }"
            ><details>
              <summary>SHA-256</summary>
              <code>{{ value }}</code>
            </details></template
          ><template #action="{ row }"
            ><a
              v-if="row.feedback_id"
              :href="blobUrl(site, String(row.feedback_id), String(row.id))"
              download
              >{{ t('İndir') }}</a
            ><a v-else-if="row.kind === 'waveform'" :href="wavePlot(site,row)" target="_blank" rel="noopener">{{ t('Dalga biçimini aç') }}</a><span v-else>{{ t('Geçici yükleme') }}</span></template
          ></Grid
        ><Pager :page="data.page" :pages="data.pages" @change="page = $event" />
      </section>
      <section v-if="tab === 'connections'" class="panel">
        <header class="adm-head">
          <div>
            <h3>{{ data.database.name }}</h3>
            <p class="adm-note">PostgreSQL {{ data.database.version }}</p>
          </div>
          <div class="adm-inline">
            <Button :disabled="busy" @click="setConnection(null, true)">{{ t('Tümünü aç') }}</Button><Button :disabled="busy" @click="setConnection(null, false)">{{ t('Tümünü kapat') }}</Button>
          </div>
        </header>
        <Grid :rows="data.items" :fields="['module', 'enabled']" :title="title"
          ><template #enabled="{ row }"
            ><button type="button"
              role="switch"
              :aria-checked="!!row.enabled"
              :aria-label="String(row.module)"
              :class="['adm-toggle', { on: row.enabled }]"
              :disabled="busy"
              @click="setConnection(row.module, !row.enabled)"
            >
              <i />{{ t(row.enabled ? 'Açık' : 'Kapalı') }}
            </button></template
          ></Grid
        >
        <p class="adm-note inset">
          {{
            t(
              'Anahtarlar seçilen tesiste modüllerin yeni veri isteklerini denetler. Yönetim, ölçüm alımı ve sağlık kontrolleri bağımsız çalışır.',
            )
          }}
        </p>
      </section>
      <template v-if="tab === 'cron'"
        ><section class="panel">
          <header class="adm-head">
            <h3>{{ t('İş ayarları') }}</h3>
            <small>UTC</small>
          </header>
          <Grid :rows="data.items" :fields="['job', 'expression', 'enabled', 'next_at']" :title="title"
            ><template #action="{ row }"
              ><RowAction :label="t('Düzenle')" :icon="Pencil" @click="edit(row)" />
              <RowAction :label="t('Şimdi çalıştır')" :icon="Play" :disabled="busy" @click="save('/admin/cron/' + row.job + '/run', 'POST')" /></template
            ></Grid
          >
          <form
            v-if="editing"
            class="adm-form"
            @submit.prevent="
              save('/admin/cron/' + editing, 'PUT', { expression, enabled }, () => (editing = ''))
            "
          >
            <label
              >{{ cell('job', editing) }} · Cron (UTC)<input
                v-model="expression"
                required
                maxlength="80"
                placeholder="15 2 * * *" /></label
            ><label class="check"><input v-model="enabled" type="checkbox" />{{ t('Etkin') }}</label
            ><div class="form-actions"><Button variant="primary" type="submit" :disabled="busy">{{ t('Kaydet') }}</Button><Button @click="editing = ''">{{ t('Vazgeç') }}</Button></div>
          </form>
        </section>
        <section class="panel">
          <header class="adm-head">
            <h3>{{ t('Çalışma günlükleri') }}</h3>
          </header>
          <Grid
            :rows="data.logs"
            :fields="['job', 'started_at', 'ended_at', 'state', 'detail']"
            :title="t('Çalışma günlükleri')"
          /><Pager :page="data.page" :pages="data.pages" @change="page = $event" /></section
      ></template>
    </template>
  </div>
</template>
