<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { t } from '../i18n'
import type { TwinLevel, mountCaseTwin } from './caseTwin'
import { twinLocations } from './journey'
import facilityView from '../atlas/media/c01-facility.webp'
import hallView from '../atlas/media/c01-hall.webp'
import unitView from '../atlas/media/c01-unit.webp'
import bearingView from '../atlas/media/c01-bearing.webp'
const props=defineProps<{level:TwinLevel}>()
const emit=defineEmits<{select:[level:TwinLevel];displayed:[level:TwinLevel]}>()
const host=ref<HTMLElement>(), plan=ref<HTMLCanvasElement>(), ready=ref(false), failed=ref(false), spread=ref(false)
const marker=ref({x:50,y:50,visible:false})
const order:TwinLevel[]=['facility','hall','unit','bearing']
const views:Record<TwinLevel,string>={facility:facilityView,hall:hallView,unit:unitView,bearing:bearingView}
const location=computed(()=>twinLocations[props.level])
const next=computed(()=>order[Math.min(3,order.indexOf(props.level)+1)])
let twin:ReturnType<typeof mountCaseTwin>|undefined,closed=false
function fallback(){if(closed)return;failed.value=true;ready.value=false;twin?.dispose();twin=undefined;emit('displayed',props.level)}
onMounted(async()=>{
  try {
    const {mountCaseTwin}=await import('./caseTwin')
    // Give the location image a paint before allocating the WebGL context and compiling materials.
    await new Promise<void>(resolve=>requestAnimationFrame(()=>setTimeout(resolve,0)))
    if(closed||!host.value)return
    twin=mountCaseTwin(host.value,plan.value,()=>{ready.value=true},fallback,(x,y,visible)=>{marker.value={x,y,visible}},level=>emit('displayed',level))
    twin.focus(props.level,false,false)
  }catch{fallback()}
})
watch(()=>props.level,level=>{spread.value=false;if(failed.value)emit('displayed',level);else twin?.focus(level)})
onBeforeUnmount(()=>{closed=true;twin?.dispose()})
function separate(){spread.value=!spread.value;twin?.focus(props.level,spread.value)}
function keys(event:KeyboardEvent){
  const actions:Record<string,()=>void>={ArrowLeft:()=>twin?.orbit(-.24),ArrowRight:()=>twin?.orbit(.24),ArrowUp:()=>twin?.zoom(.82),ArrowDown:()=>twin?.zoom(1.22),Home:()=>twin?.focus(props.level,spread.value)}
  if(actions[event.key]){event.preventDefault();actions[event.key]()}
}
</script>
<template>
  <div class="twin" :data-level="level" :data-ready="ready" :data-fallback="failed">
    <div class="scene" ref="host" tabindex="0" role="group" :aria-label="t('Tesisin üç boyutlu kesiti. Ok tuşlarıyla döndürün ve yakınlaştırın.')" @keydown="keys">
      <div class="scene-heading"><span>{{ t('HES dijital ikizi') }}</span><strong>{{ t(location.name) }}</strong></div>
      <div v-show="ready && level!=='facility'" class="inset"><span>{{ t('Salon planı') }} · {{ t('Ünite 1') }}</span><canvas ref="plan" width="136" height="70" :aria-label="t('Kesitte seçili ünitenin türbin salonu içindeki konumu')"/></div>
      <div v-if="!ready" class="fallback"><img :src="views[level]" :alt="t(location.name)" decoding="async" fetchpriority="high">
        <span role="status">{{ t(failed?'2B referans · Bu cihazda 3B görünüm açılamadı.':'Tesis önizlemesi · Etkileşimli 3B hazırlanıyor.') }}</span>
      </div>
      <button v-if="ready && marker.visible && level!=='bearing'" type="button" class="marker" :style="{left:marker.x+'%',top:marker.y+'%'}" @click="emit('select',next)">{{ t(twinLocations[next].name) }} <span aria-hidden="true">›</span></button>
      <span v-if="ready && marker.visible && level==='bearing'" class="marker tag" :style="{left:marker.x+'%',top:marker.y+'%'}">C01</span>
    </div>
    <div class="spatial" :aria-label="t('Tesis içinde konum')"><button v-for="key in order" :key="key" type="button" :aria-pressed="level===key" @click="emit('select',key)">{{ t(twinLocations[key].short) }}</button></div>
    <p class="explain">{{ t(location.detail) }}</p>
    <div v-if="ready" class="twin-tools"><button type="button" @click="twin?.orbit(.38)">{{ t('Döndür') }}</button><button type="button" @click="twin?.zoom(.78)">{{ t('Yakınlaştır') }}</button><button type="button" @click="twin?.zoom(1.28)">{{ t('Uzaklaştır') }}</button><button type="button" @click="twin?.focus(level,spread)">{{ t('Kamerayı sıfırla') }}</button><button v-if="level==='bearing'" type="button" :aria-pressed="spread" @click="separate">{{ t(spread?'Montajı birleştir':'Parçaları ayır') }}</button></div>
  </div>
</template>
<style scoped>
.twin{min-width:0;background:var(--panel);border:1px solid var(--line)}.scene{background:#172e41;height:clamp(19rem,38vw,33rem);position:relative;overflow:hidden;isolation:isolate}.scene :deep(.twin-renderer){position:absolute;inset:0;width:100%;height:100%;display:block}
.inset{position:absolute;z-index:1;right:.65rem;bottom:.65rem;background:#101e34ed;border:1px solid #526883;color:#edf3ff;padding:.22rem .35rem;pointer-events:none;font-size:.70rem}.inset span{display:block}.inset canvas{display:block;width:clamp(4.6rem,9vw,8.5rem);height:auto}.scene-heading,.fallback span,.marker{color:#edf3ff;background:#101e34ed}.scene-heading{pointer-events:none;position:absolute;left:.8rem;top:.8rem;padding:.48rem .7rem;border:1px solid #60a5fa66;border-radius:4px;z-index:1}.scene-heading span,.scene-heading strong{display:block}.scene-heading span{font-size:.72rem;color:#c9d7ea}.scene-heading strong{font:600 1.02rem var(--heading-font)}
.scene .marker{position:absolute;transform:translate(-50%,-100%);min-height:44px;border:1px solid #86b9ff;padding:.35rem .6rem;z-index:2;font-size:.77rem;box-shadow:0 2px 6px #07132260}.scene .tag{min-height:0;pointer-events:none;font-weight:700}.fallback{position:absolute;inset:0;pointer-events:none}.fallback img{width:100%;height:100%;object-fit:cover}.fallback span{position:absolute;left:.7rem;right:.7rem;bottom:.55rem;padding:.4rem}
.spatial,.twin-tools{display:flex;flex-wrap:wrap;gap:.2rem .6rem;padding:0 .65rem}.spatial{border-bottom:1px solid var(--line)}.spatial button,.twin-tools button{min-height:44px;border:0;background:transparent;padding:.28rem .32rem;color:var(--text);font-size:.84rem}.spatial button[aria-pressed=true]{font-weight:700;box-shadow:inset 0 -3px var(--accent)}.twin-tools{border-top:1px solid var(--line)}.twin-tools button{color:var(--accent)}.explain{padding:0 .9rem;font-size:.9rem}.twin :focus-visible{outline:2px solid var(--focus);outline-offset:6px}.scene:focus-visible{outline-offset:-4px}
</style>
