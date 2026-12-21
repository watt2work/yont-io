<script setup lang="ts">
import { Button } from '../ui'
import { onMounted, ref } from 'vue'
import { X } from 'lucide-vue-next'
import { t } from '../i18n'
defineProps<{ title: string; busy?: boolean }>()
defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
onMounted(() => dialog.value?.showModal())
</script>
<template>
  <dialog ref="dialog" class="fb-dialog" :aria-label="title" @cancel.prevent @keydown.esc.stop.prevent>
    <div class="fb-dialog-head">
      <h2>{{ title }}</h2>
      <Button variant="ghost" size="icon"
        :aria-label="t('Kapat')"
        :disabled="busy"
        @click="$emit('close')"
      >
        <X :size="19" />
      </Button>
    </div>
    <div class="fb-dialog-body"><slot /></div>
    <footer class="fb-dialog-foot">
      <Button :disabled="busy" @click="$emit('close')">{{ t('İptal') }}</Button><slot name="actions" />
    </footer>
  </dialog>
</template>
