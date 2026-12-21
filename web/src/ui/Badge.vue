<script setup lang="ts">
import { cva, type VariantProps } from 'class-variance-authority'
import { computed, type HTMLAttributes } from 'vue'
import { cn } from './cn'

const variants = cva(
  'inline-flex items-center gap-[7px] rounded-[5px] border px-2 py-[5px] text-xs font-semibold whitespace-nowrap',
  {
    variants: {
      variant: {
        default: 'border-line bg-surface text-muted-foreground',
        info: 'border-tint-border bg-tint text-accent',
        success: 'border-success bg-surface text-success',
        warning: 'border-amber bg-warn-bg text-amber',
        danger: 'border-danger bg-error-bg text-danger',
      },
    },
    defaultVariants: { variant: 'default' },
  },
)
const props = defineProps<{ variant?: VariantProps<typeof variants>['variant']; class?: HTMLAttributes['class'] }>()
const classes = computed(() => cn(variants({ variant: props.variant }), props.class))
</script>

<template>
  <span :class="classes"><slot /></span>
</template>
