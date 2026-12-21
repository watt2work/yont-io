<script setup lang="ts">
import { t } from '../i18n'
import { INVERTERS, MODULES } from '../layers/1-equipment'
import { spec } from './state'

// Strings of these lengths fill a 52-module structure exactly. Others are not offered.
const STRING_LENGTHS = [13, 26, 52]
</script>

<template>
  <section class="panel settings">
    <h2>{{ t('Santral ayarları') }}</h2>
    <label>
      <span>{{ t('Hedef AC kapasite (MW)') }}</span>
      <input v-model.number="spec.acMW" type="number" min="1" max="200" step="1" />
    </label>
    <label>
      <span>{{ t('Montaj') }}</span>
      <select v-model="spec.mounting">
        <option value="tracker">{{ t('Tek eksenli tracker') }}</option>
        <option value="fixed">{{ t('Sabit eğimli') }}</option>
      </select>
    </label>
    <label>
      <span>{{ t('İnverter') }}</span>
      <select v-model="spec.inverterId">
        <option v-for="inverter in INVERTERS" :key="inverter.id" :value="inverter.id">{{ t(inverter.label) }}</option>
      </select>
    </label>
    <label>
      <span>{{ t('Modül') }}</span>
      <select v-model="spec.moduleId">
        <option v-for="module in MODULES" :key="module.id" :value="module.id">{{ t(module.label) }}</option>
      </select>
    </label>
    <label>
      <span>{{ t('Stringdeki modül sayısı') }}</span>
      <select v-model.number="spec.stringModules">
        <option v-for="n in STRING_LENGTHS" :key="n" :value="n">{{ n }}</option>
      </select>
    </label>
    <p class="note">{{ t('Combiner kutusu yok: stringler doğrudan inverterlere girer.') }}</p>
  </section>
</template>
