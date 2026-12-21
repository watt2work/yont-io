<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { X } from 'lucide-vue-next'
import { t } from '../i18n'
defineProps<{ title: string }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
onMounted(() => dialog.value?.showModal())
</script>
<template>
  <dialog
    ref="dialog"
    class="exp-dialog"
    :aria-label="title"
    @cancel.prevent="emit('close')"
    @click="$event.target === dialog && emit('close')"
  >
    <div class="exp-modal-inner">
      <header>
        <h2>{{ title }}</h2>
        <button type="button" class="icon-button" :aria-label="t('Kapat')" @click="emit('close')">
          <X :size="18" />
        </button>
      </header>
      <slot />
    </div>
  </dialog>
</template>
