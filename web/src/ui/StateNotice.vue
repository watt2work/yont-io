<script setup lang="ts">
import { cva, type VariantProps } from 'class-variance-authority'
import { CircleAlert, CircleCheck, Info, LoaderCircle } from 'lucide-vue-next'
import { computed, type HTMLAttributes } from 'vue'
import { cn } from './cn'

// One look for loading, error, success and informational notices. Errors are announced as alerts.
const variants = cva('flex items-start gap-2.5 rounded-md border px-3.5 py-2.5 text-base', {
  variants: {
    variant: {
      info: 'border-line bg-card text-muted-foreground',
      loading: 'border-line bg-card text-muted-foreground',
      success: 'border-success bg-card text-foreground',
      error: 'border-danger bg-error-bg text-danger',
    },
  },
  defaultVariants: { variant: 'info' },
})
const props = defineProps<{ variant?: VariantProps<typeof variants>['variant']; class?: HTMLAttributes['class'] }>()
const classes = computed(() => cn(variants({ variant: props.variant }), props.class))
const icon = computed(
  () => ({ error: CircleAlert, success: CircleCheck, loading: LoaderCircle, info: Info })[props.variant ?? 'info'],
)
</script>

<template>
  <div :class="classes" :role="variant === 'error' ? 'alert' : 'status'">
    <component
      :is="icon"
      :size="16"
      aria-hidden="true"
      :class="cn('mt-px shrink-0', variant === 'loading' && 'animate-spin', variant === 'success' && 'text-success')"
    />
    <div class="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-2"><slot /></div>
  </div>
</template>
