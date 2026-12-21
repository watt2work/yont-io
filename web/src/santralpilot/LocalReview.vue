<script setup lang="ts">
import { computed, inject, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { ChevronDown, CheckCircle2, ArrowRight } from 'lucide-vue-next'
import { t, type Message } from '../i18n'
import { locale } from '../preferences'
import { duration, gib } from './metrics'
import { describeReading, reviewSets, type CaseKind } from './reviewExamples'
import MachineUsage from './MachineUsage.vue'
import LiveReview from './LiveReview.vue'
import { caseLimitNotice, caseRequest } from './caseTransport'

interface Training {
  sha256: string
  steps: number
  loss: number[]
  device: string
  rows: number
  bytes: number
  ms: number
  atFit?: {gpu:number; vram:number}
}
interface Result {packet:string; sha256:string; choice:number; alternative:number; ms:number}

const props = defineProps<{packet:string}>()
const live = inject('liveReview', ref(false))
// The parent keys each case and restart separately. Input changes retain the model.
const kind = props.packet.split('-')[0] as CaseKind
const data = reviewSets[kind]
const rows = shallowRef(data.rows)
const evidence = computed(() => describeReading(kind, data.inputs[props.packet]))
const other = computed(() => describeReading(kind, data.inputs[data.compare[props.packet]]))
const model = shallowRef<Training>()
const prediction = shallowRef<Result>()
const version = computed(() => rows.value.length - data.rows.length + 1)
const phase = ref<'train'|'infer'|null>(null)
const error = ref<'train'|'infer'|null>(null)
const limitNotice = ref<string|Message|null>(null)
const expanded = ref(false)
const answer = ref('')
const running = ref(false)
const loss = computed(() => model.value?.loss ?? [])
const decimal = (value:number) => value.toLocaleString(locale.value,{minimumFractionDigits:3,maximumFractionDigits:3})
let active: AbortController | undefined

async function execute(operation:'train'|'infer', feedback='') {
  const packet = props.packet
  const parent = model.value
  if (!live.value || phase.value === 'train' || (operation === 'infer' && !parent)) return
  active?.abort()
  const controller = new AbortController()
  active = controller
  phase.value = operation
  error.value = null
  limitNotice.value = null
  prediction.value = undefined
  running.value = operation === 'infer'
  const headers:Record<string,string> = {}
  if (parent && (operation === 'infer' || feedback)) headers['X-Model'] = parent.sha256
  if (feedback) headers['X-Label'] = feedback
  try {
    const response = await caseRequest(operation,packet,controller.signal,headers)
    const receipt = await response.json()
    if (controller.signal.aborted) return
    if (operation === 'train') {
      const next = feedback ? [...rows.value,[...data.inputs[packet],Number(feedback)]] : data.rows
      const training:Training = receipt
      if (!/^[a-f0-9]{64}$/.test(training.sha256) || training.rows !== next.length ||
        training.device !== 'CUDA' || training.loss.length < 2 || !training.loss.every(Number.isFinite)) throw new Error('Invalid model')
      rows.value = next
      model.value = training
      answer.value = ''
    } else {
      const result:Result = receipt
      if (result.packet !== props.packet || result.sha256 !== parent?.sha256 ||
        ![result.choice,result.alternative].every(i=>Number.isInteger(i) && data.labels[i])) throw new Error('Invalid inference')
      prediction.value = result
    }
  } catch (cause) {
    if (!controller.signal.aborted) {
      error.value = operation
      limitNotice.value = caseLimitNotice(cause)
    }
  } finally {
    if (!controller.signal.aborted) phase.value = null
  }
}

watch(()=>props.packet, () => {
  answer.value = ''
  if (running.value && live.value) void execute('infer')
}, {flush:'sync'})
function cancel() {
  active?.abort()
  phase.value = null
}
watch(live, visible => {
  if (!visible) cancel()
  else if (running.value && prediction.value?.packet !== props.packet) void execute('infer')
})
onBeforeUnmount(cancel)
</script>

<template>
  <div v-if="live" class="local-review">
    <div class="lab-head">
      <h2>{{ t('Tesise özel model') }}</h2>
      <span>{{ t('Makine geneli') }} · {{ t('Son dakika · CPU ve GPU kullanımı') }}</span>
    </div>
    <MachineUsage :training="phase==='train'" :inferring="phase==='infer'"/>
    <div class="workflow">
      <div class="station">
        <h2><span>01</span> {{ t('Eğitim') }} · {{ t('Lojistik regresyon') }}</h2>
        <p>{{ t(data.source) }} · {{ rows.length }} {{ t('sentetik örnek') }}</p>
        <div role="status">
          <p v-if="phase==='train'" class="pending">{{ t('CachyOS’ta CUDA eğitimi sürüyor…') }}</p>
          <p v-else-if="error==='train'" class="problem">{{ t(limitNotice || 'Eğitim sonucu doğrulanamadı. Biraz sonra tekrar deneyin.') }}</p>
          <template v-if="model && phase!=='train'">
            <div class="receipt">v{{ version }} · {{ model.device }} · {{ model.steps }} {{ t('adım') }} · {{ duration(model.ms) }}</div>
            <div class="loss">
              <svg viewBox="0 0 120 30" aria-hidden="true">
                <polyline :points="loss.map((n,i)=>[i*120/(loss.length-1),28-n*26/loss[0]].join(',')).join(' ')" fill="none" stroke="currentColor" stroke-width="2"/>
              </svg>
              <span>{{ t('Eğitim kaybı') }} {{ decimal(loss[0]) }} → {{ decimal(loss[loss.length-1]) }}</span>
            </div>
            <div class="fine" v-if="model.atFit">{{ t('Eğitim sonunda') }} · GPU {{ model.atFit.gpu }}% · VRAM {{ gib(model.atFit.vram) }}</div>
            <div class="hash">SHA-256 · <code :title="model.sha256">{{ model.sha256.slice(0,12) }}</code> · {{ model.bytes }} B</div>
          </template>
        </div>
        <button v-if="!model" type="button" class="primary" :disabled="!!phase" @click="execute('train')">{{ t('CachyOS’ta eğit') }}</button>
      </div>
      <ArrowRight class="flow-arrow" :size="20" aria-hidden="true"/>
      <div class="station">
        <h2><span>02</span> {{ t('Eğitilen modelle çıkarım') }} · inference-mac</h2>
        <p>{{ evidence }}</p>
        <div role="status">
          <p v-if="phase==='infer'" class="pending">{{ t('inference-mac ağırlıkları doğruluyor ve çalıştırıyor…') }}</p>
          <p v-else-if="error==='infer'" class="problem">{{ t(limitNotice || 'Çıkarım doğrulanamadı. Yeniden deneyin veya modeli tekrar eğitin.') }}</p>
          <template v-else-if="prediction">
            <output>{{ t(data.labels[prediction.choice]) }}</output>
            <div class="hash verified"><CheckCircle2 :size="15" aria-hidden="true"/>{{ t('SHA-256 eşleşti') }} · <code :title="prediction.sha256">{{ prediction.sha256.slice(0,12) }}</code> · {{ duration(prediction.ms) }}</div>
            <p class="fine">{{ t('Karşılaştırma') }} · {{ other }} → {{ t(data.labels[prediction.alternative]) }}</p>
          </template>
          <p v-else-if="!model" class="fine">{{ t('Eğitimden sonra inference-mac aynı ağırlıkları doğrular ve seçili kanıtla çalıştırır.') }}</p>
        </div>
        <div v-if="model && !prediction && phase!=='train'" class="actions">
          <button type="button" class="primary" :disabled="!!phase" @click="execute('infer')">{{ t('inference-mac’e aktar ve çalıştır') }}</button>
          <button v-if="error==='infer' && !limitNotice" type="button" @click="execute('train')">{{ t('Baştan eğit') }}</button>
        </div>
      </div>
    </div>
    <button class="inspect" type="button" :aria-expanded="expanded" @click="expanded=!expanded">
      {{ t('Eğitim kayıtları') }} · {{ rows.length }} {{ t('sentetik örnek') }} <span v-if="model">· {{ t('Uzman örneği ekle') }}</span><ChevronDown :size="16" aria-hidden="true"/>
    </button>
    <div v-if="expanded" class="history">
      <form v-if="model && rows.length<32" @submit.prevent="execute('train',answer)">
        <label>{{ t('Bu örnekte önce hangi kontrolü yapardınız?') }}
          <select v-model="answer" required :disabled="!!phase">
            <option value="" disabled>{{ t('Kontrol seçin') }}</option>
            <option v-for="(label,i) in data.labels" :key="label" :value="String(i)">{{ t(label) }}</option>
          </select>
        </label>
        <button class="primary" :disabled="!answer || !!phase" type="submit">{{ t('Örneği ekle ve yeniden eğit') }}</button>
      </form>
      <p class="fine">{{ t('İzinli kayıtlar ve uzman kararları yeni sürüm için eşleştirilir. Eğitim kaybı saha başarısını göstermez. Qwen3-8B ayrıca çalışır ve ağırlıkları değişmez.') }}</p>
      <p class="fine">{{ t('Model bir saat kullanılabilir. Yeniden başlatınca bu vaka sıfırlanır.') }}</p>
      <ol>
        <li v-for="(row,i) in rows" :key="i"><span>{{ describeReading(kind,row) }}</span><b>{{ t(data.labels[row[3]]) }}</b></li>
      </ol>
    </div>
    <LiveReview :key="model?.sha256" :packet="packet" :evidence="evidence" :learned="prediction ? data.labels[prediction.choice] : undefined"/>
  </div>
  <div v-else class="local-review offline">
    <b>{{ t('Kurallı inceleme') }}</b> · {{ t('Bu görünümde canlı eğitim ve çıkarım kapalıdır.') }}
    <button type="button" class="inspect" :aria-expanded="expanded" @click="expanded=!expanded">
      {{ t('Tesise özel model nasıl geliştirilir?') }}<ChevronDown :size="16" aria-hidden="true"/>
    </button>
    <div v-if="expanded" class="history">
      <p><b>{{ t('Eğitim bilgisayarı') }}</b> · {{ t(data.source) }} · {{ data.rows.length }} {{ t('sentetik örnek') }}</p>
      <p>{{ t('Uzman, geçmiş kayıtlara ilk yapılacak kontrolü ekler. Eğitim bilgisayarı bu örneklerle yerel bir sınıflandırıcı eğitir.') }}</p>
      <p><b>{{ t('Çıkarım bilgisayarı') }}</b> · {{ evidence }}</p>
      <p>{{ t('İkinci bilgisayar modelin SHA-256 özetini doğrular ve seçilen kaydı inceler. Uzman yeni bir örnek eklediğinde model yeniden eğitilebilir.') }}</p>
    </div>
  </div>
</template>

<style scoped>
.local-review {grid-column:1/-1;min-width:0;border-bottom:1px solid var(--line)}
.offline {font-size:.94rem;color:var(--dim);padding:.45rem 0 .8rem}
.lab-head,.loss,.hash,.history form,.history li,.actions,.local-review .inspect {display:flex;align-items:center;gap:.35rem .75rem;flex-wrap:wrap}
.lab-head {justify-content:space-between;margin:.7rem 0}
.local-review h2 {font-size:1.08rem;margin:0}
.lab-head span,.fine,.hash,.loss,.local-review .fine {font-size:.83rem;color:var(--dim)}
.workflow {position:relative;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));border-bottom:1px solid var(--line)}
.station {padding:.85rem 1.1rem}
.station:last-child {border-inline-start:1px solid var(--line);padding-inline-start:1.55rem}
.station h2 span,.pending,.receipt {font-weight:650;color:var(--accent)}
.station p,.history p {margin:.34rem 0 .55rem;font-size:.91rem;line-height:1.4}
.flow-arrow {position:absolute;top:1rem;left:50%;transform:translateX(-50%);background:var(--bg);color:var(--accent)}
.station output {display:block;color:var(--accent);font:650 1.3rem/1.25 var(--heading-font)}
.station .problem {color:var(--amber)}
.station button,.history button {font-size:.9rem}
.local-review button:disabled {opacity:.55;cursor:default}
.loss svg {display:block;width:5.3rem;color:var(--series-green)}
.hash {gap:.3rem;margin-top:.25rem}
.hash code {font-size:.86rem;color:var(--text)}
.hash.verified {color:var(--series-green)}
.local-review .inspect {font-size:.86rem;padding:.35rem 1.1rem;border:0;color:var(--accent);text-align:left}
.history {border-top:1px solid var(--line);padding:.5rem 1.1rem .85rem}
.history form {align-items:end;margin:.3rem 0 .8rem}
.history label {min-width:0}
.history select {display:block;width:100%;max-width:100%;min-height:44px;margin-top:.3rem;background:var(--bg);color:var(--text);border:1px solid var(--line)}
.history ol {padding:0;margin:0;max-height:13rem;overflow:auto}
.history li {border-bottom:1px solid var(--line);padding:.45rem 0;justify-content:space-between;font-size:.9rem}
@media(max-width:750px){
  .workflow {grid-template-columns:minmax(0,1fr)}
  .flow-arrow {display:none}
  .station,.station:last-child,.history,.local-review .inspect {padding:.75rem}
  .station:last-child {border:0;border-top:1px solid var(--line)}
}
</style>
