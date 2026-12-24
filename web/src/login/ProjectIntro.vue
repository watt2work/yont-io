<script setup lang="ts">
import { ArrowRight, ArrowUpRight, Github } from 'lucide-vue-next'
import { t } from '../i18n'
import { language } from '../preferences'
import hydroImage from '../components/atlas-hydro.webp'
import hydroImage720 from '../components/atlas-hydro-720.webp'

const repository = 'https://github.com/watt2work/yont-io'
</script>

<template>
  <section class="project-intro" aria-labelledby="project-heading">
    <div class="intro-copy">
      <div class="intro-tags">
        <span>{{ t('Açık Kaynak') }}</span><a :href="'/licenses/index.html#' + language">Apache 2.0</a>
        <span>{{ t('Yerel Kurulum') }}</span><span>{{ t('Endüstriyel Yapay Zekâ') }}</span>
      </div>
      <h1 id="project-heading">{{ t('Kendi yapay zekânı şekillendir.') }}</h1>
      <p class="expansion">{{ t('Endüstriyel işletmeler için açık kaynak yapay zekâ araç seti.') }}</p>
      <p class="intro-description">{{ t('Kendi donanımınız üzerinde çalışan endüstriyel yapay zekâ sistemleri kurun. Fabrikanızın verilerini ve mühendislik tecrübenizi sahada çalışan çözümlere dönüştürün.') }}</p>
      <div class="intro-actions">
        <RouterLink class="intro-start" :to="{name:'decision-case',params:{scenario:'basin'}, query:{lang:language}}">
          {{ t('Başlayın') }} <ArrowRight :size="18" aria-hidden="true" />
        </RouterLink>
        <a :href="repository" target="_blank" rel="noopener noreferrer">
          <Github :size="18" aria-hidden="true" />{{ t('GitHub’da İnceleyin') }}
        </a>
      </div>
      <p class="intro-credit">{{ t('Bir Watt2Work açık kaynak projesi.') }}</p>
    </div>
    <RouterLink class="intro-model" :to="{name:'decision-case',params:{scenario:'basin'},query:{lang:language}}">
      <img :src="hydroImage" :srcset="hydroImage720 + ' 720w, ' + hydroImage + ' 1200w'"
        sizes="(max-width: 820px) 94vw, 49vw" width="1200" height="800" fetchpriority="high"
        :alt="t('Hidroelektrik santralinin temsili kesiti')" />
      <span><b>01</b> {{ t('HES dijital ikizi') }} <ArrowUpRight :size="16" aria-hidden="true" /></span>
    </RouterLink>
  </section>
</template>

<style scoped>
.project-intro { display:grid; gap:2%; grid-template-columns:minmax(0,1fr) minmax(0,1.1fr); align-items:center; }
.intro-copy { min-width:0; position:relative; z-index:1; }
.intro-tags,.intro-actions { display:flex; flex-wrap:wrap; align-items:center; gap:8px; }
.intro-tags > * { font:500 clamp(11px,.85vw,13px)/1.3 ui-monospace,monospace; color:var(--dim);
  padding:.3em .54em; background:var(--surface); border-radius:4px; }
.intro-tags a:hover { color:var(--text); text-decoration:underline; }
#project-heading { margin:clamp(20px,2vw,32px) 0 12px; font:700 clamp(2.6rem,4.55vw,4.7rem)/1.03 var(--heading-font);
  letter-spacing:-.066em; text-wrap:balance; }
.expansion { font:600 clamp(1.05rem,1.45vw,1.4rem)/1.3 var(--body-font); letter-spacing:-.02em; margin:0; text-wrap:balance; }
.intro-description { color:var(--dim); font-size:clamp(1rem,1.17vw,1.16rem); line-height:1.55; max-width:55ch; margin:18px 0 24px; }
.intro-actions { gap:12px; }
.intro-actions a { display:inline-flex; align-items:center; justify-content:center; gap:10px; font-size:.96rem; font-weight:650;
  color:var(--text); min-height:46px; padding:.62rem 1.1rem; border-radius:7px; border:1px solid var(--line); }
.intro-actions a:hover { background:var(--hover); }
.intro-actions .intro-start { color:#08182e; background:#83b6ff; border-color:transparent; }
.intro-actions .intro-start:hover { background:#b0ceff; }
.intro-credit { color:var(--dim); font-size:.88rem; font-style:italic; margin:17px 0 0; }
.intro-model { display:grid; min-width:0; position:relative; color:var(--dim); }
.intro-model img { display:block; width:100%; height:auto; mask-image:radial-gradient(ellipse 68% 69% at center,#000 68%,transparent 100%); }
.intro-model span { display:flex; align-items:center; gap:10px; justify-self:end; font-size:.87rem; font-weight:550; }
.intro-model b { font:500 .8rem ui-monospace,monospace; color:var(--accent); border-right:1px solid var(--line); padding-right:10px; }
.intro-model:hover span { color:var(--text); }
:global([data-theme=light]) .intro-model img { mask-image:none; border-radius:12px; margin-bottom:12px; }
@media (max-width:820px) {
  .project-intro { grid-template-columns:minmax(0,1fr); gap:14px; }
  .intro-model { max-width:520px; justify-self:center; }
  .intro-description { margin:12px 0 16px; }
  .intro-credit { margin-top:12px; }
  .intro-tags,.intro-actions { gap:6px; }
  .intro-actions a { padding:.5rem .8rem; font-size:.9rem; }
}
</style>
