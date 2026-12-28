<script setup lang="ts">
import { ArrowRight, ArrowUpRight, Github } from 'lucide-vue-next'
import { demoBuild, installationGuide, repository } from '../distribution'
import { IntroMedia } from '../editionViews'
import { t } from '../i18n'
import { language } from '../preferences'
import hydroImage from '../components/atlas-hydro.webp'
import hydroImage720 from '../components/atlas-hydro-720.webp'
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
      <p class="intro-description" v-if="demoBuild">
        {{ t('Watt2Work demosunda SantralPilot AI’ı sentetik verilerle deneyin.') }}
        <span>{{ t('Kendi tesisinize kurduğunuz yont.io boş başlar.') }}</span>
      </p>
      <p v-else class="intro-description">{{ t('yont.io kendi donanımınızda çalışır. Kurulumda örnek tesis ve ölçüm yoktur. Hangi veri kaynaklarını bağlayacağınıza siz karar verirsiniz.') }}</p>
      <div class="intro-actions">
        <RouterLink v-if="demoBuild" class="intro-start" :to="{name:'decision-case',params:{scenario:'basin'}, query:{lang:language}}">
          {{ t('Başlayın') }} <ArrowRight :size="18" aria-hidden="true" />
        </RouterLink>
        <a v-else class="intro-start" :href="installationGuide(language)" target="_blank" rel="noopener noreferrer">
          {{ t('Kurulum kılavuzu') }} <ArrowUpRight :size="18" aria-hidden="true" />
        </a>
        <a :href="repository" target="_blank" rel="noopener noreferrer">
          <Github :size="18" aria-hidden="true" />{{ demoBuild ? t('GitHub’dan kurun') : t('GitHub’da İnceleyin') }}
        </a>
      </div>
      <p class="intro-credit" lang="en">yont.io <span>by watt2work</span></p>
    </div>
    <IntroMedia v-if="IntroMedia" />
    <a v-else class="intro-model" :href="(demoBuild ? '' : 'https://yont.io') + '/santralpilot/basin?lang=' + language"
      :target="demoBuild ? undefined : '_blank'" rel="noopener noreferrer">
      <img :src="hydroImage" :srcset="hydroImage720 + ' 720w, ' + hydroImage + ' 1200w'"
        sizes="(max-width: 820px) 94vw, 49vw" width="1200" height="800" fetchpriority="high"
        :alt="t('Hidroelektrik santralinin temsili kesiti')" />
      <span><b>{{ t('Sentetik demo') }}</b> {{ t('HES dijital ikizi') }} <ArrowUpRight :size="16" aria-hidden="true" /></span>
    </a>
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
.intro-credit { color:var(--text); font-weight:650; font-size:.94rem; margin:17px 0 0; }
.intro-credit span { font-size:.8rem; font-weight:500; color:var(--dim); }
.intro-model { display:grid; min-width:0; position:relative; color:var(--dim); }
.intro-model img { display:block; width:100%; height:auto; mask-image:radial-gradient(ellipse 68% 69% at center,#000 68%,transparent 100%); }
.intro-model span { display:flex; align-items:center; gap:10px; justify-self:end; font-size:.87rem; font-weight:550; }
.intro-model b { font:500 .8rem ui-monospace,monospace; color:var(--accent); border-right:1px solid var(--line); padding-right:10px; }
.intro-model:hover span { color:var(--text); }
[data-theme=light] .intro-model img { mask-image:none; border-radius:12px; }
@media (min-width:821px) and (max-width:1330px) {
  .intro-actions { gap:8px; }
  .intro-actions a { padding-inline:.7rem; gap:6px; font-size:.9rem; }
}
@media (max-width:820px), (max-height:599px) {
  .project-intro { grid-template-columns:minmax(0,1fr); gap:10px; }
  .intro-tags,.intro-credit,.expansion { display:none; }
  #project-heading { font-size:clamp(1.28rem,6.4vw,2.6rem); margin:0; }
  .intro-description { font-size:.875rem; line-height:1.38; margin:6px 0 10px; }
  .intro-actions { gap:6px; }
  .intro-actions a { min-height:44px; padding:.5rem .7rem; font-size:.9rem; gap:6px; }
  .intro-model { justify-items:center; gap:4px; }
  .intro-model img { width:min(100%,clamp(105px, (100svh - 670px) * 1.5, 480px)); }
  .intro-model span { justify-self:center; }
}
@media (max-width:820px) and (max-height:800px), (max-height:599px) {
  .project-intro { gap:6px; }
  .intro-description { margin:4px 0 6px; line-height:1.35; }
  .intro-description span { display:none; }
}
@media (max-width:420px), (max-height:599px), (min-width:821px) and (max-width:880px) {
  .intro-actions a { padding-inline:.5rem; font-size:.85rem; }
  .intro-actions svg { display:none; }
}
/* Keep the actions and media side by side on short phones. */
@media (max-width:820px) and (max-height:639px), (max-width:350px) and (max-height:680px), (max-height:599px) {
  .project-intro { grid-template-columns:max-content minmax(0,1fr); gap:4px 8px; }
  .intro-copy { display:contents; }
  #project-heading,.intro-description { grid-column:1/-1; }
  .intro-description { font-size:.8125rem; line-height:1.3; margin:0; }
  .intro-actions { display:grid; gap:4px; }
  .intro-model img { width:72px; }
  .intro-model span { display:grid; gap:2px; text-align:center; font-size:.8rem; }
  .intro-model b { border:0; padding:0; }
  .intro-model svg { display:none; }
}
@media (min-width:560px) and (max-height:599px) {
  .project-intro { grid-template-columns:minmax(0,2fr) minmax(0,1fr); }
  .intro-copy { display:block; }
  #project-heading { font-size:clamp(1.25rem,3.3vw,2rem); }
  .intro-description { margin:2px 0; }
  .intro-actions { display:flex; }
}
@media (min-width:560px) and (max-height:369px) {
  #project-heading { font-size:1.25rem; }
  .intro-description { display:none; }
  .intro-actions { margin-top:3px; }
  .intro-model img { width:44px; }
}
</style>
