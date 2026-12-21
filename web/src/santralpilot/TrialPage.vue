<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { ApiError, identity, request } from '../api'
import { t } from '../i18n'
import { language, locale } from '../preferences'
import ResourceMonitor from './ResourceMonitor.vue'
import CaseJourney from './CaseJourney.vue'
import CaseModelProfile from './CaseModelProfile.vue'
import type { TrialScope } from './journey'
import type { PlatformSite } from '../platform'
defineProps<{sites:PlatformSite[]}>()
import TrialOutcome from './TrialOutcome.vue'
import RunTiming from './RunTiming.vue'
import AnalysisResult from './AnalysisResult.vue'
import hydroImage from '../components/atlas-hydro.webp'
import { computerLabel, queues, type Kind, type Reading, type Run, type Worker } from './metrics'

type Applicant = { subject:string; display_name:string; state:string; expires_at:string|null }
type Status = { access:string; expires_at:string|null; admin:boolean; workers:Worker[]; readings:Reading[]; runs:Run[]; latest_trial:Run|null; preview_scope?:TrialScope; server_time:string }
const base = '/santralpilot'
const data = ref<Status>(), people = ref<Applicant[]>([]), pending = ref(false), notice = ref(''), loading = ref(true)
const abort = new AbortController()
const historical=ref<Run|null>(null),followId=ref(''),guide=ref<HTMLElement>()
let selection=0
const selected=computed(()=>{
  if(historical.value) return historical.value
  const run=data.value?.latest_trial
  if(pending.value && followId.value && run?.id!==followId.value) return null
  return run || null
})
const scope=computed(()=>selected.value?.journey?.scope || data.value?.preview_scope)
async function showRun(id:string) {
  const version=++selection
  try {
    const run=await request<Run>(base+'/runs/'+encodeURIComponent(id),'GET',undefined,abort.signal)
    if(version!==selection||!canRun.value)return
    historical.value=run;followId.value='';guide.value?.scrollIntoView({block:'start'})
  }catch{if(version===selection&&!abort.signal.aborted)notice.value='Çalıştırma kaydı açılamadı.'}
}
function latest(){selection++;historical.value=null}
const screenTimes=ref<Record<string,number>>({})
let visibleRun:{id:string;start:number}|undefined
function visibility(){if(document.hidden) visibleRun=undefined}
onMounted(()=>document.addEventListener('visibilitychange',visibility))
onBeforeUnmount(()=>document.removeEventListener('visibilitychange',visibility))
watch(data,next=>{
  if(!next || (!next.admin && next.access!=='approved')){visibleRun=undefined;screenTimes.value={};latest();followId.value='';return}
  const tracked=visibleRun
  if(!tracked || !next.runs.some(r=>r.id===tracked.id && ['done','failed','cancelled'].includes(r.state)))return
  requestAnimationFrame(()=>requestAnimationFrame(()=>{
    if(visibleRun!==tracked || document.hidden || abort.signal.aborted)return
    screenTimes.value={...screenTimes.value,[tracked.id]:performance.now()-tracked.start}
    visibleRun=undefined
  }))
},{flush:'post'})
const actions: Record<Kind,string> = { trial:'C01 denemesini çalıştır', benchmark:'EN/TR yönlendirme testini çalıştır', detector:'Dedektör tasarla ve tekrar oynat', train:'20 adımlık LoRA denemesi başlat' }
const states:Record<string,string> = {none:'Başvuru yok',pending:'Yönetici onayı bekleniyor',approved:'Deneme açık',expired:'Erişim süresi doldu',rejected:'Başvuru reddedildi',revoked:'Erişim geri alındı',queued:'Sırada',running:'Yürütülüyor',done:'Tamamlandı',failed:'Çalıştırma başarısız',cancelled:'Çalıştırma iptal edildi'}
const signals:Record<string,string> = {pad_c:'Pad sıcaklığı',peer_c:'Komşu pad sıcaklığı',oil_c:'Yağ sıcaklığı',load_mw:'Ünite yükü',cooling_lps:'Soğutma debisi'}
const errors:Record<string,string> = {model_unavailable:'Makine çevrimdışı. Bağlantı kurulduğunda tekrar deneyin.',worker_timeout:'Makine zaman aşımına uğradı.',invalid_response:'Model geçerli yanıt üretemedi.',execution_failed:'Çalıştırma başarısız'}
const canRun = computed(()=> data.value?.admin || data.value?.access === 'approved')
const busy = computed(()=> data.value?.runs.some(r=>r.state==='running'||r.state==='queued'))
const adminKinds: Kind[]=['benchmark','detector','train']
const latestAnalysis=computed(()=>{
  const latest=data.value?.runs[0]
  return latest && latest.kind!=='trial' ? latest : null
})
const online=(name:string)=>Boolean(data.value?.workers.some(w=>w.name===name && w.online))
const displayDate=(v:string)=>new Date(v).toLocaleString(locale.value)
const num=(v:number|null)=>v===null?'—':v.toLocaleString(locale.value,{maximumFractionDigits:3})
let sequence=0, timer:ReturnType<typeof setTimeout>
async function load() {
  const seq=++sequence
  try {
    const next=await request<Status>(base,'GET',undefined,abort.signal)
    const applicants=next.admin ? await request<Applicant[]>(base+'/requests','GET',undefined,abort.signal) : []
    if (seq===sequence && !abort.signal.aborted) { data.value=next; people.value=applicants; if(notice.value==='Deneme ayrıntıları yüklenemedi.') notice.value='' }
  } catch { if(seq===sequence && !abort.signal.aborted) { data.value=undefined;people.value=[];notice.value='Deneme ayrıntıları yüklenemedi.' } }
  finally { if(seq===sequence) loading.value=false }
}
async function poll() { await load(); if(!abort.signal.aborted) timer=setTimeout(poll, busy.value ? 2000 : 6000) }
onMounted(poll)
onBeforeUnmount(()=>{abort.abort();clearTimeout(timer);sequence++})
async function act(path:string,method:string,body?:unknown) {
  if (pending.value) return
  pending.value=true; notice.value=''
  const start=performance.now()
  try {
    const response=await request<{id?:string}>(base+path,method,body,abort.signal)
    if(path==='/runs' && response.id){
      if((body as {kind:Kind})?.kind==='trial'){latest();followId.value=response.id}
      if(!document.hidden)visibleRun={id:response.id,start}
    }
  }
  catch(e) { const status=e instanceof ApiError ? e.status : 0
    notice.value=({403:'Erişim değişti. Sayfa yenilendi.',409:'Başka bir çalıştırma veya karar zaten işleniyor.',429:'İstek sınırına ulaşıldı. Daha sonra tekrar deneyin.',503:'Makine çevrimdışı. Bağlantı kurulduğunda tekrar deneyin.'} as Record<number,string>)[status] || 'İşlem tamamlanamadı.' }
  finally { if(!abort.signal.aborted) {await load();pending.value=false} }
}
function decide(person:Applicant,state:string) { return act('/requests/'+encodeURIComponent(person.subject),'PUT',{state,days:7}) }
</script>
<template>
  <article class="sp">
    <header class="trial-intro"><div>
      <small>{{ t('Hidroelektrik santrali') }} · C01 · {{ t('Sentetik HES vakası') }}</small><h1 class="trial-title">{{ t('SantralPilot AI Denemesi') }}</h1>
      <h2>{{ t('Bir yatak pedi neden daha sıcak?') }}</h2>
      <p>{{ t('Önce alarmın neden inceleme gerektirdiğini görün. Ardından yatak grubuna gidin, ölçümleri karşılaştırın ve yerel modelin hangi ekibi önerdiğini inceleyin. Her adımı siz ilerletirsiniz.') }}</p>
      <div class="intro-links">
        <RouterLink :to="{name:'decision-case',params:{scenario:'well'},query:{lang:language}}">{{ t('Etkileşimli vakalar') }}</RouterLink>
        <a v-if="canRun && scope" href="#c01-live-guide">{{ t('İncelemeye geç') }}</a>
        <RouterLink :to="{name:'c01-story',query:{lang:language}}">{{ t('Kaydedilmiş örneği incele') }}</RouterLink></div>
    </div><figure><img :src="hydroImage" :alt="t('Hidroelektrik santralinin temsili kesiti')" width="1200" height="800"><figcaption>{{ t('HES dijital ikizi') }} · {{ t('Temsili tesis kesiti') }}</figcaption></figure></header>
    <CaseModelProfile/>
    <p v-if="notice" role="alert">{{ t(notice) }}</p>
    <p v-if="loading" role="status">{{ t('Yükleniyor…') }}</p>
    <template v-if="data">
      <section v-if="!data.admin"><h2>{{ t('Deneme erişiminiz') }}</h2>
        <p role="status">{{ t(states[data.access]) }}<template v-if="data.expires_at"> · {{ t('Erişim bitişi') }} {{ displayDate(data.expires_at) }}</template></p>
        <button type="button" v-if="!['approved','pending'].includes(data.access)" :disabled="pending" @click="act('/requests','POST')">{{ t('Deneme erişimi iste') }}</button>
      </section>
      <div id="c01-live-guide" tabindex="-1" ref="guide" v-if="canRun && scope">
        <CaseJourney :sites="sites" :scope="scope" :run="selected" :preview="data.readings" :archived="!!historical" :follow-id="followId" :state-label="states[selected?.state || ''] || ''" @latest="latest">
          <button type="button" class="primary-run" :disabled="pending||busy||!online('inference-mac')" @click="act('/runs','POST',{kind:'trial',language})">{{ t(actions.trial) }}</button>
          <small v-if="!online('inference-mac')" role="status">{{ t('Yerel model bağlantısı bekleniyor.') }}</small>
        </CaseJourney>
      </div>
      <div class="overview" v-if="canRun">
        <div class="case">
          <TrialOutcome :run="selected" :runs="data.runs" :now="data.server_time" :screen-ms="screenTimes[selected?.id || '']"
            :archived="!!historical" :state-label="states[selected?.state || ''] || ''" :error-label="errors[selected?.error || ''] || ''">
            <button v-if="!scope" type="button" class="primary-run" :disabled="pending||busy||!online('inference-mac')" @click="act('/runs','POST',{kind:'trial',language})">{{ t(actions.trial) }}</button>
          </TrialOutcome>
          <section class="analysis-result" v-if="latestAnalysis">
            <small>{{ t('Son yönetici çalıştırması') }} · {{ computerLabel(latestAnalysis.worker) }}</small>
            <h2>{{ t(actions[latestAnalysis.kind]) }}</h2>
            <p role="status">{{ t(states[latestAnalysis.state]) }}</p>
            <p v-if="latestAnalysis.error">{{ t(errors[latestAnalysis.error]) }}</p>
            <AnalysisResult v-if="latestAnalysis.result" :result="latestAnalysis.result"/>
            <RunTiming :run="latestAnalysis" :now="data.server_time" :screen-ms="screenTimes[latestAnalysis.id]"/>
          </section>
          <details class="evidence"><summary>{{ t('Dayanak ölçümler') }} ({{ data.readings.length }})</summary>
        <table><caption>{{ t('Dayanak ölçümler') }}</caption><thead><tr><th>{{ t('Ölçüm kaynağı') }}</th><th>{{ t('Ölçüm anı (s)') }}</th><th>{{ t('Ölçüm değeri') }}</th></tr></thead>
          <tbody><tr v-for="r in data.readings" :key="r.id"><td>{{ r.id }} · {{ t(signals[r.signal]) }}</td><td>{{ r.time }}</td><td>{{ num(r.value) }} {{ r.unit }}</td></tr></tbody></table>
          </details>
        </div>
        <ResourceMonitor :workers="data.workers"/>
      </div>
      <section v-if="data.admin">
        <h2>{{ t('Yönetici çalıştırmaları') }}</h2>
        <div class="actions"><button type="button" v-for="kind in adminKinds" :key="kind" :disabled="pending||busy||!online(kind==='train'?'training-gpu':'inference-mac')" @click="act('/runs','POST',{kind,language})">{{ t(actions[kind]) }}</button></div>
        <p v-if="data.admin">{{ t('Eğitim sabitlenmiş pilot veri setini kullanır. Yeni adaptör ayrı kaydedilir.') }}</p>
        <RouterLink v-if="data.admin && identity?.sites.includes('demo-hes')" :to="{name:'events',query:{site:'demo-hes'}}">{{ t('Tesisin C01 alarmlarını aç') }}</RouterLink>
      </section>
      <section v-if="data.admin"><h2>{{ t('Deneme başvuruları') }}</h2>
        <p v-if="!people.length">{{ t('Henüz başvuru yok.') }}</p>
        <ul><li v-for="person in people" :key="person.subject"><strong>{{ person.display_name }}</strong> · {{ t(states[person.state]) }}
          <span v-if="person.expires_at"> · {{ displayDate(person.expires_at) }}</span>
          <div class="actions" v-if="person.state==='pending'"><button type="button" :disabled="pending" @click="decide(person,'approved')">{{ t('7 gün aç') }}</button><button type="button" :disabled="pending" @click="decide(person,'rejected')">{{ t('Başvuruyu reddet') }}</button></div>
          <button type="button" v-if="person.state==='approved'" :disabled="pending" @click="decide(person,'revoked')">{{ t('Denemeyi kapat') }}</button></li></ul>
      </section>
      <details v-if="canRun" class="run-history">
        <summary><h2>{{ t('Son çalıştırmalarım') }}</h2></summary>
        <p v-if="!data.runs.length">{{ t('Henüz çalıştırma yok.') }}</p>
        <ol class="runs"><li v-for="r in data.runs" :key="r.id">
          <strong>{{ t(actions[r.kind]) }}</strong> · {{ t(states[r.state]) }} · {{ computerLabel(r.worker) }}
          <p>{{ t('Çalıştırma kimliği') }} <code>{{ r.id }}</code> · {{ displayDate(r.updated_at) }}</p>
          <button v-if="r.kind==='trial' && ['done','failed','cancelled'].includes(r.state)" type="button" @click="showRun(r.id)">{{ t('Bu çalıştırmanın kaydını aç') }}</button>
          <p v-if="r.error">{{ t(errors[r.error]) }}</p>
          <template v-if="r.result?.queue"><p>{{ t('Gölge öneri') }} · <strong>{{ t(queues[r.result.queue]) }}</strong></p>
            <p>{{ t('Dayanak ölçümler') }} · {{ r.result.sources?.join(', ') }}</p>
            <p v-if="r.result.measurement_checks?.some(c=>c.kind==='calibration')">{{ t('Kalibrasyon kaydı doğrulanmalı') }}</p></template>
          <AnalysisResult v-if="r.result && r.kind!=='trial'" :result="r.result"/>
          <RunTiming :run="r" :now="data.server_time" :screen-ms="screenTimes[r.id]"/>
        </li></ol>
      </details>
    </template>
  </article>
</template>
<style scoped>
.sp {width:min(100%,78rem);margin:0 auto;padding:clamp(.75rem,2.4vw,2rem);overflow-wrap:anywhere;color:var(--text)}
.overview{display:grid;grid-template-columns:minmax(0,1fr) minmax(17rem,23rem);gap:1rem;align-items:start;margin:1rem 0}.case{min-width:0}
.analysis-result{border:1px solid var(--tint-border);border-radius:6px;background:var(--tint);margin:.8rem 0;padding:.45rem .9rem}.analysis-result small{color:var(--dim)}
.sp .primary-run{background:var(--action);color:var(--on-action);border:1px solid var(--action);border-radius:0;font-weight:700;padding:.65rem 1rem}
.case .primary-run:disabled{opacity:.6}.evidence{margin:.75rem 0}.evidence summary{cursor:pointer;min-height:44px;align-content:center;color:var(--accent)}
@media(max-width:880px){.overview{grid-template-columns:minmax(0,1fr)}}
.sp>section,.run-history {border-top:1px solid var(--line);padding:1rem 0}.sp h1,.sp h2 {margin:.45em 0}.sp h2 {font-size:1.2rem}
.run-history summary {min-height:44px;align-content:center;cursor:pointer;color:var(--accent)}
.run-history summary h2 {display:inline;color:var(--text)}
.sp p {margin:.65rem 0}.sp table {width:100%;table-layout:fixed;border-collapse:collapse;margin:1rem 0;text-align:start}.sp caption {text-align:start;font-weight:600}
.sp th,.sp td {white-space:normal;padding:.45em;border-bottom:1px solid var(--line);text-align:start}.actions {display:flex;flex-wrap:wrap;gap:.5rem;margin:.65rem 0}
.sp button,.sp a {min-height:44px;display:inline-flex;align-items:center;max-width:100%;white-space:normal}.sp ul,.sp ol {padding-inline-start:1.2rem}
.sp li {padding:.55rem 0}.sp code {overflow-wrap:anywhere}.sp :focus-visible {outline:2px solid var(--focus);outline-offset:6px}
.sp .trial-title{font:700 clamp(1.65rem,3vw,2.65rem)/1.12 var(--heading-font);letter-spacing:-.035em;margin:.25rem 0 .7rem}
.trial-intro{display:grid;grid-template-columns:minmax(0,1.45fr) minmax(14rem,1fr);border:1px solid var(--line);background:var(--panel)}
.trial-intro>div{align-self:center;padding:clamp(1rem,2.6vw,2.25rem)}.trial-intro small{color:var(--dim)}
.trial-intro h2{font:600 clamp(1.1rem,2vw,1.5rem)/1.25 var(--heading-font)}
.trial-intro p{max-width:62ch;line-height:1.54}
.intro-links{display:flex;gap:.35rem 1rem;flex-wrap:wrap}.intro-links a{font-weight:650;color:var(--accent);text-underline-offset:4px}
.trial-intro figure{position:relative;margin:0;min-height:12rem;overflow:hidden}.trial-intro img{position:absolute;width:100%;height:100%;inset:0;object-fit:cover}
.trial-intro figcaption{position:absolute;bottom:.5rem;left:.5rem;background:var(--panel);padding:.25rem .45rem;font-size:.8rem}
#c01-live-guide{scroll-margin-block-start:1rem}
@media(max-width:650px){.trial-intro{grid-template-columns:minmax(0,1fr)}.trial-intro figure{min-height:0;aspect-ratio:3.1}}
</style>
