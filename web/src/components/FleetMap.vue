<script setup lang="ts">
import { computed, inject, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Activity, ArrowRight, ChevronDown, ChevronLeft, ChevronRight, Clock3, Expand, Factory, Layers3, List, Minimize, Pause, Play, Presentation, RefreshCw, X } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import { identity, number, utc } from '../api'
import { useLoad, useScope } from '../context'
import { capacityByTechnology, generationUnits, isStorage, usable, readCatalog, readUnitPower, states, technologyColor, technologyName, unitState, type MapUnit } from '../fleetMap'
import { t } from '../i18n'
import { settingsKey } from '../landing'
import { assetName, qualityLabel, sourceLabel } from '../navigation'
import { locale } from '../preferences'
import FeedbackLauncher from '../feedback/Launcher.vue'
import FleetMapCanvas from './FleetMapCanvas.vue'
import '../fleet-map.css'

const props = defineProps<{ facilityIds?: string[] }>()
const portal = inject(settingsKey)!
const { siteId } = useScope(), route = useRoute()
const scopeIds = computed<string[]>((previous) => {
  const ids = props.facilityIds ?? (siteId.value ? [siteId.value] : [])
  return previous?.length === ids.length && ids.every((id,index) => id === previous[index]) ? previous : [...ids]
})
const catalogs = useLoad(signal => Promise.all(scopeIds.value.map(id => readCatalog(id,signal))))
const sites = computed(() => (catalogs.data.value || []).map(row => {
  const name = row.assets.find(a => a.kind === 'site' || a.id === row.id)?.name || identity.value?.site_catalog?.[row.id] || row.id
  const units = generationUnits(row.id,name,row.assets)
  return { id:row.id,name,units,error:row.error }
}))
const units = computed(() => sites.value.flatMap(site => site.units))
const legend = computed(() => capacityByTechnology(units.value))
const historyAt = ref<number | null>(null), clock = ref(Date.now()), refreshSeconds = ref(15)
const power = useLoad(signal => readUnitPower(units.value,historyAt.value ?? Date.now(),signal))
const statuses = computed(() => Object.fromEntries(units.value.map(unit =>
  [unit.key,unitState(power.data.value?.[unit.key]?.sample,historyAt.value ?? clock.value,isStorage(unit))])))
const latestTime = computed(() => {
  const times = Object.values(power.data.value || {}).flatMap(r => r.sample ? [Date.parse(r.sample.source_time)] : [])
  return times.length ? Math.max(...times) : Date.now()
})
const asInput = (ms: number) => new Date(ms).toISOString().slice(0,23).replace(/\.000$/,'')
function goToTime(time: number) { if (Number.isFinite(time)) historyAt.value = Math.min(Date.now(),time) }
const editingTime = ref<string | null>(null)
const scrubTime = ref<number | null>(null)
const referenceTime = computed(() => historyAt.value ?? clock.value)
const dayStart = computed(() => Math.floor(referenceTime.value / 86400000) * 86400000)
const dayEnd = computed(() => Math.min(dayStart.value + 86400000 - 1000, clock.value))
const hhmm = (ms: number) => new Date(ms).toISOString().slice(11,16)
function scrub(event: Event, commit: boolean) {
  const time = dayStart.value + (event.target as HTMLInputElement).valueAsNumber * 1000
  scrubTime.value = commit ? null : time
  if (commit) goToTime(time)
}
function inputTime(event: Event) {
  const field = event.target as HTMLInputElement
  editingTime.value = null
  if (field.value && field.validity.valid) goToTime(Date.parse(field.value+'Z'))
}
function refreshLive() {
  if (!document.hidden && historyAt.value === null && !power.loading.value) { clock.value = Date.now(); power.refresh() }
}
watch([refreshSeconds,historyAt],([seconds,at],_,cleanup) => {
  if (at !== null) return
  const timer = window.setInterval(refreshLive,seconds*1000)
  cleanup(() => clearInterval(timer))
},{ immediate:true })
let clockTimer: number
const canvas = ref<InstanceType<typeof FleetMapCanvas>>(), screen = ref<HTMLElement>()
const selectedSite = ref(''), selectedKey = ref(''), highlight = ref(''), search = ref('')
const listOpen = ref(false)
const compact = window.matchMedia('(max-width: 680px), (max-height: 560px)')
const legendOpen = ref(!compact.matches), inspectorOpen = ref(!compact.matches)
const activeSite = computed(() => sites.value.find(row => row.id === selectedSite.value) || sites.value[0])
const activeUnit = computed(() => activeSite.value?.units.find(u => u.key === selectedKey.value) || activeSite.value?.units[0])
const reading = computed(() => activeUnit.value && power.data.value?.[activeUnit.value.key])
const sample = computed(() => reading.value?.sample)
const state = computed(() => activeUnit.value && statuses.value[activeUnit.value.key])
const percent = computed(() => new Intl.NumberFormat(locale.value,{ style:'percent',maximumFractionDigits:1 }))
const storageUnit = computed(() => activeUnit.value && isStorage(activeUnit.value))
const connection = computed(() => activeSite.value?.units.find(u => u.asset.id === activeUnit.value?.asset.connected_to))
const charge = computed(() => {
  const s = reading.value?.charge
  return usable(s,referenceTime.value,'%') && s!.normalized_value! >= 0 && s!.normalized_value! <= 100 ? s!.normalized_value : null
})
const legendStates = computed(() => legend.value.storageCount ? states : { running:states.running,stopped:states.stopped,unknown:states.unknown })
const utilization = computed(() => {
  const mw = sample.value?.normalized_value
  if (storageUnit.value || state.value === 'unknown' || mw == null || !activeUnit.value?.capacity) return ''
  return percent.value.format(mw / activeUnit.value.capacity)
})
const statusNote = computed(() => {
  if (state.value !== 'unknown' || reading.value?.error || power.loading.value) return ''
  if (!sample.value) return 'Bu an için ölçüm yok.'
  return referenceTime.value - Date.parse(sample.value.source_time) > 60000 ? 'Son ölçüm güncel değil.' : 'Ölçüm üretim durumunu belirlemeye uygun değil.'
})
watch([units,() => route.query.equipment],() => {
  const match = units.value.find(u => u.site === siteId.value && u.asset.id === route.query.equipment)
  if (match) { selectedSite.value = match.site; selectedKey.value = match.key }
},{ immediate:true })
const matching = computed(() => {
  const term = search.value.trim().toLocaleLowerCase(locale.value)
  return sites.value.filter(s => [s.name,s.id,...s.units.map(u => assetName(u.asset)+' '+u.asset.id)].some(name => name.toLocaleLowerCase(locale.value).includes(term)))
})
const hasCatalogErrors = computed(() => sites.value.some(site => site.error))
const running = ref(false), interval = ref(10)
const presentable = computed(() => sites.value.filter(site => site.units.some(unit => unit.coordinates)))
function selectUnit(unit: MapUnit | undefined, center = false) {
  if (!unit) return
  selectedSite.value = unit.site; selectedKey.value = unit.key
  inspectorOpen.value = true; listOpen.value = false
  if (center) canvas.value?.locate(unit.coordinates)
}
function selectSite(id: string, tour = false) {
  if (!tour) running.value = false
  const site = sites.value.find(row => row.id === id)
  if (!site) return
  selectedSite.value = id; selectedKey.value = ''; listOpen.value = false; highlight.value = ''
  inspectorOpen.value = true
  selectUnit(site.units.find(u => u.coordinates) || site.units[0],true)
}
function pin(key: string) { running.value = false; selectUnit(units.value.find(u => u.key === key)) }
function play() {
  running.value = !running.value
  if (running.value) selectSite(presentable.value.find(s => s.id === activeSite.value?.id)?.id || presentable.value[0]?.id,true)
}
function setIntervalSeconds(event: Event) {
  const field = event.target as HTMLInputElement
  const value = Math.min(300,Math.max(1,Math.round(field.valueAsNumber || 10)))
  interval.value = value; field.value = String(value)
}
watch([running,interval],([playing,seconds],_,cleanup) => {
  if (!playing) return
  const timer = window.setInterval(() => {
    if (document.hidden) return
    const rows = presentable.value
    if (!rows.length) { running.value = false; return }
    const i = rows.findIndex(s => s.id === activeSite.value?.id)
    selectSite(rows[(i+1)%rows.length].id,true)
  },seconds*1000)
  cleanup(() => clearInterval(timer))
})
const kiosk = ref(false)
function syncFullscreen() { kiosk.value = document.fullscreenElement === screen.value }
async function toggleKiosk() {
  if (kiosk.value) { kiosk.value = false; if (document.fullscreenElement === screen.value) await document.exitFullscreen().catch(() => {}); return }
  kiosk.value = true
  try { await screen.value?.requestFullscreen?.() } catch { /* The fixed map also supports embedded browsers. */ }
}
function closeOnEscape(event: KeyboardEvent) {
  if (event.key !== 'Escape') return
  if (kiosk.value) void toggleKiosk()
  listOpen.value = false
}
function onCompact() { legendOpen.value = !compact.matches; inspectorOpen.value = !compact.matches }
onMounted(() => {
  clockTimer = window.setInterval(() => { if (!document.hidden) clock.value = Date.now() },1000)
  document.addEventListener('visibilitychange',refreshLive)
  document.addEventListener('fullscreenchange',syncFullscreen)
  window.addEventListener('keydown',closeOnEscape)
  compact.addEventListener('change',onCompact)
})
onBeforeUnmount(() => {
  clearInterval(clockTimer)
  document.removeEventListener('visibilitychange',refreshLive)
  document.removeEventListener('fullscreenchange',syncFullscreen)
  window.removeEventListener('keydown',closeOnEscape)
  compact.removeEventListener('change',onCompact)
  if (document.fullscreenElement === screen.value) void document.exitFullscreen().catch(() => {})
})
</script>

<template>
  <section ref="screen" class="fleet-screen" :class="{ 'fleet-kiosk':kiosk }" :aria-label="t('Tesis haritası')">
    <header class="fleet-toolbar">
      <h1 v-if="kiosk" class="fleet-heading">{{ t('Tesis haritası') }}</h1>
      <div class="fleet-presentation" role="group" :aria-label="t('Sunum modu')">
        <Presentation :size="16"/><span class="fleet-presentation-label">{{ t('Sunum') }}</span>
        <label><input type="number" min="1" max="300" step="1" :value="interval" :aria-label="t('Tesis geçiş süresi (saniye)')" @change="setIntervalSeconds"/><span>{{ t('sn') }}</span></label>
        <button type="button" :aria-label="t(running ? 'Sunumu duraklat' : 'Sunumu başlat')" :title="t(running ? 'Sunumu duraklat' : 'Sunumu başlat')" :aria-pressed="running" :disabled="!presentable.length" @click="play"><component :is="running ? Pause : Play" :size="14" fill="currentColor"/></button>
      </div>
      <div class="fleet-view-actions">
        <FeedbackLauncher v-if="kiosk" module="map"/>
        <button class="fleet-kiosk-button" type="button" :aria-label="t(kiosk ? 'Kiosktan çık' : 'Kiosk modu')" :aria-pressed="kiosk" @click="toggleKiosk"><component :is="kiosk ? Minimize : Expand" :size="16"/><span>{{ t(kiosk ? 'Kiosktan çık' : 'Kiosk') }}</span></button>
      </div>
    </header>
    <div class="fleet-board">
      <FleetMapCanvas ref="canvas" :units="units" :selected="activeUnit?.key" :highlight="highlight" :colors="portal.mapColors.value" :status="statuses" @select="pin" @hover="highlight = $event"/>
      <div class="fleet-directory fleet-card">
        <button class="fleet-card-toggle" type="button" :aria-expanded="listOpen" aria-controls="fleet-directory-list" @click="listOpen = !listOpen"><List :size="16"/>{{ t('Tesisler') }} <span class="fleet-count">{{ sites.length }}</span><ChevronDown :size="13"/></button>
        <div v-show="listOpen" id="fleet-directory-list" class="fleet-directory-list">
          <input v-model="search" type="search" :aria-label="t('Konum ara')" :placeholder="t('Konum ara')"/>
          <div class="map-list"><button v-for="row in matching" :key="row.id" type="button" :aria-pressed="activeSite?.id === row.id" @pointerenter="highlight = row.id" @pointerleave="highlight = ''" @focus="highlight = row.id" @blur="highlight = ''" @click="selectSite(row.id)">{{ row.name }} <ChevronRight :size="14"/></button></div>
          <small v-if="!matching.length">{{ t('Eşleşen konum yok.') }}</small>
        </div>
      </div>
      <aside v-if="activeSite" class="fleet-card fleet-inspector" :class="{ collapsed:!inspectorOpen }">
        <button type="button" class="fleet-card-toggle" :aria-expanded="inspectorOpen" @click="inspectorOpen = !inspectorOpen"><Factory :size="16"/><span>{{ activeSite.name }}</span><component :is="inspectorOpen ? X : ChevronDown" :size="13"/></button>
        <div v-if="inspectorOpen" class="fleet-detail">
          <template v-if="activeUnit">
            <select v-if="activeSite.units.length > 1" class="fleet-unit-select" :value="activeUnit.key" :aria-label="t('Ünite seç')" @change="pin(($event.target as HTMLSelectElement).value)"><option v-for="u in activeSite.units" :key="u.key" :value="u.key">{{ assetName(u.asset) }}</option></select>
            <div class="fleet-unit-name" v-else>{{ assetName(activeUnit.asset) }}</div>
            <strong class="fleet-reading">{{ number(sample?.normalized_unit === 'MW' ? sample.normalized_value : null) }} / {{ number(activeUnit.capacity) }} MW</strong>
            <div class="fleet-reading-label">{{ t(state === 'unknown' && sample ? 'Son ölçüm / kapasite' : storageUnit ? 'Batarya gücü / kapasite' : 'Üretim / kapasite') }}<template v-if="utilization"> · {{ utilization }}</template></div>
            <div class="fleet-unit-state" :data-state="statuses[activeUnit.key]"><span class="fleet-dot" :style="{background:technologyColor(activeUnit.technology,portal.mapColors.value)}"/>{{ technologyName(activeUnit.technology) }} · {{ t(states[statuses[activeUnit.key]]) }}</div>
            <div v-if="storageUnit" class="fleet-battery">
              <span>{{ t('Doluluk') }} <strong>{{ charge == null ? '—' : percent.format(charge/100) }}</strong></span>
              <span>{{ t('Enerji kapasitesi') }} <strong>{{ number(activeUnit.asset.capacity_mwh) }} MWh</strong></span>
              <button v-if="connection" type="button" @click="selectUnit(connection)">{{ t('Bağlı ünite') }} · {{ assetName(connection.asset) }} <ArrowRight :size="12"/></button>
            </div>
            <small v-if="statusNote">{{ t(statusNote) }}</small>
            <small v-if="sample" class="fleet-source">{{ sourceLabel(sample.source) }} · {{ qualityLabel(sample.quality) }}<br/><time :datetime="sample.source_time">{{ utc(sample.source_time) }} UTC</time></small>
            <small v-if="reading?.error || !activeUnit.coordinates">{{ t(reading?.error || 'Konum tanımlı değil.') }}</small>
            <RouterLink class="fleet-atlas" :to="{name:'atlas',query:{site:activeUnit.site,equipment:activeUnit.asset.id}}">{{ t('Tesisi Atlas’ta aç') }}<ArrowRight :size="14"/></RouterLink>
          </template>
          <p v-else>{{ t(activeSite.error || 'Erişilebilir üretim ünitesi yok.') }}</p>
        </div>
      </aside>
      <div v-if="catalogs.loading.value || !sites.length || hasCatalogErrors" class="fleet-map-notice" role="status">{{ t(catalogs.loading.value ? 'Tesisler yükleniyor…' : hasCatalogErrors ? 'Bazı tesislere şu anda erişilemiyor.' : 'Erişilebilir üretim ünitesi yok.') }}</div>
      <aside class="fleet-card fleet-legend">
        <button class="fleet-card-toggle" type="button" :aria-expanded="legendOpen" aria-controls="fleet-legend-detail" @click="legendOpen = !legendOpen"><Layers3 :size="16"/><span>{{ t('Lejant') }}</span><ChevronDown :size="13"/></button>
        <div v-show="legendOpen" id="fleet-legend-detail">
          <div class="fleet-legend-total"><span>{{ t('Toplam kurulu kapasite') }}</span><strong>{{ number(legend.total) }} <small>MW</small></strong></div>
          <div v-if="legend.storageCount" class="fleet-capacity-split">{{ t('Üretim') }} {{ number(legend.generationMW) }} MW · {{ t('Depolama') }} {{ number(legend.storageMW) }} MW</div>
          <div class="fleet-tech-list"><div v-for="[key,mw] in legend.groups" :key="key" class="fleet-tech-row"><span class="fleet-dot" :style="{background:technologyColor(key,portal.mapColors.value)}"/><span>{{ technologyName(key) }}</span><b>{{ number(mw) }} MW</b><span>{{ legend.total ? percent.format(mw/legend.total) : '—' }}</span></div></div>
          <small v-if="legend.missing">{{ t('Kapasitesi bilinmeyen ünite') }} · {{ legend.missing }}</small>
          <div class="fleet-state-key"><span v-for="(label,state) in legendStates" :key="state"><i :class="state">{{ state === 'unknown' ? '?' : '' }}</i>{{ t(label) }}</span></div>
        </div>
      </aside>
    </div>
    <footer class="fleet-timeline" :aria-label="t('Zaman ve güncelleme')">
      <div class="fleet-time-mode" role="group" :aria-label="t('Zaman modu')"><button type="button" :aria-pressed="historyAt === null" @click="historyAt = null; clock = Date.now()"><Activity :size="14"/>{{ t('Canlı') }}</button><button type="button" :aria-pressed="historyAt !== null" @click="historyAt === null && goToTime(latestTime)"><Clock3 :size="14"/>{{ t('Geçmiş') }}</button></div>
      <div class="fleet-time-point">
        <button type="button" :aria-label="t('Bir dakika geri')" :title="t('Bir dakika geri')" @click="goToTime((historyAt ?? Date.now())-60000)"><ChevronLeft :size="16"/></button>
        <label><input type="datetime-local" step="0.001" :aria-label="t('Harita zamanı (UTC)')" :max="asInput(clock)" :value="editingTime ?? asInput(scrubTime ?? historyAt ?? Math.floor(clock/1000)*1000)" @focus="editingTime = ($event.target as HTMLInputElement).value" @blur="editingTime = null" @change="inputTime"/><span>UTC</span></label>
        <button type="button" :aria-label="t('Bir dakika ileri')" :title="t('Bir dakika ileri')" :disabled="historyAt === null || historyAt >= clock" @click="goToTime((historyAt ?? clock)+60000)"><ChevronRight :size="16"/></button>
      </div>
      <div class="fleet-scrub"><small>{{ hhmm(dayStart) }}</small><input type="range" min="0" :max="Math.floor((dayEnd-dayStart)/1000)" step="1" :value="Math.floor(((scrubTime ?? referenceTime)-dayStart)/1000)" :aria-label="t('Gün içinde gezin (UTC)')" :aria-valuetext="utc(new Date(scrubTime ?? referenceTime).toISOString()) + ' UTC'" @input="scrub($event,false)" @change="scrub($event,true)"/><small>{{ hhmm(dayEnd) }}</small></div>
      <label class="fleet-cadence"><RefreshCw :size="14"/><span>{{ t('Güncelleme') }}</span><select v-model.number="refreshSeconds" :aria-label="t('Veri güncelleme sıklığı')"><option v-for="s in [5,15,30,60]" :key="s" :value="s">{{ s }} {{ t('sn') }}</option></select></label>
    </footer>
  </section>
</template>
