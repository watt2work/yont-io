<script setup lang="ts">
import AlertDialog from './AlertDialog.vue'
import type { ConfirmController } from './useConfirm'

defineProps<{ controller: ConfirmController }>()
</script>

<template>
  <AlertDialog
    v-model:open="controller.state.open"
    :title="controller.state.title"
    :description="controller.state.description || undefined"
    :confirm-label="controller.state.confirmLabel || undefined"
    :destructive="controller.state.destructive"
    @confirm="controller.accept()"
    @cancel="controller.cancel()"
  />
</template>
