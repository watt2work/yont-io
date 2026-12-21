<script setup lang="ts">
defineProps<{ items: { label: string; value: string }[] }>()
</script>

<template>
  <dl class="cfb-facts">
    <div v-for="item in items" :key="item.label">
      <dt>{{ item.label }}</dt>
      <dd>{{ item.value }}</dd>
    </div>
  </dl>
</template>

<style scoped>
.cfb-facts { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,150px),1fr)); gap: 10px; margin-block: 6px 12px; }
.cfb-facts > div { background: var(--surface); border-radius: 6px; padding: 6px 10px; min-width: 0; }
.cfb-facts dt { color: var(--muted); font-size: var(--text-sm); }
.cfb-facts dd { margin: 3px 0 0; overflow-wrap: anywhere; }
</style>
