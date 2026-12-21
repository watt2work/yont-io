<script setup lang="ts">
import { initials } from './format'

defineProps<{ name: string; email: string; size?: 'md' | 'lg' }>()
</script>

<template>
  <span class="flex min-w-0 items-center gap-3">
    <span
      aria-hidden="true"
      :class="[
        'inline-flex shrink-0 items-center justify-center rounded-full border border-tint-border bg-tint font-heading font-semibold text-foreground',
        size === 'lg' ? 'size-14 text-lg' : 'size-9 text-sm',
      ]"
    >{{ initials(name, email) }}</span>
    <span class="grid min-w-0">
      <span :class="['truncate font-semibold text-foreground', size === 'lg' ? 'font-heading text-xl' : 'text-md']">{{ name || email }}</span>
      <span v-if="name" class="truncate text-sm text-muted-foreground">{{ email }}</span>
    </span>
  </span>
</template>
