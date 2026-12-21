<script setup lang="ts">
import { DialogClose, DialogContent, DialogDescription, DialogOverlay, DialogPortal, DialogRoot, DialogTitle } from 'reka-ui'
import { X } from 'lucide-vue-next'
import { t } from '@/i18n'

defineProps<{ title: string; description?: string }>()
const open = defineModel<boolean>('open', { default: false })
</script>

<template>
  <DialogRoot v-model:open="open">
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-50 bg-[rgb(0_0_0/0.55)]" />
      <DialogContent
        class="fixed top-1/2 left-1/2 z-50 grid max-h-[90dvh] w-[min(92vw,520px)] -translate-x-1/2 -translate-y-1/2 gap-4 overflow-auto rounded-lg border border-line bg-card p-5 text-card-foreground shadow-popover"
      >
        <div class="grid gap-1.5 pr-8">
          <DialogTitle class="font-heading text-lg font-semibold">{{ title }}</DialogTitle>
          <DialogDescription v-if="description" class="text-base text-muted-foreground">{{ description }}</DialogDescription>
        </div>
        <slot />
        <div v-if="$slots.footer" class="flex flex-wrap justify-end gap-2"><slot name="footer" /></div>
        <DialogClose
          class="absolute top-3 right-3 inline-flex size-8 items-center justify-center rounded-md border border-transparent bg-transparent text-muted-foreground hover:bg-hover hover:text-foreground"
          :aria-label="t('Kapat')"
        >
          <X :size="16" />
        </DialogClose>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>
