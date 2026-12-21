<script setup lang="ts">
import { ToastClose, ToastDescription, ToastProvider, ToastRoot, ToastTitle, ToastViewport } from 'reka-ui'
import { X } from 'lucide-vue-next'
import { t } from '@/i18n'
import { cn } from './cn'
import { dismissToast, toasts } from './toast'

const tone = { default: 'border-line', success: 'border-success', danger: 'border-danger' } as const
</script>

<template>
  <ToastProvider :duration="6000">
    <ToastRoot
      v-for="item in toasts"
      :key="item.id"
      :open="item.open"
      :class="cn('relative grid gap-1 rounded-lg border bg-card p-3 pr-9 text-card-foreground shadow-popover', tone[item.variant])"
      @update:open="(open: boolean) => { if (!open) dismissToast(item.id) }"
    >
      <ToastTitle class="text-base font-semibold">{{ item.title }}</ToastTitle>
      <ToastDescription v-if="item.description" class="text-sm text-muted-foreground">{{ item.description }}</ToastDescription>
      <ToastClose
        class="absolute top-2 right-2 inline-flex size-6 items-center justify-center rounded-md border border-transparent bg-transparent text-muted-foreground hover:bg-hover hover:text-foreground"
        :aria-label="t('Kapat')"
      >
        <X :size="14" />
      </ToastClose>
    </ToastRoot>
    <ToastViewport class="fixed right-4 bottom-4 z-[60] m-0 grid w-[min(92vw,360px)] list-none gap-2 p-0" />
  </ToastProvider>
</template>
