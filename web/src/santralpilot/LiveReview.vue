<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { t, type Message } from '../i18n'
import { language } from '../preferences'
import { useReportSpeech } from '../reports/speech'
import { duration } from './metrics'
import { caseLimitNotice, caseRequest } from './caseTransport'

const props=defineProps<{packet:string; evidence:string; learned?:string}>()
const checks:Record<string,string>={
  VERIFY_OBSERVATION_TIME:'Gözlem saatini doğrula', REVIEW_SUBSEQUENT_TREND:'Sonraki debi değişimini incele',
  CONFIRM_RETURN:'Bakım dönüşünü doğrula', REQUEST_REVISED_TIME:'Yeni dönüş saatini iste',
  RECHECK_WATER:'Debi ölçümünü yenile', REVIEW_CONDITIONAL_PLAN:'Plan varsayımlarını gözden geçir',
  REQUEST_FIELD_REPORT:'Saha gözlemi iste', MEASURE_CLEARANCE:'Net geçiş genişliğini ölç',
}
type Result={tr:string;en:string;choice:string;ms:number}
const result=ref<Result>()
const busy=ref(false), error=ref<string|Message|null>(null)
const {speaking,failed,stop,play}=useReportSpeech()
const differs=computed(()=>!!result.value && !!props.learned && props.learned!==checks[result.value.choice])
watch(differs, mismatch=>{ if(mismatch) stop() })
let active:AbortController|undefined
function clear(){
  active?.abort()
  stop()
  busy.value=false
  error.value=null
  result.value=undefined
}
watch(()=>props.packet,clear,{flush:'sync'})
watch(language,stop)
onBeforeUnmount(clear)
async function review(){
  clear()
  const controller=new AbortController()
  active=controller
  busy.value=true
  try {
    const response=await caseRequest('review',props.packet,controller.signal)
    const data:Result=await response.json()
    if(!Object.hasOwn(checks,data.choice)) throw new Error('check')
    if(!controller.signal.aborted) result.value=data
  } catch (cause) {
    if(!controller.signal.aborted) error.value=caseLimitNotice(cause) || 'Doğrulanmış model yanıtı yok. Kurallı inceleme aşağıda.'
  }
  finally { if(!controller.signal.aborted) busy.value=false }
}
function listen(){
  if(speaking.value) return stop()
  if(result.value && !differs.value) void play(result.value.tr,'tr',async signal=>{
    const response=await caseRequest('speech',props.packet,signal)
    if(response.headers.get('Content-Type')!=='audio/wav') throw new Error('EMA')
    return response.blob()
  })
}
</script>
<template>
  <div class="live-review">
    <div class="review-run">
      <h2>Qwen3-8B · {{ t('Bağımsız inceleme') }}</h2>
      <div role="status">
        <template v-if="result">
          <p>{{ evidence }} → <b>{{ t(checks[result.choice]) }} · {{ duration(result.ms) }}</b></p>
          <p v-if="differs" class="problem">{{ t('İki model farklı kontroller önerdi. Karar notu ve seslendirme için uzman incelemesi gerekiyor.') }}</p>
          <template v-else>
            <b v-if="learned">{{ t('İki modelin önerdiği ilk kontrol aynı.') }}</b>
            <p class="live-note">yont.io · {{ result[language] }}</p>
          </template>
        </template>
        <p v-else-if="busy">{{ t('inference-mac seçili kanıtları inceliyor…') }}</p>
        <p v-else-if="error">{{ t(error) }}</p>
        <p v-else>{{ t('Model ilk kontrolü seçer. yont.io kanıtla eşleştirip karar notunu hazırlar.') }}</p>
      </div>
      <p v-if="failed" role="alert">{{ t('Ses oynatılamadı. Yeniden deneyebilir veya rapor metnini okuyabilirsiniz.') }}</p>
    </div>
    <div class="actions">
      <button type="button" :disabled="busy" @click="review">{{ t('inference-mac ile incele') }}</button>
      <button v-if="result && !differs" type="button" class="primary" @click="listen">{{ speaking?t('Sesi durdur'):t('Kararı dinle') }} · EMA Lightning (TR)</button>
    </div>
  </div>
</template>
<style scoped>
.live-review {display:flex;justify-content:space-between;align-items:center;gap:.9rem;border-top:1px solid var(--line);padding:.85rem 1.1rem}
.live-review h2 {font-size:1.05rem;margin:0}
.review-run p {font-size:.92rem;line-height:1.4;margin:.35rem 0 0}
.review-run b {color:var(--accent)}
.review-run .problem {color:var(--amber)}
.actions {display:flex;flex-wrap:wrap;gap:.45rem;flex:none;justify-content:flex-end}
.actions button {font-size:.87rem;padding:.45rem .75rem}
@media(max-width:980px){
  .live-review {flex-direction:column;align-items:flex-start;padding:.85rem .75rem}
  .actions {justify-content:flex-start}
}
</style>
