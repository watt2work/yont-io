<script setup lang="ts">
import {
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogOverlay,
  AlertDialogPortal,
  AlertDialogRoot,
  AlertDialogTitle,
} from 'reka-ui'
import { t } from '@/i18n'
import { buttonVariants } from './buttonVariants'

withDefaults(
  defineProps<{ title: string; description?: string; confirmLabel?: string; cancelLabel?: string; destructive?: boolean }>(),
  { destructive: false },
)
const emit = defineEmits<{ confirm: []; cancel: [] }>()
const open = defineModel<boolean>('open', { default: false })
</script>

<template>
  <AlertDialogRoot v-model:open="open">
    <AlertDialogPortal>
      <AlertDialogOverlay class="fixed inset-0 z-50 bg-[rgb(0_0_0/0.55)]" />
      <AlertDialogContent
        class="fixed top-1/2 left-1/2 z-50 grid w-[min(92vw,440px)] -translate-x-1/2 -translate-y-1/2 gap-4 rounded-lg border border-line bg-card p-5 text-card-foreground shadow-popover"
      >
        <div class="grid gap-1.5">
          <AlertDialogTitle class="font-heading text-lg font-semibold">{{ title }}</AlertDialogTitle>
          <AlertDialogDescription v-if="description" class="text-base text-muted-foreground">{{ description }}</AlertDialogDescription>
        </div>
        <slot />
        <div class="flex flex-wrap justify-end gap-2">
          <AlertDialogCancel :class="buttonVariants({ variant: 'default' })" @click="emit('cancel')">
            {{ cancelLabel ?? t('Vazgeç') }}
          </AlertDialogCancel>
          <AlertDialogAction :class="buttonVariants({ variant: destructive ? 'destructive' : 'primary' })" @click="emit('confirm')">
            {{ confirmLabel ?? t('Onayla') }}
          </AlertDialogAction>
        </div>
      </AlertDialogContent>
    </AlertDialogPortal>
  </AlertDialogRoot>
</template>
