<script setup lang="ts">
import { computed } from 'vue'
import { Gauge } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import { cycleBalance } from './balance'
import { sensors, type Frame, type Signal } from './model'

const props = defineProps<{ values: Partial<Frame>; times?: Partial<Record<Signal, number>>; selected: Signal; source: string }>()
const emit = defineEmits<{ select: [signal: Signal] }>()
const metrics = computed(() => cycleBalance(props.values, props.times))
const meters = ['gt_gross_power','st_gross_power','auxiliary_power'] as const
</script>
<template>
  <section class="thermal-balance" :aria-label="t('Çevrim dengesi')">
    <header><h3><Gauge :size="17"/>{{ t('Çevrim dengesi') }}</h3><span>{{ source }}</span></header>
    <div class="power-ledger">
      <template v-for="(key,index) in meters" :key="key">
        <b v-if="index" aria-hidden="true">{{ index===1 ? '+' : '−' }}</b>
        <button type="button" :aria-pressed="selected===key" @click="emit('select',key)">
          <span>{{ t(sensors[key].name) }}</span><strong>{{ number(values[key],2) }} <small>MW</small></strong>
        </button>
      </template>
      <b aria-hidden="true">=</b>
      <div class="net-result" data-balance="net"><span>{{ t('Hesaplanan net güç') }}</span><strong>{{ number(metrics.net,2) }} <small>MW</small></strong></div>
    </div>
    <div class="cycle-indicators">
      <div data-balance="efficiency"><span>{{ t('Net elektrik verimi') }}</span><strong>{{ number(metrics.efficiency,1) }} <small>%</small></strong></div>
      <div data-balance="waterRise"><span>{{ t('Soğutma suyu sıcaklık farkı') }}</span><strong>{{ number(metrics.waterRise,1) }} <small>°C</small></strong></div>
      <div data-balance="heat"><span>{{ t('Soğutma suyuna aktarılan ısı') }}</span><strong>{{ number(metrics.rejectedHeat,1) }} <small>MWₜₕ</small></strong></div>
    </div>
    <details class="balance-method"><summary>{{ t('Hesap yöntemi') }}</summary>
      <p>{{ t('Net elektrik verimi, net gücün yakıtın ısıl gücüne oranıdır. Yakıt alt ısıl değeri 48 MJ/kg kabul edilir. Suya geçen ısı, kütlesel debi, sıcaklık farkı ve 4,18 kJ/(kg·K) özgül ısı ile hesaplanır.') }}</p>
      <p>{{ t('İzlemede her hesap için ilgili sensörlerin kalite ve birimleri kontrol edilir. Örnek yaşı en çok 60 saniye, kaynak zamanları arasındaki fark en çok 5 saniyedir. Eksik hesaplar çizgiyle gösterilir.') }}</p>
    </details>
  </section>
</template>
