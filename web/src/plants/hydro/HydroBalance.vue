<script setup lang="ts">
import { computed } from 'vue'
import { ArrowDownUp, Droplets, Scale } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import { timeLabel, type Frame } from './model'

const props=defineProps<{frame:Frame; comparison?:Frame}>()
const incoming=computed(()=>props.frame.inflow+Math.max(0,-props.frame.storageRate))
const branches=computed(()=>[
  {label:'Türbin hattı',value:props.frame.turbine_flow,kind:'turbine'},
  {label:'Dolusavak',value:props.frame.spillway_flow,kind:'spill'},
  {label:'Depolamaya giden',value:Math.max(0,props.frame.storageRate),kind:'storage'},
])
const losses=computed(()=>[
  {label:'Cebri boru kaybı',n:props.frame.pipeLoss},
  {label:'Izgarada ilave kayıp',n:props.frame.rackLoss},
])
</script>
<template>
  <section class="hy-balance" :aria-label="t('Su ve enerji dengesi')">
    <header><h3><Scale :size="18"/>{{ t('Su ve enerji dengesi') }}</h3><span>{{ t('Senaryo hesabı') }} · T+{{ timeLabel(frame.seconds) }}</span></header>
    <div class="hy-ledgers">
      <section><h4><Droplets :size="15"/>{{ t('Su bütçesi') }}</h4>
        <dl><div><dt>{{ t('Gelen su debisi') }}</dt><dd>{{ number(frame.inflow,1) }} m³/s</dd></div>
          <div v-if="frame.storageRate<0"><dt>{{ t('Depolamadan çekilen') }}</dt><dd>{{ number(-frame.storageRate,1) }} m³/s</dd></div></dl>
        <div class="hy-volume-bar" aria-hidden="true"><i v-for="b in branches" :key="b.kind" :class="b.kind" :style="{width:(incoming ? 100*b.value/incoming : 0)+'%'}"/></div>
        <dl><div v-for="b in branches" :key="b.kind"><dt><i :class="b.kind"/>{{ t(b.label) }}</dt><dd>{{ number(b.value,1) }} m³/s</dd></div>
          <div class="total"><dt>{{ t('Başlangıca göre rezervuar hacmi') }}</dt><dd>{{ number(frame.storageChange,0) }} m³</dd></div></dl>
      </section>
      <section><h4><ArrowDownUp :size="15"/>{{ t('Düşü hesabı') }}</h4>
        <dl><div><dt>{{ t('Brüt düşü') }}</dt><dd>{{ number(frame.grossHead,2) }} m</dd></div>
          <div v-for="l in losses" :key="l.label"><dt>{{ t(l.label) }}</dt><dd>{{ number(l.n,2) }} m</dd></div>
          <div class="total"><dt>{{ t('Net düşü') }}</dt><dd>{{ number(frame.net_head,2) }} m</dd></div>
          <div v-if="frame.backwater>0"><dt>{{ t('Mansapta ilave kot') }}</dt><dd>{{ number(frame.backwater,2) }} m</dd></div></dl>
      </section>
      <section v-if="comparison" class="hy-difference"><h4>{{ t('Referansa göre fark') }}</h4>
        <p>{{ t('Referans aynı başlangıç kotu, gelen su ve kanat açıklığıyla hesaplanır.') }}</p>
        <dl><div><dt>{{ t('Güç farkı') }}</dt><dd data-delta="power">{{ number(frame.active_power-comparison.active_power,2) }} MW</dd></div>
          <div><dt>{{ t('Enerji farkı') }}</dt><dd data-delta="energy">{{ number(frame.energy-comparison.energy,2) }} MWh</dd></div>
          <div><dt>{{ t('Net düşü farkı') }}</dt><dd>{{ number(frame.net_head-comparison.net_head,2) }} m</dd></div></dl>
      </section>
    </div>
  </section>
</template>
<style scoped>
.hy-balance{border:1px solid var(--line);border-radius:8px;background:var(--panel);font-variant-numeric:tabular-nums}
header,h3,h4,dl>div,dt{display:flex;align-items:center}header{justify-content:space-between;gap:8px;flex-wrap:wrap;border-bottom:1px solid var(--line);padding:11px 15px}
h3{font-size:var(--text-lg);gap:7px}h4{font-size:var(--text-base);gap:6px;margin:0 0 9px}h3 svg,h4 svg{color:var(--hy-accent)}header span,p{font-size:var(--text-xs);color:var(--dim)}
.hy-ledgers{display:flex;flex-wrap:wrap}.hy-ledgers section{flex:1 1 215px;min-width:0;padding:12px 16px}.hy-ledgers section+section{border-left:1px solid var(--line)}
dl{display:grid;gap:6px;margin:0}dl>div{justify-content:space-between;gap:10px;line-height:1.18}dt{gap:5px;font-size:var(--text-sm);color:var(--dim)}dd{margin:0;font-size:var(--text-base);white-space:nowrap;font-weight:600}
.total{padding-top:7px;margin-top:3px;border-top:1px solid var(--line)}.total dd,.hy-difference dd{color:var(--hy-accent)}p{line-height:1.4;margin-bottom:10px}
.hy-volume-bar{display:flex;overflow:hidden;height:7px;border-radius:4px;margin:8px 0;background:var(--line)}i.turbine{background:var(--hy-accent)}i.spill{background:#659ce6}i.storage{background:#cba266}dt i{width:7px;height:7px;border-radius:50%}
@media(max-width:590px){.hy-ledgers{display:grid}.hy-ledgers section+section{border-left:0;border-top:1px solid var(--line)}}
</style>
