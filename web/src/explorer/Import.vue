<script setup lang="ts">
import { computed, ref } from 'vue'
import { Download, Upload } from 'lucide-vue-next'
import { describeError, request } from '../api'
import { t } from '../i18n'
import { label, refreshExplorer, type Catalog } from './model'
import { importFields, readImport, saveSheet } from './workbook'
import Modal from './Modal.vue'
const props = defineProps<{ catalogs: Catalog[]; kind: 'tags' | 'alarms' }>()
const emit = defineEmits<{ close: []; done: [n: number] }>()
const site = ref(props.catalogs[0]?.site_id || ''),
  rows = ref<Record<string, unknown>[]>([]),
  error = ref(''),
  busy = ref(false)
const catalog = computed(() => props.catalogs.find((c) => c.site_id === site.value))
async function pick(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  rows.value = []
  error.value = ''
  if (!file) return
  busy.value = true
  try {
    rows.value = await readImport(file, props.kind === 'alarms')
  } catch (cause) {
    error.value = cause instanceof Error ? t(cause.message) : t('Excel dosyası okunamadı.')
  } finally {
    busy.value = false
  }
}
async function apply() {
  if (!catalog.value || !rows.value.length) return
  if (rows.value.some((r) => r.site_id && r.site_id !== site.value)) {
    error.value = t('Dosya seçili veritabanından farklı tesisler içeriyor.')
    return
  }
  busy.value = true
  error.value = ''
  try {
    const response = await request<{ processed: number }>(
      '/explorer/' + props.kind + '/import',
      'POST',
      { rows: rows.value.map(({ site_id, managed, ...rest }) => rest) },
      undefined,
      site.value,
    )
    refreshExplorer()
    emit('done', response.processed)
  } catch (cause) {
    error.value = t(describeError(cause))
  } finally {
    busy.value = false
  }
}
async function template() {
  const fields = importFields(props.kind === 'alarms')
  try {
    await saveSheet({ name: props.kind + '-import', headers: fields, rows: [] })
  } catch {
    error.value = t('Excel dosyası oluşturulamadı.')
  }
}
</script>
<template>
  <Modal :title="t('Excel’den içe aktar')" @close="!busy && emit('close')">
    <form class="exp-form" @submit.prevent="apply">
      <label
        >{{ t('Veritabanı')
        }}<select v-model="site" :disabled="busy">
          <option v-for="c in catalogs" :key="c.site_id" :value="c.site_id">
            {{ c.plant }} · {{ c.database }}
          </option>
        </select></label
      >
      <p>
        {{
          t(
            'Kayıt eklemek veya güncellemek için şablonu kullanın. Kaldırmak için active alanına FALSE yazın.',
          )
        }}
      </p>
      <button type="button" @click="template"><Download :size="15" />{{ t('Şablonu indir') }}</button>
      <label
        >{{ t('Excel dosyası') }}<input type="file" accept=".xlsx" :disabled="busy" @change="pick"
      /></label>
      <div v-if="rows.length">
        <strong>{{ t('{n} satır içe aktarılacak', { n: rows.length }) }}</strong>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th v-for="k in ['name', 'equipment_id', 'active']" :key="k">{{ label(k) }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(r, i) in rows.slice(0, 6)" :key="i">
                <td>{{ r.name }}</td>
                <td>{{ r.equipment_id }}</td>
                <td>{{ t(r.active === false ? 'Hayır' : 'Evet') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <p v-if="error" role="alert" class="notice error">{{ error }}</p>
      <footer>
        <button type="button" :disabled="busy" @click="emit('close')">{{ t('Vazgeç') }}</button
        ><button class="primary" :disabled="busy || !rows.length" type="submit">
          <Upload :size="15" />{{ t('İçe aktar') }}
        </button>
      </footer>
    </form></Modal
  >
</template>
