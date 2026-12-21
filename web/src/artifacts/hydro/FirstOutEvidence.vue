<script setup lang="ts">
import { computed, useId } from 'vue'
import { utc } from '../../api'
import { b } from './model'
import { presentFirstOut, type FirstOutResult } from './first-out'

const props = defineProps<{ title: string; result: FirstOutResult; version?: string; windowEnd?: string }>()
const id = useId()
const evidence = computed(() => presentFirstOut(props.result))
</script>

<template>
  <section class="hydro-trip-evidence" :aria-labelledby="id">
    <header>
      <h4 :id="id">{{ title }}</h4>
      <time v-if="windowEnd" :datetime="windowEnd">{{ utc(windowEnd) }} UTC</time>
    </header>
    <p><strong>{{ evidence.outcome }}</strong><template v-if="version"> · <code>{{ version }}</code></template></p>
    <p v-if="evidence.legacyNote" class="muted">{{ evidence.legacyNote }}</p>
    <dl v-if="evidence.details.length" class="hydro-meta">
      <div v-for="[label, value] in evidence.details" :key="label">
        <dt>{{ label }}</dt><dd>{{ value }}</dd>
      </div>
    </dl>
    <div v-if="evidence.timingRows.length" class="table-wrap" tabindex="0" :aria-label="b('Candidate times relative to trip', 'Açmaya göre aday zamanları')">
      <table :aria-label="b('Candidate times relative to trip', 'Açmaya göre aday zamanları')">
        <thead><tr>
          <th scope="col">{{ b('Event', 'Olay') }}</th>
          <th scope="col">{{ b('Recorded time relative to trip', 'Açmaya göre kaydedilen zaman') }}</th>
          <th scope="col">{{ b('Uncertainty interval', 'Belirsizlik aralığı') }}</th>
        </tr></thead>
        <tbody>
          <tr v-for="row in evidence.timingRows" :key="row.key">
            <th scope="row">{{ row.label }}</th><td>{{ row.offset }}</td><td>{{ row.interval }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="evidence.groupRows.length" class="table-wrap" tabindex="0" :aria-label="b('Critical evidence groups', 'Kritik kanıt grupları')">
      <table :aria-label="b('Critical evidence groups', 'Kritik kanıt grupları')">
        <thead><tr><th scope="col">{{ b('Critical evidence group', 'Kritik kanıt grubu') }}</th><th scope="col">{{ b('Availability', 'Kayıt durumu') }}</th></tr></thead>
        <tbody>
          <tr v-for="row in evidence.groupRows" :key="row.key"><th scope="row">{{ row.label }}</th><td>{{ row.status }}</td></tr>
        </tbody>
      </table>
    </div>
    <ul v-if="evidence.reasons.length" class="hydro-history" :aria-label="b('Reasons', 'Gerekçeler')">
      <li v-for="reason in evidence.reasons" :key="reason">{{ reason }}</li>
    </ul>
  </section>
</template>
