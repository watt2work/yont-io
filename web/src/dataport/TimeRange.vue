<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { computed, ref } from 'vue'
import { Clock3, Play } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import { t } from '../i18n'
import { retrieval, type Mode, type Query } from './model'
import { compareTime, formats, patternFor, relativeTime, type DateFormat } from './time'
import DateTimeField from './DateTimeField.vue'

defineProps<{ count: number; loading: boolean; format: DateFormat; saving: boolean }>()
const emit = defineEmits<{ fetch: [query: Query]; format: [value: DateFormat] }>()
const route = useRoute()
const now = Math.floor(Date.now() / 1000) * 1000
function initial(value: unknown, fallback: number) {
  return typeof value === 'string' && Number.isFinite(Date.parse(value)) ? new Date(value).toISOString() : new Date(fallback).toISOString()
}
const start = ref(initial(route.query.start, now - 3600000))
const end = ref(initial(route.query.end, now))
const range = ref<'absolute'|'relative'>(route.query.start || route.query.end ? 'absolute' : 'relative')
const from = ref('now-1h'), until = ref('now')
const mode = ref<Mode>('interpolated'), interval = ref('1m'), error = ref('')
const hint = computed(() => ({
  raw: 'Kaydedilen değerler, kaynak birimleri ve kalite bilgisi.',
  interpolated: 'Geçerli iki ölçüm arasında, seçilen adımda doğrusal enterpolasyon.',
  time_weighted: 'Her aralıkta doğrusal eğrinin zaman ağırlıklı ortalaması. Eksik kapsama boş gösterilir.',
})[mode.value])
function submit() {
  error.value = ''
  const clock = Date.now()
  const first = range.value === 'relative' ? relativeTime(from.value, clock) : start.value
  const last = range.value === 'relative' ? relativeTime(until.value, clock) : end.value
  if (!first || !last || first.slice(0, 4) === '0000' || last.slice(0, 4) === '0000' ||
      compareTime(first, last) >= 0) {
    error.value = 'Başlangıç ve bitişi kontrol edin. Bitiş, başlangıçtan sonra olmalı.'
    return
  }
  const step = interval.value.trim().toLowerCase()
  if (mode.value !== 'raw' && !/^[1-9]\d{0,7}[smhd]$/.test(step)) {
    error.value = 'Aralık için 15s, 5m, 1h veya 1d gibi pozitif bir değer girin.'
    return
  }
  emit('fetch', { start: first, end: last, mode: mode.value, interval: mode.value === 'raw' ? '1s' : step })
}
</script>
<template>
  <form class="panel dp-pane dp-time" @submit.prevent="submit">
    <header class="dp-heading"><Clock3 :size="19"/><h2>{{ t('Zaman aralığı ve örnekleme') }}</h2></header>
    <div class="dp-segments" role="group" :aria-label="t('Zaman aralığı')">
      <button v-for="r in (['absolute','relative'] as const)" :key="r" type="button" :aria-pressed="range === r" @click="range = r; error = ''">{{ t(r === 'absolute' ? 'Mutlak' : 'Göreli') }}</button>
    </div>
    <div class="dp-time-fields">
      <template v-if="range === 'absolute'">
        <DateTimeField v-model="start" label="Başlangıç" :format="format"/>
        <DateTimeField v-model="end" label="Bitiş" :format="format"/>
      </template>
      <template v-else>
        <label class="dp-field">{{ t('Başlangıç') }}<input v-model="from" type="text" required placeholder="now-1h" /></label>
        <label class="dp-field">{{ t('Bitiş') }}<input v-model="until" type="text" required placeholder="now" /></label>
        <p class="dp-help">{{ t('Göreli zaman her veri çekişinde yeniden hesaplanır. Örn. now-30m, now.') }}</p>
      </template>
      <label class="dp-field">{{ t('Tarih biçimim') }}
        <select :value="format" :disabled="saving" @change="emit('format', ($event.target as HTMLSelectElement).value as DateFormat)">
          <option value="locale">{{ t('Dil tercihi') }} ({{ patternFor('locale') }})</option>
          <option v-for="item in formats" :key="item">{{ item }}</option>
        </select>
      </label>
      <slot name="format-error" />
      <label class="dp-field">{{ t('Veri çekme modu') }}
        <select v-model="mode"><option v-for="(label,id) in retrieval" :key="id" :value="id">{{ t(label) }}</option></select>
      </label>
      <p class="dp-help">{{ t(hint) }}</p>
      <label v-if="mode !== 'raw'" class="dp-field">{{ t('Örnekleme aralığı') }}
        <input v-model="interval" list="dp-intervals" required placeholder="1m" aria-describedby="dp-step-hint"/>
      </label>
      <datalist id="dp-intervals"><option v-for="step in ['1s','15s','1m','5m','15m','1h','1d']" :key="step">{{ step }}</option></datalist>
      <p v-if="mode !== 'raw'" id="dp-step-hint" class="dp-help">{{ t('s saniye · m dakika · h saat · d gün') }}</p>
    </div>
    <StateNotice variant="error" v-if="error">{{ t(error) }}</StateNotice>
    <div class="dp-fetch">
      <span class="dp-help">{{ count ? t('{n} tag seçildi', {n:count}) : t('Veri çekmek için bir tag seçin.') }}</span>
      <Button variant="primary" type="submit" :disabled="!count || loading"><Play :size="15" />{{ t(loading ? 'Veriler çekiliyor…' : 'Veri çek') }}</Button>
    </div>
  </form>
</template>
