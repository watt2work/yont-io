<script setup lang="ts">
import { computed, ref } from 'vue'
import LocalReview from './LocalReview.vue'
import { t } from '../i18n'

const series = [120, 119, 114, 108].map((value, i) => ({
  time: '09.' + i + '0', value, x: 42 + i * 144, y: 48 + (120 - value) * 11,
}))
const field = 119
const fieldY = 48 + (120 - field) * 11
const index = ref(2)
const sample = computed(() => series[index.value])
const gap = computed(() => Math.abs(sample.value.value - field))
</script>

<template>
  <LocalReview :packet="index===2?'well-now':'well-earlier'"/>
  <section>
    <h2>SCADA · {{ t('Üretim kuyusu debisi') }} (t/h)</h2>
    <svg viewBox="0 0 516 235" role="img" :aria-label="series.map(p => p.time + ' — ' + p.value + ' t/h').join(', ')">
      <path v-for="y in [48,92,136,180]" :key="y" :d="'M18 '+y+'h480'" stroke="var(--line)"/>
      <path :d="'M'+sample.x+' 18V199'" stroke="var(--dim)" stroke-dasharray="4 5"/>
      <polyline :points="series.map(p => [p.x,p.y].join(',')).join(' ')" fill="none" stroke="var(--accent)" stroke-width="3"/>
      <g v-for="p in series" :key="p.time" text-anchor="middle">
        <circle :cx="p.x" :cy="p.y" r="5" fill="var(--accent)"/>
        <text :x="p.x" :y="p.y-16" fill="var(--text)">{{ p.value }}</text>
        <text :x="p.x" y="224" :fill="sample===p?'var(--accent)':'var(--dim)'">{{ p.time }}</text>
      </g>
      <circle :cx="sample.x" :cy="fieldY" r="10" fill="none" stroke="var(--amber)" stroke-width="3"/>
    </svg>
    <p class="source"><b>09.20 · {{ t('Saha notu') }}</b> · {{ t('Gösterge') }} {{ field }} t/h</p>
    <fieldset>
      <legend>{{ t('Gözlem saati') }}</legend>
      <button v-for="i in [2,1]" :key="i" type="button" :aria-pressed="index===i" @click="index=i">{{ series[i].time }}</button>
    </fieldset>
  </section>
  <aside aria-live="polite">
    <div class="rule-label">yont.io · {{ t('Kurallı inceleme') }}</div>
    <h2>{{ sample.time }} · SCADA / {{ t('Saha göstergesi') }}</h2>
    <strong>{{ sample.value }} / {{ field }} t/h</strong>
    <p class="delta">{{ t('Mutlak fark') }} · {{ gap }} t/h</p>
    <p>{{ gap ? t('Notun yazıldığı saati gözlem saati kabul ettik. Vardiya ekibine göstergenin ne zaman okunduğunu soralım.') : t('09.10’daki değerler eşleşiyor. Not on dakika sonra yazılmış. Bu eşleşme, sonraki SCADA değişimini açıklamıyor.') }}</p>
    <h3>{{ t('Vardiya teyidi') }}</h3>
    <p>{{ t('Ölçüm noktası ve birim aynı mı? İki cihazın saatleri uyumlu mu?') }}</p>
    <p class="muted">{{ t('Gerçek debi düşüşü ve nedeni henüz doğrulanmadı.') }}</p>
  </aside>
</template>
