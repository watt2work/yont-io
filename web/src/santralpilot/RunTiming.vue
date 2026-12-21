<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import { locale } from '../preferences'
import { duration, number, times, type Run } from './metrics'
const props=defineProps<{run:Run;now:string;screenMs?:number}>()
const clock=computed(()=>times(props.run,props.now))
const rows=computed(()=>{
  const m=props.run.timing
  const items:[string,number|null|undefined][]=[
    ['Kuyrukta bekleme',clock.value.wait],['İşin yürütülmesi',clock.value.execution],['Uçtan uca süre',clock.value.total],
    ['Makinedeki işlem',m?.host_ms],['Bu tarayıcıda sonucun görünmesi',props.screenMs]
  ]
  if(props.run.kind==='trial') items.push(['Kanıt aracı çağrısı',m?.tool_ms],['İlk yanıt parçası',m?.first_output_ms],
    ['İstem işleme',m?.prompt_ms],['Token üretimi',m?.decode_ms],['Toplam model süresi',m?.model_ms])
  if(props.run.kind==='train') items.push(['Eğitim döngüsü',m?.train_ms])
  if(props.run.kind==='detector') items.push(['Dedektör tasarımı',m?.design_ms],['Sayısal tekrar',m?.replay_ms])
  return items
})
const stamp=(s:string)=>new Date(s).toLocaleTimeString(locale.value,{hour12:false})
</script>
<template>
  <details class="timing"><summary>{{ t('Çalıştırma zamanlaması') }} · {{ duration(clock.total) }}</summary>
    <p>{{ t('Oluşturuldu') }} {{ stamp(run.created_at) }} · {{ t('Başladı') }} {{ run.started_at ? stamp(run.started_at) : '—' }}
      · {{ t('Bitti') }} {{ ['done','failed','cancelled'].includes(run.state) ? stamp(run.updated_at) : '—' }}</p>
    <dl><div v-for="[label,value] in rows" :key="label"><dt>{{ t(label) }}</dt><dd>{{ duration(value) }}</dd></div>
      <div v-if="run.kind==='trial'"><dt>{{ t('Çıkış tokenları') }}</dt><dd>{{ number(run.timing?.output_tokens,0) }}</dd></div>
      <div v-if="run.kind==='trial'"><dt>{{ t('Üretim hızı') }}</dt><dd>{{ run.timing?.decode_ms && run.timing.output_tokens!=null ? number(1000*run.timing.output_tokens/run.timing.decode_ms)+' tok/s' : '—' }}</dd></div>
    </dl><small>{{ t('Çizgi, ölçümün bulunmadığını gösterir.') }}</small>
  </details>
</template>
<style scoped>
.timing{margin:.5rem 0;color:var(--text)}summary{cursor:pointer;min-height:44px;align-content:center;color:var(--accent);font-weight:600}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,9.5rem),1fr));gap:.7rem;margin:.8rem 0}dt,small,p{color:var(--dim);font-size:.86rem}dd{margin:0;font-weight:650;font-variant-numeric:tabular-nums}
</style>
