<script setup lang="ts">
import { b, featureLabel, type Features, type Run } from './model'

defineProps<{ run: Run; disabled?: boolean }>()
const emit = defineEmits<{ example: [] }>()
const values = defineModel<Partial<Features>>({ required: true })

function update(key: string, event: Event) {
  const input = event.target as HTMLInputElement | HTMLSelectElement
  const value = input.value.trim() ? Number(input.value) : NaN
  values.value = { ...values.value, [key]: Number.isFinite(value) ? value : undefined }
}
</script>

<template>
  <fieldset class="hydro-fields" :disabled="disabled">
    <legend>{{ b('Model inputs', 'Model girdileri') }}</legend>
    <div class="hydro-actions">
      <button type="button" class="subtle" @click="values = { ...run.examples.normal }; emit('example')">{{ b('Load normal example', 'Normal örneği yükle') }}</button>
      <button type="button" class="subtle" @click="values = { ...run.examples.anomaly }; emit('example')">{{ b('Load anomaly example', 'Anomali örneğini yükle') }}</button>
    </div>
    <div class="hydro-feature-grid">
      <label v-for="feature in run.features" :key="feature.key">
        {{ featureLabel(feature) }}
        <select v-if="feature.choices" required :value="values[feature.key] ?? ''" @change="update(feature.key, $event)">
          <option disabled value="">{{ b('Choose a value', 'Değer seçin') }}</option>
          <option v-for="choice in feature.choices" :key="choice" :value="choice">{{ choice }}</option>
        </select>
        <input v-else type="number" inputmode="decimal" step="any" required :value="values[feature.key]"
          :min="feature.min" :max="feature.max" @input="update(feature.key, $event)" />
      </label>
    </div>
  </fieldset>
</template>
