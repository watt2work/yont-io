<script setup lang="ts">
import { ref, watch } from 'vue'
import LocalReview from './LocalReview.vue'
import { t } from '../i18n'

const props = defineProps<{fromTwin:boolean}>()
const bend = ref(props.fromTwin)
watch(()=>props.fromTwin, active=>{ if(active) bend.value=true })
const action = ref<'measure' | 'alternative' | null>(null)
</script>

<template>
  <LocalReview :packet="'route-'+(!bend?'entry':action||'bend')"/>
  <section>
    <h2>{{ t('Temsili güzergâh') }} · {{ t('Yol kesimini seçin') }}</h2>
    <div class="map">
      <svg viewBox="0 0 500 216" aria-hidden="true">
        <g fill="none" stroke="var(--tint-border)">
          <path v-for="n in 9" :key="n" :transform="'translate('+ (n*11-65)+' '+(n*10-64)+')'"
            d="M-80 232 Q94 193 126 95 T339 34 T570 -70"/>
          <path v-for="n in 7" :key="n" :transform="'translate(0 '+n*13+')'"
            d="M140 225 Q242 100 351 129 T550 32"/>
        </g>
        <g fill="none" stroke-linecap="round">
          <path d="M-5 174 Q94 178 197 80 Q302 -9 340 92 T505 146" stroke="var(--map-outline)" stroke-width="21"/>
          <path d="M-5 174 Q94 178 197 80 Q302 -9 340 92 T505 146" stroke="var(--bg)" stroke-width="16"/>
          <path d="M-5 174 Q94 178 197 80 Q302 -9 340 92 T505 146" stroke="var(--accent)" stroke-dasharray="9 7" stroke-width="2"/>
          <path v-if="bend" d="M250 73 Q295 45 321 107" stroke="var(--amber)" stroke-width="6"/>
          <path v-if="action==='alternative'" d="M89 157 C202 178 223 211 408 158" stroke="var(--accent)" stroke-width="5" stroke-dasharray="7 8"/>
          <path v-if="action==='measure'" d="M288 26 L274 60 M279 22l18 8 M265 56l18 8" stroke="var(--text)" stroke-width="3"/>
        </g>
      </svg>
      <button type="button" :aria-pressed="!bend" @click="bend=false; action=null">01 · {{ t('Yol girişi') }}</button>
      <button type="button" :aria-pressed="bend" @click="bend=true">02 · {{ t('Viraj') }}</button>
    </div>
    <p><b>{{ t('2 Aralık · Ofis') }}</b> · {{ t('Haritadaki mevcut yol ilk seçenek olarak işaretlendi.') }}</p>
    <p v-if="bend" class="source"><b>{{ t('4 Aralık · Saha notu') }}</b> · {{ t('Virajın iç tarafında haritada görünmeyen bir duvar var. Geçiş genişliği ölçülmedi.') }}</p>
    <fieldset v-if="bend">
      <legend>{{ t('5 Aralık · Proje değerlendirmesi') }}</legend>
      <button type="button" :aria-pressed="action==='measure'" @click="action='measure'">{{ t('Ek ölçüm iste') }}</button>
      <button type="button" :aria-pressed="action==='alternative'" @click="action='alternative'">{{ t('Alternatif güzergâhı incele') }}</button>
    </fieldset>
  </section>
  <aside aria-live="polite">
    <div class="rule-label">yont.io · {{ t('Kurallı inceleme') }}</div>
    <h2>{{ t('Sonraki ekibe devir kaydı') }}</h2>
    <strong class="route-title">{{ !bend ? t('İlk rota varsayımı') : action==='measure' ? t('Ölçüm talebi') : action==='alternative' ? t('Alternatif incelemesi') : t('Genişlik bilinmiyor') }}</strong>
    <p v-if="!bend">{{ t('Giriş için yalnızca 2 Aralık haritası var. Tarihli saha gözlemini açmak için virajı seçin.') }}</p>
    <template v-else>
      <p>{{ t('Kesim 02 · 4 Aralık gözlemi, 2 Aralık haritasında yer almayan bir engel gösteriyor.') }}</p>
      <h3>{{ t('5 Aralık · Proje ekibi') }}</h3>
      <p v-if="action==='measure'">{{ t('Duvar geçişi daraltabilir. Saha ekibi en dar noktadaki net genişliği ölçüp tarihli krokiyi bu kesime eklesin.') }}</p>
      <p v-else-if="action==='alternative'">{{ t('Virajdaki açıklık belirsiz. Proje ekibi alternatif yolun kısıtlarını karşılaştırsın ve eksik ölçümü açık tutsun.') }}</p>
      <p v-else>{{ t('Bu belirsizliği gidermek için hangi adımı seçersiniz?') }}</p>
    </template>
    <p class="muted">{{ t('Taslak kayıt. Güzergâh uygunluğu onaylanmadı.') }}</p>
  </aside>
</template>
