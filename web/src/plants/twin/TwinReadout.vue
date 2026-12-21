<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'
import { ArrowUpRight, ScanLine } from 'lucide-vue-next'
import { t } from '../../i18n'
import './twin.css'

// Under the scene: four headline readings, then the chosen sensor with its status line (default slot).
import type { Metric } from './types'
defineProps<{ metrics: readonly Metric[]; label: string; selected: string; tag: string; name: string; value: string; unit: string; note?: string; trend?: RouteLocationRaw }>()
const emit = defineEmits<{ select: [id: string] }>()
</script>
<template>
  <div class="twin-metrics" :aria-label="label">
    <button v-for="m in metrics" :key="m.id" type="button" :data-metric="m.id" :aria-pressed="selected===m.id" @click="emit('select',m.id)">
      <span><component :is="m.icon" :size="15"/>{{ m.name }}</span>
      <strong>{{ m.value }} <small>{{ m.unit }}</small></strong>
    </button>
  </div>
  <div class="twin-inspector" :data-inspect="selected">
    <ScanLine :size="19" aria-hidden="true"/>
    <div><h3><code>{{ tag }}</code> {{ name }}</h3><p><code>{{ selected }}</code><slot/></p><p v-if="note">{{ note }}</p></div>
    <strong>{{ value }} <small>{{ unit }}</small></strong>
    <RouterLink v-if="trend" :to="trend">{{ t('Trend’de aç') }} <ArrowUpRight :size="13"/></RouterLink>
  </div>
</template>
