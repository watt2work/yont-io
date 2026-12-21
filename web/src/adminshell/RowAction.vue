<script setup lang="ts">
// Compact icon button for table rows. The accessible name keeps the full action text.
import type { Component } from 'vue'
import { Button } from '../ui'

defineProps<{ label: string; icon: Component; danger?: boolean; disabled?: boolean }>()
</script>

<template>
  <Button
    variant="ghost"
    size="icon"
    :aria-label="label"
    :title="label"
    :disabled="disabled"
    :class="['!min-h-8 !min-w-8 !p-1.5', danger && 'hover:!text-danger']"
  >
    <component :is="icon" :size="15" aria-hidden="true" />
  </Button>
</template>
