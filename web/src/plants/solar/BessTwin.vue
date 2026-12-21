<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import { t } from '../../i18n'
import type { TwinFeed } from '../storage/app/feed'

// The storage plant's twin, loaded only when the battery view is opened.
const StorageTwin = defineAsyncComponent(() => import('../storage/StorageTwin.vue'))
defineProps<{ feed: TwinFeed; site: string }>()
</script>
<template>
  <section class="bess-twin">
    <p>{{ t('Temsili batarya modeli. Güç, doluluk ve raf sıcaklığı bu ekrandan aktarılır; diğer değerler simülasyondur.') }}</p>
    <StorageTwin demonstration :site-name="site" :feed="feed"/>
  </section>
</template>
<style scoped>
.bess-twin { display:grid; gap:8px; min-width:0; }
.bess-twin p { margin:0; font-size:var(--text-sm); color:var(--dim); }
</style>
