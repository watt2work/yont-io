<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Activity, ArrowUpRight, ChevronLeft, ChevronRight, Compass, Expand, Factory, Focus, Glasses, Hand, House,
  Layers3, Minus, Moon, Navigation2, Pause, Play, Plus, RotateCw, Sun, Sunrise, Sunset, Users, X, Zap } from 'lucide-vue-next'
import { identity, number, request, utc } from '../api'
import { useLoad } from '../context'
import { readCatalog, readUnitPower } from '../fleetMap'
import { solarImage } from '../plants/solar/sensors'
import { hasModule, type PlatformSite } from '../platform'
import { assetName } from '../navigation'
import { t } from '../i18n'
import type { Presence } from '../presence'
import type GlobeComponent from '../atlas/AtlasGlobe.vue'
import AtlasPreview from '../atlas/AtlasPreview.vue'
import { choosePreview, rememberPreview } from '../atlas/preview'
import { layerNames, type Layer } from '../atlas/layers'
import earthOverview from '../atlas/media/earth-overview.webp'
import hydroOverview from '../plants/hydro/media/exterior.webp'
import { atlasSite, pastTime, sitePower } from '../atlas/sites'
import { hydroViews, modelledSite } from '../atlas/modelledSites'
import { localSun, solarDay, sunAt } from '../atlas/solar'
import PlantsDirectory from './PlantsDirectory.vue'
import hydroExterior from '../plants/hydro/media/exterior.webp'
import windRidgeline from '../plants/wind/media/ridgeline.webp'
import thermalExterior from '../plants/thermal/media/combined-cycle-exterior.webp'
import '../atlas/atlas.css'

const props=defineProps<{sites:PlatformSite[]; preview:boolean; loading:boolean}>()
const route=useRoute(),router=useRouter()
const catalogScopes=computed<{id:string;grants:string}[]>((prior)=>{
  const scopes=props.sites.map(site=>({id:site.id,grants:JSON.stringify(site.equipmentIds ?? null)}))
  return prior && prior.length===scopes.length && prior.every((s,i)=>s.id===scopes[i].id && s.grants===scopes[i].grants) ? prior : scopes
})
const catalogs=useLoad(signal=>Promise.all(catalogScopes.value.map(s=>readCatalog(s.id,signal))))
const sites=computed(()=>props.sites.map(site=>{
  const catalog=catalogs.data.value?.find(row=>row.id===site.id)
  return atlasSite(site,catalog?.assets || [],catalog?.error,identity.value?.simulation)
}))
const previewId = ref<string>()
watch([() => props.preview, sites], () => {
  const subject = identity.value?.subject
  if (props.preview && subject && catalogs.data.value?.length) previewId.value = choosePreview(subject, sites.value)
}, { immediate: true })
function selectPreview(id: string) {
  if (!identity.value || !sites.value.some(site => site.id === id)) return
  rememberPreview(identity.value.subject, id)
  previewId.value = id
}
const chosenId=computed(()=>props.preview ? previewId.value : typeof route.query.site==='string' ? route.query.site : '')
const selected=computed(()=>sites.value.find(s=>s.id===chosenId.value) || (props.preview ? undefined : sites.value[0]))
const visibleSites = computed(() => props.preview ? (selected.value ? [selected.value] : []) : sites.value)
const equipment=computed(()=>{
  const site=selected.value
  return site?.equipment.find(a=>a.id===route.query.equipment)?.id || site?.units[0]?.asset.id || site?.equipment[0]?.id
})
const picker=computed(()=>!props.preview && route.query.fleet==='plants')
const globe=ref<InstanceType<typeof GlobeComponent>>(), layersOpen=ref(false), mapReady=ref(false)
const exteriorDialog = ref<HTMLDialogElement>()
const exteriorPhoto = computed(() => {
  const site = selected.value
  if (site?.model !== 'illustrative' || modelledSite(site.exterior)) return // a modelled site shows its model, not the photo
  if (site.technology === 'solar') return { src: solarImage(site.solarStorage), alt: 'Temsili saha görünümü',
    open: 'GES dış görünümünü büyüt', title: 'GES dış görünümü' }
  if (site.technology === 'hydro') return { src: hydroExterior, alt: 'Baraj, su alma yapısı, santral binası ve mansabın dış görünümü',
    open: 'HES dış görünümünü büyüt', title: 'HES dış görünümü' }
  if (site.technology === 'wind') return {
    src: windRidgeline, alt: 'Ege sırtlarında temsili bir rüzgâr santrali',
    open: 'RES dış görünümünü büyüt', title: 'RES dış görünümü',
  }
  if (site.thermal)
    return { src: thermalExterior, alt: 'Kapalı türbin binaları, atık ısı kazanı, baca ve soğutma grubu.',
      open: 'Termik dış görünümü büyüt', title: 'Termik santralin dış görünümü' }
})
const allLayers = Object.keys(layerNames) as Layer[]
// The inspection views of the chosen site: a modelled site's (modelledSites.ts), else an illustrative dam's.
const modelled=computed(()=>modelledSite(selected.value?.exterior))
const inspectViews=computed(()=>modelled.value?.views ?? (selected.value?.model==='illustrative' && selected.value.technology==='hydro' ? hydroViews : undefined))
// Plants → Atlas may name where to land (?view=): the dam's powerhouse, the unit's turbine…
const arrival=computed(()=>typeof route.query.view==='string' && inspectViews.value?.some(v=>v.id===route.query.view) ? route.query.view : undefined)
const unitNumber=computed(()=>Number(equipment.value?.match(/-(\d+)$/)?.[1] ?? 1))
const waterPlaying=ref(true),inspectView=ref(arrival.value ?? 'site')
// The views are known once the sites load: a ?view= read before that lands when they arrive.
watch([chosenId,arrival],()=>{inspectView.value=arrival.value ?? 'site'})
watch(unitNumber,n=>{if(modelled.value?.unitViews?.includes(inspectView.value))globe.value?.inspect(inspectView.value,n)})
const mode=ref<'pan'|'rotate'>('pan'), filter=ref('normal'), keys=ref<string[]>([]), layers=ref<Layer[]>([...allLayers])
const modelStates=ref<Record<string,'loading'|'ready'|'error'>>({})
const sceneError = ref('')
const AtlasGlobe=defineAsyncComponent(()=>{
  return import('../atlas/AtlasGlobe.vue').catch(error=>{
    sceneError.value='3B görünüm yüklenemedi.'
    throw error
  })
})
const showHydroOverview=computed(()=>selected.value?.model==='illustrative' && selected.value.technology==='hydro' &&
  (props.preview || chosenId.value===selected.value.id))
const showOverview=computed(()=>!mapReady.value || (props.preview && showHydroOverview.value && selected.value &&
  !['ready','error'].includes(modelStates.value[selected.value.id])))
const bearing=ref(0)
const filters=[{id:'normal',label:'Normal görüş',icon:Sun},{id:'night',label:'Gece görüşü',icon:Moon},{id:'shades',label:'Güneş gözlüğü',icon:Glasses}]
const historyAt=computed(()=>props.preview ? null : pastTime(route.query.at))
const clock=ref(Date.now()),at=computed(()=>historyAt.value ?? clock.value)
const minute=computed(()=>Math.floor(at.value/60000)*60000)
const sun=computed(()=>sunAt(minute.value))
const daylight=computed(()=>selected.value?.point ? solarDay(minute.value,selected.value.point) : null)
const direction=computed(()=>selected.value?.point ? localSun(sun.value,selected.value.point) : null)
const units=computed(()=>props.preview ? [] : sites.value.flatMap(s=>s.units))
const live=useLoad(signal=>readUnitPower(units.value,Date.now(),signal,false))
const archive=useLoad(signal=>historyAt.value===null ? Promise.resolve(undefined) : readUnitPower(units.value,historyAt.value,signal,false))
const readings=computed(()=>props.preview ? {} : Object.fromEntries(sites.value.map(site=>[site.id,sitePower(site,
  historyAt.value===null ? live.data.value : archive.data.value,at.value)])))
const active=computed(()=>selected.value && sitePower(selected.value,live.data.value,clock.value))
const liveTime=computed(()=>{
  const stamps=(selected.value?.units || []).flatMap(u=>live.data.value?.[u.key]?.sample?.source_time || [])
  return stamps.length ? stamps.sort()[0] : undefined
})
const openPlant=computed(()=>selected.value && equipment.value && hasModule(selected.value.site,'plants') ?
  {name:'plants',query:{site:selected.value.id,equipment:equipment.value,at:historyAt.value===null ? undefined : new Date(historyAt.value).toISOString()}} : undefined)
async function choose(id:string,unit?:string) {
  const site=sites.value.find(s=>s.id===id)
  if (!site) return
  const target=unit || (id===selected.value?.id ? equipment.value : site.units[0]?.asset.id)
  if (chosenId.value===id) globe.value?.flyTo(id)
  const destination={name:'atlas',query:{...route.query,site:id,equipment:target,fleet:undefined}}
  if (picker.value) await router.replace(destination)
  else await router.push(destination)
  await nextTick();globe.value?.focus()
}
function chooseUnit(event:Event) {
  void router.replace({name:'atlas',query:{...route.query,site:selected.value?.id,equipment:(event.target as HTMLSelectElement).value}})
}
const inputStamp=(ms:number)=>new Date(ms).toISOString().slice(0,19)
const editing=ref<string|null>(null), playing=ref(false)
function travel(ms:number|null) {
  if (ms!==null && !Number.isFinite(ms)) return
  clock.value=Date.now()
  if (ms===null || ms>=clock.value) {playing.value=false;ms=null}
  void router.replace({name:'atlas',query:{...route.query,at:ms===null ? undefined : new Date(ms).toISOString()}})
}
function changeTime(e:Event) {
  const input=e.target as HTMLInputElement
  if (input.value && input.validity.valid) {editing.value=input.value;playing.value=false; travel(Date.parse(input.value+'Z'))}
}
function skip(direction:number) {playing.value=false;travel(at.value+direction*900000)}
watch(historyAt,ms=>{if(ms===null) playing.value=false})
const canList=computed(()=>Boolean(identity.value?.roles.includes('admin')))
const people=ref<HTMLDialogElement>(), listOpen=ref(false)
const presence=useLoad(signal=>props.preview ? Promise.resolve(undefined) :
  request<Presence>('/session/presence'+(listOpen.value && canList.value ? '?details=true' : ''),'GET',undefined,signal))
function openUsers() { if (canList.value) {listOpen.value=true;people.value?.showModal()} }
function closeUsers() { people.value?.close();listOpen.value=false }
watch(canList,allowed=>{if(!allowed) closeUsers()})
function refresh() {
  if (document.hidden) return
  clock.value=Date.now()
  if (!props.preview && !live.loading.value) live.refresh()
}
function refreshPresence() { if (!props.preview && !document.hidden && !presence.loading.value) presence.refresh() }
function visibility() { refresh();refreshPresence() }
let clockTimer:number,liveTimer:number,peopleTimer:number,catalogTimer:number
onMounted(()=>{
  clockTimer=window.setInterval(()=>{
    if (document.hidden) return
    clock.value=Date.now()
    if (playing.value && historyAt.value!==null && !archive.loading.value) travel(historyAt.value+60000)
  },1000)
  liveTimer=window.setInterval(refresh,5000);peopleTimer=window.setInterval(refreshPresence,30000)
  catalogTimer=window.setInterval(()=>{if(!document.hidden && !catalogs.loading.value) catalogs.refresh()},60000)
  document.addEventListener('visibilitychange',visibility)
})
onBeforeUnmount(()=>{clearInterval(clockTimer);clearInterval(liveTimer);clearInterval(peopleTimer);clearInterval(catalogTimer);document.removeEventListener('visibilitychange',visibility)})
const modelLabel=computed(()=>{
  const site=selected.value
  if (!site) return ''
  if (site.error) return site.error
  if (catalogs.loading.value && !catalogs.data.value) return 'Tesisler yükleniyor…'
  if (!site.point) return 'Konum tanımlı değil.'
  if (modelStates.value[site.id]==='error') return 'Dış ortam modeli yüklenemedi.'
  return site.model==='package' ? 'Tesis dış ortam modeli' : site.model==='illustrative' ? 'Temsili dış ortam modeli' : 'Dış ortam modeli tanımlı değil.'
})
const previewStatus = computed(() => {
  const site = selected.value
  if (!site) return props.loading || catalogs.loading.value ? 'Tesisler yükleniyor…' : 'Atlas için erişilebilir tesis yok.'
  if (!site.point || !site.model || modelStates.value[site.id] === 'error') return modelLabel.value
  if (sceneError.value) return sceneError.value
  return mapReady.value && modelStates.value[site.id] === 'ready' ? '' : 'Sahne yükleniyor…'
})
const viewport = ref<HTMLElement>()
let previewBounds: DOMRect | undefined
function openingPreview(event: MouseEvent) {
  if (selected.value && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.altKey && !event.shiftKey) {
    previewBounds = viewport.value?.getBoundingClientRect()
  }
}
watch(() => props.preview, async preview => {
  const from = previewBounds
  previewBounds = undefined
  if (preview) {
    mode.value = 'pan'
    filter.value = 'normal'
    layers.value = [...allLayers]
    return
  }
  if (!from || !from.width || !from.height || matchMedia('(prefers-reduced-motion: reduce)').matches) return
  await nextTick()
  const frame = viewport.value
  if (!frame) return
  const to = frame.getBoundingClientRect()
  if (!to.width || !to.height) return
  const insetX = (to.width - from.width) / 2
  const insetY = (to.height - from.height) / 2
  // Reveal more of the same scene without stretching its buildings or blades.
  frame.animate([
    { transform: `translate(${from.left - to.left - insetX}px, ${from.top - to.top - insetY}px)`,
      clipPath: `inset(${insetY}px ${insetX}px round 18px)` },
    { transform: 'translate(0, 0)', clipPath: 'inset(0px 0px round 0px)' },
  ], { duration: 520, easing: 'cubic-bezier(.22,.75,.2,1)' })
})
function coordinate(n:number,axis:'lat'|'lon') {
  const suffix=axis==='lat' ? n<0 ? 'S' : 'N' : n<0 ? 'W' : 'E'
  return number(Math.abs(n),5)+'° '+suffix
}
const utcMinute=(ms:number)=>new Date(Math.round(ms/60000)*60000).toISOString().slice(11,16)
</script>

<template>
  <section :class="preview ? 'atlas-preview' : 'atlas-screen'" :aria-label="preview ? undefined : t('Tesis atlası')">
    <header v-if="!preview" class="atlas-toolbar">
      <button type="button" class="atlas-plants" aria-haspopup="dialog" @click="router.push({name:'atlas',query:{...route.query,fleet:'plants'}})"><Factory :size="16"/> Plants</button>
      <div class="atlas-tools" role="group" :aria-label="t('Kamera denetimleri')">
        <button type="button" :aria-label="t('Uzaklaştır')" :title="t('Uzaklaştır')" :disabled="!mapReady" @click="globe?.zoomBy(-1)"><Minus/></button>
        <button type="button" :aria-label="t('Yakınlaştır')" :title="t('Yakınlaştır')" :disabled="!mapReady" @click="globe?.zoomBy(1)"><Plus/></button>
        <button type="button" :aria-label="t('Taşı')" :title="t('Taşı')" :aria-pressed="mode==='pan'" :disabled="!mapReady" @click="mode='pan';globe?.focus()"><Hand/></button>
        <button type="button" :aria-label="t('Döndür')" :title="t('Döndür')" :aria-pressed="mode==='rotate'" :disabled="!mapReady" @click="mode='rotate';globe?.focus()"><RotateCw/></button>
        <button type="button" :aria-label="t('Kuzeye dön')" :title="t('Kuzeye dön')+' · '+number(bearing,0)+'°'" :disabled="!mapReady" @click="globe?.north()"><Navigation2 :style="{transform:'rotate('+(-bearing)+'deg)'}"/></button>
        <button type="button" :aria-label="t('Dünya görünümü')" :title="t('Dünya görünümü')+' (Home)'" :disabled="!mapReady" @click="globe?.home()"><House/></button>
      </div>
      <div class="atlas-presence" :title="t('Son 90 saniyede etkin olan kullanıcılar')">
        <component :is="canList ? 'button' : 'span'" :type="canList ? 'button' : undefined" :aria-haspopup="canList ? 'dialog' : undefined" @click="openUsers">
          <Users :size="15"/>{{ t('Çevrimiçi') }} <b>{{ presence.error.value ? '—' : number(presence.data.value?.count,0) }}</b>
        </component>
      </div>
    </header>
    <div ref="viewport" class="atlas-viewport">
      <AtlasGlobe v-if="!preview || (selected?.point && selected.model)" ref="globe" :sites="visibleSites" :selected="selected?.id" :target="chosenId" :sun="sun" :readings="readings" :preview="preview"
        :layers="layers" :water-playing="waterPlaying" :filter="filter" :mode="mode" :historical="historyAt!==null" :arrival="arrival" :unit="unitNumber" @select="choose" @model="(id,state)=>modelStates[id]=state" @keys="keys=$event" @ready="mapReady=$event" @error="sceneError=$event" @heading="bearing=$event"/>
      <img v-if="showOverview && !sceneError" class="atlas-first-view" :src="showHydroOverview ? hydroOverview : earthOverview" alt="" decoding="async"/>
      <p v-if="sceneError==='3B görünüm yüklenemedi.' && !preview" role="status" class="atlas-map-error">{{ t(sceneError) }} {{ t('Tesis listesinden devam edebilirsiniz.') }}</p>
      <AtlasPreview v-if="preview" :sites="sites" :selected="selected" :status="previewStatus" :clock="clock" @select="selectPreview" @open="openingPreview"/>
      <template v-else>
      <aside v-if="selected" class="atlas-live atlas-glass" :aria-label="t('Canlı aktif güç')" :title="t('Ünitelerin net aktif gücü')">
        <Zap :size="22"/><div><span>{{ t('Canlı aktif güç') }}</span><strong>{{ number(active?.net) }} <small>MW</small></strong>
          <small>{{ selected.name }}<template v-if="selected.site.equipmentIds != null"> · {{ t('Yetkili üniteler') }}</template></small>
          <time v-if="liveTime && active?.net!=null" :datetime="liveTime">{{ utc(liveTime,false) }} UTC</time>
          <small v-else>{{ t(live.loading.value && !live.data.value ? 'Ölçüm yükleniyor…' : 'Güncel ölçüm yok') }}</small>
        </div>
      </aside>
      <div class="atlas-place atlas-glass" v-if="selected">
        <template v-if="exteriorPhoto">
          <button type="button" class="atlas-exterior-photo" :class="'atlas-'+selected.technology+'-photo'" :aria-label="t(exteriorPhoto.open)" aria-haspopup="dialog" @click="exteriorDialog?.showModal()">
            <img :class="'atlas-'+selected.technology+'-exterior'" :src="exteriorPhoto.src" :alt="t(exteriorPhoto.alt)"/><Expand :size="14"/>
          </button>
          <dialog ref="exteriorDialog" class="atlas-exterior-dialog" :class="'atlas-'+selected.technology+'-dialog'" :aria-label="t(exteriorPhoto.title)" @click="$event.target===exteriorDialog && exteriorDialog?.close()">
            <header><div><h2>{{ selected.name }}</h2><small>{{ t('Temsili dış ortam modeli') }}</small></div>
              <button type="button" :aria-label="t('Kapat')" @click="exteriorDialog?.close()"><X :size="18"/></button></header>
            <img :src="exteriorPhoto.src" :alt="t(exteriorPhoto.alt)"/>
          </dialog>
        </template>
        <div class="atlas-place-title"><Focus :size="15"/><strong>{{ selected.name }}</strong>
          <button type="button" :aria-label="t('Katman görünürlüğü')" :title="t('Katman görünürlüğü')" :aria-expanded="layersOpen" @click="layersOpen=!layersOpen"><Layers3 :size="15"/></button>
        </div>
        <div v-if="layersOpen" class="atlas-layer-list">
          <template v-if="selected.model==='illustrative'&&selected.technology==='hydro'"><label class="water-play"><input type="checkbox" v-model="waterPlaying" :disabled="historyAt!==null||!layers.includes('water')">{{ t('Su hareketi') }}</label><small>{{ t('Su hareketi temsili bir akıştır. Ölçülen debi Plants içinde incelenir.') }}</small></template>
          <label v-for="(label,id) in layerNames" :key="id"><input type="checkbox" :value="id" v-model="layers" :disabled="selected.model!=='illustrative'"/>{{ t(label) }}</label>
        </div>
        <label v-if="inspectViews" class="atlas-hydro-view">{{ t(modelled?.label ?? 'HES inceleme görünümü') }}<select v-model="inspectView" :disabled="!mapReady" @change="globe?.inspect(inspectView,unitNumber)"><option v-for="v in inspectViews" :key="v.id" :value="v.id">{{ t(v.name) }}</option></select></label>
        <small v-if="selected.point">{{ coordinate(selected.point[1],'lat') }} · {{ coordinate(selected.point[0],'lon') }}</small>
        <small v-if="!mapReady">{{ t('Üretim / kapasite') }} · {{ number(readings[selected.id]?.generation) }} / {{ number(selected.capacity) }} MW</small>
        <small :data-model="selected.model" :data-state="modelStates[selected.id]">{{ t(modelLabel) }}</small>
        <select v-if="selected.equipment.length>1" :aria-label="t('Ekipman')" :value="equipment" @change="chooseUnit">
          <option v-for="a in selected.equipment" :value="a.id" :key="a.id">{{ assetName(a) }}</option>
        </select>
      </div>
      <div class="atlas-open">
        <RouterLink v-if="openPlant" class="atlas-open-plant" :title="t('Tesisi aç')+' · '+selected?.name" :to="openPlant"><ArrowUpRight :size="18"/> Open Plant</RouterLink>
        <small>NASA Blue Marble · Natural Earth</small>
      </div>
      </template>
    </div>
    <footer v-if="!preview" class="atlas-timeline">
      <div class="atlas-time-group" role="group" :aria-label="t('Zaman modu')">
        <button type="button" :aria-pressed="historyAt===null" @click="travel(null)"><Activity :size="15"/>{{ t('Şimdi') }}</button>
        <button type="button" class="atlas-step" :title="t('15 dakika geri')" :aria-label="t('15 dakika geri')" @click="skip(-1)"><ChevronLeft :size="15"/></button>
        <label class="atlas-time-field"><input type="datetime-local" step="1" :aria-label="t('Harita zamanı (UTC)')" :max="inputStamp(clock)"
          :value="editing ?? inputStamp(at)" @focus="editing=($event.target as HTMLInputElement).value" @blur="editing=null" @change="changeTime"/><span>UTC</span></label>
        <button type="button" class="atlas-step" :aria-label="t('15 dakika ileri')" :title="t('15 dakika ileri')" :disabled="historyAt===null" @click="skip(1)"><ChevronRight :size="15"/></button>
        <button v-if="historyAt!==null" type="button" :aria-label="t(playing ? 'Geçmişi duraklat' : 'Geçmişi oynat')" :aria-pressed="playing" @click="playing=!playing"><component :is="playing ? Pause : Play" :size="14"/></button>
      </div>
      <div class="atlas-solar" v-if="daylight" :title="t('Güneş yüksekliği')+' '+number(direction?.elevation)+'° · '+t('Azimut')+' '+number(direction?.azimuth)+'°'">
        <template v-if="daylight.rise!=null && daylight.set!=null">
          <span><Sunrise :size="16"/><span class="atlas-solar-name">{{ t('Gün doğumu') }}</span><time :datetime="new Date(daylight.rise).toISOString()">{{ utcMinute(daylight.rise) }}</time></span>
          <span><Sunset :size="16"/><span class="atlas-solar-name">{{ t('Gün batımı') }}</span><time :datetime="new Date(daylight.set).toISOString()">{{ utcMinute(daylight.set) }}</time></span> <small>UTC</small>
        </template><span v-else><Compass :size="15"/>{{ t(daylight.polar) }}</span>
      </div>
      <div class="atlas-filters" role="group" :aria-label="t('Görüş filtresi')">
        <button v-for="f in filters" :key="f.id" type="button" :aria-label="t(f.label)" :title="t(f.label)" :aria-pressed="filter===f.id" @click="filter=f.id"><component :is="f.icon" :size="14"/><span>{{ t(f.label) }}</span></button>
      </div>
      <div class="atlas-shortcuts" :aria-label="t('Kamera kısayolları')" :title="t('Küreyi odaklayın. WASD hareket, E yükselme, X alçalma.')">
        <span><kbd v-for="key in ['w','a','s','d']" :key="key" :class="{ pressed:keys.includes(key) }">{{ key.toUpperCase() }}</kbd> {{ t('Taşı') }}</span>
        <span><kbd :class="{pressed:keys.includes('e')}">E</kbd> ↑ <kbd :class="{pressed:keys.includes('x')}">X</kbd> ↓</span>
      </div>
    </footer>
    <PlantsDirectory v-if="picker" :sites="props.sites" :loading="catalogs.loading.value" atlas-picker @close="router.replace({name:'atlas',query:{...route.query,fleet:undefined}})" @pick="choose"/>
    <dialog v-if="!preview" ref="people" class="atlas-users-dialog" :aria-label="t('Çevrimiçi kullanıcılar')" @close="listOpen=false" @click="($event.target===people) && closeUsers()">
      <header><h2>{{ t('Çevrimiçi kullanıcılar') }}</h2><button type="button" :aria-label="t('Kapat')" @click="closeUsers"><X :size="16"/></button></header>
      <small>{{ t('Son 90 saniyede etkin olan kullanıcılar') }}</small>
      <template v-if="listOpen && canList"><p v-if="presence.error.value" role="status">{{ t(presence.error.value) }}</p>
        <ul v-else-if="presence.data.value?.users"><li v-for="u in presence.data.value.users" :key="u.subject">
          <span><strong>{{ u.display_name }}</strong><small>{{ u.subject }}</small></span><time :datetime="u.last_seen_at">{{ utc(u.last_seen_at,false) }} UTC</time>
        </li></ul><p v-else role="status">{{ t('Yükleniyor…') }}</p>
      </template>
    </dialog>
  </section>
</template>
