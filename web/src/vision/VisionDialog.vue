<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { X } from 'lucide-vue-next'
import { t } from '../i18n'
defineProps<{ title: string; busy?: boolean }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
onMounted(() => dialog.value?.showModal())
</script>
<template>
  <dialog
    ref="dialog"
    class="portal-dialog vd-dialog"
    aria-labelledby="vision-dialog-title"
    @cancel.prevent="!busy && emit('close')"
  >
    <header>
      <h2 id="vision-dialog-title">{{ title }}</h2>
      <button class="icon-button" type="button" :disabled="busy" :aria-label="t('Kapat')" @click="emit('close')">
        <X :size="17" />
      </button>
    </header>
    <slot />
  </dialog>
</template>
