<script setup lang="ts">
// Section content header of the administration. The page title (h1) and the section description belong to the
// shared page header of the shell; this component puts the section's actions in that header's action area
// (right side) and keeps a quiet line for section notes (`meta`). Pass `title` only for a sub-heading of its
// own (Overview, Topology): it then renders the shared header one level down.
import { Badge, PageHeader } from '../ui'

defineProps<{ tab?: string; title?: string; description?: string; site?: string }>()
</script>

<template>
  <PageHeader v-if="title" :level="2" :title="title" :description="description" class="adm-page-head border-b border-line pb-4">
    <template #meta>
      <Badge v-if="site" variant="info">{{ site }}</Badge>
      <slot name="meta" />
    </template>
    <slot />
  </PageHeader>
  <template v-else>
    <Teleport v-if="$slots.default" defer to="#page-actions"><slot /></Teleport>
    <div v-if="$slots.meta" class="adm-page-head flex flex-wrap items-center gap-2 border-b border-line pb-3"><slot name="meta" /></div>
  </template>
</template>
