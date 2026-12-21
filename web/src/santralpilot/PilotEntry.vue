<script setup lang="ts">
import { ref, useId } from 'vue'
import { ArrowRight } from 'lucide-vue-next'
import { RouterLink } from 'vue-router'
import { language } from '../preferences'
import { t } from '../i18n'
import hydroImage from '../components/atlas-hydro.webp'
import hydroImage320 from '../components/atlas-hydro-320.webp'
import hydroImage720 from '../components/atlas-hydro-720.webp'
import DemoRequestDialog from './DemoRequestDialog.vue'

defineProps<{ current?: boolean; overview?: boolean }>()
const heading = useId()
const showDemo = ref(false)
</script>

<template>
  <section class="pilot-entry" :aria-labelledby="heading">
    <img v-if="overview" src="/case-images/C01.webp" :alt="t('HES yatak pedi sıcaklık sapması')" width="320" height="240" />
    <img v-else :src="hydroImage" :srcset="`${hydroImage320} 320w, ${hydroImage720} 720w, ${hydroImage} 1200w`" sizes="128px" :alt="t('Hidroelektrik santralinin temsili kesiti')" width="1200" height="800" />
    <div class="entry-copy">
      <h2 :id="heading" :aria-label="t('SantralPilot AI')"><span class="entry-name">{{ t('SantralPilot AI') }}</span><span class="entry-short">C01 · {{ t('HES') }}</span></h2>
      <p>{{ t('Sentetik C01 vakasında bir türbin yatağının sıcaklık alarmını ölçümlerle inceleyin.') }}</p>
      <div class="entry-links"><RouterLink class="case-link" :to="{name:'c01-story',query:{lang:language}}">{{ t('C01 vakasını incele') }}</RouterLink>
        <RouterLink class="battery-link" :aria-label="t('İrem’in batarya dijital ikizleri')" :to="{name:'battery-showcase',query:{lang:language}}">
          <span class="battery-full">{{ t('İrem’in batarya dijital ikizleri') }}</span><span class="battery-short">{{ t('İrem’in batarya ikizleri') }}</span>
        </RouterLink></div>
    </div>
    <div class="entry-actions">
      <RouterLink v-if="current" :to="{name:'decision-case',params:{scenario:'well'},query:{lang:language}}">{{ t('Etkileşimli vakalar') }}</RouterLink>
      <button type="button" aria-haspopup="dialog" @click="showDemo = true">
        {{ t('Demo talep edin') }}<ArrowRight :size="17" :stroke-width="1.7" aria-hidden="true" />
      </button>
      <RouterLink v-if="!current" :to="{name:'santralpilot', query:{lang:language}}">{{ t('Denemeyi aç') }}</RouterLink>
      <span v-else>{{ t('C01 denemesini açmak veya erişim istemek için giriş yapın.') }}</span>
    </div>
    <DemoRequestDialog v-model:open="showDemo" />
  </section>
</template>

<style scoped>
.pilot-entry{display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;gap:.5rem .85rem;min-width:0;
  border:1px solid var(--tint-border);padding:.8rem;
  background:var(--tint);color:var(--text)}
.pilot-entry>img{width:clamp(72px,8vw,128px);height:auto;aspect-ratio:4/3;object-fit:cover}
.entry-copy h2{margin:0;font:700 clamp(1.08rem,1.55vw,1.55rem)/1.13 var(--heading-font);color:var(--text);overflow-wrap:break-word;text-wrap:balance}
.entry-copy .case-link{display:inline-flex;align-items:center;min-height:44px;color:var(--accent);font-weight:650;text-underline-offset:3px;font-size:.85rem}.case-link:focus-visible{outline:2px solid var(--focus);outline-offset:6px}
.entry-links{display:flex;align-items:center;gap:.35rem .8rem}.entry-links a{min-width:0;white-space:normal;line-height:1.17}
.entry-copy .battery-link{display:inline-flex;align-items:center;min-height:44px;font-size:.82rem;color:var(--dim);text-underline-offset:3px}.battery-link:focus-visible{outline:2px solid var(--focus);outline-offset:6px}
.battery-short,.entry-short{display:none}
.entry-copy p,.entry-actions>span{margin:.35rem 0 0;color:var(--dim);font-size:.85rem;line-height:1.35}
.entry-actions{grid-column:1/-1;display:flex;align-items:center;flex-wrap:wrap;gap:.25rem .85rem}
.entry-actions>button,.entry-actions>a{display:inline-flex;align-items:center;justify-content:center;gap:.55rem;min-height:44px;
  font-size:.875rem;font-weight:700;line-height:1.15}
.entry-actions>button{background:var(--action);color:var(--on-action);border:1px solid var(--action);border-radius:0;padding:.45rem .85rem;cursor:pointer}
.entry-actions>button:hover{background:var(--action-hover)}
.entry-actions>a{color:var(--text);text-decoration:underline;text-underline-offset:3px}
.entry-actions>:is(button,a):focus-visible{outline:2px solid var(--focus);outline-offset:6px}
.entry-actions>span{flex:1 1 13rem;margin:0}
@media(max-width:455px){.pilot-entry{gap:.35rem .55rem;padding:.62rem}.entry-copy h2{font-size:1.08rem}.entry-copy p{font-size:.8rem}.entry-actions>button{padding-inline:.6rem}}
@media(max-width:335px){.entry-actions:has(>a){display:grid;grid-template-columns:minmax(0,1.16fr) minmax(0,.84fr);gap:.25rem}
  .entry-actions:has(>a)>button{padding-inline:.25rem}.entry-actions:has(>a)>button svg{display:none}}
@media(max-height:510px), (max-height:600px) and (min-aspect-ratio:1/1){.landing-copy .pilot-entry{gap:.15rem .6rem;padding:.3rem .55rem}.landing-copy .pilot-entry img{width:42px}
  .landing-copy .entry-copy p{display:none}.landing-copy .entry-copy h2{font-size:1rem}}
@media(max-height:390px) and (min-aspect-ratio:1/1){.landing-copy .pilot-entry>img{display:none}
  .landing-copy .pilot-entry{grid-template-columns:minmax(0,1fr) minmax(0,1.25fr)}
  .landing-copy .entry-copy h2{font-size:clamp(.8rem,2.5vw,1.1rem)}
  .landing-copy .entry-actions{grid-column:2;display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,.85fr);gap:3px}
  .landing-copy .entry-actions>:is(button,a){font-size:clamp(.75rem,1.7vw,.88rem);padding-inline:2px}
  .landing-copy .entry-actions>button svg{display:none}}
@media(max-height:390px) and (min-aspect-ratio:1/1), (max-height:420px) and (max-width:335px){
  .landing-copy .entry-copy{position:relative;min-height:44px;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center}
  .landing-copy .entry-links{display:contents}
  .landing-copy .entry-copy h2{text-decoration:underline;text-underline-offset:3px}
  .landing-copy .entry-copy .case-link{position:absolute;inset-block:0;inset-inline-start:0;width:57%;font-size:0}
  .landing-copy .entry-copy .battery-link{font-size:.7rem;line-height:1.1;max-width:9ch;margin-inline-start:.32rem}
  .landing-copy .entry-name{display:none}.landing-copy .entry-short{display:inline}
}
@media(max-width:600px),(max-height:440px){.battery-full{display:none}.battery-short{display:inline}.entry-links{gap:.4rem}}
@media(max-width:420px) and (max-height:680px){.landing-copy .entry-copy p{display:none}.landing-copy .pilot-entry>img{width:48px}.landing-copy .entry-links{font-size:.78rem}}
</style>
