<script setup lang="ts">
import { computed, type HTMLAttributes, useId } from 'vue'
import { cn } from './cn'

const props = defineProps<{ label: string; error?: string; hint?: string; class?: HTMLAttributes['class'] }>()
const id = useId()
const describedby = computed(() => {
  const ids = [props.error ? `${id}-error` : '', props.hint ? `${id}-hint` : ''].filter(Boolean)
  return ids.length ? ids.join(' ') : undefined
})
</script>

<template>
  <div :class="cn('grid min-w-0 gap-[7px]', props.class)">
    <label :for="id" class="text-base text-muted-foreground">{{ label }}</label>
    <slot :id="id" :invalid="Boolean(error)" :describedby="describedby" />
    <p v-if="hint" :id="`${id}-hint`" class="text-sm text-muted-foreground">{{ hint }}</p>
    <p v-if="error" :id="`${id}-error`" role="alert" class="text-sm text-danger">{{ error }}</p>
  </div>
</template>
