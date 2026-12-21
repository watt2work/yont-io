<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import { locale } from '../preferences'
import { bearingFacts, computerLabel, duration, number, queues, times, type Run } from './metrics'
import RunTiming from './RunTiming.vue'
const props=defineProps<{run:Run|null;runs:Run[];now:string;stateLabel:string;errorLabel:string;screenMs?:number;archived?:boolean}>()
const outcome=computed(()=>props.run?.state==='done' ? props.run.result : null)
const facts=computed(()=>{
  const ids=new Set(outcome.value?.sources || [])
  return bearingFacts((props.run?.readings || []).filter(r=>ids.has(r.id)))
})
const sign=(n:number)=>(n>0?'+':'')+number(n)
const recent=computed(()=>props.runs.filter(r=>r.kind==='trial'&&r.state==='done')
  .map(r=>times(r,props.now).total).filter(v=>Number.isFinite(v)&&v>=0).sort((a,b)=>a-b))
const quantile=(q:number)=>recent.value[Math.max(0,Math.ceil(q*recent.value.length)-1)]
</script>
<template>
  <section class="outcome" aria-labelledby="latest-c01">
    <div class="meta"><span>{{ t(archived?'C01 vaka akışı':'Son C01 sonucu') }}</span><span v-if="run">{{ computerLabel(run.worker) }} · {{ t(stateLabel) }}</span></div>
    <div aria-live="polite"><h2 id="latest-c01">{{ outcome?.queue ? t(queues[outcome.queue]) : run ? t(stateLabel) : t('İlk C01 denemesi') }}</h2>
      <p v-if="outcome?.queue">{{ t('Gölge öneri') }} · {{ t('HES yatak pedi sıcaklık sapması') }}</p>
      <p v-else-if="errorLabel">{{ t(errorLabel) }}</p>
      <p v-else-if="!run">{{ t('Sonucu görmek için sentetik vakayı çalıştırın.') }}</p></div>
    <div v-if="facts" class="facts">
      <div v-if="facts.span>0"><small>{{ t('Pad sıcaklık değişimi') }}</small>
        <strong>{{ sign(facts.last.value-facts.first.value) }} °C</strong>
        <span>{{ number(facts.first.value) }} → {{ number(facts.last.value) }} °C · {{ number(facts.span/60) }} {{ t('dk') }}</span></div>
      <div v-if="facts.peer"><small>{{ t('Komşu pad ile fark') }}</small>
        <strong>{{ sign(facts.last.value-facts.peer.value) }} °C</strong>
        <span>{{ number(facts.last.value) }} / {{ number(facts.peer.value) }} °C · {{ facts.last.id }}, {{ facts.peer.id }}</span></div>
    </div>
    <div v-if="run?.reviewed_queue && outcome?.model_queue" class="review">
      <strong>{{ t(outcome.model_queue===run.reviewed_queue?'Model önerisi uzman kararıyla uyumlu':'Model önerisi uzman kararından farklı') }}</strong>
      <p>{{ t('Model önerisi') }} · {{ t(queues[outcome.model_queue]) }}. {{ t('Uzmanın onayladığı kuyruk') }} · {{ t(queues[run.reviewed_queue]) }}.</p>
      <p>{{ t('Uzman pad boşluğu ayar bozukluğunu olası neden olarak kaydetti. Bakım sonucu bilinmiyor.') }}</p>
    </div>
    <template v-if="outcome"><p class="check" v-for="check in outcome.measurement_checks" :key="check.kind">
      {{ t(({calibration:'Kalibrasyon kaydı doğrulanmalı',quality:'Ölçüm kalitesi doğrulanmalı',context:'Eksik ölçüm bağlamı incelenmeli'} as Record<string,string>)[check.kind] || check.kind) }}</p>
      <p class="refs">{{ t('Dayanak ölçümler') }} · {{ outcome.sources?.join(', ') }}</p></template>
    <div class="run"><slot /></div>
    <dl v-if="run" class="clocks">
      <div><dt>{{ t('Kuyrukta bekleme') }}</dt><dd>{{ duration(times(run,now).wait) }}</dd></div>
      <div><dt>{{ t('İlk yanıt parçası') }}</dt><dd>{{ duration(run.timing?.first_output_ms) }}</dd></div>
      <div><dt>{{ t('Uçtan uca süre') }}</dt><dd>{{ duration(times(run,now).total) }}</dd></div>
    </dl>
    <template v-if="run"><p class="identity">{{ t('Çalıştırma kimliği') }} {{ run.id }} · {{ new Date(run.updated_at).toLocaleString(locale) }}</p>
      <RunTiming :run="run" :now="now" :screen-ms="screenMs"/></template>
    <small v-if="recent.length">{{ t('Yakın C01 süreleri') }} · n={{ recent.length }} · p50 {{ duration(quantile(.5)) }} · p95 {{ duration(quantile(.95)) }}</small>
  </section>
</template>
<style scoped>
.outcome{min-width:0;padding:clamp(.85rem,2vw,1.6rem);background:var(--panel);border:1px solid var(--line);border-top:3px solid var(--accent)}
.meta{display:flex;justify-content:space-between;align-items:center;gap:.5rem;flex-wrap:wrap;color:var(--dim);font-size:.83rem}
h2{font-size:clamp(1.55rem,3vw,2.45rem);line-height:1.12;margin:.85rem 0 .45rem;letter-spacing:-.025em}
p{margin:.4rem 0;color:var(--dim)}.facts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem;border-block:1px solid var(--line);margin:1rem 0;padding:.8rem 0}
.facts strong,.facts span,.facts small{display:block}.facts strong{font-size:clamp(1.25rem,2.8vw,1.8rem);font-variant-numeric:tabular-nums;margin:.3rem 0}.facts span,small,.refs,.identity{font-size:.78rem;color:var(--dim)}
.check{border:1px solid color-mix(in srgb,var(--amber) 45%,var(--line));border-radius:4px;background:color-mix(in srgb,var(--amber) 9%,var(--panel));padding:.3rem .6rem;color:var(--amber)}.run{margin:.85rem 0}.identity{overflow-wrap:anywhere}
.review{margin:.8rem 0}.review p{font-size:.85rem}
.clocks{display:flex;flex-wrap:wrap;gap:.45rem 1.2rem;margin:.9rem 0}.clocks dt{font-size:.78rem;color:var(--dim)}.clocks dd{margin:.12rem 0 0;font-weight:650;font-variant-numeric:tabular-nums}
@media(max-width:400px){.facts{grid-template-columns:1fr}}
</style>
