<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { BatteryCharging, Factory, Flame, Link2, Sun, Waves, Wind, Zap } from 'lucide-vue-next'
import { useRoute, useRouter } from 'vue-router'
import { pastTime } from '../atlas/sites'
import { session, number, utc } from '../api'
import { useLoad, useScope } from '../context'
import { generationUnits,isStorage,readUnitPower,states,technologyName,unitState,usable } from '../fleetMap'
import { t } from '../i18n'
import { assetName, sourceLabel } from '../navigation'
const {assets,equipment,siteAsset,siteId,contextQuery}=useScope(), router=useRouter()
const units=computed(()=>generationUnits(siteId.value,siteAsset.value?.name || session.value?.enterprise || siteId.value,assets.value))
const clock = ref(Date.now())
const route=useRoute()
const historyAt=computed(()=>pastTime(route.query.at))
const power = useLoad(signal => {
  const at = historyAt.value ?? Date.now()
  clock.value = at
  return readUnitPower(units.value, at, signal)
})
const icons={hydro:Waves,wind:Wind,solar:Sun,gas:Factory,storage:BatteryCharging,geothermal:Flame}
function icon(key:string){return Object.hasOwn(icons,key) ? icons[key as keyof typeof icons] : Zap}
function select(id:string){void router.replace({name:'plants',query:{...route.query,site:siteId.value,equipment:id}})}
const selected=computed(()=>units.value.find(u=>u.asset.id===equipment.value) || units.value[0])
const reading=computed(()=>selected.value && power.data.value?.[selected.value.key])
const parent=computed(()=>units.value.find(u=>u.asset.id===selected.value?.asset.connected_to))
function refresh() { if (historyAt.value===null && !document.hidden && !power.loading.value) power.refresh() }
let timer:number
onMounted(()=>{timer=window.setInterval(refresh,5000);document.addEventListener('visibilitychange',refresh)})
onBeforeUnmount(()=>{clearInterval(timer);document.removeEventListener('visibilitychange',refresh)})
</script>
<template>
  <section class="panel unit-twin"><div class="panel-head"><h2>{{ siteAsset?.name || siteId }}</h2><span class="mode">{{ t(historyAt!==null ? 'Geçmiş' : session?.simulation === 'fleet-demo' ? 'Canlı demo' : 'İzleme') }}</span></div>
    <div class="twin-units"><button v-for="u in units" :key="u.key" type="button" :aria-pressed="u.key===selected?.key" @click="select(u.asset.id)">
      <component :is="icon(u.technology)" :size="26"/><strong>{{ assetName(u.asset) }}</strong><span>{{ technologyName(u.technology) }} · {{ number(u.capacity) }} MW</span><b>{{ t(states[unitState(power.data.value?.[u.key]?.sample,clock,isStorage(u))]) }}</b>
      <small v-if="u.asset.connected_to && units.some(p=>p.asset.id===u.asset.connected_to)"><Link2 :size="13"/>{{ units.find(p=>p.asset.id===u.asset.connected_to)?.asset.name }}</small>
    </button></div>
    <div v-if="selected" class="twin-detail"><h3>{{ assetName(selected.asset) }}</h3><dl>
      <dt>{{ t('Aktif güç') }}</dt><dd>{{ usable(reading?.sample,clock,'MW') ? number(reading?.sample?.normalized_value) : '—' }} MW</dd>
      <dt>{{ t('Kaynak ve zaman') }}</dt><dd>{{ sourceLabel(reading?.sample?.source || '') || '—' }} · {{ utc(reading?.sample?.source_time) }} UTC</dd>
      <template v-if="isStorage(selected)"><dt>{{ t('Doluluk') }}</dt><dd>{{ usable(reading?.charge,clock,'%') ? number(reading?.charge?.normalized_value) : '—' }}%</dd><dt>{{ t('Enerji kapasitesi') }}</dt><dd>{{ number(selected.asset.capacity_mwh) }} MWh</dd></template>
      <template v-if="parent"><dt>{{ t('Bağlı ünite') }}</dt><dd>{{ assetName(parent.asset) }}</dd></template>
    </dl><RouterLink class="button" :to="{name:'trend',query:contextQuery}">Trend</RouterLink></div>
    <p v-else class="empty">{{ t('Erişilebilir üretim ünitesi yok.') }}</p>
  </section>
</template>
<style scoped>
.twin-units {display:flex;flex-wrap:wrap;gap:18px;padding:clamp(18px,4vw,48px);background:radial-gradient(ellipse at 40% 100%,var(--tint),transparent 70%)}
.twin-units button {display:grid;justify-items:start;align-content:start;gap:6px;min-width:180px;max-width:100%;padding:17px;text-align:left}.twin-units button>svg,.twin-units b{color:var(--accent)}.twin-units button[aria-pressed=true]{border-color:var(--accent)}.twin-units small{display:flex;gap:5px;align-items:center}.twin-units span,.twin-units small,.twin-detail dt{color:var(--dim);font-size:var(--text-sm)}
.twin-detail {border-top:1px solid var(--line);padding:18px}.twin-detail dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:7px 15px;margin:12px 0;font-size:var(--text-base)}.twin-detail dd{margin:0}
</style>
