<script setup lang="ts">
import { t } from '../i18n'
</script>

<template>
  <section class="model-profile" :aria-label="t('Tesisinizde yerel yapay zekâ')">
    <div>
      <h2>{{ t('Verileriniz sizde kalır') }}</h2>
      <p>{{ t('Tesis kurulumunda modeliniz, izin verdiğiniz kayıtlarla yerelde eğitilir ve yine yerelde kullanımınıza açılır. Ortak eğitim için ayrıca onayınız gerekir.') }}</p>
    </div>
    <div>
      <h2>{{ t('Tek ekran kartında eğitim, Mac mini’de çıkarım') }}</h2>
      <p>{{ t('Bu pilotta Qwen3.5-4B modelinin yalnızca LoRA adaptörü eğitildi. Alarm değerlendirmesini Mac mini M4 çalıştırıyor.') }}</p>
      <dl>
        <div><dt>{{ t('Eğitim') }}</dt><dd>{{ t('16 GB ekran kartı') }}</dd></div>
        <div><dt>{{ t('Çıkarım') }}</dt><dd>{{ t('24 GB birleşik bellek') }}</dd></div>
      </dl>
    </div>
  </section>
</template>

<style scoped>
.model-profile{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));border-block-end:1px solid var(--line);color:var(--text)}
.model-profile>div{min-width:0;padding:clamp(.9rem,2vw,1.55rem)}.model-profile>div+div{border-inline-start:1px solid var(--line)}
.model-profile h2{margin:0;font:650 clamp(1.1rem,1.75vw,1.45rem)/1.22 var(--heading-font)}
.model-profile p{max-width:60ch;margin:.4rem 0;line-height:1.48;color:var(--dim)}
.model-profile dl{display:flex;flex-wrap:wrap;gap:.35rem 1.35rem;margin:.55rem 0 0}.model-profile dl div{display:flex;align-items:baseline;flex-wrap:wrap;gap:.3rem}
.model-profile dt{color:var(--dim);font-size:.85rem}.model-profile dd{margin:0;font:650 1rem var(--heading-font)}
@media(max-width:650px){.model-profile{grid-template-columns:minmax(0,1fr)}.model-profile>div+div{border-inline-start:0;border-block-start:1px solid var(--line)}}
</style>
