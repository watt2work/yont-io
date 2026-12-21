<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import { t } from '../../i18n'
import type { GesFeed } from './twin/feed'

// The solar plant's layered twin, loaded only when its view is opened.
const SolarPlantTwin = defineAsyncComponent(() => import('./twin/SolarPlantTwin.vue'))
defineProps<{ feed: GesFeed; site: string; capacity: number }>()
</script>
<template>
  <section class="ges-twin-view">
    <p>{{ t('Temsili GES modeli. Saat, ışınım, sıcaklık ve güç bu ekrandan aktarılır; inverter, string ve istasyon değerleri simülasyondur.') }}</p>
    <SolarPlantTwin :site-name="site" :ac-mw="capacity" :feed="feed"/>
  </section>
</template>
<style scoped>
.ges-twin-view { display:grid; gap:8px; min-width:0; }
.ges-twin-view p { margin:0; font-size:var(--text-sm); color:var(--dim); }
</style>
