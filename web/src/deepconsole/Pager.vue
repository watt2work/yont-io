<script setup lang="ts">
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'
import { computed } from 'vue'
import { t } from '../i18n'
import { Button } from '../ui'

const props = defineProps<{ page: number; size: number; total: number; busy?: boolean }>()
const emit = defineEmits<{ page: [number]; size: [number] }>()
const last = computed(() => Math.max(1, Math.ceil(props.total / props.size)))
const from = computed(() => (props.total ? (props.page - 1) * props.size + 1 : 0))
const to = computed(() => Math.min(props.total, props.page * props.size))
</script>

<template>
  <nav :aria-label="t('Sayfalama')" class="flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground">
    <p role="status" class="m-0">{{ t('{from}-{to} / {total} kayıt', { from, to, total }) }}</p>
    <div class="flex items-center gap-2">
      <label class="flex items-center gap-2 !text-sm">
        <span class="hidden sm:inline">{{ t('Sayfa başına') }}</span>
        <select
          :value="size"
          class="min-h-8 rounded-md border border-input bg-surface px-2 py-1 text-sm text-foreground focus-visible:outline-3 focus-visible:outline-ring"
          @change="emit('size', Number(($event.target as HTMLSelectElement).value))"
        >
          <option v-for="option in [10, 25, 50, 100]" :key="option" :value="option">{{ option }}</option>
        </select>
      </label>
      <Button size="sm" :disabled="busy || page <= 1" :aria-label="t('Önceki sayfa')" @click="emit('page', page - 1)">
        <ChevronLeft :size="14" aria-hidden="true" />
      </Button>
      <span class="min-w-14 text-center tabular-nums">{{ page }} / {{ last }}</span>
      <Button size="sm" :disabled="busy || page >= last" :aria-label="t('Sonraki sayfa')" @click="emit('page', page + 1)">
        <ChevronRight :size="14" aria-hidden="true" />
      </Button>
    </div>
  </nav>
</template>
