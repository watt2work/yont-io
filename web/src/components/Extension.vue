<script setup lang="ts">
import { moduleText } from '../platform'
import { t } from '../i18n'
import { computed, inject } from 'vue'
import { useRoute } from 'vue-router'
import { manifestKey, useScope } from '../context'
import { signalLabel } from '../navigation'
import VisionCard from './VisionCard.vue'

const { scope, equipment, currentAsset, contextQuery } = useScope()
const route = useRoute()
const manifest = inject(manifestKey)
const module = computed(() => manifest?.value?.find(item => item.enabled !== false && item.id === route.params.id && item.view === 'series_board'))
const available = computed(() => module.value?.signals?.filter(signal => currentAsset.value?.signals?.includes(signal)) || [])
</script>
<template>
  <div v-if="!manifest?.length" class="notice">{{ t('Modül listesi yükleniyor…') }}</div>
  <template v-else-if="module">
    <p class="subtitle">{{ moduleText(module, 'description') }}</p>
    <div class="stack">
      <p v-if="!available.length || !equipment" class="notice">{{ t('Seçilen ekipmanda bu modülün ölçümleri tanımlı değil.') }}</p>
      <div v-else class="extension-charts">
        <section v-for="signal in available" :key="signal" class="panel">
          <VisionCard :scope="scope" :signal="signal" :title="signalLabel(signal)" interval="15m">
            <RouterLink class="button subtle" :to="{ name: 'trend', query: { ...contextQuery, signal } }">{{ t('Trend’de aç') }}</RouterLink>
          </VisionCard>
        </section>
      </div>
      <p class="small muted">{{ t('Modül sürümü') }} {{ module.version }}<span v-if="module.release_digest"> · <code>{{ module.release_digest.slice(0,16) }}</code></span></p>
    </div>
  </template>
  <p v-else class="notice error" role="alert">{{ t('Modül bu kurulumda etkin değil.') }}</p>
</template>
<style scoped>
.extension-charts { display: grid; gap: 16px; grid-template-columns: repeat(2,minmax(0,1fr)); }
@media (max-width: 980px) { .extension-charts { grid-template-columns: minmax(0,1fr); } }
</style>
