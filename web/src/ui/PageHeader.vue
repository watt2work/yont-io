<script setup lang="ts">
// The one page header: title, optional description, optional context selectors, optional actions.
// Pages in the app shell receive it from App.vue; Deep Console and the administration tabs use it directly.
// `actionsId` renders an empty actions container that pages can fill with <Teleport defer :to="'#' + id">.
defineProps<{
  title: string
  description?: string
  level?: 1 | 2
  compact?: boolean
  actionsId?: string
}>()
</script>

<template>
  <header class="page-header" :class="{ 'page-header-compact': compact }">
    <div class="page-header-title">
      <component :is="level === 2 ? 'h2' : 'h1'" class="page-title">{{ title }}</component>
      <slot name="meta" />
    </div>
    <div v-if="$slots.context" class="page-header-context"><slot name="context" /></div>
    <p v-if="description" class="page-description">{{ description }}</p>
    <div v-if="$slots.default || actionsId" :id="actionsId" class="page-actions"><slot /></div>
  </header>
</template>
