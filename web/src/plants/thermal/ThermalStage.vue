<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Box, Crosshair, DraftingCompass, ScanSearch, Expand, Image as Picture, Minimize, Mountain, RotateCcw, ScanLine, Tags } from 'lucide-vue-next'
import { useRoute, useRouter } from 'vue-router'
import { number } from '../../api'
import { t } from '../../i18n'
import { equipment, equipmentFor, equipmentIds, type EquipmentId } from './equipment'
import { parts, partForSignal, partSignals, type AssemblyView } from './inspection'
import { anchors, groupIds, groups, type GroupId } from './layout'
import { sensors, type Frame, type Signal } from './model'
import type { ScreenAnchors } from './ThermalScene.vue'
import cutaway from './media/combined-cycle-cutaway.webp'
import exterior from './media/combined-cycle-exterior.webp'
import '../twin/twin.css'

const ThermalScene = defineAsyncComponent(() => import('./ThermalScene.vue'))
const props = defineProps<{ selected: Signal; values: Partial<Frame>; motion: number; source: string }>()
const emit = defineEmits<{ select: [signal: Signal] }>()
const area = ref<HTMLElement>(), scene = ref<InstanceType<typeof ThermalScene>>()
type View = 'section' | 'orbit' | 'yard' | 'equipment'
const flatView = ref<'section'|'yard'>('section'), showTags = ref(true), full = ref(false), failed = ref(false)
const route = useRoute(), router = useRouter()
const linkedEquipment = computed(() => equipmentIds.find(id => id === route.query.assembly))
const mode = computed<View>(() => route.query.mode==='3d' ? 'orbit' : linkedEquipment.value ? 'equipment' : flatView.value)
const machineId = computed(() => mode.value==='orbit' ? linkedEquipment.value : undefined)
const currentPart = computed(() => machineId.value
  ? parts[machineId.value].find(p => p.id===route.query.inspect) || parts[machineId.value][0] : undefined)
const layout = ref<AssemblyView>('section'), spread = ref(65)
const layouts = {closed:'Kapalı gövde', section:'Gövde kesiti', exploded:'Ayrıştırılmış'}
const activeEquipment = ref<EquipmentId>(equipmentFor(props.selected))
const assembly = computed(() => equipment[activeEquipment.value])
function navigate(next:View, id?:EquipmentId, part?:string) {
  if (next==='section' || next==='yard') flatView.value=next
  if (route.name!=='plants') return
  const modeQuery = next==='orbit' ? '3d' : undefined
  if (route.query.mode===modeQuery && route.query.assembly===id && route.query.inspect===part) return
  void router.replace({query:{...route.query,mode:modeQuery,assembly:id,inspect:part},hash:route.hash})
}
const plateState = ref<'loading' | 'ready' | 'error'>('loading'), plateAttempt = ref(0)
watch([mode, activeEquipment], () => { plateState.value = 'loading' }, {flush:'sync'})
function finishPlate(event: Event, state: 'ready' | 'error') {
  const img = event.currentTarget as HTMLImageElement
  if (mode.value === 'equipment' && img.dataset.equipment === activeEquipment.value && img.isConnected) plateState.value = state
}
function retryPlate() { plateState.value = 'loading'; plateAttempt.value++ }
const localSignals = computed(() => Object.keys(assembly.value.points) as Signal[])
async function inspectFeature() {
  const part=currentPart.value
  if (!part) return
  const feature=part.feature
  if (feature.separate) {
    layout.value='exploded'
    if (spread.value<65) spread.value=65
  } else if (layout.value==='closed') layout.value='section'
  await nextTick()
  if (currentPart.value===part) scene.value?.focusFeature(feature)
}
function openEquipment(id: EquipmentId) {
  if (mode.value==='orbit') navigate('orbit',id,partForSignal(id,props.selected).id)
  else navigate('equipment',id)
}
function pickPart(id:string) {
  if (machineId.value && parts[machineId.value].some(p=>p.id===id)) navigate('orbit',machineId.value,id)
}
watch([mode,linkedEquipment,currentPart], () => {
  const id = linkedEquipment.value
  if (!id) return
  activeEquipment.value = id
  const part = currentPart.value
  if (part) {
    if (!partSignals(part).includes(props.selected)) emit('select',partSignals(part)[0])
  } else if (!equipment[id].points[props.selected]) emit('select',equipment[id].primary[0])
}, {immediate:true})
watch(() => props.selected, signal => {
  const id = equipmentFor(signal,linkedEquipment.value || activeEquipment.value)
  activeEquipment.value = id
  if (currentPart.value && !partSignals(currentPart.value).includes(signal))
    navigate('orbit',id,partForSignal(id,signal,currentPart.value?.id).id)
  else if (mode.value==='equipment' && id!==linkedEquipment.value) navigate('equipment',id)
})
const projected = ref<ScreenAnchors>({})
const pins = computed(() => currentPart.value ? partSignals(currentPart.value) :
  groupIds.map(group => sensors[props.selected].group===group ? props.selected : groups[group].point))
const callouts = computed(() => {
  if (mode.value === 'equipment') {
    const { primary, points } = assembly.value
    const visible: Signal[] = [...primary]
    if (!visible.includes(props.selected) && points[props.selected]) {
      // Replace the nearest instrument so left-to-right leader lines stay readable.
      const px = points[props.selected]![0]
      const nearest = visible.reduce((a,b) => Math.abs(points[a]![0]-px) <= Math.abs(points[b]![0]-px) ? a : b)
      visible[visible.indexOf(nearest)] = props.selected
    }
    return visible.sort((a,b) => points[a]![0] - points[b]![0]).map((signal,i) => ({
      signal, point: points[signal]!, x: [15,50,84][i], y: [16,84,17][i],
      color: groups[sensors[signal].group as GroupId].color,
    }))
  }
  const placed: { x: number; y: number }[] = []
  return pins.value.flatMap((signal, index) => {
    const in3d = mode.value === 'orbit'
    const point = in3d ? projected.value[signal] : anchors[signal].image
    if (!point) return []
    let [x,y] = anchors[signal].label
    if (in3d) {
      x = Math.max(12, Math.min(88, point[0] + (index % 2 ? -3 : 3)))
      y = Math.max(10, Math.min(89, point[1] + (index % 2 ? 13 : -15)))
      // Keep adjacent equipment labels apart as the camera rotates.
      for (const other of placed) {
        if (Math.abs(other.x-x) < 19 && Math.abs(other.y-y) < 15)
          y = other.y > 60 ? other.y-16 : other.y+16
      }
    }
    placed.push({x,y})
    return [{signal, point, x, y, color: groups[sensors[signal].group as GroupId].color}]
  })
})
function fallback() {
  failed.value = true; projected.value = {}
  if (machineId.value) navigate('equipment',machineId.value)
  else navigate('section')
}
function changeMode(next: View) {
  if (next===mode.value) return
  failed.value = false; projected.value = {}
  if (next==='equipment') navigate(next,activeEquipment.value)
  else if (next==='orbit' && mode.value==='equipment') openDetail()
  else navigate(next)
}
function openDetail() {
  const id=activeEquipment.value
  navigate('orbit',id,partForSignal(id,props.selected).id)
}
function syncFull() { full.value = Boolean(area.value && document.fullscreenElement === area.value) }
async function expand() {
  try { if (full.value) await document.exitFullscreen(); else await area.value?.requestFullscreen() }
  catch { syncFull() }
}
onMounted(() => document.addEventListener('fullscreenchange', syncFull))
onBeforeUnmount(() => document.removeEventListener('fullscreenchange', syncFull))
</script>
<template>
  <div ref="area" class="twin-scene thermal-stage">
    <header class="twin-scene-tools">
      <div class="twin-view-switch" role="group" :aria-label="t('Sahne görünümü')">
        <button type="button" :aria-pressed="mode==='yard'" @click="changeMode('yard')"><Mountain :size="15"/>{{ t('Dış görünüm') }}</button>
        <button type="button" :aria-pressed="mode==='section'" @click="changeMode('section')"><Picture :size="15"/>{{ t('Kesit') }}</button>
        <button type="button" :aria-pressed="mode==='equipment'" @click="changeMode('equipment')"><ScanLine :size="15"/>{{ t('Ekipman') }}</button>
        <button type="button" :aria-pressed="mode==='orbit'" @click="changeMode('orbit')"><Box :size="15"/>{{ t('3B') }}</button>
      </div>
      <div class="twin-layers" role="group" :aria-label="t('Sahne katmanları')">
        <button v-if="mode!=='yard'" type="button" :aria-pressed="showTags" :aria-label="t('Sensör etiketleri')" :title="t('Sensör etiketleri')" @click="showTags=!showTags"><Tags :size="16"/></button>
      </div>
    </header>
    <div v-if="mode==='equipment' || mode==='orbit'" class="equipment-tabs" role="group" :aria-label="t('Ekipman seçimi')">
      <button v-for="id in equipmentIds" :key="id" type="button" :aria-pressed="(mode==='orbit'?machineId:activeEquipment)===id" @click="openEquipment(id)">{{ t(equipment[id].name) }}</button>
    </div>
    <div v-if="machineId" class="assembly-bar">
      <div class="view-switch assembly-layout" role="group" :aria-label="t('3B görünüm düzeni')">
        <button v-for="(name,id) in layouts" :key="id" type="button" :aria-pressed="layout===id" @click="layout=id">{{ t(name) }}</button>
      </div>
      <label v-if="layout==='exploded'" class="spacing">{{ t('Parça aralığı') }}
        <input v-model.number="spread" type="range" min="0" max="100" step="5" :aria-label="t('Parça aralığı')"/>
      </label>
    </div>
    <div class="image-surround"><div class="thermal-viewport">
      <button v-if="area?.requestFullscreen" class="twin-enlarge" type="button" :aria-label="t(full?'Tam ekrandan çık':'Tam ekran')" :title="t(full?'Tam ekrandan çık':'Tam ekran')" @click="expand"><component :is="full?Minimize:Expand" :size="16"/></button>
      <img v-if="mode==='section'" :src="cutaway" width="1672" height="941" draggable="false" :alt="t('Gaz türbini, atık ısı kazanı, buhar türbini, kondenser ve jeneratörün kesit görünümü.')"/>
      <img v-else-if="mode==='yard'" :src="exterior" width="1672" height="941" draggable="false" :alt="t('Kapalı türbin binaları, atık ısı kazanı, baca ve soğutma grubu.')"/>
      <img v-else-if="mode==='equipment'" :key="activeEquipment+'-'+plateAttempt" :src="assembly.image" :data-state="plateState"
        @load="finishPlate($event,'ready')" @error="finishPlate($event,'error')" width="1672" height="941" draggable="false" :alt="t(assembly.name)+' · '+t(assembly.description)" :data-equipment="activeEquipment"/>
      <ThermalScene v-else ref="scene" :selected="selected" :pins="pins" :motion="motion" :assembly="machineId" :part="currentPart?.id"
        :layout="layout" :spread="spread/100" @pick="pickPart" @inspect="openEquipment" @project="projected=$event" @unavailable="fallback"/>
      <div v-if="mode==='equipment' && plateState!=='ready'" class="plate-status" role="status">
        <span>{{ t(plateState==='error' ? 'Ekipman kesiti yüklenemedi.' : 'Ekipman kesiti yükleniyor…') }}</span>
        <button v-if="plateState==='error'" type="button" @click="retryPlate">{{ t('Yeniden dene') }}</button>
      </div>
      <template v-if="showTags && mode!=='yard' && (mode!=='equipment' || plateState==='ready')">
        <svg class="leaders" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <line v-for="pin in callouts" :key="pin.signal" :x1="pin.point[0]" :y1="pin.point[1]" :x2="pin.x" :y2="pin.y" :stroke="pin.color" vector-effect="non-scaling-stroke"/>
        </svg>
        <template v-for="pin in callouts" :key="pin.signal">
          <i class="sensor-dot" aria-hidden="true" :style="{left:pin.point[0]+'%',top:pin.point[1]+'%',background:pin.color}"/>
          <button type="button" class="thermal-pin" :aria-pressed="selected===pin.signal" :data-pin="pin.signal"
            :aria-label="sensors[pin.signal].tag+' · '+t(sensors[pin.signal].name)+' · '+number(values[pin.signal],sensors[pin.signal].digits)+' '+sensors[pin.signal].unit"
            :title="t(sensors[pin.signal].name)" :style="{left:pin.x+'%',top:pin.y+'%','--pin':pin.color}" @click="emit('select',pin.signal)">
            <small>{{ sensors[pin.signal].tag }}</small><b>{{ number(values[pin.signal],sensors[pin.signal].digits) }} <em>{{ sensors[pin.signal].unit }}</em></b>
          </button>
        </template>
      </template>
    </div></div>
    <div v-if="mode==='equipment'" class="equipment-info">
      <ol :aria-label="t('Proses sırası')"><li v-for="part in assembly.path" :key="part">{{ t(part) }}</li></ol>
      <p>{{ t(assembly.description) }}</p>
      <label>{{ t('Ekipman sensörü') }}
        <select :value="selected" :aria-label="t('Ekipman sensörü')" @change="emit('select',($event.target as HTMLSelectElement).value as Signal)">
          <option v-for="id in localSignals" :key="id" :value="id">{{ sensors[id].tag }} · {{ t(sensors[id].name) }}</option>
        </select>
      </label>
    </div>
    <div v-if="machineId && currentPart" class="equipment-info part-info">
      <div class="part-choices" role="group" :aria-label="t('Parça seçimi')">
        <button v-for="p in parts[machineId]" :key="p.id" type="button" :aria-pressed="p.id===currentPart.id" @click="pickPart(p.id)">{{ t(p.name) }}</button>
      </div>
      <div class="feature-row">
        <p>{{ t(currentPart.detail) }}</p>
        <button type="button" class="feature-zoom" :title="t('Ayrıntıya yaklaş')" @click="inspectFeature">
          <ScanSearch :size="15"/>{{ t(currentPart.feature.name) }}
        </button>
      </div>
      <label>{{ t('Parçayla ilişkili sensör') }}
        <select :value="selected" :aria-label="t('Parçayla ilişkili sensör')" @change="emit('select',($event.target as HTMLSelectElement).value as Signal)">
          <option v-for="id in pins" :key="id" :value="id">{{ sensors[id].tag }} · {{ t(sensors[id].name) }}</option>
        </select>
        <output v-if="showTags && !projected[selected]" class="outside-reading">{{ number(values[selected],sensors[selected].digits) }} {{ sensors[selected].unit }}</output>
      </label>
    </div>
    <footer class="twin-legend stage-footer"><span><i class="dot"/>{{ source }}</span>
      <span v-if="failed" role="status">{{ t('3B grafik kullanılamıyor. Kesit görünümü açık.') }}</span>
      <div v-if="mode==='orbit'" class="camera-tools"><button type="button" @click="scene?.focus()"><Crosshair :size="13"/>{{ t(machineId?'Parçaya yaklaş':'Ekipmana yaklaş') }}</button>
        <button type="button" @click="scene?.overview()"><RotateCcw :size="13"/>{{ t(machineId?'Ekipmanı kadraja al':'Genel görünüm') }}</button>
        <button v-if="machineId" type="button" @click="navigate('orbit')"><Box :size="13"/>{{ t('Tesis bütünü') }}</button></div>
      <div v-else-if="mode==='section' && !failed" class="camera-tools"><button type="button" @click="changeMode('equipment')"><ScanLine :size="14"/>{{ t('Ekipmanı incele') }}</button></div>
      <div v-else-if="mode==='equipment' && !failed" class="camera-tools"><button type="button" @click="changeMode('orbit')"><Box :size="14"/>{{ t('3B parçaları incele') }}</button></div>
      <small v-else-if="!failed"><DraftingCompass :size="13"/>{{ t('Temsili ekipman yerleşimi') }}</small>
    </footer>
  </div>
</template>
<style scoped>
.thermal-stage{min-width:0;background:var(--panel)}
.thermal-bar,.thermal-tools,.view-switch,.camera-tools{display:flex;align-items:center}
.thermal-bar{justify-content:space-between;gap:10px;padding:10px 16px}
.thermal-bar h3{margin:0;font-size:var(--text-md)}.thermal-tools{gap:5px}.view-switch{border:1px solid var(--line);border-radius:6px;padding:2px}
.thermal-bar{flex-wrap:wrap}
.view-switch button,.stage-action,.camera-tools button{min-height:29px;gap:5px;padding:4px 8px;border:0;background:transparent;color:var(--dim);font-size:var(--text-sm)}
.view-switch button[aria-pressed=true]{background:var(--tint);color:var(--accent)}.stage-action[aria-pressed=true]{color:var(--accent)}
.image-surround{background:#152334}.thermal-viewport{position:relative;width:100%;aspect-ratio:1672/941;isolation:isolate;overflow:hidden}
.thermal-viewport img,.leaders{position:absolute;inset:0;width:100%;height:100%;display:block}.leaders{pointer-events:none}.leaders line{stroke-width:1.4}
.sensor-dot{position:absolute;transform:translate(-50%,-50%);width:7px;height:7px;border:1px solid white;border-radius:50%;box-shadow:0 0 0 2px #1020359e;pointer-events:none}
.thermal-pin{position:absolute;transform:translate(-50%,-50%);display:grid;justify-items:start;gap:2px;min-height:0;padding:5px 8px;
  text-align:left;line-height:1.1;white-space:nowrap;border:1px solid color-mix(in srgb,var(--pin) 55%,#8998a9);border-radius:4px;background:#0b1728f2;color:#f2f7ff;box-shadow:0 2px 6px #07132160;font-variant-numeric:tabular-nums}
.thermal-pin[aria-pressed=true],.thermal-pin:hover{background:#152b40;border-color:var(--pin);z-index:2}
.thermal-pin small{font:600 var(--text-sm)/1.15 ui-monospace,monospace;letter-spacing:.02em;color:var(--pin)}
.thermal-pin b{font:650 var(--text-sm)/1.15 var(--body-font)}.thermal-pin em{font-size:.74em;font-weight:500;font-style:normal}
.stage-footer{flex-wrap:wrap}.stage-footer .camera-tools{margin-left:auto}
.stage-footer i.dot{width:6px;height:6px;border-radius:50%;background:var(--cyan)}
.thermal-stage:fullscreen{display:flex;flex-direction:column;justify-content:center;background:#101b29}
.thermal-stage:fullscreen .image-surround{display:flex;justify-content:center}.thermal-stage:fullscreen .thermal-viewport{max-width:calc((100dvh - 104px)*1.7768)}
.thermal-stage{container-type:inline-size}
@container(max-width:540px){.thermal-pin{padding:3px 4px;gap:1px}.thermal-pin b{font-size:var(--text-xs)}.thermal-pin small{font-size:var(--text-2xs)}.thermal-bar{padding:7px 9px}.view-switch button{padding:4px}.thermal-tools{gap:2px}}
@container(max-width:355px){.thermal-pin:not([aria-pressed=true]) b{display:none}.stage-footer{font-size:var(--text-2xs)}}

.thermal-viewport img[data-state=loading],.thermal-viewport img[data-state=error]{visibility:hidden}
.plate-status{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:10px;color:#dce9f5;background:#152334;font-size:var(--text-base)}
.plate-status button{min-height:30px;padding:5px 9px}
.equipment-tabs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:4px;padding:2px 12px 9px}
.equipment-tabs button{min-height:31px;border:1px solid var(--line);padding:4px 6px;font-size:var(--text-sm);line-height:1.2;color:var(--dim);background:var(--surface)}
.equipment-tabs button[aria-pressed=true]{background:var(--tint);border-color:var(--accent);color:var(--text)}
.equipment-info{padding:12px 16px;display:grid;gap:8px}.equipment-info ol{display:flex;flex-wrap:wrap;gap:5px 8px;list-style:none;padding:0;margin:0;color:var(--accent);font-size:var(--text-sm);font-weight:650}
.equipment-info li+li:before{content:'›';color:var(--dim);margin-right:8px}.equipment-info p{margin:0;color:var(--dim);font-size:var(--text-sm);line-height:1.5}
.equipment-info label{display:flex;align-items:center;flex-wrap:wrap;gap:5px 10px;font-size:var(--text-sm);color:var(--dim)}.equipment-info select{max-width:100%;min-width:0;min-height:31px;padding:4px 8px;color:var(--text);font-size:var(--text-sm)}
.thermal-stage:fullscreen{overflow:auto;justify-content:safe center}.thermal-stage:fullscreen:has(.equipment-info) .thermal-viewport{max-width:min(100%,calc((100dvh - 275px)*1.7768))}
@container(max-width:510px){.equipment-tabs{grid-template-columns:repeat(2,minmax(0,1fr));padding:0 8px 7px}.equipment-info{padding:10px}.equipment-info select{width:100%}.thermal-bar{row-gap:3px}}
.assembly-bar,.spacing,.part-choices{display:flex;align-items:center;flex-wrap:wrap;gap:7px}
.assembly-bar{justify-content:space-between;padding:0 12px 8px}
.assembly-layout button{display:inline-flex;align-items:center}.spacing{font-size:var(--text-xs);color:var(--dim)}
.spacing input{width:85px;min-height:22px;accent-color:var(--accent)}
.part-choices{gap:4px}.part-choices button{min-height:29px;padding:4px 9px;font-size:var(--text-sm);color:var(--dim);background:var(--surface);border:1px solid var(--line)}
.part-choices button[aria-pressed=true]{color:var(--text);border-color:var(--accent);background:var(--tint)}
.part-info{border-top:1px solid var(--line)}.part-info p{color:var(--text)}
.stage-footer .camera-tools{flex-wrap:wrap}.camera-tools button{display:inline-flex;align-items:center}
@container(max-width:510px){.assembly-bar{padding:0 8px 6px}.assembly-layout button,.part-choices button{font-size:var(--text-xs)}.spacing{gap:4px}.spacing input{width:64px}.thermal-stage:has(.part-info) .thermal-viewport{aspect-ratio:1.48}}
.feature-row{display:flex;align-items:center;justify-content:space-between;gap:9px 16px;flex-wrap:wrap}.feature-row p{flex:1 1 260px}
.feature-zoom{display:inline-flex;gap:6px;align-items:center;min-height:30px;padding:4px 9px;color:var(--accent);font-size:var(--text-sm);border:1px solid var(--line);background:var(--surface)}
.outside-reading{font-variant-numeric:tabular-nums;font-weight:650;color:var(--text)}
</style>
