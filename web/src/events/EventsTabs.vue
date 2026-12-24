<script setup lang="ts">
import { tr } from './model'
import { type Tab, tabs } from './tabs'

defineProps<{ tab: Tab }>()
const emit = defineEmits<{ select: [id: Tab] }>()
</script>
<template>
    <nav class="ev-tabs" :aria-label="tr('Events tabs', 'Events sekmeleri')">
      <button type="button"
        v-for="[id, en, translation, icon] in tabs"
        :key="id"
        :aria-current="tab === id ? 'page' : undefined"
        @click="emit('select', id)"
      >
        <component :is="icon" :size="15" />{{ tr(en, translation) }}
      </button>
    </nav>
</template>
