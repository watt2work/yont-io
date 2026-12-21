<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { t } from '../i18n'
import { equipmentView } from '../layers/4-scene'
import { plant } from './state'
const props=defineProps<{address:string; station:boolean}>()
const emit=defineEmits<{close:[]}>()
const layer=ref<HTMLElement>(), canvas=ref<HTMLCanvasElement>()
const open=ref(true), active=ref(-1)
let view:ReturnType<typeof equipmentView>|undefined
const model=computed(()=>props.station?plant.value.transformer:plant.value.inverter)
const zones=computed(()=>props.station?[
  [t('Trafo bağlantıları'),plant.value.transformer.hvKV+' kV'],
  [t('Soğutma yüzeyi'),t('Trafo gövdesi')],
  [t('Şalt bölmesi'),t('Orta gerilim')],
]:[
  [t('DC girişleri'),plant.value.inverter.mppts+' MPPT'],
  [t('Güç katı'),plant.value.inverter.acKW+' kW'],
  [t('AC terminalleri'),plant.value.inverter.acV+' V'],
])
function focus(i:number){active.value=i;view?.focus(i)}
function drill(event:MouseEvent){
  if(!open.value){toggle();return}
  const zone=view?.zoneAt(event)
  if(zone!==undefined && zone>=0)focus(zone)
}
function toggle(){open.value=!open.value;active.value=-1;view?.setOpen(open.value)}
function leaveOnEscape(e:KeyboardEvent){if(e.key==='Escape')emit('close')}
onMounted(()=>{window.addEventListener('keydown',leaveOnEscape);layer.value?.focus();if(canvas.value)view=equipmentView(canvas.value,plant.value,props.station)})
onBeforeUnmount(()=>{window.removeEventListener('keydown',leaveOnEscape);view?.dispose()})
</script>
<template>
  <section ref="layer" tabindex="-1" class="equipment-dialog equipment-layer" :aria-label="t('Ekipman iç görünümü')">
    <div class="equipment-head"><div><small>{{ t('Ekipman iç görünümü') }}</small><h2>{{ address }}</h2></div><button type="button" @click="emit('close')">{{ t('Sahaya dön') }} ↗</button></div>
    <div class="cutaway-stage"><canvas @dblclick="drill" ref="canvas" :aria-label="t('Ekipmanın temsili üç boyutlu kesiti')" />
      <div class="cutaway-caption"><b>{{ t(model.label) }}</b><span>{{ t('Temsili iç yerleşim') }}</span></div>
    </div>
    <div class="cabinet-controls"><button type="button" class="door-action" :aria-pressed="open" @click="toggle">{{ open?t('Kapağı kapat'):t('Kapağı aç') }}</button>
      <button v-for="([name,value],i) in zones" :key="name" type="button" :disabled="!open" :aria-pressed="active===i" @click="focus(active===i?-1:i)"><strong>{{ name }}</strong><small>{{ value }}</small></button>
    </div>
  </section>
</template>
