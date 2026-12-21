<script setup lang="ts">
import { Button } from '../ui'
import { ref, watch } from 'vue'
import { t } from '../i18n'
import type { Range } from './ui'
const r = defineModel<Range>({ required: true }),
  lo = ref(''),
  hi = ref('')
const periods = { daily: 'Günlük', weekly: 'Haftalık', monthly: 'Aylık', since: 'Başlangıçtan beri' }
watch(
  r,
  (v) => {
    lo.value = v.start
    hi.value = v.end
  },
  { immediate: true },
)
const today = new Date().toISOString().slice(0, 10)
</script>
<template>
  <div class="adm-range">
    <div class="adm-segment" role="group" :aria-label="t('Rapor dönemi')">
      <button type="button"
        v-for="(label, k) in periods"
        :key="k"
        :aria-pressed="r.period === k && !r.start && !r.end"
        @click="r = { ...r, period: k, start: '', end: '' }"
      >
        {{ t(label) }}
      </button>
    </div>
    <form @submit.prevent="r = { ...r, start: lo, end: hi }">
      <label>{{ t('Başlangıç') }}<input v-model="lo" type="date" :max="hi || today" /></label
      ><label>{{ t('Bitiş') }}<input v-model="hi" type="date" :min="lo" :max="today" /></label
      ><Button type="submit">{{ t('Uygula') }}</Button>
    </form>
    <label
      >{{ t('Grafik aralığı')
      }}<select :value="r.unit" @change="r = { ...r, unit: ($event.target as HTMLSelectElement).value }">
        <option value="day">{{ t('Gün') }}</option>
        <option value="week">{{ t('Hafta') }}</option>
        <option value="month">{{ t('Ay') }}</option>
      </select></label
    >
  </div>
</template>
