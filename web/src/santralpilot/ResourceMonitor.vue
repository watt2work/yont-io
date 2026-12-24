<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { request } from '../api'
import { t } from '../i18n'
import { language, locale } from '../preferences'
import ResourceChart from './ResourceChart.vue'
import { computerLabel, gib, number, percent, type Sample, type Worker } from './metrics'
const props=defineProps<{workers:Worker[]}>()
const minutes=ref(5), samples=ref<Sample[]>([]), end=ref(Date.now()), failed=ref(false), compact=ref(false)
const now=ref(Date.now()), clock=setInterval(()=>{now.value=Date.now()},1000)
let offset=0
onBeforeUnmount(()=>clearInterval(clock))
watch(minutes,(window,_,cleanup)=>{
  const abort=new AbortController()
  let timer:ReturnType<typeof setTimeout>
  samples.value=[]; failed.value=false
  async function read(){
    try{
      const response=await request<{server_time:string;samples:Sample[]}>('/santralpilot/resources?minutes='+window,'GET',undefined,abort.signal)
      if(abort.signal.aborted)return
      end.value=Date.parse(response.server_time);offset=end.value-Date.now();samples.value=response.samples;failed.value=false
    }catch{if(!abort.signal.aborted)failed.value=true}
    if(!abort.signal.aborted)timer=setTimeout(read,5000)
  }
  cleanup(()=>{abort.abort();clearTimeout(timer)})
  void read()
},{immediate:true})
const lanes=computed(()=>['inference-mac','training-gpu'].map(name=>{
  const history=samples.value.filter(s=>s.worker===name)
  const latest=history.at(-1)
  const age=latest ? Math.max(0,(now.value+offset-Date.parse(latest.at))/1000) : null
  return {name,history,latest,age,stale:age==null||age>20||failed.value,online:props.workers.some(w=>w.name===name&&w.online)}
}))
const time=(at:string)=>new Date(at).toLocaleTimeString(locale.value,{hour12:false})
</script>
<template>
  <aside class="monitor" :class="{compact}" :aria-label="t('Kaynak izleme')">
    <div class="heading"><div><h2>{{ t('Kaynak izleme') }}</h2><small>{{ t('5 saniyede bir örnek') }}</small></div>
      <div class="tools"><button type="button" :aria-expanded="!compact" @click="compact=!compact">{{ t(compact?'Genişlet':'Küçült') }}</button>
      <select v-if="!compact" v-model="minutes" :aria-label="t('Grafik zaman aralığı')">
        <option v-for="n in [5,15,60]" :key="n" :value="n">{{ n }} {{ t('dk') }}</option>
      </select></div>
    </div>
    <p v-if="failed" role="status">{{ t('Kaynak ölçümleri alınamadı.') }}</p>
    <div v-for="lane in lanes" :key="lane.name" class="machine">
      <header><h3 lang="en">{{ computerLabel(lane.name) }}</h3><span :class="{online:lane.online}">{{ t(lane.online?'Bağlı':'Bağlantı bekleniyor') }}</span></header>
      <p v-if="!compact" class="purpose">{{ lane.name==='training-gpu' ? (language==='tr' ? 'Sentetik örneklerle sınıflandırıcıyı eğitir.' : 'Fits a classifier to synthetic examples.') : (language==='tr' ? 'Seçilen örnekler için tahmin üretir.' : 'Runs inference on the selected examples.') }}</p>
      <template v-if="lane.latest">
        <dl><div><dt>{{ t(lane.name==='inference-mac'?'Birleşik RAM':'Sistem RAM’i') }}</dt><dd>{{ gib(lane.latest.ram_used) }} / {{ gib(lane.latest.ram_total) }}</dd></div>
          <div><dt>{{ t(lane.name==='inference-mac'?'GPU’ya ayrılan ortak bellek':'Ayrı VRAM') }}</dt><dd>{{ gib(lane.latest.gpu_used) }}<template v-if="lane.latest.gpu_total"> / {{ gib(lane.latest.gpu_total) }}</template></dd></div>
          <div><dt>{{ t('GPU yükü') }}</dt><dd>{{ number(lane.latest.gpu_pct,0) }}<template v-if="lane.latest.gpu_pct!=null">%</template></dd></div></dl>
        <div class="meters" aria-hidden="true"><i v-for="key in (['ram','graphics','util'] as const)" :key="key"><b :class="key" :style="{width:Math.min(100,percent(lane.latest,key) ?? 0)+'%'}"></b></i></div>
        <ResourceChart v-if="!compact" :computer="computerLabel(lane.name)" :samples="lane.history" :end="now+offset" :minutes="minutes"/>
        <small class="stamp" :class="{stale:lane.stale}">{{ t(lane.stale?'Eski ölçüm':'Son ölçüm') }} · {{ time(lane.latest.at) }} · {{ number(lane.age,0) }} s</small>
      </template>
      <p v-else>{{ t('Kaynak ölçümü bekleniyor.') }}</p>
    </div>
    <div class="legend"><span><i></i>RAM</span><span><i></i>{{ t('GPU belleği') }}</span><span><i></i>{{ t('GPU yükü') }}</span></div>
    <details v-show="!compact"><summary>{{ t('Ölçüm geçmişi') }}</summary>
      <p>{{ t('Mac GPU belleği birleşik RAM içindeki tahsistir. Grafiklerde bellek, kendi kapasitesinin yüzdesidir.') }}</p>
      <div v-for="lane in lanes" :key="lane.name" class="sample-list"><strong lang="en">{{ computerLabel(lane.name) }}</strong>
        <table v-if="lane.history.length"><caption>{{ t('Seçili aralıktaki örnekler') }}</caption><thead><tr>
          <th>{{ t('Saat') }}</th><th>RAM</th><th>{{ t('GPU belleği') }}</th><th>{{ t('GPU yükü') }}</th><th>Swap</th><th>{{ t('1 dk yük') }}</th>
        </tr></thead><tbody><tr v-for="s in lane.history.slice().reverse()" :key="s.at"><td>{{ time(s.at) }}</td><td>{{ gib(s.ram_used) }}</td><td>{{ gib(s.gpu_used) }}</td><td>{{ number(s.gpu_pct,0) }}<template v-if="s.gpu_pct!=null">%</template></td><td>{{ gib(s.swap_used) }}</td><td>{{ number(s.load_1m) }}</td></tr></tbody></table>
      </div>
    </details>
  </aside>
</template>
<style scoped>
.monitor{align-self:start;min-width:0;border:1px solid var(--line);background:var(--panel);padding:clamp(.8rem,1.5vw,1.2rem)}
.heading,.machine header,.legend{display:flex;align-items:center;justify-content:space-between;gap:.65rem}
.heading{flex-wrap:wrap}.tools{display:flex;align-items:center;gap:.35rem}.tools button{min-height:44px;padding:0 .45rem;color:var(--accent);background:transparent;border:1px solid var(--control-line)}.compact .machine{margin-top:.25rem;padding:.5rem 0}
h2,h3,p{margin:0}.heading h2{font-size:1.12rem}.heading select,summary{min-height:44px}.heading select{border:1px solid var(--control-line);padding:0 .45rem}
.machine{border-top:1px solid var(--line);padding:.65rem 0;margin-top:.6rem}h3{font-size:1rem}.machine header>span,.stamp,small,p,.legend{font-size:.78rem;color:var(--dim)}
.machine header>span:before{content:'';display:inline-block;width:.45rem;height:.45rem;background:currentColor;border-radius:50%;margin-right:.35rem}.machine header>.online{color:var(--success)}
dl{margin:.5rem 0 0}dl div{display:flex;justify-content:space-between;align-items:baseline;gap:.6rem;margin:.2rem 0}dt{color:var(--dim);font-size:.83rem}dd{font-size:.83rem;margin:0;text-align:right;font-variant-numeric:tabular-nums}.stale{color:var(--amber)}
.meters{display:grid;gap:2px;margin-top:.5rem}.meters i{height:3px;background:var(--line)}.meters b{display:block;height:100%;background:var(--accent)}.meters .graphics{background:var(--amber)}.meters .util{background:var(--series-green)}
.legend{justify-content:flex-start;flex-wrap:wrap}.legend i{display:inline-block;width:.9rem;margin-right:.2rem;vertical-align:middle;border-top:2px solid var(--accent)}.legend span:nth-child(2) i{border-color:var(--amber);border-style:dashed none none}.legend span:nth-child(3) i{border-color:var(--series-green);border-style:dotted none none}
details{border-top:1px solid var(--line);margin-top:.65rem}summary{align-content:center;cursor:pointer;color:var(--accent);font-size:.87rem}.sample-list{max-height:16rem;overflow:auto;margin:.6rem 0}.sample-list table{width:100%;font-size:.76rem;border-collapse:collapse}.sample-list th,.sample-list td{padding:.25rem;text-align:start}.sample-list caption{text-align:start;color:var(--dim)}.stamp{display:block}
.machine h3{min-width:0;line-height:1.2;overflow-wrap:anywhere}.machine .purpose{color:var(--dim);font-size:.8rem;line-height:1.4;margin:.24rem 0 .55rem}
</style>
