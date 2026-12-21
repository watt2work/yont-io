<script setup lang="ts">
import { t } from '../i18n'
import { number, type Result } from './metrics'
defineProps<{result:Result}>()
</script>
<template>
  <p v-if="result.totals">{{ t('Doğru yönlendirme') }} <strong>{{ result.totals.v2_queue_pass }}/{{ result.tasks }}</strong> · {{ t('Ölçüm kontrolleri') }} {{ result.totals.checks_pass }}/{{ result.tasks }}</p>
  <template v-if="result.steps"><p>{{ t('Eğitim adımı') }} <strong>{{ result.steps }}</strong> · {{ t('Değişen tensörler') }} {{ result.changed_tensors }}</p><p>{{ t('Yeni adaptör') }} · SHA-256 <code>{{ result.adapter_sha256 }}</code></p></template>
  <template v-if="result.metrics">
    <p>{{ t('Rejim uyumu (ARI)') }} {{ number(result.metrics.kmeans_regime_ARI) }} · {{ t('Küme kararlılığı (ARI)') }} {{ number(result.metrics.kmeans_seed_stability_ARI) }}</p>
    <p v-for="[name,score] in Object.entries({MAD:result.metrics.rolling_median_MAD,PCA:result.metrics.yont_io_PCA})" :key="name">
      {{ name }} · {{ t('Olay yakalama oranı') }} {{ number(score.recall) }} · {{ t('Yanlış alarm / ekipman-gün') }} {{ number(score.false_alarms_per_equipment_day) }} · {{ t('Ortanca tespit gecikmesi (s)') }} {{ number(score.median_delay_s) }}</p>
  </template>
</template>
<style scoped>p{margin:.45rem 0}code{overflow-wrap:anywhere;font-size:.85em}</style>
