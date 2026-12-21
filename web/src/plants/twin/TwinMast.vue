<script setup lang="ts">
import type { Component } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { FlaskConical, Footprints, Layers3, Radio } from 'lucide-vue-next'
import { t } from '../../i18n'
import './twin.css'

// Plant masthead: identity, telemetry/simulation switch, the walk-through tour and the Atlas link.
// Strings arrive translated; `tour` is the tour button's title and also turns the button on.
defineProps<{ icon: Component; name: string; subtitle: string; modes: boolean; simulation: boolean; history: boolean; tour?: string; atlas?: RouteLocationRaw }>()
const emit = defineEmits<{ mode: [next: 'telemetry' | 'simulation']; tour: [] }>()
</script>
<template>
  <header class="twin-mast">
    <div class="twin-identity"><div class="twin-mark"><component :is="icon" :size="26" :stroke-width="1.6"/></div>
      <div><h2>{{ name }}</h2><p>{{ subtitle }}</p></div>
    </div>
    <div class="twin-actions">
      <div v-if="modes" role="group" class="twin-mode" :aria-label="t('İkiz çalışma modu')">
        <button type="button" :aria-pressed="!simulation" @click="emit('mode','telemetry')"><Radio :size="15"/>{{ t(history ? 'Geçmiş telemetri' : 'Telemetri') }}</button>
        <button type="button" :aria-pressed="simulation" @click="emit('mode','simulation')"><FlaskConical :size="15"/>{{ t('Simülasyon') }}</button>
      </div>
      <slot name="actions"/>
      <button v-if="tour" type="button" class="twin-link" :title="tour" @click="emit('tour')"><Footprints :size="15"/>{{ t('Santrali gez') }}</button>
      <RouterLink v-if="atlas" class="twin-link" :to="atlas" :aria-label="t('Bu üniteyi Atlas’ta aç')" :title="t('Bu üniteyi Atlas’ta aç')"><Layers3 :size="15"/>{{ t('Atlas’ta aç') }}</RouterLink>
    </div>
  </header>
</template>
