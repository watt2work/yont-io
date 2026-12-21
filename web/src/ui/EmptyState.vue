<script setup lang="ts">
import { Inbox } from 'lucide-vue-next'
import type { HTMLAttributes } from 'vue'
import { cn } from './cn'

defineProps<{ class?: HTMLAttributes['class'] }>()
</script>

<template>
  <div :class="cn('flex flex-col items-center gap-2 px-4 py-5 text-center text-base text-muted-foreground', $props.class)" role="status">
    <Inbox :size="22" aria-hidden="true" class="opacity-60" />
    <p class="m-0"><slot /></p>
  </div>
</template>
