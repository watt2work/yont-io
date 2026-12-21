<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowRight, Boxes, Building2, ClipboardCheck, MapPin, Scale, Thermometer } from 'lucide-vue-next'
import { API_BASE, identity, request } from '../api'
import { postSpeech } from '../reports/speech'
import CaseReportVoice from './CaseReportVoice.vue'
import { hasModule, type PlatformSite } from '../platform'
import { t } from '../i18n'
import { language, locale } from '../preferences'
import type { MapUnit } from '../fleetMap'
import '../fleet-map.css'
import CaseTwin from './CaseTwin.vue'
import CaseQuestions from './CaseQuestions.vue'
import facilityView from '../atlas/media/c01-facility.webp'
import DemoRequestDialog from './DemoRequestDialog.vue'
import type { TwinLevel } from './caseTwin'
import { phases, signals, steps, type TrialScope } from './journey'
import { bearingFacts, computerLabel, duration, number, queues, type Reading, type Run } from './metrics'
const FleetMapCanvas=defineAsyncComponent(()=>import('../components/FleetMapCanvas.vue'))
const props=defineProps<{sites:PlatformSite[];scope:TrialScope;run:Run|null;preview:Reading[];followId:string;archived:boolean;stateLabel:string;published?:boolean}>()
const emit=defineEmits<{latest:[]}>()
const pos=ref(0),level=ref<TwinLevel>('facility'),mode=ref<'manual'|'live'|'replay'>('manual')
const automaticLive = ref(false)
const ready=ref(false), demoOpen=ref(false), example=ref('critical'),visible=ref(!document.hidden)
const step=computed(()=>steps[pos.value])
const icons=[MapPin,Building2,Boxes,Thermometer,Scale,ClipboardCheck]
const locationLabels=['Konumu bul','Tesisi keşfet','Yatağı bul']
const nextActions=['Tesisi Atlas’ta aç','Ünite ve yatağa ilerle','Ölçümleri incele','Padleri karşılaştır','Modelin önerisini gör']
const choice=ref('')
watch(()=>props.run?.id,()=>{choice.value=''})
const isLive = computed(()=>mode.value==='live' && !props.published && !props.archived)
const guideMode=computed(()=>props.published||props.archived||mode.value==='replay'?'Kaydedilmiş inceleme':
  isLive.value?'Canlı yerel model çalıştırması':props.run?'Son çalıştırmanın kaydı':'İncelemeye hazır')
const events=computed(()=>props.run?.journey?.events || [])
const latestEvent = computed(()=>events.value.filter(event=>event.actor!=='browser').at(-1))
const observed=computed(()=>new Set(events.value.filter(e=>e.actor!=='browser').map(e=>e.phase)))
const bound=computed(()=>!!props.run?.journey)
const readings=computed(()=>props.run ? props.run.readings || [] : props.preview)
const facts=computed(()=>bearingFacts(readings.value))
const comparison=computed(()=>{
  const f=facts.value
  if(!f?.peer)return []
  const min=Math.min(0,f.last.value,f.peer.value),max=Math.max(0,f.last.value,f.peer.value),span=max-min||1
  return [f.last,f.peer].map(r=>({reading:r,start:100*(Math.min(0,r.value)-min)/span,width:100*Math.abs(r.value)/span}))
})
const result=computed(()=>bound.value && props.run?.state==='done' && props.run.result?.queue ? props.run.result : null)
const decisionTitle = computed(() => {
  if (result.value?.queue) return queues[result.value.queue]
  if (!props.run) return 'Öneriyi görmek için C01 denemesini çalıştırın.'
  if (props.run.state === 'done') return 'Bu kayıtta doğrulanmış bir yönlendirme yok.'
  if (['failed','cancelled'].includes(props.run.state)) return props.stateLabel
  return 'Çalıştırmanın kararı bekleniyor.'
})
const unit=computed<MapUnit>(()=>({key:JSON.stringify([props.scope.site_id,props.scope.unit_id]),site:props.scope.site_id,siteName:props.scope.site,
 asset:{id:props.scope.unit_id,name:props.scope.unit,site_id:props.scope.site_id,kind:'generator'},capacity:null,technology:'hydro',coordinates:props.scope.coordinates,reportsPower:false}))
const moduleLink=computed(()=>{
  const scope=props.scope,site=props.sites.find(s=>s.id===scope.site_id)
  if(!site||pos.value>2||!hasModule(site,step.value.id)||(site.equipmentIds!=null&&!site.equipmentIds.includes(scope.unit_id)))return null
  return {name:step.value.id,query:{site:scope.site_id,equipment:scope.unit_id,hydroPart:pos.value===2?scope.part:undefined,lang:language.value}}
})
function turkishAudio(signal: AbortSignal) {
  if (props.published || !props.run) throw new Error('C01 report unavailable')
  return postSpeech(API_BASE + '/santralpilot/runs/' + encodeURIComponent(props.run.id) + '/speech', signal)
}
const sent=new Set<string>(),pending=new Set<string>()
const controller=new AbortController()
const guideElement=ref<HTMLElement>()
const canPresent = Boolean(document.fullscreenEnabled)
const presenting = ref(false), presentationError = ref(false)
function fullscreenChanged(){presenting.value=Boolean(document.fullscreenElement)}
async function togglePresentation(){
  presentationError.value=false
  try{
    if(presenting.value) await document.exitFullscreen()
    else{
      await document.documentElement.requestFullscreen()
      guideElement.value?.scrollIntoView({block:'start'})
    }
  }catch{presentationError.value=true}
}
let proximity:IntersectionObserver|undefined
// The map starts its WebGL setup only once the guide approaches the viewport; below the fold it would
// hold the main thread while the opening image is still waiting to paint.
const near=ref(false)
let paint=0,clock:ReturnType<typeof setTimeout>|undefined
let warming=false
function prepareTwin(){
  const connection=(navigator as Navigator & {connection?:{saveData?:boolean}}).connection
  if(warming || controller.signal.aborted || connection?.saveData || document.hidden)return
  warming=true
  new Image().src=facilityView
  void import('./caseTwin').catch(()=>{warming=false})
}
function record(){
  const run=props.run,phase=step.value.id
  if(props.published||!bound.value||!run||mode.value!=='live'||props.archived||!ready.value||!visible.value||['cancelled','failed'].includes(run.state))return
  const key=run.id+'/'+phase
  if(sent.has(key)||pending.has(key)||events.value.some(e=>e.actor==='browser'&&e.phase===phase))return
  pending.add(key)
  void request('/santralpilot/runs/'+encodeURIComponent(run.id)+'/views','POST',{step:phase},controller.signal)
    .then(()=>sent.add(key)).catch(()=>{}).finally(()=>pending.delete(key))
}
function painted(){ready.value=true;record()}
function paintedTwin(value:TwinLevel){if(value===level.value)painted()}
function go(index:number,focus?:TwinLevel) {
  const place=Math.max(0,Math.min(5,index)),where=focus || (place===2?'unit':'facility')
  if(place===pos.value && (place!==1&&place!==2 || level.value===where))return
  ready.value=false;pos.value=place;level.value=where
  if(place>2){cancelAnimationFrame(paint);void nextTick(()=>{paint=requestAnimationFrame(painted)})}
}
function pause(){
  if(mode.value==='live') automaticLive.value=false
  else mode.value='manual'
}
function choose(index:number,focus?:TwinLevel){pause();go(index,focus)}
function chooseLevel(value:TwinLevel){choose(value==='facility'||value==='hall'?1:2,value)}
function advance() {
  if(pos.value===1&&level.value==='facility')go(1,'hall')
  else if(pos.value===2&&level.value==='unit')go(2,'bearing')
  else if(pos.value<5)go(pos.value+1)
  else mode.value='manual'
}
function beforeNext(){
  if(!ready.value||!visible.value||mode.value==='manual')return false
  if(mode.value==='replay')return bound.value
  if(!automaticLive.value||!bound.value||['failed','cancelled'].includes(props.run?.state||''))return false
  const evidence=observed.value
  return [evidence.has('bound'),evidence.has('started'),evidence.has('evidence_read')||!!result.value,evidence.has('first_output')||!!result.value,!!result.value,false][pos.value]
}
function schedule(){
  clearTimeout(clock)
  if(beforeNext())clock=setTimeout(()=>{if(beforeNext())advance()},1900)
}
watch([ready,pos,level,mode,automaticLive,visible,()=>events.value.filter(e=>e.actor!=='browser').length,()=>props.run?.state],schedule,{flush:'post'})
function play(replay:boolean,automatic=true){
  prepareTwin()
  automaticLive.value=!replay && automatic
  mode.value=replay?'replay':'live'
  go(0);schedule()
}
defineExpose({startReview:()=>choose(0)})
const storageKey=()=>!props.published&&identity.value?.subject&&props.run?'yont-io.c01.view/'+identity.value.subject+'/'+props.run.id:''
function restore(){
  const key=storageKey()
  try{
    const stored=key&&sessionStorage.getItem(key)
    if(stored){const r=JSON.parse(stored);if(Number.isInteger(r.step)&&r.step>=0&&r.step<=5){go(r.step,['facility','hall','unit','bearing'].includes(r.level)?r.level:undefined);return true}}
  }catch{}
  return false
}
watch([()=>props.run?.id,()=>props.followId,()=>props.archived],()=>{
  mode.value='manual'
  if(props.archived){go(0);return}
  if(props.followId && props.followId===props.run?.id){play(false,false);record();return}
  if(!restore())go(0)
  record()
},{immediate:true})
watch(()=>[pos.value,level.value],()=>{const key=storageKey();if(key&&!props.archived)try{sessionStorage.setItem(key,JSON.stringify({step:pos.value,level:level.value}))}catch{} })
function visibility(){visible.value=!document.hidden;if(visible.value)record()}
onMounted(()=>{
  document.addEventListener('visibilitychange',visibility)
  document.addEventListener('fullscreenchange',fullscreenChanged)
  if(!guideElement.value||!('IntersectionObserver' in window)){near.value=true;return}
  proximity=new IntersectionObserver(([entry])=>{
    if(!entry?.isIntersecting)return
    near.value=true
    proximity?.disconnect()
    if('requestIdleCallback' in window)window.requestIdleCallback(prepareTwin,{timeout:750})
    else prepareTwin()
  })
  proximity.observe(guideElement.value)
})
onBeforeUnmount(()=>{proximity?.disconnect();clearTimeout(clock);cancelAnimationFrame(paint);controller.abort();document.removeEventListener('visibilitychange',visibility);document.removeEventListener('fullscreenchange',fullscreenChanged)})
function eventName(actor:string,phase:string){return actor==='browser'?t('Görünüm açıldı')+' · '+t(steps.find(s=>s.id===phase)?.label):t(phases[phase]||phase)}
const sign=(v:number)=>(v>0?'+':'')+number(v)
</script>
<template>
  <section ref="guideElement" class="journey" aria-labelledby="journey-heading" :data-stage="step.id" :data-mode="mode">
    <header class="journey-head"><div><span class="guide-mode">{{ t(guideMode) }}</span><h2 id="journey-heading">{{ t(isLive?'Canlı Yerel Yapay Zeka ile C01 incelemesi':'Yerel yapay zekâ ile C01 incelemesi') }}</h2></div>
      <div class="actions"><slot/>
        <button v-if="canPresent" type="button" :aria-pressed="presenting" @click="togglePresentation">{{ t(presenting?'Tam ekrandan çık':'Tam ekran sunum') }}</button>
        <span v-if="presentationError" role="status">{{ t('Tam ekran değiştirilemedi. Sunuma bu pencerede devam edebilirsiniz.') }}</span>
        <button v-if="mode==='replay' || (mode==='live' && automaticLive && pos<5)" type="button" @click="pause">{{ t(mode==='replay'?'Kaydı duraklat':'Canlı akışı duraklat') }}</button>
        <button v-else-if="mode==='live' && pos<5 && run && !['failed','cancelled'].includes(run.state)" type="button" @click="automaticLive=true">{{ t('Adımları otomatik izle') }}</button>
        <button v-if="published && mode!=='replay'" type="button" @click="play(true)">{{ t('Vaka kaydını oynat') }}</button>
        <button v-if="archived" type="button" @click="emit('latest')">{{ t('Son çalıştırmaya dön') }}</button>
      </div>
    </header>
    <CaseReportVoice v-if="!published && result && run?.voice_report" :key="run.id" :text="run.voice_report[language]" :turkish-audio="turkishAudio"/>
    <CaseQuestions :position="pos" :facts="facts" @select="choose"/>
    <details v-if="bound && run" class="receipts">
      <summary><strong>{{ t(isLive?'Canlı işlem kaydı':'Kaydedilmiş işlem kaydı') }}</strong>
        <span v-if="latestEvent"> · {{ eventName(latestEvent.actor,latestEvent.phase) }}</span>
        <small>{{ computerLabel(run.worker) }}<template v-if="run.timing?.first_output_ms!=null"> · {{ t('Yerel modelin ilk çıktısı') }} {{ duration(run.timing.first_output_ms) }}</template></small>
      </summary>
      <p>{{ t('Zaman damgalı olay kaydı') }} ({{ events.length }}) · {{ t(published?'Bu kayıttaki saatler, yont.io ve yerel çıkarım bilgisayarı tarafından deneme sırasında kaydedildi.':'Görüntüleme adımları tarayıcıya, kanıt ve yanıt olayları çalıştırmaya aittir.') }}</p>
      <ol><li v-for="e in events" :key="e.seq"><time :datetime="e.at">{{ new Date(e.at).toLocaleTimeString(locale,{hour12:false}) }}</time> · <b>{{ e.actor==='browser'?t('Tarayıcı'):e.actor==='yont-io'?'yont.io':computerLabel(e.actor) }}</b> · {{ eventName(e.actor,e.phase) }}</li></ol>
    </details>
    <nav class="steps" :aria-label="t('Vaka adımları')"><button v-for="(s,i) in steps" :key="s.id" type="button" :aria-current="i===pos?'step':undefined" @pointerenter="(i===1||i===2)&&prepareTwin()" @focus="(i===1||i===2)&&prepareTwin()" @click="choose(i)">
      <component :is="icons[i]" :size="19" :stroke-width="1.7" aria-hidden="true"/><span>{{ t(locationLabels[i]||s.label) }}<small v-if="i<3">{{ t(s.label) }}</small></span>
    </button></nav>
    <div class="journey-body">
      <div class="visual">
        <div class="case-map fleet-screen" v-if="pos===0"><div class="fleet-board"><FleetMapCanvas v-if="near" :units="[unit]" :selected="unit.key" :highlight="unit.site" :colors="{}" :status="{[unit.key]:'unknown'}" @displayed="painted" @hover="id=>id&&prepareTwin()" @select="choose(1)"/><div class="map-title"><small>{{ t('Katalog koordinatı') }}</small><strong>{{ scope.region }} · {{ scope.site }}</strong><span>{{ number(scope.coordinates[1],3) }}° N · {{ number(scope.coordinates[0],3) }}° E</span></div></div></div>
        <CaseTwin v-else-if="pos===1||pos===2" :level="level" @select="chooseLevel" @displayed="paintedTwin"/>
        <div v-else-if="pos===3" class="evidence-view">
          <h3>{{ t('Karar anındaki ölçümler') }}</h3><table v-if="readings.length"><thead><tr><th>{{ t('Ölçüm kaynağı') }}</th><th>{{ t('Ölçüm değeri') }}</th><th>{{ t('Karar anına göre zaman') }}</th><th>{{ t('Kaynak sürümü') }}</th></tr></thead><tbody><tr v-for="r in readings" :key="r.id"><td><b>{{ r.id }}</b> · {{ t(signals[r.signal]) }}</td><td>{{ number(r.value) }} {{ r.unit }}</td><td>{{ r.time }} s</td><td>{{ r.revision??'—' }} · {{ t(r.quality==='good'?'İyi':r.quality||'—') }}</td></tr></tbody></table>
          <p v-else>{{ t('Bu çalıştırmada karar anındaki ölçümler kaydedilmemiş.') }}</p>
          <p v-if="result">{{ t('Modelin kullandığı kaynaklar') }} · {{ result.sources?.join(', ') }}</p>
        </div>
        <div v-else-if="pos===4" class="check-view"><h3>{{ t('yont.io farkları paket ölçümlerinden hesaplar.') }}</h3>
          <figure v-if="comparison.length" class="temperature-comparison">
            <figcaption>{{ t('Aynı anda ölçülen yatak sıcaklıkları') }}</figcaption>
            <div v-for="row in comparison" :key="row.reading.id" class="temp-row"><span>{{ t(signals[row.reading.signal]) }} <small>{{ row.reading.id }}</small></span><b>{{ number(row.reading.value) }} °C</b>
              <div class="temp-track" aria-hidden="true"><i :style="{marginInlineStart:row.start+'%',width:row.width+'%'}"/></div></div>
          </figure>
          <dl v-if="facts" class="pairs"><div v-if="facts.span>0"><dt>{{ t('Pad sıcaklık değişimi') }}</dt><dd>{{ sign(facts.last.value-facts.first.value) }} °C</dd><small>{{ facts.first.id }} → {{ facts.last.id }} · {{ number(facts.span/60) }} {{ t('dk') }}</small></div>
          <div v-if="facts.peer"><dt>{{ t('Komşu pad ile fark') }}</dt><dd>{{ sign(facts.last.value-facts.peer.value) }} °C</dd><small>{{ facts.last.id }} − {{ facts.peer.id }}</small></div></dl>
          <p>{{ t('Tek yük ölçümü, yükün dört dakika boyunca sabit kaldığını göstermez.') }}</p><p v-if="readings.some(r=>r.calibration_revision===null)">{{ t('Doğrulanmış saha kalibrasyonu bekleniyor.') }}</p>
          <label class="operator-choice"><span>{{ t('Siz hangi ekibe yönlendirirdiniz?') }}</span>
            <select v-model="choice" @focus="pause" @change="pause"><option value="">{{ t('Seçmeden devam edebilirim') }}</option>
              <option v-for="(label,key) in queues" :key="key" :value="key">{{ t(label) }}</option>
            </select></label>
        </div>
        <div v-else class="decision-view"><small>{{ t('Gölge öneri') }}<template v-if="result"> · {{ t('yont.io yönlendirmesi') }}</template></small><h3>{{ t(decisionTitle) }}</h3>
          <p v-if="result && facts?.peer" class="decision-reason">{{ t('Komşu pad ile fark') }} <b>{{ sign(facts.last.value-facts.peer.value) }} °C</b> · {{ facts.last.id }} − {{ facts.peer.id }}</p>
          <p v-if="!choice && result?.model_queue">{{ t('Model önerisi') }} · <strong>{{ t(queues[result.model_queue]) }}</strong></p><p v-if="result">{{ t('Modelin kullandığı kaynaklar') }} · {{ result.sources?.join(', ') }}</p>
          <div v-if="choice && result?.model_queue" class="choice-result"><h4>{{ t('Sizin seçiminiz ve yerel model') }}</h4><dl>
            <div><dt>{{ t('Sizin seçiminiz') }}</dt><dd>{{ t(queues[choice]) }}</dd></div>
            <div><dt>{{ t('Model önerisi') }}</dt><dd>{{ t(queues[result.model_queue]) }}</dd></div>
          </dl></div>
          <section v-if="result && run" class="handoff">
            <h4>{{ t('Sıradaki saha kararı') }}</h4>
            <p v-if="run.reviewed_queue">{{ t('Uzmanın onayladığı kuyruk') }} · <strong>{{ t(queues[run.reviewed_queue]) }}</strong></p>
            <p v-if="run.reviewed_queue==='engineering'">{{ t('Uzman pad boşluğu ayar bozukluğunu olası neden olarak kaydetti. Bakım sonucu bilinmiyor.') }}</p>
            <p v-if="result.queue==='shift_lead'">{{ t('İnceleme doğrudan vardiya sorumlusuna aittir. Saha ekibi tesisin onaylı prosedürünü izler.') }}</p>
            <p v-else>{{ t('Tesisin yetkili uzmanı kalibrasyon ve bakım kayıtlarını doğrular, ardından müdahale gerekip gerekmediğine karar verir.') }}</p>
            <p class="run-reference">{{ t('Çalıştırma kimliği') }} <code>{{ run.id }}</code></p>
            <button v-if="result.sources?.length && readings.length" type="button" @click="choose(3)">{{ t('Dayanak ölçümleri incele') }}</button>
          </section>
          <details><summary>{{ t('Kural örnekleri') }}</summary><label>{{ t('Örnek durumu seçin') }} <select v-model="example"><option value="critical">{{ t('Kritik alarm') }}</option><option value="quality">{{ t('Ölçüm kalitesi yetersiz') }}</option></select></label><p>{{ t('Örnek yönlendirme') }} · {{ t(example==='critical'?'Kritik alarm doğrudan vardiya sorumlusuna gider.':'Kalite doğrulanamadığında mühendislik önerisi ölçü ve kontrol incelemesine gider.') }}</p></details>
          <p>{{ t('İlk görüşmede tesis çizimi, ekipman ve sensör kimlikleri ile veri kullanım iznini birlikte eşleştirelim.') }}</p><button type="button" @click="demoOpen=true">{{ t('Tesisim için demo iste') }}</button>
        </div>
      </div>
      <aside class="roles"><small class="progress-count">{{ t('Adım') }} {{ pos+1 }} / {{ steps.length }}</small><h3>{{ t(step.title) }}</h3>
        <p class="location">{{ scope.site }} › {{ scope.unit }}<template v-if="pos>=2"> › {{ t('Yatak grubu') }}</template></p>
        <div><h4>{{ t('yont.io’nun rolü') }}</h4><p>{{ t(step.yontIo) }}</p></div>
        <div><h4>{{ t('SantralPilot’un rolü') }}</h4><p>{{ t(step.model) }}</p></div>
        <p v-if="pos<=2" class="note">{{ t('Tesis içi yerleşim temsili bir mühendislik modelidir.') }}</p><small>{{ t(bound?'Çalıştırmaya bağlı kapsam':'Katalog kapsamı') }} · {{ scope.revision }}</small><RouterLink v-if="moduleLink" :to="moduleLink">{{ t('İlgili yont.io modülünü aç') }} · {{ t(step.label) }}</RouterLink>
      </aside>
    </div>
    <footer><div class="actions"><button type="button" :disabled="pos===0" @click="choose(pos-1)">{{ t('Bir önceki adım') }}</button><button v-if="pos<5" type="button" class="next-stage" @click="choose(pos+1)">{{ t(nextActions[pos]) }} <ArrowRight :size="17" :stroke-width="1.7" aria-hidden="true"/></button></div>
      <div v-if="bound" class="actions"><span role="status">{{ mode==='replay'?t('Kayıt oynatılıyor'):t(stateLabel) }}</span><button v-if="(mode==='manual'||(mode==='live' && pos===5)) && run?.state==='done' && !published" type="button" @click="play(true)">{{ t('Kaydı tekrar izle') }}</button><button v-else-if="mode==='manual' && run && ['queued','running'].includes(run.state) && !archived" type="button" @click="play(false)">{{ t('Canlı akışı izle') }}</button></div>
      <small v-else>{{ t(run?'Kaydedilmiş kapsamı olmayan önceki çalıştırma.':'Adımları kendiniz inceleyin veya yeni bir C01 denemesi çalıştırın.') }}</small>
    </footer>
    <DemoRequestDialog v-model:open="demoOpen" case-code="C01"/>
  </section>
</template>
<style scoped>
.journey{border:1px solid var(--line);background:var(--panel);margin:1rem 0;min-width:0}.journey-head,footer{display:flex;align-items:center;justify-content:space-between;gap:.6rem 1rem;flex-wrap:wrap;padding:.85rem 1rem}.journey-head h2{font:650 clamp(1.4rem,2.8vw,2.15rem)/1.14 var(--heading-font);margin:.17rem 0}.journey-head span,.roles small,footer small,.visual small{color:var(--dim);font-size:.79rem}
.steps{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));border-block:1px solid var(--line)}.steps button{display:flex;align-items:center;justify-content:center;gap:.45rem;min-height:48px;padding:.34rem .15rem;line-height:1.2;background:transparent;color:var(--text);border:0;border-radius:0;font-weight:650}.steps button:not(:last-child){border-right:1px solid var(--line)}.steps button[aria-current=step]{background:var(--surface-raised,var(--panel));box-shadow:inset 0 -3px var(--accent);color:var(--accent)}.steps small{color:var(--dim);font-weight:400}.journey-body{display:grid;grid-template-columns:minmax(0,2.15fr) minmax(15rem,.85fr);gap:1.25rem;padding:1rem}.visual,.roles{min-width:0}.roles h3{font:650 clamp(1.15rem,2vw,1.65rem)/1.18 var(--heading-font);margin:.5rem 0}.roles h4{font-size:.85rem;margin:0}.roles>div{border-top:1px solid var(--line);padding:.65rem 0}.roles p,.visual p{margin:.3rem 0;font-size:.91rem;line-height:1.48}.roles .location,.roles .note{color:var(--dim);margin:.6rem 0}.roles .note{font-size:.8rem}.roles a,.actions button,.visual button,.visual select,summary{min-height:44px}.case-map{height:clamp(19rem,38vw,33rem);position:relative}.map-title{position:absolute;left:.75rem;top:.75rem;padding:.45rem .65rem;background:var(--fleet-card);border:1px solid color-mix(in srgb,var(--fleet-accent) 55%,transparent);border-radius:4px;max-width:80%;pointer-events:none}.map-title span,.map-title strong,.map-title small{display:block}.map-title span,.map-title small{font-size:.78rem;color:var(--fleet-dim)}.map-title strong{margin:.12rem 0}.case-map :deep(.fleet-map-actions button){width:44px;min-height:44px}.case-map :deep(.fleet-pin){min-width:44px;min-height:44px}
.evidence-view,.decision-view,.check-view{border:1px solid var(--line);padding:clamp(.6rem,2vw,1.35rem);height:100%}.visual h3{font:600 clamp(1.15rem,2vw,1.65rem)/1.2 var(--heading-font);margin:.4rem 0 1rem}.evidence-view table{border-collapse:collapse;table-layout:fixed;width:100%;font-size:.88rem;text-align:start}.evidence-view th,.evidence-view td{text-align:start;border-bottom:1px solid var(--line);padding:.5rem .3rem;overflow-wrap:anywhere}.evidence-view th:first-child{width:32%}.pairs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.65rem;margin:1.4rem 0}.pairs dd{font:650 clamp(1.45rem,3vw,2.45rem) var(--heading-font);margin:.25rem 0}.pairs div{background:var(--surface);border-radius:6px;padding:.4rem .65rem}.decision-view summary,.receipts summary{display:list-item;align-content:center;cursor:pointer;color:var(--accent)}.decision-view details{margin:.7rem 0;border-block:1px solid var(--line)}
footer,.receipts{border-top:1px solid var(--line)}.actions{display:flex;gap:.45rem;align-items:center;flex-wrap:wrap}.receipts{padding:.25rem 1rem}.receipts li{margin:.35rem 0}.receipts time{font-variant-numeric:tabular-nums}.journey :focus-visible{outline:2px solid var(--focus);outline-offset:6px}
@media(max-width:780px){.journey-body{grid-template-columns:1fr;gap:.7rem}.steps small{display:none}.roles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 .6rem}.roles>*:not(div){grid-column:1/-1}}
@media(max-width:510px){.steps{grid-template-columns:repeat(3,minmax(0,1fr))}.steps button:nth-child(-n+3){border-bottom:1px solid var(--line)}.journey-body{padding:.5rem}.roles{display:block}.evidence-view table{font-size:.76rem}.pairs{grid-template-columns:1fr}.journey-head,footer{padding:.65rem}.case-map{height:19rem}}
.steps button{justify-content:flex-start;text-align:start;padding:.48rem .65rem}.steps svg{flex:none;color:var(--dim)}
.steps button[aria-current=step] svg{color:var(--accent)}.steps button span{display:grid;gap:.12rem}.steps button small{display:block;font-size:.72rem;color:var(--dim)}
.actions .next-stage{display:inline-flex;align-items:center;justify-content:center;gap:.45rem;padding:.48rem .85rem;color:var(--on-action);background:var(--action);border:1px solid var(--action);font-weight:700}
.roles .progress-count{font:650 .84rem var(--heading-font);color:var(--accent)}.roles>a{display:flex;align-items:center}
.temperature-comparison{margin:.85rem 0;padding:.8rem 0;border-block:1px solid var(--line)}
.temperature-comparison figcaption,.operator-choice>span,.choice-result h4{font-weight:650}
.temp-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:.25rem 1rem;margin:.6rem 0}.temp-row b{font-variant-numeric:tabular-nums}.temp-track{grid-column:1/-1;height:6px;background:var(--line)}
.temp-track i{height:100%;display:block;background:var(--accent)}.temp-row:last-child i{background:repeating-linear-gradient(90deg,var(--dim) 0 6px,transparent 6px 8px)}
.operator-choice{display:grid;gap:.35rem;margin-top:.75rem}.operator-choice select{max-width:100%;padding:.45rem .6rem;color:var(--text);background:var(--panel);border:1px solid var(--control-line)}
.choice-result{margin:.8rem 0;padding:.75rem;border:1px solid var(--tint-border);border-radius:6px;background:var(--tint)}.choice-result h4,.choice-result dl{margin:0}.choice-result dl{display:flex;gap:.65rem 1.6rem;flex-wrap:wrap;margin-top:.5rem}.choice-result dt{font-size:.8rem;color:var(--dim)}.choice-result dd{margin:.25rem 0;font-weight:650}
.handoff{border-top:1px solid var(--line);padding-block:.7rem}.handoff h4{margin:0}.handoff .run-reference{font-size:.84rem;color:var(--dim);overflow-wrap:anywhere}
.evidence-view th,.evidence-view td{white-space:normal}
.journey{scroll-margin-block-start:4.5rem}.receipts summary{padding-block:.4rem;line-height:1.4;overflow-wrap:anywhere}
.receipts summary span{color:var(--text)}.receipts summary small{display:block;color:var(--dim);font-size:.82rem}
@media(max-width:780px){.steps button{padding:.4rem;gap:.35rem}.steps svg{width:16px}}
@media(max-width:510px){.steps button{font-size:.82rem}.steps button small{font-size:.68rem}.journey-head .actions{flex-wrap:wrap}.actions .next-stage{flex:1}}
</style>
