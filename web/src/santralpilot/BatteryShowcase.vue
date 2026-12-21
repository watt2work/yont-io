<script setup lang="ts">
import { defineAsyncComponent, ref } from 'vue'
import { t } from '../i18n'
import { language } from '../preferences'
import batteryImage from '../plants/solar/media/detail-storage.webp'

const StorageTwin = defineAsyncComponent(()=>import('../plants/storage/StorageTwin.vue'))
const open = ref(false)
</script>

<template>
  <section class="battery-showcase" aria-labelledby="battery-title">
    <RouterLink :to="{name:'c01-story',query:{lang:language}}">{{ t('HES vakasına dön') }}</RouterLink>
    <header><div>
      <h1 id="battery-title">{{ t('İrem’in batarya dijital ikizleri') }}</h1>
      <p>{{ t('Bir enerji depolama sahasını üç boyutlu gezin veya bir hücrenin ısınmasının rafa ve tesise nasıl yansıdığını inceleyin. Model temsili verilerle çalışır.') }}</p>
    </div><img :src="batteryImage" width="1200" height="800" :alt="t('Açık bir enerji depolama konteynerinde batarya rafları')"></header>
    <div class="models">
      <section><h2>{{ t('Depolama tesisinden hücreye') }}</h2>
        <p>{{ t('Tesis, konteyner, raf, modül ve hücre arasında ilerleyin. Sunum turunda bir hücrenin ısınmasını ve sıcaklık haritasını izleyin.') }}</p>
        <button type="button" aria-controls="battery-example" :aria-expanded="open" @click="open=!open">{{ t(open?'Modeli kapat':'Depolama tesisi modelini aç') }}</button>
      </section>
    </div>
    <div id="battery-example"><Suspense v-if="open"><StorageTwin demonstration/><template #fallback><p role="status">{{ t('Batarya modeli yükleniyor…') }}</p></template></Suspense></div>
  </section>
</template>

<style scoped>
.battery-showcase{max-width:82rem;margin:auto;color:var(--text);min-width:0;overflow-wrap:break-word}
.battery-showcase>a,.models a,.models button{display:inline-flex;align-items:center;min-height:44px;font-weight:650}.battery-showcase>a,.models a{color:var(--accent);text-underline-offset:4px}
.battery-showcase header{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);background:var(--panel);border-block:1px solid var(--line);min-height:13rem}
.battery-showcase header>div{align-self:center;padding:clamp(1rem,3vw,2.5rem)}.battery-showcase header img{width:100%;height:100%;max-height:19rem;object-fit:cover}
.battery-showcase header h1{font:650 clamp(1.85rem,3.7vw,3.4rem)/1.06 var(--heading-font);margin:0;max-width:18ch}
.battery-showcase header p,.models p{line-height:1.55;max-width:60ch;margin:.6rem 0}
.models{display:grid;grid-template-columns:minmax(0,1fr);border-bottom:1px solid var(--line)}.models section{padding:clamp(1rem,2vw,1.6rem)}.models section+section{border-inline-start:1px solid var(--line)}
.models h2{font:650 clamp(1.1rem,2vw,1.4rem)/1.22 var(--heading-font);margin:0}.models button{background:var(--action);color:var(--on-action);border:0;border-radius:0;padding:.6rem 1rem;cursor:pointer}
.battery-showcase>:is(a,header) :focus-visible,.battery-showcase>a:focus-visible,.models :focus-visible{outline:2px solid var(--focus);outline-offset:6px}
@media(max-width:650px){.battery-showcase header,.models{grid-template-columns:minmax(0,1fr)}.battery-showcase header img{aspect-ratio:3;max-height:10rem}.models section+section{border-inline-start:0;border-top:1px solid var(--line)}}
</style>
