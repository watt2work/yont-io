<script setup lang="ts">
import { ref } from 'vue'
import { ChevronRight, FileText, Trash2, Users } from 'lucide-vue-next'
import type { Item } from './model'
import { tr } from './format'
import { useWorkspace } from './workspace'
defineProps<{ items: Item[]; title?: string }>()
const emit = defineEmits<{ open: [item: Item] }>()
const w = useWorkspace(),
  confirm = ref('')
async function removeItem(item: Item) {
  await w.remove(item)
  confirm.value = ''
}
</script>
<template>
  <div class="tw-library">
    <h3>
      {{ title || tr('Saved items', 'Kayıtlı öğeler') }} <small>{{ items.length }}</small>
    </h3>
    <p v-if="!items.length" class="tw-hint">{{ tr('No saved items yet.', 'Henüz kayıtlı öğe yok.') }}</p>
    <div v-for="item in items" :key="item.id" class="tw-library-row">
      <button type="button" class="tw-item-open" @click="emit('open', item)">
        <component :is="item.shared ? Users : FileText" :size="14" /><span>{{ item.name }}</span
        ><ChevronRight :size="13" />
      </button>
      <button
        v-if="w.owner === item.owner"
        type="button"
        class="tw-icon"
        :aria-label="tr('Delete', 'Sil') + ' ' + item.name"
        @click="confirm = item.id"
      >
        <Trash2 :size="13" />
      </button>
      <div v-if="confirm === item.id" class="tw-confirm">
        <span>{{ tr('Delete this item?', 'Bu öğe silinsin mi?') }}</span
        ><button type="button" @click="confirm = ''">{{ tr('Cancel', 'Vazgeç') }}</button
        ><button type="button" :disabled="w.busy" @click="removeItem(item)">
          {{ tr('Delete', 'Sil') }}
        </button>
      </div>
    </div>
  </div>
</template>
