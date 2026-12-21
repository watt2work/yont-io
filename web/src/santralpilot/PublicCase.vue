<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowDown } from 'lucide-vue-next'
import { t } from '../i18n'
import { language } from '../preferences'
import hydroImage from '../components/atlas-hydro.webp'
import hydroImage720 from '../components/atlas-hydro-720.webp'
import CaseJourney from './CaseJourney.vue'
import CaseModelProfile from './CaseModelProfile.vue'
import CaseReportVoice from './CaseReportVoice.vue'
import DemoRequestDialog from './DemoRequestDialog.vue'
import clip from './c01-public-replay.json'
import recordedSpeech from './c01-report-tr.mp3'
import { bearingFacts, computerLabel, duration, number, queues, type Run } from './metrics'
import type { TrialScope } from './journey'

// This recording is deliberately bundled. A public visit never queries a facility or a run.
const published=clip.journey.scope
const scope:TrialScope={...published,coordinates:[published.coordinates[0],published.coordinates[1]]}
const run:Run={...clip,kind:'trial',journey:{scope,events:clip.journey.events}}
const facts=bearingFacts(clip.readings)!
const delta=computed(()=>number(facts.last.value-facts.peer!.value))
const queue=queues[clip.result.queue]
const demo=ref(false)
const guide=ref<InstanceType<typeof CaseJourney>>()
</script>
<template>
  <article class="public-case">
    <header class="case-opening">
      <div class="lead">
        <small>{{ t('Hidroelektrik santrali') }} · C01 · {{ t('Sentetik HES vakası') }} · {{ t('Kaydedilmiş inceleme') }}</small>
        <h1>{{ t('Bir yatak pedi neden daha sıcak?') }}</h1>
        <p>{{ t('Dört dakikada Ünite 1’deki yatak padinin sıcaklığı {first} °C’den {last} °C’ye çıktı.').replace('{first}',number(facts.first.value)).replace('{last}',number(facts.last.value)) }} {{ t('SantralPilot ölçümleri yerelde okur. yont.io, alarmı dayanaklarıyla birlikte ilgili ekibe yönlendirir.') }}</p>
        <div class="lead-actions"><a href="#c01-guide" @click="guide?.startReview()">{{ t('Alarmdan karara ilerle') }} <ArrowDown :size="18" :stroke-width="1.7" aria-hidden="true"/></a>
          <button type="button" @click="demo=true">{{ t('Tesisim için demo iste') }}</button></div>
      </div>
      <figure><img :src="hydroImage" :srcset="`${hydroImage720} 720w, ${hydroImage} 1200w`" sizes="(max-width: 680px) 100vw, min(50vw, 656px)" :alt="t('Hidroelektrik santralinin temsili kesiti')" width="1200" height="800"><figcaption>{{ t('HES dijital ikizi') }} · {{ t('Temsili tesis kesiti') }}</figcaption></figure>
    </header>
    <CaseReportVoice id="c01-report" :text="clip.voice_report[language]" :turkish-audio="() => recordedSpeech"/>
    <CaseModelProfile/>
    <div id="c01-guide" class="guide" tabindex="-1">
      <CaseJourney ref="guide" :sites="[]" :scope="scope" :run="run" :preview="clip.readings" :archived="false" follow-id="" :state-label="t('Kaydedilmiş örnek')" published/>
    </div>
    <section class="case-proof" :aria-label="t('Kaydedilmiş denemenin sonucu')">
      <div><span>{{ t('Komşu pad ile fark') }}</span><strong>+{{ delta }} °C</strong><small>{{ facts.last.id }} − {{ facts.peer!.id }}</small></div>
      <div><span>{{ t('yont.io yönlendirmesi') }}</span><strong>{{ t(queue) }}</strong><small>{{ clip.result.sources.length }} {{ t('dayanak ölçüm') }}</small></div>
      <div><span>{{ t('Yerel modelin ilk çıktısı') }}</span><strong>{{ duration(clip.timing.first_output_ms) }}</strong><small>{{ computerLabel(clip.worker) }} · {{ t('Kaydedilmiş tek deneme') }}</small></div>
    </section>
    <section class="pilot-invite">
      <div><h2>{{ t('Aynı incelemeyi tesisinizde deneyin') }}</h2>
        <p>{{ t('Bir ünite ve sonucu bilinen bir alarm seçelim. Karar anındaki kayıtlarla yerel modeli çalıştırıp önerilen ekibi ve inceleme süresini vardiya kaydınızla karşılaştıralım.') }}</p></div>
      <div class="invite-actions"><button type="button" @click="demo=true">{{ t('Tesisim için demo iste') }}</button>
        <RouterLink :to="{name:'santralpilot',query:{lang:language}}">{{ t('Canlı denemeyi aç') }}</RouterLink></div>
    </section>
    <DemoRequestDialog v-model:open="demo" case-code="C01"/>
  </article>
</template>
<style scoped>
.public-case{max-width:82rem;margin:0 auto;min-width:0;color:var(--text)}
.case-opening{display:grid;grid-template-columns:1fr 1fr;background:var(--panel);border-block:1px solid var(--line);align-items:stretch}
.lead{align-self:center;min-width:0;padding:clamp(1.1rem,3.5vw,3.4rem)}.lead small,figcaption,.case-proof small,.case-proof span{color:var(--dim);font-size:.83rem}
.lead h1{font:650 clamp(2rem,4.3vw,4.4rem)/1.02 var(--heading-font);letter-spacing:-.045em;margin:.7rem 0 1rem;max-width:14ch}
.lead p,.pilot-invite p{line-height:1.58;max-width:65ch;margin:.55rem 0}.lead a,.invite-actions a{display:inline-flex;align-items:center;gap:.5rem;min-height:44px;color:var(--accent);font-weight:650;text-underline-offset:4px}
figure{position:relative;isolation:isolate;margin:0;min-height:15rem;overflow:hidden}figure img{width:100%;height:100%;position:absolute;inset:0;object-fit:cover;object-position:50% 46%}
figcaption{position:absolute;left:.65rem;bottom:.65rem;padding:.25rem .45rem;background:var(--panel);color:var(--text)}
.case-proof{display:grid;grid-template-columns:1fr 1.35fr 1fr;border-bottom:1px solid var(--line)}.case-proof>div{padding:clamp(.8rem,2vw,1.45rem);min-width:0}.case-proof>div+div{border-inline-start:1px solid var(--line)}
.case-proof span,.case-proof strong,.case-proof small{display:block}.case-proof strong{font:650 clamp(1.25rem,2.1vw,2.3rem)/1.1 var(--heading-font);margin:.3rem 0;overflow-wrap:break-word;font-variant-numeric:tabular-nums}
.guide{scroll-margin-top:5rem}.pilot-invite{display:flex;align-items:center;justify-content:space-between;gap:1rem 2rem;margin:1.3rem 0;padding:1.3rem 0;border-block:1px solid var(--line)}
.pilot-invite h2{font:650 clamp(1.4rem,2.6vw,2.2rem)/1.1 var(--heading-font);margin:.2rem 0}
.invite-actions{display:grid;justify-items:start;flex-shrink:0}.lead-actions{display:flex;align-items:center;gap:.4rem 1rem;flex-wrap:wrap;margin-top:.8rem}.lead-actions button,.invite-actions button{min-height:44px;background:var(--action);color:var(--on-action);border:0;border-radius:0;padding:.7rem 1.15rem;font-weight:700;cursor:pointer}
.public-case :focus-visible{outline:2px solid var(--focus);outline-offset:6px}
@media(max-width:680px){.case-opening{grid-template-columns:1fr}figure{min-height:0;aspect-ratio:2.25}.case-proof{grid-template-columns:1fr}.case-proof>div{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.1fr);gap:0 .65rem;align-items:center}.case-proof>div+div{border-inline-start:0;border-top:1px solid var(--line)}.case-proof small{grid-column:2}.case-proof strong{margin:0}.pilot-invite{display:block}.invite-actions{margin-top:1rem}}
</style>
