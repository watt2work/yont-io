<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowLeftToLine, Download, GripVertical } from 'lucide-vue-next'
import { t } from '../i18n'
import { compareCharacters } from './characterDiff'
import { display, label, type Row } from './model'
import { excelValue, saveComparison } from './workbook'
import Modal from './Modal.vue'
const props = defineProps<{ rows: Row[]; fields: string[] }>()
const emit = defineEmits<{ close: [] }>()
const order = ref(props.rows.map((r) => r.key)),
  dragged = ref(''),
  error = ref('')
watch(
  () => props.rows.map((r) => r.key),
  (keys) => {
    order.value = [
      ...order.value.filter((k) => keys.includes(k)),
      ...keys.filter((k) => !order.value.includes(k)),
    ]
  },
)
const records = computed(() =>
  order.value.map((k) => props.rows.find((r) => r.key === k)).filter((r): r is Row => !!r),
)
function move(from: string, to: string) {
  if (from === to || !order.value.includes(from)) return
  const result = order.value.filter((k) => k !== from)
  result.splice(order.value.indexOf(to), 0, from)
  order.value = result
}
const comparison = computed(() =>
  props.fields.map((key) => {
    const values = records.value.map((record) => record[key])
    const texts = values.map((value) => (value == null || value === '' ? '' : display(key, value, true)))
    return { key, label: label(key), cells: compareCharacters(texts) }
  }),
)
async function download() {
  try {
    await saveComparison(
      [t('Alan'), ...records.value.map((r) => r.name + ' · ' + r.unit + (r.source ? ' · ' + r.source : ''))],
      comparison.value.map((field) => ({
        ...field,
        values: records.value.map((record) => excelValue(field.key, record[field.key])),
      })),
      t('Değerler'),
    )
  } catch {
    error.value = t('Excel dosyası oluşturulamadı.')
  }
}
</script>
<template>
  <Modal :title="t('Karşılaştır')" @close="emit('close')">
    <div class="exp-toolbar">
      <p>
        {{
          t(
            'Sarı, farklı karakterleri gösterir. Baz kolonda, diğer kayıtlarda değişen veya eksilen karakterler işaretlenir.',
          )
        }}
      </p>
      <button type="button" @click="download"><Download :size="15" />Excel</button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <div class="table-wrap">
      <table class="exp-compare">
        <thead>
          <tr>
            <th>{{ t('Alan') }}</th>
            <th
              v-for="(r, i) in records"
              :key="r.key"
              draggable="true"
              @dragstart="dragged = r.key"
              @dragover.prevent
              @drop.prevent="move(dragged, r.key)"
            >
              <GripVertical :size="14" /> {{ r.name
              }}<small>{{ r.plant }} · {{ r.unit }} {{ r.source }}</small>
              <span v-if="i === 0" class="exp-base">{{ t('Baz kolon') }}</span
              ><button v-else type="button" @click="move(r.key, order[0])">
                <ArrowLeftToLine :size="13" />{{ t('Baz yap') }}
              </button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="field in comparison" :key="field.key">
            <th scope="row">{{ field.label }}</th>
            <td v-for="(parts, i) in field.cells" :key="records[i].key">
              <template v-if="parts.length"
                ><component v-for="(part, j) in parts" :key="j" :is="part.changed ? 'mark' : 'span'">{{
                  part.text
                }}</component></template
              >
              <template v-else>—</template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </Modal>
</template>
