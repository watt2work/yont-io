<script setup lang="ts">
import { computed, ref } from 'vue'
import LocalReview from './LocalReview.vue'
import { maintenanceStates as states } from './reviewExamples'
import { t } from '../i18n'


const status = ref<typeof states[number]>('Teyit bekliyor')
const water = ref(true)
const extra = computed(() => status.value === 'Zamanında döndü' && water.value ? 8 : 0)
</script>

<template>
  <LocalReview :packet="'basin-'+states.indexOf(status)+'-'+Number(water)"/>
  <section>
    <h2>{{ t('Yarın 08.00–09.00') }} · {{ t('Aynı havzada iki HES') }}</h2>
    <div class="power" v-for="(mw, i) in [24,12]" :key="mw">
      <b>{{ t('HES') }} {{ i ? 'B' : 'A' }}</b>
      <div class="track"><span :style="{width: mw/24*100+'%'}"/><span v-if="i" :class="{included:extra}"/></div>
      <b>{{ mw + (i ? extra : 0) }} MW</b>
    </div>
    <p class="muted">{{ extra ? t('İkinci renk, B’de plana eklenen 8 MW’ı gösterir.') : t('Kesikli alan, B’deki koşullu 8 MW’ı gösterir.') }}</p>
    <dl>
      <dt>14.00 · {{ t('Havza tahmini') }}</dt><dd>{{ t('İki tesis için de yağış bekleniyor.') }}</dd>
      <dt>15.15 · {{ t('Debi ölçümü') }}</dt><dd>{{ water ? t('A için 24 MW, B için 20 MW mümkün.') : t('B’de ek 8 MW için su yetersiz.') }}</dd>
      <dt>15.45 · {{ t('Vardiya kaydı') }}</dt><dd>{{ t('A hazır. B bakım dönüşü') }} · {{ t(status) }}</dd>
    </dl>
    <fieldset>
      <legend>{{ t('B ünitesinin bakım dönüşü') }}</legend>
      <button v-for="state in states" :key="state" type="button" :aria-pressed="state===status" @click="status=state">{{ t(state) }}</button>
    </fieldset>
    <fieldset>
      <legend>{{ t('Ek güç için su koşulu') }}</legend>
      <button v-for="option in [true,false]" :key="String(option)" type="button" :aria-pressed="option===water" @click="water=option">{{ option ? t('Uygun') : t('Yetersiz') }}</button>
    </fieldset>
  </section>
  <aside aria-live="polite">
    <div class="rule-label">yont.io · {{ t('Kurallı inceleme') }}</div>
    <h2>{{ t('Bugün 16.00 · Karar notu') }}</h2>
    <strong>{{ 36 + extra }} MW</strong>
    <p class="delta">{{ t('Temel plan') }} 36 MW · {{ t('Koşullu plan') }} 44 MW</p>
    <p>{{ status==='Teyit bekliyor' ? t('B vardiya sorumlusundan dönüş teyidi bekleniyor. Yağış tahmini tek başına yeterli değil.') : status==='Gecikti' ? t('Vardiya gecikme bildirdi. Yeni dönüş saati gelene kadar ek güç planda yok.') : t('Vardiya ünitenin zamanında döndüğünü teyit etti.') }}
      {{ water ? t('Debi ek güce elverişli.') : t('Su koşulu ek gücü karşılamıyor. Güncel debiyi yeniden kontrol edin.') }}</p>
    <h3>{{ t('Planlama ekibine') }}</h3>
    <p>{{ extra ? t('İki koşul da sağlandı. Yarınki zaman aralığı için suyun elverişli kalacağı varsayımını gözden geçirin.') : t('Ek 8 MW için hem bakım dönüşü hem de yeterli su gerekiyor. A için 24 MW, B için 12 MW varsayıldı.') }}</p>
    <p class="muted">{{ t('Bu örnek üretim taahhüdü içermez.') }}</p>
  </aside>
</template>
