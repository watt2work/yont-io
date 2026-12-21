<script setup lang="ts">
import { cell, heading, type Row } from './ui'
defineProps<{ data: Row; fields: string[] }>()
</script>
<template>
  <dl class="adm-cards">
    <div v-for="k in fields" :key="k">
      <dt>{{ heading(k) }}</dt>
      <dd>{{ cell(k, data[k]) }}</dd>
    </div>
  </dl>
</template>
