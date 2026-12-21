<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { t } from '../i18n'
import { sites, type SiteId } from './caseSites'
import type { mountSiteScene } from './siteScene'

const props=defineProps<{site:SiteId; detail:boolean}>()
const field=defineModel<boolean>('field',{required:true})
watch(field, value=>scene?.setField(value))
const emit=defineEmits<{inspect:[]}>()
const host=ref<HTMLElement>()
const marker=ref({x:50,y:50})
const failed=ref(false)
let scene:ReturnType<typeof mountSiteScene> | undefined
function reset(){scene?.frame(props.detail)}
onMounted(async()=>{
  try {
    const {mountSiteScene}=await import('./siteScene')
    if (!host.value) return
    scene=mountSiteScene(host.value,props.site,(x,y)=>{marker.value={x,y}})
    scene.setField(field.value)
    reset()
  } catch { failed.value=true }
})
watch(()=>props.detail,reset)
onBeforeUnmount(()=>scene?.dispose())
</script>
<template>
  <div class="plant-scene">
    <div ref="host" class="viewport" :aria-label="t(sites[site].source)" role="group">
      <button v-if="!detail" type="button" class="pin" :style="{left:Math.max(25,Math.min(75,marker.x))+'%',top:Math.max(30,Math.min(88,marker.y))+'%'}" @click="emit('inspect')">{{ t(sites[site].point) }}</button>
      <span v-if="failed">{{ t('3B görünüm açılamadı. Konum kaydından devam edebilirsiniz.') }}</span>
    </div>
    <div v-if="!failed" class="tools">
      <template v-if="detail && site==='route'">
        <button type="button" :aria-pressed="!field" @click="field=false">{{ t('2 Aralık · Harita') }}</button>
        <button type="button" :aria-pressed="field" @click="field=true">{{ t('4 Aralık · Saha') }}</button>
      </template>
      <button type="button" @click="scene?.rotate()" >{{ t('Döndür') }}</button>
      <button type="button" @click="reset">{{ t('Kamerayı sıfırla') }}</button>
    </div>
  </div>
</template>
<style scoped>
.plant-scene { position:relative; min-width:0 }
.viewport { position:relative; height:clamp(21rem,34vw,29rem); background:#172b41; overflow:hidden; color:#fff }
.viewport :deep(canvas) { display:block; cursor:grab }
.viewport span { display:block; padding:1rem }
.plant-scene .pin { position:absolute; z-index:1; transform:translate(-50%,calc(-100% - 24px)); background:#0b1426; color:#fff; border-color:#ffcb57; white-space:nowrap }
.pin::after { content:""; position:absolute; width:10px; height:10px; left:calc(50% - 5px); bottom:-29px; border:2px solid white; background:#ffba25; border-radius:50%;box-shadow:0 0 0 5px #ffba2540 }
.pin::before { content:""; position:absolute; width:1px; height:20px; left:50%; top:100%; background:#ffcb57 }
.tools { display:flex; gap:.5rem; margin-top:.5rem; flex-wrap:wrap }
@media(max-width:520px){.viewport{height:16rem}.plant-scene button{font-size:.8rem}}
</style>
