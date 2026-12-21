<script setup lang="ts">
import FirstOutEvidence from './FirstOutEvidence.vue'
import { b, featureName, number, reasonLabel, resultLabel, type Result } from './model'
defineProps<{ result: Result; version: string; firstOut?: boolean }>()
</script>
<template>
  <div class="hydro-result" role="status">
    <strong>{{ resultLabel(result) }}</strong> · {{ b('Score', 'Skor') }} {{ number(result.score) }}
    <template v-if="result.threshold !== undefined"> · {{ b('Threshold', 'Eşik') }} {{ number(result.threshold) }}</template>
    <p>{{ b('Model version', 'Model sürümü') }} <code>{{ version }}</code></p>
    <ul v-if="!firstOut && result.reasons?.length" class="hydro-history">
      <li v-for="reason in result.reasons" :key="reason">{{ reasonLabel(reason) }}</li>
    </ul>
    <template v-if="!firstOut && result.event_sequence?.length">
      <p><strong>{{ b('Sequence relative to trip', 'Açmaya göre olay sırası') }}</strong></p>
      <ol class="hydro-history">
        <li v-for="event in result.event_sequence" :key="event.event">
          {{ event.event === 'trip' ? b('Trip', 'Açma') : b('First-out candidate', 'İlk açma adayı') }}
          · {{ number(event.relative_to_trip_ms) }} ms
        </li>
      </ol>
      <p v-if="result.candidate_margin_ms != null && result.clock_uncertainty_ms != null">
        {{ b('Margin to competing candidate', 'Diğer adayla zaman farkı') }} {{ number(result.candidate_margin_ms) }} ms
        · {{ b('Clock uncertainty', 'Saat belirsizliği') }} {{ number(result.clock_uncertainty_ms) }} ms
      </p>
    </template>
    <details v-if="result.contributions?.length">
      <summary>{{ b('Feature contributions (log odds)', 'Girdi katkıları (logaritmik olasılık oranı)') }}</summary>
      <ul class="hydro-history">
        <li v-for="{ feature, log_odds } in result.contributions" :key="feature">{{ featureName(feature) }} · {{ number(log_odds) }}</li>
      </ul>
    </details>
  </div>
  <FirstOutEvidence v-if="firstOut" :title="b('Manual prediction evidence', 'Elle tahmin kanıtı')"
    :result="result" />
</template>
