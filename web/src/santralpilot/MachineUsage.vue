<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { t } from '../i18n'
import { locale } from '../preferences'
import { request } from '../api'
import { rehearsal } from './caseTransport'
import { gib, number, type Sample } from './metrics'

const props = defineProps<{ training: boolean; inferring: boolean }>()
interface Counters {at:number; cpu?:number; gpu?:number; ram:number; total:number; graphics?:number; vram?:number}
const hosts = ['training-gpu', 'inference-mac'] as const
type Host = typeof hosts[number]
const series = reactive<Record<Host, Counters[]>>({ 'training-gpu': [], 'inference-mac': [] })
const failed = reactive({ 'training-gpu': false, 'inference-mac': false })
const now = ref(Date.now())
let offset = 0
const clock = setInterval(() => { now.value = Date.now() + offset }, 1000)
let timer: ReturnType<typeof setTimeout>
let activeRequest: AbortController | undefined
function current(host: Host) {
  const last = series[host].at(-1)
  return !failed[host] && last && now.value - last.at < (rehearsal ? 9000 : 20000) ? last : undefined
}
const stations = computed(() => hosts.map(host => ({host, item: current(host)})))
function trace(host: Host, key:'cpu'|'gpu') {
  let previous = 0
  return series[host].map(sample => {
    const value = sample[key]
    if (value == null) { previous = 0; return '' }
    const segment = sample.at - previous > 8000 ? 'M' : 'L'
    previous = sample.at
    return segment + (180 - (now.value - sample.at) * .003) + ',' + (38 - value * .35)
  }).join(' ')
}
async function sample(host: Host, signal: AbortSignal) {
  try {
    const res = await fetch('/rehearsal/resources/'+host, {method:'POST', headers:{'X-Rehearsal':'1'}, signal})
    if (!res.ok) throw new Error('offline')
    const data: Counters = await res.json()
    if (signal.aborted) return
    now.value = Date.now()
    series[host] = [...series[host].filter(item => item.at > now.value - 60000), data]
    failed[host] = false
  } catch { if (!signal.aborted) failed[host] = true }
}
async function portalSamples(signal:AbortSignal) {
  try {
    const data = await request<{server_time:string;samples:Sample[]}>('/santralpilot/resources?minutes=1','GET',undefined,signal)
    if (signal.aborted) return
    now.value = Date.parse(data.server_time)
    offset = now.value - Date.now()
    for (const host of hosts) {
      series[host] = data.samples.filter(s=>s.worker===host).map(s=>({
        at:Date.parse(s.at),cpu:s.cpu_pct,gpu:s.gpu_pct,ram:s.ram_used,total:s.ram_total,graphics:s.gpu_used,vram:s.gpu_total,
      }))
      failed[host] = !series[host].length
    }
  } catch {
    if (!signal.aborted) for (const host of hosts) failed[host] = true
  }
}
async function poll() {
  clearTimeout(timer)
  activeRequest?.abort()
  if (document.hidden) return
  const controller = new AbortController()
  activeRequest = controller
  if (rehearsal) await Promise.all(hosts.map(host => sample(host, controller.signal)))
  else await portalSamples(controller.signal)
  const interval = rehearsal ? (props.training || props.inferring ? 250 : 950) : 3000
  if (!controller.signal.aborted) timer = setTimeout(poll, interval)
}
onMounted(() => { document.addEventListener('visibilitychange', poll); void poll() })
onBeforeUnmount(() => {
  clearInterval(clock)
  clearTimeout(timer)
  activeRequest?.abort()
  document.removeEventListener('visibilitychange', poll)
})
</script>

<template>
  <div class="fleet">
    <div v-for="{host,item} in stations" :key="host" class="machine" :data-host="host">
      <div class="machine-title">
        <b>{{ host==='training-gpu'?'Training Computer':'Inference Computer' }} <span>{{ host==='training-gpu'?'CachyOS':'inference-mac' }}</span></b>
        <span v-if="item" class="stamp"><i/>{{ new Date(item.at).toLocaleTimeString(locale,{hour12:false}) }}</span>
      </div>
      <small>{{ host==='training-gpu'?'NVIDIA RTX 4070 Ti SUPER · 16 GiB':'Apple M4 · 24 GiB' }}</small>
        <div v-if="item" class="readings">
          <div class="load">
            <span class="cpu">CPU {{ item.cpu==null?'—':number(item.cpu,1)+'%' }}</span>
            <span class="gpu">GPU {{ item.gpu==null?'—':number(item.gpu,1)+'%' }}</span>
          </div>
          <svg viewBox="0 0 180 40" preserveAspectRatio="none" role="img" :aria-label="t('Son dakika · CPU ve GPU kullanımı')">
            <path d="M0 3H180 M0 20H180 M0 38H180" stroke="var(--line)"/>
            <path :d="trace(host,'cpu')" class="cpu"/><path :d="trace(host,'gpu')" class="gpu"/>
            <circle v-for="k in (['cpu','gpu'] as const)" :key="k" :class="k" :cx="180-(now-item.at)*.003"
              :cy="38-(item[k]??0)*.35" :r="item[k]==null?0:2.2"/>
          </svg>
          <div class="memory">
            <span>RAM {{ gib(item.ram) }} / {{ gib(item.total) }}</span>
            <span>{{ host==='training-gpu'?'VRAM':t('GPU paylaşımı') }} {{ gib(item.graphics) }}<template v-if="item.vram"> / {{ gib(item.vram) }}</template></span>
          </div>
        </div>
        <p v-else>{{ failed[host] || series[host].length ? t('Ölçüm alınamadı. Yeniden deneniyor.') : t('Kaynaklar okunuyor…') }}</p>
    </div>
  </div>
</template>

<style scoped>
.fleet {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));background:var(--panel);border-block:1px solid var(--line)}
.machine {padding:.85rem 1.1rem;font-size:.86rem;line-height:1.48;min-width:0;font-variant-numeric:tabular-nums}
.machine+.machine {border-inline-start:1px solid var(--line)}
.machine-title,.load,.memory {display:flex;flex-wrap:wrap;align-items:center;gap:.2rem .9rem}
.machine-title {justify-content:space-between}
.machine-title b {font:650 1.08rem/1.25 var(--heading-font)}
.machine-title b span {white-space:nowrap}
.machine-title b span::before {content:"· "}
.machine small,.stamp {font-size:.81rem;color:var(--dim)}
.stamp {display:flex;align-items:center;gap:.4rem}
.stamp i {background:var(--series-green);border-radius:50%;height:.48rem;width:.48rem}
.readings {display:grid;grid-template-columns:auto minmax(4rem,1fr);align-items:center;gap:.2rem 1rem;margin-top:.4rem}
.memory {grid-column:1/-1;font-size:.83rem}
.load {font-size:1rem;font-weight:650}
svg {width:100%;height:30px;display:block;fill:none;overflow:hidden}
.cpu {color:var(--accent)}.gpu {color:var(--series-green)}
svg path:is(.cpu,.gpu) {stroke:currentColor;stroke-width:1.75;vector-effect:non-scaling-stroke}
svg circle {fill:currentColor}
@media(max-width:940px){
  .readings {grid-template-columns:minmax(0,1fr)}
  .machine {padding:.75rem}
}
@media(max-width:550px){
  .machine {padding:.55rem .4rem}
  .machine-title b {font-size:.86rem;min-height:3.75em}
  .machine-title b span,.machine small {display:block}
  .machine-title b span::before {content:none}
  .machine small {min-height:3em}
  .memory,.machine small,.stamp {font-size:.72rem}
  .load {font-size:.84rem;line-height:1.3}
  .load,.memory {align-items:start;flex-direction:column}
}
</style>
