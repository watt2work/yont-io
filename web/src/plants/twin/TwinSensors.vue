<script setup lang="ts">
import { Activity, Gauge, Radio } from 'lucide-vue-next'
import { t } from '../../i18n'
import './twin.css'

// The plant's sensor list: tag, name and live value per channel; `ready` counts channels with a value.
import type { SensorRow } from './types'
defineProps<{ rows: readonly SensorRow[]; selected: string; ready: number; footer: string }>()
const emit = defineEmits<{ select: [id: string] }>()
</script>
<template>
  <aside class="twin-sensors" :aria-label="t('Sensör panosu')">
    <header><h3><Gauge :size="17"/>{{ t('Sensör panosu') }}</h3><span><Activity :size="12"/>{{ ready }} / {{ rows.length }}</span></header>
    <div class="twin-rows">
      <button v-for="row in rows" :key="row.id" :data-channel="row.id" type="button" :aria-pressed="selected===row.id" :title="row.title" @click="emit('select',row.id)">
        <i :class="{ready:row.ready}"/><span><small>{{ row.tag }}</small><b>{{ row.name }}</b></span>
        <strong>{{ row.value }} <em>{{ row.unit }}</em></strong>
      </button>
    </div>
    <footer><Radio :size="13"/>{{ footer }}</footer>
  </aside>
</template>
