<script setup lang="ts">
import type { HTMLAttributes } from 'vue'
import { cn } from './cn'

const props = defineProps<{ class?: HTMLAttributes['class']; invalid?: boolean }>()
const model = defineModel<string | number>()
</script>

<template>
  <input
    v-model="model"
    :aria-invalid="props.invalid || undefined"
    :class="
      cn(
        'min-h-[var(--control-md)] min-w-0 w-full rounded-md border border-input bg-surface px-[11px] py-[7px] text-base text-foreground',
        'placeholder:text-muted-foreground focus-visible:outline-3 focus-visible:outline-offset-3 focus-visible:outline-ring',
        'disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-danger',
        props.class,
      )
    "
  />
</template>
