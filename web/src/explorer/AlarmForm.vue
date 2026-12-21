<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { describeError, request } from '../api'
import { t } from '../i18n'
import { assetName } from '../navigation'
import { refreshExplorer, type Catalog } from './model'
import Modal from './Modal.vue'
const severityOptions = { unclassified: 'Sınıflandırılmamış', info: 'Bilgi', warning: 'Uyarı', critical: 'Kritik' }
export type Assignment = {
  id: string
  site_id: string
  equipment_id: string
  name: string
  tag_ids: string[]
}
const props = defineProps<{ catalogs: Catalog[]; job?: Assignment; initialTags?: string[] }>()
const emit = defineEmits<{ close: []; done: [] }>()
const site = ref(
  props.job?.site_id ||
    props.catalogs.find((c) => c.tags.some((r) => props.initialTags?.includes(r.id)))?.site_id ||
    props.catalogs[0]?.site_id ||
    '',
)
const catalog = computed(() => props.catalogs.find((c) => c.site_id === site.value))
const units = computed(
  () =>
    catalog.value?.assets.filter((a) =>
      catalog.value?.tags.some((r) => r.active && r.equipment_id === a.id),
    ) || [],
)
const unit = ref(
  props.job?.equipment_id ||
    catalog.value?.tags.find((r) => props.initialTags?.includes(r.id))?.equipment_id ||
    units.value[0]?.id ||
    '',
)
const available = computed(
  () => catalog.value?.tags.filter((r) => r.active && r.equipment_id === unit.value) || [],
)
const chosen = ref<string[]>(
  props.job?.tag_ids || available.value.filter((r) => props.initialTags?.includes(r.id)).map((r) => r.id),
)
const name = ref(props.job?.name || ''),
  descriptor = ref(''),
  operator = ref('gt'),
  severity = ref('unclassified'),
  threshold = ref<number>(),
  error = ref(''),
  busy = ref(false)
watch(site, () => {
  unit.value = units.value[0]?.id || ''
  chosen.value = []
})
watch(unit, () => {
  chosen.value = []
})
async function save() {
  if (!name.value.trim() || !chosen.value.length) return
  busy.value = true
  error.value = ''
  try {
    await request(
      '/explorer/alarms/import',
      'POST',
      {
        rows: [
          {
            name: name.value.trim(),
            equipment_id: unit.value,
            descriptor: descriptor.value,
            tag_ids: chosen.value,
            operator: operator.value,
            severity: severity.value,
            threshold: operator.value === 'bad' ? null : threshold.value,
            revision: 0,
            request_id: props.job?.id,
          },
        ],
      },
      undefined,
      site.value,
    )
    refreshExplorer()
    emit('done')
  } catch (cause) {
    error.value = t(describeError(cause))
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <Modal :title="t('Yeni alarm tanımı')" @close="!busy && emit('close')"
    ><form class="exp-form" @submit.prevent="save">
      <label
        >{{ t('Veritabanı')
        }}<select v-model="site" :disabled="!!job">
          <option v-for="c in catalogs" :key="c.site_id" :value="c.site_id">
            {{ c.plant }} · {{ c.database }}
          </option>
        </select></label
      >
      <label
        >{{ t('Ünite')
        }}<select v-model="unit" :disabled="!!job">
          <option v-for="a in units" :key="a.id" :value="a.id">{{ assetName(a) }}</option>
        </select></label
      >
      <label>{{ t('Alarm adı') }}<input v-model="name" required maxlength="160" /></label>
      <label>{{ t('Açıklayıcı') }}<textarea v-model="descriptor" maxlength="2000" /></label>
      <label>{{ t('Önem') }}
        <select v-model="severity">
          <option v-for="(label, value) in severityOptions" :key="value" :value="value">{{ t(label) }}</option>
        </select>
      </label>
      <fieldset>
        <legend>{{ t('İlişkili tagler') }}</legend>
        <label v-for="r in available" :key="r.id" class="exp-check"
          ><input v-model="chosen" type="checkbox" :value="r.id" :disabled="job?.tag_ids.includes(r.id)" />{{
            r.name
          }}
          · {{ r.source }} {{ r.eng_units }}</label
        >
      </fieldset>
      <div class="exp-form-pair">
        <label
          >{{ t('Her tag için koşul')
          }}<select v-model="operator">
            <option value="gt">{{ t('Eşikten büyük') }}</option>
            <option value="lt">{{ t('Eşikten küçük') }}</option>
            <option value="bad">{{ t('Geçersiz kalite veya eksik değer') }}</option>
          </select></label
        >
        <label v-if="operator !== 'bad'"
          >{{ t('Eşik') }}<input v-model.number="threshold" type="number" step="any" required
        /></label>
      </div>
      <p v-if="error" role="alert" class="notice error">{{ error }}</p>
      <footer>
        <button type="button" :disabled="busy" @click="emit('close')">{{ t('Vazgeç') }}</button
        ><button class="primary" :disabled="busy || !chosen.length" type="submit">
          {{ t('Alarmı kaydet') }}
        </button>
      </footer>
    </form></Modal
  >
</template>
